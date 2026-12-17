import pytest

from market_database.domain.sync_run.transient_failure_streak import TransientFailureStreak
from tests.market_database.infrastructure.tis.watcher_support import Harness, S


def backoffs(h: Harness, n: int) -> None:
    for i in range(n):
        h.go(
            (S.CATCHING_UP, S.BACKOFF, "transient failure"),
            (S.BACKOFF, S.CATCHING_UP, f"retry {i}"),
        )


def start(h: Harness) -> None:
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"))


def test_seven_backoffs_then_success_never_stops() -> None:
    h = Harness()
    start(h)
    backoffs(h, 7)
    h.go((S.CATCHING_UP, S.IN_SYNC, "page applied"))
    assert h.engine.stops == 0
    assert not h.watcher.gave_up


def test_eight_in_a_row_stops_once() -> None:
    h = Harness()
    start(h)
    backoffs(h, 8)
    assert h.engine.stops == 1
    assert h.watcher.gave_up
    backoffs(h, 2)
    assert h.engine.stops == 1


def test_a_deferred_resync_backoff_is_not_counted() -> None:
    h = Harness()
    start(h)
    for _ in range(20):
        h.go(
            (S.RESYNC_REQUIRED, S.BACKOFF, "repeated resync"),
            (S.BACKOFF, S.RESYNC_REQUIRED, "retry 1"),
        )
    assert h.engine.stops == 0


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (S.BOOTSTRAPPING, S.CATCHING_UP, "snapshot applied"),
        (S.CATCHING_UP, S.CATCHING_UP, "page applied"),
        (S.BACKFILLING, S.CATCHING_UP, "backfill merged"),
        (S.RECONCILING, S.RECONCILING, "reconciled"),
    ],
)
def test_progress_reasons_reset_the_count(old: S, new: S, reason: str) -> None:
    h = Harness()
    start(h)
    backoffs(h, 7)
    h.go((old, new, reason))
    backoffs(h, 7)
    assert h.engine.stops == 0


def test_retry_transitions_are_not_progress() -> None:
    h = Harness(limit=2)
    start(h)
    h.go(
        (S.CATCHING_UP, S.BACKOFF, "transient failure"),
        (S.BACKOFF, S.CATCHING_UP, "retry 1"),
        (S.CATCHING_UP, S.BACKOFF, "transient failure"),
    )
    assert h.engine.stops == 1


def test_a_custom_streak_limit_is_used() -> None:
    assert TransientFailureStreak(limit=3).limit == 3
    h = Harness(limit=3)
    start(h)
    backoffs(h, 3)
    assert h.engine.stops == 1
