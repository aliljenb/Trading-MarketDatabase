"""The Trading Items file: a submitted list of EODHD codes."""

from dataclasses import dataclass
from typing import ClassVar, Self

from market_database.domain.subscribed_trading_item.exceptions import (
    EmptyTradingItemsFile,
    MalformedEodhdCode,
    TooManyCodes,
    UnreadableTradingItemsFile,
)
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode

_BOM = "\ufeff"


@dataclass(frozen=True)
class TradingItemsFile:
    """A parsed file: its well-formed codes and its malformed lines, each distinct."""

    MAX_CODES: ClassVar[int] = 2_000

    codes: tuple[EodhdCode, ...]
    malformed: tuple[str, ...]

    @classmethod
    def parse(cls, content: bytes) -> Self:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise UnreadableTradingItemsFile from error
        text = text.removeprefix(_BOM)

        lines = (cls._normalise(line) for line in text.replace("\r\n", "\n").split("\n"))
        distinct = list(dict.fromkeys(line for line in lines if line))
        if not distinct:
            raise EmptyTradingItemsFile
        if len(distinct) > cls.MAX_CODES:
            raise TooManyCodes(len(distinct), cls.MAX_CODES)

        codes: list[EodhdCode] = []
        malformed: list[str] = []
        for line in distinct:
            try:
                codes.append(EodhdCode.parse(line))
            except MalformedEodhdCode:
                malformed.append(line)
        return cls(tuple(codes), tuple(malformed))

    @staticmethod
    def _normalise(line: str) -> str:
        line = line.strip()
        if len(line) >= 2 and line.startswith('"') and line.endswith('"'):
            line = line[1:-1]
        return line.strip().upper()
