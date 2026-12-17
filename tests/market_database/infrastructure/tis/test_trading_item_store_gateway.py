from types import SimpleNamespace

import pytest
from tis_client.application.ports.store_api_errors import NotFound, TransientError

from market_database.domain.subscribed_trading_item.exceptions import TradingItemStoreError
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import (
    Resolution,
    TradingItemStoreGateway,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members

AAPL = EodhdCode("AAPL.US")
MSFT = EodhdCode("MSFT.US")
ZZZ = EodhdCode("ZZZ.US")


def test_resolve_splits_known_and_unknown_codes() -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    gateway: TradingItemStoreGateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    assert gateway.resolve([AAPL, ZZZ, MSFT]) == Resolution(
        resolved={AAPL: TradingItemId(item_id(1)), MSFT: TradingItemId(item_id(2))},
        unknown=frozenset({ZZZ}),
    )
    assert store.calls == [
        ("resolve_trading_items", {"codes": ["AAPL.US", "ZZZ.US", "MSFT.US"], "isins": ()})
    ]


def test_resolve_of_no_codes_makes_no_call() -> None:
    store = make_store([])
    resolution = TisTradingItemStoreGateway(store, SUBSCRIPTION).resolve([])
    assert resolution == Resolution(resolved={}, unknown=frozenset())
    assert store.calls == []


def test_fifty_codes_go_in_one_resolve_call() -> None:
    codes = [f"C{n}.US" for n in range(50)]
    store = make_store(codes)
    resolution = TisTradingItemStoreGateway(store, SUBSCRIPTION).resolve(
        [EodhdCode(c) for c in codes]
    )
    assert len(resolution.resolved) == 50
    assert [name for name, _ in store.calls] == ["resolve_trading_items"]


def test_subscribe_adds_members_and_is_idempotent() -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    ids = [TradingItemId(item_id(1)), TradingItemId(item_id(2))]
    gateway.subscribe(ids)
    gateway.subscribe(ids[:1])
    assert members(store) == [item_id(1), item_id(2)]
    assert store.calls[0] == (
        "add_to_subscription",
        {"name": SUBSCRIPTION, "trading_item_ids": [item_id(1), item_id(2)]},
    )


def test_unsubscribe_removes_members_and_a_non_member_is_fine() -> None:
    store = make_store(["AAPL.US", "MSFT.US"])
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    gateway.subscribe([TradingItemId(item_id(1)), TradingItemId(item_id(2))])
    gateway.unsubscribe([TradingItemId(item_id(1))])
    gateway.unsubscribe([TradingItemId(item_id(1))])
    assert members(store) == [item_id(2)]


def test_empty_id_lists_make_no_call() -> None:
    store = make_store([])
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    gateway.subscribe([])
    gateway.unsubscribe([])
    assert store.calls == []


def _call(gateway: TradingItemStoreGateway, method: str) -> None:
    ids = [TradingItemId(item_id(1))]
    if method == "resolve":
        gateway.resolve([AAPL])
    elif method == "subscribe":
        gateway.subscribe(ids)
    else:
        gateway.unsubscribe(ids)


@pytest.mark.parametrize("method", ["resolve", "subscribe", "unsubscribe"])
def test_store_failures_become_trading_item_store_errors(method: str) -> None:
    store = make_store(["AAPL.US"])
    error = TransientError("store unreachable")
    store.fail_next(error)
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    with pytest.raises(TradingItemStoreError) as caught:
        _call(gateway, method)
    assert caught.value.cause is error


def test_an_unknown_subscription_is_a_store_error() -> None:
    store = make_store(["AAPL.US"])
    gateway = TisTradingItemStoreGateway(store, "no-such-subscription")
    with pytest.raises(TradingItemStoreError) as caught:
        gateway.subscribe([TradingItemId(item_id(1))])
    assert isinstance(caught.value.cause, NotFound)


def test_a_malformed_id_from_the_store_is_a_store_error() -> None:
    class BadStore:
        def resolve_trading_items(self, codes: list[str], isins: tuple[str, ...] = ()) -> object:
            return SimpleNamespace(resolved={"AAPL.US": "bogus"}, unknown=[])

    gateway = TisTradingItemStoreGateway(BadStore(), SUBSCRIPTION)  # type: ignore[arg-type]
    with pytest.raises(TradingItemStoreError):
        gateway.resolve([AAPL])
