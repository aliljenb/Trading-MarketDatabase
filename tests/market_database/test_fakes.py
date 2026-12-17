from datetime import UTC, datetime

import pytest

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.price_data_store import PriceDataStore
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.sync_exclusion import SyncExclusion
from market_database.domain.sync_run.sync_status_reader import SyncStatusReader
from market_database.domain.sync_run.sync_trigger import SyncTrigger
from market_database.domain.sync_run.value_objects import (
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
)
from tests.market_database.domain.subscribed_trading_item.repository_contract import (
    SubscribedTradingItemRepositoryContract,
)
from tests.market_database.fakes import (
    InMemoryPriceDataStore,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncExclusion,
    InMemorySyncStatusReader,
    InMemorySyncTrigger,
)

AT = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
AAPL = EodhdCode("AAPL.US")


def item() -> SubscribedTradingItem:
    return SubscribedTradingItem.subscribed(AAPL, TradingItemId("itm_1"), AT)


class TestInMemoryRepositoryContract(SubscribedTradingItemRepositoryContract):
    @pytest.fixture
    def repository(self) -> SubscribedTradingItemRepository:
        return InMemorySubscribedTradingItemRepository()


def test_each_fake_satisfies_its_protocol() -> None:
    # mypy checks these assignments.
    repository: SubscribedTradingItemRepository = InMemorySubscribedTradingItemRepository()
    price_data: PriceDataStore = InMemoryPriceDataStore()
    exclusion: SyncExclusion = InMemorySyncExclusion()
    reader: SyncStatusReader = InMemorySyncStatusReader()
    trigger: SyncTrigger = InMemorySyncTrigger()
    assert all([repository, price_data, exclusion, reader, trigger])


def test_failure_injection_works_once_then_clears() -> None:
    repository = InMemorySubscribedTradingItemRepository()
    repository.fail_next(RuntimeError("boom"), "add")
    with pytest.raises(RuntimeError):
        repository.add(item())
    repository.add(item())
    assert repository.list_all() == [item()]


def test_failure_injection_for_a_named_method_ignores_others() -> None:
    repository = InMemorySubscribedTradingItemRepository()
    repository.fail_next(RuntimeError("boom"), "remove")
    repository.add(item())
    with pytest.raises(RuntimeError):
        repository.remove(AAPL)


def test_failure_injection_without_a_method_hits_the_next_call() -> None:
    store = InMemoryPriceDataStore()
    store.fail_next(RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        store.purge(TradingItemId("itm_1"))
    store.purge(TradingItemId("itm_1"))
    assert store.purged == [TradingItemId("itm_1")]


def test_calls_are_recorded() -> None:
    repository = InMemorySubscribedTradingItemRepository()
    repository.get(AAPL)
    repository.present([AAPL])
    assert repository.calls_of("get") == [(AAPL,)]
    assert repository.calls_of("present") == [({AAPL},)]


def test_journal_can_be_shared_to_check_order() -> None:
    journal: list[str] = []
    repository = InMemorySubscribedTradingItemRepository(journal)
    store = InMemoryPriceDataStore(journal)
    repository.get(AAPL)
    store.purge(TradingItemId("itm_1"))
    assert journal == ["repository.get", "price_data.purge"]


def test_exclusion_holds_and_releases() -> None:
    exclusion = InMemorySyncExclusion()
    with exclusion.hold():
        assert exclusion.held
    assert not exclusion.held


def test_pre_held_exclusion_raises_sync_in_progress() -> None:
    exclusion = InMemorySyncExclusion()
    exclusion.pre_hold()
    with pytest.raises(SyncInProgress), exclusion.hold():
        pytest.fail("the block must not run")
    assert exclusion.held


def test_exclusion_is_released_after_an_exception() -> None:
    exclusion = InMemorySyncExclusion()
    with pytest.raises(RuntimeError), exclusion.hold():
        raise RuntimeError
    assert not exclusion.held


def test_status_reader_returns_what_it_was_given() -> None:
    snapshot = SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, AT)
    reader = InMemorySyncStatusReader(latest=snapshot)
    assert reader.latest() == snapshot
    assert reader.latest_succeeded() is None


def test_trigger_rejects_a_second_start_and_resets_on_shutdown() -> None:
    trigger = InMemorySyncTrigger()
    trigger.start_manual()
    with pytest.raises(SyncInProgress):
        trigger.start_manual()
    trigger.shutdown(5.0)
    assert trigger.calls_of("shutdown") == [(5.0,)]
    trigger.start_manual()


def test_trigger_availability_is_configurable() -> None:
    assert InMemorySyncTrigger().available
    assert not InMemorySyncTrigger(available=False).available
