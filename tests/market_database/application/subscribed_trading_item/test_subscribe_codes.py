from datetime import UTC, datetime

import pytest
from tis_client.application.ports.store_api_errors import TransientError
from tis_client.testing import FakeStore

from market_database.application.subscribed_trading_item.commands import SubscribeCodes
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    PersistenceError,
    TradingItemStoreError,
)
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome as O
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members, writes

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
AAPL, MSFT, VOLV, ZZZ = (EodhdCode(c) for c in ("AAPL.US", "MSFT.US", "VOLV-B.ST", "ZZZ.US"))


@pytest.fixture
def repository() -> InMemorySubscribedTradingItemRepository:
    return InMemorySubscribedTradingItemRepository()


def build(store: FakeStore, repository: InMemorySubscribedTradingItemRepository) -> SubscribeCodes:
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    return SubscribeCodes(repository, gateway, now=lambda: NOW)


def test_every_outcome(repository: InMemorySubscribedTradingItemRepository) -> None:
    store = make_store(["AAPL.US", "MSFT.US", "VOLV-B.ST"])
    repository.add(SubscribedTradingItem.subscribed(VOLV, TradingItemId(item_id(3)), NOW))
    summary = build(store, repository).execute([AAPL, MSFT, VOLV, ZZZ])
    assert dict(summary.outcomes) == {
        "AAPL.US": O.ADDED,
        "MSFT.US": O.ADDED,
        "VOLV-B.ST": O.ALREADY_PRESENT,
        "ZZZ.US": O.REJECTED_UNKNOWN,
    }
    assert members(store) == [item_id(1), item_id(2)]
    assert [i.code.value for i in repository.list_all()] == ["AAPL.US", "MSFT.US", "VOLV-B.ST"]
    stored = repository.get(AAPL)
    assert stored is not None
    assert stored.added_at == NOW
    assert stored.trading_item_id == TradingItemId(item_id(1))


def test_all_resolved_ids_go_in_one_subscribe_call(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    build(store, repository).execute([AAPL, MSFT])
    assert writes(store) == ["add_to_subscription"]
    assert [n for n, _ in store.calls].count("resolve_trading_items") == 1


def test_a_resolve_failure_fails_every_remaining_code_only(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US", "VOLV-B.ST"])
    repository.add(SubscribedTradingItem.subscribed(VOLV, TradingItemId(item_id(3)), NOW))
    repository.calls.clear()
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    summary = build(store, repository).execute([AAPL, MSFT, VOLV])
    assert dict(summary.outcomes) == {
        "AAPL.US": O.FAILED,
        "MSFT.US": O.FAILED,
        "VOLV-B.ST": O.ALREADY_PRESENT,
    }
    assert writes(store) == []
    assert repository.calls_of("add") == []


def test_a_subscribe_failure_fails_the_resolved_codes_but_keeps_unknown(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    store.fail_next(TransientError("down"), method="add_to_subscription")
    summary = build(store, repository).execute([AAPL, ZZZ, MSFT])
    assert dict(summary.outcomes) == {
        "AAPL.US": O.FAILED,
        "ZZZ.US": O.REJECTED_UNKNOWN,
        "MSFT.US": O.FAILED,
    }
    assert repository.list_all() == []


def test_a_local_add_failure_fails_one_code_and_a_retry_repairs_it(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    use_case = build(store, repository)
    repository.fail_next(PersistenceError("disk"), "add")
    first = use_case.execute_detailed([AAPL, MSFT])
    assert dict(first.summary.outcomes) == {"AAPL.US": O.FAILED, "MSFT.US": O.ADDED}
    assert isinstance(first.failures["AAPL.US"], PersistenceError)
    assert members(store) == [item_id(1), item_id(2)]  # not rolled back

    retry = use_case.execute([AAPL, MSFT])
    assert dict(retry.outcomes) == {"AAPL.US": O.ADDED, "MSFT.US": O.ALREADY_PRESENT}
    assert members(store) == [item_id(1), item_id(2)]
    assert len(repository.list_all()) == 2


def test_failures_carry_the_cause(repository: InMemorySubscribedTradingItemRepository) -> None:
    store = make_store(["AAPL.US"])
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    result = build(store, repository).execute_detailed([AAPL])
    assert isinstance(result.failures["AAPL.US"], TradingItemStoreError)


def test_a_failing_presence_check_fails_every_code(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"])
    repository.fail_next(PersistenceError("disk"), "present")
    summary = build(store, repository).execute([AAPL, MSFT])
    assert dict(summary.outcomes) == {"AAPL.US": O.FAILED, "MSFT.US": O.FAILED}
    assert store.calls == []


def test_resubmitting_the_same_codes_writes_nothing_to_the_store(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    use_case = build(store, repository)
    use_case.execute([AAPL, MSFT])
    calls_before = len(store.calls)
    summary = use_case.execute([AAPL, MSFT])
    assert dict(summary.outcomes) == {"AAPL.US": O.ALREADY_PRESENT, "MSFT.US": O.ALREADY_PRESENT}
    assert len(store.calls) == calls_before  # not even a resolve call
    assert writes(store) == ["add_to_subscription"]  # only the first submission wrote


def test_duplicate_input_codes_count_once(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"])
    summary = build(store, repository).execute([AAPL, AAPL])
    assert dict(summary.outcomes) == {"AAPL.US": O.ADDED}


def test_an_empty_chunk_does_nothing(repository: InMemorySubscribedTradingItemRepository) -> None:
    store = make_store([])
    assert dict(build(store, repository).execute([]).outcomes) == {}
    assert store.calls == []
