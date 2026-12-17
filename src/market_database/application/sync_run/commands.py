"""Write use cases of the Sync Run context."""

from market_database.domain.sync_run.sync_trigger import SyncTrigger


class StartManualSync:
    """Starts a manual Sync Run. `SyncInProgress` passes through."""

    def __init__(self, trigger: SyncTrigger) -> None:
        self._trigger = trigger

    @property
    def available(self) -> bool:
        return self._trigger.available

    def execute(self) -> None:
        self._trigger.start_manual()


class StopManualSync:
    """Stops the manual Sync Run this process started, when the app closes."""

    def __init__(self, trigger: SyncTrigger) -> None:
        self._trigger = trigger

    def execute(self, timeout: float = 5.0) -> None:
        self._trigger.shutdown(timeout)
