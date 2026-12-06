"""The hearing result sheet as a file, laid out as the clinic's sheets from the maker's program."""

from datetime import date, datetime

import numpy as np
from PIL import Image

from tsm300 import __version__
from tsm300.clinic import Clinic
from tsm300.hearing import protocol as p
from tsm300.hearing import sheet
from tsm300.hearing.record import HearingResult, Part, Tinnitus
from tsm300.hearing.samples import DEMO_SERIAL, SILENT, hf, practice_memory, speech, tonal
from tsm300.patient import Patient

WHEN = datetime(2026, 11, 27, 10, 30)
HONG = Patient("00512", "홍길동", "남", date(1960, 1, 2))
LONG_MEMO = "보청기 착용 전 · 후 비교. 오른쪽 귀는 지난번보다 조금 나빠짐. " * 6


def practice_result():
    patient_packet, tests = practice_memory().groups[-1]
    patient = p.device_patient(p.parse_frame(patient_packet))
    decoded = [p.parse_packet(test) for test in tests]
    return HearingResult(tuple(Part(test, patient, aided=index >= 2) for index, test in enumerate(decoded)))


def everything_at_once():
    """More than any sheet should ever hold: every row, every masking row, speech and high frequencies."""
    every = {name: ({250: 40, 500: 45, 1000: 55, 2000: 65, 4000: 75, 8000: 85}, {500: 60, 1000: 65})
             for name in ("Ac R", "Bc R", "Spkr R", "SpkrA R", "AcU R", "Ac L", "Bc L", "Spkr L", "SpkrA L", "AcU L")}
    every["AcM R"] = every["AcM L"] = ({1000: 70}, {1000: 50})
    tone = p.parse_packet(tonal(every, serial=DEMO_SERIAL, with_mcl=True))
    words = p.parse_packet(speech({"Ac R": [(60, 44, 50)], "Ac L": [(60, 44, 50)]}, srt={"Ac R": 55},
                                  serial=DEMO_SERIAL, long_form=True, answers=True, correct={"Ac R": [11]}))
    high = p.parse_packet(hf({"Ac R": ({8000: 20, 16000: 70}, {8000: 50}), "Spkr R": ({8000: 20}, {}),
                              "Ac L": ({8000: 15}, {})}, serial=DEMO_SERIAL))
    return HearingResult((Part(tone), Part(words), Part(high)))


def texts(figure) -> list[tuple[float, float, str]]:
    """(x, y, text) of everything written on a drawn sheet, in the clinic's sheets' pixels."""
    return [(*item.get_position(), item.get_text()) for item in figure.axes[0].texts]


def written(figure, text: str) -> list[tuple[float, float]]:
    return [(x, y) for x, y, said in texts(figure) if said == text]


def test_sheet_is_an_upright_a4_jpeg_at_print_resolution(tmp_path):
    path = tmp_path / "sheet.jpg"

    sheet.render(practice_result(), path, WHEN, HONG, "보청기 착용 전 · 후", Clinic("바른이비인후과", "부산", "051-000-0000"))

    assert path.read_bytes()[:2] == b"\xff\xd8"
    with Image.open(path) as image:
        assert image.format == "JPEG" and image.size == (2480, 3508)
        assert tuple(round(value) for value in image.info["dpi"]) == (300, 300)


def test_sheet_can_be_drawn_without_patient_or_clinic(tmp_path):
    path = tmp_path / "sheet.png"
    sheet.render(HearingResult((Part(p.parse_packet(hf({"Ac R": ({8000: 20}, {})}))),)), path, WHEN)
    with Image.open(path) as image:
        assert image.size == (2480, 3508)


def test_the_fixed_parts_lie_where_the_clinics_sheets_have_them(tmp_path):
    """Measured on the clinic's sheets (796 × 1125 px): the ears' bars, the header's rule, the foot's rule."""
    path = tmp_path / "sheet.png"
    sheet.render(practice_result(), path, WHEN, HONG)
    with Image.open(path) as image:
        page = np.asarray(image.convert("RGB").resize((796, 1125), Image.LANCZOS)).astype(int)

    def near(x, y, colour, slack=30):
        return all(abs(a - b) <= slack for a, b in zip(page[y, x], colour))

    assert near(100, 488, (128, 0, 0)) and near(700, 491, (0, 0, 128))       # threshold tables' RIGHT, LEFT
    assert near(300, 119, (192, 192, 192), 40) and near(300, 1034, (192, 192, 192), 40)
    assert near(0, 500, (0, 0, 0), 60)                                        # the frame round the page


def test_the_patient_box_holds_what_the_makers_did():
    figure = sheet.draw(practice_result(), WHEN, HONG, "", Clinic("바른이비인후과", "부산", "051-000-0000"))

    for title in ("Patient", "Birth Date", "Address", "Zip Code", "City", "Province", "Patient ID", "Date"):
        assert written(figure, title)
    assert written(figure, "홍길동") and written(figure, "00512")
    assert written(figure, "02/01/1960") and written(figure, "(66)") and written(figure, "27/11/2026")
    assert written(figure, "바른이비인후과")[0][0] < 100                           # the clinic, top left


def test_dates_are_day_month_year_as_on_the_makers_sheets():
    assert sheet._day(date(2026, 2, 12)) == "12/02/2026"
    assert sheet._day(None) == ""


def test_the_threshold_tables_keep_the_makers_three_rows_and_add_only_what_was_measured():
    def rows(*names):
        curves = {name: ({1000: 40}, {}) for name in names}
        return sheet.table_rows(HearingResult((Part(p.parse_packet(tonal(curves, with_mcl=True))),)))

    assert rows("Ac R", "Bc R") == ["Ac", "Bc", "SpkrA"]
    assert rows("Ac R", "SpkrA L") == ["Ac", "Bc", "SpkrA"]
    assert rows("Ac R", "Spkr L") == ["Ac", "Bc", "Spkr"]                     # unaided takes the third row
    assert rows("Spkr R", "SpkrA R") == ["Ac", "Bc", "Spkr", "SpkrA"]
    assert rows("Ac R", "AcU R", "AcM L") == ["Ac", "Bc", "SpkrA", "AcU", "AcM"]
    assert sheet.table_rows(practice_result()) == ["Ac", "Bc", "Spkr", "SpkrA"]  # the aided test fills SPKR-A


def test_tables_show_levels_masking_and_the_averages_the_makers_way():
    figure = sheet.draw(practice_result(), WHEN, HONG)

    _, values, average, right = sheet.TONE_TABLES["R"][:4]
    weights = sorted(x for x, y in written(figure, "x2") if x < right)
    one_k = values + 4.5 * (average - values) / 13
    assert len(weights) == 2 and abs(weights[0] - one_k) < 1                  # under 1K and 2K, not a column off

    def averages(ear):
        _, _, average, right = sheet.TONE_TABLES[ear][:4]
        column = [(y, text) for x, y, text in texts(figure) if abs(x - (average + right) / 2) < 1 and y > 490]
        return [text for _, text in sorted(column) if text not in ("---", "PTA")]

    assert averages("R") == ["60", "50", "58", "34"]                          # AC, BC, SPKR, SPKR-A
    assert averages("L") == ["50", "40", "53", "36"]
    assert written(figure, "U")                                                # no response at the left 8K


def test_masking_cells():
    assert sheet._masking_text(None) == "---"
    assert sheet._masking_text(p.TonePoint(1000, 40)) == "---"
    assert sheet._masking_text(p.TonePoint(1000, 40, 65, True)) == "65"
    assert sheet._masking_text(p.TonePoint(1000, 90, None, False, True)) == "U"


def test_speech_shows_the_first_point_of_each_column_as_the_maker_does():
    figure = sheet.draw(practice_result(), WHEN, HONG)
    said = [text for _, _, text in texts(figure)]

    assert "11/25" in said and "14/25" in said and "21/25" in said             # AC R, SPKR R, SPKR-A R first points
    assert "19/25" not in said                                                 # AC R's best point is not the first


def test_a_sheet_that_holds_everything_still_ends_above_the_foot():
    layout = sheet.plan(everything_at_once(), LONG_MEMO)
    figure = sheet.draw(everything_at_once(), WHEN, HONG, LONG_MEMO)

    assert layout.squeeze < 1 and len(layout.note_lines) >= 2
    assert layout.note_first + (len(layout.note_lines) - 1) * layout.note_step <= sheet.CONTENT_BOTTOM
    foot = {"Signed by", "L = Level [dB HL]", "M = Masking [dB HL]", "A/W = Answers / Words", "% = Percentual",
            f"TSM300 v{__version__}"}
    body = [y for _, y, text in texts(figure) if text not in foot and not text.startswith(("MRS", "△", "A SPKR"))]
    assert max(body) <= sheet.CONTENT_BOTTOM
    assert sheet.plan(practice_result(), "보청기 착용 전 · 후").squeeze == 1


def test_a_short_memo_starts_where_the_clinics_notes_do():
    layout = sheet.plan(HearingResult(manual=True), "보청기 착용후")
    assert layout.note_lines == ["보청기 착용후"] and layout.note_first == sheet.NOTE_FIRST and layout.squeeze == 1


def test_the_key_names_only_the_symbols_the_makers_sheet_does_not_use():
    def key(result):
        figure = sheet.draw(result, WHEN)
        return next((text for x, y, text in texts(figure) if y > sheet.FOOTER and x < 100 and "=" not in text), "")

    plain = HearingResult((Part(p.parse_packet(tonal({"Ac R": ({1000: 30}, {}), "Bc L": ({1000: 20}, {1000: 50}),
                                                       "Spkr L": ({1000: 40}, {}),
                                                       "Ac L": ({4000: 90}, {4000: SILENT})}))),))
    assert key(plain) == ""
    assert key(practice_result()) == "A SPKR-A (aided)"
    full = key(everything_at_once())
    assert "A SPKR-A (aided)" in full and "U UCL" in full and "M MCL" in full and "△" in full
    tinnitus = HearingResult(manual=True).with_tinnitus(
        Tinnitus.of({("R", "pitch_hz"): "6000", ("R", "loudness_db"): "50"}))
    assert key(tinnitus) == "T Tinnitus"
