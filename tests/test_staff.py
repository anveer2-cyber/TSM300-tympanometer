"""Who did the test and in which room: the presets kept beside the settings and the memo's first line."""

import json

from tsm300 import staff
from tsm300.staff import Examiner, Staff


def test_the_line_says_who_and_where_and_is_read_back_from_the_memo():
    assert staff.line("KMJ", "2검사실") == "검사자: KMJ · 검사실: 2검사실"
    assert staff.line("KMJ", "") == "검사자: KMJ"
    assert staff.line("", "2검사실") == "검사실: 2검사실"
    assert staff.line("", "") == ""
    assert staff.split("검사자: KMJ · 검사실: 2검사실\n왼쪽 귀 재검") == ("KMJ", "2검사실", "왼쪽 귀 재검")
    assert staff.split("검사실: 2") == ("", "2", "")
    assert staff.split("검사자:KMJ·검사실:2") == ("KMJ", "2", "")
    assert staff.split("왼쪽 귀 재검\n검사자: KMJ") == ("", "", "왼쪽 귀 재검\n검사자: KMJ")  # only the first line
    assert staff.split("") == ("", "", "")


def test_choosing_again_replaces_the_line_and_leaves_the_rest_of_the_memo_alone():
    memo = staff.join("KMJ", "1검사실", "왼쪽 귀 재검\n둘째 줄")
    assert memo == "검사자: KMJ · 검사실: 1검사실\n왼쪽 귀 재검\n둘째 줄"
    short, room, rest = staff.split(memo)
    assert staff.join("LSJ", room, rest) == "검사자: LSJ · 검사실: 1검사실\n왼쪽 귀 재검\n둘째 줄"
    assert staff.join("", "", rest) == "왼쪽 귀 재검\n둘째 줄"
    assert staff.join("KMJ", "", "") == "검사자: KMJ"


def test_a_short_form_is_offered_from_the_name():
    assert staff.suggest_short("김민지") == "KMJ"
    assert staff.suggest_short("이수진") == "LSJ"
    assert staff.suggest_short("박지은") == "PJE"
    assert staff.suggest_short("최윤아") == "CYA"
    assert staff.suggest_short("오은영") == "OEY"
    assert staff.suggest_short("Anna Kim") == "AK"


def test_presets_are_added_corrected_and_removed_in_place():
    presets = Staff().with_examiner("김민지", "KMJ").with_examiner("이수진", "LSJ")
    assert presets.with_examiner("김민지", "MJ", replacing="KMJ").examiners == (
        Examiner("김민지", "MJ"), Examiner("이수진", "LSJ"))
    assert presets.with_examiner("김민정", "KMJ").examiners == (Examiner("김민정", "KMJ"), Examiner("이수진", "LSJ"))
    assert presets.without_examiner("KMJ").examiners == (Examiner("이수진", "LSJ"),)
    rooms = Staff().with_room("1검사실").with_room("2검사실").choosing_room("2검사실")
    assert rooms.with_room("청력실", replacing="2검사실") == Staff((), ("1검사실", "청력실"), "청력실")
    assert rooms.without_room("2검사실") == Staff((), ("1검사실",), "")
    assert Staff().with_examiner("김:민지", "K·M J\n").examiners == (Examiner("김:민지", "K M J"),)  # fit for the line


def test_presets_are_kept_beside_the_settings_with_a_backup(tmp_path):
    presets = Staff().with_examiner("김민지", "KMJ").with_room("2검사실").choosing_room("2검사실")
    staff.save(presets, tmp_path)
    assert staff.load(tmp_path) == presets
    staff.save(presets.with_room("1검사실"), tmp_path)
    (tmp_path / staff.FILE_NAME).write_text("{ damaged", encoding="utf-8")
    assert staff.load(tmp_path) == presets                    # the save before
    assert staff.load(tmp_path / "none") == Staff()
    (tmp_path / staff.FILE_NAME).write_text(json.dumps(
        {"examiners": [{"name": "김민지", "short": "KMJ"}, {"name": "김민정", "short": "KMJ"}, "?"],
         "rooms": ["1검사실", "1검사실"], "room": "3검사실"}), encoding="utf-8")
    assert staff.load(tmp_path) == Staff((Examiner("김민지", "KMJ"),), ("1검사실",), "")
