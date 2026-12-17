import threading
from collections.abc import Sequence
from datetime import UTC, datetime

from tis_client.application.ports.store_api_errors import TransientError
from tis_client.testing import FakeStore

from market_database.application.subscribed_trading_item.commands import SubscribeCodes
from market_database.application.subscribed_trading_item.import_job import (
    CHUNK_SIZE,
    ImportJob,
)
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary
from market_database.domain.subscribed_trading_item.trading_items_file import TradingItemsFile
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.tis.trading_item_store_gateway import (
    TisTradingItemStoreGateway,
)
from tests.market_database.fakes import InMemorySubscribedTradingItemRepository
from tests.market_database.store_fixtures import SUBSCRIPTION, item_id, make_store, members

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def names(count: int) -> list[str]:
    return [f"C{n:03d}.US" for n in range(count)]


def file_of(codes: list[str], malformed: tuple[str, ...] = ()) -> TradingItemsFile:
    return TradingItemsFile(tuple(EodhdCode(c) for c in codes), malformed)


class Spy:
    """Wraps a `SubscribeCodes`, recording chunk sizes and optionally pausing."""

    def __init__(self, inner: SubscribeCodes) -> None:
        self.inner = inner
        self.sizes: list[int] = []
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def execute(self, codes: Sequence[EodhdCode]) -> ImportSummary:
        self.sizes.append(len(codes))
        self.entered.set()
        assert self.release.wait(5)
        return self.inner.execute(codes)


def setup(
    count: int,
) -> tuple[FakeStore, InMemorySubscribedTradingItemRepository, Spy]:
    store = make_store(names(count))
    repository = InMemorySubscribedTradingItemRepository()
    gateway = TisTradingItemStoreGateway(store, SUBSCRIPTION)
    return store, repository, Spy(SubscribeCodes(repository, gateway, now=lambda: NOW))


def test_120_codes_run_as_chunks_of_50_50_and_20() -> None:
    store, repository, spy = setup(120)
    job = ImportJob(file_of(names(120)), spy)
    job.start()
    assert job.wait(10)
    assert CHUNK_SIZE == 50
    assert spy.sizes == [50, 50, 20]
    progress = job.progress()
    assert (progress.processed, progress.total, progress.state) == (120, 120, "finished")
    assert progress.summary.counts["ADDED"] == 120
    assert len(members(store)) == 120
    assert len(repository.list_all()) == 120


def test_malformed_lines_are_recorded_first_and_counted() -> None:
    _, _, spy = setup(2)
    job = ImportJob(file_of(names(2), malformed=("BAD", "WORSE")), spy)
    assert job.progress().processed == 2
    assert job.progress().summary.counts["REJECTED_MALFORMED"] == 2
    job.start()
    assert job.wait(10)
    progress = job.progress()
    assert (progress.processed, progress.total) == (4, 4)
    assert progress.summary.codes["REJECTED_MALFORMED"] == ["BAD", "WORSE"]


def test_cancel_between_chunks_keeps_finished_chunks() -> None:
    store, repository, spy = setup(120)
    spy.release.clear()
    job = ImportJob(file_of(names(120)), spy)
    job.start()
    assert spy.entered.wait(5)
    assert job.progress().state == "running"
    job.cancel()
    spy.release.set()
    assert job.wait(10)
    progress = job.progress()
    assert progress.state == "cancelled"
    assert progress.processed == 50
    assert spy.sizes == [50]
    assert len(repository.list_all()) == 50
    assert len(members(store)) == 50


def test_a_failing_chunk_leaves_the_other_chunks_unaffected() -> None:
    store, repository, spy = setup(120)
    store.fail_next(TransientError("down"), method="resolve_trading_items")
    job = ImportJob(file_of(names(120)), spy)
    job.start()
    assert job.wait(10)
    progress = job.progress()
    assert progress.state == "finished"
    assert progress.summary.counts["FAILED"] == 50
    assert progress.summary.counts["ADDED"] == 70
    assert progress.processed == 120
    assert len(repository.list_all()) == 70


def test_an_unexpected_error_fails_only_its_chunk() -> None:
    _, repository, spy = setup(60)
    repository.fail_next(RuntimeError("bug"), "present")
    job = ImportJob(file_of(names(60)), spy)
    job.start()
    assert job.wait(10)
    progress = job.progress()
    assert progress.state == "finished"
    assert progress.summary.counts["FAILED"] == 50
    assert progress.summary.counts["ADDED"] == 10


def test_already_present_is_counted_but_not_listed() -> None:
    _, repository, spy = setup(3)
    repository.add(
        SubscribedTradingItem.subscribed(EodhdCode("C000.US"), TradingItemId(item_id(1)), NOW)
    )
    job = ImportJob(file_of(names(3)), spy)
    job.start()
    assert job.wait(10)
    summary = job.progress().summary
    assert summary.counts["ALREADY_PRESENT"] == 1
    assert "ALREADY_PRESENT" not in summary.codes
    assert summary.codes["ADDED"] == ["C001.US", "C002.US"]


def test_wait_times_out_while_the_job_is_blocked() -> None:
    _, _, spy = setup(1)
    spy.release.clear()
    job = ImportJob(file_of(names(1)), spy)
    job.start()
    assert spy.entered.wait(5)
    assert job.wait(0.05) is False
    spy.release.set()
    assert job.wait(10)


def test_a_job_with_only_malformed_lines_finishes_at_once() -> None:
    _, _, spy = setup(0)
    job = ImportJob(file_of([], malformed=("BAD",)), spy)
    job.start()
    assert job.wait(10)
    assert job.progress().state == "finished"
    assert spy.sizes == []
