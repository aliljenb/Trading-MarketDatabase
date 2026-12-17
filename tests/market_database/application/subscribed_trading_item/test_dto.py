import dataclasses
from datetime import UTC, datetime

import pytest

from market_database.application.subscribed_trading_item.dto import (
    AddResultDto,
    DeletionFailureDto,
    DeletionProgressDto,
    ImportProgressDto,
    ImportSummaryDto,
    SubscribedTradingItemDto,
)
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def test_dtos_are_frozen() -> None:
    summary = ImportSummaryDto({}, {})
    for dto in (
        SubscribedTradingItemDto("AAPL.US", "itm_1", NOW),
        AddResultDto("AAPL.US", "added"),
        summary,
        ImportProgressDto(0, 1, "running", summary),
        DeletionFailureDto("AAPL.US", "unexpected"),
        DeletionProgressDto(0, 1, "running", (), ()),
    ):
        field = dataclasses.fields(dto)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(dto, field, None)


def test_dtos_hold_only_primitives_datetimes_and_dicts() -> None:
    allowed = (str, int, bool, datetime, dict, list, ImportSummaryDto)
    for dto in (
        SubscribedTradingItemDto("AAPL.US", "itm_1", NOW),
        AddResultDto("AAPL.US", "already_present"),
        ImportProgressDto(1, 2, "finished", ImportSummaryDto({"ADDED": 1}, {"ADDED": ["A.US"]})),
    ):
        for field in dataclasses.fields(dto):
            assert isinstance(getattr(dto, field.name), allowed)


def test_summary_dto_counts_every_outcome_and_omits_already_present_codes() -> None:
    summary = ImportSummary(
        {
            "B.US": ImportOutcome.ADDED,
            "A.US": ImportOutcome.ADDED,
            "C.US": ImportOutcome.ALREADY_PRESENT,
            "bad": ImportOutcome.REJECTED_MALFORMED,
        }
    )
    dto = ImportSummaryDto.from_summary(summary)
    assert dto.counts == {
        "ADDED": 2,
        "REQUESTED": 0,
        "ALREADY_PRESENT": 1,
        "REJECTED_MALFORMED": 1,
        "REJECTED_UNKNOWN": 0,
        "REJECTED_UNSUPPORTED": 0,
        "FAILED": 0,
    }
    assert dto.codes["ADDED"] == ["A.US", "B.US"]
    assert dto.codes["REJECTED_MALFORMED"] == ["bad"]
    assert "ALREADY_PRESENT" not in dto.codes


def test_request_not_permitted_defaults_to_false() -> None:
    progress = ImportProgressDto(0, 1, "running", ImportSummaryDto({}, {}))
    assert progress.request_not_permitted is False
    assert ImportProgressDto(0, 1, "running", progress.summary, True).request_not_permitted


def test_summary_dto_lists_the_codes_of_the_new_outcomes() -> None:
    summary = ImportSummary(
        {
            "R.US": ImportOutcome.REQUESTED,
            "U.US": ImportOutcome.REJECTED_UNSUPPORTED,
        }
    )
    dto = ImportSummaryDto.from_summary(summary)
    assert dto.counts["REQUESTED"] == 1
    assert dto.counts["REJECTED_UNSUPPORTED"] == 1
    assert dto.codes["REQUESTED"] == ["R.US"]
    assert dto.codes["REJECTED_UNSUPPORTED"] == ["U.US"]


def test_deletion_dtos_keep_their_fields_and_compare_by_value() -> None:
    failure = DeletionFailureDto("AAPL.US", "sync_in_progress")
    progress = DeletionProgressDto(2, 3, "running", ("MSFT.US",), (failure,))
    assert progress.processed == 2 and progress.total == 3
    assert progress.deleted == ("MSFT.US",) and progress.failed == (failure,)
    assert progress == DeletionProgressDto(
        2, 3, "running", ("MSFT.US",), (DeletionFailureDto("AAPL.US", "sync_in_progress"),)
    )
