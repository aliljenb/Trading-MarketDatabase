import threading
from datetime import UTC, datetime
from typing import Any

import pytest
from PySide6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot

from market_database.api.desktop.subscribed_trading_items_presenter import (
    SubscribedTradingItemsPresenter,
)
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.application.errors import (
    PersistenceError,
    SyncInProgress,
    TradingItemStoreError,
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


class FakeDeleter:
    def __init__(self, lister: FakeLister, error: Exception | None = None) -> None:
        self._lister = lister
        self.error = error
        self.deleted: list[str] = []

    def execute(self, raw: str) -> None:
        if self.error is not None:
            raise self.error
        self.deleted.append(raw)
        self._lister.codes.remove(raw)


@pytest.fixture
def confirm(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"answer": QMessageBox.StandardButton.Yes, "texts": []}

    def question(parent: Any, title: str, text: str, *args: Any) -> QMessageBox.StandardButton:
        state["texts"].append(text)
        return state["answer"]  # type: ignore[no-any-return]

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return state


def build(
    qtbot: QtBot, *codes: str, error: Exception | None = None
) -> tuple[SubscribedTradingItemsPresenter, SubscribedTradingItemsView, FakeLister, FakeDeleter]:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)
    lister = FakeLister(*codes)
    deleter = FakeDeleter(lister, error)
    return SubscribedTradingItemsPresenter(view, lister, deleter), view, lister, deleter


def test_load_shows_the_list(qtbot: QtBot) -> None:
    presenter, view, _, _ = build(qtbot, "MSFT.US", "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US", "MSFT.US"], timeout=5000)


def test_cancelling_the_confirmation_keeps_the_code(qtbot: QtBot, confirm: dict[str, Any]) -> None:
    confirm["answer"] = QMessageBox.StandardButton.No
    presenter, view, lister, deleter = build(qtbot, "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US"], timeout=5000)
    view.delete_button("AAPL.US").click()
    qtbot.wait(100)
    assert deleter.deleted == []
    assert lister.calls == 1
    assert view.codes() == ["AAPL.US"]


def test_the_confirmation_names_the_code(qtbot: QtBot, confirm: dict[str, Any]) -> None:
    presenter, view, _, _ = build(qtbot, "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US"], timeout=5000)
    view.delete_button("AAPL.US").click()
    qtbot.waitUntil(lambda: view.codes() == [], timeout=5000)
    assert "AAPL.US" in confirm["texts"][0]


def test_confirming_deletes_and_reloads(qtbot: QtBot, confirm: dict[str, Any]) -> None:
    presenter, view, lister, deleter = build(qtbot, "AAPL.US", "MSFT.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US", "MSFT.US"], timeout=5000)
    view.delete_button("AAPL.US").click()
    qtbot.waitUntil(lambda: view.codes() == ["MSFT.US"], timeout=5000)
    assert deleter.deleted == ["AAPL.US"]
    assert lister.calls == 2
    assert "AAPL.US" in view.message()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (SyncInProgress(), "sync is in progress"),
        (TradingItemStoreError("down"), "TradingItemStore"),
        (PersistenceError("disk"), "Market Database"),
        (RuntimeError("bug"), "RuntimeError"),
    ],
)
def test_each_error_is_shown_and_the_list_stays_correct(
    qtbot: QtBot, confirm: dict[str, Any], error: Exception, expected: str
) -> None:
    presenter, view, lister, _ = build(qtbot, "AAPL.US", error=error)
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US"], timeout=5000)
    view.delete_button("AAPL.US").click()
    qtbot.waitUntil(lambda: expected in view.message(), timeout=5000)
    assert "AAPL.US" in view.message()
    qtbot.waitUntil(lambda: lister.calls == 2, timeout=5000)
    assert view.codes() == ["AAPL.US"]


def test_a_failing_load_is_shown(qtbot: QtBot) -> None:
    view = SubscribedTradingItemsView()
    qtbot.addWidget(view)

    class Broken:
        def execute(self) -> list[SubscribedTradingItemDto]:
            raise PersistenceError("disk")

    presenter = SubscribedTradingItemsPresenter(view, Broken(), FakeDeleter(FakeLister()))
    presenter.load()
    qtbot.waitUntil(lambda: "Market Database" in view.message(), timeout=5000)


def test_sync_running_disables_delete(qtbot: QtBot) -> None:
    presenter, view, _, _ = build(qtbot, "AAPL.US")
    presenter.load()
    qtbot.waitUntil(lambda: view.codes() == ["AAPL.US"], timeout=5000)
    presenter.set_sync_running(True)
    assert not view.delete_button("AAPL.US").isEnabled()
    presenter.set_sync_running(False)
    assert view.delete_button("AAPL.US").isEnabled()
