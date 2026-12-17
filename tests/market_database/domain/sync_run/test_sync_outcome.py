import pytest

from market_database.domain.sync_run.exceptions import InvalidSyncRunData
from market_database.domain.sync_run.sync_outcome import OutcomeKind, SyncOutcome
from market_database.domain.sync_run.value_objects import VerificationCounts, VerificationResult

RESULT = VerificationResult(VerificationCounts(1, 0))


def test_each_valid_kind() -> None:
    assert SyncOutcome(OutcomeKind.COMPLETED, verification=RESULT).verification == RESULT
    assert SyncOutcome(OutcomeKind.FAILED, error="boom").error == "boom"
    interrupted = SyncOutcome(OutcomeKind.INTERRUPTED)
    assert interrupted.verification is None and interrupted.error is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"kind": OutcomeKind.COMPLETED},
        {"kind": OutcomeKind.COMPLETED, "verification": RESULT, "error": "boom"},
        {"kind": OutcomeKind.FAILED},
        {"kind": OutcomeKind.FAILED, "error": ""},
        {"kind": OutcomeKind.FAILED, "error": "boom", "verification": RESULT},
        {"kind": OutcomeKind.INTERRUPTED, "error": "boom"},
        {"kind": OutcomeKind.INTERRUPTED, "verification": RESULT},
    ],
)
def test_each_invalid_combination_is_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises(InvalidSyncRunData):
        SyncOutcome(**kwargs)  # type: ignore[arg-type]
