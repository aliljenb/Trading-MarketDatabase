"""Adapter: the sink's sync lock as a `SyncExclusion`."""

from collections.abc import Iterator
from contextlib import contextmanager

from tis_client.sinks import Sink, SinkError, SinkLocked

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.exceptions import SyncInProgress

LOCK_OWNER = "market-database-desktop"


class TisSyncExclusion:
    def __init__(self, sink: Sink) -> None:
        self._sink = sink

    @contextmanager
    def hold(self) -> Iterator[None]:
        try:
            lock = self._sink.acquire_lock(owner=LOCK_OWNER)
        except SinkLocked as error:
            raise SyncInProgress from error
        except SinkError as error:
            raise PersistenceError(error) from error
        with lock:
            yield
