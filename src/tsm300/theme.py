"""The window's colours and the few shapes built from them, after the clinic's 상쾌한캡처.

Dark is 상쾌한캡처's own theme (its window, card, border and mint colours, read from its program);
light is its earlier bright look. Each device has a colour of its own, so a result is told by its
device at a glance: mint for the tympanometer, violet for the audiometer.

The style sheet styles widgets by dynamic properties: ``card`` frames, ``role`` labels, ``tone``
banners and chips, ``kind`` buttons. :func:`mark` sets one and lets Qt restyle the widget.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QModelIndex, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QVBoxLayout, QWidget,
)

DARK, LIGHT = "dark", "light"
NAMES = {DARK: "어둡게 (상쾌한캡처와 같은 색)", LIGHT: "밝게"}

PALETTES = {
    DARK: dict(
        window="#0E1116", surface="#151A21", card="#1B2129", raised="#232A34", input="#1F262F",
        border="#2F3843", hover="#2C3540", pressed="#36414E", desk="#0A0D11",
        text="#E9EDF2", muted="#9BA6B4", faint="#6E7A89",
        accent="#3CCFB9", accent_hover="#5ADCC8", accent_pressed="#2DB39F", on_accent="#062520", selected="#1F4A45",
        ok="#5CD68F", ok_bg="#16332A", warn="#F2B84B", warn_bg="#3A2F17",
        bad="#F07070", bad_bg="#3A1D20", info="#74B6FF", info_bg="#172A40",
        tymp="#3CCFB9", tymp_bg="#163430", hearing="#B69CFF", hearing_bg="#2A2445",
        hearing_hover="#C9B6FF", hearing_pressed="#9F82F2", on_hearing="#1A1033",
        right="#F07070", left="#74B6FF", average="#232A34", bad_cell="#5A2A2E",
    ),
    LIGHT: dict(
        window="#F0F4F7", surface="#E6ECF0", card="#FFFFFF", raised="#F6F8FA", input="#FFFFFF",
        border="#D7E1E7", hover="#EDF2F5", pressed="#DDE6EB", desk="#E1E7EB",
        text="#142F3C", muted="#566874", faint="#8796A2",
        accent="#006F77", accent_hover="#0A838C", accent_pressed="#00585F", on_accent="#FFFFFF", selected="#D3ECEA",
        ok="#1E7B4F", ok_bg="#E2F4EA", warn="#94600A", warn_bg="#FFF2D9",
        bad="#B3261E", bad_bg="#FDECEA", info="#1F5FBF", info_bg="#E5EEFB",
        tymp="#00807A", tymp_bg="#DDF1EE", hearing="#6A4BD6", hearing_bg="#ECE6FD",
        hearing_hover="#7B5DE6", hearing_pressed="#5A3CC4", on_hearing="#FFFFFF",
        right="#C62828", left="#1E50B4", average="#F1F4F6", bad_cell="#F9D6D2",
    ),
}

C: dict[str, str] = dict(PALETTES[DARK])
"""The colours in use. Code that paints reads them here when it paints, so a change of theme reaches it."""

FONT = "Malgun Gothic" if sys.platform == "win32" else "Apple SD Gothic Neo" if sys.platform == "darwin" else "Noto Sans CJK KR"
TONES = ("ok", "warn", "bad", "info", "plain")
BASE_PX = 14
"""The usual size of words, in the screen's logical pixels (Windows' own 10 pt is 13)."""


def color(name: str) -> QColor:
    return QColor(C[name])


def apply(app: QApplication | None = None, name: str = DARK) -> None:
    """Colours the whole program: Fusion's shapes, this palette (also for message boxes, pop-up
    calendars and tooltips) and the style sheet of cards, banners, chips and buttons."""
    app = app or QApplication.instance()
    if app is None:
        return
    C.clear()
    C.update(PALETTES.get(name, PALETTES[DARK]))
    app.setStyle("Fusion")
    font = QFont(FONT)
    font.setPixelSize(BASE_PX)
    app.setFont(font)
    palette = QPalette()
    for role, key in ((QPalette.ColorRole.Window, "window"), (QPalette.ColorRole.WindowText, "text"),
                      (QPalette.ColorRole.Base, "input"), (QPalette.ColorRole.AlternateBase, "raised"),
                      (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.Button, "raised"),
                      (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.Highlight, "selected"),
                      (QPalette.ColorRole.HighlightedText, "text"), (QPalette.ColorRole.ToolTipBase, "surface"),
                      (QPalette.ColorRole.ToolTipText, "text"), (QPalette.ColorRole.PlaceholderText, "faint"),
                      (QPalette.ColorRole.Link, "accent"), (QPalette.ColorRole.BrightText, "bad"),
                      (QPalette.ColorRole.Light, "border"), (QPalette.ColorRole.Midlight, "hover"),
                      (QPalette.ColorRole.Mid, "border"), (QPalette.ColorRole.Dark, "surface"),
                      (QPalette.ColorRole.Shadow, "window")):
        palette.setColor(role, color(key))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, color("faint"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, color("surface"))
    app.setPalette(palette)
    app.setStyleSheet(style_sheet(_marks(name)))


def _marks(name: str) -> dict[str, str]:
    """Little pictures the style sheet needs and cannot draw: the tick of a ticked box and the arrow
    of a drop-down list, drawn in this theme's colours into a folder of their own. Without them
    (a folder that cannot be written) boxes are still filled when ticked, and lists have no arrow."""
    folder = Path(tempfile.gettempdir()) / "tsm300-theme"
    made = {}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for scale, suffix in ((1, ""), (2, "@2x")):
            for key, draw in (("check", _draw_check), ("arrow", _draw_arrow), ("arrow_off", _draw_arrow)):
                path = folder / f"{name}_{key}{suffix}.png"
                ink = C["on_accent"] if key == "check" else C["faint" if key == "arrow_off" else "muted"]
                draw(scale, QColor(ink)).save(str(path))
                if not suffix:
                    made[key] = path.as_posix()
    except OSError:
        return {}
    return made


def _draw_check(scale: int, ink: QColor) -> QPixmap:
    picture = QPixmap(14 * scale, 14 * scale)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(ink, 2.2 * scale)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    path = QPainterPath()
    path.moveTo(3 * scale, 7.4 * scale)
    path.lineTo(5.9 * scale, 10.2 * scale)
    path.lineTo(11 * scale, 4 * scale)
    painter.drawPath(path)
    painter.end()
    return picture


def _draw_arrow(scale: int, ink: QColor) -> QPixmap:
    picture = QPixmap(10 * scale, 6 * scale)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(ink, 1.6 * scale)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    path = QPainterPath()
    path.moveTo(1 * scale, 1 * scale)
    path.lineTo(5 * scale, 5 * scale)
    path.lineTo(9 * scale, 1 * scale)
    painter.drawPath(path)
    painter.end()
    return picture


def style_sheet(marks: dict[str, str] | None = None) -> str:
    c = C
    marks = marks or {}
    check = f"image: url({marks['check']});" if "check" in marks else ""
    arrow = f"image: url({marks['arrow']});" if "arrow" in marks else ""
    arrow_off = f"image: url({marks['arrow_off']});" if "arrow_off" in marks else ""
    return f"""
QToolTip {{ color: {c['text']}; background: {c['surface']}; border: 1px solid {c['border']}; padding: 6px 8px; }}
QMainWindow, QDialog {{ background: {c['window']}; }}
QFrame[card="true"] {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame[card="true"] QLabel {{ background: transparent; }}
QFrame[card="true"][active="true"][device="tymp"] {{ border: 2px solid {c['tymp']}; }}
QFrame[card="true"][active="true"][device="hearing"] {{ border: 2px solid {c['hearing']}; }}
QFrame#topbar {{ background: {c['card']}; border: none; border-bottom: 1px solid {c['border']}; }}
QFrame#statusbar {{ background: {c['card']}; border: none; border-top: 1px solid {c['border']}; }}
QFrame#topbar QLabel, QFrame#statusbar QLabel {{ background: transparent; }}
QFrame[rule="true"] {{ background: {c['border']}; border: none; max-height: 1px; min-height: 1px; }}

QLabel[role="brand"] {{ color: {c['accent']}; font-size: 17px; font-weight: 700; }}
QLabel[role="title"] {{ color: {c['text']}; font-size: 15px; font-weight: 700; }}
QLabel[role="section"] {{ color: {c['text']}; font-size: 14px; font-weight: 700; }}
QLabel[role="number"] {{ color: {c['accent']}; font-size: 13px; font-weight: 700; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="faint"] {{ color: {c['faint']}; font-size: 12px; }}
QLabel[role="field"] {{ color: {c['muted']}; }}
QLabel[role="hint"] {{ color: {c['bad']}; }}
QLabel[role="big"] {{ color: {c['text']}; font-size: 28px; font-weight: 700; }}
QLabel[role="bigger"] {{ color: {c['accent']}; font-size: 20px; font-weight: 700; }}

QLabel[tone="ok"] {{ color: {c['ok']}; }}
QLabel[tone="warn"] {{ color: {c['warn']}; }}
QLabel[tone="bad"] {{ color: {c['bad']}; }}
QLabel[tone="info"] {{ color: {c['info']}; }}
QLabel[tone="plain"] {{ color: {c['muted']}; }}
QLabel[banner="ok"] {{ color: {c['ok']}; background: {c['ok_bg']}; border-left: 4px solid {c['ok']}; }}
QLabel[banner="warn"] {{ color: {c['warn']}; background: {c['warn_bg']}; border-left: 4px solid {c['warn']}; }}
QLabel[banner="bad"] {{ color: {c['bad']}; background: {c['bad_bg']}; border-left: 4px solid {c['bad']}; }}
QLabel[banner="info"] {{ color: {c['text']}; background: {c['raised']}; border-left: 4px solid {c['info']}; }}
QLabel[banner="plain"] {{ color: {c['text']}; background: {c['raised']}; border-left: 4px solid {c['faint']}; }}
QLabel[banner] {{ border-radius: 8px; padding: 10px 14px; font-size: 14px; font-weight: 600; }}
QLabel[chip] {{ border-radius: 10px; padding: 2px 9px; font-size: 12px; font-weight: 700; }}
QLabel[chip="ok"] {{ color: {c['ok']}; background: {c['ok_bg']}; }}
QLabel[chip="warn"] {{ color: {c['warn']}; background: {c['warn_bg']}; }}
QLabel[chip="bad"] {{ color: {c['bad']}; background: {c['bad_bg']}; }}
QLabel[chip="info"] {{ color: {c['info']}; background: {c['info_bg']}; }}
QLabel[chip="plain"] {{ color: {c['muted']}; background: {c['raised']}; }}
QLabel[chip="tymp"] {{ color: {c['tymp']}; background: {c['tymp_bg']}; }}
QLabel[chip="hearing"] {{ color: {c['hearing']}; background: {c['hearing_bg']}; }}
QLabel[badge] {{ border-radius: 9px; font-size: 13px; font-weight: 800; qproperty-alignment: AlignCenter; }}
QLabel[badge="tymp"] {{ color: {c['tymp']}; background: {c['tymp_bg']}; }}
QLabel[badge="hearing"] {{ color: {c['hearing']}; background: {c['hearing_bg']}; }}

QPushButton {{ background: {c['raised']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px;
              padding: 6px 12px; min-height: 18px; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:pressed {{ background: {c['pressed']}; }}
QPushButton:disabled {{ color: {c['faint']}; background: {c['surface']}; border-color: {c['surface']}; }}
QPushButton:default {{ border-color: {c['accent']}; }}
QPushButton[kind="primary"] {{ background: {c['accent']}; color: {c['on_accent']}; border: none; font-weight: 700; }}
QPushButton[kind="primary"]:hover {{ background: {c['accent_hover']}; }}
QPushButton[kind="primary"]:pressed {{ background: {c['accent_pressed']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['raised']}; color: {c['faint']}; }}
QPushButton[kind="hearing"] {{ background: {c['hearing']}; color: {c['on_hearing']}; border: none; font-weight: 700; }}
QPushButton[kind="hearing"]:hover {{ background: {c['hearing_hover']}; }}
QPushButton[kind="hearing"]:pressed {{ background: {c['hearing_pressed']}; }}
QPushButton[kind="hearing"]:disabled {{ background: {c['raised']}; color: {c['faint']}; }}
QPushButton[kind="ghost"] {{ background: transparent; border: 1px solid {c['border']}; color: {c['muted']}; }}
QPushButton[kind="ghost"]:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton[kind="ghost"]:disabled {{ color: {c['faint']}; border-color: {c['surface']}; }}
QPushButton[kind="pick"] {{ background: transparent; border: 1px solid {c['border']}; color: {c['text']};
    border-radius: 12px; }}
QPushButton[kind="pick"]:hover {{ background: {c['hover']}; border-color: {c['accent']}; }}
QPushButton[kind="pick"]:checked {{ background: {c['accent']}; color: {c['on_accent']}; border-color: {c['accent']};
    font-weight: 700; }}
QPushButton[kind="pick"]:disabled {{ color: {c['faint']}; border-color: {c['surface']}; }}
QPushButton[kind="pick"]:checked:disabled {{ background: {c['pressed']}; color: {c['muted']}; }}
QPushButton[kind="add"] {{ background: transparent; border: 1px dashed {c['faint']}; color: {c['muted']};
    border-radius: 12px; }}
QPushButton[kind="add"]:hover {{ background: {c['hover']}; color: {c['text']}; border-color: {c['accent']}; }}
QPushButton[size="big"] {{ padding: 11px 16px; font-size: 15px; }}
QPushButton[size="small"] {{ padding: 3px 9px; font-size: 12px; min-height: 14px; }}

QLineEdit, QComboBox, QDateTimeEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
    background: {c['input']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px;
    padding: 5px 8px; selection-background-color: {c['selected']}; selection-color: {c['text']}; }}
QPlainTextEdit {{ padding: 4px 6px; }}
QLineEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{ border: 1px solid {c['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QDateTimeEdit:disabled, QPlainTextEdit:disabled {{
    background: {c['surface']}; color: {c['faint']}; border-color: {c['surface']}; }}
QComboBox::drop-down, QDateTimeEdit::drop-down {{ border: none; width: 24px; background: transparent; }}
QComboBox::down-arrow, QDateTimeEdit::down-arrow {{ {arrow} width: 10px; height: 6px; }}
QComboBox::down-arrow:disabled, QDateTimeEdit::down-arrow:disabled {{ {arrow_off} }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTreeView::indicator, QTableView::indicator {{ width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid {c['faint']}; background: {c['input']}; }}
QCheckBox::indicator:hover, QTreeView::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked, QTreeView::indicator:checked, QTableView::indicator:checked {{
    background: {c['accent']}; border-color: {c['accent']}; {check} }}
QCheckBox::indicator:disabled, QTreeView::indicator:disabled {{ background: {c['surface']}; border-color: {c['border']}; }}
QCheckBox::indicator:checked:disabled, QTreeView::indicator:checked:disabled {{ background: {c['pressed']}; }}
QComboBox QAbstractItemView {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']};
    selection-background-color: {c['selected']}; outline: 0; }}

QTableWidget, QTreeWidget, QTableView, QTreeView, QListWidget {{
    background: {c['card']}; alternate-background-color: {c['raised']}; color: {c['text']};
    border: none; gridline-color: {c['border']}; outline: 0;
    selection-background-color: {c['selected']}; selection-color: {c['text']}; }}
QFrame[card="true"] QTableWidget {{ background: transparent; }}
QTableWidget::item, QTreeWidget::item {{ padding: 4px 4px; border-bottom: 1px solid {c['border']}; }}
QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {c['selected']}; color: {c['text']}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: {c['muted']}; border: none;
    border-bottom: 1px solid {c['border']}; padding: 5px 6px; font-size: 12px; font-weight: 700; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 10px; background: {c['card']}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {c['muted']}; padding: 7px 14px; border: none;
    border-bottom: 2px solid transparent; margin-right: 2px; }}
QTabBar::tab:selected {{ color: {c['accent']}; border-bottom: 2px solid {c['accent']}; font-weight: 700; }}
QTabBar::tab:hover:!selected {{ color: {c['text']}; }}
QTabWidget QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QGroupBox {{ border: 1px solid {c['border']}; border-radius: 10px; margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {c['accent']}; font-weight: 700; }}

QProgressBar {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 6px; text-align: center;
    color: {c['text']}; min-height: 14px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 5px; }}
QMenu {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ padding: 5px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c['selected']}; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle {{ background: {c['pressed']}; border-radius: 4px; min-height: 26px; min-width: 26px; }}
QScrollBar::handle:hover {{ background: {c['faint']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QCalendarWidget QWidget {{ alternate-background-color: {c['raised']}; }}
QCalendarWidget QToolButton {{ color: {c['text']}; background: transparent; padding: 4px; }}
QCalendarWidget QAbstractItemView {{ selection-background-color: {c['accent']}; selection-color: {c['on_accent']}; }}
"""


def mark(widget: QWidget, **properties) -> QWidget:
    """Sets style properties (``tone="ok"``, ``active=True``) and lets the style sheet catch up."""
    changed = False
    for name, value in properties.items():
        value = "" if value is None else ("true" if value is True else "false" if value is False else str(value))
        if widget.property(name) != value:
            widget.setProperty(name, value)
            changed = True
    if changed:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()
    return widget


def tone_of(text: str) -> str:
    """The tone of a message by its first mark, as the program has always written them."""
    text = text.lstrip()
    if text.startswith("✔"):
        return "ok"
    if text.startswith(("⚠", "✖")):
        return "warn"
    return "plain"


class Wrap(QLabel):
    """Words that wrap, and always get the height their lines need: a layout of several columns
    does not always work that out by itself, and the last lines would be cut off."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setWordWrap(True)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt's name
        super().setText(text)
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        if self.wordWrap() and self.width() > 0:
            height = self.heightForWidth(self.width()) if self.text() else 0
            if height != self.minimumHeight():
                self.setMinimumHeight(max(0, height))


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    made = Wrap(text) if wrap else QLabel(text)
    if role:
        made.setProperty("role", role)
    return made


def chip(text: str, tone: str = "plain") -> QLabel:
    made = QLabel(text)
    made.setProperty("chip", tone)
    made.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return made


def button(text: str, kind: str = "", size: str = "") -> QPushButton:
    made = QPushButton(text)
    if kind:
        made.setProperty("kind", kind)
    if size:
        made.setProperty("size", size)
    made.setCursor(Qt.CursorShape.PointingHandCursor)
    return made


def card(spacing: int = 10, margins: tuple[int, int, int, int] = (16, 14, 16, 14)) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setProperty("card", "true")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


def heading(title: str, number: str = "", *extra: QWidget) -> QHBoxLayout:
    """A card's heading, 상쾌한캡처's way: a mint number before the title, more after it on the right."""
    row = QHBoxLayout()
    row.setSpacing(8)
    if number:
        row.addWidget(label(number, "number"))
    row.addWidget(label(title, "section"))
    row.addStretch(1)
    for widget in extra:
        row.addWidget(widget)
    return row


def rule() -> QFrame:
    line = QFrame()
    line.setProperty("rule", "true")
    return line


class Dot(QWidget):
    """A small round light: green when well, amber when waiting, red when wrong, grey when off."""

    def __init__(self, tone: str = "plain", size: int = 9) -> None:
        super().__init__()
        self._tone = tone
        self.setFixedSize(size, size)

    def set_tone(self, tone: str) -> None:
        if tone != self._tone:
            self._tone = tone
            self.update()

    def tone(self) -> str:
        return self._tone

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color({"ok": "ok", "warn": "warn", "bad": "bad", "info": "info"}.get(self._tone, "faint")))
        painter.drawEllipse(self.rect().adjusted(0, 0, -1, -1))
        painter.end()


EXAM_TONES = {"중이": "tymp", "청력": "hearing", "이명": "hearing"}


class ExamChips(QStyledItemDelegate):
    """Paints an order's tests (``중이 ✓ · 청력``) as small coloured chips, a done one ticked and dimmed.
    The cell keeps its text; only its look changes."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        plain = QStyleOptionViewItem(option)
        self.initStyleOption(plain, index)
        text = plain.text
        plain.text = ""
        style = plain.widget.style() if plain.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, plain, painter, plain.widget)
        parts = [part.strip() for part in text.split("·") if part.strip()]
        if not parts:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(option.font)
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        selectable = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        x = option.rect.left() + 4
        height = metrics.height() + 4
        y = option.rect.center().y() - height // 2
        for part in parts:
            done = part.endswith("✓")
            name = part.rstrip("✓ ").strip()
            shown = f"{name} ✓" if done else name
            if part == "✓":  # an order list without the audiometer ticks a done test alone
                shown, name, done = "✓", "중이", True
            width = metrics.horizontalAdvance(shown) + 12
            if x + width > option.rect.right():
                break
            hue = EXAM_TONES.get(name, "plain")
            back = color(f"{hue}_bg") if hue != "plain" else color("raised")
            ink = color(hue) if hue != "plain" else color("muted")
            if done or not selectable:
                back, ink = color("raised"), color("faint")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(back)
            painter.drawRoundedRect(QRectF(x, y, width, height), height / 2, height / 2)
            painter.setPen(QPen(ink))
            painter.drawText(QRect(x, y, width, height), int(Qt.AlignmentFlag.AlignCenter), shown)
            x += width + 4
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex):
        hint = super().sizeHint(option, index)
        text = str(index.data() or "")
        font = QFont(option.font)
        font.setPixelSize(11)
        font.setBold(True)
        metrics = QFontMetrics(font)
        width = sum(metrics.horizontalAdvance(part.strip()) + 16 for part in text.split("·") if part.strip()) + 8
        hint.setWidth(max(hint.width(), width))
        return hint


class PersonCell(QStyledItemDelegate):
    """Paints a name on top and, under it in small grey, what else is known (``Qt.UserRole``):
    age, sex, the room the test was ordered from."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        plain = QStyleOptionViewItem(option)
        self.initStyleOption(plain, index)
        name = plain.text
        plain.text = ""
        style = plain.widget.style() if plain.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, plain, painter, plain.widget)
        more = str(index.data(Qt.ItemDataRole.UserRole) or "")
        rect = option.rect.adjusted(6, 3, -4, -3)
        painter.save()
        enabled = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        ink = index.data(Qt.ItemDataRole.ForegroundRole)
        main = ink.color() if ink is not None and hasattr(ink, "color") else color("text")
        font = QFont(option.font)
        font.setPixelSize(BASE_PX)
        font.setBold(enabled and main == color("text"))
        painter.setFont(font)
        painter.setPen(main)
        top = QRect(rect.left(), rect.top(), rect.width(), rect.height() // 2 + 2 if more else rect.height())
        align = Qt.AlignmentFlag.AlignLeft | (Qt.AlignmentFlag.AlignBottom if more else Qt.AlignmentFlag.AlignVCenter)
        painter.drawText(top, int(align), QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideRight, top.width()))
        if more:
            small = QFont(option.font)
            small.setPixelSize(11)
            painter.setFont(small)
            painter.setPen(color("faint"))
            low = QRect(rect.left(), rect.top() + rect.height() // 2 + 3, rect.width(), rect.height() // 2 - 3)
            painter.drawText(low, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                             QFontMetrics(small).elidedText(more, Qt.TextElideMode.ElideRight, low.width()))
        painter.restore()
