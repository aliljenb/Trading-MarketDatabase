"""Adapter: asks the sink whether the sync lock is held."""

from tis_client.sinks import Sink, SinkError, SinkLocked

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError

PROBE_OWNER = "market-database-probe"


class TisSyncLockProbe:
    def __init__(self, sink: Sink) -> None:
        self._sink = sink

    def is_held(self) -> bool:
        """Try to take the lock and give it back at once."""
        try:
            lock = self._sink.acquire_lock(owner=PROBE_OWNER)
        except SinkLocked:
            return True
        except SinkError as error:
            raise PersistenceError(error) from error
        with lock:
            return False
