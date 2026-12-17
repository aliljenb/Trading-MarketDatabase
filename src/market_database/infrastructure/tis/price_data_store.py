"""Adapter: deletes one Trading Item's local price data through the sink."""

from tis_client.sinks import RemovalPolicy, Sink, SinkError

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.subscribed_trading_item.value_objects import TradingItemId


class TisPriceDataStore:
    def __init__(self, sink: Sink) -> None:
        self._sink = sink

    def purge(self, trading_item_id: TradingItemId) -> None:
        try:
            with self._sink.transaction() as transaction:
                transaction.remove_trading_item(trading_item_id.value, RemovalPolicy.PURGE)
        except SinkError as error:
            raise PersistenceError(error) from error
