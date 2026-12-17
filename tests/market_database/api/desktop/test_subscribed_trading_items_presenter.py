import threading
from datetime import UTC, datetime

from pytestqt.qtbot import QtBot

from market_database.api.desktop.subscribed_trading_items_presenter import (
    SubscribedTradingItemsPresenter,
)
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.application.errors import (
    PersistenceError,
)
from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto

NOW = datetime(2026, 12, 17, tzinfo=UTC)


class FakeLister:
    def __init__(self, *codes: str) -> None:
        self._lock = threading.Lock()
        self.codes = list(codes)
        self.calls = 0

    def execute(self) -> list[SubscribedTradingItemDto]:
        with self._lock:
            self.calls += 1
            return [SubscribedTradingItemDto(c, "itm_1", NOW) for c in sorted(self.codes)]


def build(
    qtbot: QtBot, *codes: str
) -> tuple[SubscribedTradingItemsPresenter, SubscribedTradingItemsView, FakeLister]:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    lister = FakeLister(*codes)
    return SubscribedTradingItemsPresenter(view, lister), view, lister


def test_load_shows_the_list(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, "MSFT.US", "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US", "MSFT.US"], timeout=5000)


def test_a_row_delete_button_emits_delete_requested_and_deletes_nothing(qtbot: QtBot) -> None:
    presenter, view, lister = build(qtbot, "AAPL.US", "MSFT.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US", "MSFT.US"], timeout=5000)
    with qtbot.waitSignal(presenter.delete_requested, timeout=5000) as signal:
        view.delete_button("MSFT.US").click()
    assert signal.args == ["MSFT.US"]
    qtbot.wait(100)
    assert lister.calls == 1 and view.codes() == ["AAPL.US", "MSFT.US"]
    assert view.message() == ""


def test_a_load_failure_is_cleared_by_the_next_successful_load(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    state = {"fail": True}

    class Flaky:
        def execute(self) -> list[SubscribedTradingItemDto]:
            if state["fail"]:
                raise PersistenceError("disk")
            return []

    presenter = SubscribedTradingItemsPresenter(view, Flaky())
    presenter.load()
    qtbot.waitUntil(lambda: "Market Database" in view.message(), timeout=5000)
    state["fail"] = False
    presenter.load()
    qtbot.waitUntil(lambda: view.message() == "", timeout=5000)


def test_a_failing_load_is_shown(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)

    class Broken:
        def execute(self) -> list[SubscribedTradingItemDto]:
            raise PersistenceError("disk")

    presenter = SubscribedTradingItemsPresenter(view, Broken())
    presenter.load()
    qtbot.waitUntil(lambda: "Market Database" in view.message(), timeout=5000)


def test_sync_running_disables_delete(qtbot: QtBot) -> None:
    presenter, view, _ = build(qtbot, "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US"], timeout=5000)
    presenter.set_sync_running(True)
    assert not view.delete_button("AAPL.US").isEnabled()
    presenter.set_sync_running(False)
    assert view.delete_button("AAPL.US").isEnabled()
