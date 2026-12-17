"""The desktop app's composition root: the only place that builds concrete adapters."""

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSettings
from tis_client.application.ports.store_api import StoreApi
from tis_client.client import StoreClient
from tis_client.sinks import Sink

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.confirm_deletion_dialog import confirm_deletion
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
from market_database.api.desktop.window_layout import WindowLayout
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
from market_database.application.sync_run.enums import SyncRunTrigger
from market_database.application.sync_run.manual_sync_trigger import ManualSyncTrigger
from market_database.application.sync_run.queries import GetSyncStatus
from market_database.application.sync_run.sync_status_reader import RecordedSyncStatusReader
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_subscribed_trading_item_repository import (
    MySqlSubscribedTradingItemRepository,
)
from market_database.infrastructure.repositories.mysql_sync_run_repository import (
    MySqlSyncRunRepository,
)
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.price_data_store import TisPriceDataStore
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.store_synchronizer import TisStoreSynchronizer
from market_database.infrastructure.tis.sync_exclusion import TisSyncExclusion
from market_database.infrastructure.tis.sync_lock_probe import TisSyncLockProbe
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)

CLIENT_NAME = "market-database-desktop"


def _store_client(settings: Settings) -> StoreApi:
    return StoreClient(settings.tis_base_url, settings.tis_api_key, client_name=CLIENT_NAME)


def _preferences() -> QSettings:
    return QSettings("MarketDatabase", "Desktop")


def build_main_window(
    settings: Settings,
    *,
    connections: Callable[[str], ConnectionFactory] = ConnectionFactory,
    store_client: Callable[[Settings], StoreApi] = _store_client,
    sink: Callable[[Settings], Sink] = build_sink,
    schema: Callable[[Any], None] = ensure_schema,
    preferences: Callable[[], QSettings] = _preferences,
) -> MainWindow:
    """Create the schema if needed and wire the whole object graph.

    The keyword arguments are seams for tests; production uses the defaults. Only `schema`
    talks to the database while building.
    """
    factory = connections(settings.mysql_url)
    schema(factory)

    repository = MySqlSubscribedTradingItemRepository(factory)
    store = store_client(settings)
    gateway = TisTradingItemStoreGateway(store, settings.tis_subscription)
    shared_sink = sink(settings)
    price_data = TisPriceDataStore(shared_sink)
    exclusion = TisSyncExclusion(shared_sink)
    sync_runs = MySqlSyncRunRepository(factory)
    status_reader = RecordedSyncStatusReader(sync_runs, TisSyncLockProbe(shared_sink))
    synchronizer = TisStoreSynchronizer(
        store,
        shared_sink,
        settings.tis_subscription,
        SyncRunTrigger.MANUAL,
        settings.tis_api_key,
    )
    sync_trigger = ManualSyncTrigger(RunSyncRun(synchronizer, sync_runs, repository), sync_runs)

    subscribe_codes = SubscribeCodes(repository, gateway)
    list_view = SubscribedTradingItemsView()
    add_view = AddTradingItemView()
    import_view = ImportView()
    sync_view = SyncStatusView()
    deletion_view = DeletionView()
    delete_item = DeleteTradingItem(exclusion, repository, gateway, price_data)
    return MainWindow(
        list_view,
        add_view,
        import_view,
        sync_view,
        deletion_view,
        SubscribedTradingItemsPresenter(
            list_view,
            ListSubscribedTradingItems(repository),
        ),
        AddTradingItemPresenter(add_view, AddTradingItem(subscribe_codes)),
        ImportPresenter(import_view, ImportTradingItemsFile(subscribe_codes)),
        SyncStatusPresenter(
            sync_view,
            GetSyncStatus(status_reader),
            StartManualSync(sync_trigger),
            StopManualSync(sync_trigger),
        ),
        DeletionPresenter(deletion_view, DeleteTradingItems(delete_item), confirm_deletion),
        WindowLayout(preferences()),
    )
