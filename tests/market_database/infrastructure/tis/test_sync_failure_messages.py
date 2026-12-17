import pytest

from market_database.infrastructure.tis.sync_failure_messages import (
    SyncFailureMessages,
    redact,
)

KEY = "sk-secret-123"
CONFIG = "Market Database configuration error (privileges or schema version)"


@pytest.mark.parametrize(
    ("type_name", "expected"),
    [
        ("AuthError", "TradingItemStore authentication failed"),
        ("RateLimited", "TradingItemStore rate limit exceeded"),
        ("TransientError", "TradingItemStore unreachable"),
        ("SnapshotNotReady", "TradingItemStore unreachable"),
        ("OSError", "TradingItemStore unreachable"),
        ("SinkUnavailable", "Market Database (MySQL) unreachable"),
        ("SinkConfigurationError", CONFIG),
        ("SinkSchemaMismatch", CONFIG),
        ("NotFound", "TradingItemStore: Subscription or resource not found"),
        ("StoreError", "TradingItemStore reported an error"),
        (
            "ContractError",
            "TradingItemStore response not understood (check the tis-client version)",
        ),
    ],
)
def test_each_known_type_has_its_message(type_name: str, expected: str) -> None:
    assert SyncFailureMessages(KEY).readable(f"{type_name}: some detail") == expected


def test_an_unknown_type_uses_the_fallback() -> None:
    assert SyncFailureMessages(KEY).readable("WeirdError: x") == "Sync failed (WeirdError)"


@pytest.mark.parametrize("raw", ["no colon here", "", None])
def test_a_string_without_a_type_uses_the_fallback(raw: str | None) -> None:
    assert SyncFailureMessages(KEY).readable(raw) == "Sync failed (unknown)"


def test_the_message_text_is_never_shown_and_the_key_never_returned() -> None:
    messages = SyncFailureMessages(KEY)
    assert KEY not in messages.readable(f"AuthError: bad key {KEY}")
    assert KEY not in messages.readable(f"Weird: {KEY}")
    assert KEY not in messages.readable(f"{KEY}: whatever")


def test_a_type_that_is_the_key_is_redacted_in_the_fallback() -> None:
    assert "sk-secret" not in SyncFailureMessages("secret").readable("secret: x")


def test_redact() -> None:
    assert redact(f"a {KEY} b {KEY}", KEY) == "a *** b ***"
    assert redact("unchanged", "") == "unchanged"
