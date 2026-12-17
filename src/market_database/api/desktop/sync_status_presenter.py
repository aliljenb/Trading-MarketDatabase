"""Mediates between the sync status panel and the sync use cases."""

from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from market_database.api.desktop.background_task import run_in_background
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.errors import SyncInProgress, SyncNotConfigured
from market_database.application.sync_run.dto import SyncStatusDto

REFRESH_INTERVAL_MS = 5000
SHUTDOWN_TIMEOUT_SECONDS = 5.0


class StatusGetter(Protocol):
    def execute(self) -> SyncStatusDto | None: ...


class SyncStarter(Protocol):
    @property
    def available(self) -> bool: ...
    def execute(self) -> None: ...


class SyncStopper(Protocol):
    def execute(self, timeout: float = ...) -> None: ...


class SyncStatusPresenter(QObject):
    sync_running_changed = Signal(bool)

    def __init__(
        self,
        view: SyncStatusView,
        get_status: StatusGetter,
        start_sync: SyncStarter,
        stop_sync: SyncStopper,
        refresh_interval_ms: int = REFRESH_INTERVAL_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._get_status = get_status
        self._start_sync = start_sync
        self._stop_sync = stop_sync
        self._running = False
        self._refreshing = False
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setInterval(refresh_interval_ms)
        self._timer.timeout.connect(self.refresh)
        view.sync_now_requested.connect(self.on_sync_now_requested)

    def start(self) -> None:
        self._view.set_sync_available(self._start_sync.available)
        self.refresh()

    def refresh(self) -> None:
        if self._refreshing or self._closed:
            return
        self._refreshing = True
        run_in_background(
            self._get_status.execute, self._show_status, self._refresh_failed, owner=self._view
        )

    def on_sync_now_requested(self) -> None:
        self._view.show_message("")
        run_in_background(
            self._start_sync.execute,
            lambda _r: self.refresh(),
            self._start_failed,
            owner=self._view,
        )

    def shutdown(self) -> None:
        """Stop polling for good and stop a manual run started by this process."""
        self._closed = True
        self._timer.stop()
        self._stop_sync.execute(SHUTDOWN_TIMEOUT_SECONDS)

    def _show_status(self, status: SyncStatusDto | None) -> None:
        self._refreshing = False
        self._view.set_status(status)
        running = status is not None and status.state == "running"
        if running and not self._closed:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        if running != self._running:
            self._running = running
            self.sync_running_changed.emit(running)

    def _refresh_failed(self, error: Exception) -> None:
        self._refreshing = False
        self._view.show_message(f"Could not read the sync status ({type(error).__name__}).")

    def _start_failed(self, error: Exception) -> None:
        if isinstance(error, SyncInProgress):
            self._view.show_message("A sync is already in progress.")
            self.refresh()
        elif isinstance(error, SyncNotConfigured):
            self._view.show_message("Sync not configured.")
        else:
            self._view.show_message(f"Could not start the sync ({type(error).__name__}).")
