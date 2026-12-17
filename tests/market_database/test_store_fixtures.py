import pytest
from tis_client.application.ports.store_api_errors import StoreError

from tests.market_database.store_fixtures import (
    item_id,
    listing,
    make_store,
    members,
    refusal,
)


def test_a_seeded_listing_is_onboarded_by_a_request() -> None:
    store = make_store(["AAPL.US"], listings=["MSFT.US"])
    result = store.request_trading_item("MSFT.US", subscribe=["market-database"])
    assert result.trading_item.market_code == "MSFT.US"
    assert members(store) == [result.trading_item.trading_item_id]


def test_an_unseeded_code_is_refused_as_an_unknown_symbol() -> None:
    store = make_store(["AAPL.US"])
    with pytest.raises(StoreError) as caught:
        store.request_trading_item("MSFT.US")
    assert caught.value.problem is not None
    assert caught.value.problem.code == "unknown_provider_symbol"


def test_a_known_code_is_returned_not_onboarded_again() -> None:
    store = make_store(["AAPL.US"], listings=["AAPL.US"])
    result = store.request_trading_item("AAPL.US")
    assert result.trading_item.trading_item_id == item_id(1)


def test_a_refusal_carries_its_problem_code_when_raised_through_fail_next() -> None:
    store = make_store(["AAPL.US"], listings=["MSFT.US"])
    store.fail_next(refusal("unsupported_exchange"), method="request_trading_item")
    with pytest.raises(StoreError) as caught:
        store.request_trading_item("MSFT.US")
    assert caught.value.problem is not None
    assert (caught.value.status, caught.value.problem.code) == (422, "unsupported_exchange")


def test_a_listing_is_not_yet_a_trading_item() -> None:
    assert listing("MSFT.US").trading_item_id is None


def test_make_store_without_listings_is_as_before() -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    assert members(store) == []
    assert store.resolve_trading_items(codes=["AAPL.US"]).resolved == {"AAPL.US": item_id(1)}
