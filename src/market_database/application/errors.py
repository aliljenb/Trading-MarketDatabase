"""The failures the desktop UI handles, re-exported so `api/` never imports `domain/`."""

from market_database.domain.subscribed_trading_item.exceptions import (
    EmptyTradingItemsFile,
    LookupFailed,
    MalformedEodhdCode,
    PersistenceError,
    RequestNotPermitted,
    TooManyCodes,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnreadableTradingItemsFile,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.domain.sync_run.exceptions import SyncInProgress, SyncNotConfigured

__all__ = [
    "EmptyTradingItemsFile",
    "LookupFailed",
    "MalformedEodhdCode",
    "PersistenceError",
    "RequestNotPermitted",
    "SyncInProgress",
    "SyncNotConfigured",
    "TooManyCodes",
    "TradingItemStoreError",
    "UnknownEodhdCode",
    "UnreadableTradingItemsFile",
    "UnsupportedEodhdCode",
    "UnsupportedReason",
]
