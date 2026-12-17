"""Adapter: one Sync Run as one `tis-client` engine run under the sink lock."""

import os
import socket
import threading
from pathlib import Path
from typing import cast

from tis_client.application.ports.store_api import StoreApi
from tis_client.application.ports.sync_clock import SyncClock
from tis_client.sinks import RemovalPolicy, Sink, SinkLocked
from tis_client.sync import (
    PollSchedule,
    ReconcileConfig,
    ReconcileScope,
    SyncConfig,
    SyncEngine,
)

from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.store_synchronizer import CancelSignal, SyncRunListener
from market_database.domain.sync_run.transient_failure_streak import TransientFailureStreak
from market_database.domain.sync_run.value_objects import SyncRunTrigger
from market_database.infrastructure.tis.run_watcher import RunWatcher
from market_database.infrastructure.tis.sync_failure_messages import SyncFailureMessages

_ONE_DAY = 86_400
_VERIFIED_MONTHS = 3


class TisStoreSynchronizer:
    """Runs the engine until the last months are verified, with a `RunWatcher` in charge."""

    def __init__(
        self,
        store: StoreApi,
        sink: Sink,
        subscription: str,
        trigger: SyncRunTrigger,
        api_key: str,
        clock: SyncClock | None = None,
        work_dir: Path | None = None,
    ) -> None:
        self._store = store
        self._sink = sink
        self._subscription = subscription
        self._trigger = trigger
        self._api_key = api_key
        self._clock = clock
        self._work_dir = work_dir

    def synchronize(self, listener: SyncRunListener, cancel: CancelSignal) -> None:
        engine = SyncEngine(self._store, self._sink, self._config(), clock=self._clock)
        watcher = RunWatcher(
            engine,
            listener,
            cancel,
            SyncFailureMessages(self._api_key),
            TransientFailureStreak(),
        )
        engine.on_state_change(watcher.on_transition)
        try:
            # `run_forever` only uses `is_set()` and `wait()` on its stop signal.
            engine.run_forever(stop=cast(threading.Event, cancel))
        except SinkLocked as error:
            raise SyncInProgress from error
        listener_error = watcher.start_error or watcher.finish_error
        if listener_error is not None:
            raise listener_error

    def _config(self) -> SyncConfig:
        return SyncConfig(
            subscription=self._subscription,
            removal_policy=RemovalPolicy.PURGE,
            poll_schedule=PollSchedule.every(_ONE_DAY),
            reconcile=ReconcileConfig(
                schedule=PollSchedule.every(0.001),
                scope=ReconcileScope.recent(_VERIFIED_MONTHS),
                max_trading_items_per_run=None,
            ),
            lock_owner=f"market-database:{socket.gethostname()}:{os.getpid()}:{self._trigger.value}",
            work_dir=self._work_dir,
        )
