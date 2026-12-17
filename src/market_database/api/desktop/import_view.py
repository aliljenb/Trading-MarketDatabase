"""File picker, progress line and summary table for a Trading Items file import."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from market_database.application.subscribed_trading_item.dto import ImportProgressDto

OUTCOME_LABELS = {
    "ADDED": "Added",
    "REQUESTED": "Requested",
    "ALREADY_PRESENT": "Already present",
    "REJECTED_MALFORMED": "Rejected - malformed",
    "REJECTED_UNKNOWN": "Rejected - unknown",
    "REJECTED_UNSUPPORTED": "Rejected - unsupported",
    "FAILED": "Failed",
}

REQUESTED_NOTE = "Price data for the requested codes arrives with a later sync."
NOT_PERMITTED_NOTE = (
    "Codes that aren't onboarded failed: the API key may not request trading items. "
    "It needs the scope trading_items:request."
)


class ImportView(QWidget):
    file_chosen = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._button = QPushButton("Submit a file of codes...")
        self._bar = QProgressBar()
        self._bar.hide()
        self._progress = QLabel()
        self._note = QLabel()
        self._note.setWordWrap(True)
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Outcome", "Count", "Codes"])
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Import a file</b>"))
        layout.addWidget(self._button)
        layout.addWidget(self._bar)
        layout.addWidget(self._progress)
        layout.addWidget(self._note)
        layout.addWidget(self._error)
        layout.addWidget(self._table, 1)
        layout.addStretch(0)  # keeps the panel at the top while the table is hidden
        self._button.clicked.connect(self._choose_file)

    def show_progress(self, progress: ImportProgressDto) -> None:
        self._error.setText("")
        self._progress.setText(f"{progress.processed} of {progress.total} codes processed")
        self._bar.setRange(0, max(progress.total, 1))
        self._bar.setValue(progress.processed)
        self._bar.setVisible(progress.state == "running")
        counts = progress.summary.counts
        self._note.setText(self._note_for(progress))
        self._table.setRowCount(len(OUTCOME_LABELS))
        for row, (name, label) in enumerate(OUTCOME_LABELS.items()):
            codes = ", ".join(progress.summary.codes.get(name, []))
            for column, text in enumerate((label, str(counts.get(name, 0)), codes)):
                self._table.setItem(row, column, QTableWidgetItem(text))
        self._table.show()

    @staticmethod
    def _note_for(progress: ImportProgressDto) -> str:
        notes = []
        if progress.summary.counts.get("REQUESTED", 0) > 0:
            notes.append(REQUESTED_NOTE)
        if progress.request_not_permitted:
            notes.append(NOT_PERMITTED_NOTE)
        return " ".join(notes)

    def show_error(self, text: str) -> None:
        self._error.setText(text)

    def error(self) -> str:
        return self._error.text()

    def progress_text(self) -> str:
        return self._progress.text()

    def progress_bar_value(self) -> tuple[int, int]:
        """The bar's value and its maximum."""
        return self._bar.value(), self._bar.maximum()

    def is_progress_bar_visible(self) -> bool:
        return not self._bar.isHidden()

    def note(self) -> str:
        return self._note.text()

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
