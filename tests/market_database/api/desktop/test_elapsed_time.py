from datetime import UTC, datetime, timedelta

import pytest

from market_database.api.desktop.elapsed_time import format_duration, format_elapsed

START = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "Elapsed 0:00"),
        (5, "Elapsed 0:05"),
        (59, "Elapsed 0:59"),
        (60, "Elapsed 1:00"),
        (83, "Elapsed 1:23"),
        (3599, "Elapsed 59:59"),
        (3600, "Elapsed 1:00:00"),
        (3725, "Elapsed 1:02:05"),
        (25 * 3600, "Elapsed 25:00:00"),
    ],
)
def test_the_format(seconds: int, expected: str) -> None:
    assert format_elapsed(START, START + timedelta(seconds=seconds)) == expected


def test_a_clock_before_the_start_gives_zero_not_a_negative_time() -> None:
    assert format_elapsed(START, START - timedelta(seconds=30)) == "Elapsed 0:00"


def test_fractions_of_a_second_are_dropped() -> None:
    assert format_elapsed(START, START + timedelta(seconds=5, milliseconds=900)) == "Elapsed 0:05"


@pytest.mark.parametrize(
    ("milliseconds", "expected"),
    [
        (0, "< 0.1 s"),
        (99, "< 0.1 s"),
        (100, "0.1 s"),
        (476, "0.4 s"),
        (59_960, "59.9 s"),
        (60_000, "1:00"),
        (125_000, "2:05"),
        (3_599_900, "59:59"),
        (3_600_000, "1:00:00"),
        (3_725_000, "1:02:05"),
    ],
)
def test_the_duration_is_rounded_down_to_the_precision_shown(
    milliseconds: int, expected: str
) -> None:
    assert format_duration(timedelta(milliseconds=milliseconds)) == expected
