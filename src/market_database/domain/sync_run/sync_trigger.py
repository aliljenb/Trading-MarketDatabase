"""Port for starting a manual Sync Run."""

from typing import Protocol


class SyncTrigger(Protocol):
    @property
    def available(self) -> bool:
        """Whether a manual sync can be started at all."""
        ...

    def start_manual(self) -> None:
        """Return once the run is recorded as running, without waiting for its end.

        Raises `SyncInProgress` if a run is already in progress.
        """
        ...

    def shutdown(self, timeout: float) -> None:
        """Stop a manual run that this process started and wait up to `timeout` seconds.

        Makes sure the run ends up recorded as failed "Interrupted". A no-op when
        no manual run is active.
        """
        ...
