import threading
from collections.abc import Sequence

from market_database.application.subscribed_trading_item.deletion_job import DeletionJob
from market_database.application.subscribed_trading_item.dto import DeletionFailureDto
from market_database.domain.subscribed_trading_item.exceptions import (
    PersistenceError,
    TradingItemStoreError,
)
from market_database.domain.sync_run.exceptions import SyncInProgress


class FakeDeleter:
    def __init__(self, errors: dict[str, Exception] | None = None) -> None:
        self.errors = errors or {}
        self.calls: list[str] = []
        self.block_on: str | None = None
        self.entered = threading.Event()
        self.release = threading.Event()

    def execute(self, raw: str) -> None:
        self.calls.append(raw)
        if raw == self.block_on:
            self.entered.set()
            assert self.release.wait(5)
        if raw in self.errors:
            raise self.errors[raw]


def run(codes: Sequence[str], deleter: FakeDeleter) -> DeletionJob:
    job = DeletionJob(codes, deleter)
    job.start()
    assert job.wait(5)
    return job


def test_all_codes_are_deleted_in_order() -> None:
    deleter = FakeDeleter()
    progress = run(["B.US", "A.US", "C.US"], deleter).progress()
    assert deleter.calls == ["B.US", "A.US", "C.US"]
    assert progress.deleted == ("B.US", "A.US", "C.US")
    assert (progress.processed, progress.total, progress.state) == (3, 3, "finished")
    assert progress.failed == ()


def test_each_exception_gives_its_reason_and_the_others_are_still_deleted() -> None:
    deleter = FakeDeleter(
        {
            "A.US": SyncInProgress(),
            "B.US": TradingItemStoreError("down"),
            "C.US": PersistenceError("db"),
            "D.US": RuntimeError("boom"),
        }
    )
    progress = run(["A.US", "B.US", "C.US", "D.US", "E.US"], deleter).progress()
    assert progress.failed == (
        DeletionFailureDto("A.US", "sync_in_progress"),
        DeletionFailureDto("B.US", "trading_item_store"),
        DeletionFailureDto("C.US", "market_database"),
        DeletionFailureDto("D.US", "unexpected"),
    )
    assert progress.deleted == ("E.US",)
    assert progress.processed == 5 and progress.state == "finished"


def test_progress_between_two_codes_is_running() -> None:
    deleter = FakeDeleter()
    deleter.block_on = "B.US"
    job = DeletionJob(["A.US", "B.US", "C.US"], deleter)
    job.start()
    assert deleter.entered.wait(5)
    progress = job.progress()
    assert (progress.processed, progress.total, progress.state) == (1, 3, "running")
    assert progress.deleted == ("A.US",)
    deleter.release.set()
    assert job.wait(5)


def test_cancel_lets_the_code_in_progress_finish_and_skips_the_rest() -> None:
    deleter = FakeDeleter()
    deleter.block_on = "A.US"
    job = DeletionJob(["A.US", "B.US", "C.US"], deleter)
    job.start()
    assert deleter.entered.wait(5)
    job.cancel()
    deleter.release.set()
    assert job.wait(5)
    progress = job.progress()
    assert deleter.calls == ["A.US"]
    assert progress.deleted == ("A.US",) and progress.state == "cancelled"
    assert progress.processed == 1 and progress.total == 3


def test_cancel_during_the_last_code_ends_finished() -> None:
    deleter = FakeDeleter()
    deleter.block_on = "B.US"
    job = DeletionJob(["A.US", "B.US"], deleter)
    job.start()
    assert deleter.entered.wait(5)
    job.cancel()
    deleter.release.set()
    assert job.wait(5)
    assert job.progress().state == "finished"


def test_an_empty_job_finishes_at_once() -> None:
    progress = run([], FakeDeleter()).progress()
    assert (progress.processed, progress.total, progress.state) == (0, 0, "finished")


def test_the_job_reads_from_its_own_copy_of_the_codes() -> None:
    codes = ["A.US", "B.US"]
    deleter = FakeDeleter()
    job = DeletionJob(codes, deleter)
    codes.append("C.US")
    job.start()
    assert job.wait(5)
    assert deleter.calls == ["A.US", "B.US"]
