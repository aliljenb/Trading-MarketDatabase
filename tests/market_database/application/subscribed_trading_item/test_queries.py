from datetime import UTC, datetime

from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto
from market_database.application.subscribed_trading_item.queries import (
    ListSubscribedTradingItems,
)
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import item_id, make_store

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def test_empty_list() -> None:
    assert ListSubscribedTradingItems(InMemorySubscribedTradingItemRepository()).execute() == []


def test_sorted_by_code_and_each_code_once() -> None:
    repository = InMemorySubscribedTradingItemRepository()
    for number, code in enumerate(["VOLV-B.ST", "AAPL.US", "MSFT.US", "AAPL.US"], start=1):
        repository.add(
            SubscribedTradingItem.subscribed(EodhdCode(code), TradingItemId(item_id(number)), NOW)
        )
    result = ListSubscribedTradingItems(repository).execute()
    assert [dto.code for dto in result] == ["AAPL.US", "MSFT.US", "VOLV-B.ST"]
    assert result[0] == SubscribedTradingItemDto("AAPL.US", item_id(2), NOW)


def test_no_gateway_call_is_made() -> None:
    store = make_store(["AAPL.US"])
    ListSubscribedTradingItems(InMemorySubscribedTradingItemRepository()).execute()
    assert store.calls == []
