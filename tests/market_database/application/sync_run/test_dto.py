import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from market_database.application.sync_run.dto import SyncStatusDto

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def test_dto_is_frozen() -> None:
    dto = SyncStatusDto("running", "manual", NOW, None, None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        dto.state = "failed"  # type: ignore[misc]


def test_finished_at_and_error_are_optional() -> None:
    running = SyncStatusDto("running", "cron", NOW, None, None)
    failed = SyncStatusDto("failed", "cron", NOW, NOW, "Interrupted")
    assert running.finished_at is None and running.error is None
    assert failed.finished_at == NOW and failed.error == "Interrupted"


def test_duration_is_optional() -> None:
    took = timedelta(seconds=2)
    assert SyncStatusDto("succeeded", "cron", NOW, NOW, None).duration is None
    assert SyncStatusDto("succeeded", "cron", NOW, NOW + took, None, took).duration == took
