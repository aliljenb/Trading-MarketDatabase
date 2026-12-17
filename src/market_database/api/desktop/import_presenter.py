"""Mediates between the import panel and the import use case."""

from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from market_database.api.desktop.import_view import ImportView
from market_database.application.errors import (
    EmptyTradingItemsFile,
    TooManyCodes,
    UnreadableTradingItemsFile,
)
from market_database.application.subscribed_trading_item.dto import ImportProgressDto

POLL_INTERVAL_MS = 1000
SHUTDOWN_WAIT_SECONDS = 5.0


class RunningJob(Protocol):
    def progress(self) -> ImportProgressDto: ...
    def cancel(self) -> None: ...
    def wait(self, timeout: float | None = None) -> bool: ...


class FileImporter(Protocol):
    def start(self, content: bytes) -> RunningJob: ...


class ImportPresenter(QObject):
    items_changed = Signal()
    action_started = Signal()

    def __init__(
        self,
        view: ImportView,
        importer: FileImporter,
        poll_interval_ms: int = POLL_INTERVAL_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._importer = importer
        self._job: RunningJob | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(poll_interval_ms)
        self._timer.timeout.connect(self.poll)
        view.file_chosen.connect(self.on_file_chosen)

    def on_file_chosen(self, path: str) -> None:
        if self._job is not None:
            self._view.show_error("An import is already running.")
            return
        try:
            content = Path(path).read_bytes()
        except OSError:
            self._view.show_error(f"Could not read the file {path}.")
            return
        try:
            self._job = self._importer.start(content)
        except UnreadableTradingItemsFile:
            self._view.show_error("The file is not valid UTF-8 text.")
        except EmptyTradingItemsFile:
            self._view.show_error("The file contains no codes.")
        except TooManyCodes as error:
            self._view.show_error(
                f"The file has {error.count} distinct codes; the limit is {error.limit}."
            )
        else:
            self.action_started.emit()
            self.poll()
            if self._job is not None:
                self._timer.start()

    def poll(self) -> None:
        job = self._job
        if job is None:
            return
        progress = job.progress()
        self._view.show_progress(progress)
        if progress.state != "running":
            self._timer.stop()
            self._job = None
            self.items_changed.emit()

    def shutdown(self) -> None:
        """Cancel a running job and wait for it, when the window closes."""
        self._timer.stop()
        if self._job is not None:
            self._job.cancel()
            self._job.wait(SHUTDOWN_WAIT_SECONDS)
            self._job = None
