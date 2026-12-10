"""Waiting on the serial port and saving each measurement the moment the device sends it."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable

import serial

from . import __version__
from . import settings as settings_file
from .clinic import Clinic
from .console import Console, choose_port, open_port
from .patient import Patient
from .protocol import Corrupt, EarResult, Measurement, PowerOn, StreamDecoder
from .report import prepare
from .store import free_stem, save_result

NO_CLINIC = "결과지에 병원 이름이 인쇄되지 않습니다. 창을 열어 [설정] → 병원 정보에 넣어 주세요."
STALE_AFTER = 3.0
RETRY_AFTER = 5.0

READY = """\
검사 결과를 기다리는 중입니다.
  장비에서 검사를 마친 뒤 -> 키(오른쪽 화살표)를 누르면 바로 저장됩니다.
  (장비 설정: MENU -> Right key -> TRANSMIT)
끝내려면 Ctrl+C 를 누르세요.
"""


def describe_ear(name: str, ear: EarResult | None) -> str:
    if ear is None:
        return f"  {name}: 측정 없음"
    reflex = f", 반사 {len(ear.reflexes)}개 주파수" if ear.reflexes else ""
    return (
        f"  {name}: 압력 {ear.middle_ear_pressure} daPa, 용적 {ear.ear_volume:.2f} ml, "
        f"컴플라이언스 {ear.compliance:.2f} ml, 폭 {ear.width} daPa{reflex}"
    )


def read_events(ser, stop: Callable[[], bool] = lambda: False,
                clock: Callable[[], float] = time.monotonic):
    """Yields Measurement, PowerOn and Corrupt events from the port until ``stop()`` is true."""
    decoder = StreamDecoder()
    last_data = clock()
    while not stop():
        data = ser.read(ser.in_waiting or 1)
        if data:
            last_data = clock()
            yield from decoder.feed(data)
        elif decoder.pending and clock() - last_data > STALE_AFTER:
            yield from decoder.flush()


class Listener:
    """Feeds received bytes to the decoder and acts on what comes out."""

    def __init__(self, console: Console, directory: Path, show: bool = False,
                 now: Callable[[], datetime] = datetime.now, patient: Patient = Patient(), note: str = "",
                 clinic: Clinic = Clinic(), tested_at: datetime | None = None) -> None:
        self.saved: list[Path] = []
        self._console = console
        self._directory = directory
        self._show = show
        self._now = now
        self._patient = patient
        self._note = note
        self._clinic = clinic
        self._tested_at = tested_at

    def run(self, ser, stop: Callable[[], bool] = lambda: False,
            clock: Callable[[], float] = time.monotonic) -> None:
        for event in read_events(ser, stop, clock):
            self.handle([event])

    def handle(self, events: list) -> None:
        for event in events:
            if isinstance(event, Measurement):
                self._measurement(event)
            elif isinstance(event, PowerOn):
                self._console.say(f"장비 켜짐: {event.model} (KEY {event.key})")
            elif isinstance(event, Corrupt):
                self._corrupt(event)

    def _measurement(self, measurement: Measurement) -> None:
        received_at = self._now()
        self._console.say(f"\n[{received_at:%H:%M:%S}] 검사 수신 (ID {measurement.memory_id})")
        if measurement.left is None and measurement.right is None:
            self._console.say("  이 ID 에는 저장된 검사가 없습니다. 검사 후 다시 전송해 주세요.")
            return
        self._console.say(describe_ear("오른쪽", measurement.right))
        self._console.say(describe_ear("왼쪽", measurement.left))
        if measurement.unknown:
            self._console.say(f"  알 수 없는 항목: {', '.join(sorted(measurement.unknown))}")
        sheet = save_result(measurement, self._directory, received_at, self._patient, self._note,
                            tested_at=self._tested_at, clinic=self._clinic)
        self.saved.append(sheet)
        self._console.say(f"  저장: {sheet.resolve()}")
        if self._show:
            open_file(sheet)

    def _corrupt(self, event: Corrupt) -> None:
        received_at = self._now()
        self._directory.mkdir(parents=True, exist_ok=True)
        stem = free_stem(self._directory, received_at.strftime("corrupt_%Y%m%d_%H%M%S"))
        (self._directory / f"{stem}.bin").write_bytes(event.data)
        self._console.say(f"\n[{received_at:%H:%M:%S}] 전송을 해독하지 못했습니다 ({event.reason}).")
        self._console.say("  장비에서 -> 키를 다시 눌러 주세요.")


def run(args, console: Console, port_opener=open_port, sleep: Callable[[float], None] = time.sleep) -> int:
    console.say(f"TSM-300 결과 수신 v{__version__}\n")
    port = args.port or choose_port(console)[0]
    if not port:
        return 1
    clinic = settings_file.load().clinic
    if not clinic.name:
        console.say(NO_CLINIC)
    listener = Listener(console, Path(args.out), show=args.show, clinic=clinic)
    try:
        prepare()
        while True:
            try:
                ser = port_opener(port, args.baud)
            except serial.SerialException as error:
                console.say(f"{port} 포트를 열 수 없습니다: {error}")
                console.say(f"다른 프로그램이 쓰고 있지 않은지 확인해 주세요. {RETRY_AFTER:.0f}초 뒤 다시 시도합니다.")
                sleep(RETRY_AFTER)
                continue
            console.say(f"{port} / {args.baud} bps 연결됨. 저장 폴더: {Path(args.out).resolve()}")
            console.say(READY)
            try:
                listener.run(ser)
            except serial.SerialException as error:
                console.say(f"\n포트 연결이 끊겼습니다: {error}")
                console.say(f"{RETRY_AFTER:.0f}초 뒤 다시 연결합니다.")
            finally:
                ser.close()
            sleep(RETRY_AFTER)
    except KeyboardInterrupt:
        console.say("\n종료합니다.")
    return 0


def decode_files(paths: list[str], directory: Path, console: Console, patient: Patient = Patient(),
                 note: str = "", now: Callable[[], datetime] = datetime.now, clinic: Clinic = Clinic(),
                 tested_at: datetime | None = None) -> int:
    """Decodes saved raw transmissions, as if the device had just sent them. Returns 1 when a file cannot be read."""
    if not clinic.name:
        console.say(NO_CLINIC)
    listener = Listener(console, directory, now=now, patient=patient, note=note, clinic=clinic, tested_at=tested_at)
    failed = False
    for path in paths:
        console.say(f"\n{path}")
        decoder = StreamDecoder()
        try:
            events = decoder.feed(Path(path).read_bytes()) + decoder.flush()
        except OSError as error:
            console.say(f"  파일을 읽지 못했습니다: {error}")
            failed = True
            continue
        if not events:
            console.say("  검사 데이터를 찾지 못했습니다.")
        listener.handle(events)
    return 1 if failed else 0


def open_file(path: Path) -> None:
    if hasattr(os, "startfile"):
        os.startfile(path)
    else:
        webbrowser.open(path.resolve().as_uri())


def show_in_folder(path: Path) -> None:
    """Opens the folder holding ``path`` with it picked out. On Windows a window already showing
    that folder is used again rather than a new one opened each time; the window is opened on a
    thread of its own, since Explorer may take a moment to answer."""
    path = Path(os.path.abspath(path))
    if sys.platform == "win32":
        threading.Thread(target=_select_in_explorer, args=(path,), daemon=True).start()
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        open_file(path.parent)


def _select_in_explorer(path: Path) -> None:
    try:
        import ctypes

        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        shell32.ILCreateFromPathW.restype = ctypes.c_void_p
        shell32.ILCreateFromPathW.argtypes = [ctypes.c_wchar_p]
        shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_ulong]
        shell32.ILFree.argtypes = [ctypes.c_void_p]
        ole32.CoInitialize(None)
        item = shell32.ILCreateFromPathW(str(path))
        if not item:
            raise OSError(f"찾을 수 없는 파일: {path}")
        try:
            if shell32.SHOpenFolderAndSelectItems(item, 0, None, 0) != 0:
                raise OSError("탐색기가 폴더를 열지 못했습니다")
        finally:
            shell32.ILFree(item)
            ole32.CoUninitialize()
    except Exception:  # an older Windows, or a shell that would not: Explorer is asked directly
        try:
            subprocess.Popen(f'explorer /select,"{path}"')
        except OSError:
            pass
