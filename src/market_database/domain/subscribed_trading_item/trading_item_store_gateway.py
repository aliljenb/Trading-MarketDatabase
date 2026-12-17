"""Port for this context's calls to the `TradingItemStore`."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)


@dataclass(frozen=True)
class Resolution:
    """The store's answer for a batch of codes."""

    resolved: Mapping[EodhdCode, TradingItemId]
    unknown: frozenset[EodhdCode]


class TradingItemStoreGateway(Protocol):
    """Every method raises `TradingItemStoreError` on failure."""

    def resolve(self, codes: Sequence[EodhdCode]) -> Resolution: ...

    def subscribe(self, ids: Sequence[TradingItemId]) -> None:
        """Idempotent: an id that is already a member counts as success."""
        ...

    def unsubscribe(self, ids: Sequence[TradingItemId]) -> None:
        """Idempotent: an id that is not a member counts as success."""
        ...
