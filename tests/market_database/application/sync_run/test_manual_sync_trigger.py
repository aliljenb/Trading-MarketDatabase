import threading
from datetime import UTC, datetime

import pytest

from market_database.application.sync_run.commands import RunSyncRun
from market_database.application.sync_run.manual_sync_trigger import ManualSyncTrigger
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.sync_trigger import SyncTrigger
from market_database.domain.sync_run.value_objects import SyncRunState, SyncRunTrigger
from tests.market_database.fakes import (
    InMemoryStoreSynchronizer,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncRunRepository,
)

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


def build(
    synchronizer: InMemoryStoreSynchronizer,
) -> tuple[ManualSyncTrigger, InMemorySyncRunRepository]:
    repository = InMemorySyncRunRepository()
    run_sync_run = RunSyncRun(
        synchronizer, repository, InMemorySubscribedTradingItemRepository(), now=lambda: NOW
    )
    return ManualSyncTrigger(run_sync_run, repository, now=lambda: NOW), repository


def worker_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "manual-sync"]


def test_it_is_always_available_and_satisfies_the_port() -> None:
    trigger, _ = build(InMemoryStoreSynchronizer())
    port: SyncTrigger = trigger
    assert port.available is True


def test_start_returns_once_the_run_is_recorded_while_the_run_goes_on() -> None:
    synchronizer = InMemoryStoreSynchronizer(block_until_cancelled=True)
    trigger, repository = build(synchronizer)
    trigger.start_manual()
    running = repository.running()
    assert running is not None
    assert running.trigger is SyncRunTrigger.MANUAL
    assert worker_threads()  # the run keeps going in the background
    with pytest.raises(SyncInProgress):
        trigger.start_manual()
    trigger.shutdown(5.0)


def test_sync_in_progress_is_raised_to_the_caller_and_no_record_is_made() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer(locked=True))
    with pytest.raises(SyncInProgress):
        trigger.start_manual()
    assert repository.all_runs() == []


def test_a_persistence_error_at_the_start_is_raised_to_the_caller() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer())
    repository.fail_next(PersistenceError("disk"), "add")
    with pytest.raises(PersistenceError):
        trigger.start_manual()


def test_shutdown_without_a_run_does_nothing() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer())
    trigger.shutdown(5.0)
    assert repository.calls == []


def test_shutdown_after_a_finished_run_does_nothing() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer())
    trigger.start_manual()
    for thread in worker_threads():
        thread.join(5)
    saves = len(repository.calls_of("save"))
    trigger.shutdown(5.0)
    assert len(repository.calls_of("save")) == saves


def test_shutdown_on_a_run_that_stops_on_cancel_records_interrupted() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer(block_until_cancelled=True))
    trigger.start_manual()
    trigger.shutdown(5.0)
    [stored] = repository.all_runs()
    assert (stored.state, stored.error) == (SyncRunState.FAILED, "Interrupted")
    assert not worker_threads()


def test_shutdown_on_a_run_that_ignores_cancel_marks_the_record_after_the_timeout() -> None:
    synchronizer = InMemoryStoreSynchronizer(ignore_cancel=True)
    trigger, repository = build(synchronizer)
    trigger.start_manual()
    trigger.shutdown(0.2)
    [stored] = repository.all_runs()
    assert (stored.state, stored.error) == (SyncRunState.FAILED, "Interrupted")
    synchronizer.release.set()  # let the daemon thread end
    for thread in worker_threads():
        thread.join(5)


def test_a_new_run_can_start_after_the_previous_one_ended() -> None:
    trigger, repository = build(InMemoryStoreSynchronizer())
    trigger.start_manual()
    for thread in worker_threads():
        thread.join(5)
    trigger.start_manual()
    for thread in worker_threads():
        thread.join(5)
    assert len(repository.all_runs()) == 2


def test_a_late_failure_is_logged_without_the_exceptions_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    trigger, _ = build(InMemoryStoreSynchronizer(error_after_started=RuntimeError("key sk-123")))
    trigger.start_manual()
    for thread in worker_threads():
        thread.join(5)
    assert "RuntimeError" in caplog.text
    assert "sk-123" not in caplog.text
