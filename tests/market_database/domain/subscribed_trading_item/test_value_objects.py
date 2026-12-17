import dataclasses

import pytest

from market_database.domain.subscribed_trading_item.exceptions import (
    MalformedEodhdCode,
    MalformedTradingItemId,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)


def test_parse_normalises_whitespace_and_case() -> None:
    assert EodhdCode.parse(" aapl.us ") == EodhdCode("AAPL.US")


@pytest.mark.parametrize("raw", ["AAPL.US", "VOLV-B.ST", "BRK_B.US", "0700.HK"])
def test_well_formed_codes_are_accepted(raw: str) -> None:
    assert EodhdCode.parse(raw).value == raw


@pytest.mark.parametrize(
    "raw",
    ["", "   ", "AAPL", "AAPL.US.X", "AAPL.U5", "AA PL.US", ".US", "AAPL.", "AAPL .US"],
)
def test_malformed_codes_are_rejected(raw: str) -> None:
    with pytest.raises(MalformedEodhdCode) as caught:
        EodhdCode.parse(raw)
    assert caught.value.raw == raw


def test_constructor_rejects_unnormalised_value() -> None:
    with pytest.raises(MalformedEodhdCode):
        EodhdCode("aapl.us")


def test_codes_are_ordered_by_value_and_hashable() -> None:
    codes = [EodhdCode("VOLV-B.ST"), EodhdCode("AAPL.US"), EodhdCode("MSFT.US")]
    assert [c.value for c in sorted(codes)] == ["AAPL.US", "MSFT.US", "VOLV-B.ST"]
    assert len({EodhdCode("AAPL.US"), EodhdCode.parse("aapl.us")}) == 1


def test_code_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        EodhdCode("AAPL.US").value = "X.US"  # type: ignore[misc]


def test_valid_trading_item_id() -> None:
    assert TradingItemId("itm_01HZ").value == "itm_01HZ"
    assert str(TradingItemId("itm_01HZ")) == "itm_01HZ"


@pytest.mark.parametrize("raw", ["", "01HZ", "ITM_01HZ", "itm_"])
def test_invalid_trading_item_id(raw: str) -> None:
    with pytest.raises(MalformedTradingItemId):
        TradingItemId(raw)
