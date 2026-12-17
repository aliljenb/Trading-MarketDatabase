from datetime import UTC, datetime, timedelta

import pytest

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.exceptions import (
    IllegalSyncRunTransition,
    InvalidSyncRunData,
)
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)

START = datetime(2026, 12, 17, 10, tzinfo=UTC)
END = START + timedelta(minutes=5)
COUNTS = VerificationCounts(4, 1)
ID = SyncRunId("a" * 32)


def running() -> SyncRun:
    return SyncRun.start(ID, SyncRunTrigger.CRON, START)


def test_start_gives_a_running_run() -> None:
    run = running()
    assert run.state is SyncRunState.RUNNING
    assert (run.finished_at, run.error, run.counts) == (None, None, None)


def test_succeed() -> None:
    run = running()
    run.succeed(END, COUNTS)
    assert (run.state, run.finished_at, run.error, run.counts) == (
        SyncRunState.SUCCEEDED,
        END,
        None,
        COUNTS,
    )


def test_fail_with_and_without_counts() -> None:
    with_counts = running()
    with_counts.fail(END, "boom", COUNTS)
    assert (with_counts.state, with_counts.error, with_counts.counts) == (
        SyncRunState.FAILED,
        "boom",
        COUNTS,
    )
    without = running()
    without.fail(END, "boom")
    assert without.counts is None


def test_interrupt_is_a_failure_with_the_error_interrupted() -> None:
    run = running()
    run.interrupt(END)
    assert (run.state, run.error, run.finished_at) == (SyncRunState.FAILED, "Interrupted", END)
    assert run.snapshot().duration is None  # END is when the interruption was noticed


@pytest.mark.parametrize("action", ["succeed", "fail", "interrupt"])
@pytest.mark.parametrize("first", ["succeed", "fail", "interrupt"])
def test_a_second_change_raises(first: str, action: str) -> None:
    def apply(run: SyncRun, name: str) -> None:
        {
            "succeed": lambda: run.succeed(END, COUNTS),
            "fail": lambda: run.fail(END, "boom"),
            "interrupt": lambda: run.interrupt(END),
        }[name]()

    run = running()
    apply(run, first)
    before = run.snapshot()
    with pytest.raises(IllegalSyncRunTransition) as caught:
        apply(run, action)
    assert caught.value.run_id == ID.value
    assert caught.value.action == action
    assert run.snapshot() == before


def test_finishing_before_starting_is_rejected_and_leaves_the_run_running() -> None:
    run = running()
    with pytest.raises(InvalidSyncRunData):
        run.succeed(START - timedelta(seconds=1), COUNTS)
    assert run.state is SyncRunState.RUNNING


def test_an_empty_error_is_rejected() -> None:
    run = running()
    with pytest.raises(InvalidSyncRunData):
        run.fail(END, "")
    assert run.state is SyncRunState.RUNNING


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(NaiveTimestamp):
        SyncRun.start(ID, SyncRunTrigger.CRON, datetime(2026, 12, 17))
    with pytest.raises(NaiveTimestamp):
        running().succeed(datetime(2026, 12, 17, 11), COUNTS)


def test_snapshot_fields() -> None:
    run = running()
    run.fail(END, "boom")
    snapshot = run.snapshot()
    assert (snapshot.state, snapshot.trigger) == (SyncRunState.FAILED, SyncRunTrigger.CRON)
    assert (snapshot.started_at, snapshot.finished_at, snapshot.error) == (START, END, "boom")


def test_equality_is_by_id() -> None:
    other = SyncRun.start(ID, SyncRunTrigger.MANUAL, END)
    assert running() == other
    assert running() != SyncRun.start(SyncRunId("b" * 32), SyncRunTrigger.CRON, START)
    assert len({running(), other}) == 1
    assert running() != "x"


@pytest.mark.parametrize(
    ("state", "finished_at", "error", "counts"),
    [
        (SyncRunState.RUNNING, None, None, None),
        (SyncRunState.SUCCEEDED, END, None, COUNTS),
        (SyncRunState.FAILED, END, "boom", None),
        (SyncRunState.FAILED, END, "boom", COUNTS),
        (SyncRunState.FAILED, END, "Interrupted", None),
    ],
)
def test_restore_accepts_every_valid_stored_shape(
    state: SyncRunState, finished_at: datetime | None, error: str | None, counts: object
) -> None:
    run = SyncRun.restore(ID, SyncRunTrigger.MANUAL, state, START, finished_at, error, counts)  # type: ignore[arg-type]
    assert run.state is state
    assert run.trigger is SyncRunTrigger.MANUAL


@pytest.mark.parametrize(
    ("state", "finished_at", "error"),
    [
        (SyncRunState.RUNNING, END, None),
        (SyncRunState.RUNNING, None, "boom"),
        (SyncRunState.FAILED, END, None),
        (SyncRunState.FAILED, None, "boom"),
        (SyncRunState.SUCCEEDED, None, None),
        (SyncRunState.SUCCEEDED, END, "boom"),
    ],
)
def test_restore_rejects_inconsistent_shapes(
    state: SyncRunState, finished_at: datetime | None, error: str | None
) -> None:
    with pytest.raises(InvalidSyncRunData):
        SyncRun.restore(ID, SyncRunTrigger.CRON, state, START, finished_at, error, None)
