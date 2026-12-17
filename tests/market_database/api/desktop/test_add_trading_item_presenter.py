import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.application.errors import (
    LookupFailed,
    MalformedEodhdCode,
    PersistenceError,
    RequestNotPermitted,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.application.subscribed_trading_item.dto import AddResultDto


class FakeAdder:
    def __init__(self, result: AddResultDto | Exception) -> None:
        self._result = result
        self.calls: list[str] = []

    def validate(self, raw: str) -> None:
        if isinstance(self._result, MalformedEodhdCode):
            raise self._result

    def execute(self, raw: str) -> AddResultDto:
        self.calls.append(raw)
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def build(
    qtbot: QtBot, result: AddResultDto | Exception
) -> tuple[AddTradingItemPresenter, AddTradingItemView, FakeAdder]:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    adder = FakeAdder(result)
    return AddTradingItemPresenter(view, adder), view, adder


def test_a_new_code_is_added_and_the_list_is_told(qtbot: QtBot) -> None:
    presenter, view, adder = build(qtbot, AddResultDto("AAPL.US", "added"))
    view.set_input("aapl.us")
    with qtbot.waitSignal(presenter.items_changed, timeout=5000):
        view.click_add()
    assert adder.calls == ["aapl.us"]
    assert view.message() == "Added AAPL.US."
    assert not view.is_busy()


def test_an_already_present_code_changes_nothing(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("AAPL.US", "already_present"))
    view.set_input("AAPL.US")
    with qtbot.assertNotEmitted(presenter.items_changed, wait=200):
        view.click_add()
        qtbot.waitUntil(lambda: "already" in view.message(), timeout=5000)
    assert "AAPL.US" in view.message()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (MalformedEodhdCode("aapl"), "not a valid code"),
        (UnknownEodhdCode("AAPL.US"), "not in the TradingItemStore's Symbols"),
        (
            UnsupportedEodhdCode("AAPL.US", UnsupportedReason.EXCHANGE),
            "doesn't support its exchange",
        ),
        (
            UnsupportedEodhdCode("AAPL.US", UnsupportedReason.ASSET_TYPE),
            "doesn't support its asset type",
        ),
        (RequestNotPermitted("403"), "needs the scope trading_items:request"),
        (RequestNotPermitted("403"), "may not request trading items"),
        (TradingItemStoreError("down"), "TradingItemStore"),
        (PersistenceError("disk"), "Market Database"),
        (RuntimeError("bug"), "RuntimeError"),
    ],
)
def test_each_failure_is_shown_with_the_code_and_adds_nothing(
    qtbot: QtBot, error: Exception, expected: str
) -> None:
    presenter, view, _ = build(qtbot, error)
    view.set_input(" aapl.us ")
    with qtbot.assertNotEmitted(presenter.items_changed, wait=200):
        view.click_add()
        qtbot.waitUntil(lambda: expected in view.message(), timeout=5000)
    assert "AAPL.US" in view.message().upper()
    assert not view.is_busy()


def test_a_requested_code_is_stored_and_the_list_is_told(qtbot: QtBot) -> None:
    presenter, view, adder = build(qtbot, AddResultDto("NVDA.US", "requested"))
    view.set_input("nvda.us")
    with qtbot.waitSignal(presenter.items_changed, timeout=5000):
        view.click_add()
    assert adder.calls == ["nvda.us"]
    assert view.message() == "Requested NVDA.US. Its price data arrives with a later sync."
    assert not view.is_busy()


def test_the_input_is_cleared_after_a_request(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("NVDA.US", "requested"))
    view.set_input("nvda.us")
    with qtbot.waitSignal(presenter.items_changed, timeout=5000):
        view.click_add()
    with qtbot.assertNotEmitted(view.add_requested):
        view.click_add()  # blank again, so nothing is submitted


def test_a_refusal_adds_nothing_and_the_list_is_not_told(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, UnknownEodhdCode("ZZZ.US"))
    view.set_input("zzz.us")
    with qtbot.assertNotEmitted(presenter.items_changed, wait=200):
        view.click_add()
        qtbot.waitUntil(lambda: "Symbols" in view.message(), timeout=5000)
    assert view.message() == "ZZZ.US is not in the TradingItemStore's Symbols."


def test_a_missing_scope_is_not_shown_as_a_plain_store_failure(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, RequestNotPermitted("403"))
    view.set_input("nvda.us")
    view.click_add()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert "call failed" not in view.message()
    assert presenter is not None


def test_the_busy_bar_is_shown_while_the_call_runs_and_hidden_afterwards(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("AAPL.US", "added"))
    view.set_input("AAPL.US")
    view.click_add()
    assert view.is_busy_bar_visible()
    qtbot.waitUntil(lambda: not view.is_busy_bar_visible(), timeout=5000)
    assert presenter is not None


def test_the_view_is_busy_while_the_call_runs(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("AAPL.US", "added"))
    view.set_input("AAPL.US")
    view.click_add()
    assert view.is_busy()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert presenter is not None


def test_a_failed_lookup_says_the_code_could_not_be_checked(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, LookupFailed("down"))
    view.set_input("aapl.us")
    with qtbot.assertNotEmitted(presenter.items_changed, wait=200):
        view.click_add()
        qtbot.waitUntil(lambda: "could not be checked" in view.message(), timeout=5000)
    assert view.message() == (
        "AAPL.US could not be checked: the TradingItemStore call failed. "
        "Nothing was changed. Try again."
    )
    assert not view.is_busy()


def test_another_store_failure_keeps_the_could_not_add_text(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, TradingItemStoreError("down"))
    view.set_input("aapl.us")
    view.click_add()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert view.message() == "Could not add AAPL.US: the TradingItemStore call failed. Try again."
    assert "could not be checked" not in view.message()
    assert presenter is not None
