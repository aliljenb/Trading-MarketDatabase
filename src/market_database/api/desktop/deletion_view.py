"""The selected count, the Delete selected button, the progress bar and the result summary."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from market_database.application.subscribed_trading_item.dto import DeletionProgressDto

REASON_TEXTS = {
    "sync_in_progress": "Failed: a sync is in progress",
    "trading_item_store": "Failed: the TradingItemStore call failed",
    "market_database": "Failed: the Market Database failed",
    "unexpected": "Failed: unexpected error",
}
DELETED_TEXT = "Deleted"


class DeletionView(QWidget):
    delete_selected_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._count = QLabel("0 selected")
        self._button = QPushButton("Delete selected")
        self._button.setEnabled(False)
        self._bar = QProgressBar()
        self._bar.hide()
        self._progress = QLabel()
        self._progress.hide()
        self._summary = QLabel()
        self._summary.hide()
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels(["Code", "Result"])
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(self._count)
        layout.addWidget(self._button)
        layout.addWidget(self._bar)
        layout.addWidget(self._progress)
        layout.addWidget(self._summary)
        layout.addWidget(self._table)
        self._button.clicked.connect(self.delete_selected_requested)

    def set_selected_count(self, count: int) -> None:
        self._count.setText(f"{count} selected")

    def set_delete_enabled(self, enabled: bool) -> None:
        self._button.setEnabled(enabled)

    def clear_result(self) -> None:
        self._summary.hide()
        self._table.hide()
        self._table.setRowCount(0)

    def show_progress(self, progress: DeletionProgressDto) -> None:
        running = progress.state == "running"
        self._bar.setRange(0, max(progress.total, 1))
        self._bar.setValue(progress.processed)
        self._progress.setText(f"{progress.processed} of {progress.total} codes processed")
        self._bar.setVisible(running)
        self._progress.setVisible(running)
        if running:
            return
        rows = [(f.code, REASON_TEXTS[f.reason]) for f in progress.failed]
        rows += [(code, DELETED_TEXT) for code in progress.deleted]
        self._summary.setText(f"Deleted: {len(progress.deleted)}. Failed: {len(progress.failed)}.")
        self._summary.show()
        self._table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, text in enumerate(values):
                self._table.setItem(row, column, QTableWidgetItem(text))
        self._table.setVisible(bool(rows))

    def selected_count_text(self) -> str:
        return self._count.text()

    def is_delete_enabled(self) -> bool:
        return self._button.isEnabled()

    def click_delete_selected(self) -> None:
        self._button.click()

    def progress_text(self) -> str:
        return self._progress.text()

    def progress_bar_value(self) -> tuple[int, int]:
        return self._bar.value(), self._bar.maximum()

    def is_progress_shown(self) -> bool:
        return not self._bar.isHidden() and not self._progress.isHidden()

    def summary_text(self) -> str:
        return self._summary.text()

    def is_summary_shown(self) -> bool:
        return not self._summary.isHidden()

    def result_rows(self) -> list[tuple[str, str]]:
        def text(row: int, column: int) -> str:
            cell = self._table.item(row, column)
            return cell.text() if cell else ""

        return [(text(r, 0), text(r, 1)) for r in range(self._table.rowCount())]
