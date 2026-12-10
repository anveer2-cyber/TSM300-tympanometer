"""The buttons for who did the test and in which room, above the memo and in the question asked
before a sheet leaves. See ``staff`` for what they write."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QInputDialog, QLayout, QLineEdit, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import staff as staff_file
from . import theme
from .staff import Staff, StaffQuestion


class FlowLayout(QLayout):
    """Lays widgets out in rows, starting a new row when one is full, like words in a line."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 5) -> None:
        super().__init__(parent)
        self._items = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 - Qt's names
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._arrange(QRect(0, 0, width, 0), only_measure=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, only_measure=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect: QRect, only_measure: bool) -> int:
        x, y, row = rect.x(), rect.y(), 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and row > 0:
                x, y, row = rect.x(), y + row + self._gap, 0
            if not only_measure:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap
            row = max(row, hint.height())
        return y + row - rect.y()


class StaffPicker(QWidget):
    """A row of name buttons and a row of room buttons. One of each can be chosen, or none;
    a chosen one is chosen no more when clicked again. A right click on a button corrects or
    removes it, and [+] adds one.

    ``picked`` is emitted with the examiner's short form, the room and whether it was the room
    that the operator changed. ``staff_changed`` is emitted with the presets after one was
    added, corrected or removed; whoever owns the picker writes them down."""

    picked = Signal(str, str, bool)
    staff_changed = Signal(object)

    def __init__(self, staff: Staff, parent: QWidget | None = None, ask_examiner: Callable | None = None,
                 ask_room: Callable | None = None, size: str = "small") -> None:
        super().__init__(parent)
        self._size = size
        self._staff = staff
        self._short, self._room = "", ""
        self._examiners_enabled = True
        self._ask_examiner = ask_examiner or self._examiner_dialog
        self._ask_room = ask_room or self._room_dialog
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self._examiner_row = QWidget()
        self._examiner_flow = FlowLayout(self._examiner_row)
        self._room_row = QWidget()
        self._room_flow = FlowLayout(self._room_row)
        for row, (title, holder) in enumerate(((staff_file.EXAMINER, self._examiner_row),
                                               (staff_file.ROOM, self._room_row))):
            grid.addWidget(theme.label(title, "field"), row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(holder, row, 1)
        grid.setColumnStretch(1, 1)
        self.examiner_buttons: dict[str, QPushButton] = {}
        self.room_buttons: dict[str, QPushButton] = {}
        self.add_examiner_button = self._button("+ 이름", "검사자를 넣습니다. 이름과 메모에 들어갈 약어를 적습니다.")
        self.add_examiner_button.clicked.connect(self._add_examiner)
        self.add_room_button = self._button("+ 검사실", "검사실을 넣습니다. 한 번 고른 검사실은 다음 결과에도 골라져 있습니다.")
        self.add_room_button.clicked.connect(self._add_room)
        self.set_staff(staff)

    # ----- what is shown ------------------------------------------------------------------

    @property
    def staff(self) -> Staff:
        return self._staff

    def choice(self) -> tuple[str, str]:
        return self._short, self._room

    def set_choice(self, short: str, room: str) -> None:
        """Shows this examiner and room as chosen, without telling anyone: they came from the memo."""
        self._short, self._room = short, room
        self._show_choice()

    def set_examiners_enabled(self, enabled: bool) -> None:
        self._examiners_enabled = enabled
        for button in self.examiner_buttons.values():
            button.setEnabled(enabled)

    def set_staff(self, staff: Staff) -> None:
        """Puts a button on the screen for each examiner and room in ``staff``."""
        self._staff = staff
        for flow, buttons, adder in ((self._examiner_flow, self.examiner_buttons, self.add_examiner_button),
                                     (self._room_flow, self.room_buttons, self.add_room_button)):
            while flow.count():
                item = flow.takeAt(0)
                if item.widget() is not None and item.widget() is not adder:
                    item.widget().deleteLater()
            buttons.clear()
        for examiner in staff.examiners:
            button = self._button(examiner.name, f"메모에는 '{examiner.short}'(으)로 들어갑니다. 오른쪽 클릭: 고치기 · 지우기",
                                  checkable=True)
            button.clicked.connect(lambda _=False, short=examiner.short: self._examiner_clicked(short))
            button.customContextMenuRequested.connect(
                lambda at, short=examiner.short: self._examiner_menu(short, at))
            button.setEnabled(self._examiners_enabled)
            self.examiner_buttons[examiner.short] = button
            self._examiner_flow.addWidget(button)
        self._examiner_flow.addWidget(self.add_examiner_button)
        for room in staff.rooms:
            button = self._button(room, "오른쪽 클릭: 고치기 · 지우기", checkable=True)
            button.clicked.connect(lambda _=False, room=room: self._room_clicked(room))
            button.customContextMenuRequested.connect(lambda at, room=room: self._room_menu(room, at))
            self.room_buttons[room] = button
            self._room_flow.addWidget(button)
        self._room_flow.addWidget(self.add_room_button)
        self._show_choice()
        self.updateGeometry()

    def _button(self, text: str, tip: str, checkable: bool = False) -> QPushButton:
        button = theme.button(text, "pick" if checkable else "add", self._size)
        button.setToolTip(tip)
        button.setCheckable(checkable)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if checkable:
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        return button

    def _show_choice(self) -> None:
        for short, button in self.examiner_buttons.items():
            button.setChecked(short == self._short)
        for room, button in self.room_buttons.items():
            button.setChecked(room == self._room)

    # ----- choosing -----------------------------------------------------------------------

    def _examiner_clicked(self, short: str) -> None:
        self._short = "" if short == self._short else short
        self._show_choice()
        self.picked.emit(self._short, self._room, False)

    def _room_clicked(self, room: str) -> None:
        self._room = "" if room == self._room else room
        self._show_choice()
        self.picked.emit(self._short, self._room, True)

    # ----- the presets --------------------------------------------------------------------

    def add_examiner(self, name: str, short: str, replacing: str = "") -> None:
        self._change(self._staff.with_examiner(name, short, replacing))

    def remove_examiner(self, short: str) -> None:
        self._change(self._staff.without_examiner(short))

    def add_room(self, room: str, replacing: str = "") -> None:
        self._change(self._staff.with_room(room, replacing))

    def remove_room(self, room: str) -> None:
        self._change(self._staff.without_room(room))

    def _change(self, staff: Staff) -> None:
        self.set_staff(staff)
        self.staff_changed.emit(staff)

    def _add_examiner(self) -> None:
        answer = self._ask_examiner("", "")
        if answer:
            self.add_examiner(*answer)
            short = staff_file.clean(answer[1])
            if self._examiners_enabled and short != self._short:
                self._examiner_clicked(short)

    def _add_room(self) -> None:
        room = self._ask_room("")
        if room:
            self.add_room(room)
            if staff_file.clean(room) != self._room:
                self._room_clicked(staff_file.clean(room))

    def _examiner_menu(self, short: str, at: QPoint) -> None:
        examiner = self._staff.examiner(short)
        button = self.examiner_buttons.get(short)
        if examiner is None or button is None:
            return
        menu = QMenu(self)
        correct = menu.addAction("고치기...")
        remove = menu.addAction("지우기")
        chosen = menu.exec(button.mapToGlobal(at))
        if chosen is correct:
            answer = self._ask_examiner(examiner.name, examiner.short)
            if answer:
                self.add_examiner(*answer, replacing=short)
        elif chosen is remove:
            self.remove_examiner(short)

    def _room_menu(self, room: str, at: QPoint) -> None:
        button = self.room_buttons.get(room)
        if button is None:
            return
        menu = QMenu(self)
        correct = menu.addAction("고치기...")
        remove = menu.addAction("지우기")
        chosen = menu.exec(button.mapToGlobal(at))
        if chosen is correct:
            answer = self._ask_room(room)
            if answer:
                self.add_room(answer, replacing=room)
        elif chosen is remove:
            self.remove_room(room)

    def _examiner_dialog(self, name: str, short: str) -> tuple[str, str] | None:
        taken = {examiner.short for examiner in self._staff.examiners if examiner.short != short}
        dialog = ExaminerDialog(self, name, short, taken)
        return dialog.answer() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _room_dialog(self, room: str) -> str | None:
        answer, ok = QInputDialog.getText(self, "검사실", "검사실 이름 (예: 1검사실, 청력실)", text=room)
        return staff_file.clean(answer) if ok and staff_file.clean(answer) else None


class ExaminerDialog(QDialog):
    """Asks for an examiner's name and the short form printed for them, offering one made from the name."""

    def __init__(self, parent: QWidget | None, name: str = "", short: str = "", taken: set[str] = frozenset()) -> None:
        super().__init__(parent)
        self._taken = set(taken)
        self._short_typed = bool(short)
        self.setWindowTitle("검사자")
        self.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        form = QFormLayout()
        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("예: 김민지")
        self.short_edit = QLineEdit(short)
        self.short_edit.setPlaceholderText("예: KMJ")
        self.short_edit.setMaxLength(12)
        form.addRow("이름", self.name_edit)
        form.addRow("약어", self.short_edit)
        layout.addLayout(form)
        layout.addWidget(theme.label("약어는 결과지 메모 첫 줄에 검사실과 함께 '2검사실, KMJ'처럼 인쇄됩니다.", "faint",
                                     wrap=True))
        self.problem = theme.label("", "hint", wrap=True)
        layout.addWidget(self.problem)
        buttons = QDialogButtonBox()
        self.ok_button = buttons.addButton("저장", QDialogButtonBox.ButtonRole.AcceptRole)
        theme.mark(self.ok_button, kind="primary")
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.name_edit.textEdited.connect(self._offer_short)
        self.short_edit.textEdited.connect(self._short_edited)
        self._check()

    def answer(self) -> tuple[str, str]:
        return staff_file.clean_name(self.name_edit.text()), staff_file.clean(self.short_edit.text())

    def _offer_short(self) -> None:
        if not self._short_typed:
            self.short_edit.setText(staff_file.suggest_short(self.name_edit.text()))
        self._check()

    def _short_edited(self) -> None:
        self._short_typed = bool(self.short_edit.text().strip())
        self._check()

    def _check(self) -> bool:
        name, short = self.answer()
        problem = ""
        if short in self._taken:
            problem = f"약어 '{short}'은(는) 다른 검사자가 쓰고 있습니다. 다른 약어를 적어 주세요."
        self.problem.setText(problem)
        self.ok_button.setEnabled(bool(name and short and not problem))
        return self.ok_button.isEnabled()

    def accept(self) -> None:
        if self._check():
            super().accept()


class StaffDialog(QDialog):
    """Asked before a sheet leaves the program: who did the test, and in which room. What is
    chosen here becomes the first line of the memo, printed on the sheet."""

    def __init__(self, parent: QWidget | None, question: StaffQuestion,
                 save_staff: Callable[[Staff], None] | None = None) -> None:
        super().__init__(parent)
        self._save_staff = save_staff
        self.setWindowTitle("검사자 · 검사실 확인")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(6)
        layout.addWidget(theme.label("검사자 · 검사실 확인", "title"))
        if question.about:
            layout.addWidget(theme.label(question.about, "muted"))
        layout.addWidget(theme.label("고른 검사자의 약어와 검사실이 메모 첫 줄에 들어가 결과지에 인쇄됩니다.", "faint"))
        layout.addSpacing(10)
        self.picker = StaffPicker(question.staff, size="")
        self.picker.set_choice(question.short, question.room)
        self.picker.picked.connect(lambda *_: self._show())
        self.picker.staff_changed.connect(self._staff_changed)
        layout.addWidget(self.picker)
        layout.addSpacing(6)
        self.preview = theme.label("", "section", wrap=True)
        layout.addWidget(self.preview)
        buttons = QDialogButtonBox()
        self.ok_button = buttons.addButton(f"확인하고 {question.action}", QDialogButtonBox.ButtonRole.AcceptRole)
        theme.mark(self.ok_button, kind="primary")
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        self.ok_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._show()

    def answer(self) -> tuple[str, str]:
        return self.picker.choice()

    def _show(self) -> None:
        short, room = self.picker.choice()
        if short:
            examiner = self.picker.staff.examiner(short)
            who = f" ({examiner.name})" if examiner else ""
            self.preview.setText(f"메모 첫 줄: {staff_file.line(short, room)}{who}")
            theme.mark(self.preview, tone="")
        else:
            self.preview.setText("검사자를 골라 주세요.")
            theme.mark(self.preview, tone="warn")
        self.ok_button.setEnabled(bool(short))

    def _staff_changed(self, staff: Staff) -> None:
        if self._save_staff is None:
            return
        try:
            self._save_staff(staff)
        except OSError as error:
            QMessageBox.warning(self, "검사자", f"검사자 목록을 저장하지 못했습니다.\n\n{error}")

    def accept(self) -> None:
        if self.picker.choice()[0]:
            super().accept()
