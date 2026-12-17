"""Mediates between the deletion panel and the delete-several-codes use case."""

from collections.abc import Callable, Sequence
from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from market_database.api.desktop.deletion_view import DeletionView
from market_database.application.subscribed_trading_item.dto import DeletionProgressDto

POLL_INTERVAL_MS = 1000
SHUTDOWN_WAIT_SECONDS = 5.0


class RunningDeletion(Protocol):
    def progress(self) -> DeletionProgressDto: ...
    def cancel(self) -> None: ...
    def wait(self, timeout: float | None = None) -> bool: ...


class DeletionStarter(Protocol):
    def start(self, codes: Sequence[str]) -> RunningDeletion: ...


class DeletionPresenter(QObject):
    items_changed = Signal()
    deletion_running_changed = Signal(bool)

    def __init__(
        self,
        view: DeletionView,
        starter: DeletionStarter,
        confirm: Callable[[Sequence[str]], bool],
        poll_interval_ms: int = POLL_INTERVAL_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._starter = starter
        self._confirm = confirm
        self._job: RunningDeletion | None = None
        self._selection: list[str] = []
        self._sync_running = False
        self._timer = QTimer(self)
        self._timer.setInterval(poll_interval_ms)
        self._timer.timeout.connect(self.poll)
        view.delete_selected_requested.connect(self.on_delete_selected)

    def set_selection(self, codes: Sequence[str]) -> None:
        self._selection = list(codes)
        self._view.set_selected_count(len(self._selection))
        self._update_button()

    def set_sync_running(self, running: bool) -> None:
        self._sync_running = running
        self._update_button()

    def on_delete_selected(self) -> None:
        """Delete the selected codes (the "Delete selected" button)."""
        if self._can_delete():
            self._delete(list(self._selection))

    def delete_code(self, code: str) -> None:
        """Delete one code (the Delete button on its row), whatever is selected."""
        self._delete([code])

    def _delete(self, codes: Sequence[str]) -> None:
        if self._job is not None or self._sync_running or not codes:
            return
        if not self._confirm(codes):
            return
        self._view.clear_result()
        self._job = self._starter.start(codes)
        self._update_button()
        self.deletion_running_changed.emit(True)
        self.poll()
        if self._job is not None:
            self._timer.start()

    def poll(self) -> None:
        job = self._job
        if job is None:
            return
        progress = job.progress()
        self._view.show_progress(progress)
        if progress.state != "running":
            self._timer.stop()
            self._job = None
            self._update_button()
            self.deletion_running_changed.emit(False)
            self.items_changed.emit()

    def dismiss_summary(self) -> None:
        """Remove the summary of the last deletion, when the trader starts a new action."""
        self._view.clear_result()

    def shutdown(self) -> None:
        """Cancel a running deletion and wait for it, when the window closes."""
        self._timer.stop()
        if self._job is not None:
            self._job.cancel()
            self._job.wait(SHUTDOWN_WAIT_SECONDS)
            self._job = None

    def _can_delete(self) -> bool:
        return bool(self._selection) and not self._sync_running

    def _update_button(self) -> None:
        self._view.set_delete_enabled(self._job is None and self._can_delete())
