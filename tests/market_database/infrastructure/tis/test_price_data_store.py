from datetime import date

import pytest
from tis_client.sinks.mysql import MySqlSink

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.price_data_store import TisPriceDataStore
from market_database.infrastructure.tis.sink_factory import build_sink
from tests.market_database.store_fixtures import bar, item_id, trading_item

pytestmark = pytest.mark.integration


def make_sink(mysql_url: str, prefix: str) -> MySqlSink:
    return build_sink(Settings(mysql_url, "https://tis.example", "k", "market-database", prefix))


def bars_of(sink: MySqlSink, number: int) -> int:
    return len(sink.get_bars_for_checksum(item_id(number), date(2026, 1, 1), date(2026, 12, 31)))


def test_purge_removes_only_that_items_bars(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    try:
        with sink.transaction() as tx:
            tx.upsert_trading_items([trading_item("AAPL.US", 1), trading_item("MSFT.US", 2)])
            tx.apply_bars([bar(1), bar(2)])
        TisPriceDataStore(sink).purge(TradingItemId(item_id(1)))
        assert bars_of(sink, 1) == 0
        assert bars_of(sink, 2) == 1
        assert item_id(1) not in sink.get_trading_item_ids()
    finally:
        sink.close()


def test_purging_an_unknown_id_is_not_an_error(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    try:
        TisPriceDataStore(sink).purge(TradingItemId(item_id(9)))
        TisPriceDataStore(sink).purge(TradingItemId(item_id(9)))
    finally:
        sink.close()
