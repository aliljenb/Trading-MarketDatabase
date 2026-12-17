import threading
from datetime import UTC, datetime, timedelta

import pytest
from tis_client.application.ports.sync_clock import SyncClock

from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.store_synchronizer import StoreSynchronizer
from market_database.domain.sync_run.sync_lock_probe import SyncLockProbe
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from tests.market_database.domain.sync_run.repository_contract import (
    SyncRunRepositoryContract,
    run,
)
from tests.market_database.fakes import (
    FakeSyncClock,
    InMemoryStoreSynchronizer,
    InMemorySyncLockProbe,
    InMemorySyncRunRepository,
)


class TestInMemorySyncRunRepositoryContract(SyncRunRepositoryContract):
    @pytest.fixture
    def repository(self) -> SyncRunRepository:
        return InMemorySyncRunRepository()


class Recording:
    def __init__(self) -> None:
        self.events: list[str] = []

    def started(self) -> None:
        self.events.append("started")

    def finished(self, outcome: SyncOutcome) -> None:
        self.events.append(f"finished:{outcome.kind.value}")


def test_each_fake_satisfies_its_protocol() -> None:
    repository: SyncRunRepository = InMemorySyncRunRepository()
    probe: SyncLockProbe = InMemorySyncLockProbe()
    synchronizer: StoreSynchronizer = InMemoryStoreSynchronizer()
    clock: SyncClock = FakeSyncClock()
    assert all([repository, probe, synchronizer, clock])


def test_repository_failure_injection_works_once_then_clears() -> None:
    repository = InMemorySyncRunRepository()
    repository.fail_next(RuntimeError("boom"), "add")
    with pytest.raises(RuntimeError):
        repository.add(run("a"))
    repository.add(run("a"))
    assert repository.running() is not None


def test_a_stored_run_is_a_copy() -> None:
    repository = InMemorySyncRunRepository()
    original = run("a")
    repository.add(original)
    original.interrupt(original.started_at + timedelta(minutes=1))
    found = repository.running()
    assert found is not None  # the change was not saved


def test_probe_is_settable() -> None:
    probe = InMemorySyncLockProbe()
    assert probe.is_held() is False
    probe.held = True
    assert probe.is_held() is True


def test_clock_advances_on_wait() -> None:
    clock = FakeSyncClock(datetime(2026, 1, 1, tzinfo=UTC))
    wake = threading.Event()
    assert clock.wait(wake, 30.0) is False
    assert clock.now() == datetime(2026, 1, 1, 0, 0, 30, tzinfo=UTC)
    wake.set()
    assert clock.wait(wake, 1.0) is True
    assert clock.now() == datetime(2026, 1, 1, 0, 0, 31, tzinfo=UTC)


def test_default_script_calls_started_then_finished() -> None:
    listener = Recording()
    InMemoryStoreSynchronizer().synchronize(listener, threading.Event())
    assert listener.events == ["started", "finished:completed"]


def test_a_locked_script_raises_without_calling_the_listener() -> None:
    listener = Recording()
    with pytest.raises(SyncInProgress):
        InMemoryStoreSynchronizer(locked=True).synchronize(listener, threading.Event())
    assert listener.events == []


def test_errors_before_and_after_started() -> None:
    before, after = Recording(), Recording()
    with pytest.raises(RuntimeError):
        InMemoryStoreSynchronizer(error_before_started=RuntimeError()).synchronize(
            before, threading.Event()
        )
    with pytest.raises(RuntimeError):
        InMemoryStoreSynchronizer(error_after_started=RuntimeError()).synchronize(
            after, threading.Event()
        )
    assert before.events == []
    assert after.events == ["started"]


def test_block_until_cancelled_finishes_interrupted() -> None:
    listener = Recording()
    synchronizer = InMemoryStoreSynchronizer(block_until_cancelled=True)
    cancel = threading.Event()
    thread = threading.Thread(target=synchronizer.synchronize, args=(listener, cancel))
    thread.start()
    assert synchronizer.started.wait(5)
    assert listener.events == ["started"]
    cancel.set()
    thread.join(5)
    assert listener.events == ["started", "finished:interrupted"]


def test_ignore_cancel_waits_for_release() -> None:
    listener = Recording()
    synchronizer = InMemoryStoreSynchronizer(
        SyncOutcome(OutcomeKind.FAILED, error="boom"), ignore_cancel=True
    )
    cancel = threading.Event()
    cancel.set()
    thread = threading.Thread(target=synchronizer.synchronize, args=(listener, cancel))
    thread.start()
    assert synchronizer.started.wait(5)
    thread.join(0.05)
    assert thread.is_alive()
    synchronizer.release.set()
    thread.join(5)
    assert listener.events == ["started", "finished:failed"]
