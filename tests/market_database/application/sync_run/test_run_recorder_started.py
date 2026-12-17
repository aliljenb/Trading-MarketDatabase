from datetime import UTC, datetime, timedelta

import pytest

from market_database.application.sync_run.commands import _RunRecorder
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.retention import SyncRunRetention
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)
from tests.market_database.fakes import (
    InMemorySubscribedTradingItemRepository,
    InMemorySyncRunRepository,
)

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


def recorder(repository: InMemorySyncRunRepository, on_started: object = None) -> _RunRecorder:
    return _RunRecorder(
        repository,
        InMemorySubscribedTradingItemRepository(),
        SyncRunRetention(),
        SyncRunTrigger.CRON,
        lambda: NOW,
        on_started,  # type: ignore[arg-type]
    )


def old_run(char: str, days_ago: int, *, succeeded: bool) -> SyncRun:
    started = NOW - timedelta(days=days_ago)
    run = SyncRun.start(SyncRunId(char * 32), SyncRunTrigger.CRON, started)
    end = started + timedelta(minutes=1)
    if succeeded:
        run.succeed(end, VerificationCounts(1, 0))
    else:
        run.fail(end, "boom")
    return run


def test_a_first_run_is_stored_as_running() -> None:
    repository = InMemorySyncRunRepository()
    rec = recorder(repository)
    rec.started()
    stored = repository.running()
    assert stored is not None
    assert (stored.state, stored.trigger, stored.started_at) == (
        SyncRunState.RUNNING,
        SyncRunTrigger.CRON,
        NOW,
    )
    assert rec.run is not None and rec.run.id == stored.id


def test_a_leftover_running_record_becomes_failed_interrupted() -> None:
    repository = InMemorySyncRunRepository()
    leftover = SyncRun.start(SyncRunId("a" * 32), SyncRunTrigger.MANUAL, NOW - timedelta(hours=1))
    repository.add(leftover)
    recorder(repository).started()
    stored = {r.id: r for r in repository.all_runs()}
    assert stored[leftover.id].state is SyncRunState.FAILED
    assert stored[leftover.id].error == "Interrupted"
    assert stored[leftover.id].finished_at == NOW
    assert len(stored) == 2


def test_old_runs_are_deleted_but_the_latest_and_latest_succeeded_stay() -> None:
    repository = InMemorySyncRunRepository()
    ancient_ok = old_run("a", 200, succeeded=True)  # the latest succeeded run
    ancient_failed = old_run("b", 150, succeeded=False)
    stale_failed = old_run("c", 100, succeeded=False)
    for run in (ancient_ok, ancient_failed, stale_failed):
        repository.add(run)
    recorder(repository).started()
    remaining = {run.id for run in repository.all_runs()}
    assert ancient_ok.id in remaining  # the latest succeeded run
    assert stale_failed.id in remaining  # the latest run before this one
    assert ancient_failed.id not in remaining
    assert len(remaining) == 3  # plus the run that was just started


def test_recent_runs_are_not_deleted() -> None:
    repository = InMemorySyncRunRepository()
    repository.add(old_run("a", 10, succeeded=True))
    repository.add(old_run("b", 1, succeeded=False))
    recorder(repository).started()
    assert len(repository.all_runs()) == 3


def test_on_started_is_called_after_the_record_exists() -> None:
    repository = InMemorySyncRunRepository()
    seen: list[bool] = []
    recorder(repository, lambda: seen.append(repository.running() is not None)).started()
    assert seen == [True]


def test_a_persistence_error_from_add_propagates_and_on_started_is_not_called() -> None:
    repository = InMemorySyncRunRepository()
    repository.fail_next(PersistenceError("disk"), "add")
    called: list[bool] = []
    with pytest.raises(PersistenceError):
        recorder(repository, lambda: called.append(True)).started()
    assert called == []
    assert repository.all_runs() == []
