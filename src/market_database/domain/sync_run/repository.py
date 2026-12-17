"""Port for persisting Sync Runs."""

from datetime import datetime
from typing import Protocol

from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.value_objects import SyncRunId


class SyncRunRepository(Protocol):
    """Every method raises `PersistenceError` on failure."""

    def add(self, run: SyncRun) -> None: ...

    def save(self, run: SyncRun) -> None:
        """Update the state, `finished_at`, `error` and counts of a stored run.

        A run that is already stored as finished is final: saving over it changes nothing, so
        a caller holding an outdated copy can never overwrite a result.
        """
        ...

    def running(self) -> SyncRun | None: ...

    def latest(self) -> SyncRun | None:
        """The run with the newest `started_at`."""
        ...

    def latest_succeeded(self) -> SyncRun | None: ...

    def delete_started_before(self, cutoff: datetime, keep: frozenset[SyncRunId]) -> int:
        """Delete runs started before `cutoff`, except `keep`. Returns how many were deleted."""
        ...
