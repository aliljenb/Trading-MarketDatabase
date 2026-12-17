from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QPushButton
from pytestqt.qtbot import QtBot
from tis_client.sinks.memory import MemorySink
from tis_client.testing import FakeStore

from market_database.api.desktop import composition
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.composition import build_main_window
from market_database.api.desktop.main_window import MainWindow
from market_database.application.sync_run.commands import RunSyncRun
from market_database.application.sync_run.manual_sync_trigger import ManualSyncTrigger
from market_database.application.sync_run.sync_status_reader import RecordedSyncStatusReader
from market_database.domain.sync_run.value_objects import SyncRunTrigger
from market_database.infrastructure.repositories.mysql_sync_run_repository import (
    MySqlSyncRunRepository,
)
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sync_lock_probe import TisSyncLockProbe
from tests.market_database.store_fixtures import make_store

SETTINGS = Settings(
    mysql_url="mysql+pymysql://u:p@192.0.2.1:1/market_test",
    tis_base_url="https://tis.example",
    tis_api_key="key",
    tis_subscription="market-database",
)


class Recorder:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.store: FakeStore = make_store([])

    def connections(self, url: str) -> Any:
        self.events.append(f"connections:{url}")
        return "factory"

    def schema(self, factory: Any) -> None:
        self.events.append(f"schema:{factory}")

    def store_client(self, settings: Settings) -> FakeStore:
        self.events.append("store_client")
        return self.store

    def preferences(self) -> QSettings:
        # Under the test's own home folder, never the user's real preferences.
        return QSettings(str(Path.home() / "layout.ini"), QSettings.Format.IniFormat)

    def sink(self, settings: Settings) -> MemorySink:
        self.events.append("sink")
        return MemorySink()


def build(recorder: Recorder) -> MainWindow:
    return build_main_window(
        SETTINGS,
        connections=recorder.connections,
        store_client=recorder.store_client,
        sink=recorder.sink,
        schema=recorder.schema,
        preferences=recorder.preferences,
    )


def test_returns_a_window_without_touching_the_database_or_the_store(qtbot: QtBot) -> None:
    recorder = Recorder()
    window = build(recorder)
    qtbot.addWidget(window)
    assert isinstance(window, MainWindow)
    assert recorder.events == [
        f"connections:{SETTINGS.mysql_url}",
        "schema:factory",
        "store_client",
        "sink",
    ]
    assert recorder.store.calls == []  # nothing is sent to the store while building


def test_the_sync_panel_is_backed_by_the_recorded_reader_and_the_manual_trigger(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, tuple[Any, ...]] = {}

    class SpyReader(RecordedSyncStatusReader):
        def __init__(self, *args: Any) -> None:
            seen["reader"] = args
            super().__init__(*args)

    class SpyTrigger(ManualSyncTrigger):
        def __init__(self, *args: Any) -> None:
            seen["trigger"] = args
            super().__init__(*args)

    monkeypatch.setattr(composition, "RecordedSyncStatusReader", SpyReader)
    monkeypatch.setattr(composition, "ManualSyncTrigger", SpyTrigger)
    window = build(Recorder())
    qtbot.addWidget(window)
    repository, probe = seen["reader"]
    assert isinstance(repository, MySqlSyncRunRepository)
    assert isinstance(probe, TisSyncLockProbe)
    run_sync_run, trigger_repository = seen["trigger"]
    assert isinstance(run_sync_run, RunSyncRun)
    assert isinstance(trigger_repository, MySqlSyncRunRepository)


def test_the_manual_trigger_runs_manual_syncs_with_the_shared_store_and_sink(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[tuple[Any, ...]] = []

    class SpySynchronizer:
        def __init__(self, *args: Any) -> None:
            built.append(args)

    monkeypatch.setattr(composition, "TisStoreSynchronizer", SpySynchronizer)
    recorder = Recorder()
    window = build(recorder)
    qtbot.addWidget(window)
    [(store, sink, subscription, trigger, api_key)] = built
    assert store is recorder.store
    assert isinstance(sink, MemorySink)
    assert subscription == SETTINGS.tis_subscription
    assert trigger is SyncRunTrigger.MANUAL
    assert api_key == SETTINGS.tis_api_key
    assert recorder.events.count("store_client") == 1  # one client, shared with the gateway
    assert recorder.events.count("sink") == 1


def test_sync_now_is_enabled_because_the_trigger_is_available(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = build(Recorder())
    qtbot.addWidget(window)
    monkeypatch.setattr(window._list_presenter, "load", lambda: None)  # no database here
    monkeypatch.setattr(window._sync_presenter, "refresh", lambda: None)
    window.start()
    button = next(b for b in window.findChildren(QPushButton) if b.text() == "Sync now")
    assert button.isEnabled()
    assert button.toolTip() != "Sync not configured"


def test_the_add_button_works_when_only_the_window_is_kept(qtbot: QtBot) -> None:
    window = build(Recorder())
    qtbot.addWidget(window)
    view = window.findChild(AddTradingItemView)
    assert view is not None
    view.set_input("aapl")  # malformed, so it is answered without a database
    view.click_add()
    qtbot.waitUntil(lambda: "not a valid code" in view.message(), timeout=5000)


def test_the_layout_is_remembered_by_the_next_window(qtbot: QtBot) -> None:
    first = build(Recorder())
    qtbot.addWidget(first)
    first.show()
    first.resize(780, 700)  # fits the test screen: Qt restores no window wider than the screen
    first.set_panel_widths([350, 425])
    widths = first.panel_widths()
    first.close()
    second = build(Recorder())
    qtbot.addWidget(second)
    second.show()
    assert (second.width(), second.height()) == (780, 700)
    assert second.panel_widths() == widths
