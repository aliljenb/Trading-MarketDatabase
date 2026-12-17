"""The import outcome of every code in one submission."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome


class OverlappingSummaries(ValueError):
    """Two summaries were merged although they share a key."""

    def __init__(self, keys: frozenset[str]) -> None:
        self.keys = keys
        super().__init__(f"Summaries overlap on: {', '.join(sorted(keys))}")


@dataclass(frozen=True)
class ImportSummary:
    """One outcome per key (a normalised code or a malformed line)."""

    outcomes: Mapping[str, ImportOutcome] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "outcomes", MappingProxyType(dict(self.outcomes)))

    def merge(self, other: "ImportSummary") -> "ImportSummary":
        overlap = frozenset(self.outcomes) & frozenset(other.outcomes)
        if overlap:
            raise OverlappingSummaries(overlap)
        return ImportSummary({**self.outcomes, **other.outcomes})

    def count(self, outcome: ImportOutcome) -> int:
        return sum(1 for value in self.outcomes.values() if value is outcome)

    def codes(self, outcome: ImportOutcome) -> list[str]:
        return sorted(key for key, value in self.outcomes.items() if value is outcome)
