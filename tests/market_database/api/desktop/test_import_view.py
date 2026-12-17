from typing import Literal

import pytest
from PySide6.QtWidgets import QFileDialog
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from market_database.api.desktop.import_view import ImportView
from market_database.application.subscribed_trading_item.dto import (
    ImportProgressDto,
    ImportSummaryDto,
)


def progress(
    processed: int = 3,
    total: int = 5,
    state: Literal["running", "finished", "cancelled"] = "running",
    requested: int = 0,
    request_not_permitted: bool = False,
) -> ImportProgressDto:
    return ImportProgressDto(
        processed,
        total,
        state,
        ImportSummaryDto(
            counts={
                "ADDED": 2,
                "REQUESTED": requested,
                "ALREADY_PRESENT": 4,
                "REJECTED_MALFORMED": 1,
                "REJECTED_UNKNOWN": 1,
                "REJECTED_UNSUPPORTED": 1,
                "FAILED": 0,
            },
            codes={
                "ADDED": ["A.US", "B.US"],
                "REQUESTED": ["R.US"] * requested,
                "REJECTED_MALFORMED": ["BAD"],
                "REJECTED_UNKNOWN": ["ZZZ.US"],
                "REJECTED_UNSUPPORTED": ["XXX.XX"],
                "FAILED": [],
            },
        ),
        request_not_permitted,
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
    assert rows["Rejected - unsupported"] == ("1", "XXX.XX")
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


def test_the_summary_has_a_row_for_each_of_the_seven_outcomes_in_order(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(requested=2))
    assert [label for label, _, _ in view.summary_rows()] == [
        "Added",
        "Requested",
        "Already present",
        "Rejected - malformed",
        "Rejected - unknown",
        "Rejected - unsupported",
        "Failed",
    ]
    rows = {label: (count, codes) for label, count, codes in view.summary_rows()}
    assert rows["Requested"] == ("2", "R.US, R.US")


def test_the_bar_follows_processed_and_total_while_running(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    assert not view.is_progress_bar_visible()
    view.show_progress(progress(3, 5))
    assert view.is_progress_bar_visible()
    assert view.progress_bar_value() == (3, 5)
    view.show_progress(progress(4, 5))
    assert view.progress_bar_value() == (4, 5)


@pytest.mark.parametrize("state", ["finished", "cancelled"])
def test_the_bar_is_hidden_when_the_job_has_ended_but_the_text_stays(
    qtbot: QtBot, state: Literal["finished", "cancelled"]
) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(3, 5))
    view.show_progress(progress(5, 5, state))
    assert not view.is_progress_bar_visible()
    assert view.progress_text() == "5 of 5 codes processed"


def test_no_note_without_requested_codes_or_a_missing_scope(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress())
    assert view.note() == ""


def test_requested_codes_get_a_note_about_the_price_data(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(requested=1))
    assert view.note() == "Price data for the requested codes arrives with a later sync."


def test_a_missing_scope_is_explained(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(request_not_permitted=True))
    assert "may not request trading items" in view.note()
    assert "trading_items:request" in view.note()
    assert "later sync" not in view.note()


def test_both_notes_are_shown_when_both_apply(qtbot: QtBot) -> None:
    view = ImportView()
    qtbot.addWidget(view)
    view.show_progress(progress(requested=1, request_not_permitted=True))
    assert "later sync" in view.note()
    assert "trading_items:request" in view.note()
