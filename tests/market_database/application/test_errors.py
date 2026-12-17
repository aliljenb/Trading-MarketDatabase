import pytest

from market_database.application import errors
from market_database.domain.subscribed_trading_item import exceptions as item_exceptions
from market_database.domain.sync_run import exceptions as sync_exceptions


@pytest.mark.parametrize("name", errors.__all__)
def test_each_name_is_the_domain_class(name: str) -> None:
    domain = getattr(item_exceptions, name, None) or getattr(sync_exceptions, name)
    assert getattr(errors, name) is domain


def test_every_error_the_ui_handles_is_exported() -> None:
    assert set(errors.__all__) == {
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
    }
