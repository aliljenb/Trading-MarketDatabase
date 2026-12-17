from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from tis_client.application.ports.store_api_errors import TransientError
from tis_client.testing import FakeStore

from market_database.application.subscribed_trading_item.commands import (
    AddTradingItem,
    SubscribeCodes,
)
from market_database.application.subscribed_trading_item.dto import AddResultDto
from market_database.domain.subscribed_trading_item.exceptions import (
    LookupFailed,
    MalformedEodhdCode,
    PersistenceError,
    RequestNotPermitted,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import Resolution
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode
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
)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def build(
    codes: list[str], listings: list[str] | None = None
) -> tuple[AddTradingItem, FakeStore, InMemorySubscribedTradingItemRepository]:
    store = make_store(codes, listings=listings or [])
    repository = InMemorySubscribedTradingItemRepository()
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    use_case = AddTradingItem(SubscribeCodes(repository, gateway, now=lambda: NOW))
    return use_case, store, repository


@pytest.mark.parametrize("raw", ["AAPL.US", " aapl.us ", "volv-b.st"])
def test_validate_accepts_a_well_formed_code_without_any_call(raw: str) -> None:
    use_case, store, repository = build(["AAPL.US"])
    assert use_case.validate(raw) is None
    assert store.calls == [] and repository.calls == []


@pytest.mark.parametrize("raw", ["AAPL", "", "   ", "BRK.B.US"])
def test_validate_rejects_a_malformed_code_without_any_call(raw: str) -> None:
    use_case, store, repository = build(["AAPL.US"])
    with pytest.raises(MalformedEodhdCode):
        use_case.validate(raw)
    assert store.calls == [] and repository.calls == []


def test_added_and_normalised() -> None:
    use_case, store, repository = build(["AAPL.US"])
    assert use_case.execute(" aapl.us ") == AddResultDto("AAPL.US", "added")
    assert members(store) == [item_id(1)]
    assert len(repository.list_all()) == 1


def test_a_code_that_is_not_onboarded_is_requested() -> None:
    use_case, store, repository = build([], listings=["NVDA.US"])
    assert use_case.execute("nvda.us") == AddResultDto("NVDA.US", "requested")
    assert [i.code.value for i in repository.list_all()] == ["NVDA.US"]
    assert len(members(store)) == 1


def test_already_present() -> None:
    use_case, store, _ = build(["AAPL.US"])
    use_case.execute("AAPL.US")
    calls = len(store.calls)
    assert use_case.execute("AAPL.US") == AddResultDto("AAPL.US", "already_present")
    assert len(store.calls) == calls


@pytest.mark.parametrize("raw", ["", "  ", "AAPL", "AAPL.US.X"])
def test_malformed_input_makes_no_outbound_call(raw: str) -> None:
    use_case, store, repository = build(["AAPL.US"])
    with pytest.raises(MalformedEodhdCode):
        use_case.execute(raw)
    assert store.calls == []
    assert repository.calls == []


def test_a_code_outside_the_symbols_is_unknown() -> None:
    use_case, _, repository = build(["AAPL.US"])
    with pytest.raises(UnknownEodhdCode) as caught:
        use_case.execute("ZZZ.US")
    assert caught.value.code == "ZZZ.US"
    assert repository.list_all() == []


@pytest.mark.parametrize(
    ("problem_code", "reason"),
    [
        ("unsupported_exchange", UnsupportedReason.EXCHANGE),
        ("unsupported_asset_type", UnsupportedReason.ASSET_TYPE),
    ],
)
def test_an_unsupported_code_names_the_reason(problem_code: str, reason: UnsupportedReason) -> None:
    use_case, store, repository = build([], listings=["NVDA.US"])
    store.fail_next(refusal(problem_code), method="request_trading_item")
    with pytest.raises(UnsupportedEodhdCode) as caught:
        use_case.execute("NVDA.US")
    assert (caught.value.code, caught.value.reason) == ("NVDA.US", reason)
    assert repository.list_all() == []


def test_a_missing_scope_is_not_permitted() -> None:
    use_case, store, repository = build([], listings=["NVDA.US"])
    store.fail_next(refusal("insufficient_scope", 403), method="request_trading_item")
    with pytest.raises(RequestNotPermitted) as caught:
        use_case.execute("NVDA.US")
    assert "NVDA.US" in str(caught.value)
    assert repository.list_all() == []


def test_store_failure_names_the_code() -> None:
    use_case, store, repository = build(["AAPL.US"])
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    with pytest.raises(TradingItemStoreError) as caught:
        use_case.execute("AAPL.US")
    assert "AAPL.US" in str(caught.value)
    assert isinstance(caught.value, LookupFailed)
    assert isinstance(caught.value.__cause__, TradingItemStoreError)
    assert repository.list_all() == []


def test_a_code_the_store_gives_no_answer_for_is_a_failed_lookup_naming_the_code() -> None:
    class Silent(TisTradingItemStoreGateway):
        def resolve(self, codes: Sequence[EodhdCode]) -> Resolution:
            return Resolution({}, frozenset())

    store = make_store(["AAPL.US"])
    repository = InMemorySubscribedTradingItemRepository()
    use_case = AddTradingItem(
        SubscribeCodes(repository, Silent(store, SUBSCRIPTION), now=lambda: NOW)
    )
    with pytest.raises(LookupFailed) as caught:
        use_case.execute("AAPL.US")
    assert "AAPL.US" in str(caught.value)
    assert repository.list_all() == []
    assert "request_trading_item" not in [name for name, _ in store.calls]


def test_a_failed_subscribe_call_is_not_a_failed_lookup() -> None:
    use_case, store, repository = build(["AAPL.US"])
    store.fail_next(TransientError("down"), method="add_to_subscription")
    with pytest.raises(TradingItemStoreError) as caught:
        use_case.execute("AAPL.US")
    assert not isinstance(caught.value, LookupFailed)
    assert "AAPL.US" in str(caught.value)
    assert repository.list_all() == []


def test_a_failed_request_names_the_code_and_adds_nothing() -> None:
    use_case, store, repository = build([], listings=["NVDA.US"])
    store.fail_next(TransientError("down"), method="request_trading_item")
    with pytest.raises(TradingItemStoreError) as caught:
        use_case.execute("NVDA.US")
    assert "NVDA.US" in str(caught.value)
    assert not isinstance(caught.value, RequestNotPermitted)
    assert repository.list_all() == []


def test_local_failure_names_the_code_and_a_retry_repairs() -> None:
    use_case, store, repository = build(["AAPL.US"])
    repository.fail_next(PersistenceError("disk"), "add")
    with pytest.raises(PersistenceError) as caught:
        use_case.execute("AAPL.US")
    assert "AAPL.US" in str(caught.value)
    assert members(store) == [item_id(1)]
    assert use_case.execute("AAPL.US") == AddResultDto("AAPL.US", "added")
    assert len(repository.list_all()) == 1


def test_a_requested_code_whose_local_add_failed_is_added_on_retry() -> None:
    use_case, store, repository = build([], listings=["NVDA.US"])
    repository.fail_next(PersistenceError("disk"), "add")
    with pytest.raises(PersistenceError):
        use_case.execute("NVDA.US")
    assert len(members(store)) == 1
    assert use_case.execute("NVDA.US") == AddResultDto("NVDA.US", "added")
    assert len(repository.list_all()) == 1
