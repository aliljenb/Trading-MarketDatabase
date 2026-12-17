"""Serves recorded Sync Runs to readers, recording abandoned runs on the way."""

from market_database.application.sync_run.commands import Clock, utc_now
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.sync_lock_probe import SyncLockProbe
from market_database.domain.sync_run.value_objects import SyncRunSnapshot


class RecordedSyncStatusReader:
    """Implements `SyncStatusReader` over the stored runs."""

    def __init__(self, repository: SyncRunRepository, probe: SyncLockProbe, now: Clock = utc_now):
        self._repository = repository
        self._probe = probe
        self._now = now

    def latest(self) -> SyncRunSnapshot | None:
        self._interrupt_abandoned_run()
        run = self._repository.latest()
        return None if run is None else run.snapshot()

    def latest_succeeded(self) -> SyncRunSnapshot | None:
        """A succeeded run can't be abandoned, so there is no check here."""
        run = self._repository.latest_succeeded()
        return None if run is None else run.snapshot()

    def _interrupt_abandoned_run(self) -> None:
        running = self._repository.running()
        if running is not None and not self._probe.is_held():
            running.interrupt(self._now())
            self._repository.save(running)
