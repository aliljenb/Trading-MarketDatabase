"""File picker, progress line and summary table for a Trading Items file import."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from market_database.application.subscribed_trading_item.dto import ImportProgressDto

OUTCOME_LABELS = {
    "ADDED": "Added",
    "ALREADY_PRESENT": "Already present",
    "REJECTED_MALFORMED": "Rejected - malformed",
    "REJECTED_UNKNOWN": "Rejected - unknown",
    "FAILED": "Failed",
}


class ImportView(QWidget):
    file_chosen = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._button = QPushButton("Submit a file of codes...")
        self._progress = QLabel()
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Outcome", "Count", "Codes"])
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Import a file</b>"))
        layout.addWidget(self._button)
        layout.addWidget(self._progress)
        layout.addWidget(self._error)
        layout.addWidget(self._table)
        self._button.clicked.connect(self._choose_file)

    def show_progress(self, progress: ImportProgressDto) -> None:
        self._error.setText("")
        self._progress.setText(f"{progress.processed} of {progress.total} codes processed")
        counts = progress.summary.counts
        self._table.setRowCount(len(OUTCOME_LABELS))
        for row, (name, label) in enumerate(OUTCOME_LABELS.items()):
            codes = ", ".join(progress.summary.codes.get(name, []))
            for column, text in enumerate((label, str(counts.get(name, 0)), codes)):
                self._table.setItem(row, column, QTableWidgetItem(text))
        self._table.show()

    def show_error(self, text: str) -> None:
        self._error.setText(text)

    def error(self) -> str:
        return self._error.text()

    def progress_text(self) -> str:
        return self._progress.text()

    def summary_rows(self) -> list[tuple[str, str, str]]:
        def text(row: int, column: int) -> str:
            cell = self._table.item(row, column)
            return cell.text() if cell else ""

        return [(text(r, 0), text(r, 1), text(r, 2)) for r in range(self._table.rowCount())]

    def is_summary_shown(self) -> bool:
        return not self._table.isHidden()

    def click_choose_file(self) -> None:
        self._button.click()

    def _choose_file(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Choose a file of codes", "", "Text files (*.txt *.csv);;All files (*)"
        )
        if path:
            self.file_chosen.emit(path)
