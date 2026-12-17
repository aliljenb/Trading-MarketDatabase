"""End to end over a real MySQL database: the subscription flow with the real adapters.

The `TradingItemStore` is a `FakeStore`; the repository, the price data and the sync lock are
real. Needs `MARKET_DB_TEST_MYSQL_URL` (a database whose name contains "test").
"""

from datetime import date

import pytest
from tis_client.application.ports.store_api_errors import TransientError
from tis_client.sinks.mysql import MySqlSink

from market_database.application.subscribed_trading_item.commands import (
    AddTradingItem,
    DeleteTradingItem,
    DeleteTradingItems,
    ImportTradingItemsFile,
    SubscribeCodes,
)
from market_database.application.subscribed_trading_item.queries import (
    ListSubscribedTradingItems,
)
from market_database.domain.subscribed_trading_item.exceptions import LookupFailed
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
        self.import_file = ImportTradingItemsFile(subscribe)
        self.list = ListSubscribedTradingItems(repository)
        self.delete = DeleteTradingItem(
            TisSyncExclusion(self.sink), repository, gateway, TisPriceDataStore(self.sink)
        )
        self.delete_several = DeleteTradingItems(self.delete)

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
            assert app.add.execute(code).outcome == "added"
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


def test_several_codes_are_deleted_in_one_action_under_a_sync_lock_and_after_a_restart(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    store = make_store([*CODES, "NOK.HE"])
    app = App(mysql_url, table_prefix, store)
    syncing = build_sink(
        Settings(mysql_url, "https://tis.example", "k", SUBSCRIPTION, table_prefix)
    )
    selected = ["AAPL.US", "MSFT.US", "VOLV-B.ST"]
    try:
        for code in [*CODES, "NOK.HE"]:
            assert app.add.execute(code).outcome == "added"
        with app.sink.transaction() as tx:
            tx.upsert_trading_items([trading_item("AAPL.US", 1), trading_item("MSFT.US", 2)])
            tx.apply_bars([bar(1), bar(2)])

        # While a sync holds the lock every code fails, and nothing changes.
        with syncing.acquire_lock(owner="sync-run"):
            job = app.delete_several.start(selected)
            assert job.wait(10)
            progress = job.progress()
            assert progress.deleted == ()
            assert {f.reason for f in progress.failed} == {"sync_in_progress"}
            assert len(app.list.execute()) == 4
            assert len(members(store)) == 4
            assert app.bars_of(1) == 1

        # Without the lock the same three codes are deleted everywhere.
        job = app.delete_several.start(selected)
        assert job.wait(10)
        progress = job.progress()
        assert progress.deleted == tuple(selected) and progress.failed == ()
        assert [dto.code for dto in app.list.execute()] == ["NOK.HE"]
        assert members(store) == [item_id(4)]
        assert app.bars_of(1) == 0 and app.bars_of(2) == 0
    finally:
        app.close()
        syncing.close()

    restarted = App(mysql_url, table_prefix, store)
    try:
        assert [dto.code for dto in restarted.list.execute()] == ["NOK.HE"]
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
        assert second.add.execute("aapl.us").outcome == "already_present"
    finally:
        second.close()
    assert len(store.calls) == calls


def test_a_code_that_is_not_onboarded_is_requested_and_a_file_can_request_more(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    store = make_store(["AAPL.US"], listings=["NVDA.US", "AMD.US"])
    first = App(mysql_url, table_prefix, store)
    try:
        assert first.add.execute("nvda.us").outcome == "requested"
        assert [dto.code for dto in first.list.execute()] == ["NVDA.US"]
        assert len(members(store)) == 1  # onboarded and subscribed by the one request call
    finally:
        first.close()

    # After a restart the requested code is already present, and the store is not asked again.
    second = App(mysql_url, table_prefix, store)
    try:
        calls = len(store.calls)
        assert second.add.execute("NVDA.US").outcome == "already_present"
        assert len(store.calls) == calls

        # A file with one known, one onboardable and one unknown code.
        job = second.import_file.start(b"AAPL.US\nAMD.US\nZZZ.US\n")
        assert job.wait(10)
        summary = job.progress().summary
        assert summary.codes["ADDED"] == ["AAPL.US"]
        assert summary.codes["REQUESTED"] == ["AMD.US"]
        assert summary.codes["REJECTED_UNKNOWN"] == ["ZZZ.US"]
        assert [dto.code for dto in second.list.execute()] == ["AAPL.US", "AMD.US", "NVDA.US"]
        assert len(members(store)) == 3
    finally:
        second.close()


def test_a_failed_lookup_changes_nothing_and_the_same_add_works_afterwards(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    store = make_store([], listings=["NVDA.US"])
    app = App(mysql_url, table_prefix, store)
    try:
        store.fail_next(TransientError("down"), method="resolve_trading_items")
        with pytest.raises(LookupFailed):
            app.add.execute("NVDA.US")
        assert app.list.execute() == []
        assert "request_trading_item" not in [name for name, _ in store.calls]
        assert members(store) == []

        # The failure is gone: the same add requests the code.
        assert app.add.execute("NVDA.US").outcome == "requested"
        assert [dto.code for dto in app.list.execute()] == ["NVDA.US"]
        assert len(members(store)) == 1
    finally:
        app.close()
