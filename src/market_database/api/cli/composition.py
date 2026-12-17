"""The cron command's composition root: builds the use case that runs one Sync Run."""

from collections.abc import Callable
from typing import Any

from tis_client.application.ports.store_api import StoreApi
from tis_client.client import StoreClient
from tis_client.sinks import Sink

from market_database.application.sync_run.commands import RunSyncRun
from market_database.application.sync_run.enums import SyncRunTrigger
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_subscribed_trading_item_repository import (
    MySqlSubscribedTradingItemRepository,
)
from market_database.infrastructure.repositories.mysql_sync_run_repository import (
    MySqlSyncRunRepository,
)
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.store_synchronizer import TisStoreSynchronizer

CLIENT_NAME = "market-database"


def _store_client(settings: Settings) -> StoreApi:
    return StoreClient(settings.tis_base_url, settings.tis_api_key, client_name=CLIENT_NAME)


def build_run_sync_run(
    settings: Settings,
    *,
    connections: Callable[[str], ConnectionFactory] = ConnectionFactory,
    store_client: Callable[[Settings], StoreApi] = _store_client,
    sink: Callable[[Settings], Sink] = build_sink,
    schema: Callable[[Any], None] = ensure_schema,
) -> RunSyncRun:
    """Create the schema if needed and wire the use case for a cron run.

    The keyword arguments are seams for tests. Only `schema` talks to the database here, and
    nothing contacts the TradingItemStore.
    """
    factory = connections(settings.mysql_url)
    schema(factory)
    synchronizer = TisStoreSynchronizer(
        store_client(settings),
        sink(settings),
        settings.tis_subscription,
        SyncRunTrigger.CRON,
        settings.tis_api_key,
    )
    return RunSyncRun(
        synchronizer,
        MySqlSyncRunRepository(factory),
        MySqlSubscribedTradingItemRepository(factory),
    )
