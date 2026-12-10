"""Who did the test and in which room: the presets kept beside the settings and the memo's first line."""

import json

from tsm300 import staff
from tsm300.staff import Examiner, Staff


PRESETS = Staff().with_examiner("김민지", "KMJ").with_examiner("이수진", "LSJ").with_room("2검사실")


def test_the_line_is_the_room_and_the_examiners_short_form_and_is_read_back_by_the_presets():
    assert staff.line("KMJ", "2검사실") == "2검사실, KMJ"
    assert staff.line("KMJ", "") == "KMJ"
    assert staff.line("", "2검사실") == "2검사실"
    assert staff.line("", "") == ""
    assert staff.split("2검사실, KMJ\n왼쪽 귀 재검", PRESETS) == ("KMJ", "2검사실", "왼쪽 귀 재검")
    assert staff.split("청력실,LSJ", PRESETS) == ("LSJ", "청력실", "")      # a room not (or no longer) among them
    assert staff.split("KMJ", PRESETS) == ("KMJ", "", "")
    assert staff.split("2검사실", PRESETS) == ("", "2검사실", "")
    assert staff.split("", PRESETS) == ("", "", "")


def test_an_ordinary_first_line_of_a_memo_is_left_alone():
    for memo in ("왼쪽 귀 재검", "2검사실, 재검 필요", "재검, 다음 주\nKMJ", "KMJ 선생님 확인", "왼쪽 귀 재검\n2검사실, KMJ"):
        assert staff.split(memo, PRESETS) == ("", "", memo)
    assert staff.split("2검사실, KMJ") == ("", "", "2검사실, KMJ")      # with no presets, no line is known


def test_the_labelled_line_of_0_14_0_is_still_read():
    assert staff.split("검사자: KMJ · 검사실: 2검사실\n메모") == ("KMJ", "2검사실", "메모")
    assert staff.split("검사실: 2") == ("", "2", "")
    assert staff.split("검사자:KMJ·검사실:2") == ("KMJ", "2", "")
    short, room, rest = staff.split("검사자: KMJ · 검사실: 2검사실\n메모", PRESETS)
    assert staff.join(short, room, rest) == "2검사실, KMJ\n메모"                 # written anew in today's form


def test_choosing_again_replaces_the_line_and_leaves_the_rest_of_the_memo_alone():
    memo = staff.join("KMJ", "1검사실", "왼쪽 귀 재검\n둘째 줄")
    assert memo == "1검사실, KMJ\n왼쪽 귀 재검\n둘째 줄"
    short, room, rest = staff.split(memo, PRESETS)
    assert staff.join("LSJ", room, rest) == "1검사실, LSJ\n왼쪽 귀 재검\n둘째 줄"
    assert staff.join("", "", rest) == "왼쪽 귀 재검\n둘째 줄"
    assert staff.join("KMJ", "", "") == "KMJ"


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
    assert Staff().with_examiner("김:민지", "K,M·J\n").examiners == (Examiner("김:민지", "K M J"),)  # fit for the line
    assert Staff().with_room("2, 검사실").rooms == ("2 검사실",)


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
