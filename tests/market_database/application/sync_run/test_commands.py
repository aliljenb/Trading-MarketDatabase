import pytest

from market_database.application.sync_run.commands import StartManualSync, StopManualSync
from market_database.domain.sync_run.exceptions import SyncInProgress
from tests.market_database.fakes import InMemorySyncTrigger


def test_start_forwards_to_the_trigger() -> None:
    trigger = InMemorySyncTrigger()
    StartManualSync(trigger).execute()
    assert trigger.calls_of("start_manual") == [()]


def test_sync_in_progress_passes_through() -> None:
    trigger = InMemorySyncTrigger()
    trigger.running = True
    with pytest.raises(SyncInProgress):
        StartManualSync(trigger).execute()


@pytest.mark.parametrize("available", [True, False])
def test_available_mirrors_the_trigger(available: bool) -> None:
    assert StartManualSync(InMemorySyncTrigger(available=available)).available is available


def test_stop_passes_the_timeout_with_a_default_of_five_seconds() -> None:
    trigger = InMemorySyncTrigger()
    StopManualSync(trigger).execute()
    StopManualSync(trigger).execute(2.5)
    assert trigger.calls_of("shutdown") == [(5.0,), (2.5,)]
