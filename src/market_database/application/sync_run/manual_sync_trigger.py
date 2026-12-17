"""Runs manual Sync Runs in the background for the desktop app."""

import logging
import threading

from market_database.application.sync_run.commands import Clock, RunSyncRun, utc_now
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.value_objects import SyncRunTrigger

logger = logging.getLogger(__name__)


class ManualSyncTrigger:
    """Implements `SyncTrigger`: one manual run at a time, on a daemon thread."""

    def __init__(
        self,
        run_sync_run: RunSyncRun,
        repository: SyncRunRepository,
        now: Clock = utc_now,
    ) -> None:
        self._run_sync_run = run_sync_run
        self._repository = repository
        self._now = now
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()

    @property
    def available(self) -> bool:
        return True

    def start_manual(self) -> None:
        """Return once the run is recorded as running, without waiting for it to end."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise SyncInProgress
            self._cancel = threading.Event()
            ready = threading.Event()
            recorded = threading.Event()
            failure: list[Exception] = []

            def on_started() -> None:
                recorded.set()
                ready.set()

            def work() -> None:
                try:
                    self._run_sync_run.execute(SyncRunTrigger.MANUAL, self._cancel, on_started)
                except Exception as error:  # noqa: BLE001 - logged by type or raised to the caller
                    if recorded.is_set():
                        # The type only: the text or traceback may hold a secret.
                        logger.error(
                            "manual Sync Run failed after it was recorded (%s)",
                            type(error).__name__,
                        )
                    else:
                        failure.append(error)
                finally:
                    ready.set()

            self._thread = threading.Thread(target=work, name="manual-sync", daemon=True)
            self._thread.start()
            ready.wait()
            if failure:
                raise failure[0]

    def shutdown(self, timeout: float) -> None:
        """Stop the manual run of this process, and make sure it ends up recorded as failed."""
        thread = self._thread
        if thread is None or not thread.is_alive():
            return
        self._cancel.set()
        thread.join(timeout)
        if thread.is_alive():
            self._interrupt_running_record()

    def _interrupt_running_record(self) -> None:
        try:
            running = self._repository.running()
            if running is not None:
                running.interrupt(self._now())
                self._repository.save(running)
        except PersistenceError as error:
            logger.error("could not record the interrupted Sync Run (%s)", type(error).__name__)
