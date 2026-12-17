import pytest
from tis_client.application.ports.store_api_errors import (
    AuthError,
    CallContext,
    NotFound,
    StoreApiError,
    StoreError,
    TransientError,
)
from tis_client.contract.messages import Problem

from market_database.domain.subscribed_trading_item.exceptions import (
    RequestNotPermitted,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode
from market_database.infrastructure.tis.request_refusals import refusal_of

AAPL = EodhdCode("AAPL.US")


def failure(kind: type[StoreApiError], status: int, code: str | None) -> StoreApiError:
    problem = (
        None
        if code is None
        else Problem(type="about:blank", title="Refused", status=status, code=code)
    )
    return kind(
        context=CallContext(method="POST", path="/v1/trading-items", status=status, problem=problem)
    )


def test_an_unknown_symbol() -> None:
    refusal = refusal_of(AAPL, failure(StoreError, 422, "unknown_provider_symbol"))
    assert isinstance(refusal, UnknownEodhdCode)
    assert refusal.code == "AAPL.US"


@pytest.mark.parametrize(
    ("problem_code", "reason"),
    [
        ("unsupported_exchange", UnsupportedReason.EXCHANGE),
        ("unsupported_asset_type", UnsupportedReason.ASSET_TYPE),
    ],
)
def test_an_unsupported_code(problem_code: str, reason: UnsupportedReason) -> None:
    refusal = refusal_of(AAPL, failure(StoreError, 422, problem_code))
    assert isinstance(refusal, UnsupportedEodhdCode)
    assert (refusal.code, refusal.reason) == ("AAPL.US", reason)


def test_a_missing_scope() -> None:
    error = failure(AuthError, 403, "insufficient_scope")
    refusal = refusal_of(AAPL, error)
    assert isinstance(refusal, RequestNotPermitted)
    assert refusal.cause is error


@pytest.mark.parametrize(
    "error",
    [
        failure(AuthError, 401, "unauthenticated"),
        failure(AuthError, 403, "subscription_forbidden"),
        failure(StoreError, 422, "validation_error"),
        failure(StoreError, 500, None),
        failure(NotFound, 404, "subscription_not_found"),
        TransientError("ReadTimeout"),
    ],
)
def test_anything_else_is_not_a_refusal(error: StoreApiError) -> None:
    assert refusal_of(AAPL, error) is None
