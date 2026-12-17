"""Port for reading the latest Sync Run."""

from typing import Protocol

from market_database.domain.sync_run.value_objects import SyncRunSnapshot


class SyncStatusReader(Protocol):
    def latest(self) -> SyncRunSnapshot | None:
        """The most recent run in any state, or `None` if there was none."""
        ...

    def latest_succeeded(self) -> SyncRunSnapshot | None:
        """The most recent run in state `SUCCEEDED`, or `None`."""
        ...
