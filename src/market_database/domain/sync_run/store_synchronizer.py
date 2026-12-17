"""Port for running one synchronisation under the sync lock."""

from typing import Protocol

from market_database.domain.sync_run.sync_outcome import SyncOutcome


class CancelSignal(Protocol):
    """A signal that asks a run to stop. `threading.Event` satisfies it."""

    def is_set(self) -> bool: ...

    def wait(self, timeout: float | None = None) -> bool: ...


class SyncRunListener(Protocol):
    def started(self) -> None:
        """Called once, as soon as the run holds the sync lock."""
        ...

    def finished(self, outcome: SyncOutcome) -> None:
        """Called once, while the run still holds the lock."""
        ...


class StoreSynchronizer(Protocol):
    def synchronize(self, listener: SyncRunListener, cancel: CancelSignal) -> None:
        """Run one Sync Run.

        Raises `SyncInProgress` if the lock is held; the listener is then never called.
        Otherwise calls `listener.started()`, then `listener.finished(outcome)`, and returns.
        An error from the listener is raised once the lock is free.
        """
        ...
