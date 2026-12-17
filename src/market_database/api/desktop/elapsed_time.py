"""Formats how long a Sync Run has been running, or took."""

from datetime import datetime, timedelta

_SECONDS_PER_HOUR = 3600
_SECONDS_PER_MINUTE = 60
_TENTH_OF_A_SECOND = timedelta(milliseconds=100)


def format_elapsed(started_at: datetime, now: datetime) -> str:
    """`Elapsed M:SS` below one hour and `Elapsed H:MM:SS` from one hour; never negative."""
    seconds = max(int((now - started_at).total_seconds()), 0)
    return f"Elapsed {_clock_text(seconds)}"


def format_duration(duration: timedelta) -> str:
    """`0.4 s` below one minute, then `M:SS` and `H:MM:SS`. Rounds down, in whole microseconds."""
    tenths = duration // _TENTH_OF_A_SECOND
    if tenths < 1:
        return "< 0.1 s"
    seconds, tenth = divmod(tenths, 10)
    if seconds < _SECONDS_PER_MINUTE:
        return f"{seconds}.{tenth} s"
    return _clock_text(seconds)


def _clock_text(seconds: int) -> str:
    """`M:SS` below one hour and `H:MM:SS` from one hour."""
    hours, rest = divmod(seconds, _SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, _SECONDS_PER_MINUTE)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"
