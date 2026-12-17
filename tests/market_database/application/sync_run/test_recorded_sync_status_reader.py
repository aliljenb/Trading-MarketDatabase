from datetime import UTC, datetime, timedelta

from market_database.application.sync_run.sync_status_reader import RecordedSyncStatusReader
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.sync_status_reader import SyncStatusReader
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)
from tests.market_database.fakes import InMemorySyncLockProbe, InMemorySyncRunRepository

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)
START = NOW - timedelta(hours=2)


def build(
    held: bool = False,
) -> tuple[RecordedSyncStatusReader, InMemorySyncRunRepository, InMemorySyncLockProbe]:
    repository = InMemorySyncRunRepository()
    probe = InMemorySyncLockProbe(held)
    return RecordedSyncStatusReader(repository, probe, now=lambda: NOW), repository, probe


def run(char: str, hours_ago: int) -> SyncRun:
    return SyncRun.start(
        SyncRunId(char * 32), SyncRunTrigger.CRON, NOW - timedelta(hours=hours_ago)
    )


def test_it_satisfies_the_port() -> None:
    reader, _, _ = build()
    port: SyncStatusReader = reader
    assert port.latest() is None


def test_no_runs_gives_none_for_both_methods() -> None:
    reader, _, _ = build()
    assert reader.latest() is None
    assert reader.latest_succeeded() is None


def test_an_abandoned_run_becomes_failed_interrupted_on_the_next_latest() -> None:
    reader, repository, _ = build(held=False)
    repository.add(run("a", 2))
    snapshot = reader.latest()
    assert snapshot is not None
    assert (snapshot.state, snapshot.error, snapshot.finished_at) == (
        SyncRunState.FAILED,
        "Interrupted",
        NOW,
    )
    stored = repository.all_runs()[0]
    assert stored.state is SyncRunState.FAILED  # recorded, not only reported


def test_a_running_run_with_the_lock_held_stays_running() -> None:
    reader, repository, _ = build(held=True)
    repository.add(run("a", 1))
    snapshot = reader.latest()
    assert snapshot is not None and snapshot.state is SyncRunState.RUNNING
    assert repository.calls_of("save") == []


def test_the_lock_is_not_probed_when_nothing_is_running() -> None:
    reader, repository, probe = build()
    finished = run("a", 3)
    finished.succeed(NOW - timedelta(hours=2), VerificationCounts(1, 0))
    repository.add(finished)
    reader.latest()
    assert probe.calls == []


def test_latest_succeeded_skips_failed_and_running_runs() -> None:
    reader, repository, _ = build(held=True)
    ok = run("a", 5)
    failed = run("b", 3)
    ok.succeed(NOW - timedelta(hours=4), VerificationCounts(2, 0))
    failed.fail(NOW - timedelta(hours=2), "boom")
    repository.add(ok)
    repository.add(failed)
    repository.add(run("c", 1))
    snapshot = reader.latest_succeeded()
    assert snapshot is not None and snapshot.state is SyncRunState.SUCCEEDED
    assert snapshot.started_at == ok.started_at


def test_latest_succeeded_never_changes_a_record_or_probes_the_lock() -> None:
    reader, repository, probe = build(held=False)
    repository.add(run("a", 1))  # looks abandoned
    assert reader.latest_succeeded() is None
    assert repository.all_runs()[0].state is SyncRunState.RUNNING
    assert probe.calls == []


def test_a_run_that_finishes_during_the_status_read_keeps_its_result() -> None:
    repository = InMemorySyncRunRepository()
    repository.add(run("a", 1))

    class FinishingProbe:
        """The run ends, and frees the lock, between the read and the lock check."""

        def is_held(self) -> bool:
            finishing = repository.running()
            assert finishing is not None
            finishing.succeed(NOW, VerificationCounts(1, 0))
            repository.save(finishing)
            return False

    snapshot = RecordedSyncStatusReader(repository, FinishingProbe(), now=lambda: NOW).latest()
    assert snapshot is not None and snapshot.state is SyncRunState.SUCCEEDED
    assert repository.latest_succeeded() is not None
