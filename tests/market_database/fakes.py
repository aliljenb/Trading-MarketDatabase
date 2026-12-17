"""In-memory implementations of the domain ports, for tests (design § Testing Strategy)."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.value_objects import SyncRunSnapshot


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
