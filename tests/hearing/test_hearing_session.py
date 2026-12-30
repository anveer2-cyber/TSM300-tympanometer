import pytest

from tsm300.hearing import protocol as p
from tsm300.hearing.samples import DEMO_SERIAL, demo_memory, tonal
from tsm300.hearing.session import ANSWERED, Session, SessionError, fingerprint
from tsm300.hearing.simulator import Behaviour, Memory, SimulatedAudiometer


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Timed:
    """The simulated device with time passing whenever it has nothing to say (a read timeout)."""

    def __init__(self, device, clock: Clock, step: float = 0.5) -> None:
        self.device, self.clock, self.step = device, clock, step

    def read(self) -> bytes:
        data = self.device.read()
        if not data:
            self.clock.now += self.step
        return data

    def write(self, data: bytes) -> None:
        self.device.write(data)

    def close(self) -> None:
        self.device.close()


def session_with(behaviour: Behaviour = None, memory: Memory = None):
    clock = Clock()
    device = SimulatedAudiometer(memory or demo_memory(), behaviour)
    log = []
    return Session(Timed(device, clock), usb=True, clock=clock, log=lambda d, b: log.append((d, b))), device, log


def test_identify_sends_the_makers_bytes_and_reads_the_serial():
    session, device, _ = session_with()
    assert session.identify() == DEMO_SERIAL
    assert device.received[0] == bytes.fromhex("4b43001016040100000000000000136b")
    assert device.received[0] == p.identify(usb=True)


def test_download_groups_tests_under_their_patients():
    session, device, _ = session_with()
    session.identify()
    result = session.download()
    assert result.finished and result.serial == DEMO_SERIAL
    assert [g.patient.number for g in result.groups] == ["1", "2", "3"]
    assert [type(t).__name__ for t in result.groups[0].tests] == ["ToneAudiogram", "SpeechAudiogram"]
    assert result.groups[2].tests[0].high_frequency
    assert [c[4] for c in device.received] == [p.SYNC, p.SYNC, p.GET_ALL]
    assert not device.refused
    second = result.groups[1]
    assert second.tests[0].curve("Ac", "L").at(500).level == -10
    assert second.tests[0].curve("AcM", "L") is None
    assert second.tests[1].srt_of("SpkrA", "R") == 40


def test_old_tests_are_told_apart_from_new_ones():
    session, device, _ = session_with()
    session.identify()
    first = session.download()
    seen = {fingerprint(t) for t in first.tests}
    device.memory.add(4, "견본", "라", "01/01/1990", "F", [tonal({"Ac R": ({1000: 25}, None)}, serial=DEMO_SERIAL)])
    second = session.download()
    new = second.new_since(seen)
    assert len(new) == 1 and new[0][0].patient.number == "4"


@pytest.mark.parametrize("behaviour", [
    Behaviour(answer_identification="ACK"),
    Behaviour(answer_identification="KI+ACK"),
    Behaviour(ack_at_end=False),
    Behaviour(chunk=7),
    Behaviour(chunk=512),
    Behaviour(noise_before=b"\x00\x00\xff"),
    Behaviour(ignore_length_field=False),
])
def test_download_copes_with_other_device_behaviour(behaviour):
    session, device, _ = session_with(behaviour)
    if behaviour.answer_identification == "ACK":
        with pytest.raises(SessionError):
            session.identify()
    else:
        session.identify()
    result = session.download()
    assert len(result.tests) == 5
    assert result.finished == behaviour.ack_at_end
    assert not device.refused


def test_a_test_sent_unasked_is_not_lost():
    session, device, _ = session_with(Behaviour(unasked_test=True))
    session.identify()
    result = session.download()
    assert len(result.tests) == 5  # the pushed copy and the memory's own are kept once
    assert len({fingerprint(t) for t in result.tests}) == 5 and result.repeats == 1


def test_two_patients_of_the_device_with_the_very_same_values_are_two_tests():
    """Found reviewing the whole program (2026-12-30): the second patient's test was taken for
    the first one's sent again and dropped, and that patient was not listed at all."""
    same = {"Ac R": ({500: 10, 1000: 10, 2000: 10, 4000: 10}, {}), "Ac L": ({500: 10, 1000: 10, 2000: 10, 4000: 10}, {})}
    memory = Memory(serial=DEMO_SERIAL)
    memory.add(1, "견본", "가", "02/01/1960", "M", [tonal(same, serial=DEMO_SERIAL)])
    memory.add(2, "견본", "나", "03/02/1970", "F", [tonal(same, serial=DEMO_SERIAL)])
    memory.add(1, "견본", "가", "02/01/1960", "M", [tonal(same, serial=DEMO_SERIAL)])     # the first one's, sent again
    counted = []
    session, _, _ = session_with(memory=memory)
    session.identify()

    result = session.download(progress=counted.append)

    assert [(group.patient.number, len(group.tests)) for group in result.groups] == [("1", 1), ("2", 1)]
    assert result.repeats == 1 and counted == [1, 2]
    assert len({fingerprint(test) for test in result.tests}) == 1                          # the same values all the same


def test_empty_memory():
    session, _, _ = session_with(memory=Memory())
    session.identify()
    result = session.download()
    assert result.finished and result.tests == []


def test_no_answer():
    clock = Clock()

    class Silent:
        def read(self):
            clock.now += 0.5
            return b""

        def write(self, data):
            pass

        def close(self):
            pass

    with pytest.raises(SessionError):
        Session(Silent(), clock=clock).identify()


def test_close_says_goodbye_and_closes():
    session, device, _ = session_with()
    session.close()
    assert device.received[-1][4] == p.NACK and device.closed


class Talkative:
    """A device still finishing when the PC is done, and answering the goodbye."""

    def __init__(self, clock: Clock, before: bytes, after: bytes) -> None:
        self.clock, self.later, self.after = clock, [before], after
        self.written, self.closed = [], False

    def read(self) -> bytes:
        if self.closed:
            raise OSError("read after close")
        if self.later:
            return self.later.pop(0)
        self.clock.now += 0.5
        return b""

    def write(self, data: bytes) -> None:
        self.written.append(bytes(data))
        if data[4] == p.NACK:
            self.later.append(self.after)

    def close(self) -> None:
        self.closed = True


def test_close_lets_the_device_finish_and_hears_its_last_words_before_letting_go():
    """As the maker's program, whose window says goodbye long after the download and reads on a
    moment: nothing the device says at the end is left unread, and none of it is answered."""
    clock, log = Clock(), []
    last_test = tonal({"Ac R": ({1000: 40}, {})}, serial=DEMO_SERIAL)
    farewell = p.command(p.ACK)
    link = Talkative(clock, last_test, farewell)

    Session(link, clock=clock, log=lambda d, b: log.append((d, b))).close()

    assert log == [("<DEV", last_test), ("PC>", p.command(p.NACK)), ("<DEV", farewell)]
    assert link.written == [p.command(p.NACK)] and link.closed
    assert clock.now >= 2 * 1.0                                  # a quiet second before and after


def test_close_without_goodbye_still_lets_the_device_finish_and_sends_nothing():
    clock = Clock()
    link = Talkative(clock, p.command(p.ACK), b"")
    Session(link, clock=clock).close(goodbye=False)
    assert link.written == [] and link.closed and not link.later


def test_closing_a_device_that_never_stops_talking_still_ends():
    clock = Clock()

    class Chatty:
        closed = False

        def read(self):
            clock.now += 0.1
            return p.command(p.PING)

        def write(self, data):
            pass

        def close(self):
            self.closed = True

    link = Chatty()
    Session(link, clock=clock).close()
    assert link.closed and clock.now <= 2 * 4 * 1.0 + 1


def test_everything_sent_and_received_is_logged():
    session, _, log = session_with()
    session.identify()
    session.download()
    sent = b"".join(b for d, b in log if d == "PC>")
    got = b"".join(b for d, b in log if d == "<DEV")
    assert sent.count(b"KC") == 3
    assert got.count(DEMO_SERIAL.encode()) >= 6


# --- the clinic's R27A, 2026-12-10 -------------------------------------------------------------
# It answered every identification with an ack and then its serial number, a byte at a time, so
# the second identification's ack came only after "get all". That ack was taken for "that was
# everything": the download ended with no test, and its test went by unread while closing.

R27A = "R27A21C000555"  # made up


def r27a_memory() -> Memory:
    memory = Memory(serial=R27A)
    memory.add_without_patient([tonal({"Ac R": ({500: 20, 1000: 20, 2000: 20}, None)}, serial=R27A)])
    return memory


def test_a_late_answer_to_the_identification_is_not_taken_for_the_end_of_the_download():
    session, device, _ = session_with(Behaviour(answer_identification="ACK then KI", chunk=1, protocol_version=4),
                                      r27a_memory())
    assert session.connect() == ANSWERED
    result = session.download()
    assert len(result.tests) == 1 and result.finished and result.serial == R27A
    assert device.test_acks == 1  # a test with no device patient is answered with KC 07, as the maker does


class Script:
    """A device whose answer to each command is written out byte for byte, handed over one byte per read."""

    def __init__(self, clock: Clock, answers: dict[int, bytes]) -> None:
        self.clock, self.answers = clock, answers
        self.out = bytearray()
        self.written: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.written.append(bytes(data))
        self.out += self.answers.get(data[4], b"")

    def read(self) -> bytes:
        if not self.out:
            self.clock.now += 0.5
            return b""
        byte = bytes(self.out[:1])
        del self.out[:1]
        return byte

    def close(self) -> None:
        pass


def ack(value: int) -> bytes:
    return p.frame(p.KIND_COMMAND, bytes([p.ACK, value]).ljust(10, b"\x00"))


def test_tests_that_come_after_the_end_signal_are_kept():
    clock = Clock()
    test = tonal({"Ac R": ({1000: 30}, None)}, serial=R27A)
    serial = p.frame(p.KIND_IDENTIFICATION, R27A.encode("ascii") + b"\x00")
    link = Script(clock, {p.SYNC: serial, p.GET_ALL: ack(0) + test + ack(0)})
    session = Session(link, clock=clock)
    session.identify()
    result = session.download()
    assert len(result.tests) == 1 and result.finished


def test_an_ack_with_the_protocol_version_after_get_all_is_not_the_end():
    clock = Clock()
    test = tonal({"Ac R": ({1000: 30}, None)}, serial=R27A)
    serial = p.frame(p.KIND_IDENTIFICATION, R27A.encode("ascii") + b"\x00")
    # the ack answering the identification comes late, then a long pause, then the tests
    link = Script(clock, {p.SYNC: serial, p.GET_ALL: ack(4) + test + ack(0)})
    session = Session(link, clock=clock)
    session.identify()
    result = session.download()
    assert len(result.tests) == 1 and result.finished
