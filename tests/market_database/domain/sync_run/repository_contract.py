"""Behaviour every `SyncRunRepository` must show (run by the in-memory fake and MySQL)."""

from datetime import UTC, datetime, timedelta

import pytest

from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)

BASE = datetime(2026, 12, 1, 10, tzinfo=UTC)


def run(char: str, days: int = 0, trigger: SyncRunTrigger = SyncRunTrigger.CRON) -> SyncRun:
    return SyncRun.start(SyncRunId(char * 32), trigger, BASE + timedelta(days=days))


class SyncRunRepositoryContract:
    @pytest.fixture
    def repository(self) -> SyncRunRepository:
        raise NotImplementedError("Provide the repository under test")

    def test_empty(self, repository: SyncRunRepository) -> None:
        assert repository.running() is None
        assert repository.latest() is None
        assert repository.latest_succeeded() is None

    def test_add_then_running(self, repository: SyncRunRepository) -> None:
        repository.add(run("a", trigger=SyncRunTrigger.MANUAL))
        found = repository.running()
        assert found is not None
        assert found.id == SyncRunId("a" * 32)
        assert found.trigger is SyncRunTrigger.MANUAL
        assert found.state is SyncRunState.RUNNING
        assert found.started_at == BASE

    def test_save_persists_state_end_time_error_and_counts(
        self, repository: SyncRunRepository
    ) -> None:
        succeeded = run("a")
        repository.add(succeeded)
        succeeded.succeed(BASE + timedelta(minutes=3), VerificationCounts(7, 2))
        repository.save(succeeded)
        stored = repository.latest()
        assert stored is not None
        assert stored.state is SyncRunState.SUCCEEDED
        assert stored.finished_at == BASE + timedelta(minutes=3)
        assert stored.counts == VerificationCounts(7, 2)
        assert stored.error is None
        assert repository.running() is None

        failed = run("b", days=1)
        repository.add(failed)
        failed.fail(BASE + timedelta(days=1, minutes=1), "boom", VerificationCounts(1, 0))
        repository.save(failed)
        stored = repository.latest()
        assert stored is not None
        assert (stored.state, stored.error, stored.counts) == (
            SyncRunState.FAILED,
            "boom",
            VerificationCounts(1, 0),
        )

    def test_latest_is_the_newest_by_start_time(self, repository: SyncRunRepository) -> None:
        repository.add(run("b", days=2))
        repository.add(run("a", days=1))
        repository.add(run("c", days=0))
        latest = repository.latest()
        assert latest is not None
        assert latest.id == SyncRunId("b" * 32)

    def test_latest_succeeded_skips_failed_and_running_runs(
        self, repository: SyncRunRepository
    ) -> None:
        old_ok = run("a", days=0)
        newer_failed = run("b", days=1)
        newest_running = run("c", days=2)
        for item in (old_ok, newer_failed, newest_running):
            repository.add(item)
        old_ok.succeed(BASE + timedelta(minutes=1), VerificationCounts(1, 0))
        newer_failed.fail(BASE + timedelta(days=1, minutes=1), "boom")
        repository.save(old_ok)
        repository.save(newer_failed)
        found = repository.latest_succeeded()
        assert found is not None
        assert found.id == old_ok.id

    def test_delete_started_before_removes_only_older_runs_outside_keep(
        self, repository: SyncRunRepository
    ) -> None:
        for char, days in (("a", 0), ("b", 1), ("c", 2), ("d", 10)):
            repository.add(run(char, days=days))
        cutoff = BASE + timedelta(days=5)
        removed = repository.delete_started_before(cutoff, frozenset({SyncRunId("a" * 32)}))
        assert removed == 2  # b and c; a is kept; d is newer than the cutoff
        latest = repository.latest()
        assert latest is not None and latest.id == SyncRunId("d" * 32)
        # a survived the first delete, so a and d are what is left for a later one
        assert repository.delete_started_before(BASE + timedelta(days=100), frozenset()) == 2

    def test_delete_with_an_empty_keep_and_nothing_old(self, repository: SyncRunRepository) -> None:
        repository.add(run("a", days=10))
        assert repository.delete_started_before(BASE, frozenset()) == 0
        assert repository.latest() is not None

    def test_saving_over_a_finished_run_changes_nothing(
        self, repository: SyncRunRepository
    ) -> None:
        original = run("a")
        repository.add(original)
        stale = repository.running()
        assert stale is not None
        original.succeed(BASE + timedelta(minutes=1), VerificationCounts(3, 0))
        repository.save(original)
        stale.interrupt(BASE + timedelta(minutes=2))
        repository.save(stale)
        stored = repository.latest_succeeded()
        assert stored is not None
        assert (stored.state, stored.error) == (SyncRunState.SUCCEEDED, None)
        assert stored.finished_at == BASE + timedelta(minutes=1)
