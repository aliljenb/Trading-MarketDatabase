from typing import Any

import pytest
from PySide6.QtWidgets import QPushButton
from pytestqt.qtbot import QtBot
from tis_client.sinks.memory import MemorySink
from tis_client.testing import FakeStore

from market_database.api.desktop import composition
from market_database.api.desktop.composition import build_main_window
from market_database.api.desktop.main_window import MainWindow
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.sync_run.unavailable import (
    UnavailableSyncStatusReader,
    UnavailableSyncTrigger,
)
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


def test_uses_the_unavailable_sync_adapters(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    built: list[str] = []

    class SpyReader(UnavailableSyncStatusReader):
        def __init__(self) -> None:
            built.append("reader")

    class SpyTrigger(UnavailableSyncTrigger):
        def __init__(self) -> None:
            built.append("trigger")

    monkeypatch.setattr(composition, "UnavailableSyncStatusReader", SpyReader)
    monkeypatch.setattr(composition, "UnavailableSyncTrigger", SpyTrigger)
    window = build(Recorder())
    qtbot.addWidget(window)
    assert sorted(built) == ["reader", "trigger"]


def test_sync_now_is_disabled_with_a_tooltip_because_the_trigger_is_unavailable(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = build(Recorder())
    qtbot.addWidget(window)
    monkeypatch.setattr(window._list_presenter, "load", lambda: None)  # no database here
    window.start()
    button = next(b for b in window.findChildren(QPushButton) if b.text() == "Sync now")
    assert not button.isEnabled()
    assert button.toolTip() == "Sync not configured"
