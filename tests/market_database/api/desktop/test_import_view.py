from PySide6.QtWidgets import QFileDialog
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from market_database.api.desktop.import_view import ImportView
from market_database.application.subscribed_trading_item.dto import (
    ImportProgressDto,
    ImportSummaryDto,
)


def progress(processed: int = 3, total: int = 5) -> ImportProgressDto:
    return ImportProgressDto(
        processed,
        total,
        "running",
        ImportSummaryDto(
            counts={
                "ADDED": 2,
                "ALREADY_PRESENT": 4,
                "REJECTED_MALFORMED": 1,
                "REJECTED_UNKNOWN": 1,
                "FAILED": 0,
            },
            codes={
                "ADDED": ["A.US", "B.US"],
                "REJECTED_MALFORMED": ["BAD"],
                "REJECTED_UNKNOWN": ["ZZZ.US"],
                "FAILED": [],
            },
        ),
    )


def test_the_progress_text(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(3, 5))
    assert view.progress_text() == "3 of 5 codes processed"


def test_the_summary_shows_counts_and_code_lists(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    assert not view.is_summary_shown()
    view.show_progress(progress())
    assert view.is_summary_shown()
    rows = {label: (count, codes) for label, count, codes in view.summary_rows()}
    assert rows["Added"] == ("2", "A.US, B.US")
    assert rows["Rejected - malformed"] == ("1", "BAD")
    assert rows["Rejected - unknown"] == ("1", "ZZZ.US")
    assert rows["Failed"] == ("0", "")


def test_already_present_is_shown_as_a_count_only(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress())
    rows = {label: (count, codes) for label, count, codes in view.summary_rows()}
    assert rows["Already present"] == ("4", "")


def test_an_error_replaces_nothing_but_is_cleared_by_the_next_progress(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_error("The file contains no codes.")
    assert view.error() == "The file contains no codes."
    view.show_progress(progress())
    assert view.error() == ""


def test_choosing_a_file_emits_its_path(qtbot: QtBot, monkeypatch: MonkeyPatch) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("/tmp/codes.txt", ""))
    )
    with qtbot.waitSignal(view.file_chosen) as signal:
        view.click_choose_file()
    assert signal.args == ["/tmp/codes.txt"]


def test_cancelling_the_picker_emits_nothing(qtbot: QtBot, monkeypatch: MonkeyPatch) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    with qtbot.assertNotEmitted(view.file_chosen):
        view.click_choose_file()
