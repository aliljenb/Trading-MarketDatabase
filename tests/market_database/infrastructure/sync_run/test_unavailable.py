import pytest

from market_database.domain.sync_run.exceptions import SyncNotConfigured
from market_database.domain.sync_run.sync_status_reader import SyncStatusReader
from market_database.domain.sync_run.sync_trigger import SyncTrigger
from market_database.infrastructure.sync_run.unavailable import (
    UnavailableSyncStatusReader,
    UnavailableSyncTrigger,
)


def test_the_reader_reports_no_runs() -> None:
    reader: SyncStatusReader = UnavailableSyncStatusReader()  # mypy checks the protocol
    assert reader.latest() is None
    assert reader.latest_succeeded() is None


def test_the_trigger_is_unavailable() -> None:
    trigger: SyncTrigger = UnavailableSyncTrigger()
    assert trigger.available is False
    with pytest.raises(SyncNotConfigured):
        trigger.start_manual()
    trigger.shutdown(5.0)  # does nothing, and does not raise
