"""In-memory implementations of the domain ports, for tests (design § Testing Strategy)."""

import threading
from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.store_synchronizer import CancelSignal, SyncRunListener
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunSnapshot,
    SyncRunState,
    VerificationCounts,
    VerificationResult,
)


class _Recorder:
    """Records calls and fails the next call of a method on request.

    `journal` can be shared by several fakes to check the order of calls
    between them.
    """

    def __init__(self, name: str, journal: list[str] | None = None) -> None:
        self._name = name
        self.journal = journal if journal is not None else []
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self._failures: dict[str | None, list[BaseException]] = defaultdict(list)

    def fail_next(self, exception: BaseException, method: str | None = None) -> None:
        """Make the next call of `method` (any method if `None`) raise `exception`."""
        self._failures[method].append(exception)

    def _enter(self, method: str, *args: Any) -> None:
        self.calls.append((method, args))
        self.journal.append(f"{self._name}.{method}")
        for key in (method, None):
            if self._failures[key]:
                raise self._failures[key].pop(0)

    def calls_of(self, method: str) -> list[tuple[Any, ...]]:
        return [args for name, args in self.calls if name == method]


class InMemorySubscribedTradingItemRepository(_Recorder):
    def __init__(self, journal: list[str] | None = None) -> None:
        super().__init__("repository", journal)
        self._items: dict[EodhdCode, SubscribedTradingItem] = {}

    def list_all(self) -> list[SubscribedTradingItem]:
        self._enter("list_all")
        return [self._items[code] for code in sorted(self._items)]

    def get(self, code: EodhdCode) -> SubscribedTradingItem | None:
        self._enter("get", code)
        return self._items.get(code)

    def present(self, codes: Iterable[EodhdCode]) -> set[EodhdCode]:
        wanted = set(codes)
        self._enter("present", wanted)
        return wanted & set(self._items)

    def add(self, item: SubscribedTradingItem) -> None:
        self._enter("add", item)
        self._items.setdefault(item.code, item)

    def remove(self, code: EodhdCode) -> None:
        self._enter("remove", code)
        self._items.pop(code, None)


class InMemoryPriceDataStore(_Recorder):
    def __init__(self, journal: list[str] | None = None) -> None:
        super().__init__("price_data", journal)
        self.purged: list[TradingItemId] = []

    def purge(self, trading_item_id: TradingItemId) -> None:
        self._enter("purge", trading_item_id)
        self.purged.append(trading_item_id)


class InMemorySyncExclusion(_Recorder):
    def __init__(self, journal: list[str] | None = None) -> None:
        super().__init__("exclusion", journal)
        self.held = False

    def pre_hold(self) -> None:
        """Pretend a Sync Run already holds the lock."""
        self.held = True

    @contextmanager
    def hold(self) -> Iterator[None]:
        self._enter("hold")
        if self.held:
            raise SyncInProgress
        self.held = True
        self.journal.append("exclusion.acquired")
        try:
            yield
        finally:
            self.held = False
            self.journal.append("exclusion.released")


class InMemorySyncStatusReader(_Recorder):
    def __init__(
        self,
        latest: SyncRunSnapshot | None = None,
        latest_succeeded: SyncRunSnapshot | None = None,
        journal: list[str] | None = None,
    ) -> None:
        super().__init__("status", journal)
        self.latest_snapshot = latest
        self.latest_succeeded_snapshot = latest_succeeded

    def latest(self) -> SyncRunSnapshot | None:
        self._enter("latest")
        return self.latest_snapshot

    def latest_succeeded(self) -> SyncRunSnapshot | None:
        self._enter("latest_succeeded")
        return self.latest_succeeded_snapshot


class InMemorySyncTrigger(_Recorder):
    def __init__(self, available: bool = True, journal: list[str] | None = None) -> None:
        super().__init__("trigger", journal)
        self._available = available
        self.running = False

    @property
    def available(self) -> bool:
        return self._available

    def start_manual(self) -> None:
        self._enter("start_manual")
        if self.running:
            raise SyncInProgress
        self.running = True

    def shutdown(self, timeout: float) -> None:
        self._enter("shutdown", timeout)
        self.running = False


def _copy(run: SyncRun) -> SyncRun:
    """A stored run is a copy, as a database row would be."""
    return SyncRun.restore(
        run.id, run.trigger, run.state, run.started_at, run.finished_at, run.error, run.counts
    )


class InMemorySyncRunRepository(_Recorder):
    def __init__(self, journal: list[str] | None = None) -> None:
        super().__init__("sync_runs", journal)
        self._runs: dict[SyncRunId, SyncRun] = {}

    def add(self, run: SyncRun) -> None:
        self._enter("add", run)
        self._runs[run.id] = _copy(run)

    def save(self, run: SyncRun) -> None:
        self._enter("save", run)
        stored = self._runs.get(run.id)
        if stored is not None and stored.state is SyncRunState.RUNNING:
            self._runs[run.id] = _copy(run)

    def running(self) -> SyncRun | None:
        self._enter("running")
        running = [r for r in self._runs.values() if r.state is SyncRunState.RUNNING]
        return _copy(max(running, key=lambda r: r.started_at)) if running else None

    def latest(self) -> SyncRun | None:
        self._enter("latest")
        runs = list(self._runs.values())
        return _copy(max(runs, key=lambda r: r.started_at)) if runs else None

    def latest_succeeded(self) -> SyncRun | None:
        self._enter("latest_succeeded")
        runs = [r for r in self._runs.values() if r.state is SyncRunState.SUCCEEDED]
        return _copy(max(runs, key=lambda r: r.started_at)) if runs else None

    def delete_started_before(self, cutoff: datetime, keep: frozenset[SyncRunId]) -> int:
        self._enter("delete_started_before", cutoff, keep)
        doomed = [i for i, r in self._runs.items() if r.started_at < cutoff and i not in keep]
        for run_id in doomed:
            del self._runs[run_id]
        return len(doomed)

    def all_runs(self) -> list[SyncRun]:
        """Test helper: every stored run, oldest first."""
        return sorted((_copy(r) for r in self._runs.values()), key=lambda r: r.started_at)


class InMemorySyncLockProbe(_Recorder):
    def __init__(self, held: bool = False, journal: list[str] | None = None) -> None:
        super().__init__("probe", journal)
        self.held = held

    def is_held(self) -> bool:
        self._enter("is_held")
        return self.held


class InMemoryStoreSynchronizer(_Recorder):
    """A scripted `StoreSynchronizer`.

    By default it calls `started()` then `finished(outcome)`. The keyword arguments script
    the other behaviours of design § `StoreSynchronizer`.
    """

    WAIT_LIMIT = 5.0

    def __init__(
        self,
        outcome: SyncOutcome | None = None,
        *,
        locked: bool = False,
        error_before_started: Exception | None = None,
        error_after_started: Exception | None = None,
        block_until_cancelled: bool = False,
        ignore_cancel: bool = False,
        journal: list[str] | None = None,
    ) -> None:
        super().__init__("synchronizer", journal)
        self.outcome = outcome or SyncOutcome(
            OutcomeKind.COMPLETED, verification=VerificationResult(VerificationCounts(0, 0))
        )
        self.locked = locked
        self.error_before_started = error_before_started
        self.error_after_started = error_after_started
        self.block_until_cancelled = block_until_cancelled
        self.ignore_cancel = ignore_cancel
        self.started = threading.Event()
        """Set once `listener.started()` has returned."""
        self.release = threading.Event()
        """Lets an `ignore_cancel` run finish."""

    def synchronize(self, listener: SyncRunListener, cancel: CancelSignal) -> None:
        self._enter("synchronize")
        if self.locked:
            raise SyncInProgress
        if self.error_before_started is not None:
            raise self.error_before_started
        listener.started()
        self.started.set()
        if self.error_after_started is not None:
            raise self.error_after_started
        if self.block_until_cancelled:
            self._wait_for(cancel.is_set)
            listener.finished(SyncOutcome(OutcomeKind.INTERRUPTED))
            return
        if self.ignore_cancel:
            self._wait_for(self.release.is_set)
        listener.finished(self.outcome)

    def _wait_for(self, condition: Any) -> None:
        deadline = threading.Event()
        waited = 0.0
        while not condition() and waited < self.WAIT_LIMIT:
            deadline.wait(0.005)
            waited += 0.005


class FakeSyncClock:
    """A `tis_client` `SyncClock` with virtual time: `wait` advances it instead of sleeping."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 17, 10, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def wait(self, wake: threading.Event, seconds: float) -> bool:
        self._now += timedelta(seconds=seconds)
        return wake.is_set()
