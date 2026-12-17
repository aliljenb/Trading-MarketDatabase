import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.application.errors import (
    MalformedEodhdCode,
    PersistenceError,
    TradingItemStoreError,
    UnknownEodhdCode,
)
from market_database.application.subscribed_trading_item.dto import AddResultDto


class FakeAdder:
    def __init__(self, result: AddResultDto | Exception) -> None:
        self._result = result
        self.calls: list[str] = []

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
    presenter, view, adder = build(qtbot, AddResultDto("AAPL.US", already_present=False))
    view.set_input("aapl.us")
    with qtbot.waitSignal(presenter.items_changed, timeout=5000):
        view.click_add()
    assert adder.calls == ["aapl.us"]
    assert view.message() == "Added AAPL.US."
    assert not view.is_busy()


def test_an_already_present_code_changes_nothing(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("AAPL.US", already_present=True))
    view.set_input("AAPL.US")
    with qtbot.assertNotEmitted(presenter.items_changed, wait=200):
        view.click_add()
        qtbot.waitUntil(lambda: "already" in view.message(), timeout=5000)
    assert "AAPL.US" in view.message()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (MalformedEodhdCode("aapl"), "not a valid code"),
        (UnknownEodhdCode("AAPL.US"), "not known"),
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


def test_the_view_is_busy_while_the_call_runs(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, AddResultDto("AAPL.US", already_present=False))
    view.set_input("AAPL.US")
    view.click_add()
    assert view.is_busy()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert presenter is not None
