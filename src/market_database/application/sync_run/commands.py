"""Write use cases of the Sync Run context."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)
from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.retention import SyncRunRetention
from market_database.domain.sync_run.store_synchronizer import (
    CancelSignal,
    StoreSynchronizer,
)
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.sync_trigger import SyncTrigger
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
)

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


class StartManualSync:
    """Starts a manual Sync Run. `SyncInProgress` passes through."""

    def __init__(self, trigger: SyncTrigger) -> None:
        self._trigger = trigger

    @property
    def available(self) -> bool:
        return self._trigger.available

    def execute(self) -> None:
        self._trigger.start_manual()


class StopManualSync:
    """Stops the manual Sync Run this process started, when the app closes."""

    def __init__(self, trigger: SyncTrigger) -> None:
        self._trigger = trigger

    def execute(self, timeout: float = 5.0) -> None:
        self._trigger.shutdown(timeout)


class _RunRecorder:
    """Turns the synchroniser's callbacks into changes of one Sync Run record."""

    def __init__(
        self,
        repository: SyncRunRepository,
        subscribed_items: SubscribedTradingItemRepository,
        retention: SyncRunRetention,
        trigger: SyncRunTrigger,
        now: Clock,
        on_started: Callable[[], None] | None = None,
    ) -> None:
        self._repository = repository
        self._subscribed_items = subscribed_items
        self._retention = retention
        self._trigger = trigger
        self._now = now
        self._on_started = on_started
        self.run: SyncRun | None = None
        """The record of this run, once `started()` has stored it."""

    def started(self) -> None:
        """Called while the lock is held, so any `running` record is an abandoned one."""
        leftover = self._repository.running()
        if leftover is not None:
            leftover.interrupt(self._now())
            self._repository.save(leftover)
        now = self._now()
        self._repository.delete_started_before(
            self._retention.cutoff(now),
            self._retention.kept(self._repository.latest(), self._repository.latest_succeeded()),
        )
        run = SyncRun.start(SyncRunId.new(), self._trigger, now)
        self._repository.add(run)
        self.run = run
        if self._on_started is not None:
            self._on_started()

    def finished(self, outcome: SyncOutcome) -> None:
        """Called while the lock is still held."""
        run = self._running_run()
        now = self._now()
        if outcome.kind is OutcomeKind.COMPLETED:
            assert outcome.verification is not None  # guaranteed by SyncOutcome
            verification = outcome.verification
            if verification.is_clean:
                run.succeed(now, verification.counts)
            else:
                run.fail(now, verification.failure_message(self._code_of()), verification.counts)
        elif outcome.kind is OutcomeKind.FAILED:
            assert outcome.error is not None  # guaranteed by SyncOutcome
            run.fail(now, outcome.error)
        else:
            run.interrupt(now)
        self._repository.save(run)

    def fail_unexpectedly(self, error: Exception) -> None:
        """Record an error from the synchroniser, if a run was started and is still open."""
        run = self.run
        if run is None or run.state is not SyncRunState.RUNNING:
            return
        run.fail(self._now(), f"Unexpected error ({type(error).__name__})")
        try:
            self._repository.save(run)
        except PersistenceError as save_error:
            # Type names only: a traceback would show `error`, whose text may hold a secret.
            logger.error(
                "could not record the failure of Sync Run %s (%s)",
                run.id,
                type(save_error).__name__,
            )

    def _running_run(self) -> SyncRun:
        if self.run is None:
            raise RuntimeError("the synchroniser reported a result before it started")
        return self.run

    def _code_of(self) -> Callable[[TradingItemId], str]:
        try:
            codes = {
                item.trading_item_id: item.code.value for item in self._subscribed_items.list_all()
            }
        except PersistenceError:
            codes = {}
        return lambda item_id: codes.get(item_id, item_id.value)


class RunSyncRun:
    """Executes one recorded Sync Run."""

    def __init__(
        self,
        synchronizer: StoreSynchronizer,
        repository: SyncRunRepository,
        subscribed_items: SubscribedTradingItemRepository,
        now: Clock = utc_now,
        retention: SyncRunRetention | None = None,
    ) -> None:
        self._synchronizer = synchronizer
        self._repository = repository
        self._subscribed_items = subscribed_items
        self._now = now
        self._retention = retention or SyncRunRetention()

    def execute(
        self,
        trigger: SyncRunTrigger,
        cancel: CancelSignal,
        on_started: Callable[[], None] | None = None,
    ) -> SyncRunSnapshot:
        """Run the sync and return the finished run.

        `SyncInProgress` and errors before the run was recorded pass through with no record.
        An unexpected error afterwards fails the run, then is raised again. So is an error from
        saving the result: the caller must not report a success that is not recorded.
        """
        recorder = _RunRecorder(
            self._repository,
            self._subscribed_items,
            self._retention,
            trigger,
            self._now,
            on_started,
        )
        try:
            self._synchronizer.synchronize(recorder, cancel)
        except SyncInProgress:
            raise
        except Exception as error:
            recorder.fail_unexpectedly(error)
            raise
        run = recorder.run
        if run is None:
            raise RuntimeError("the synchroniser returned without starting a run")
        if run.state is SyncRunState.RUNNING:
            recorder.fail_unexpectedly(RuntimeError("no result"))
        return run.snapshot()
