import threading
from datetime import UTC, datetime, timedelta

import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.sync_status_presenter import SyncStatusPresenter
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.errors import PersistenceError, SyncInProgress
from market_database.application.sync_run.dto import SyncStatusDto

START = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
RUNNING = SyncStatusDto("running", "manual", START, None, None)
DONE = SyncStatusDto("succeeded", "manual", START, START, None)
CRON = SyncStatusDto("running", "cron", START, None, None)
SLOW = 600_000  # a refresh interval so long that only explicit refreshes happen


class FakeClock:
    def __init__(self, seconds: int = 0) -> None:
        self.now_value = START + timedelta(seconds=seconds)

    def advance(self, seconds: int) -> None:
        self.now_value += timedelta(seconds=seconds)

    def __call__(self) -> datetime:
        return self.now_value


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
    clock: FakeClock | None = None,
    elapsed_interval: int = 20,
) -> tuple[SyncStatusPresenter, SyncStatusView, FakeStarter, FakeStopper, list[bool]]:
    view = SyncStatusView()
    qtbot.addWidget(view)
    starter = starter or FakeStarter()
    stopper = FakeStopper()
    presenter = SyncStatusPresenter(
        view,
        status,
        starter,
        stopper,
        refresh_interval_ms=interval,
        clock=clock or FakeClock(),
        elapsed_interval_ms=elapsed_interval,
    )
    changes: list[bool] = []
    presenter.sync_running_changed.connect(changes.append)
    return presenter, view, starter, stopper, changes


def test_start_shows_the_status_and_keeps_refreshing_while_idle(qtbot: QtBot) -> None:
    status = FakeStatus(DONE)
    presenter, view, _, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    qtbot.waitUntil(lambda: status.calls >= 4, timeout=5000)  # the refresh timer runs when idle
    assert changes == []
    assert not view.is_busy_bar_visible()
    presenter.shutdown()


def test_never_synced_is_shown_and_refreshing_goes_on(qtbot: QtBot) -> None:
    status = FakeStatus(None)
    presenter, view, _, _, _ = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls >= 3, timeout=5000)
    assert view.state_text() == "Never synced"
    assert not view.is_busy_bar_visible()
    presenter.shutdown()


def test_reports_each_change_and_disables_sync_now_only_while_running(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    presenter, view, _, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls >= 4, timeout=5000)
    assert changes == [True]
    assert not view.is_sync_now_enabled()

    status.set(DONE)
    qtbot.waitUntil(lambda: changes == [True, False], timeout=5000)
    assert view.is_sync_now_enabled()
    presenter.shutdown()


def test_a_cron_run_that_starts_while_the_app_is_idle_is_noticed(qtbot: QtBot) -> None:
    status = FakeStatus(DONE)
    presenter, view, _, _, changes = build(qtbot, status)
    presenter.start()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    status.set(CRON)  # started by cron, not by this app
    qtbot.waitUntil(lambda: changes == [True], timeout=5000)
    assert view.state_text() == "Running"
    assert view.trigger_text() == "Scheduled (cron)"
    assert view.is_busy_bar_visible()
    assert not view.is_sync_now_enabled()
    presenter.shutdown()


@pytest.mark.parametrize("running", [RUNNING, CRON], ids=["manual", "cron"])
def test_a_running_run_shows_the_busy_bar_and_the_elapsed_time(
    qtbot: QtBot, running: SyncStatusDto
) -> None:
    clock = FakeClock(seconds=5)
    presenter, view, _, _, _ = build(qtbot, FakeStatus(running), clock=clock)
    presenter.start()
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 0:05", timeout=5000)
    assert view.is_busy_bar_visible()
    clock.advance(60)
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 1:05", timeout=5000)
    presenter.shutdown()


def test_the_busy_bar_and_the_elapsed_time_go_away_when_the_run_ends(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    presenter, view, _, _, changes = build(qtbot, status, clock=FakeClock(seconds=5))
    presenter.start()
    qtbot.waitUntil(lambda: view.is_busy_bar_visible(), timeout=5000)
    status.set(DONE)
    qtbot.waitUntil(lambda: changes == [True, False], timeout=5000)
    assert not view.is_busy_bar_visible()
    assert view.elapsed_text() == ""
    presenter.shutdown()


def test_the_elapsed_time_is_never_negative(qtbot: QtBot) -> None:
    presenter, view, _, _, _ = build(qtbot, FakeStatus(RUNNING), clock=FakeClock(seconds=-30))
    presenter.start()
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 0:00", timeout=5000)
    presenter.shutdown()


def test_updating_the_elapsed_time_reads_no_status(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    clock = FakeClock(seconds=5)
    presenter, view, _, _, _ = build(qtbot, status, interval=SLOW, clock=clock)
    presenter.start()
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 0:05", timeout=5000)
    clock.advance(10)
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 0:15", timeout=5000)
    assert status.calls == 1  # the clock moved the text, not the database
    presenter.shutdown()


def test_sync_now_starts_a_run_and_refreshes(qtbot: QtBot) -> None:
    status = FakeStatus(None, RUNNING)
    presenter, view, starter, _, changes = build(qtbot, status, interval=SLOW)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: changes == [True], timeout=5000)
    assert starter.starts == 1
    assert view.state_text() == "Running"
    presenter.shutdown()


def test_sync_in_progress_is_explained_and_the_status_refreshed(qtbot: QtBot) -> None:
    status = FakeStatus(None, RUNNING)
    presenter, view, _, _, changes = build(
        qtbot, status, FakeStarter(error=SyncInProgress()), interval=SLOW
    )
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
    presenter, view, _, _, _ = build(qtbot, status, FakeStarter(error=error), interval=SLOW)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls == 1, timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: view.message() == expected, timeout=5000)


def test_a_start_error_never_shows_the_exceptions_text(qtbot: QtBot) -> None:
    status = FakeStatus(None)
    error = RuntimeError("mysql+pymysql://user:sk-secret@host/db")
    presenter, view, _, _, _ = build(qtbot, status, FakeStarter(error=error), interval=SLOW)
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


def test_shutdown_stops_both_timers_and_calls_stop_manual_sync(qtbot: QtBot) -> None:
    status = FakeStatus(RUNNING)
    clock = FakeClock(seconds=5)
    presenter, view, _, stopper, _ = build(qtbot, status, clock=clock)
    presenter.start()
    qtbot.waitUntil(lambda: status.calls >= 2, timeout=5000)
    presenter.shutdown()
    qtbot.wait(50)
    settled_calls, settled_text = status.calls, view.elapsed_text()
    clock.advance(30)
    qtbot.wait(150)
    assert status.calls == settled_calls  # the refresh timer stopped
    assert view.elapsed_text() == settled_text  # and so did the elapsed timer
    assert stopper.timeouts == [5.0]


def test_a_refresh_that_arrives_after_shutdown_does_not_restart_the_elapsed_timer(
    qtbot: QtBot,
) -> None:
    status = FakeStatus(RUNNING)
    clock = FakeClock(seconds=5)
    presenter, view, _, _, _ = build(qtbot, status, interval=SLOW, clock=clock)
    presenter.start()
    qtbot.waitUntil(lambda: view.elapsed_text() == "Elapsed 0:05", timeout=5000)
    presenter.shutdown()
    presenter.refresh()  # ignored once closed
    clock.advance(30)
    qtbot.wait(150)
    assert view.elapsed_text() == "Elapsed 0:05"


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
    presenter = SyncStatusPresenter(
        view, flaky, FakeStarter(), FakeStopper(), refresh_interval_ms=SLOW
    )
    presenter.start()
    qtbot.waitUntil(lambda: "RuntimeError" in view.message(), timeout=5000)
    presenter.refresh()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    presenter.shutdown()


class FailingOnce:
    """Fails the first status read and succeeds from then on."""

    def __init__(self) -> None:
        self.calls = 0

    def execute(self) -> SyncStatusDto | None:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("down")
        return DONE


def test_a_read_failure_is_cleared_by_the_next_successful_read(qtbot: QtBot) -> None:
    view = SyncStatusView()
    qtbot.addWidget(view)
    presenter = SyncStatusPresenter(
        view, FailingOnce(), FakeStarter(), FakeStopper(), refresh_interval_ms=SLOW
    )
    presenter.start()
    qtbot.waitUntil(lambda: "Could not read" in view.message(), timeout=5000)
    presenter.refresh()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    assert view.message() == ""
    presenter.shutdown()


def test_a_start_error_survives_a_later_successful_read(qtbot: QtBot) -> None:
    # It replaces a read failure here, so the read failure's clearing must not apply to it.
    view = SyncStatusView()
    qtbot.addWidget(view)
    starter = FakeStarter(error=RuntimeError("bug"))
    presenter = SyncStatusPresenter(
        view, FailingOnce(), starter, FakeStopper(), refresh_interval_ms=SLOW
    )
    presenter.start()
    qtbot.waitUntil(lambda: "Could not read" in view.message(), timeout=5000)
    view.click_sync_now()
    qtbot.waitUntil(lambda: "Could not start sync" in view.message(), timeout=5000)
    presenter.refresh()
    qtbot.waitUntil(lambda: view.state_text() == "Succeeded", timeout=5000)
    assert view.message() == "Could not start sync: RuntimeError"
    presenter.shutdown()
