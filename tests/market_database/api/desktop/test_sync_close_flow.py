"""Closing the window during a manual sync (design § Testing Strategy, Desktop)."""

from datetime import UTC, datetime

from pytestqt.qtbot import QtBot

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.deletion_presenter import DeletionPresenter
from market_database.api.desktop.deletion_view import DeletionView
from market_database.api.desktop.import_presenter import ImportPresenter
from market_database.api.desktop.import_view import ImportView
from market_database.api.desktop.main_window import MainWindow
from market_database.api.desktop.subscribed_trading_items_presenter import (
    SubscribedTradingItemsPresenter,
)
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.api.desktop.sync_status_presenter import SyncStatusPresenter
from market_database.api.desktop.sync_status_view import SyncStatusView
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
from market_database.application.sync_run.commands import (
    RunSyncRun,
    StartManualSync,
    StopManualSync,
)
from market_database.application.sync_run.manual_sync_trigger import ManualSyncTrigger
from market_database.application.sync_run.queries import GetSyncStatus
from market_database.application.sync_run.sync_status_reader import RecordedSyncStatusReader
from market_database.domain.sync_run.value_objects import SyncRunState
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import (
    InMemoryPriceDataStore,
    InMemoryStoreSynchronizer,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncExclusion,
    InMemorySyncLockProbe,
    InMemorySyncRunRepository,
)
from tests.market_database.store_fixtures import make_store

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


def test_closing_the_window_during_a_sync_stops_it_and_records_it_as_interrupted(
    qtbot: QtBot,
) -> None:
    items = InMemorySubscribedTradingItemRepository()
    runs = InMemorySyncRunRepository()
    synchronizer = InMemoryStoreSynchronizer(block_until_cancelled=True)
    trigger = ManualSyncTrigger(
        RunSyncRun(synchronizer, runs, items, now=lambda: NOW), runs, now=lambda: NOW
    )
    gateway = TisTradingItemStoreGateway(make_store([]), "market-database")
    subscribe_codes = SubscribeCodes(items, gateway)
    list_view, add_view, import_view, sync_view = (
        SubscribedTradingItemsView(),
        AddTradingItemView(),
        ImportView(),
        SyncStatusView(),
    )
    deletion_view = DeletionView()
    delete_item = DeleteTradingItem(
        InMemorySyncExclusion(), items, gateway, InMemoryPriceDataStore()
    )
    window = MainWindow(
        list_view,
        add_view,
        import_view,
        sync_view,
        deletion_view,
        SubscribedTradingItemsPresenter(
            list_view,
            ListSubscribedTradingItems(items),
        ),
        AddTradingItemPresenter(add_view, AddTradingItem(subscribe_codes)),
        ImportPresenter(import_view, ImportTradingItemsFile(subscribe_codes)),
        SyncStatusPresenter(
            sync_view,
            GetSyncStatus(RecordedSyncStatusReader(runs, InMemorySyncLockProbe(held=True))),
            StartManualSync(trigger),
            StopManualSync(trigger),
        ),
        DeletionPresenter(deletion_view, DeleteTradingItems(delete_item), lambda codes: True),
    )
    qtbot.addWidget(window)
    window.show()
    window.start()
    qtbot.waitUntil(sync_view.is_sync_now_enabled, timeout=5000)

    sync_view.click_sync_now()
    qtbot.waitUntil(lambda: sync_view.state_text() == "Running", timeout=5000)
    assert synchronizer.started.is_set()

    window.close()

    [stored] = runs.all_runs()
    assert stored.state is SyncRunState.FAILED
    assert stored.error == "Interrupted"
