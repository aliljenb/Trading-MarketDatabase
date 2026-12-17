import threading
from datetime import UTC, datetime

import pytest

from market_database.application.sync_run.commands import RunSyncRun
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.store_synchronizer import CancelSignal, SyncRunListener
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.value_objects import (
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
    VerificationResult,
)
from tests.market_database.fakes import (
    InMemoryStoreSynchronizer,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncRunRepository,
)

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


def build(
    synchronizer: InMemoryStoreSynchronizer | object,
) -> tuple[RunSyncRun, InMemorySyncRunRepository]:
    repository = InMemorySyncRunRepository()
    use_case = RunSyncRun(
        synchronizer,  # type: ignore[arg-type]
        repository,
        InMemorySubscribedTradingItemRepository(),
        now=lambda: NOW,
    )
    return use_case, repository


def run(use_case: RunSyncRun):  # type: ignore[no-untyped-def]
    return use_case.execute(SyncRunTrigger.CRON, threading.Event())


def test_a_completed_run_returns_a_succeeded_snapshot_matching_the_record() -> None:
    outcome = SyncOutcome(
        OutcomeKind.COMPLETED, verification=VerificationResult(VerificationCounts(3, 1))
    )
    use_case, repository = build(InMemoryStoreSynchronizer(outcome))
    snapshot = run(use_case)
    assert snapshot.state is SyncRunState.SUCCEEDED
    assert snapshot.trigger is SyncRunTrigger.CRON
    assert repository.all_runs()[0].snapshot() == snapshot


def test_a_failed_outcome_returns_a_failed_snapshot() -> None:
    use_case, repository = build(
        InMemoryStoreSynchronizer(SyncOutcome(OutcomeKind.FAILED, error="boom"))
    )
    snapshot = run(use_case)
    assert (snapshot.state, snapshot.error) == (SyncRunState.FAILED, "boom")
    assert repository.all_runs()[0].snapshot() == snapshot


def test_an_interrupted_outcome_returns_failed_interrupted() -> None:
    use_case, _ = build(InMemoryStoreSynchronizer(SyncOutcome(OutcomeKind.INTERRUPTED)))
    snapshot = run(use_case)
    assert (snapshot.state, snapshot.error) == (SyncRunState.FAILED, "Interrupted")


def test_sync_in_progress_creates_no_record() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer(locked=True))
    with pytest.raises(SyncInProgress):
        run(use_case)
    assert repository.all_runs() == []


def test_an_error_after_started_leaves_a_failed_record_and_is_raised_again() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer(error_after_started=RuntimeError("x")))
    with pytest.raises(RuntimeError):
        run(use_case)
    [stored] = repository.all_runs()
    assert (stored.state, stored.error) == (SyncRunState.FAILED, "Unexpected error (RuntimeError)")


def test_an_error_before_started_passes_through_with_no_record() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer(error_before_started=ValueError()))
    with pytest.raises(ValueError):
        run(use_case)
    assert repository.all_runs() == []


def test_a_persistence_error_at_the_start_leaves_no_record_and_is_raised() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer())
    repository.fail_next(PersistenceError("disk"), "add")
    with pytest.raises(PersistenceError):
        run(use_case)
    assert repository.all_runs() == []


def test_a_failing_save_during_error_handling_does_not_hide_the_original_error() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer(error_after_started=RuntimeError("x")))
    repository.fail_next(PersistenceError("disk"), "save")
    with pytest.raises(RuntimeError):
        run(use_case)
    [stored] = repository.all_runs()
    assert stored.state is SyncRunState.RUNNING


def test_a_synchronizer_that_returns_without_a_result_fails_the_run() -> None:
    class Silent:
        def synchronize(self, listener: SyncRunListener, cancel: CancelSignal) -> None:
            listener.started()

    use_case, repository = build(Silent())
    snapshot = run(use_case)
    assert snapshot.state is SyncRunState.FAILED
    assert snapshot.error == "Unexpected error (RuntimeError)"
    assert repository.all_runs()[0].state is SyncRunState.FAILED


def test_on_started_is_passed_to_the_recorder() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer())
    seen: list[bool] = []
    use_case.execute(
        SyncRunTrigger.MANUAL,
        threading.Event(),
        lambda: seen.append(repository.running() is not None),
    )
    assert seen == [True]


def test_a_result_that_cannot_be_saved_is_raised() -> None:
    use_case, repository = build(InMemoryStoreSynchronizer())
    repository.fail_next(PersistenceError(OSError("gone")), "save")
    with pytest.raises(PersistenceError):
        run(use_case)


def test_a_failing_save_is_logged_without_any_exception_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    use_case, repository = build(
        InMemoryStoreSynchronizer(error_after_started=RuntimeError("key sk-123"))
    )
    repository.fail_next(PersistenceError(OSError("gone")), "save")
    with pytest.raises(RuntimeError):
        run(use_case)
    assert "PersistenceError" in caplog.text
    assert "sk-123" not in caplog.text
