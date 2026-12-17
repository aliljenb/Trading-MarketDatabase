import dataclasses

import pytest

from market_database.domain.subscribed_trading_item.trading_item_store_gateway import (
    Resolution,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)


def make() -> Resolution:
    return Resolution(
        resolved={EodhdCode("AAPL.US"): TradingItemId("itm_1")},
        unknown=frozenset({EodhdCode("ZZZ.US")}),
    )


def test_resolution_compares_by_value() -> None:
    assert make() == make()


def test_resolution_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        make().unknown = frozenset()  # type: ignore[misc]
