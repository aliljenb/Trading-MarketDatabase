from tests.market_database.infrastructure.tis.watcher_support import Harness, S


def test_started_is_called_once_on_the_first_transition_only() -> None:
    h = Harness()
    h.go(
        (S.UNINITIALIZED, S.BOOTSTRAPPING, "start"),
        (S.BOOTSTRAPPING, S.IN_SYNC, "snapshot applied"),
    )
    assert h.listener.started_calls == 1


def test_no_stop_at_the_first_in_sync_before_verification() -> None:
    h = Harness()
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.IN_SYNC, "page applied"))
    assert h.engine.stops == 0


def test_stop_at_the_first_in_sync_after_reconciling() -> None:
    h = Harness()
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.CATCHING_UP, S.IN_SYNC, "page applied"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.IN_SYNC, "reconciled"),
    )
    assert h.engine.stops == 1


def test_stop_after_a_resync_followed_by_in_sync() -> None:
    h = Harness()
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.CATCHING_UP, S.IN_SYNC, "page applied"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.RESYNC_REQUIRED, "cursor expired"),
        (S.RESYNC_REQUIRED, S.BOOTSTRAPPING, "full resync"),
        (S.BOOTSTRAPPING, S.IN_SYNC, "snapshot applied"),
    )
    assert h.engine.stops == 1


def test_stop_is_requested_only_once_even_if_in_sync_repeats() -> None:
    h = Harness()
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.IN_SYNC, "reconciled"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.IN_SYNC, "reconciled"),
    )
    assert h.engine.stops == 1


def test_a_failing_started_stops_the_engine_and_is_kept() -> None:
    h = Harness()
    error = RuntimeError("no record")
    h.listener.start_error = error
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"))
    assert h.engine.stops == 1
    assert h.watcher.start_error is error
    h.go((S.CATCHING_UP, S.STOPPED, "stop requested"))
    assert h.listener.started_calls == 1
    assert h.listener.outcomes == []


def test_a_failed_verification_is_not_mistaken_for_a_finished_one() -> None:
    h = Harness()
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.CATCHING_UP, S.IN_SYNC, "page applied"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.BACKOFF, "transient failure"),
        (S.BACKOFF, S.CATCHING_UP, "retry 1"),
        (S.CATCHING_UP, S.IN_SYNC, "page applied"),
    )
    assert h.engine.stops == 0  # verification has to run again
    h.go((S.IN_SYNC, S.RECONCILING, "reconcile due"), (S.RECONCILING, S.IN_SYNC, "reconciled"))
    assert h.engine.stops == 1
