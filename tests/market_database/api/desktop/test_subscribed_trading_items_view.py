from datetime import UTC, datetime

from pytestqt.qtbot import QtBot

from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def items(*codes: str) -> list[SubscribedTradingItemDto]:
    return [SubscribedTradingItemDto(c, f"itm_{n}", NOW) for n, c in enumerate(codes)]


def test_shows_the_empty_state_when_there_are_no_codes(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    assert view.is_empty_state_shown()
    assert view.codes() == []


def test_shows_the_codes_in_the_given_order(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.set_items(items("AAPL.US", "MSFT.US", "VOLV-B.ST"))
    assert view.codes() == ["AAPL.US", "MSFT.US", "VOLV-B.ST"]
    assert not view.is_empty_state_shown()


def test_going_back_to_no_codes_shows_the_empty_state_again(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.set_items(items("AAPL.US"))
    view.set_items([])
    assert view.is_empty_state_shown()


def test_clicking_delete_emits_the_code(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.set_items(items("AAPL.US", "MSFT.US"))
    with qtbot.waitSignal(view.delete_requested) as signal:
        view.delete_button("MSFT.US").click()
    assert signal.args == ["MSFT.US"]


def test_delete_is_disabled_while_a_sync_runs(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.set_items(items("AAPL.US"))
    assert view.delete_button("AAPL.US").isEnabled()
    view.set_sync_running(True)
    assert not view.delete_button("AAPL.US").isEnabled()
    with qtbot.assertNotEmitted(view.delete_requested):
        view.delete_button("AAPL.US").click()
    view.set_sync_running(False)
    assert view.delete_button("AAPL.US").isEnabled()


def test_a_list_loaded_during_a_sync_starts_disabled(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.set_sync_running(True)
    view.set_items(items("AAPL.US"))
    assert not view.delete_button("AAPL.US").isEnabled()


def test_a_message_can_be_shown_and_cleared(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    view.show_message("Something failed")
    assert view.message() == "Something failed"
    view.show_message("")
    assert view.message() == ""
