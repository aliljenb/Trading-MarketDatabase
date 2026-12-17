"""Builders for a seeded `tis_client.testing.FakeStore`."""

from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal

from tis_client.contract.bar import Bar
from tis_client.contract.messages import Subscription
from tis_client.contract.trading_item import TradingItem
from tis_client.testing import FakeStore

SUBSCRIPTION = "market-database"


def item_id(number: int) -> str:
    """A valid store id, `itm_` + 26 Crockford characters."""
    return f"itm_{number:026d}"


def trading_item(code: str, number: int) -> TradingItem:
    symbol, exchange = code.split(".")
    return TradingItem.model_validate(
        {
            "trading_item_id": item_id(number),
            "eodhd_code": code,
            "symbol": symbol,
            "exchange": exchange,
            "name": f"{symbol} Inc",
            "asset_type": "stock",
            "currency": "USD",
            "status": "active",
            "updated_seq": 1,
        }
    )


def bar(number: int) -> Bar:
    """One daily bar for the item with id `item_id(number)`."""
    return Bar.model_validate(
        {
            "trading_item_id": item_id(number),
            "date": date(2026, 12, 15),
            "open": Decimal("1.00"),
            "high": Decimal("2.00"),
            "low": Decimal("0.50"),
            "close": Decimal("1.50"),
            "volume": 100,
            "rev": 1,
            "ingested_at": datetime(2026, 12, 16, tzinfo=UTC),
        }
    )


def make_store(codes: Iterable[str], subscription: str = SUBSCRIPTION) -> FakeStore:
    """A store that knows `codes` (ids 1, 2, …) and has an empty `subscription`."""
    items = [trading_item(code, n) for n, code in enumerate(codes, start=1)]
    empty = Subscription(
        name=subscription,
        owner="tests",
        trading_item_ids=[],
        trading_item_count=0,
        include_all=False,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_seq=0,
    )
    return FakeStore(trading_items=items, subscriptions=[empty])


def members(store: FakeStore, subscription: str = SUBSCRIPTION) -> list[str]:
    return sorted(store.get_subscription(subscription).trading_item_ids)


def writes(store: FakeStore) -> list[str]:
    """The names of the store calls that change membership."""
    changing = {"add_to_subscription", "remove_from_subscription", "put_subscription"}
    return [name for name, _ in store.calls if name in changing]
