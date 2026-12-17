"""The Subscribed Trading Item entity."""

from datetime import UTC, datetime
from typing import Self

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)


class SubscribedTradingItem:
    """One EODHD code the Market Database is subscribed to; identified by `code`."""

    __slots__ = ("added_at", "code", "trading_item_id")

    def __init__(self, code: EodhdCode, trading_item_id: TradingItemId, added_at: datetime) -> None:
        if added_at.tzinfo is None or added_at.utcoffset() is None:
            raise NaiveTimestamp("added_at")
        self.code = code
        self.trading_item_id = trading_item_id
        self.added_at = added_at.astimezone(UTC)

    @classmethod
    def subscribed(cls, code: EodhdCode, trading_item_id: TradingItemId, at: datetime) -> Self:
        """Create the entity for a code that has been subscribed in the store."""
        return cls(code, trading_item_id, at)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SubscribedTradingItem):
            return NotImplemented
        return self.code == other.code

    def __hash__(self) -> int:
        return hash(self.code)

    def __repr__(self) -> str:
        return f"SubscribedTradingItem({self.code.value!r}, {self.trading_item_id.value!r})"
