"""Maps a refused `TradingItemStore` request to the domain exception that names the refusal."""

from tis_client.application.ports.store_api_errors import StoreApiError
from tis_client.contract.messages import ProblemCode

from market_database.domain.subscribed_trading_item.exceptions import (
    RequestNotPermitted,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode

# `tis-client`'s `ProblemCode` has no entries for these two.
_UNSUPPORTED_EXCHANGE = "unsupported_exchange"
_UNSUPPORTED_ASSET_TYPE = "unsupported_asset_type"


def refusal_of(code: EodhdCode, error: StoreApiError) -> Exception | None:
    """The exception for a refusal of the request for `code`, or `None` if `error` is no refusal.

    An invalid key (401) and `subscription_forbidden` are not refusals of this code.
    """
    problem = error.problem
    if problem is None:
        return None
    match problem.code:
        case ProblemCode.UNKNOWN_PROVIDER_SYMBOL:
            return UnknownEodhdCode(code.value)
        case _ if problem.code == _UNSUPPORTED_EXCHANGE:
            return UnsupportedEodhdCode(code.value, UnsupportedReason.EXCHANGE)
        case _ if problem.code == _UNSUPPORTED_ASSET_TYPE:
            return UnsupportedEodhdCode(code.value, UnsupportedReason.ASSET_TYPE)
        case ProblemCode.INSUFFICIENT_SCOPE:
            return RequestNotPermitted(error)
        case _:
            return None
