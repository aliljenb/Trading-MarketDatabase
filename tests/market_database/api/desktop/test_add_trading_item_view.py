import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.add_trading_item_view import AddTradingItemView


@pytest.mark.parametrize("text", ["", "   ", "\t"])
def test_blank_input_emits_nothing_and_shows_a_message(qtbot: QtBot, text: str) -> None:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    view.set_input(text)
    with qtbot.assertNotEmitted(view.add_requested):
        view.click_add()
    assert "Enter a code" in view.message()


def test_valid_input_emits_the_raw_text(qtbot: QtBot) -> None:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    view.set_input(" aapl.us ")
    with qtbot.waitSignal(view.add_requested) as signal:
        view.click_add()
    assert signal.args == [" aapl.us "]


def test_busy_disables_the_button(qtbot: QtBot) -> None:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    view.set_busy(True)
    assert view.is_busy()
    view.set_busy(False)
    assert not view.is_busy()


def test_clear_input_and_message(qtbot: QtBot) -> None:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    view.set_input("AAPL.US")
    view.clear_input()
    with qtbot.assertNotEmitted(view.add_requested):
        view.click_add()
    view.show_message("Added AAPL.US.")
    assert view.message() == "Added AAPL.US."


def test_the_busy_bar_is_hidden_until_busy_and_has_no_percentage(qtbot: QtBot) -> None:
    view = AddTradingItemView()
    qtbot.addWidget(view)
    assert not view.is_busy_bar_visible()
    view.set_busy(True)
    assert view.is_busy_bar_visible()
    assert view.busy_bar_range() == (0, 0)
    view.set_busy(False)
    assert not view.is_busy_bar_visible()
