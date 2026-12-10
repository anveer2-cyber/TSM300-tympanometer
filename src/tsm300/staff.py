"""Who did the test and in which room, written as the first line of the memo.

The names and rooms are typed once and kept as presets beside the settings (``검사자.json``),
so that the next time they are a click. A name goes onto the sheet as its short form (``KMJ``);
the room chosen last is chosen again for the next result. The line is the room and the short
form alone, as the clinic writes them:

    2검사실, KMJ

and the rest of the memo follows it. The line is plain text in the memo, so it is printed,
saved and sent with the memo and can be corrected by hand like any of it. Having no labels, it
is told from the first line of an ordinary memo by the presets: its short form is an examiner's.
A line written by 0.14.0 (``검사자: KMJ · 검사실: 2검사실``) is still read, and written anew in
this form when it is changed.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import settings as settings_file

FILE_NAME = "검사자.json"
EXAMINER = "검사자"
ROOM = "검사실"
_SEPARATOR = ", "
_LABELLED = re.compile(rf"(?:{EXAMINER}:\s*(?P<short>[^·]*?))?\s*(?:·\s*)?(?:{ROOM}:\s*(?P<room>.*?))?\s*")
"""The line as 0.14.0 wrote it."""
_NOT_IN_A_PRESET = re.compile(r"[,·:\r\n\t]+")


@dataclass(frozen=True)
class Examiner:
    name: str
    short: str
    """What goes onto the sheet for them."""


@dataclass(frozen=True)
class Staff:
    examiners: tuple[Examiner, ...] = ()
    rooms: tuple[str, ...] = ()
    room: str = ""
    """The room chosen last, which is chosen again for the next result."""

    @property
    def in_use(self) -> bool:
        """Whether the clinic has put in any examiner: from then on a sheet does not leave
        (printed, filed, sent) before somebody has said who did the test."""
        return bool(self.examiners)

    def examiner(self, short: str) -> Examiner | None:
        return next((examiner for examiner in self.examiners if examiner.short == short), None)

    def with_examiner(self, name: str, short: str, replacing: str = "") -> Staff:
        """With the examiner added, or put in place of the one whose short form is ``replacing``
        (or is the same as theirs)."""
        added = Examiner(clean_name(name), clean(short))
        return Staff(_put(self.examiners, added, lambda kept: kept.short in (replacing or None, added.short)),
                     self.rooms, self.room)

    def without_examiner(self, short: str) -> Staff:
        return Staff(tuple(examiner for examiner in self.examiners if examiner.short != short), self.rooms, self.room)

    def with_room(self, room: str, replacing: str = "") -> Staff:
        """With the room added, or put in place of ``replacing``; chosen if that was the room chosen."""
        room = clean(room)
        chosen = room if replacing and self.room == replacing else self.room
        return Staff(self.examiners, _put(self.rooms, room, lambda kept: kept in (replacing or None, room)), chosen)

    def without_room(self, room: str) -> Staff:
        return Staff(self.examiners, tuple(kept for kept in self.rooms if kept != room),
                     "" if self.room == room else self.room)

    def choosing_room(self, room: str) -> Staff:
        return Staff(self.examiners, self.rooms, room)

    def to_dict(self) -> dict:
        return {"examiners": [{"name": examiner.name, "short": examiner.short} for examiner in self.examiners],
                "rooms": list(self.rooms), "room": self.room}

    @classmethod
    def from_dict(cls, saved: dict) -> Staff:
        examiners, shorts = [], set()
        for entry in saved.get("examiners") or []:
            if isinstance(entry, dict):
                name, short = clean_name(str(entry.get("name") or "")), clean(str(entry.get("short") or ""))
                if name and short and short not in shorts:
                    examiners.append(Examiner(name, short))
                    shorts.add(short)
        rooms = []
        for entry in saved.get("rooms") or []:
            room = clean(str(entry or ""))
            if room and room not in rooms:
                rooms.append(room)
        room = clean(str(saved.get("room") or ""))
        return cls(tuple(examiners), tuple(rooms), room if room in rooms else "")


def _put(items: tuple, item, replaces) -> tuple:
    """``items`` with ``item`` in place of the first one it ``replaces`` (and without the others it
    replaces), or after them all."""
    kept, placed = [], False
    for existing in items:
        if not replaces(existing):
            kept.append(existing)
        elif not placed:
            kept.append(item)
            placed = True
    return tuple(kept) if placed else (*kept, item)


@dataclass(frozen=True)
class StaffQuestion:
    """What the operator is asked before a sheet leaves: who did the test, and where."""
    short: str
    room: str
    action: str
    """What happens once it is answered: 출력, 인쇄, 보관, 보내기 or 저장."""
    about: str = ""
    """Whose sheet it is and of which test, as one line."""
    staff: Staff = field(default_factory=Staff)


def clean(text: str) -> str:
    """A short form or a room as it can stand in the memo's first line: one line, no ``,`` (which
    parts them there), ``·`` or ``:``."""
    return " ".join(_NOT_IN_A_PRESET.sub(" ", text).split())


def clean_name(text: str) -> str:
    return " ".join(text.split())


def line(short: str, room: str) -> str:
    """The memo's first line for this examiner and room: ``2검사실, KMJ``; empty when neither is known."""
    return _SEPARATOR.join(part for part in (room, short) if part)


def split(note: str, staff: Staff = Staff()) -> tuple[str, str, str]:
    """The examiner's short form and the room on the memo's first line, and the rest of the memo.

    The first line is taken for such a line when it is a short form of ``staff``'s examiners, one
    of its rooms, or a room and a short form after it (``2검사실, KMJ``), or when it is labelled as
    0.14.0 wrote it. Otherwise all of the memo is the rest."""
    first, _, rest = note.partition("\n")
    stripped = first.strip()
    if stripped.startswith((f"{EXAMINER}:", f"{ROOM}:")):
        found = _LABELLED.fullmatch(stripped)
        if found is not None:
            return (found["short"] or "").strip(), (found["room"] or "").strip(), rest
        return "", "", note
    parts = [part.strip() for part in stripped.split(",")]
    shorts = {examiner.short for examiner in staff.examiners}
    if len(parts) == 2 and parts[0] and parts[1] in shorts:
        return parts[1], parts[0], rest
    if len(parts) == 1 and parts[0] in shorts:
        return parts[0], "", rest
    if len(parts) == 1 and parts[0] and parts[0] in staff.rooms:
        return "", parts[0], rest
    return "", "", note


def join(short: str, room: str, rest: str) -> str:
    """A memo of this examiner and room above ``rest``."""
    first = line(short, room)
    if not first:
        return rest
    return f"{first}\n{rest}" if rest.strip() else first


def examiner_of(note: str, staff: Staff = Staff()) -> str:
    return split(note, staff)[0]


# --- the short form a name is offered -----------------------------------------------------------

_ONSETS = "KKNDDRMBBSS-JJCKTPH"
"""The first letter of each of Hangul's 19 initial consonants; ㅇ (-) goes by the vowel after it."""
_SILENT_ONSET = "AAYYEEYYOWWOYUWWWYEUI"
"""The first letter of each of the 21 vowels after a silent ㅇ."""
_SURNAMES = {"이": "L", "박": "P", "임": "L", "우": "W", "라": "R"}
"""Surnames whose usual spelling does not start as the plain romanisation would."""


def suggest_short(name: str) -> str:
    """A short form to offer for ``name``, which the operator may change: the first letter of
    each syllable's romanisation for a Korean name (김민지 → KMJ, 이수진 → LSJ), the initials
    of the words of another."""
    syllables = [character for character in name if "가" <= character <= "힣"]
    if syllables:
        letters = []
        for index, syllable in enumerate(syllables):
            if index == 0 and len(syllables) > 1 and syllable in _SURNAMES:
                letters.append(_SURNAMES[syllable])
                continue
            code = ord(syllable) - ord("가")
            onset, vowel = code // 588, (code % 588) // 28
            letters.append(_ONSETS[onset] if _ONSETS[onset] != "-" else _SILENT_ONSET[vowel])
        return "".join(letters)
    words = re.findall(r"[A-Za-z0-9]+", name)
    if len(words) == 1:
        return words[0][:3].upper()
    return "".join(word[0] for word in words).upper()


# --- the presets file ---------------------------------------------------------------------------

def load(directory: Path | None = None) -> Staff:
    """The presets, or none when there are none yet; the previous save when the file is damaged."""
    path = (directory or settings_file.settings_directory()) / FILE_NAME
    for candidate in (path, path.with_name(path.name + ".bak")):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return Staff.from_dict(data)
    return Staff()


def save(staff: Staff, directory: Path | None = None) -> None:
    """Writes the presets through a temporary file, keeping the previous save as a backup."""
    path = (directory or settings_file.settings_directory()) / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(staff.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
    if path.exists():
        os.replace(path, path.with_name(path.name + ".bak"))
    os.replace(part, path)
