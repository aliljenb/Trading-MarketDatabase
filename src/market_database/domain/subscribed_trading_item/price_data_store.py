"""Port for deleting the local price data of one Trading Item."""

from typing import Protocol

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId


class PriceDataStore(Protocol):
    def purge(self, trading_item_id: TradingItemId) -> None:
        """Delete all local price data of the item in one transaction.

        Idempotent. Raises `PersistenceError` on failure.
        """
        ...
