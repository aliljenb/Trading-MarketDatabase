"""Domain errors shared across aggregates."""


class NaiveTimestamp(ValueError):
    """A timestamp without a UTC offset was given where a UTC one is required."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"{name} must be timezone-aware (UTC)")
