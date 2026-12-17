"""Domain errors of the Sync Run context, as used by the subscription feature."""


class SyncInProgress(Exception):
    """A Sync Run holds the sink lock, or one is already running."""

    def __init__(self) -> None:
        super().__init__("A sync is already in progress")


class SyncNotConfigured(Exception):
    """Syncing is not available in this build of the app."""

    def __init__(self) -> None:
        super().__init__("Sync not configured")


class InvalidSyncRunSnapshot(ValueError):
    """A `SyncRunSnapshot` would break one of its invariants."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Invalid sync run snapshot: {reason}")


class IllegalSyncRunTransition(Exception):
    """A finished Sync Run was changed again. This is a programming error."""

    def __init__(self, run_id: str, from_state: str, action: str) -> None:
        self.run_id = run_id
        self.from_state = from_state
        self.action = action
        super().__init__(f"Cannot {action} Sync Run {run_id}: it is already {from_state}")


class InvalidSyncRunData(ValueError):
    """A Sync Run value object or entity would break one of its invariants."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Invalid Sync Run data: {reason}")
