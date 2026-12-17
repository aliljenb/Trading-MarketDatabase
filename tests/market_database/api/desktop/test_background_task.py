import threading
from typing import Any

import pytest
from PySide6.QtWidgets import QWidget
from pytestqt.qtbot import QtBot
from shiboken6 import isValid

from market_database.api.desktop.background_task import run_in_background


class Outcome:
    def __init__(self) -> None:
        self.result: Any = None
        self.error: Exception | None = None
        self.worker_thread: int | None = None
        self.callback_thread: int | None = None

    @property
    def finished(self) -> bool:
        return self.callback_thread is not None


def test_a_result_reaches_on_done_on_the_main_thread(qtbot: QtBot) -> None:
    outcome = Outcome()

    def work() -> str:
        outcome.worker_thread = threading.get_ident()
        return "done"

    def on_done(result: Any) -> None:
        outcome.result = result
        outcome.callback_thread = threading.get_ident()

    run_in_background(work, on_done, lambda error: pytest.fail(str(error)))
    qtbot.waitUntil(lambda: outcome.finished, timeout=5000)
    assert outcome.result == "done"
    assert outcome.worker_thread != threading.get_ident()
    assert outcome.callback_thread == threading.get_ident()


def test_an_exception_reaches_on_error_on_the_main_thread(qtbot: QtBot) -> None:
    outcome = Outcome()
    boom = RuntimeError("boom")

    def work() -> None:
        raise boom

    def on_error(error: Exception) -> None:
        outcome.error = error
        outcome.callback_thread = threading.get_ident()

    run_in_background(work, lambda result: pytest.fail("no result expected"), on_error)
    qtbot.waitUntil(lambda: outcome.finished, timeout=5000)
    assert outcome.error is boom
    assert outcome.callback_thread == threading.get_ident()


def test_only_one_callback_runs_per_task(qtbot: QtBot) -> None:
    calls: list[str] = []
    run_in_background(lambda: 1, lambda r: calls.append("done"), lambda e: calls.append("error"))
    qtbot.waitUntil(lambda: bool(calls), timeout=5000)
    qtbot.wait(50)
    assert calls == ["done"]


def test_callbacks_are_dropped_when_the_owner_was_destroyed(qtbot: QtBot) -> None:
    owner = QWidget()
    gate = threading.Event()
    calls: list[str] = []
    run_in_background(
        lambda: gate.wait(5),
        lambda result: calls.append("done"),
        lambda error: calls.append("error"),
        owner=owner,
    )
    owner.deleteLater()
    qtbot.waitUntil(lambda: not isValid(owner), timeout=5000)
    gate.set()
    qtbot.wait(150)
    assert calls == []


def test_callbacks_run_while_the_owner_lives(qtbot: QtBot) -> None:
    owner = QWidget()
    qtbot.addWidget(owner)
    calls: list[str] = []
    run_in_background(lambda: 1, lambda r: calls.append("done"), lambda e: None, owner=owner)
    qtbot.waitUntil(lambda: calls == ["done"], timeout=5000)
