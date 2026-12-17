from datetime import UTC, datetime, timedelta, timezone

import pytest

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_subscribed_trading_item_repository import (
    MySqlSubscribedTradingItemRepository,
)
from tests.market_database.domain.subscribed_trading_item.repository_contract import (
    SubscribedTradingItemRepositoryContract,
)

pytestmark = pytest.mark.integration


class TestMySqlRepositoryContract(SubscribedTradingItemRepositoryContract):
    @pytest.fixture
    def repository(self, mysql_url: str, clean_database: None) -> SubscribedTradingItemRepository:
        factory = ConnectionFactory(mysql_url)
        ensure_schema(factory)
        return MySqlSubscribedTradingItemRepository(factory)


def test_added_at_round_trips_in_utc(mysql_url: str, clean_database: None) -> None:
    factory = ConnectionFactory(mysql_url)
    ensure_schema(factory)
    repository = MySqlSubscribedTradingItemRepository(factory)
    plus_two = timezone(timedelta(hours=2))
    moment = datetime(2026, 12, 17, 12, 30, 45, 123456, tzinfo=plus_two)
    repository.add(
        SubscribedTradingItem.subscribed(EodhdCode("AAPL.US"), TradingItemId("itm_1"), moment)
    )
    stored = repository.get(EodhdCode("AAPL.US"))
    assert stored is not None
    assert stored.added_at == moment
    assert stored.added_at.tzinfo == UTC
    assert stored.added_at.hour == 10


def test_an_unreachable_server_raises_persistence_error() -> None:
    repository = MySqlSubscribedTradingItemRepository(
        ConnectionFactory("mysql+pymysql://u:p@127.0.0.1:1/market_test")
    )
    with pytest.raises(PersistenceError):
        repository.list_all()
    with pytest.raises(PersistenceError):
        repository.add(
            SubscribedTradingItem.subscribed(
                EodhdCode("AAPL.US"), TradingItemId("itm_1"), datetime.now(UTC)
            )
        )
