"""Behaviour every `SubscribedTradingItemRepository` must show.

Subclass it in a `Test*` class and provide the `repository` fixture. The
in-memory fake (F1t) and the MySQL adapter (I6t) both run it.
"""

from datetime import UTC, datetime

import pytest

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)

AT = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)


def item(code: str, item_id: str = "itm_1") -> SubscribedTradingItem:
    return SubscribedTradingItem.subscribed(EodhdCode(code), TradingItemId(item_id), AT)


class SubscribedTradingItemRepositoryContract:
    @pytest.fixture
    def repository(self) -> SubscribedTradingItemRepository:
        raise NotImplementedError("Provide the repository under test")

    def test_list_all_is_empty_at_first(self, repository: SubscribedTradingItemRepository) -> None:
        assert repository.list_all() == []

    def test_list_all_is_sorted_by_code(self, repository: SubscribedTradingItemRepository) -> None:
        for code in ("VOLV-B.ST", "AAPL.US", "MSFT.US"):
            repository.add(item(code))
        assert [i.code.value for i in repository.list_all()] == ["AAPL.US", "MSFT.US", "VOLV-B.ST"]

    def test_adding_twice_leaves_one_row(self, repository: SubscribedTradingItemRepository) -> None:
        repository.add(item("AAPL.US", "itm_1"))
        repository.add(item("AAPL.US", "itm_2"))
        listed = repository.list_all()
        assert len(listed) == 1
        assert listed[0].trading_item_id == TradingItemId("itm_1")

    def test_remove_deletes_the_code(self, repository: SubscribedTradingItemRepository) -> None:
        repository.add(item("AAPL.US"))
        repository.add(item("MSFT.US"))
        repository.remove(EodhdCode("AAPL.US"))
        assert [i.code.value for i in repository.list_all()] == ["MSFT.US"]

    def test_removing_an_absent_code_is_fine(
        self, repository: SubscribedTradingItemRepository
    ) -> None:
        repository.remove(EodhdCode("AAPL.US"))
        assert repository.list_all() == []

    def test_get_returns_the_item_or_none(
        self, repository: SubscribedTradingItemRepository
    ) -> None:
        repository.add(item("AAPL.US", "itm_7"))
        found = repository.get(EodhdCode("AAPL.US"))
        assert found is not None
        assert found.trading_item_id == TradingItemId("itm_7")
        assert found.added_at == AT
        assert repository.get(EodhdCode("MSFT.US")) is None

    def test_present_returns_only_existing_codes(
        self, repository: SubscribedTradingItemRepository
    ) -> None:
        repository.add(item("AAPL.US"))
        repository.add(item("MSFT.US"))
        asked = [EodhdCode("AAPL.US"), EodhdCode("ZZZ.US")]
        assert repository.present(asked) == {EodhdCode("AAPL.US")}
        assert repository.present([]) == set()
