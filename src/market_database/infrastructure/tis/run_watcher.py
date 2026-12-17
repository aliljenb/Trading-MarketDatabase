"""Watches one engine run: starts the record, ends the run, and builds the outcome."""

from collections import defaultdict
from typing import Protocol

from tis_client.application.ports.reconciler import ReconcileOutcome, ReconciliationReport
from tis_client.sync import SyncState, SyncStatus

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.store_synchronizer import CancelSignal, SyncRunListener
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.transient_failure_streak import TransientFailureStreak
from market_database.domain.sync_run.value_objects import (
    UnrepairedDrift,
    VerificationCounts,
    VerificationResult,
)
from market_database.infrastructure.tis.sync_failure_messages import SyncFailureMessages


class RunnableEngine(Protocol):
    """The part of `SyncEngine` the watcher uses."""

    def stop(self) -> None: ...

    def status(self) -> SyncStatus: ...


class RunWatcher:
    """Ends a run once the last months are verified, and turns the end into a `SyncOutcome`.

    `on_transition` runs on the engine's thread, which swallows exceptions from callbacks, so
    nothing here raises. An error from the listener is kept in `start_error` or `finish_error`
    for the synchronizer to raise after the run.
    """

    def __init__(
        self,
        engine: RunnableEngine,
        listener: SyncRunListener,
        cancel: CancelSignal,
        messages: SyncFailureMessages,
        streak: TransientFailureStreak,
    ) -> None:
        self._engine = engine
        self._listener = listener
        self._cancel = cancel
        self._messages = messages
        self._streak = streak
        # Catching up again after a failed verification succeeds and resets `_streak`, so failed
        # verifications are counted on their own. Otherwise they would repeat for ever.
        self._verification_streak = streak
        self._started = False
        self._verifying = False
        self._rebuilt = False
        self._finished = False
        self.gave_up = False
        self.start_error: Exception | None = None
        self.finish_error: Exception | None = None
        self._stop_requested = False

    def on_transition(self, old: SyncState, new: SyncState, reason: str) -> None:
        self._start_once()
        self._track_verification(old, new, reason)
        self._track_failures(old, new, reason)
        if new is SyncState.IN_SYNC and self._verifying:
            self._stop_engine()
        if new in (SyncState.STOPPED, SyncState.FAILED):
            self._finish(new)

    # --- control flow ----------------------------------------------------------------------

    def _start_once(self) -> None:
        if self._started:
            return
        self._started = True
        try:
            self._listener.started()
        except Exception as error:  # noqa: BLE001 - kept and re-raised by the synchronizer
            self.start_error = error
            self._stop_engine()

    def _track_verification(self, old: SyncState, new: SyncState, reason: str) -> None:
        if new is SyncState.RECONCILING:
            self._verifying = True
        elif old is SyncState.RECONCILING and new is SyncState.BACKOFF:
            self._verifying = False  # it failed; the engine catches up and verifies again
        elif self._verifying and reason == "full resync":
            self._rebuilt = True

    def _stop_engine(self) -> None:
        if not self._stop_requested:
            self._stop_requested = True
            self._engine.stop()

    # --- give-up rule ----------------------------------------------------------------------

    def _track_failures(self, old: SyncState, new: SyncState, reason: str) -> None:
        if new is SyncState.BACKOFF and old is not SyncState.RESYNC_REQUIRED:
            self._streak = self._streak.failed()
            if old is SyncState.RECONCILING:
                self._verification_streak = self._verification_streak.failed()
        elif (
            reason.endswith(("applied", "merged"))
            or reason == "reconciled"
            or new is SyncState.IN_SYNC
        ):
            self._streak = self._streak.progressed()
        exhausted = self._streak.exhausted or self._verification_streak.exhausted
        if exhausted and not self.gave_up:
            self.gave_up = True
            self._stop_engine()

    # --- outcome ---------------------------------------------------------------------------

    def _finish(self, new: SyncState) -> None:
        if self._finished or self.start_error is not None:
            return
        self._finished = True
        try:
            self._listener.finished(self._outcome(new))
        except Exception as error:  # noqa: BLE001 - kept and re-raised by the synchronizer
            self.finish_error = error

    def _outcome(self, new: SyncState) -> SyncOutcome:
        status = self._engine.status()
        if new is SyncState.FAILED:
            return SyncOutcome(OutcomeKind.FAILED, error=self._messages.readable(status.last_error))
        if self.gave_up:
            reason = self._messages.readable(status.last_error)
            error = f"Gave up after {self._streak.limit} failed attempts: {reason}"
            return SyncOutcome(OutcomeKind.FAILED, error=error)
        if self._cancel.is_set():
            return SyncOutcome(OutcomeKind.INTERRUPTED)
        report = status.last_reconciliation
        if report is None:
            return SyncOutcome(OutcomeKind.FAILED, error="Verification did not run")
        if report.outcome is ReconcileOutcome.RESYNC_REQUIRED and not self._rebuilt:
            return SyncOutcome(OutcomeKind.FAILED, error="Verification did not finish")
        return SyncOutcome(OutcomeKind.COMPLETED, verification=self._verification(report))

    def _verification(self, report: ReconciliationReport) -> VerificationResult:
        counts = VerificationCounts(report.trading_items_checked, report.months_repaired)
        if self._rebuilt:
            return VerificationResult(counts, rebuilt=True)
        months: dict[str, set[str]] = defaultdict(set)
        corporate_actions: set[str] = set()
        for failure in report.failed:
            if failure.period is None:
                corporate_actions.add(failure.trading_item_id)
            else:
                months[failure.trading_item_id].add(failure.period)
        drift = tuple(
            UnrepairedDrift(
                TradingItemId(item_id),
                tuple(sorted(months.get(item_id, ()))),
                item_id in corporate_actions,
            )
            for item_id in sorted(months.keys() | corporate_actions)
        )
        return VerificationResult(counts, drift)
