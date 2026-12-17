import pytest

from market_database.domain.sync_run.exceptions import (
    InvalidSyncRunSnapshot,
    SyncInProgress,
    SyncNotConfigured,
)


def test_distinct_exception_types_with_readable_messages() -> None:
    assert not issubclass(SyncInProgress, SyncNotConfigured)
    assert not issubclass(SyncNotConfigured, SyncInProgress)
    assert "already in progress" in str(SyncInProgress())
    assert "not configured" in str(SyncNotConfigured())


def test_invalid_snapshot_keeps_its_reason() -> None:
    error = InvalidSyncRunSnapshot("because")
    assert error.reason == "because"
    assert "because" in str(error)
    with pytest.raises(ValueError):
        raise error


def test_illegal_transition_keeps_its_arguments_and_names_them() -> None:
    from market_database.domain.sync_run.exceptions import IllegalSyncRunTransition

    error = IllegalSyncRunTransition("a" * 32, "succeeded", "fail")
    assert (error.run_id, error.from_state, error.action) == ("a" * 32, "succeeded", "fail")
    assert "a" * 32 in str(error)
    assert "succeeded" in str(error)
    assert "fail" in str(error)


def test_invalid_sync_run_data_is_a_value_error_with_its_reason() -> None:
    from market_database.domain.sync_run.exceptions import InvalidSyncRunData

    error = InvalidSyncRunData("because")
    assert isinstance(error, ValueError)
    assert error.reason == "because"
