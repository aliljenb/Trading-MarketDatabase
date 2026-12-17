"""Value objects of the Subscribed Trading Item aggregate."""

import re
from dataclasses import dataclass
from typing import ClassVar, Self

from market_database.domain.subscribed_trading_item.exceptions import (
    MalformedEodhdCode,
    MalformedTradingItemId,
)


@dataclass(frozen=True, order=True)
class EodhdCode:
    """A normalised, well-formed EODHD code such as `AAPL.US`."""

    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"^[A-Z0-9_-]+\.[A-Z]+$")

    value: str

    def __post_init__(self) -> None:
        if not self._PATTERN.fullmatch(self.value):
            raise MalformedEodhdCode(self.value)

    @classmethod
    def parse(cls, raw: str) -> Self:
        """Normalise `raw` (trim, uppercase) and validate it."""
        normalised = raw.strip().upper()
        if not cls._PATTERN.fullmatch(normalised):
            raise MalformedEodhdCode(raw)
        return cls(normalised)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class TradingItemId:
    """The opaque `TradingItemStore` identifier of a Trading Item."""

    PREFIX: ClassVar[str] = "itm_"

    value: str

    def __post_init__(self) -> None:
        if not self.value.startswith(self.PREFIX) or len(self.value) == len(self.PREFIX):
            raise MalformedTradingItemId(self.value)

    def __str__(self) -> str:
        return self.value
