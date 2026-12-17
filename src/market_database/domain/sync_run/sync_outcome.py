"""How one Sync Run ended, as reported by the synchroniser."""

from dataclasses import dataclass
from enum import Enum

from market_database.domain.sync_run.exceptions import InvalidSyncRunData
from market_database.domain.sync_run.value_objects import VerificationResult


class OutcomeKind(Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


@dataclass(frozen=True)
class SyncOutcome:
    kind: OutcomeKind
    verification: VerificationResult | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        if self.kind is OutcomeKind.COMPLETED:
            if self.verification is None or self.error is not None:
                raise InvalidSyncRunData("a completed outcome has a verification and no error")
        elif self.kind is OutcomeKind.FAILED:
            if not self.error or self.verification is not None:
                raise InvalidSyncRunData("a failed outcome has an error and no verification")
        elif self.verification is not None or self.error is not None:
            raise InvalidSyncRunData("an interrupted outcome has neither verification nor error")
