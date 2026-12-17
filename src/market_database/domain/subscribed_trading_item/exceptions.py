"""Domain errors of the Subscribed Trading Item aggregate."""

from enum import Enum


class MalformedEodhdCode(ValueError):
    """The input is not a well-formed EODHD code once normalised."""

    def __init__(self, raw: str) -> None:
        self.raw = raw
        super().__init__(f"Malformed EODHD code: {raw!r}")


class MalformedTradingItemId(ValueError):
    """The value is not a plausible `TradingItemStore` identifier."""

    def __init__(self, raw: str) -> None:
        self.raw = raw
        super().__init__(f"Malformed Trading Item ID: {raw!r}")


class UnreadableTradingItemsFile(Exception):
    """The submitted file is not valid UTF-8."""

    def __init__(self) -> None:
        super().__init__("The file is not valid UTF-8 text")


class EmptyTradingItemsFile(Exception):
    """The submitted file has no non-blank lines."""

    def __init__(self) -> None:
        super().__init__("The file contains no codes")


class TooManyCodes(Exception):
    """The submitted file has more distinct lines than the limit allows."""

    def __init__(self, count: int, limit: int) -> None:
        self.count = count
        self.limit = limit
        super().__init__(f"The file has {count} distinct codes; the limit is {limit}")


class UnknownEodhdCode(Exception):
    """The `TradingItemStore` refused a request because the code is not in its Symbols."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Unknown EODHD code: {code}")


class UnsupportedReason(Enum):
    """Why the `TradingItemStore` does not support a code."""

    EXCHANGE = "EXCHANGE"
    ASSET_TYPE = "ASSET_TYPE"


class UnsupportedEodhdCode(Exception):
    """The `TradingItemStore` refused a request because of the code's exchange or asset type."""

    def __init__(self, code: str, reason: UnsupportedReason) -> None:
        self.code = code
        self.reason = reason
        super().__init__(f"Unsupported EODHD code: {code} ({reason.name})")


class TradingItemStoreError(Exception):
    """Any failure of a `TradingItemStore` call."""

    def __init__(self, cause: BaseException | str) -> None:
        self.cause = cause
        super().__init__(f"TradingItemStore call failed: {cause}")


class RequestNotPermitted(TradingItemStoreError):
    """The `TradingItemStore` refused a request because the API key may not request items."""


class LookupFailed(TradingItemStoreError):
    """A lookup of a code failed, so it is unknown whether the code is onboarded."""


class PersistenceError(Exception):
    """The Market Database rejected a read or a write."""

    def __init__(self, cause: BaseException | str) -> None:
        self.cause = cause
        super().__init__(f"Market Database operation failed: {cause}")
