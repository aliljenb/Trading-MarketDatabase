import dataclasses

import pytest

from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import (
    ImportSummary,
    OverlappingSummaries,
)

A = ImportOutcome.ADDED
F = ImportOutcome.FAILED


def test_merge_of_disjoint_summaries() -> None:
    merged = ImportSummary({"A.US": A}).merge(ImportSummary({"B.US": F}))
    assert dict(merged.outcomes) == {"A.US": A, "B.US": F}


def test_merge_refuses_overlapping_keys() -> None:
    with pytest.raises(OverlappingSummaries) as caught:
        ImportSummary({"A.US": A}).merge(ImportSummary({"A.US": F}))
    assert caught.value.keys == frozenset({"A.US"})


def test_merge_leaves_the_operands_unchanged() -> None:
    left = ImportSummary({"A.US": A})
    left.merge(ImportSummary({"B.US": F}))
    assert dict(left.outcomes) == {"A.US": A}


def test_counts_and_sorted_codes() -> None:
    summary = ImportSummary({"C.US": A, "A.US": A, "B.US": F})
    assert summary.count(A) == 2
    assert summary.count(ImportOutcome.ALREADY_PRESENT) == 0
    assert summary.codes(A) == ["A.US", "C.US"]
    assert summary.codes(F) == ["B.US"]


def test_empty_summary() -> None:
    assert ImportSummary().count(A) == 0
    assert ImportSummary().codes(A) == []


def test_immutable() -> None:
    source = {"A.US": A}
    summary = ImportSummary(source)
    source["B.US"] = F
    assert "B.US" not in summary.outcomes
    with pytest.raises(TypeError):
        summary.outcomes["B.US"] = F  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        summary.outcomes = {}  # type: ignore[misc]
