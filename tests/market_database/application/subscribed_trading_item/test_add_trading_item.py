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
    MalformedEodhdCode,
    PersistenceError,
    TradingItemStoreError,
    UnknownEodhdCode,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def build(
    codes: list[str],
) -> tuple[AddTradingItem, FakeStore, InMemorySubscribedTradingItemRepository]:
    store = make_store(codes)
    repository = InMemorySubscribedTradingItemRepository()
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    use_case = AddTradingItem(SubscribeCodes(repository, gateway, now=lambda: NOW))
    return use_case, store, repository


def test_added_and_normalised() -> None:
    use_case, store, repository = build(["AAPL.US"])
    assert use_case.execute(" aapl.us ") == AddResultDto("AAPL.US", already_present=False)
    assert members(store) == [item_id(1)]
    assert len(repository.list_all()) == 1


def test_already_present() -> None:
    use_case, store, _ = build(["AAPL.US"])
    use_case.execute("AAPL.US")
    calls = len(store.calls)
    assert use_case.execute("AAPL.US") == AddResultDto("AAPL.US", already_present=True)
    assert len(store.calls) == calls


@pytest.mark.parametrize("raw", ["", "  ", "AAPL", "AAPL.US.X"])
def test_malformed_input_makes_no_outbound_call(raw: str) -> None:
    use_case, store, repository = build(["AAPL.US"])
    with pytest.raises(MalformedEodhdCode):
        use_case.execute(raw)
    assert store.calls == []
    assert repository.calls == []


def test_unknown_code() -> None:
    use_case, _, repository = build(["AAPL.US"])
    with pytest.raises(UnknownEodhdCode) as caught:
        use_case.execute("ZZZ.US")
    assert caught.value.code == "ZZZ.US"
    assert repository.list_all() == []


def test_store_failure_names_the_code() -> None:
    use_case, store, repository = build(["AAPL.US"])
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    with pytest.raises(TradingItemStoreError) as caught:
        use_case.execute("AAPL.US")
    assert "AAPL.US" in str(caught.value)
    assert isinstance(caught.value.__cause__, TradingItemStoreError)
    assert repository.list_all() == []


def test_local_failure_names_the_code_and_a_retry_repairs() -> None:
    use_case, store, repository = build(["AAPL.US"])
    repository.fail_next(PersistenceError("disk"), "add")
    with pytest.raises(PersistenceError) as caught:
        use_case.execute("AAPL.US")
    assert "AAPL.US" in str(caught.value)
    assert members(store) == [item_id(1)]
    assert use_case.execute("AAPL.US") == AddResultDto("AAPL.US", already_present=False)
    assert len(repository.list_all()) == 1
