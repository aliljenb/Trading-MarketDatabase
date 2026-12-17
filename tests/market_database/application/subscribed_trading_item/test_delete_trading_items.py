from datetime import UTC, datetime

from tis_client.application.ports.store_api_errors import TransientError

from market_database.application.subscribed_trading_item.commands import (
    DeleteTradingItem,
    DeleteTradingItems,
    SubscribeCodes,
)
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import (
    InMemoryPriceDataStore,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncExclusion,
)
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
CODES = ["AAPL.US", "MSFT.US", "VOLV-B.ST"]


class World:
    def __init__(self) -> None:
        self.store = make_store(CODES)
        self.repository = InMemorySubscribedTradingItemRepository()
        self.price_data = InMemoryPriceDataStore()
        self.exclusion = InMemorySyncExclusion()
        gateway = TisTradingItemStoreGateway(self.store, SUBSCRIPTION)
        list(
            SubscribeCodes(self.repository, gateway, now=lambda: NOW).execute(
                [EodhdCode(c) for c in CODES]
            )
        )
        self.starter = DeleteTradingItems(
            DeleteTradingItem(self.exclusion, self.repository, gateway, self.price_data)
        )

    def delete(self, codes: list[str]):  # type: ignore[no-untyped-def]
        job = self.starter.start(codes)
        assert job.wait(5)
        return job.progress()

    def listed(self) -> list[str]:
        return [item.code.value for item in self.repository.list_all()]


def test_duplicates_are_removed_in_first_seen_order() -> None:
    world = World()
    progress = world.delete(["MSFT.US", "AAPL.US", "MSFT.US"])
    assert progress.deleted == ("MSFT.US", "AAPL.US")
    assert progress.total == 2


def test_three_codes_are_deleted_everywhere() -> None:
    world = World()
    progress = world.delete(CODES)
    assert progress.deleted == tuple(CODES) and progress.failed == ()
    assert world.listed() == []
    assert members(world.store) == []
    assert len(world.price_data.purged) == 3


def test_a_store_failure_fails_one_code_and_the_others_are_deleted() -> None:
    world = World()
    world.store.fail_next(TransientError("down"), method="remove_from_subscription")
    progress = world.delete(CODES)
    assert [f.code for f in progress.failed] == ["AAPL.US"]
    assert progress.failed[0].reason == "trading_item_store"
    assert progress.deleted == ("MSFT.US", "VOLV-B.ST")
    assert world.listed() == ["AAPL.US"]
    assert members(world.store) == [item_id(1)]
    assert len(world.price_data.purged) == 2


def test_a_running_sync_fails_every_code_and_changes_nothing() -> None:
    world = World()
    world.exclusion.pre_hold()
    progress = world.delete(CODES)
    assert progress.deleted == ()
    assert {f.reason for f in progress.failed} == {"sync_in_progress"}
    assert world.listed() == sorted(CODES)
    assert len(members(world.store)) == 3 and world.price_data.purged == []


def test_a_code_no_longer_in_the_list_counts_as_deleted() -> None:
    world = World()
    world.repository.remove(EodhdCode("MSFT.US"))
    progress = world.delete(["MSFT.US", "AAPL.US"])
    assert progress.deleted == ("MSFT.US", "AAPL.US") and progress.failed == ()
