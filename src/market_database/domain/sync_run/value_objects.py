"""Read-only view of a Sync Run, as the subscription feature sees it."""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import ClassVar, Self

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.exceptions import InvalidSyncRunData, InvalidSyncRunSnapshot

INTERRUPTED = "Interrupted"
"""The error of a run that was stopped, or whose process went away."""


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

    @property
    def duration(self) -> timedelta | None:
        """How long the run took, or `None` when that is not known.

        An interrupted run may have ended long before its `finished_at`, which is when the
        interruption was noticed.
        """
        if self.finished_at is None or self.error == INTERRUPTED:
            return None
        return self.finished_at - self.started_at

    @staticmethod
    def _require_utc(name: str, value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise NaiveTimestamp(name)


@dataclass(frozen=True)
class SyncRunId:
    """Identifies one Sync Run: 32 lowercase hex characters."""

    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"[0-9a-f]{32}")

    value: str

    def __post_init__(self) -> None:
        if not self._PATTERN.fullmatch(self.value):
            raise InvalidSyncRunData(
                f"a Sync Run id is 32 lowercase hex characters: {self.value!r}"
            )

    @classmethod
    def new(cls) -> Self:
        return cls(uuid.uuid4().hex)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class VerificationCounts:
    """What one verification checked and repaired."""

    trading_items_checked: int
    months_repaired: int

    def __post_init__(self) -> None:
        if self.trading_items_checked < 0 or self.months_repaired < 0:
            raise InvalidSyncRunData("verification counts cannot be negative")


_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


@dataclass(frozen=True)
class UnrepairedDrift:
    """What stayed different from the store for one Trading Item after its repair."""

    trading_item_id: TradingItemId
    months: tuple[str, ...] = ()
    corporate_actions: bool = False

    def __post_init__(self) -> None:
        if not self.months and not self.corporate_actions:
            raise InvalidSyncRunData("unrepaired drift needs a month or corporate actions")
        if any(not _MONTH.fullmatch(month) for month in self.months):
            raise InvalidSyncRunData(f"months must look like YYYY-MM: {self.months!r}")
        if list(self.months) != sorted(set(self.months)):
            raise InvalidSyncRunData(f"months must be sorted and distinct: {self.months!r}")


@dataclass(frozen=True)
class VerificationResult:
    """The outcome of verifying the last months of the local copy."""

    counts: VerificationCounts
    unrepaired: tuple[UnrepairedDrift, ...] = ()
    rebuilt: bool = False

    def __post_init__(self) -> None:
        if self.rebuilt and self.unrepaired:
            raise InvalidSyncRunData("a rebuilt copy cannot have unrepaired drift")

    @property
    def is_clean(self) -> bool:
        return not self.unrepaired

    def failure_message(self, code_of: Callable[[TradingItemId], str]) -> str:
        """For example `Verification failed: AAPL.US 2026-11, 2026-12; MSFT.US corporate actions`."""
        entries = sorted((code_of(drift.trading_item_id), drift) for drift in self.unrepaired)
        parts = []
        for code, drift in entries:
            details = list(drift.months)
            if drift.corporate_actions:
                details.append("corporate actions")
            parts.append(f"{code} {', '.join(details)}")
        return "Verification failed: " + "; ".join(parts)
