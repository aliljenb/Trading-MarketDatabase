"""Decides when consecutive transient failures should end a Sync Run."""

from dataclasses import dataclass, replace

from market_database.domain.sync_run.exceptions import InvalidSyncRunData


@dataclass(frozen=True)
class TransientFailureStreak:
    limit: int = 8
    count: int = 0

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise InvalidSyncRunData("the failure limit must be at least 1")
        if self.count < 0:
            raise InvalidSyncRunData("the failure count cannot be negative")

    def failed(self) -> "TransientFailureStreak":
        return replace(self, count=self.count + 1)

    def progressed(self) -> "TransientFailureStreak":
        return replace(self, count=0)

    @property
    def exhausted(self) -> bool:
        return self.count >= self.limit
