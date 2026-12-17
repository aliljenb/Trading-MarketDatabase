import pytest

from market_database.domain.sync_run.exceptions import InvalidSyncRunData
from market_database.domain.sync_run.transient_failure_streak import TransientFailureStreak


def test_seven_failures_are_not_exhausted_and_the_eighth_is() -> None:
    streak = TransientFailureStreak()
    for _ in range(7):
        streak = streak.failed()
    assert not streak.exhausted
    assert streak.failed().exhausted


def test_progress_resets_the_count() -> None:
    streak = TransientFailureStreak()
    for _ in range(7):
        streak = streak.failed()
    assert streak.progressed().count == 0
    assert not streak.progressed().failed().exhausted


def test_methods_return_new_instances() -> None:
    streak = TransientFailureStreak()
    changed = streak.failed()
    assert streak.count == 0
    assert changed.count == 1


def test_a_custom_limit_and_an_invalid_one() -> None:
    assert TransientFailureStreak(limit=1).failed().exhausted
    with pytest.raises(InvalidSyncRunData):
        TransientFailureStreak(limit=0)
