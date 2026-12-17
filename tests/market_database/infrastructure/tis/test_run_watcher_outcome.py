from tis_client.application.ports.reconciler import ReconcileOutcome
from tis_client.domain.reconciliation.failure import ReconciliationFailed

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.value_objects import (
    UnrepairedDrift,
    VerificationCounts,
)
from tests.market_database.infrastructure.tis.watcher_support import (
    API_KEY,
    Harness,
    S,
    report,
)

STOP = (S.IN_SYNC, S.STOPPED, "stop requested")


def verified(h: Harness) -> None:
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.CATCHING_UP, S.IN_SYNC, "page applied"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.IN_SYNC, "reconciled"),
    )


def only_outcome(h: Harness) -> SyncOutcome:
    assert len(h.listener.outcomes) == 1
    return h.listener.outcomes[0]


def test_a_clean_report_completes_with_its_counts() -> None:
    h = Harness()
    h.engine.last_reconciliation = report(checked=5, repaired=2)
    verified(h)
    h.go(STOP)
    outcome = only_outcome(h)
    assert outcome.kind is OutcomeKind.COMPLETED
    assert outcome.verification is not None
    assert outcome.verification.counts == VerificationCounts(5, 2)
    assert outcome.verification.is_clean
    assert not outcome.verification.rebuilt


def test_failures_are_grouped_per_item_into_months_and_corporate_actions() -> None:
    h = Harness()
    h.engine.last_reconciliation = report(
        failed=(
            ReconciliationFailed("itm_b", "2026-12", "checksum differs after repair"),
            ReconciliationFailed("itm_b", "2026-11", "checksum differs after repair"),
            ReconciliationFailed("itm_a", None, "checksum differs after repair"),
            ReconciliationFailed("itm_b", None, "checksum differs after repair"),
        )
    )
    verified(h)
    h.go(STOP)
    outcome = only_outcome(h)
    assert outcome.verification is not None
    assert outcome.verification.unrepaired == (
        UnrepairedDrift(TradingItemId("itm_a"), (), True),
        UnrepairedDrift(TradingItemId("itm_b"), ("2026-11", "2026-12"), True),
    )


def test_a_rebuild_in_the_same_run_gives_rebuilt_and_no_unrepaired_entries() -> None:
    h = Harness()
    h.engine.last_reconciliation = report(
        ReconcileOutcome.RESYNC_REQUIRED,
        failed=(ReconciliationFailed("itm_a", "2026-12", "x"),),
    )
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.RESYNC_REQUIRED, "cursor expired"),
        (S.RESYNC_REQUIRED, S.BOOTSTRAPPING, "full resync"),
        (S.BOOTSTRAPPING, S.IN_SYNC, "snapshot applied"),
        STOP,
    )
    outcome = only_outcome(h)
    assert outcome.kind is OutcomeKind.COMPLETED
    assert outcome.verification is not None
    assert outcome.verification.rebuilt
    assert outcome.verification.unrepaired == ()


def test_a_resync_before_verification_does_not_set_rebuilt() -> None:
    h = Harness()
    h.engine.last_reconciliation = report()
    h.go(
        (S.UNINITIALIZED, S.CATCHING_UP, "start"),
        (S.CATCHING_UP, S.RESYNC_REQUIRED, "cursor expired"),
        (S.RESYNC_REQUIRED, S.BOOTSTRAPPING, "full resync"),
        (S.BOOTSTRAPPING, S.IN_SYNC, "snapshot applied"),
        (S.IN_SYNC, S.RECONCILING, "reconcile due"),
        (S.RECONCILING, S.IN_SYNC, "reconciled"),
        STOP,
    )
    outcome = only_outcome(h)
    assert outcome.verification is not None
    assert not outcome.verification.rebuilt


def test_a_resync_report_without_a_rebuild_is_a_failure() -> None:
    h = Harness()
    h.engine.last_reconciliation = report(ReconcileOutcome.RESYNC_REQUIRED)
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.STOPPED, "stop requested"))
    assert only_outcome(h).kind is OutcomeKind.FAILED


def test_gave_up_reports_the_readable_reason() -> None:
    h = Harness()
    h.engine.last_error = f"TransientError: cannot reach host with key {API_KEY}"
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"))
    for _ in range(8):
        h.go((S.CATCHING_UP, S.BACKOFF, "transient failure"), (S.BACKOFF, S.CATCHING_UP, "retry 1"))
    h.go((S.CATCHING_UP, S.STOPPED, "stop requested"))
    outcome = only_outcome(h)
    assert outcome.kind is OutcomeKind.FAILED
    assert outcome.error == "Gave up after 8 failed attempts: TradingItemStore unreachable"


def test_a_cancelled_run_is_interrupted() -> None:
    h = Harness()
    h.cancel.set()
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.STOPPED, "stop requested"))
    assert only_outcome(h).kind is OutcomeKind.INTERRUPTED


def test_the_engines_failed_state_uses_the_readable_message() -> None:
    h = Harness()
    h.engine.last_error = f"AuthError: 401 for {API_KEY}"
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.FAILED, "permanent failure"))
    outcome = only_outcome(h)
    assert outcome.kind is OutcomeKind.FAILED
    assert outcome.error == "TradingItemStore authentication failed"


def test_no_report_is_a_failure() -> None:
    h = Harness()
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.STOPPED, "stop requested"))
    outcome = only_outcome(h)
    assert (outcome.kind, outcome.error) == (OutcomeKind.FAILED, "Verification did not run")


def test_a_start_error_means_finished_is_never_called() -> None:
    h = Harness()
    h.listener.start_error = RuntimeError("x")
    h.go((S.UNINITIALIZED, S.CATCHING_UP, "start"), (S.CATCHING_UP, S.STOPPED, "stop requested"))
    assert h.listener.outcomes == []


def test_a_failing_finished_is_kept_not_raised_to_the_engine() -> None:
    h = Harness()
    h.listener.finish_error = RuntimeError("db down")
    h.engine.last_reconciliation = report()
    verified(h)
    h.go(STOP)  # must not raise
    assert len(h.listener.outcomes) == 1
    assert h.watcher.finish_error is h.listener.finish_error


def test_finished_is_called_once_even_after_two_terminal_transitions() -> None:
    h = Harness()
    h.engine.last_reconciliation = report()
    verified(h)
    h.go(STOP, STOP)
    assert len(h.listener.outcomes) == 1
