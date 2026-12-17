from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter
from pytestqt.qtbot import QtBot

from market_database.api.desktop.window_layout import WindowLayout


@pytest.fixture
def preferences(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "layout.ini"), QSettings.Format.IniFormat)


def make(qtbot: QtBot) -> tuple[QMainWindow, QSplitter]:
    window, panels = QMainWindow(), QSplitter()
    panels.addWidget(QLabel("a"))
    panels.addWidget(QLabel("b"))
    window.setCentralWidget(panels)
    window.resize(700, 400)
    panels.setSizes([200, 500])
    qtbot.addWidget(window)
    return window, panels


def test_a_saved_layout_is_restored(qtbot: QtBot, preferences: QSettings) -> None:
    window, panels = make(qtbot)
    window.show()
    window.resize(780, 500)
    panels.setSizes([500, 275])
    saved = panels.sizes()
    WindowLayout(preferences).save(window, panels)

    other, other_panels = make(qtbot)
    WindowLayout(preferences).restore(other, other_panels)
    other.show()
    assert (other.width(), other.height()) == (780, 500)
    assert other_panels.sizes() == saved


@pytest.mark.parametrize("junk", [None, "not a layout"])
def test_without_a_usable_saved_layout_the_window_keeps_its_own(
    qtbot: QtBot, preferences: QSettings, junk: str | None
) -> None:
    if junk is not None:
        preferences.setValue("window/geometry", junk)
        preferences.setValue("window/panels", junk)
    window, panels = make(qtbot)
    WindowLayout(preferences).restore(window, panels)
    window.show()
    assert (window.width(), window.height()) == (700, 400)
