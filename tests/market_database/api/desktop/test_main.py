from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from pytestqt.qtbot import QtBot

from market_database.api.desktop import __main__ as entry
from market_database.application.errors import PersistenceError

ENV = {
    "MARKET_DB_MYSQL_URL": "mysql+pymysql://u:p@localhost/market_test",
    "TIS_BASE_URL": "https://tis.example",
    "TIS_API_KEY": "key",
    "TIS_SUBSCRIPTION": "market-database",
}


@pytest.fixture
def boxes(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "critical",
        staticmethod(lambda parent, title, text, *a: shown.append((title, text))),
    )
    return shown


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in [*ENV, "TIS_SINK_TABLE_PREFIX"]:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_a_missing_setting_returns_1_and_names_the_variable(
    qtbot: QtBot, clean_env: pytest.MonkeyPatch, boxes: list[tuple[str, str]]
) -> None:
    for name, value in ENV.items():
        clean_env.setenv(name, value)
    clean_env.delenv("TIS_API_KEY")
    assert entry.main() == 1
    assert len(boxes) == 1
    assert "TIS_API_KEY" in boxes[0][1]
    assert "key" not in boxes[0][1].replace("TIS_API_KEY", "")


def test_a_database_failure_at_startup_returns_1(
    qtbot: QtBot, clean_env: pytest.MonkeyPatch, boxes: list[tuple[str, str]]
) -> None:
    for name, value in ENV.items():
        clean_env.setenv(name, value)

    def broken(settings: Any) -> Any:
        raise PersistenceError("cannot connect")

    clean_env.setattr(entry, "build_main_window", broken)
    assert entry.main() == 1
    assert "cannot connect" in boxes[0][1]


def test_the_happy_path_shows_the_window_and_runs_the_event_loop(
    qtbot: QtBot, clean_env: pytest.MonkeyPatch, boxes: list[tuple[str, str]]
) -> None:
    for name, value in ENV.items():
        clean_env.setenv(name, value)
    events: list[str] = []

    class StubWindow:
        def show(self) -> None:
            events.append("show")

        def start(self) -> None:
            events.append("start")

    seen: list[Any] = []

    def build(settings: Any) -> StubWindow:
        seen.append(settings)
        return StubWindow()

    clean_env.setattr(entry, "build_main_window", build)
    clean_env.setattr(QApplication, "exec", lambda self=None: 0)
    assert entry.main() == 0
    assert events == ["show", "start"]
    assert seen[0].tis_subscription == "market-database"
    assert boxes == []
