"""Data transfer objects of the Sync Run use cases."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class SyncStatusDto:
    """The latest Sync Run. Times are UTC; the UI converts them to local time."""

    state: str
    trigger: str
    started_at: datetime
    finished_at: datetime | None
    error: str | None
    duration: timedelta | None = None
