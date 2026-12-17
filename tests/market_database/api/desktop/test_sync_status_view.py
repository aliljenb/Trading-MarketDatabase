import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.sync_run.dto import SyncStatusDto

START = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
END = START + timedelta(minutes=3)


@pytest.fixture
def stockholm(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TZ", "Europe/Stockholm")  # UTC+1 in December
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def make(qtbot: QtBot) -> SyncStatusView:
    view = SyncStatusView()
    qtbot.addWidget(view)
    return view


def test_never_synced(qtbot: QtBot) -> None:
    view = make(qtbot)
    view.set_status(None)
    assert view.state_text() == "Never synced"
    assert view.started_text() == "" and view.error_text() == ""
    assert view.is_sync_now_enabled()


def test_a_running_run_disables_the_button(qtbot: QtBot, stockholm: None) -> None:
    view = make(qtbot)
    view.set_status(SyncStatusDto("running", "manual", START, None, None))
    assert view.state_text() == "Running"
    assert view.trigger_text() == "Manual"
    assert view.finished_text() == ""
    assert not view.is_sync_now_enabled()


def test_a_succeeded_run(qtbot: QtBot, stockholm: None) -> None:
    view = make(qtbot)
    view.set_status(SyncStatusDto("succeeded", "cron", START, END, None))
    assert view.state_text() == "Succeeded"
    assert view.trigger_text() == "Scheduled (cron)"
    assert view.error_text() == ""
    assert view.is_sync_now_enabled()


def test_a_failed_run_shows_its_error(qtbot: QtBot, stockholm: None) -> None:
    view = make(qtbot)
    view.set_status(SyncStatusDto("failed", "cron", START, END, "Interrupted"))
    assert view.state_text() == "Failed"
    assert view.error_text() == "Interrupted"


def test_utc_times_are_shown_in_local_time(qtbot: QtBot, stockholm: None) -> None:
    view = make(qtbot)
    view.set_status(SyncStatusDto("succeeded", "manual", START, END, None))
    assert view.started_text() == "2026-12-17 11:00:00"
    assert view.finished_text() == "2026-12-17 11:03:00"


def test_an_unavailable_trigger_disables_the_button_with_a_tooltip(qtbot: QtBot) -> None:
    view = make(qtbot)
    view.set_sync_available(False)
    assert not view.is_sync_now_enabled()
    assert view.sync_now_tooltip() == "Sync not configured"
    view.set_sync_available(True)
    assert view.is_sync_now_enabled()
    assert view.sync_now_tooltip() == ""


def test_clicking_sync_now_emits_the_request(qtbot: QtBot) -> None:
    view = make(qtbot)
    with qtbot.waitSignal(view.sync_now_requested):
        view.click_sync_now()


def test_a_disabled_button_emits_nothing(qtbot: QtBot) -> None:
    view = make(qtbot)
    view.set_sync_available(False)
    with qtbot.assertNotEmitted(view.sync_now_requested):
        view.click_sync_now()


def test_the_busy_bar_and_elapsed_time_are_hidden_at_first(qtbot: QtBot) -> None:
    view = SyncStatusView()
    qtbot.addWidget(view)
    assert not view.is_busy_bar_visible()
    assert view.elapsed_text() == ""


def test_show_elapsed_shows_the_bar_and_the_text(qtbot: QtBot) -> None:
    view = SyncStatusView()
    qtbot.addWidget(view)
    view.show_elapsed("Elapsed 1:23")
    assert view.is_busy_bar_visible()
    assert view.elapsed_text() == "Elapsed 1:23"


def test_show_elapsed_none_hides_both_again(qtbot: QtBot) -> None:
    view = SyncStatusView()
    qtbot.addWidget(view)
    view.show_elapsed("Elapsed 0:05")
    view.show_elapsed(None)
    assert not view.is_busy_bar_visible()
    assert view.elapsed_text() == ""


def test_the_error_row_is_shown_only_when_there_is_an_error(qtbot: QtBot) -> None:
    view = make(qtbot)
    assert not view.is_error_row_shown()
    view.set_status(SyncStatusDto("failed", "cron", START, END, "Store unreachable"))
    assert view.is_error_row_shown()
    assert view.error_text() == "Store unreachable"
    view.set_status(SyncStatusDto("succeeded", "cron", START, END, None))
    assert not view.is_error_row_shown()
    view.set_status(SyncStatusDto("failed", "cron", START, END, "Store unreachable"))
    view.set_status(None)  # never synced
    assert not view.is_error_row_shown()
