from market_database.domain.subscribed_trading_item.exceptions import (
    EmptyTradingItemsFile,
    LookupFailed,
    MalformedEodhdCode,
    MalformedTradingItemId,
    PersistenceError,
    RequestNotPermitted,
    TooManyCodes,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnreadableTradingItemsFile,
    UnsupportedEodhdCode,
    UnsupportedReason,
)


def test_malformed_eodhd_code_keeps_raw_and_names_it() -> None:
    error = MalformedEodhdCode("AAPL")
    assert error.raw == "AAPL"
    assert "AAPL" in str(error)


def test_malformed_trading_item_id_is_a_value_error() -> None:
    error = MalformedTradingItemId("x")
    assert isinstance(error, ValueError)
    assert error.raw == "x"
    assert "x" in str(error)


def test_too_many_codes_names_count_and_limit() -> None:
    error = TooManyCodes(1001, 1000)
    assert (error.count, error.limit) == (1001, 1000)
    assert "1001" in str(error)
    assert "1000" in str(error)


def test_unknown_eodhd_code_names_the_code() -> None:
    error = UnknownEodhdCode("ZZZZ.US")
    assert error.code == "ZZZZ.US"
    assert "ZZZZ.US" in str(error)


def test_store_and_persistence_errors_keep_their_cause() -> None:
    cause = RuntimeError("boom")
    store_error = TradingItemStoreError(cause)
    persistence_error = PersistenceError(cause)
    assert store_error.cause is cause
    assert persistence_error.cause is cause
    assert "boom" in str(store_error)
    assert "boom" in str(persistence_error)


def test_file_errors_have_messages() -> None:
    assert str(UnreadableTradingItemsFile())
    assert str(EmptyTradingItemsFile())


def test_unsupported_eodhd_code_keeps_code_and_reason_and_names_both() -> None:
    error = UnsupportedEodhdCode("AAPL.XX", UnsupportedReason.EXCHANGE)
    assert (error.code, error.reason) == ("AAPL.XX", UnsupportedReason.EXCHANGE)
    assert "AAPL.XX" in str(error)
    assert "EXCHANGE" in str(error)


def test_the_unsupported_reasons_are_exchange_and_asset_type() -> None:
    assert {reason.name for reason in UnsupportedReason} == {"EXCHANGE", "ASSET_TYPE"}


def test_request_not_permitted_keeps_its_cause_and_is_a_store_error() -> None:
    cause = ValueError("403")
    error = RequestNotPermitted(cause)
    assert error.cause is cause
    assert isinstance(error, TradingItemStoreError)
    assert "403" in str(error)


def test_lookup_failed_keeps_its_cause_and_is_a_store_error_but_not_a_refusal() -> None:
    cause = ValueError("down")
    error = LookupFailed(cause)
    assert error.cause is cause
    assert isinstance(error, TradingItemStoreError)
    assert not isinstance(error, RequestNotPermitted)
    assert "down" in str(error)
