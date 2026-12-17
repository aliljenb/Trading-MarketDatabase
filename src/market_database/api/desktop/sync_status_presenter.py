"""Mediates between the sync status panel and the sync use cases."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from market_database.api.desktop.background_task import run_in_background
from market_database.api.desktop.elapsed_time import format_elapsed
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.errors import SyncInProgress
from market_database.application.sync_run.dto import SyncStatusDto

REFRESH_INTERVAL_MS = 5000
RUNNING_REFRESH_INTERVAL_MS = 500
ELAPSED_INTERVAL_MS = 1000
SHUTDOWN_TIMEOUT_SECONDS = 5.0


def _utc_now() -> datetime:
    return datetime.now(UTC)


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
    action_started = Signal()

    def __init__(
        self,
        view: SyncStatusView,
        get_status: StatusGetter,
        start_sync: SyncStarter,
        stop_sync: SyncStopper,
        refresh_interval_ms: int = REFRESH_INTERVAL_MS,
        clock: Callable[[], datetime] = _utc_now,
        elapsed_interval_ms: int = ELAPSED_INTERVAL_MS,
        running_refresh_interval_ms: int = RUNNING_REFRESH_INTERVAL_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._get_status = get_status
        self._start_sync = start_sync
        self._stop_sync = stop_sync
        self._clock = clock
        self._refresh_interval_ms = refresh_interval_ms
        self._running_refresh_interval_ms = running_refresh_interval_ms
        self._running = False
        self._refreshing = False
        self._closed = False
        self._started_at: datetime | None = None
        self._read_failure_shown = False
        # Refreshes for as long as the app is open, so a cron run that starts while the app is
        # idle is noticed. It refreshes more often during a run, so the end shows up quickly.
        self._timer = QTimer(self)
        self._timer.setInterval(refresh_interval_ms)
        self._timer.timeout.connect(self.refresh)
        # Updates the elapsed time of a running run from the clock, without reading the database.
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(elapsed_interval_ms)
        self._elapsed_timer.timeout.connect(self._update_elapsed)
        view.sync_now_requested.connect(self.on_sync_now_requested)

    def start(self) -> None:
        self._view.set_sync_available(self._start_sync.available)
        self.refresh()
        self._timer.start()

    def refresh(self) -> None:
        if self._refreshing or self._closed:
            return
        self._refreshing = True
        run_in_background(
            self._get_status.execute, self._show_status, self._refresh_failed, owner=self._view
        )

    def on_sync_now_requested(self) -> None:
        self._show_message("")
        run_in_background(
            self._start_sync.execute,
            self._sync_started,
            self._start_failed,
            owner=self._view,
        )

    def _sync_started(self, _result: object) -> None:
        self.action_started.emit()
        self.refresh()

    def shutdown(self) -> None:
        """Stop polling for good and stop a manual run started by this process."""
        self._closed = True
        self._timer.stop()
        self._elapsed_timer.stop()
        self._stop_sync.execute(SHUTDOWN_TIMEOUT_SECONDS)

    def _show_status(self, status: SyncStatusDto | None) -> None:
        self._refreshing = False
        if self._read_failure_shown:
            self._show_message("")
        self._view.set_status(status)
        running = status is not None and status.state == "running"
        if status is not None and running and not self._closed:
            self._started_at = status.started_at
            self._update_elapsed()
            if not self._elapsed_timer.isActive():
                self._elapsed_timer.start()
        else:
            self._started_at = None
            self._elapsed_timer.stop()
            self._view.show_elapsed(None)
        if running != self._running:
            self._running = running
            # Only on a change: setting the interval restarts the timer.
            self._timer.setInterval(
                self._running_refresh_interval_ms if running else self._refresh_interval_ms
            )
            self.sync_running_changed.emit(running)

    def _update_elapsed(self) -> None:
        if self._started_at is not None:
            self._view.show_elapsed(format_elapsed(self._started_at, self._clock()))

    def _refresh_failed(self, error: Exception) -> None:
        self._refreshing = False
        self._show_message(f"Could not read the sync status ({type(error).__name__}).")
        self._read_failure_shown = True

    def _start_failed(self, error: Exception) -> None:
        if isinstance(error, SyncInProgress):
            self._show_message("A sync is already in progress.")
            self.refresh()
        else:
            # Only the type: an exception's text may hold a connection URL or an API key.
            self._show_message(f"Could not start sync: {type(error).__name__}")

    def _show_message(self, text: str) -> None:
        """Replace the message; only a read failure is cleared by the next successful read."""
        self._view.show_message(text)
        self._read_failure_shown = False
