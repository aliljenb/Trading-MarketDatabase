"""Read-only view of a Sync Run, as the subscription feature sees it."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.sync_run.exceptions import InvalidSyncRunSnapshot


class SyncRunState(Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SyncRunTrigger(Enum):
    MANUAL = "manual"
    CRON = "cron"


@dataclass(frozen=True)
class SyncRunSnapshot:
    """The latest Sync Run. `finished_at` is `None` exactly when running."""

    state: SyncRunState
    trigger: SyncRunTrigger
    started_at: datetime
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        self._require_utc("started_at", self.started_at)
        if self.finished_at is not None:
            self._require_utc("finished_at", self.finished_at)
        running = self.state is SyncRunState.RUNNING
        if running and self.finished_at is not None:
            raise InvalidSyncRunSnapshot("a running run cannot have finished_at")
        if not running and self.finished_at is None:
            raise InvalidSyncRunSnapshot("a finished run needs finished_at")
        if self.error is not None and self.state is not SyncRunState.FAILED:
            raise InvalidSyncRunSnapshot("only a failed run can have an error")

    @staticmethod
    def _require_utc(name: str, value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise NaiveTimestamp(name)
