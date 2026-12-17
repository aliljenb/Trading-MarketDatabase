"""Port for keeping a change from overlapping a Sync Run."""

from contextlib import AbstractContextManager
from typing import Protocol


class SyncExclusion(Protocol):
    def hold(self) -> AbstractContextManager[None]:
        """Take the sync lock for the duration of the block.

        Raises `SyncInProgress` if it is already taken.
        """
        ...
