from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.import_presenter import ImportPresenter, RunningJob
from market_database.api.desktop.import_view import ImportView
from market_database.application.errors import (
    EmptyTradingItemsFile,
    TooManyCodes,
    UnreadableTradingItemsFile,
)
from market_database.application.subscribed_trading_item.dto import (
    ImportProgressDto,
    ImportSummaryDto,
)

EMPTY = ImportSummaryDto({}, {})


def state(processed: int, total: int, name: str) -> ImportProgressDto:
    return ImportProgressDto(processed, total, name, EMPTY)  # type: ignore[arg-type]


class FakeJob:
    def __init__(self, *states: ImportProgressDto) -> None:
        self._states = list(states)
        self.cancelled = False
        self.waited: list[float | None] = []

    def progress(self) -> ImportProgressDto:
        return self._states.pop(0) if len(self._states) > 1 else self._states[0]

    def cancel(self) -> None:
        self.cancelled = True

    def wait(self, timeout: float | None = None) -> bool:
        self.waited.append(timeout)
        return True


class FakeImporter:
    def __init__(self, result: RunningJob | Exception) -> None:
        self._result = result
        self.contents: list[bytes] = []

    def start(self, content: bytes) -> RunningJob:
        self.contents.append(content)
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def build(
    qtbot: QtBot, result: RunningJob | Exception, interval: int = 10
) -> tuple[ImportPresenter, ImportView, FakeImporter]:
    view = ImportView()
    qtbot.addWidget(view)
    importer = FakeImporter(result)
    return ImportPresenter(view, importer, poll_interval_ms=interval), view, importer


@pytest.fixture
def codes_file(tmp_path: Path) -> Path:
    path = tmp_path / "codes.txt"
    path.write_bytes(b"AAPL.US\n")
    return path


def test_progress_updates_and_items_changed_once_at_the_end(qtbot: QtBot, codes_file: Path) -> None:
    job = FakeJob(state(0, 100, "running"), state(50, 100, "running"), state(100, 100, "finished"))
    presenter, view, importer = build(qtbot, job)
    emitted: list[bool] = []
    presenter.items_changed.connect(lambda: emitted.append(True))
    view.file_chosen.emit(str(codes_file))
    assert importer.contents == [b"AAPL.US\n"]
    assert view.progress_text() == "0 of 100 codes processed"
    qtbot.waitUntil(lambda: view.progress_text() == "100 of 100 codes processed", timeout=5000)
    qtbot.wait(100)
    assert emitted == [True]


def test_the_summary_is_shown_at_the_end(qtbot: QtBot, codes_file: Path) -> None:
    final = ImportProgressDto(
        1, 1, "finished", ImportSummaryDto({"ADDED": 1}, {"ADDED": ["AAPL.US"]})
    )
    presenter, view, _ = build(qtbot, FakeJob(final))
    view.file_chosen.emit(str(codes_file))
    assert ("Added", "1", "AAPL.US") in view.summary_rows()
    assert presenter is not None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (UnreadableTradingItemsFile(), "not valid UTF-8"),
        (EmptyTradingItemsFile(), "no codes"),
        (TooManyCodes(2001, 2000), "2001 distinct codes; the limit is 2000"),
    ],
)
def test_each_parse_error_is_shown_at_once(
    qtbot: QtBot, codes_file: Path, error: Exception, expected: str
) -> None:
    presenter, view, _ = build(qtbot, error)
    emitted: list[bool] = []
    presenter.items_changed.connect(lambda: emitted.append(True))
    view.file_chosen.emit(str(codes_file))
    assert expected in view.error()
    qtbot.wait(50)
    assert emitted == []


def test_an_unreadable_path_is_shown(qtbot: QtBot, tmp_path: Path) -> None:
    _, view, importer = build(qtbot, FakeJob(state(0, 0, "finished")))
    view.file_chosen.emit(str(tmp_path / "missing.txt"))
    assert "Could not read" in view.error()
    assert importer.contents == []


def test_a_second_file_is_refused_while_a_job_runs(qtbot: QtBot, codes_file: Path) -> None:
    presenter, view, importer = build(qtbot, FakeJob(state(0, 5, "running")), interval=10_000)
    view.file_chosen.emit(str(codes_file))
    view.file_chosen.emit(str(codes_file))
    assert len(importer.contents) == 1
    assert "already running" in view.error()
    presenter.shutdown()


def test_shutdown_cancels_the_job_and_waits_five_seconds(qtbot: QtBot, codes_file: Path) -> None:
    job = FakeJob(state(0, 5, "running"))
    presenter, view, _ = build(qtbot, job, interval=10_000)
    view.file_chosen.emit(str(codes_file))
    presenter.shutdown()
    assert job.cancelled
    assert job.waited == [5.0]


def test_shutdown_without_a_job_does_nothing(qtbot: QtBot) -> None:
    presenter, _, _ = build(qtbot, FakeJob(state(0, 0, "finished")))
    presenter.shutdown()
