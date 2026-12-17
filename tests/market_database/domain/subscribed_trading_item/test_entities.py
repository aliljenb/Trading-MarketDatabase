from datetime import UTC, datetime, timedelta, timezone

import pytest

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)

NOW = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)


def make(
    code: str = "AAPL.US", item_id: str = "itm_1", at: datetime = NOW
) -> SubscribedTradingItem:
    return SubscribedTradingItem.subscribed(EodhdCode(code), TradingItemId(item_id), at)


def test_equal_by_code_regardless_of_id_or_time() -> None:
    other = make(item_id="itm_2", at=NOW + timedelta(days=1))
    assert make() == other
    assert make() != make("MSFT.US")


def test_usable_in_a_set() -> None:
    assert len({make(), make(item_id="itm_9"), make("MSFT.US")}) == 2


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(NaiveTimestamp):
        make(at=datetime(2026, 12, 17, 10, 0))


def test_added_at_is_converted_to_utc() -> None:
    plus_two = timezone(timedelta(hours=2))
    item = make(at=datetime(2026, 12, 17, 12, 0, tzinfo=plus_two))
    assert item.added_at == NOW
    assert item.added_at.utcoffset() == timedelta(0)


def test_not_equal_to_other_types() -> None:
    assert make() != "AAPL.US"
