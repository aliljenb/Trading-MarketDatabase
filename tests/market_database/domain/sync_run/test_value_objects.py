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


@pytest.mark.parametrize(
    ("state", "error"),
    [(SyncRunState.SUCCEEDED, None), (SyncRunState.FAILED, "Store unreachable")],
)
def test_a_finished_run_has_a_duration(state: SyncRunState, error: str | None) -> None:
    snapshot = SyncRunSnapshot(state, SyncRunTrigger.CRON, START, END, error)
    assert snapshot.duration == timedelta(minutes=3)


def test_a_running_run_has_no_duration() -> None:
    assert SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.CRON, START).duration is None


def test_an_interrupted_run_has_no_duration() -> None:
    snapshot = SyncRunSnapshot(SyncRunState.FAILED, SyncRunTrigger.CRON, START, END, "Interrupted")
    assert snapshot.duration is None


def test_snapshot_is_frozen() -> None:
    snapshot = SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, START)
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.error = "x"  # type: ignore[misc]


# --- SyncRunId, VerificationCounts, UnrepairedDrift, VerificationResult (store-sync-integration)

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.exceptions import InvalidSyncRunData
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    UnrepairedDrift,
    VerificationCounts,
    VerificationResult,
)


def test_a_valid_run_id() -> None:
    assert SyncRunId("0123456789abcdef0123456789abcdef").value == "0123456789abcdef0123456789abcdef"


@pytest.mark.parametrize(
    "raw",
    ["", "abc", "a" * 31, "a" * 33, "A" * 32, "g" * 32, "0123456789abcdef0123456789abcde-"],
)
def test_an_invalid_run_id(raw: str) -> None:
    with pytest.raises(InvalidSyncRunData):
        SyncRunId(raw)


def test_new_run_ids_are_valid_and_distinct() -> None:
    ids = {SyncRunId.new() for _ in range(50)}
    assert len(ids) == 50


def test_zero_counts_are_valid() -> None:
    counts = VerificationCounts(0, 0)
    assert (counts.trading_items_checked, counts.months_repaired) == (0, 0)


@pytest.mark.parametrize("args", [(-1, 0), (0, -1)])
def test_negative_counts_are_rejected(args: tuple[int, int]) -> None:
    with pytest.raises(InvalidSyncRunData):
        VerificationCounts(*args)


A = TradingItemId("itm_a")
B = TradingItemId("itm_b")


def test_drift_with_months_only_actions_only_and_both() -> None:
    assert UnrepairedDrift(A, months=("2026-11",)).corporate_actions is False
    assert UnrepairedDrift(A, corporate_actions=True).months == ()
    both = UnrepairedDrift(A, months=("2026-11", "2026-12"), corporate_actions=True)
    assert both.months == ("2026-11", "2026-12")


def test_an_empty_drift_entry_is_rejected() -> None:
    with pytest.raises(InvalidSyncRunData):
        UnrepairedDrift(A)


@pytest.mark.parametrize(
    "months",
    [("2026-12", "2026-11"), ("2026-11", "2026-11"), ("2026-13",), ("26-11",), ("2026-1",), ("x",)],
)
def test_unsorted_or_badly_formatted_months_are_rejected(months: tuple[str, ...]) -> None:
    with pytest.raises(InvalidSyncRunData):
        UnrepairedDrift(A, months=months)


def codes(item_id: TradingItemId) -> str:
    return {"itm_a": "MSFT.US", "itm_b": "AAPL.US"}.get(item_id.value, item_id.value)


def test_a_result_without_drift_is_clean() -> None:
    assert VerificationResult(VerificationCounts(3, 1)).is_clean


def test_the_failure_message_for_a_mixed_case_is_sorted_by_code_not_id() -> None:
    result = VerificationResult(
        VerificationCounts(2, 0),
        unrepaired=(
            UnrepairedDrift(A, corporate_actions=True),  # MSFT.US, id sorts first
            UnrepairedDrift(B, months=("2026-11", "2026-12")),  # AAPL.US
        ),
    )
    assert not result.is_clean
    assert result.failure_message(codes) == (
        "Verification failed: AAPL.US 2026-11, 2026-12; MSFT.US corporate actions"
    )


def test_an_item_with_months_and_corporate_actions() -> None:
    result = VerificationResult(
        VerificationCounts(1, 0),
        unrepaired=(UnrepairedDrift(B, months=("2026-12",), corporate_actions=True),),
    )
    assert result.failure_message(codes) == (
        "Verification failed: AAPL.US 2026-12, corporate actions"
    )


def test_code_of_can_fall_back_to_the_id() -> None:
    result = VerificationResult(
        VerificationCounts(1, 0),
        unrepaired=(UnrepairedDrift(TradingItemId("itm_zzz"), months=("2026-12",)),),
    )
    assert result.failure_message(lambda item_id: item_id.value) == (
        "Verification failed: itm_zzz 2026-12"
    )


def test_a_rebuilt_result_cannot_have_unrepaired_drift() -> None:
    with pytest.raises(InvalidSyncRunData):
        VerificationResult(
            VerificationCounts(1, 0), (UnrepairedDrift(A, months=("2026-12",)),), rebuilt=True
        )
    assert VerificationResult(VerificationCounts(1, 0), rebuilt=True).is_clean
