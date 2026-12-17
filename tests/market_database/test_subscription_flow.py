"""End to end over a real MySQL database: the subscription flow with the real adapters.

The `TradingItemStore` is a `FakeStore`; the repository, the price data and the sync lock are
real. Needs `MARKET_DB_TEST_MYSQL_URL` (a database whose name contains "test").
"""

from datetime import date

import pytest
from tis_client.sinks.mysql import MySqlSink

from market_database.application.subscribed_trading_item.commands import (
    AddTradingItem,
    DeleteTradingItem,
    SubscribeCodes,
)
from market_database.application.subscribed_trading_item.queries import (
    ListSubscribedTradingItems,
)
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_subscribed_trading_item_repository import (
    MySqlSubscribedTradingItemRepository,
)
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.price_data_store import TisPriceDataStore
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.sync_exclusion import TisSyncExclusion
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.store_fixtures import (
    SUBSCRIPTION,
    bar,
    item_id,
    make_store,
    members,
    trading_item,
)

pytestmark = pytest.mark.integration

CODES = ["AAPL.US", "MSFT.US", "VOLV-B.ST"]


class App:
    """One "process": fresh objects over the same database and the same store."""

    def __init__(self, mysql_url: str, prefix: str, store) -> None:  # type: ignore[no-untyped-def]
        settings = Settings(mysql_url, "https://tis.example", "k", SUBSCRIPTION, prefix)
        factory = ConnectionFactory(mysql_url)
        ensure_schema(factory)
        self.sink: MySqlSink = build_sink(settings)
        repository = MySqlSubscribedTradingItemRepository(factory)
        gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
        subscribe = SubscribeCodes(repository, gateway)
        self.add = AddTradingItem(subscribe)
        self.list = ListSubscribedTradingItems(repository)
        self.delete = DeleteTradingItem(
            TisSyncExclusion(self.sink), repository, gateway, TisPriceDataStore(self.sink)
        )

    def bars_of(self, number: int) -> int:
        window = (date(2026, 1, 1), date(2026, 12, 31))
        return len(self.sink.get_bars_for_checksum(item_id(number), *window))

    def close(self) -> None:
        self.sink.close()


def test_add_list_delete_under_a_sync_lock_and_restart(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    store = make_store(CODES)
    app = App(mysql_url, table_prefix, store)
    syncing = build_sink(
        Settings(mysql_url, "https://tis.example", "k", SUBSCRIPTION, table_prefix)
    )
    try:
        # Add three codes and list them.
        for code in CODES:
            assert app.add.execute(code).already_present is False
        assert [dto.code for dto in app.list.execute()] == sorted(CODES)
        assert members(store) == [item_id(1), item_id(2), item_id(3)]

        # Give the first item some local price data.
        with app.sink.transaction() as tx:
            tx.upsert_trading_items([trading_item("AAPL.US", 1), trading_item("MSFT.US", 2)])
            tx.apply_bars([bar(1), bar(2)])

        # Delete while another sink holds the sync lock: rejected, nothing changed.
        with syncing.acquire_lock(owner="sync-run"):
            with pytest.raises(SyncInProgress):
                app.delete.execute("AAPL.US")
            assert [dto.code for dto in app.list.execute()] == sorted(CODES)
            assert members(store) == [item_id(1), item_id(2), item_id(3)]
            assert app.bars_of(1) == 1

        # Delete again without the lock: the code and its price data are gone.
        app.delete.execute("AAPL.US")
        assert [dto.code for dto in app.list.execute()] == ["MSFT.US", "VOLV-B.ST"]
        assert members(store) == [item_id(2), item_id(3)]
        assert app.bars_of(1) == 0
        assert app.bars_of(2) == 1  # untouched
    finally:
        app.close()
        syncing.close()

    # "Restart": new objects over the same database show the same list.
    restarted = App(mysql_url, table_prefix, store)
    try:
        assert [dto.code for dto in restarted.list.execute()] == ["MSFT.US", "VOLV-B.ST"]
    finally:
        restarted.close()


def test_resubmitting_a_code_after_a_restart_is_already_present(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    store = make_store(CODES)
    first = App(mysql_url, table_prefix, store)
    try:
        first.add.execute("AAPL.US")
    finally:
        first.close()
    calls = len(store.calls)
    second = App(mysql_url, table_prefix, store)
    try:
        assert second.add.execute("aapl.us").already_present is True
    finally:
        second.close()
    assert len(store.calls) == calls
