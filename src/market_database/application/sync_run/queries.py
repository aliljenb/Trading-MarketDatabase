"""Read use cases of the Sync Run context."""

from market_database.application.sync_run.dto import SyncStatusDto
from market_database.domain.sync_run.sync_status_reader import SyncStatusReader


class GetSyncStatus:
    """Returns the latest Sync Run for display."""

    def __init__(self, reader: SyncStatusReader) -> None:
        self._reader = reader

    def execute(self) -> SyncStatusDto | None:
        snapshot = self._reader.latest()
        if snapshot is None:
            return None
        return SyncStatusDto(
            state=snapshot.state.value,
            trigger=snapshot.trigger.value,
            started_at=snapshot.started_at,
            finished_at=snapshot.finished_at,
            error=snapshot.error,
            duration=snapshot.duration,
        )
