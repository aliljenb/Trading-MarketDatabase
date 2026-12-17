"""Adapter: the `TradingItemStoreGateway` port over `tis-client`'s `StoreApi`."""

from collections.abc import Sequence

from pydantic import ValidationError
from tis_client.application.ports.store_api import StoreApi
from tis_client.application.ports.store_api_errors import StoreApiError

from market_database.domain.subscribed_trading_item.exceptions import (
    LookupFailed,
    MalformedTradingItemId,
    TradingItemStoreError,
)
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import (
    Resolution,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.tis.request_refusals import refusal_of

_Failure = (StoreApiError, ValidationError)


class TisTradingItemStoreGateway:
    """Translates gateway calls to `StoreApi` calls on one named subscription."""

    def __init__(self, api: StoreApi, subscription: str) -> None:
        self._api = api
        self._subscription = subscription

    def resolve(self, codes: Sequence[EodhdCode]) -> Resolution:
        if not codes:
            return Resolution(resolved={}, unknown=frozenset())
        try:
            response = self._api.resolve_trading_items(codes=[c.value for c in codes])
            return Resolution(
                resolved={
                    EodhdCode(code): TradingItemId(item_id)
                    for code, item_id in response.resolved.items()
                },
                unknown=frozenset(EodhdCode(code) for code in response.unknown),
            )
        except (*_Failure, MalformedTradingItemId) as error:
            raise LookupFailed(error) from error

    def request(self, code: EodhdCode) -> TradingItemId:
        try:
            result = self._api.request_trading_item(code.value, subscribe=[self._subscription])
            return TradingItemId(result.trading_item.trading_item_id)
        except StoreApiError as error:
            refusal = refusal_of(code, error)
            if refusal is not None:
                raise refusal from error
            raise TradingItemStoreError(error) from error
        except (ValidationError, MalformedTradingItemId) as error:
            raise TradingItemStoreError(error) from error

    def subscribe(self, ids: Sequence[TradingItemId]) -> None:
        if not ids:
            return
        try:
            self._api.add_to_subscription(self._subscription, [i.value for i in ids])
        except _Failure as error:
            raise TradingItemStoreError(error) from error

    def unsubscribe(self, ids: Sequence[TradingItemId]) -> None:
        if not ids:
            return
        try:
            self._api.remove_from_subscription(self._subscription, [i.value for i in ids])
        except _Failure as error:
            raise TradingItemStoreError(error) from error
