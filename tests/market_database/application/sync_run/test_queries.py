from datetime import UTC, datetime, timedelta

import pytest

from market_database.application.sync_run.dto import SyncStatusDto
from market_database.application.sync_run.queries import GetSyncStatus
from market_database.domain.sync_run.value_objects import (
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
)
from tests.market_database.fakes import InMemorySyncStatusReader

START = datetime(2026, 12, 17, 10, tzinfo=UTC)
END = START + timedelta(minutes=2)


def test_none_when_never_synced() -> None:
    assert GetSyncStatus(InMemorySyncStatusReader()).execute() is None


@pytest.mark.parametrize(
    ("snapshot", "expected"),
    [
        (
            SyncRunSnapshot(SyncRunState.RUNNING, SyncRunTrigger.MANUAL, START),
            SyncStatusDto("running", "manual", START, None, None),
        ),
        (
            SyncRunSnapshot(SyncRunState.SUCCEEDED, SyncRunTrigger.CRON, START, END),
            SyncStatusDto("succeeded", "cron", START, END, None, END - START),
        ),
        (
            SyncRunSnapshot(SyncRunState.FAILED, SyncRunTrigger.CRON, START, END, "boom"),
            SyncStatusDto("failed", "cron", START, END, "boom", END - START),
        ),
        (
            SyncRunSnapshot(SyncRunState.FAILED, SyncRunTrigger.CRON, START, END, "Interrupted"),
            SyncStatusDto("failed", "cron", START, END, "Interrupted"),
        ),
    ],
)
def test_each_state_maps_to_the_dto(snapshot: SyncRunSnapshot, expected: SyncStatusDto) -> None:
    assert GetSyncStatus(InMemorySyncStatusReader(latest=snapshot)).execute() == expected


def test_only_latest_is_read() -> None:
    reader = InMemorySyncStatusReader()
    GetSyncStatus(reader).execute()
    assert [name for name, _ in reader.calls] == ["latest"]
