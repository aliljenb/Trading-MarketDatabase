"""Shared fakes for the `RunWatcher` tests."""

import threading

from tis_client.application.ports.reconciler import ReconcileOutcome, ReconciliationReport
from tis_client.domain.reconciliation.failure import ReconciliationFailed
from tis_client.sync import SyncState, SyncStatus

from market_database.domain.sync_run.store_synchronizer import SyncRunListener
from market_database.domain.sync_run.sync_outcome import SyncOutcome
from market_database.domain.sync_run.transient_failure_streak import TransientFailureStreak
from market_database.infrastructure.tis.run_watcher import RunWatcher
from market_database.infrastructure.tis.sync_failure_messages import SyncFailureMessages

S = SyncState
API_KEY = "sk-secret"


def report(
    outcome: ReconcileOutcome = ReconcileOutcome.IN_SYNC,
    *,
    checked: int = 3,
    repaired: int = 0,
    failed: tuple[ReconciliationFailed, ...] = (),
) -> ReconciliationReport:
    return ReconciliationReport(
        outcome=outcome,
        cursor=10,
        trading_items_checked=checked,
        years_mismatched=0,
        months_mismatched=0,
        months_repaired=repaired,
        action_sets_mismatched=0,
        action_sets_repaired=0,
        failed=failed,
        local_only=(),
        store_only=(),
        overdue=(),
        resync_reason=None,
        repaired_bars=(),
        repaired_action_ids=(),
    )


class FakeEngine:
    def __init__(self) -> None:
        self.stops = 0
        self.last_error: str | None = None
        self.last_reconciliation: ReconciliationReport | None = None

    def stop(self) -> None:
        self.stops += 1

    def status(self) -> SyncStatus:
        return SyncStatus(
            state=S.STOPPED,
            cursor=10,
            last_seen_head_seq=10,
            lag_events=0,
            last_success_at=None,
            last_error=self.last_error,
            complete_through={},
            last_reconciliation=self.last_reconciliation,
        )


class RecordingListener:
    def __init__(self) -> None:
        self.started_calls = 0
        self.outcomes: list[SyncOutcome] = []
        self.start_error: Exception | None = None
        self.finish_error: Exception | None = None

    def started(self) -> None:
        self.started_calls += 1
        if self.start_error is not None:
            raise self.start_error

    def finished(self, outcome: SyncOutcome) -> None:
        self.outcomes.append(outcome)
        if self.finish_error is not None:
            raise self.finish_error


class Harness:
    def __init__(self, limit: int = 8) -> None:
        self.engine = FakeEngine()
        self.listener = RecordingListener()
        self.cancel = threading.Event()
        listener: SyncRunListener = self.listener
        self.watcher = RunWatcher(
            self.engine,
            listener,
            self.cancel,
            SyncFailureMessages(API_KEY),
            TransientFailureStreak(limit=limit),
        )

    def go(self, *steps: tuple[SyncState, SyncState, str]) -> None:
        for old, new, reason in steps:
            self.watcher.on_transition(old, new, reason)
