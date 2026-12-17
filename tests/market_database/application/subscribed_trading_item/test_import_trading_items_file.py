import pytest
from tis_client.testing import FakeStore

from market_database.application.subscribed_trading_item.commands import (
    ImportTradingItemsFile,
    SubscribeCodes,
)
from market_database.domain.subscribed_trading_item.exceptions import (
    EmptyTradingItemsFile,
    TooManyCodes,
    UnreadableTradingItemsFile,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import SUBSCRIPTION, make_store


def build() -> tuple[ImportTradingItemsFile, FakeStore, InMemorySubscribedTradingItemRepository]:
    store = make_store(["AAPL.US", "MSFT.US"])
    repository = InMemorySubscribedTradingItemRepository()
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    return ImportTradingItemsFile(SubscribeCodes(repository, gateway)), store, repository


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (b"\xff\xfe", UnreadableTradingItemsFile),
        (b"\n  \n", EmptyTradingItemsFile),
        ("\n".join(f"C{n}.US" for n in range(2_001)).encode(), TooManyCodes),
    ],
)
def test_parse_errors_are_raised_before_anything_changes(content: bytes, error: type) -> None:
    use_case, store, repository = build()
    with pytest.raises(error):
        use_case.start(content)
    assert store.calls == []
    assert repository.calls == []


def test_a_valid_file_returns_a_started_job() -> None:
    use_case, _, repository = build()
    job = use_case.start(b"AAPL.US\nMSFT.US\nbad line\n")
    assert job.wait(10)
    progress = job.progress()
    assert progress.state == "finished"
    assert progress.summary.counts["ADDED"] == 2
    assert progress.summary.counts["REJECTED_MALFORMED"] == 1
    assert len(repository.list_all()) == 2
