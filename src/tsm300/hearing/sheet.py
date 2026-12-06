"""The hearing sheet, laid out as the clinic's sheets from the maker's program look.

The clinic has printed and filed its hearing tests from the maker's program for years, so this
sheet keeps that look: the same boxes, tables, colours and type in the same places, in English as
there. Positions are pixels of those sheets as the clinic keeps them, an A4 page of 796 × 1125 px
(96 dpi), measured on them; the sheet is drawn at 300 dpi.

What this program adds goes where the maker's sheet is empty or into rows of the same kind: the
clinic's name in the top left corner, soundfield thresholds without hearing aids and the
uncomfortable and most comfortable levels as rows of the threshold tables (only when measured),
high frequencies under the tinnitus table, a symbol key for symbols the maker's sheet does not
use, and the device and this program at the foot.

The audiogram symbols are the maker's: O and X for air conduction, < and > for bone conduction,
[ and ] for masked bone conduction, a loudspeaker for soundfield, and an arrow pointing down and
away for no response. Masked air conduction (△ □), soundfield with hearing aids (A), the
uncomfortable (U) and most comfortable (M) levels and the tinnitus match (T) are in the key.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import matplotlib
from matplotlib import font_manager
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle
from matplotlib.textpath import TextToPath

from .. import __version__
from ..clinic import Clinic
from ..patient import Patient
from ..report import _KOREAN_FONTS, DPI, PIXELS
from .protocol import HF_FREQUENCIES, TONE_FREQUENCIES
from .pta import METHODS
from .record import AVERAGED, TINNITUS_ITEMS, HearingResult

SHEET = (796.0, 1125.0)
"""The page in the clinic's sheets' pixels: everything below is placed in these."""
PIXEL_POINTS = 72 * 8.27 / SHEET[0]
"""One pixel of those sheets in points, for line widths."""
TEXT_PIXELS = SHEET[0] / 8.27 / 72
"""One point of type in those sheets' pixels."""

WHITE, BLACK = "#ffffff", "#000000"
DIM_GRAY, DARK_GRAY, LIGHT_GRAY, SILVER = "#696969", "#a9a9a9", "#d3d3d3", "#c0c0c0"
CHARCOAL, PALE_RULE, WHITE_SMOKE, PANE_EDGE = "#404040", "#e0e0e0", "#f5f5f5", "#c8c8c8"
MAROON, NAVY = "#800000", "#000080"
EAR_COLOURS = {"R": "#b0202a", "L": "#1c1a78"}
"""Curves and axes. The maker's program draws them pure red and blue, but on the clinic's sheets
(thin lines in JPEG pictures of the page) they have always looked this deep, and it is beside
those sheets that this one is read."""
MARK_COLOURS = {"R": "#d65c5c", "L": "#5c64c8"}
"""Symbols, as light as their thin strokes look on the clinic's sheets."""
LEVEL_COLOUR, MASKING_COLOUR, ANSWERS_COLOUR, PERCENT_COLOUR = "#6b8e23", "#ff8c00", "#dc143c", "#4169e1"
PTA_LABEL_COLOUR, PTA_COLOUR = "#8b4513", "#006400"
NONE = "---"

# --- the header ---------------------------------------------------------------------------------

HEADER_BOX = 397.5
"""The left edge of the patient box; its cells below are pixels from there."""
HEADER_ROWS = (28.9, 51.0, 73.2, 95.3, 117.4)
HEADER_CELLS = (
    # (row, left, right, title, field)
    (0, 0.0, 60.2, "Patient", None), (0, 60.2, 193.0, None, "name"), (0, 193.0, 269.4, "Birth Date", None),
    (0, 269.4, 343.6, None, "birth_date"), (0, 343.6, 370.6, None, "age"),
    (1, 0.0, 60.2, "Address", None), (1, 60.2, 370.6, None, None),
    (2, 0.0, 60.2, "Zip Code", None), (2, 60.2, 127.9, None, None), (2, 127.9, 162.0, "City", None),
    (2, 162.0, 253.4, None, None), (2, 253.4, 333.8, "Province", None), (2, 333.8, 370.6, None, None),
    (3, 0.0, 89.2, "Patient ID", None), (3, 89.2, 208.9, None, "chart_no"), (3, 208.9, 269.4, "Date", None),
    (3, 269.4, 370.6, None, "date"),
)
HEADER_RULE = 119.35
PAGE_LEFT, PAGE_RIGHT = 24.0, 768.5

# --- the audiograms -----------------------------------------------------------------------------

CHARTS = {
    # ear: title, its centre, the vertical axis, the end of the horizontal axis, 125 Hz, 12.5 kHz,
    # the right edge of the dB labels
    "R": ("Right Pure Tone Audiometry", 212.0, 60.0, 387.0, 78.5, 367.5, 52.0),
    "L": ("Left Pure Tone Audiometry", 580.5, 430.0, 755.0, 448.5, 735.5, 422.0),
}
CHART_TITLE = 141.5
PANE_TOP, PANE_BOTTOM = 160.0, 395.0
ZERO_DB = 176.5
DB_PIXELS = (PANE_BOTTOM - ZERO_DB) / 120
GRAPH_LABELS = (125, 250, 500, 1000, 2000, 4000, 8000, 12500)
LINE = 2.0
"""Curves and axes are 2 px wide."""
MARK = 1.5
"""Symbols are drawn 1.5 px wide."""
CURVE_ORDER = ("Ac", "Bc", "Spkr", "SpkrA", "AcU", "AcM")

# --- the threshold tables -----------------------------------------------------------------------

TONE_TABLES = {
    # ear: left, first value column, average column, right, foot of the average weights row
    # (top of the ear's bar), foot of the bar, row height
    "R": (24.0, 66.5, 391.5, 418.5, 479.5, 497.5, 17.17),
    "L": (418.5, 418.5, 743.5, 770.5, 481.5, 499.5, 17.33),
}
TONE_TABLE_TOP, FREQUENCY_ROW_FOOT = 438.0, 461.5
LABEL_SPLIT = 48.7
"""The right table's two label columns: what was measured (AC), then L and M."""
FREQUENCY_NAMES = ("125", "250", "500", "750", "1K", "1.5K", "2K", "3K", "4K", "6K", "8K", "10K", "12.5K")
WEIGHTS = {frequency: f"x{weight}" for frequency, weight in METHODS["6분법"]}
ROW_NAMES = {"Ac": "AC", "Bc": "BC", "Spkr": "SPKR", "SpkrA": "SPKR-|A", "AcU": "UCL", "AcM": "MCL"}
"""What the rows are called; | breaks the name onto a second line, as the maker's narrow cell does."""
ROW_NAME_SIZES = {"Ac": 6.25, "Bc": 6.25, "Spkr": 5.0, "SpkrA": 4.5, "AcU": 5.5, "AcM": 5.5}

# --- below them ---------------------------------------------------------------------------------

SPEECH_TOP = 603.5
"""Where the speech table's title row starts, under the taller (left) threshold table; the rest
below moves down with the tables when they hold more rows than the maker's three."""
SPEECH_COLUMNS = ("Ac", "Bc", "Spkr", "SpkrA")
TABLE_TITLE = 10.0
"""9.75 pt bold in the maker's sheets, which their font draws a little wider than ours."""
SPEECH_X = (24.0, 61.5, 767.0)
SPEECH_ROW = 19.4
TINNITUS_X = (24.0, 118.5, 211.5, 304.5, 397.5, 490.5, 583.5, 676.0, 769.0)
TINNITUS_HEADINGS = (
    ("Pitch Matching [Hz]",), ("Loudness Matching", "[SPL]"), ("Hearing  Threshold", "[SPL]"),
    ("Masking Noise", "Threshold [SPL]"), ("Minimum Masking", "Level [HL]"), ("Residual Inhibition", "[sec]"),
    ("Inhibition", "Characteristic"),
)
NOTE_RULES = (894.5, 916.5, 939.5, 956.5)
NOTE_FIRST, NOTE_STEP = 934.0, 15.0
"""The memo's first line and the spacing: the fourth line under the heading, where the clinic's
sheets have it between the ruled lines, after the session line the maker's program leaves blank."""
FOOTER = 1034.5
CONTENT_BOTTOM = FOOTER - 6
EXTRA_ROW = 17.33
"""The height of the rows this program adds: the left threshold table's."""


def render(result: HearingResult, path: Path, tested_at: datetime, patient: Patient = Patient(),
           note: str = "", clinic: Clinic = Clinic()) -> None:
    """Writes the sheet to ``path``; the file type follows its suffix (.jpg or .png)."""
    figure = draw(result, tested_at, patient, note, clinic)
    options = {"quality": 95, "subsampling": 0} if Path(path).suffix.lower() in (".jpg", ".jpeg") else {}
    figure.savefig(path, dpi=DPI, pil_kwargs=options)


def draw(result: HearingResult, tested_at: datetime, patient: Patient = Patient(), note: str = "",
         clinic: Clinic = Clinic()) -> Figure:
    """The sheet as a figure; its one axes holds everything, placed in the clinic's sheets' pixels."""
    with matplotlib.rc_context({"axes.unicode_minus": False, "lines.scale_dashes": False}):
        figure = Figure(figsize=(PIXELS[0] / DPI, PIXELS[1] / DPI), dpi=DPI, facecolor=WHITE)
        page = Page(figure)
        _draw_header(page, patient, tested_at, clinic)
        marks = {ear: result.tinnitus_point(ear) for ear in ("R", "L")}
        drawn = set()
        for ear in ("R", "L"):
            drawn |= _draw_audiogram(page, result, ear, marks[ear])
        layout = plan(result, note)
        page.squeeze = (TONE_TABLE_TOP, layout.squeeze)
        _draw_tone_tables(page, result, layout.rows)
        y = _draw_speech_table(page, result, SPEECH_TOP + layout.shift)
        y = _draw_tinnitus_table(page, result, y)
        if result.high_frequency:
            y = _draw_high_frequency(page, result, y)
        _draw_notes(page, y)
        page.squeeze = None
        for index, line in enumerate(layout.note_lines):
            page.text(30.0, layout.note_first + index * layout.note_step, line, layout.note_size)
        _draw_footer(page, result, drawn)
    return figure


class Page:
    """The whole page as one drawing area, in the clinic's sheets' pixels, y going down."""

    def __init__(self, figure: Figure) -> None:
        self.axes = figure.add_axes((0, 0, 1, 1))
        self.axes.set_xlim(0, SHEET[0])
        self.axes.set_ylim(SHEET[1], 0)
        self.axes.set_axis_off()
        self.squeeze: tuple[float, float] | None = None
        """(from where, by how much) heights are pressed together, for a sheet holding more than fits."""

    def y(self, y: float) -> float:
        if self.squeeze is None or y <= self.squeeze[0]:
            return y
        top, factor = self.squeeze
        return top + (y - top) * factor

    def text(self, x: float, y: float, text: str, size: float, colour: str = BLACK, bold: bool = False,
             ha: str = "left", font: str = "arial", rotation: float = 0, va: str = "baseline") -> None:
        if text:
            self.axes.text(x, self.y(y), text, fontsize=size, color=colour, fontweight="bold" if bold else "normal",
                           family=_fonts()[font], ha=ha, va=va, rotation=rotation)

    def centred(self, x: float, middle: float, text: str, size: float, ha: str = "center", **style) -> None:
        """Text centred on the height ``middle`` the way the maker's cells centre it, on its capitals."""
        self.text(x, middle + 0.36 * size * TEXT_PIXELS, text, size, ha=ha, **style)

    def line(self, x0: float, y0: float, x1: float, y1: float, colour: str, width: float = 1.0,
             dashed: bool = False) -> None:
        self.axes.plot([x0, x1], [self.y(y0), self.y(y1)], color=colour, linewidth=width * PIXEL_POINTS,
                       linestyle=_dash(width) if dashed else "-", solid_capstyle="butt", dash_capstyle="butt")

    def box(self, x0: float, y0: float, x1: float, y1: float, fill: str) -> None:
        y0, y1 = self.y(y0), self.y(y1)
        self.axes.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=fill, edgecolor="none", linewidth=0))


def _dash(width: float):
    """The maker's dashes: three widths on, one off."""
    return (0, (3 * width * PIXEL_POINTS, 1 * width * PIXEL_POINTS))


@lru_cache(maxsize=1)
def _installed() -> tuple[set, str | None]:
    names = set(font_manager.get_font_names())
    return names, next((name for name in _KOREAN_FONTS if name in names), None)


@lru_cache(maxsize=1)
def _fonts() -> dict:
    """The maker's fonts where this PC has them, with a Korean font behind them for Hangul."""
    names, korean = _installed()

    def family(*wanted):
        return [name for name in wanted if name in names] + ([korean] if korean else []) + ["DejaVu Sans"]

    return {"arial": family("Arial"), "segoe": family("Segoe UI", "Arial")}


def _printable(text: str) -> str:
    """Words in Hangul are left out on a PC with no Korean font, where they would print as boxes."""
    return text if _installed()[1] or text.isascii() else ""


def _width(text: str, size: float, bold: bool = False, font: str = "arial") -> float:
    """The width of ``text`` on the sheet, in its pixels."""
    properties = font_manager.FontProperties(family=_fonts()[font], size=size, weight="bold" if bold else "normal")
    return TextToPath().get_text_width_height_descent(text, properties, False)[0] * TEXT_PIXELS


def fitted(text: str, size: float, room: float, bold: bool = False, smallest: float | None = None) -> tuple[str, float]:
    """The text and the type size at which it fits in ``room`` pixels: smaller type first, down to
    ``smallest``, then cut with an ellipsis. Nothing may run into the cell beside it."""
    text = " ".join(text.split())
    smallest = size if smallest is None else smallest
    while size > smallest and _width(text, size, bold) > room:
        size = max(smallest, size - 0.5)
    if not text or _width(text, size, bold) <= room:
        return text, size
    while text and _width(text + "…", size, bold) > room:
        text = text[:-1]
    return text.rstrip() + "…", size


def wrap(text: str, size: float, room: float) -> list[str]:
    """The memo broken into lines ``room`` pixels wide: at spaces where it can, inside a word
    when it must (Hangul has few spaces)."""
    lines: list[str] = []
    for paragraph in text.strip().splitlines():
        line = ""
        for character in paragraph.rstrip():
            if _width(line + character, size) <= room:
                line += character
                continue
            space = line.rfind(" ")
            if character != " " and space > 0:
                lines.append(line[:space])
                line = line[space + 1:] + character
            else:
                lines.append(line)
                line = "" if character == " " else character
        lines.append(line)
    return lines


# --- what goes where ----------------------------------------------------------------------------

class Layout:
    """How much the sheet holds beyond the maker's, and so where things below the tables go."""

    def __init__(self, rows: list[str], squeeze: float, note_lines: list[str], note_first: float,
                 note_size: float, note_step: float) -> None:
        self.rows = rows
        self.shift = (len(rows) - 3) * 2 * EXTRA_ROW
        """How far the added rows move what is below the threshold tables."""
        self.squeeze = squeeze
        """1, or less when what is below the audiograms must be pressed together to fit."""
        self.note_lines = note_lines
        self.note_first = note_first
        self.note_size = note_size
        self.note_step = note_step


def table_rows(result: HearingResult) -> list[str]:
    """The kinds of the threshold tables' rows. The maker's three are AC, BC and SPKR-A (soundfield
    with hearing aids). A soundfield test without hearing aids takes the third row's place when it
    is the only one, and a row of its own above it when both were done; UCL and MCL rows follow
    when they were measured."""
    present = {kind for kind, _ in result.tone}
    rows = ["Ac", "Bc"]
    if "Spkr" in present:
        rows.append("Spkr")
    if "SpkrA" in present or "Spkr" not in present:
        rows.append("SpkrA")
    rows += [kind for kind in ("AcU", "AcM") if kind in present]
    return rows


def plan(result: HearingResult, note: str) -> Layout:
    """Fits what the sheet holds above its foot. The maker's sheet and most of this program's have
    room to spare; one that holds every kind of row, high frequencies and a long memo has what is
    below the audiograms pressed together until the memo's first two lines fit. The memo takes the
    lines left, in smaller type if it must, and what still does not fit is cut with an ellipsis
    (it stays whole in the saved result)."""
    rows = table_rows(result)
    extra = (len(rows) - 3) * 2 * EXTRA_ROW
    if result.high_frequency:
        extra += _high_frequency_height(len(result.high_frequency))
    note = _printable(note)
    lines = wrap(note, 10, 735)
    wanted = max(NOTE_RULES[-1], NOTE_FIRST + (min(len(lines), 2) - 1) * NOTE_STEP) + extra
    squeeze = min(1.0, (CONTENT_BOTTOM - TONE_TABLE_TOP) / (wanted - TONE_TABLE_TOP))
    first = TONE_TABLE_TOP + (NOTE_FIRST + extra - TONE_TABLE_TOP) * squeeze
    size, step = 10.0, NOTE_STEP
    if len(lines) > int((CONTENT_BOTTOM - first) // step) + 1:
        size, step = 9.0, 13.5
        lines = wrap(note, size, 735)
    room = max(1, int((CONTENT_BOTTOM - first) // step) + 1)
    if len(lines) > room:
        lines = lines[:room]
        lines[-1] = fitted(lines[-1] + "…", size, 735)[0]
    return Layout(rows, squeeze, lines, first, size, step)


def _high_frequency_height(curves: int) -> float:
    return 26.0 + EXTRA_ROW + 2 * EXTRA_ROW * curves


# --- header -------------------------------------------------------------------------------------

def _draw_header(page: Page, patient: Patient, tested_at: datetime, clinic: Clinic) -> None:
    page.line(0.5, 0.5, SHEET[0] - 0.5, 0.5, BLACK)
    page.line(0.5, SHEET[1] - 0.5, SHEET[0] - 0.5, SHEET[1] - 0.5, BLACK)
    page.line(0.5, 0.5, 0.5, SHEET[1] - 0.5, BLACK)
    page.line(SHEET[0] - 0.5, 0.5, SHEET[0] - 0.5, SHEET[1] - 0.5, BLACK)
    _draw_clinic(page, clinic)
    birth = patient.birth_date
    age = patient.age_on(tested_at.date()) if birth else None
    fields = {
        "name": _printable(patient.name),
        "birth_date": _day(birth),
        "age": f"({age})" if age is not None else "",
        "chart_no": _printable(patient.chart_no),
        "date": _day(tested_at.date()),
    }
    for row, left, right, title, field in HEADER_CELLS:
        x0, x1 = HEADER_BOX + left, HEADER_BOX + right
        y0, y1 = HEADER_ROWS[row], HEADER_ROWS[row + 1]
        if title:
            page.box(x0, y0, x1, y1, WHITE_SMOKE)
        page.line(x1 - 0.5, y0, x1 - 0.5, y1, PALE_RULE)
        page.line(x0, y1 - 0.5, x1, y1 - 0.5, PALE_RULE)
        middle = (y0 + y1) / 2
        if title:
            page.text(x0 + 2.5, middle + 0.7 + 0.36 * 9 * TEXT_PIXELS, title, 9)
        elif field:
            text, size = fitted(fields[field], 8.5, x1 - x0 - 4, smallest=6.5)
            page.text(x0 + 2.5, middle + 0.7 + 0.36 * 8.5 * TEXT_PIXELS, text, size)
    page.line(PAGE_LEFT, HEADER_RULE, PAGE_RIGHT, HEADER_RULE, SILVER)


def _day(day: date | None) -> str:
    """Day/month/year, as the maker's sheets give dates."""
    return f"{day:%d/%m/%Y}" if day else ""


def _draw_clinic(page: Page, clinic: Clinic) -> None:
    """The clinic's name and address where the maker's sheet puts the clinic's details."""
    room = HEADER_BOX - PAGE_LEFT - 12
    name, size = fitted(_printable(clinic.name), 11, room, bold=True, smallest=8)
    y = 46.0
    if name:
        page.text(PAGE_LEFT + 2, y, name, size, bold=True)
        y += 17
    for detail in (_printable(clinic.address), f"Tel. {clinic.phone}" if clinic.phone else ""):
        text, size = fitted(_printable(detail), 8, room, smallest=6.5)
        if text:
            page.text(PAGE_LEFT + 2, y, text, size, colour=DIM_GRAY)
            y += 13


# --- audiograms ---------------------------------------------------------------------------------

def frequency_x(ear: str, frequency: float) -> float:
    _, _, _, _, low, high, _ = CHARTS[ear]
    return low + (high - low) * math.log2(frequency / 125) / math.log2(100)


def level_y(level: float) -> float:
    return ZERO_DB + level * DB_PIXELS


def _draw_audiogram(page: Page, result: HearingResult, ear: str, mark) -> set:
    """One ear's audiogram; returns the symbols drawn on it that the key must name."""
    title, middle, axis, end, _, _, labels_right = CHARTS[ear]
    colour = EAR_COLOURS[ear]
    page.text(middle, CHART_TITLE, title, 12.3, colour=DIM_GRAY, bold=True, ha="center")
    for frequency in TONE_FREQUENCIES:
        x = frequency_x(ear, frequency)
        page.line(x, PANE_TOP, x, PANE_BOTTOM - 1, DARK_GRAY if frequency == 1000 else LIGHT_GRAY,
                  dashed=frequency != 1000)
    for level in range(0, 120, 10):
        page.line(axis + 1, level_y(level), end, level_y(level), DARK_GRAY if level == 0 else LIGHT_GRAY,
                  dashed=level != 0)
    for level in range(0, 121, 20):
        page.centred(labels_right, level_y(level), str(level), 8, colour=DIM_GRAY, font="segoe", ha="right")
    page.text(axis + 26, 175.0, "dB HL", 8, colour=DIM_GRAY, font="segoe")
    page.text(end - 27, 385.0, "Hz", 8, colour=DIM_GRAY, font="segoe", ha="right")
    for frequency in GRAPH_LABELS:
        label = f"{frequency / 1000:g}k" if frequency >= 1000 else str(frequency)
        page.text(frequency_x(ear, frequency), 403.0, label, 8, colour=DIM_GRAY, font="segoe", ha="center",
                  rotation=270, va="top")
    page.line(axis, PANE_TOP - 0.5, end - 0.5, PANE_TOP - 0.5, PANE_EDGE)
    page.line(end - 0.5, PANE_TOP - 0.5, end - 0.5, PANE_BOTTOM, PANE_EDGE)
    page.line(axis, PANE_TOP, axis, PANE_BOTTOM + 1, colour, LINE)
    page.line(axis - 1, PANE_BOTTOM, end, PANE_BOTTOM, colour, LINE)

    # Curve by curve, each line and then its symbols over it, in the maker's order: a bone
    # conduction bracket, drawn on white, hides an air conduction symbol at the same level.
    drawn = set()
    symbol = MARK_COLOURS[ear]
    curves = sorted((placed for (kind, side), placed in result.tone.items() if side == ear),
                    key=lambda placed: CURVE_ORDER.index(placed.kind) if placed.kind in CURVE_ORDER else 99)
    for layer, placed in enumerate(curves, start=1):
        on = 10 * layer
        _draw_lines(page, ear, placed.kind, placed.curve.points, colour, on)
        for point in placed.curve.points:
            drawn.add(_draw_symbol(page, ear, placed.kind, point, symbol, on + 1))
            if point.no_response:
                _draw_no_response(page, frequency_x(ear, point.frequency), level_y(point.level), ear, symbol, on + 2)
    if mark is not None:
        page.centred(frequency_x(ear, mark.frequency), level_y(mark.level), "T", 11, colour=symbol, bold=True)
        drawn.add("T")
    return {symbol for symbol in drawn if symbol}


def _draw_lines(page: Page, ear: str, kind: str, points, colour: str, layer: int) -> None:
    """Lines join the points that were heard; a point with no response stands on its own, as on
    the maker's sheets. Bone conduction is dashed."""
    run: list = []
    for point in list(points) + [None]:
        if point is not None and not point.no_response:
            run.append(point)
            continue
        if len(run) > 1:
            page.axes.plot([frequency_x(ear, q.frequency) for q in run], [level_y(q.level) for q in run],
                           color=colour, linewidth=LINE * PIXEL_POINTS, solid_joinstyle="round", zorder=layer,
                           linestyle=_dash(LINE) if kind == "Bc" else "-")
        run = []


def _draw_symbol(page: Page, ear: str, kind: str, point, colour: str, layer: int) -> str:
    """Draws one point's symbol and returns the key's name for it ("" for the maker's own symbols)."""
    x, y = frequency_x(ear, point.frequency), level_y(point.level)
    right = ear == "R"
    stroke = {"color": colour, "linewidth": MARK * PIXEL_POINTS, "zorder": layer, "solid_capstyle": "butt"}
    outline = {"fill": False, "edgecolor": colour, "linewidth": MARK * PIXEL_POINTS, "zorder": layer}
    plot = page.axes.plot
    if kind == "Ac" and not point.masked:
        if right:
            page.axes.add_patch(Circle((x, y), 6.3, **outline))
        else:
            plot([x - 5.5, x + 5.5], [y - 5.5, y + 5.5], **stroke)
            plot([x - 5.5, x + 5.5], [y + 5.5, y - 5.5], **stroke)
        return ""
    if kind == "Ac":
        shape = [(x, y - 6.5), (x - 6.5, y + 5), (x + 6.5, y + 5)] if right else \
            [(x - 5.5, y - 5.5), (x + 5.5, y - 5.5), (x + 5.5, y + 5.5), (x - 5.5, y + 5.5)]
        page.axes.add_patch(Polygon(shape, closed=True, **outline))
        return "masked"
    if kind == "Bc":
        side = 1 if right else -1  # the right ear's brackets open to the right, the left ear's to the left
        page.axes.add_patch(Rectangle((x - 6.5, y - 6.5), 13, 13, facecolor=WHITE, edgecolor="none", zorder=layer))
        if point.masked:
            near, far = x - 6 * side, x + 6 * side
            plot([far, near, near, far], [y - 6, y - 6, y + 6, y + 6], solid_joinstyle="miter", **stroke)
        else:
            plot([x + 3.5 * side, x - 3.5 * side, x + 3.5 * side], [y - 6, y, y + 6], **stroke)
        return ""
    if kind == "Spkr":
        side = 1 if right else -1  # a loudspeaker facing away from the ear's own side of the chart
        box = [(x - 7 * side, y - 2.8), (x, y - 2.8), (x, y + 2.8), (x - 7 * side, y + 2.8)]
        cone = [(x, y - 2.8), (x + 6.5 * side, y - 6.5), (x + 6.5 * side, y + 6.5), (x, y + 2.8)]
        for shape in (box, cone):
            page.axes.add_patch(Polygon(shape, closed=True, **outline))
        return ""
    letter = {"SpkrA": "A", "AcU": "U", "AcM": "M"}.get(kind, "?")
    page.axes.text(x, y + 0.36 * 10 * TEXT_PIXELS, letter, fontsize=10, color=colour, fontweight="bold",
                   family=_fonts()["arial"], ha="center", va="baseline", zorder=layer)
    return kind


def _draw_no_response(page: Page, x: float, y: float, ear: str, colour: str, layer: int) -> None:
    """An arrow from the symbol down and away from the middle of the page."""
    side = -1 if ear == "R" else 1
    page.axes.annotate("", xy=(x + 8 * side, y + 9), xytext=(x, y), zorder=layer,
                       arrowprops={"arrowstyle": "-|>,head_length=0.35,head_width=0.18", "color": colour,
                                   "linewidth": MARK * PIXEL_POINTS, "shrinkA": 0, "shrinkB": 0})


# --- threshold tables ---------------------------------------------------------------------------

def _draw_tone_tables(page: Page, result: HearingResult, rows: list[str]) -> None:
    for ear in ("R", "L"):
        left, values, average, right, weights_foot, bar_foot, row = TONE_TABLES[ear]
        width = (average - values) / len(TONE_FREQUENCIES)
        centre = [values + (index + 0.5) * width for index in range(len(TONE_FREQUENCIES))]
        average_centre = (average + right) / 2
        # the frequencies and the weights of the average
        head_middle = (TONE_TABLE_TOP + FREQUENCY_ROW_FOOT) / 2
        for x, name in zip(centre, FREQUENCY_NAMES):
            if name == "12.5K":
                page.centred(x, head_middle - 4.3, "12.5", 7, colour=DIM_GRAY)
                page.centred(x, head_middle + 4.3, "K", 7, colour=DIM_GRAY)
            else:
                page.centred(x, head_middle, name, 7, colour=DIM_GRAY)
        page.centred(average_centre, head_middle, "PTA", 7, colour=PTA_COLOUR)
        page.line(left, FREQUENCY_ROW_FOOT, right, FREQUENCY_ROW_FOOT, BLACK)
        # The average's weights go under their own frequencies on both tables. (The maker's right
        # table prints them one column to the right, under 750, 1.5K, 3K and 6K.)
        weights_middle = (FREQUENCY_ROW_FOOT + weights_foot) / 2
        for x, frequency in zip(centre, TONE_FREQUENCIES):
            page.centred(x, weights_middle, WEIGHTS.get(frequency, ""), 9.75, bold=True)
        if ear == "R":
            label_middle = (left + values) / 2
            page.centred(label_middle, head_middle, "F [Hz]", 7, colour=CHARCOAL)
            page.centred(label_middle, weights_middle, "PTA", 7, colour=PTA_LABEL_COLOUR)
        # the ear's bar
        page.box(left, weights_foot - 0.5, right, bar_foot, MAROON if ear == "R" else NAVY)
        page.centred((left + right) / 2, (weights_foot + bar_foot) / 2, "RIGHT" if ear == "R" else "LEFT", 9.75,
                     colour=WHITE, bold=True)
        page.line(left, bar_foot - 0.5, right, bar_foot - 0.5, BLACK)
        # a pair of rows (level, masking) for each kind of threshold
        y = bar_foot
        for index, kind in enumerate(rows):
            height = row if index < 3 else EXTRA_ROW
            placed = result.tone.get((kind, ear))
            curve = placed.curve if placed else None
            level_middle, masking_middle = y + height / 2, y + 1.5 * height
            if ear == "R":
                name = ROW_NAMES[kind].split("|")
                for number, part in enumerate(name):
                    page.centred((left + LABEL_SPLIT) / 2, level_middle + (number - (len(name) - 1) / 2) * 6.5, part,
                                 ROW_NAME_SIZES[kind], colour=DIM_GRAY)
                page.centred((LABEL_SPLIT + values) / 2, level_middle, "L", 9, colour=LEVEL_COLOUR, bold=True)
                page.centred((LABEL_SPLIT + values) / 2, masking_middle, "M", 9, colour=MASKING_COLOUR, bold=True)
            size = 9
            for x, frequency in zip(centre, TONE_FREQUENCIES):
                point = curve.at(frequency) if curve else None
                page.centred(x, level_middle, str(point.level) if point else NONE, size, colour=DIM_GRAY)
                page.centred(x, masking_middle, _masking_text(point), size, colour=DIM_GRAY)
            shown = result.average(kind, ear).shown if curve and kind in AVERAGED else None
            page.centred(average_centre, level_middle, NONE if shown is None else str(shown), size, colour=CHARCOAL)
            page.centred(average_centre, masking_middle, NONE, size, colour=CHARCOAL)
            y += 2 * height
            page.line(left, y - 0.5, right, y - 0.5, BLACK)
        for x in (values, average):
            page.line(x, TONE_TABLE_TOP, x, weights_foot, BLACK)
            page.line(x, bar_foot, x, y, BLACK)


def _masking_text(point) -> str:
    """What the masking row shows: U for no response (the maker's 'under'), else the masking given."""
    if point is None:
        return NONE
    if point.no_response:
        return "U"
    return NONE if point.masking is None else str(point.masking)


# --- speech, tinnitus, high frequencies ---------------------------------------------------------

def _draw_speech_table(page: Page, result: HearingResult, top: float) -> float:
    left, values, right = SPEECH_X
    column = (right - 0.5 - values) / 8
    rule = top + 27.0
    page.text((values + right) / 2, rule - 4.5, "SPEECH AUDIOMETRY", TABLE_TITLE, colour=DIM_GRAY, bold=True, ha="center")
    page.line(left, rule, right, rule, BLACK)
    bar = (rule + 1.0, rule + 19.5)
    page.box(values - 0.5, bar[0], values + 4 * column, bar[1], MAROON)
    page.box(values + 4 * column, bar[0], right - 1.0, bar[1], NAVY)
    page.centred(values + 2 * column, sum(bar) / 2, "RIGHT", 9.75, colour=WHITE, bold=True)
    page.centred(values + 6 * column, sum(bar) / 2, "LEFT", 9.75, colour=WHITE, bold=True)
    head = (bar[1] + 0.5, bar[1] + 18.5)
    page.line(left, head[0], right, head[0], BLACK)
    page.line(left, head[1], right, head[1], BLACK)
    for index in range(8):
        name = ("AC", "BC", "SPKR", "SPKR-A")[index % 4]
        page.centred(values + (index + 0.5) * column, sum(head) / 2, name, 9.85, colour=DIM_GRAY, bold=True)

    def first(kind, ear):
        curve = result.speech_curve(kind, ear)
        return curve.points[0] if curve is not None and curve.points else None

    def answers(point) -> str:
        if point is None or point.correct is None:
            return NONE
        if not point.score and point.words is None:
            return "0"
        return f"{point.correct}/{point.words}" if point.words is not None else str(point.correct)

    rows = (
        ("SRT", DIM_GRAY, lambda kind, ear: _or_none(result.srt_of(kind, ear))),
        ("L", LEVEL_COLOUR, lambda kind, ear: _or_none(first(kind, ear) and first(kind, ear).level)),
        ("%", PERCENT_COLOUR, lambda kind, ear: _or_none(first(kind, ear) and first(kind, ear).score)),
        ("A/W", ANSWERS_COLOUR, lambda kind, ear: answers(first(kind, ear))),
        ("M", MASKING_COLOUR, lambda kind, ear: _or_none(first(kind, ear) and first(kind, ear).masking)),
    )
    y = head[1]
    for name, colour, value in rows:
        middle = y + SPEECH_ROW / 2
        page.centred((left + values) / 2, middle, name, 9.75, colour=colour, bold=True)
        for index in range(8):
            ear = "R" if index < 4 else "L"
            page.centred(values + (index + 0.5) * column, middle, value(SPEECH_COLUMNS[index % 4], ear), 9.75,
                         colour=DIM_GRAY)
        y += SPEECH_ROW
    page.line(left, y, right, y, BLACK)
    page.line(values, head[1], values, y, BLACK)
    return y


def _or_none(value) -> str:
    return NONE if value is None or value is False else str(value)


def _draw_tinnitus_table(page: Page, result: HearingResult, top: float) -> float:
    xs = TINNITUS_X
    rule = top + 30.0
    page.text((xs[0] + xs[-1]) / 2, rule - 7.5, "TINNITUS GRAM", TABLE_TITLE, colour=DIM_GRAY, bold=True, ha="center")
    page.line(xs[0], rule, xs[-1], rule, BLACK)
    rows = (rule, rule + 25, rule + 50, rule + 75)
    for index, heading in enumerate(TINNITUS_HEADINGS):
        middle = (xs[index + 1] + xs[index + 2]) / 2
        lines = len(heading)
        for number, line in enumerate(heading):
            offset = (number - (lines - 1) / 2) * 9.5
            page.centred(middle, (rows[0] + rows[1]) / 2 + offset, line, 7, colour=CHARCOAL, bold=True)
    # the maker's cells say " RIGHT " and "  LEFT", which sets the two words a little apart
    for number, (ear, name, colour, middle) in enumerate((("R", "RIGHT", MAROON, 73.5), ("L", "LEFT", NAVY, 76.0))):
        y0, y1 = rows[number + 1], rows[number + 2]
        page.box(xs[0] + 1, y0 + 0.5, xs[1] - 0.5, y1 + (0.5 if number else 0), colour)
        page.centred(middle, (y0 + y1) / 2, name, 9.75, colour=WHITE, bold=True)
        for index, item in enumerate(TINNITUS_ITEMS):
            text, size = fitted(_printable(result.tinnitus.text(ear, item)), 9.75, xs[index + 2] - xs[index + 1] - 4,
                                smallest=7)
            page.centred((xs[index + 1] + xs[index + 2]) / 2, (y0 + y1) / 2, text, size, colour=DIM_GRAY,
                         font="segoe")
    page.line(xs[1], rows[1], xs[-1], rows[1], BLACK)
    page.line(xs[1], rows[2], xs[-1], rows[2], SILVER)
    page.line(xs[1], rows[3], xs[-1], rows[3], SILVER)
    for x in xs[1:-1]:
        page.line(x, rows[0], x, rows[1], BLACK)
        page.line(x, rows[1], x, rows[3], SILVER)
    return rows[3]


def _draw_high_frequency(page: Page, result: HearingResult, top: float) -> float:
    """The high-frequency thresholds, which the maker prints on a sheet of their own, as a table
    like the threshold tables: a level row and a masking row for each curve."""
    left, right = PAGE_LEFT, 769.0
    row = EXTRA_ROW
    labels = left + 75
    width = (right - labels) / len(HF_FREQUENCIES)
    title = top + 18
    page.text((left + right) / 2, title, "HIGH FREQUENCY AUDIOMETRY", 9.75, colour=DIM_GRAY, bold=True, ha="center")
    head = (title + 8, title + 8 + row)
    for index, frequency in enumerate(HF_FREQUENCIES):
        page.centred(labels + (index + 0.5) * width, sum(head) / 2, f"{frequency / 1000:g}K", 7, colour=DIM_GRAY)
    page.centred((left + labels) / 2, sum(head) / 2, "F [Hz]", 7, colour=CHARCOAL)
    page.line(left, head[1], right, head[1], BLACK)
    y = head[1]
    size = 9
    for (kind, ear), placed in sorted(result.high_frequency.items(), key=lambda item: (item[0][1] != "R", item[0][0])):
        side = "RIGHT" if ear == "R" else "LEFT"
        page.centred(left + 26, y + row / 2, f"{side} {ROW_NAMES.get(kind, kind).replace('|', '')}", 6.25, colour=EAR_COLOURS[ear],
                     bold=True)
        page.centred(left + 62, y + row / 2, "L", 9, colour=LEVEL_COLOUR, bold=True)
        page.centred(left + 62, y + 1.5 * row, "M", 9, colour=MASKING_COLOUR, bold=True)
        for index, frequency in enumerate(HF_FREQUENCIES):
            point = placed.curve.at(frequency)
            x = labels + (index + 0.5) * width
            page.centred(x, y + row / 2, str(point.level) if point else NONE, size, colour=DIM_GRAY)
            page.centred(x, y + 1.5 * row, _masking_text(point), size, colour=DIM_GRAY)
        y += 2 * row
        page.line(left, y - 0.5, right, y - 0.5, BLACK)
    page.line(labels, head[0], labels, y, BLACK)
    return y


# --- notes and foot -----------------------------------------------------------------------------

def _draw_notes(page: Page, top: float) -> None:
    """The heading and ruled lines of the notes; the memo itself goes over them (see ``plan``)."""
    shift = top - 870.5
    page.text(27.0, 885.8 + shift, "Notes/Diagnosis:", 11.25, colour=DIM_GRAY)
    for index, y in enumerate(NOTE_RULES):
        page.line(PAGE_LEFT, y + shift, 765.0 if index == 0 else 769.0, y + shift, DARK_GRAY, dashed=True)


KEY = {
    "masked": "△ □ AC masked", "SpkrA": "A SPKR-A (aided)", "AcU": "U UCL", "AcM": "M MCL",
    "T": "T Tinnitus",
}


def _draw_footer(page: Page, result: HearingResult, drawn: set) -> None:
    page.line(PAGE_LEFT, FOOTER, 768.0, FOOTER, SILVER)
    page.text(604.0, 1046.5, "Signed by", 8.25, colour=CHARCOAL, bold=True)
    page.line(602.0, 1063.5, 765.0, 1063.5, BLACK)
    key = "   ".join(KEY[symbol] for symbol in KEY if symbol in drawn)
    if key:
        page.text(30.0, 1050.0, fitted(key, 7.5, 395)[0], 7.5, colour=DIM_GRAY)
    device = f"MRS Resonance {', '.join(result.serials)}" if result.serials else ""
    for index, text in enumerate(part for part in (device, f"TSM300 v{__version__}") if part):
        page.text(592.0, 1048.0 + index * 11, fitted(text, 7, 160)[0], 7, colour=DIM_GRAY, ha="right")
    page.text(30.0, 1094.0, "L = Level [dB HL]", 10, colour=LEVEL_COLOUR, bold=True)
    page.text(192.0, 1094.0, "M = Masking [dB HL]", 10, colour=MASKING_COLOUR, bold=True)
    page.text(29.0, 1115.0, "A/W = Answers / Words", 10, colour=ANSWERS_COLOUR, bold=True)
    page.text(191.0, 1115.0, "% = Percentual", 10, colour=PERCENT_COLOUR, bold=True)
