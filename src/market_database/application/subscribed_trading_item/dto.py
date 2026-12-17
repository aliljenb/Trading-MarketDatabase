"""Data transfer objects crossing the application boundary (primitives only)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary


@dataclass(frozen=True)
class SubscribedTradingItemDto:
    code: str
    trading_item_id: str
    added_at: datetime


@dataclass(frozen=True)
class AddResultDto:
    code: str
    outcome: Literal["added", "requested", "already_present"]


@dataclass(frozen=True)
class ImportSummaryDto:
    """Counts per outcome name, and the sorted codes per outcome name.

    `codes` leaves out `ALREADY_PRESENT`, which is shown as a count only.
    """

    counts: dict[str, int]
    codes: dict[str, list[str]]

    @classmethod
    def from_summary(cls, summary: ImportSummary) -> "ImportSummaryDto":
        return cls(
            counts={o.name: summary.count(o) for o in ImportOutcome},
            codes={
                o.name: summary.codes(o)
                for o in ImportOutcome
                if o is not ImportOutcome.ALREADY_PRESENT
            },
        )


@dataclass(frozen=True)
class ImportProgressDto:
    processed: int
    total: int
    state: Literal["running", "finished", "cancelled"]
    summary: ImportSummaryDto
    request_not_permitted: bool = False


@dataclass(frozen=True)
class DeletionFailureDto:
    """Why one selected code was not deleted."""

    code: str
    reason: Literal["sync_in_progress", "trading_item_store", "market_database", "unexpected"]


@dataclass(frozen=True)
class DeletionProgressDto:
    """Progress of one Deletion Job; `processed` counts deleted and failed codes together."""

    processed: int
    total: int
    state: Literal["running", "finished", "cancelled"]
    deleted: tuple[str, ...]
    failed: tuple[DeletionFailureDto, ...]
