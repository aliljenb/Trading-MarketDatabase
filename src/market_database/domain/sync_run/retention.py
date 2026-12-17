"""Which old Sync Run records may be deleted."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.value_objects import SyncRunId


@dataclass(frozen=True)
class SyncRunRetention:
    max_age: timedelta = timedelta(days=90)

    def cutoff(self, now: datetime) -> datetime:
        """Runs started before this are old enough to be deleted."""
        return now - self.max_age

    def kept(
        self, latest: SyncRun | None, latest_succeeded: SyncRun | None
    ) -> frozenset[SyncRunId]:
        """The runs that are never deleted, however old."""
        return frozenset(run.id for run in (latest, latest_succeeded) if run is not None)
