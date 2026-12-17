from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from tis_client.application.ports.store_api_errors import TransientError

from market_database.application.subscribed_trading_item.commands import (
    DeleteTradingItem,
    SubscribeCodes,
)
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    MalformedEodhdCode,
    PersistenceError,
    TradingItemStoreError,
)
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import Resolution
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import (
    InMemoryPriceDataStore,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncExclusion,
)
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members

AAPL = EodhdCode("AAPL.US")
AAPL_ID = TradingItemId(item_id(1))
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


class JournalGateway:
    """Delegates to the real gateway and writes to the shared journal."""

    def __init__(self, inner: TisTradingItemStoreGateway, journal: list[str]) -> None:
        self._inner = inner
        self._journal = journal

    def resolve(self, codes: Sequence[EodhdCode]) -> Resolution:
        return self._inner.resolve(codes)

    def request(self, code: EodhdCode) -> TradingItemId:
        return self._inner.request(code)

    def subscribe(self, ids: Sequence[TradingItemId]) -> None:
        self._inner.subscribe(ids)

    def unsubscribe(self, ids: Sequence[TradingItemId]) -> None:
        self._journal.append("gateway.unsubscribe")
        self._inner.unsubscribe(ids)


class World:
    def __init__(self) -> None:
        self.journal: list[str] = []
        self.store = make_store(["AAPL.US", "MSFT.US"])
        self.repository = InMemorySubscribedTradingItemRepository(self.journal)
        self.price_data = InMemoryPriceDataStore(self.journal)
        self.exclusion = InMemorySyncExclusion(self.journal)
        gateway = TisTradingItemStoreGateway(self.store, SUBSCRIPTION)
        self.use_case = DeleteTradingItem(
            self.exclusion, self.repository, JournalGateway(gateway, self.journal), self.price_data
        )
        list(SubscribeCodes(self.repository, gateway, now=lambda: NOW).execute([AAPL]))
        self.journal.clear()
        self.repository.calls.clear()
        self.store.calls.clear()

    def is_subscribed(self) -> bool:
        return item_id(1) in members(self.store)

    def in_list(self) -> bool:
        return self.repository.get(AAPL) is not None


def test_success_runs_the_steps_in_order_inside_the_lock() -> None:
    world = World()
    world.use_case.execute("aapl.us")
    assert not world.is_subscribed()
    assert world.price_data.purged == [AAPL_ID]
    assert not world.in_list()
    assert [e for e in world.journal if e != "repository.get"] == [
        "exclusion.hold",
        "exclusion.acquired",
        "gateway.unsubscribe",
        "price_data.purge",
        "repository.remove",
        "exclusion.released",
    ]
    assert world.journal.index("repository.get") < world.journal.index("gateway.unsubscribe")


def test_an_absent_code_is_a_no_op() -> None:
    world = World()
    world.use_case.execute("MSFT.US")
    assert world.price_data.purged == []
    assert world.repository.calls_of("remove") == []
    assert [n for n, _ in world.store.calls if n == "remove_from_subscription"] == []
    assert world.is_subscribed()


def test_unsubscribe_failure_changes_nothing_and_a_retry_finishes() -> None:
    world = World()
    world.store.fail_next(TransientError("down"), method="remove_from_subscription")
    with pytest.raises(TradingItemStoreError):
        world.use_case.execute("AAPL.US")
    assert world.is_subscribed() and world.in_list() and world.price_data.purged == []
    assert not world.exclusion.held
    world.use_case.execute("AAPL.US")
    assert not world.is_subscribed() and not world.in_list()
    assert world.price_data.purged == [AAPL_ID]


def test_purge_failure_leaves_the_code_listed_and_a_retry_finishes() -> None:
    world = World()
    world.price_data.fail_next(PersistenceError("disk"), "purge")
    with pytest.raises(PersistenceError):
        world.use_case.execute("AAPL.US")
    assert not world.is_subscribed() and world.in_list()
    assert world.repository.calls_of("remove") == []
    world.use_case.execute("AAPL.US")
    assert not world.in_list()
    assert world.price_data.purged == [AAPL_ID]


def test_remove_failure_leaves_the_code_listed_without_price_data_and_a_retry_finishes() -> None:
    world = World()
    world.repository.fail_next(PersistenceError("disk"), "remove")
    with pytest.raises(PersistenceError):
        world.use_case.execute("AAPL.US")
    assert not world.is_subscribed() and world.in_list()
    assert world.price_data.purged == [AAPL_ID]
    world.use_case.execute("AAPL.US")
    assert not world.in_list()


def test_a_running_sync_blocks_the_delete_and_nothing_changes() -> None:
    world = World()
    world.exclusion.pre_hold()
    with pytest.raises(SyncInProgress):
        world.use_case.execute("AAPL.US")
    assert world.repository.calls == []
    assert world.is_subscribed() and world.in_list() and world.price_data.purged == []


def test_malformed_input_is_rejected_before_the_lock() -> None:
    world = World()
    with pytest.raises(MalformedEodhdCode):
        world.use_case.execute("nope")
    assert world.exclusion.calls == []


def test_the_item_type_is_kept() -> None:
    world = World()
    item = world.repository.get(AAPL)
    assert isinstance(item, SubscribedTradingItem)
