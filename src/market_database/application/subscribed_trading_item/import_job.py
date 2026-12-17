"""The background processing of one Trading Items file."""

import threading
from collections.abc import Sequence
from typing import Protocol

from market_database.application.subscribed_trading_item.dto import (
    ImportProgressDto,
    ImportSummaryDto,
)
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary
from market_database.domain.subscribed_trading_item.trading_items_file import TradingItemsFile
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode

CHUNK_SIZE = 50


class ChunkSubscriber(Protocol):
    """What the job needs from `SubscribeCodes`."""

    def execute(self, codes: Sequence[EodhdCode]) -> ImportSummary: ...


class ImportJob:
    """Runs one file's import on a daemon thread, chunk by chunk."""

    def __init__(
        self,
        file: TradingItemsFile,
        subscribe_codes: ChunkSubscriber,
        chunk_size: int = CHUNK_SIZE,
    ) -> None:
        self._file = file
        self._subscribe_codes = subscribe_codes
        self._chunk_size = chunk_size
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._run, name="import-job", daemon=True)
        self._total = len(file.codes) + len(file.malformed)
        self._summary = ImportSummary(
            {line: ImportOutcome.REJECTED_MALFORMED for line in file.malformed}
        )
        self._processed = len(file.malformed)
        self._state: str = "running"

    def start(self) -> None:
        self._thread.start()

    def progress(self) -> ImportProgressDto:
        with self._lock:
            return ImportProgressDto(
                processed=self._processed,
                total=self._total,
                state=self._state,  # type: ignore[arg-type]
                summary=ImportSummaryDto.from_summary(self._summary),
            )

    def cancel(self) -> None:
        """Stop before the next chunk. The chunk in progress is finished."""
        self._cancel.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the job to end; `True` if it has ended."""
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        codes = self._file.codes
        cancelled = False
        for start in range(0, len(codes), self._chunk_size):
            if self._cancel.is_set():
                cancelled = True
                break
            self._process(codes[start : start + self._chunk_size])
        with self._lock:
            self._state = "cancelled" if cancelled else "finished"

    def _process(self, chunk: Sequence[EodhdCode]) -> None:
        try:
            result = self._subscribe_codes.execute(chunk)
        except Exception:  # noqa: BLE001 - one bad chunk must not stop the others
            result = ImportSummary({code.value: ImportOutcome.FAILED for code in chunk})
        with self._lock:
            self._summary = self._summary.merge(result)
            self._processed += len(chunk)
