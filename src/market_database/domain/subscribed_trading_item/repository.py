"""Port for persisting Subscribed Trading Items."""

from collections.abc import Iterable
from typing import Protocol

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode


class SubscribedTradingItemRepository(Protocol):
    """The internal list. Every method raises `PersistenceError` on failure."""

    def list_all(self) -> list[SubscribedTradingItem]:
        """All items, sorted by code."""
        ...

    def get(self, code: EodhdCode) -> SubscribedTradingItem | None: ...

    def present(self, codes: Iterable[EodhdCode]) -> set[EodhdCode]:
        """The subset of `codes` that is in the list."""
        ...

    def add(self, item: SubscribedTradingItem) -> None:
        """Idempotent: a no-op if the code exists."""
        ...

    def remove(self, code: EodhdCode) -> None:
        """A no-op if the code is absent."""
        ...
