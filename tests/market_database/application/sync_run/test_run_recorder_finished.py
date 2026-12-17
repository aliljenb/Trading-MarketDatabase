from datetime import UTC, datetime, timedelta

import pytest

from market_database.application.sync_run.commands import _RunRecorder
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.retention import SyncRunRetention
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.value_objects import (
    SyncRunState,
    SyncRunTrigger,
    UnrepairedDrift,
    VerificationCounts,
    VerificationResult,
)
from tests.market_database.fakes import (
    InMemorySubscribedTradingItemRepository,
    InMemorySyncRunRepository,
)

START = datetime(2026, 12, 17, 12, tzinfo=UTC)
END = START + timedelta(minutes=4)


class Setup:
    def __init__(self) -> None:
        self.runs = InMemorySyncRunRepository()
        self.items = InMemorySubscribedTradingItemRepository()
        self.times = iter([START, END, END, END])
        self.recorder = _RunRecorder(
            self.runs,
            self.items,
            SyncRunRetention(),
            SyncRunTrigger.MANUAL,
            lambda: next(self.times),
        )
        self.recorder.started()

    def subscribe(self, code: str, item_id: str) -> None:
        self.items.add(
            SubscribedTradingItem.subscribed(EodhdCode(code), TradingItemId(item_id), START)
        )

    def stored(self) -> SyncRun:
        latest = self.runs.latest()
        assert latest is not None
        return latest


def completed(*drift: UnrepairedDrift, counts: tuple[int, int] = (5, 2)) -> SyncOutcome:
    return SyncOutcome(
        OutcomeKind.COMPLETED,
        verification=VerificationResult(VerificationCounts(*counts), tuple(drift)),
    )


def test_a_clean_verification_stores_a_succeeded_run_with_its_counts() -> None:
    setup = Setup()
    setup.recorder.finished(completed(counts=(5, 2)))
    stored = setup.stored()
    assert stored.state is SyncRunState.SUCCEEDED
    assert stored.counts == VerificationCounts(5, 2)
    assert stored.finished_at == END


def test_unrepaired_drift_stores_a_failed_run_listing_codes_and_months_with_counts_kept() -> None:
    setup = Setup()
    setup.subscribe("MSFT.US", "itm_msft")
    setup.subscribe("AAPL.US", "itm_aapl")
    drift = (
        UnrepairedDrift(TradingItemId("itm_msft"), corporate_actions=True),
        UnrepairedDrift(TradingItemId("itm_aapl"), months=("2026-11", "2026-12")),
    )
    setup.recorder.finished(completed(*drift, counts=(9, 1)))
    stored = setup.stored()
    assert stored.state is SyncRunState.FAILED
    assert (
        stored.error == "Verification failed: AAPL.US 2026-11, 2026-12; MSFT.US corporate actions"
    )
    assert stored.counts == VerificationCounts(9, 1)


def test_an_item_missing_from_the_internal_list_is_shown_by_its_id() -> None:
    setup = Setup()
    setup.recorder.finished(
        completed(UnrepairedDrift(TradingItemId("itm_gone"), months=("2026-12",)))
    )
    assert setup.stored().error == "Verification failed: itm_gone 2026-12"


def test_an_unreadable_internal_list_falls_back_to_ids() -> None:
    setup = Setup()
    setup.items.fail_next(PersistenceError("disk"), "list_all")
    setup.recorder.finished(completed(UnrepairedDrift(TradingItemId("itm_a"), months=("2026-12",))))
    assert setup.stored().error == "Verification failed: itm_a 2026-12"


def test_a_failed_outcome() -> None:
    setup = Setup()
    setup.recorder.finished(SyncOutcome(OutcomeKind.FAILED, error="TradingItemStore unreachable"))
    stored = setup.stored()
    assert (stored.state, stored.error, stored.counts) == (
        SyncRunState.FAILED,
        "TradingItemStore unreachable",
        None,
    )


def test_an_interrupted_outcome() -> None:
    setup = Setup()
    setup.recorder.finished(SyncOutcome(OutcomeKind.INTERRUPTED))
    stored = setup.stored()
    assert (stored.state, stored.error) == (SyncRunState.FAILED, "Interrupted")


def test_finishing_before_starting_is_a_programming_error() -> None:
    recorder = _RunRecorder(
        InMemorySyncRunRepository(),
        InMemorySubscribedTradingItemRepository(),
        SyncRunRetention(),
        SyncRunTrigger.CRON,
        lambda: START,
    )
    with pytest.raises(RuntimeError):
        recorder.finished(SyncOutcome(OutcomeKind.INTERRUPTED))
