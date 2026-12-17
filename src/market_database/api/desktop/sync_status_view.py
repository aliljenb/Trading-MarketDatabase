"""Shows the latest Sync Run and the "Sync now" button."""

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFormLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from market_database.application.sync_run.dto import SyncStatusDto

NEVER_SYNCED = "Never synced"
NOT_CONFIGURED = "Sync not configured"
_STATE_TEXT = {"running": "Running", "succeeded": "Succeeded", "failed": "Failed"}
_TRIGGER_TEXT = {"manual": "Manual", "cron": "Scheduled (cron)"}


def _local(moment: datetime) -> str:
    return moment.astimezone().strftime("%Y-%m-%d %H:%M:%S")


class SyncStatusView(QWidget):
    sync_now_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._available = True
        self._running = False
        self._state = QLabel(NEVER_SYNCED)
        self._trigger = QLabel()
        self._started = QLabel()
        self._finished = QLabel()
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._message = QLabel()
        self._message.setWordWrap(True)
        self._button = QPushButton("Sync now")

        form = QFormLayout()
        form.addRow("State", self._state)
        form.addRow("Trigger", self._trigger)
        form.addRow("Started", self._started)
        form.addRow("Finished", self._finished)
        form.addRow("Error", self._error)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Sync status</b>"))
        layout.addLayout(form)
        layout.addWidget(self._button)
        layout.addWidget(self._message)
        self._button.clicked.connect(self.sync_now_requested)
        self._refresh_button()

    def set_status(self, status: SyncStatusDto | None) -> None:
        if status is None:
            self._running = False
            self._state.setText(NEVER_SYNCED)
            for label in (self._trigger, self._started, self._finished, self._error):
                label.setText("")
        else:
            self._running = status.state == "running"
            self._state.setText(_STATE_TEXT.get(status.state, status.state))
            self._trigger.setText(_TRIGGER_TEXT.get(status.trigger, status.trigger))
            self._started.setText(_local(status.started_at))
            self._finished.setText(_local(status.finished_at) if status.finished_at else "")
            self._error.setText(status.error or "")
        self._refresh_button()

    def set_sync_available(self, available: bool) -> None:
        self._available = available
        self._refresh_button()

    def show_message(self, text: str) -> None:
        self._message.setText(text)

    def message(self) -> str:
        return self._message.text()

    def state_text(self) -> str:
        return self._state.text()

    def trigger_text(self) -> str:
        return self._trigger.text()

    def started_text(self) -> str:
        return self._started.text()

    def finished_text(self) -> str:
        return self._finished.text()

    def error_text(self) -> str:
        return self._error.text()

    def is_sync_now_enabled(self) -> bool:
        return self._button.isEnabled()

    def sync_now_tooltip(self) -> str:
        return self._button.toolTip()

    def click_sync_now(self) -> None:
        self._button.click()

    def _refresh_button(self) -> None:
        self._button.setEnabled(self._available and not self._running)
        self._button.setToolTip("" if self._available else NOT_CONFIGURED)
