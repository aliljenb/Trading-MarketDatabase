import threading
from datetime import UTC, datetime

import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.sync_status_presenter import SyncStatusPresenter
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.errors import PersistenceError, SyncInProgress
from market_database.application.sync_run.dto import SyncStatusDto

START = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
RUNNING = SyncStatusDto("running", "manual", START, None, None)
DONE = SyncStatusDto("succeeded", "manual", START, START, None)


class FakeStatus:
    def __init__(self, *statuses: SyncStatusDto | None) -> None:
        self._lock = threading.Lock()
        self._statuses = list(statuses)
        self.calls = 0

    def set(self, status: SyncStatusDto | None) -> None:
        with self._lock:
            self._statuses = [status]

    def execute(self) -> SyncStatusDto | None:
        with self._lock:
            self.calls += 1
            return self._statuses.pop(0) if len(self._statuses) > 1 else self._statuses[0]


class FakeStarter:
    def __init__(self, available: bool = True, error: Exception | None = None) -> None:
        self._available = available
        self.error = error
        self.starts = 0

    @property
    def available(self) -> bool:
        return self._available

    def execute(self) -> None:
        self.starts += 1
        if self.error is not None:
            raise self.error


class FakeStopper:
    def __init__(self) -> None:
        self.timeouts: list[float] = []

    def execute(self, timeout: float = 5.0) -> None:
        self.timeouts.append(timeout)


def build(
    qtbot: QtBot,
    status: FakeStatus,
    starter: FakeStarter | None = None,
    interval: int = 20,
) -> tuple[SyncStatusPresenter, SyncStatusView, FakeStarter, FakeStopper, list[bool]]:
    view = SyncStatusView()
    qtbot.addWidget(view)
    starter = starter or FakeStarter()
    stopper = FakeStopper()
    presenter = SyncStatusPresenter(view, status, starter, stopper, refresh_interval_ms=interval)
    changes: list[bool] = []
    presenter.sync_running_changed.connect(changes.append)
    return presenter, view, starter, stopper, changes


def test_start_shows_the_status_once_and_does_not_poll_when_idle(qtbot: QtBot) -> None:
    status = FakeStatus(DONE)
    presenter, view, _, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    qtbot.wait(150)
    assert status.calls == 1
    assert changes == []
    presenter.shutdown()


def test_never_synced_is_shown_and_does_not_poll(qtbot: QtBot) -> None:
    status = FakeStatus(None)
    presenter, view, _, _, _ = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    qtbot.wait(100)
    assert view.state_text() == "Never synced"
    assert status.calls == 1


def test_polls_only_while_running_and_reports_each_change(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    presenter, view, _, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls >= 4, timeout=5000)  # polling while running
    assert changes == [True]
    assert not view.is_sync_now_enabled()

    status.set(DONE)
    qtbot.waitUntil(lambda: changes == [True, False], timeout=5000)
    qtbot.wait(100)
    settled = status.calls
    qtbot.wait(150)
    assert status.calls == settled  # the timer stopped
    assert view.is_sync_now_enabled()
    presenter.shutdown()


def test_sync_now_starts_a_run_and_refreshes(qtbot: QtBot) -> None:
    status = FakeStatus(None, RUNNING)
    presenter, view, starter, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: changes == [True], timeout=5000)
    assert starter.starts == 1
    assert view.state_text() == "Running"
    presenter.shutdown()


def test_sync_in_progress_is_explained_and_the_status_refreshed(qtbot: QtBot) -> None:
    status = FakeStatus(None, RUNNING)
    presenter, view, _, _, changes = build(qtbot, status, FakeStarter(error=SyncInProgress()))
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: "already in progress" in view.message(), timeout=5000)
    qtbot.waitUntil(lambda: changes == [True], timeout=5000)
    presenter.shutdown()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (PersistenceError(RuntimeError("db down")), "Could not start sync: PersistenceError"),
        (RuntimeError("bug"), "Could not start sync: RuntimeError"),
    ],
)
def test_other_start_errors_show_the_type_name(
    qtbot: QtBot, error: Exception, expected: str
) -> None:
    status = FakeStatus(None)
    presenter, view, _, _, _ = build(qtbot, status, FakeStarter(error=error))
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: view.message() == expected, timeout=5000)


def test_a_start_error_never_shows_the_exceptions_text(qtbot: QtBot) -> None:
    status = FakeStatus(None)
    error = RuntimeError("mysql+pymysql://user:sk-secret@host/db")
    presenter, view, _, _, _ = build(qtbot, status, FakeStarter(error=error))
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: "Could not start sync" in view.message(), timeout=5000)
    assert "sk-secret" not in view.message()


def test_an_unavailable_trigger_disables_the_button(qtbot: QtBot) -> None:
    presenter, view, _, _, _ = build(qtbot, FakeStatus(None), FakeStarter(available=False))
    presenter.start()
    assert not view.is_sync_now_enabled()
    assert view.sync_now_tooltip() == "Sync not configured"


def test_shutdown_stops_the_timer_and_calls_stop_manual_sync(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    presenter, _, _, stopper, _ = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls >= 2, timeout=5000)
    presenter.shutdown()
    qtbot.wait(50)
    settled = status.calls
    qtbot.wait(150)
    assert status.calls == settled
    assert stopper.timeouts == [5.0]


def test_a_failing_status_read_is_shown_and_does_not_block_the_next_refresh(
    qtbot: QtBot,
) -> None:
    class Flaky:
        def __init__(self) -> None:
            self.calls = 0

        def execute(self) -> SyncStatusDto | None:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("down")
            return DONE

    view = SyncStatusView()
    qtbot.addWidget(view)
    flaky = Flaky()
    presenter = SyncStatusPresenter(view, flaky, FakeStarter(), FakeStopper())
    presenter.start()
    qtbot.waitUntil(lambda: "RuntimeError" in view.message(), timeout=5000)
    presenter.refresh()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    assert pytest is not None
