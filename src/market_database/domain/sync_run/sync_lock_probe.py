"""Port for telling whether the sync lock is held."""

from typing import Protocol


class SyncLockProbe(Protocol):
    def is_held(self) -> bool:
        """Whether any process holds the sync lock now."""
        ...
