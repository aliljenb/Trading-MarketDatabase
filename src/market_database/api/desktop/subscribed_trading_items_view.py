"""Renders the internal list: a checkbox, the code and a Delete button on every row."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from market_database.api.desktop.code_selection import CodeSelection
from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto


class SubscribedTradingItemsView(QWidget):
    delete_requested = Signal(str)
    selection_changed = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._sync_running = False
        self._deletion_running = False
        self._selection = CodeSelection()
        self._updating = False
        self._buttons: dict[str, QPushButton] = {}

        self._title = QLabel("<b>Subscribed trading items</b>")
        self._empty_label = QLabel("No codes yet. Add a code or submit a file.")
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels(["Code", ""])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._table.itemChanged.connect(self._on_item_changed)
        self._message = QLabel()
        self._message.setWordWrap(True)
        self._message.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(self._title)
        layout.addWidget(self._empty_label)
        layout.addWidget(self._table)
        layout.addWidget(self._message)
        self.set_items([])

    def set_items(self, items: Sequence[SubscribedTradingItemDto]) -> None:
        before = self._selection.selected()
        self._selection.replace_items([item.code for item in items])
        self._updating = True
        try:
            self._buttons.clear()
            self._table.setRowCount(len(items))
            for row, item in enumerate(items):
                cell = QTableWidgetItem(item.code)
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                cell.setCheckState(
                    Qt.CheckState.Checked
                    if self._selection.is_selected(item.code)
                    else Qt.CheckState.Unchecked
                )
                self._table.setItem(row, 0, cell)
                button = QPushButton("Delete")
                button.setObjectName(f"delete_{item.code}")
                button.setEnabled(self._delete_allowed())
                button.clicked.connect(lambda _checked=False, code=item.code: self._request(code))
                self._table.setCellWidget(row, 1, button)
                self._buttons[item.code] = button
        finally:
            self._updating = False
        self._empty_label.setHidden(bool(items))
        self._table.setHidden(not items)
        if self._selection.selected() != before:
            self.selection_changed.emit(self._selection.selected())

    def set_sync_running(self, running: bool) -> None:
        self._sync_running = running
        self._refresh_buttons()

    def set_deletion_running(self, running: bool) -> None:
        self._deletion_running = running
        self._refresh_buttons()

    def selected_codes(self) -> list[str]:
        return self._selection.selected()

    def is_checked(self, code: str) -> bool:
        return self._selection.is_selected(code)

    def _delete_allowed(self) -> bool:
        return not (self._sync_running or self._deletion_running)

    def _refresh_buttons(self) -> None:
        for button in self._buttons.values():
            button.setEnabled(self._delete_allowed())

    def _on_item_changed(self, cell: QTableWidgetItem) -> None:
        if self._updating or cell.column() != 0:
            return
        code = cell.text()
        checked = cell.checkState() == Qt.CheckState.Checked
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._selection.select_range(code, checked)
            self._show_selection()
        else:
            if self._selection.is_selected(code) != checked:
                self._selection.toggle(code)
            self.selection_changed.emit(self._selection.selected())

    def _show_selection(self) -> None:
        self._updating = True
        try:
            for row in range(self._table.rowCount()):
                cell = self._table.item(row, 0)
                if cell is not None:
                    cell.setCheckState(
                        Qt.CheckState.Checked
                        if self._selection.is_selected(cell.text())
                        else Qt.CheckState.Unchecked
                    )
        finally:
            self._updating = False
        self.selection_changed.emit(self._selection.selected())

    def show_message(self, text: str) -> None:
        self._message.setText(text)
        self._message.setHidden(not text)

    def codes(self) -> list[str]:
        cells = (self._table.item(row, 0) for row in range(self._table.rowCount()))
        return [cell.text() for cell in cells if cell is not None]

    def delete_button(self, code: str) -> QPushButton:
        return self._buttons[code]

    def message(self) -> str:
        return self._message.text()

    def is_empty_state_shown(self) -> bool:
        return not self._empty_label.isHidden()

    def _request(self, code: str) -> None:
        self.delete_requested.emit(code)
