"""Stand-ins for the sync ports until `store-sync-integration` provides the real ones."""

from market_database.domain.sync_run.exceptions import SyncNotConfigured
from market_database.domain.sync_run.value_objects import SyncRunSnapshot


class UnavailableSyncStatusReader:
    """Reports that no sync has ever run."""

    def latest(self) -> SyncRunSnapshot | None:
        return None

    def latest_succeeded(self) -> SyncRunSnapshot | None:
        return None


class UnavailableSyncTrigger:
    """A trigger that cannot start anything; the UI disables "Sync now"."""

    @property
    def available(self) -> bool:
        return False

    def start_manual(self) -> None:
        raise SyncNotConfigured

    def shutdown(self, timeout: float) -> None:
        return None
