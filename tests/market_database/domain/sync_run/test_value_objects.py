import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from market_database.domain.shared.exceptions import NaiveTimestamp
from market_database.domain.sync_run.exceptions import InvalidSyncRunSnapshot
from market_database.domain.sync_run.value_objects import (
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
)

START = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
END = START + timedelta(minutes=3)


@pytest.mark.parametrize("trigger", list(SyncRunTrigger))
def test_running_run(trigger: SyncRunTrigger) -> None:
    snapshot = SyncRunSnapshot(SyncRunState.RUNNING, trigger, START)
    assert snapshot.finished_at is None
    assert snapshot.error is None


@pytest.mark.parametrize("trigger", list(SyncRunTrigger))
def test_succeeded_run(trigger: SyncRunTrigger) -> None:
    snapshot = SyncRunSnapshot(SyncRunState.SUCCEEDED, trigger, START, END)
    assert snapshot.finished_at == END


@pytest.mark.parametrize("error", [None, "Interrupted"])
def test_failed_run_with_or_without_error(error: str | None) -> None:
    snapshot = SyncRunSnapshot(SyncRunState.FAILED, SyncRunTrigger.CRON, START, END, error)
    assert snapshot.error == error


def test_finished_at_on_a_running_run_is_rejected() -> None:
    with pytest.raises(InvalidSyncRunSnapshot):
        SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, START, END)


@pytest.mark.parametrize("state", [SyncRunState.SUCCEEDED, SyncRunState.FAILED])
def test_finished_run_without_finished_at_is_rejected(state: SyncRunState) -> None:
    with pytest.raises(InvalidSyncRunSnapshot):
        SyncRunSnapshot(state, SyncRunTrigger.MANUAL, START)


@pytest.mark.parametrize("state", [SyncRunState.RUNNING, SyncRunState.SUCCEEDED])
def test_error_on_a_non_failed_run_is_rejected(state: SyncRunState) -> None:
    finished = None if state is SyncRunState.RUNNING else END
    with pytest.raises(InvalidSyncRunSnapshot):
        SyncRunSnapshot(state, SyncRunTrigger.MANUAL, START, finished, "boom")


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(NaiveTimestamp):
        SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, datetime(2026, 12, 17))
    with pytest.raises(NaiveTimestamp):
        SyncRunSnapshot(
            SyncRunState.SUCCEEDED, SyncRunTrigger.MANUAL, START, datetime(2026, 12, 17, 11)
        )


def test_snapshot_is_frozen() -> None:
    snapshot = SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, START)
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.error = "x"  # type: ignore[misc]
