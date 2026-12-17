"""A small world for `TisStoreSynchronizer` tests: a `FakeStore`, a `MemorySink`, a clock."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import cast

from tis_client.contract.messages import ChangesPage
from tis_client.sinks import ReplicaStatistics, Sink
from tis_client.sinks.memory import MemorySink
from tis_client.testing import FakeStore

from market_database.domain.sync_run.sync_outcome import SyncOutcome
from market_database.domain.sync_run.value_objects import SyncRunTrigger
from market_database.infrastructure.tis.store_synchronizer import TisStoreSynchronizer
from tests.market_database.fakes import FakeSyncClock
from tests.market_database.snapshot_fixtures import stage_snapshot_of
from tests.market_database.store_fixtures import (
    SUBSCRIPTION,
    bar,
    item_id,
    make_store,
)


class StoreWithMembershipFeed(FakeStore):
    """A `FakeStore` whose change feed also carries a Subscription's own membership events.

    The plain fake filters events by current membership, so it would hide the removal of an
    item that has just left. The real store keeps announcing those to the Subscription.
    """

    # Test hooks: `on_download` runs before each snapshot file is served and `on_changes` before
    # each page of changes. An item listed in `stale_bars_for` is served with a wrong close, so
    # a repair cannot make it match.
    on_download: Callable[[], None] | None = None
    on_changes: Callable[[], None] | None = None
    stale_bars_for: frozenset[str] = frozenset()

    def download_snapshot_file(self, manifest, file_name, dest):  # type: ignore[no-untyped-def]
        if self.on_download is not None:
            self.on_download()
        return super().download_snapshot_file(manifest, file_name, dest)

    def get_bars(self, trading_item_id, from_date, to_date, as_of_seq=None):  # type: ignore[no-untyped-def]
        response = super().get_bars(trading_item_id, from_date, to_date, as_of_seq)
        if trading_item_id not in self.stale_bars_for:
            return response
        stale = [b.model_copy(update={"close": Decimal("99.99")}) for b in response.bars]
        return response.model_copy(update={"bars": stale})

    def get_changes(
        self, after: int, limit: int = 1000, subscription: str | None = None
    ) -> ChangesPage:
        if self.on_changes is not None:
            self.on_changes()
        page = super().get_changes(after, 10**9, None)
        members = (
            {m.trading_item_id for m in self.iter_subscription_members(subscription or "")}
            if subscription
            else None
        )
        kept = [
            event
            for event in page.changes
            if members is None
            or event.type.startswith("subscription.")
            or event.trading_item_id in members
        ][:limit]
        has_more = len(kept) == limit and any(e.seq > kept[-1].seq for e in page.changes)
        return ChangesPage(
            changes=kept,
            next_cursor=kept[-1].seq if kept else after,
            has_more=has_more,
            head_seq=page.head_seq,
        )


API_KEY = "sk-test-secret"


@dataclass
class Result:
    outcomes: list[SyncOutcome] = field(default_factory=list)
    started: int = 0
    error: BaseException | None = None

    @property
    def outcome(self) -> SyncOutcome:
        assert len(self.outcomes) == 1, self.outcomes
        return self.outcomes[0]


class _Listener:
    def __init__(self, result: Result, hooks: "Hooks") -> None:
        self._result = result
        self._hooks = hooks

    def started(self) -> None:
        self._result.started += 1
        if self._hooks.on_started is not None:
            self._hooks.on_started()

    def finished(self, outcome: SyncOutcome) -> None:
        if self._hooks.on_finished is not None:
            self._hooks.on_finished()
        self._result.outcomes.append(outcome)


@dataclass
class Hooks:
    on_started: Callable[[], None] | None = None
    on_finished: Callable[[], None] | None = None


class World:
    """Items 1 and 2 are in the Subscription and in the store with one bar each."""

    def __init__(
        self, count: int = 3, members: tuple[int, ...] = (1, 2), sink: Sink | None = None
    ) -> None:
        codes = [f"S{n}.US" for n in range(1, count + 1)]
        store = make_store(codes, store_type=StoreWithMembershipFeed)
        assert isinstance(store, StoreWithMembershipFeed)
        self.store: StoreWithMembershipFeed = store
        self.sink: Sink = sink or MemorySink()
        self.clock = FakeSyncClock()
        self.members = members
        self.numbers = tuple(range(1, count + 1))
        self.store.add_bars([bar(n) for n in self.numbers])
        self.store.add_to_subscription(SUBSCRIPTION, [item_id(n) for n in members])
        self.restage()
        self.store.calls.clear()

    def restage(self, numbers: tuple[int, ...] | None = None) -> None:
        stage_snapshot_of(self.store, [item_id(n) for n in (numbers or self.members)])

    def synchronizer(self, trigger: SyncRunTrigger = SyncRunTrigger.CRON) -> TisStoreSynchronizer:
        return TisStoreSynchronizer(
            self.store, self.sink, SUBSCRIPTION, trigger, API_KEY, clock=self.clock
        )

    def run(
        self,
        cancel: threading.Event | None = None,
        hooks: Hooks | None = None,
        synchronizer: TisStoreSynchronizer | None = None,
    ) -> Result:
        """Run one sync on a thread, so a hang fails the test instead of blocking it."""
        result = Result()
        listener = _Listener(result, hooks or Hooks())
        target = synchronizer or self.synchronizer()
        signal = cancel or threading.Event()

        def work() -> None:
            try:
                target.synchronize(listener, signal)
            except BaseException as error:  # noqa: BLE001 - handed to the test
                result.error = error

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(30)
        assert not thread.is_alive(), "the sync did not end"
        return result

    def stored_items(self) -> set[str]:
        return self.sink.get_trading_item_ids()

    def stored_bars(self) -> dict[str, int]:
        statistics = cast(ReplicaStatistics, self.sink)  # both test sinks offer it
        return statistics.count_bars([item_id(n) for n in self.numbers])

    def calls(self, name: str) -> list[dict[str, object]]:
        return [arguments for method, arguments in self.store.calls if method == name]

    def today(self) -> date:
        return self.clock.now().date()
