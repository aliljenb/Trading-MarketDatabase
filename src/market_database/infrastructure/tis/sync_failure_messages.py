"""Turns the engine's `last_error` string into a message safe to store and show."""

_REDACTED = "***"

_MESSAGES = {
    "AuthError": "TradingItemStore authentication failed",
    "RateLimited": "TradingItemStore rate limit exceeded",
    "TransientError": "TradingItemStore unreachable",
    "SnapshotNotReady": "TradingItemStore unreachable",
    "OSError": "TradingItemStore unreachable",
    "SinkUnavailable": "Market Database (MySQL) unreachable",
    "SinkConfigurationError": (
        "Market Database configuration error (privileges or schema version)"
    ),
    "SinkSchemaMismatch": "Market Database configuration error (privileges or schema version)",
    "NotFound": "TradingItemStore: Subscription or resource not found",
    "StoreError": "TradingItemStore reported an error",
    "ContractError": "TradingItemStore response not understood (check the tis-client version)",
}


def redact(text: str, api_key: str) -> str:
    """Replace every occurrence of the API key. An empty key changes nothing."""
    return text.replace(api_key, _REDACTED) if api_key else text


class SyncFailureMessages:
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def readable(self, last_error: str | None) -> str:
        """Map `"<ExceptionType>: <message>"` by type name; the message is never shown."""
        type_name = (last_error or "").partition(":")[0].strip()
        if ":" not in (last_error or ""):
            type_name = ""
        message = _MESSAGES.get(type_name)
        if message is None:
            shown = type_name if type_name.isidentifier() else "unknown"
            message = f"Sync failed ({shown})"
        return redact(message, self._api_key)
