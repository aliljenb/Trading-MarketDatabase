"""The Sync Run entity."""

from datetime import datetime
from typing import Self

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.sync_run.exceptions import (
    IllegalSyncRunTransition,
    InvalidSyncRunData,
)
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)

INTERRUPTED = "Interrupted"


def _require_utc(name: str, value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise NaiveTimestamp(name)


class SyncRun:
    """One run of the sync, from start to success, failure or interruption. Identified by `id`."""

    __slots__ = ("counts", "error", "finished_at", "id", "started_at", "state", "trigger")

    def __init__(
        self,
        id: SyncRunId,
        trigger: SyncRunTrigger,
        state: SyncRunState,
        started_at: datetime,
        finished_at: datetime | None,
        error: str | None,
        counts: VerificationCounts | None,
    ) -> None:
        _require_utc("started_at", started_at)
        if finished_at is not None:
            _require_utc("finished_at", finished_at)
            if finished_at < started_at:
                raise InvalidSyncRunData("finished_at is before started_at")
        running = state is SyncRunState.RUNNING
        if running and (finished_at is not None or error is not None or counts is not None):
            raise InvalidSyncRunData("a running run has no end time, error or counts")
        if not running and finished_at is None:
            raise InvalidSyncRunData("a finished run needs finished_at")
        if (state is SyncRunState.FAILED) != bool(error):
            raise InvalidSyncRunData("a run has an error exactly when it failed")
        self.id = id
        self.trigger = trigger
        self.state = state
        self.started_at = started_at
        self.finished_at = finished_at
        self.error = error
        self.counts = counts

    @classmethod
    def start(cls, id: SyncRunId, trigger: SyncRunTrigger, at: datetime) -> Self:
        return cls(id, trigger, SyncRunState.RUNNING, at, None, None, None)

    @classmethod
    def restore(
        cls,
        id: SyncRunId,
        trigger: SyncRunTrigger,
        state: SyncRunState,
        started_at: datetime,
        finished_at: datetime | None,
        error: str | None,
        counts: VerificationCounts | None,
    ) -> Self:
        """Rebuild a stored run, checking the same invariants as a live one."""
        return cls(id, trigger, state, started_at, finished_at, error, counts)

    def succeed(self, at: datetime, counts: VerificationCounts) -> None:
        self._leave_running("succeed")
        self._finish(SyncRunState.SUCCEEDED, at, None, counts)

    def fail(self, at: datetime, error: str, counts: VerificationCounts | None = None) -> None:
        self._leave_running("fail")
        self._finish(SyncRunState.FAILED, at, error, counts)

    def interrupt(self, at: datetime) -> None:
        self._leave_running("interrupt")
        self._finish(SyncRunState.FAILED, at, INTERRUPTED, None)

    def snapshot(self) -> SyncRunSnapshot:
        return SyncRunSnapshot(
            state=self.state,
            trigger=self.trigger,
            started_at=self.started_at,
            finished_at=self.finished_at,
            error=self.error,
        )

    def _leave_running(self, action: str) -> None:
        if self.state is not SyncRunState.RUNNING:
            raise IllegalSyncRunTransition(self.id.value, self.state.value, action)

    def _finish(
        self,
        state: SyncRunState,
        at: datetime,
        error: str | None,
        counts: VerificationCounts | None,
    ) -> None:
        # Build a validated copy first, so a bad argument leaves the run untouched.
        checked = SyncRun(self.id, self.trigger, state, self.started_at, at, error, counts)
        self.state = checked.state
        self.finished_at = checked.finished_at
        self.error = checked.error
        self.counts = checked.counts

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SyncRun):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return f"SyncRun({self.id.value!r}, {self.trigger.value}, {self.state.value})"
