"""Renders the internal list, one row per code, each with a Delete button."""

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto


class SubscribedTradingItemsView(QWidget):
    delete_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._sync_running = False
        self._buttons: dict[str, QPushButton] = {}

        self._title = QLabel("<b>Subscribed trading items</b>")
        self._empty_label = QLabel("No codes yet. Add a code or submit a file.")
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels(["Code", ""])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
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
        self._buttons.clear()
        self._table.setRowCount(len(items))
        for row, item in enumerate(items):
            self._table.setItem(row, 0, QTableWidgetItem(item.code))
            button = QPushButton("Delete")
            button.setObjectName(f"delete_{item.code}")
            button.setEnabled(not self._sync_running)
            button.clicked.connect(lambda _checked=False, code=item.code: self._request(code))
            self._table.setCellWidget(row, 1, button)
            self._buttons[item.code] = button
        self._empty_label.setHidden(bool(items))
        self._table.setHidden(not items)

    def set_sync_running(self, running: bool) -> None:
        self._sync_running = running
        for button in self._buttons.values():
            button.setEnabled(not running)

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
