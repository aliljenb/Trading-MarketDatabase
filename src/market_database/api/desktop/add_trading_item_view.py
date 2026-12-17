"""A text field and an Add button for one code."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class AddTradingItemView(QWidget):
    add_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._input = QLineEdit()
        self._input.setPlaceholderText("EODHD code, e.g. AAPL.US")
        self._button = QPushButton("Add")
        self._busy_bar = QProgressBar()
        self._busy_bar.setRange(0, 0)  # no percentage: the length of the call is not known
        self._busy_bar.hide()
        self._message = QLabel()
        self._message.setWordWrap(True)

        row = QHBoxLayout()
        row.addWidget(self._input, 1)
        row.addWidget(self._button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Add a code</b>"))
        layout.addLayout(row)
        layout.addWidget(self._busy_bar)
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
        self._busy_bar.setVisible(busy)

    def is_busy(self) -> bool:
        return not self._button.isEnabled()

    def is_busy_bar_visible(self) -> bool:
        return not self._busy_bar.isHidden()

    def busy_bar_range(self) -> tuple[int, int]:
        return self._busy_bar.minimum(), self._busy_bar.maximum()

    def click_add(self) -> None:
        self._button.click()

    def _submit(self) -> None:
        raw = self._input.text()
        if not raw.strip():
            self.show_message("Enter a code, for example AAPL.US.")
            return
        self.add_requested.emit(raw)
