"""Formats the time a Sync Run has been running."""

from datetime import datetime

_SECONDS_PER_HOUR = 3600
_SECONDS_PER_MINUTE = 60


def format_elapsed(started_at: datetime, now: datetime) -> str:
    """`Elapsed M:SS` below one hour and `Elapsed H:MM:SS` from one hour; never negative."""
    seconds = max(int((now - started_at).total_seconds()), 0)
    hours, rest = divmod(seconds, _SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, _SECONDS_PER_MINUTE)
    if hours:
        return f"Elapsed {hours}:{minutes:02d}:{secs:02d}"
    return f"Elapsed {minutes}:{secs:02d}"
