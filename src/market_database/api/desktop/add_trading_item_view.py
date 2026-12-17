"""A text field and an Add button for one code."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


class AddTradingItemView(QWidget):
    add_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._input = QLineEdit()
        self._input.setPlaceholderText("EODHD code, e.g. AAPL.US")
        self._button = QPushButton("Add")
        self._message = QLabel()
        self._message.setWordWrap(True)

        row = QHBoxLayout()
        row.addWidget(self._input, 1)
        row.addWidget(self._button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Add a code</b>"))
        layout.addLayout(row)
        layout.addWidget(self._message)

        self._button.clicked.connect(self._submit)
        self._input.returnPressed.connect(self._submit)

    def show_message(self, text: str) -> None:
        self._message.setText(text)

    def message(self) -> str:
        return self._message.text()

    def set_input(self, text: str) -> None:
        self._input.setText(text)

    def clear_input(self) -> None:
        self._input.clear()

    def set_busy(self, busy: bool) -> None:
        self._button.setEnabled(not busy)
        self._input.setEnabled(not busy)

    def is_busy(self) -> bool:
        return not self._button.isEnabled()

    def click_add(self) -> None:
        self._button.click()

    def _submit(self) -> None:
        raw = self._input.text()
        if not raw.strip():
            self.show_message("Enter a code, for example AAPL.US.")
            return
        self.add_requested.emit(raw)
