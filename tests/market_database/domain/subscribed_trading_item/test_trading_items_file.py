import pytest

from market_database.domain.subscribed_trading_item.exceptions import (
    EmptyTradingItemsFile,
    TooManyCodes,
    UnreadableTradingItemsFile,
)
from market_database.domain.subscribed_trading_item.trading_items_file import (
    TradingItemsFile,
)
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode


def codes(file: TradingItemsFile) -> list[str]:
    return [c.value for c in file.codes]


def test_plain_lines() -> None:
    file = TradingItemsFile.parse(b"AAPL.US\nMSFT.US\n")
    assert codes(file) == ["AAPL.US", "MSFT.US"]
    assert file.malformed == ()


def test_bom_is_stripped() -> None:
    assert codes(TradingItemsFile.parse(b"\xef\xbb\xbfAAPL.US\n")) == ["AAPL.US"]


def test_quoted_lines_lose_one_pair_of_quotes() -> None:
    file = TradingItemsFile.parse(b'"AAPL.US"\n""MSFT.US""\n')
    assert codes(file) == ["AAPL.US"]
    assert file.malformed == ('"MSFT.US"',)


def test_crlf_and_blank_lines() -> None:
    file = TradingItemsFile.parse(b"AAPL.US\r\n\r\n   \r\nMSFT.US\r\n")
    assert codes(file) == ["AAPL.US", "MSFT.US"]


def test_duplicates_are_removed_in_first_seen_order() -> None:
    file = TradingItemsFile.parse(b"msft.us\nAAPL.US\n MSFT.US \nAAPL.US\n")
    assert codes(file) == ["MSFT.US", "AAPL.US"]


def test_header_line_is_malformed() -> None:
    file = TradingItemsFile.parse(b"code\nAAPL.US\n")
    assert codes(file) == ["AAPL.US"]
    assert file.malformed == ("CODE",)


def test_multi_column_line_is_malformed() -> None:
    file = TradingItemsFile.parse(b"AAPL.US,Apple\nMSFT.US\n")
    assert codes(file) == ["MSFT.US"]
    assert file.malformed == ("AAPL.US,APPLE",)


def test_duplicate_malformed_lines_are_listed_once() -> None:
    assert TradingItemsFile.parse(b"bad\nBAD\n").malformed == ("BAD",)


def test_non_utf8_is_unreadable() -> None:
    with pytest.raises(UnreadableTradingItemsFile):
        TradingItemsFile.parse(b"\xff\xfeAAPL.US")


@pytest.mark.parametrize("content", [b"", b"\n\n", b"  \r\n \t\n", b"\xef\xbb\xbf"])
def test_empty_and_whitespace_only_files(content: bytes) -> None:
    with pytest.raises(EmptyTradingItemsFile):
        TradingItemsFile.parse(content)


def _many(count: int) -> bytes:
    return "\n".join(f"C{i}.US" for i in range(count)).encode()


def test_exactly_the_limit_is_accepted() -> None:
    assert len(TradingItemsFile.parse(_many(2_000)).codes) == 2_000


def test_one_over_the_limit_is_rejected() -> None:
    with pytest.raises(TooManyCodes) as caught:
        TradingItemsFile.parse(_many(2_001))
    assert (caught.value.count, caught.value.limit) == (2_001, 2_000)


def test_duplicates_do_not_count_towards_the_limit() -> None:
    content = _many(2_000) + b"\nC0.US\nC1.US"
    assert len(TradingItemsFile.parse(content).codes) == 2_000


def test_codes_are_eodhd_codes() -> None:
    assert TradingItemsFile.parse(b"aapl.us").codes == (EodhdCode("AAPL.US"),)


def test_only_crlf_and_lf_split_lines() -> None:
    file = TradingItemsFile.parse(b"AAPL.US\rMSFT.US\n")
    assert codes(file) == []
    assert len(file.malformed) == 1
