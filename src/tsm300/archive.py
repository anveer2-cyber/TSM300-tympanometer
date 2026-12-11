"""The tidy copy of finished results on this PC, in folders and under names a person looks a patient up by.

Every result is saved the moment it arrives, under the time it arrived (see ``store``). That
keeps anything from being lost, but a folder of timestamps is no place to look a patient up.
Filing a result puts a copy of its sheet and of its raw data where a person would look.

A hearing test goes where the audiometer's own program (MDS) puts its sheets, a folder a year
and the test date, name and chart number for a name, so that the clinic finds this program's
sheets beside the earlier ones. The raw data goes in the year's ``원자료`` folder:

    보관/2026년 청력검사/261210홍길동(00512).jpg          the sheet
    보관/2026년 청력검사/원자료/261210홍길동(00512).json  the values and curves
    보관/2026년 청력검사/원자료/261210홍길동(00512).bin   what the device sent

A tympanogram is filed the same way, in a year's folder of its own:

    보관/2026년 임피던스검사/261210홍길동(00512).jpg
    보관/2026년 임피던스검사/원자료/261210홍길동(00512).json
    보관/2026년 임피던스검사/원자료/261210홍길동(00512).bin

Earlier versions filed a tympanogram, and until 0.13 a hearing test, in a folder a month and a
folder a day (``보관/2026-11/2026-11-26/00512_홍길동_1430.*``). Such a copy moves to its year's
folder when its result is filed again or brought up to date.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from .patient import Patient
from .store import (
    HEARING, HEARING_FOLDER, RAW_FOLDER, TYMP_FOLDER, YEAR_FOLDER, copy_files, exam_of, note_in_record, put_in_place,
)

FOLDER = "보관"
_UNFINISHED = "~"


def archive_directory(results: Path, chosen: str = "") -> Path:
    """The archive folder: the one ``chosen`` in the settings, or ``보관`` inside the results folder."""
    return Path(chosen.strip()) if chosen.strip() else results / FOLDER


def file_result(sheet: Path, root: Path, patient: Patient, tested_at: datetime, earlier: str = "") -> str:
    """Copies the result's sheet and raw data into the archive under ``root`` and returns the
    full path of the copy, without a suffix.

    ``earlier`` is where this result was filed before. That copy is replaced, and removed
    when the new copy belongs elsewhere: the patient or the test date has changed, or the
    archive folder itself. Raises OSError when the copy cannot be made; an earlier copy is
    then still as it was.
    """
    record = json.loads(sheet.with_suffix(".json").read_text(encoding="utf-8"))
    root = Path(os.path.abspath(root))
    kind = HEARING_FOLDER if exam_of(record) == HEARING else TYMP_FOLDER
    folder, name = root / f"{tested_at:%Y}년 {kind}", f"{tested_at:%y%m%d}{patient.sheet_file_name()}"
    before = Path(earlier) if earlier else None
    name = _free_name(folder, name, before, sheet.name)
    where = str(folder / name)
    record.update(filed=where, filed_from=os.path.abspath(sheet))
    final = copy_files(folder / name)
    for path in final.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = {suffix: path.with_name(f"{_UNFINISHED}{path.name}") for suffix, path in final.items()}
    try:
        shutil.copyfile(sheet, unfinished[".jpg"])
        unfinished[".json"].write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        shutil.copyfile(sheet.with_suffix(".bin"), unfinished[".bin"])
        moved = before is not None and before != folder / name
        put_in_place(unfinished, final, filed_sheet(earlier) if moved else None)
        if moved:
            _remove_if_empty(*_folders_of(before))
    finally:
        for path in unfinished.values():
            try:
                path.unlink()
            except OSError:
                pass
    return where


def refresh_copy(sheet: Path) -> None:
    """Brings the tidy copy of a result up to date with the result, going by what its record
    says of where the copy is, and tells the record when the copy has moved (filed by date by
    an earlier version, say). Does nothing for a result that has no copy. Raises OSError or
    ValueError when the copy cannot be brought up to date."""
    record = json.loads(sheet.with_suffix(".json").read_text(encoding="utf-8"))
    filed = str(record.get("filed") or "")
    if not filed:
        return
    tested_at = datetime.fromisoformat(str(record.get("tested_at") or record["received_at"]))
    saved = record.get("patient")
    patient = Patient.from_dict(saved if isinstance(saved, dict) else {})
    where = file_result(sheet, _root_of(Path(filed)), patient, tested_at, filed)
    if where != filed:
        note_in_record(sheet, filed=where)


def filed_sheet(where: str) -> Path:
    """The sheet of the tidy copy filed at ``where``."""
    return Path(f"{where}.jpg")


def _root_of(where: Path) -> Path:
    """The archive folder a copy was filed under at ``where``."""
    return where.parent.parent if YEAR_FOLDER.fullmatch(where.parent.name) else where.parent.parent.parent


def _folders_of(where: Path) -> tuple[Path, ...]:
    """The folders made for a copy filed at ``where``, innermost first; the archive folder itself is not one."""
    if YEAR_FOLDER.fullmatch(where.parent.name):
        return where.parent / RAW_FOLDER, where.parent
    return where.parent, where.parent.parent


def _free_name(folder: Path, name: str, before: Path | None, origin: str) -> str:
    """``name``, or ``name_2``, ``name_3``... when another result is already filed under it.

    A copy already there is this result's own when it is the one filed ``before``, or when
    its record names a sheet called ``origin`` as the one it was made from: after the
    folders have been moved to another place, that is all there is to know it by.
    """
    candidate, number = name, 1
    while folder / candidate != before and _is_anothers(folder / candidate, origin):
        number += 1
        candidate = f"{name}_{number}"
    return candidate


def _is_anothers(copy: Path, origin: str) -> bool:
    """Whether files are filed at ``copy`` and belong to another result than the one called ``origin``."""
    files = copy_files(copy)
    if not any(path.exists() for path in files.values()):
        return False
    try:
        made_from = json.loads(files[".json"].read_text(encoding="utf-8")).get("filed_from")
    except (OSError, ValueError, AttributeError):
        return True
    return not made_from or Path(str(made_from).replace("\\", "/")).name != origin


def _remove_if_empty(*folders: Path) -> None:
    """Takes away the folders that a moved copy has left with nothing in them."""
    for folder in folders:
        try:
            folder.rmdir()
        except OSError:
            return
