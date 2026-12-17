from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from tis_client.application.ports.store_api_errors import TransientError
from tis_client.testing import FakeStore

from market_database.application.subscribed_trading_item.commands import (
    SubscribeCodes,
    SubscribeResult,
)
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    LookupFailed,
    PersistenceError,
    RequestNotPermitted,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome as O
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import Resolution
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import (
    SUBSCRIPTION,
    item_id,
    make_store,
    members,
    refusal,
    writes,
)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
AAPL, MSFT, VOLV, ZZZ, NVDA, AMD = (
    EodhdCode(c) for c in ("AAPL.US", "MSFT.US", "VOLV-B.ST", "ZZZ.US", "NVDA.US", "AMD.US")
)


@dataclass
class Run:
    """Everything a chunk yielded, merged."""

    results: list[SubscribeResult]

    @property
    def outcomes(self) -> dict[str, O]:
        merged: dict[str, O] = {}
        for result in self.results:
            assert not merged.keys() & result.summary.outcomes.keys()  # each code once
            merged.update(result.summary.outcomes)
        return merged

    @property
    def causes(self) -> dict[str, Exception]:
        return {k: v for result in self.results for k, v in result.causes.items()}


@pytest.fixture
def repository() -> InMemorySubscribedTradingItemRepository:
    return InMemorySubscribedTradingItemRepository()


def build(store: FakeStore, repository: InMemorySubscribedTradingItemRepository) -> SubscribeCodes:
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    return SubscribeCodes(repository, gateway, now=lambda: NOW)


def run(use_case: SubscribeCodes, codes: Sequence[EodhdCode]) -> Run:
    return Run(list(use_case.execute(codes)))


def test_every_outcome(repository: InMemorySubscribedTradingItemRepository) -> None:
    store = make_store(["AAPL.US", "MSFT.US", "VOLV-B.ST"], listings=["NVDA.US"])
    repository.add(SubscribedTradingItem.subscribed(VOLV, TradingItemId(item_id(3)), NOW))
    done = run(build(store, repository), [AAPL, MSFT, VOLV, NVDA, ZZZ])
    assert done.outcomes == {
        "AAPL.US": O.ADDED,
        "MSFT.US": O.ADDED,
        "VOLV-B.ST": O.ALREADY_PRESENT,
        "NVDA.US": O.REQUESTED,
        "ZZZ.US": O.REJECTED_UNKNOWN,
    }
    assert isinstance(done.causes["ZZZ.US"], UnknownEodhdCode)
    assert [i.code.value for i in repository.list_all()] == [
        "AAPL.US",
        "MSFT.US",
        "NVDA.US",
        "VOLV-B.ST",
    ]
    stored = repository.get(AAPL)
    assert stored is not None
    assert stored.added_at == NOW
    assert stored.trading_item_id == TradingItemId(item_id(1))
    assert len(members(store)) == 3  # AAPL, MSFT and the requested NVDA


def test_all_resolved_ids_go_in_one_subscribe_call(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    run(build(store, repository), [AAPL, MSFT])
    assert writes(store) == ["add_to_subscription"]
    assert [n for n, _ in store.calls].count("resolve_trading_items") == 1


def test_the_known_codes_come_first_and_each_request_has_its_own_result(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"], listings=["NVDA.US", "AMD.US"])
    done = run(build(store, repository), [NVDA, AAPL, AMD])
    assert [dict(r.summary.outcomes) for r in done.results] == [
        {"AAPL.US": O.ADDED},
        {"NVDA.US": O.REQUESTED},
        {"AMD.US": O.REQUESTED},
    ]


def test_a_chunk_without_known_codes_yields_only_the_request_results(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([], listings=["NVDA.US"])
    done = run(build(store, repository), [NVDA])
    assert [dict(r.summary.outcomes) for r in done.results] == [{"NVDA.US": O.REQUESTED}]


def test_a_request_subscribes_in_the_same_call(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([], listings=["NVDA.US"])
    run(build(store, repository), [NVDA])
    assert writes(store) == []  # no separate add_to_subscription
    assert [n for n, _ in store.calls].count("request_trading_item") == 1
    assert len(members(store)) == 1


def test_a_resolve_failure_fails_every_remaining_code_and_requests_nothing(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US", "VOLV-B.ST"], listings=["NVDA.US"])
    repository.add(SubscribedTradingItem.subscribed(VOLV, TradingItemId(item_id(3)), NOW))
    repository.calls.clear()
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    done = run(build(store, repository), [AAPL, MSFT, VOLV, NVDA])
    assert done.outcomes == {
        "AAPL.US": O.FAILED,
        "MSFT.US": O.FAILED,
        "NVDA.US": O.FAILED,
        "VOLV-B.ST": O.ALREADY_PRESENT,
    }
    assert all(isinstance(done.causes[c], LookupFailed) for c in ("AAPL.US", "MSFT.US", "NVDA.US"))
    assert writes(store) == []
    assert "request_trading_item" not in [n for n, _ in store.calls]
    assert repository.calls_of("add") == []


def test_a_subscribe_failure_fails_the_resolved_codes_and_still_handles_the_rest(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    store.fail_next(TransientError("down"), method="add_to_subscription")
    done = run(build(store, repository), [AAPL, ZZZ, MSFT])
    assert done.outcomes == {
        "AAPL.US": O.FAILED,
        "ZZZ.US": O.REJECTED_UNKNOWN,
        "MSFT.US": O.FAILED,
    }
    assert repository.list_all() == []
    for code in ("AAPL.US", "MSFT.US"):  # the lookup worked, so this is not a failed lookup
        assert isinstance(done.causes[code], TradingItemStoreError)
        assert not isinstance(done.causes[code], LookupFailed)


def test_a_local_add_failure_fails_one_code_and_a_retry_repairs_it(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    use_case = build(store, repository)
    repository.fail_next(PersistenceError("disk"), "add")
    first = run(use_case, [AAPL, MSFT])
    assert first.outcomes == {"AAPL.US": O.FAILED, "MSFT.US": O.ADDED}
    assert isinstance(first.causes["AAPL.US"], PersistenceError)
    assert members(store) == [item_id(1), item_id(2)]  # not rolled back

    retry = run(use_case, [AAPL, MSFT])
    assert retry.outcomes == {"AAPL.US": O.ADDED, "MSFT.US": O.ALREADY_PRESENT}
    assert members(store) == [item_id(1), item_id(2)]
    assert len(repository.list_all()) == 2


def test_a_requested_code_whose_local_add_fails_is_added_on_retry(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([], listings=["NVDA.US"])
    use_case = build(store, repository)
    repository.fail_next(PersistenceError("disk"), "add")
    first = run(use_case, [NVDA])
    assert first.outcomes == {"NVDA.US": O.FAILED}
    assert isinstance(first.causes["NVDA.US"], PersistenceError)
    assert len(members(store)) == 1  # onboarded and subscribed, not rolled back

    retry = run(use_case, [NVDA])
    assert retry.outcomes == {"NVDA.US": O.ADDED}  # now onboarded, so it resolves
    assert len(repository.list_all()) == 1


def test_failures_carry_the_cause(repository: InMemorySubscribedTradingItemRepository) -> None:
    store = make_store(["AAPL.US"])
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    done = run(build(store, repository), [AAPL])
    assert isinstance(done.causes["AAPL.US"], LookupFailed)


def test_a_failing_presence_check_fails_every_code(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"])
    repository.fail_next(PersistenceError("disk"), "present")
    done = run(build(store, repository), [AAPL, MSFT])
    assert done.outcomes == {"AAPL.US": O.FAILED, "MSFT.US": O.FAILED}
    assert len(done.results) == 1
    assert store.calls == []


@pytest.mark.parametrize(
    ("problem_code", "reason"),
    [
        ("unsupported_exchange", UnsupportedReason.EXCHANGE),
        ("unsupported_asset_type", UnsupportedReason.ASSET_TYPE),
    ],
)
def test_an_unsupported_code_is_rejected_with_its_reason(
    repository: InMemorySubscribedTradingItemRepository,
    problem_code: str,
    reason: UnsupportedReason,
) -> None:
    store = make_store([], listings=["NVDA.US"])
    store.fail_next(refusal(problem_code), method="request_trading_item")
    done = run(build(store, repository), [NVDA])
    assert done.outcomes == {"NVDA.US": O.REJECTED_UNSUPPORTED}
    cause = done.causes["NVDA.US"]
    assert isinstance(cause, UnsupportedEodhdCode)
    assert cause.reason is reason
    assert repository.list_all() == []


def test_one_failed_request_leaves_the_others_unaffected(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([], listings=["NVDA.US", "AMD.US"])
    store.fail_next(TransientError("down"), method="request_trading_item")
    done = run(build(store, repository), [NVDA, AMD])
    assert done.outcomes == {"NVDA.US": O.FAILED, "AMD.US": O.REQUESTED}
    assert [i.code.value for i in repository.list_all()] == ["AMD.US"]
    assert not isinstance(done.causes["NVDA.US"], LookupFailed)


def test_a_missing_scope_fails_the_rest_without_asking_the_store_again(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"], listings=["NVDA.US", "AMD.US", "ZZZ.US"])
    store.fail_next(refusal("insufficient_scope", 403), method="request_trading_item")
    done = run(build(store, repository), [AAPL, NVDA, AMD, ZZZ])
    assert done.outcomes == {
        "AAPL.US": O.ADDED,
        "NVDA.US": O.FAILED,
        "AMD.US": O.FAILED,
        "ZZZ.US": O.FAILED,
    }
    assert all(isinstance(done.causes[c], RequestNotPermitted) for c in ("NVDA.US", "AMD.US"))
    assert [n for n, _ in store.calls].count("request_trading_item") == 1
    assert len(done.results) == 2  # the known code, then one result for all the failed ones


def test_stopping_between_two_requests_leaves_the_rest_untouched(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([], listings=["NVDA.US", "AMD.US"])
    results = build(store, repository).execute([NVDA, AMD])
    first = next(results)
    results.close()
    assert dict(first.summary.outcomes) == {"NVDA.US": O.REQUESTED}
    assert [i.code.value for i in repository.list_all()] == ["NVDA.US"]
    assert [n for n, _ in store.calls].count("request_trading_item") == 1
    assert len(members(store)) == 1  # nothing subscribed but not stored


def test_resubmitting_the_same_codes_writes_nothing_to_the_store(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US", "MSFT.US"], listings=["NVDA.US"])
    use_case = build(store, repository)
    run(use_case, [AAPL, MSFT, NVDA])
    calls_before = len(store.calls)
    done = run(use_case, [AAPL, MSFT, NVDA])
    assert done.outcomes == {
        "AAPL.US": O.ALREADY_PRESENT,
        "MSFT.US": O.ALREADY_PRESENT,
        "NVDA.US": O.ALREADY_PRESENT,
    }
    assert len(store.calls) == calls_before  # not even a resolve call
    assert writes(store) == ["add_to_subscription"]  # only the first submission wrote


def test_duplicate_input_codes_count_once(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store(["AAPL.US"])
    done = run(build(store, repository), [AAPL, AAPL])
    assert done.outcomes == {"AAPL.US": O.ADDED}


def test_an_empty_chunk_yields_nothing(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    store = make_store([])
    assert run(build(store, repository), []).results == []
    assert store.calls == []


def test_a_code_the_store_gives_no_answer_for_fails_and_is_not_requested(
    repository: InMemorySubscribedTradingItemRepository,
) -> None:
    class SilentAboutMsft(TisTradingItemStoreGateway):
        def resolve(self, codes: Sequence[EodhdCode]) -> Resolution:
            answer = super().resolve(codes)
            return Resolution(answer.resolved, answer.unknown - {MSFT})

    store = make_store(["AAPL.US"], listings=["MSFT.US", "NVDA.US"])
    use_case = SubscribeCodes(repository, SilentAboutMsft(store, SUBSCRIPTION), now=lambda: NOW)
    result = run(use_case, [AAPL, MSFT, NVDA])
    assert result.outcomes == {"AAPL.US": O.ADDED, "MSFT.US": O.FAILED, "NVDA.US": O.REQUESTED}
    assert isinstance(result.causes["MSFT.US"], LookupFailed)
    assert repository.get(MSFT) is None
    assert len(members(store)) == 2  # AAPL and NVDA only
