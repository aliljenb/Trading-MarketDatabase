"""The background processing of one Trading Items file."""

import threading
from collections.abc import Generator, Iterable, Mapping, Sequence
from typing import Protocol

from market_database.application.subscribed_trading_item.dto import (
    ImportProgressDto,
    ImportSummaryDto,
)
from market_database.domain.subscribed_trading_item.exceptions import RequestNotPermitted
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary
from market_database.domain.subscribed_trading_item.trading_items_file import TradingItemsFile
from market_database.domain.subscribed_trading_item.value_objects import EodhdCode

CHUNK_SIZE = 50


class StepResult(Protocol):
    """What the job needs from a `SubscribeResult`."""

    @property
    def summary(self) -> ImportSummary: ...

    @property
    def causes(self) -> Mapping[str, Exception]: ...


class ChunkSubscriber(Protocol):
    """What the job needs from `SubscribeCodes`."""

    def execute(self, codes: Sequence[EodhdCode]) -> Generator[StepResult, None, None]: ...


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
        self._request_not_permitted = False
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
                request_not_permitted=self._request_not_permitted,
            )

    def cancel(self) -> None:
        """Stop after the step in progress: a chunk, or one request within it."""
        self._cancel.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the job to end; `True` if it has ended."""
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        codes = self._file.codes
        cancelled = False
        for start in range(0, len(codes), self._chunk_size):
            if self._cancel.is_set() or not self._process(codes[start : start + self._chunk_size]):
                cancelled = True
                break
        with self._lock:
            self._state = "cancelled" if cancelled else "finished"

    def _process(self, chunk: Sequence[EodhdCode]) -> bool:
        """Record the chunk's results as they arrive. `False` if cancelled before it was done."""
        decided: set[str] = set()
        results = self._subscribe_codes.execute(chunk)
        try:
            for result in results:
                self._record(result)
                decided.update(result.summary.outcomes)
                if len(decided) < len(chunk) and self._cancel.is_set():
                    return False
        except Exception:  # noqa: BLE001 - one bad chunk must not stop the others
            self._fail(code for code in chunk if code.value not in decided)
        finally:
            results.close()
        return True

    def _record(self, result: StepResult) -> None:
        with self._lock:
            self._summary = self._summary.merge(result.summary)
            self._processed += len(result.summary.outcomes)
            if any(isinstance(cause, RequestNotPermitted) for cause in result.causes.values()):
                self._request_not_permitted = True

    def _fail(self, codes: Iterable[EodhdCode]) -> None:
        failed = ImportSummary({code.value: ImportOutcome.FAILED for code in codes})
        with self._lock:
            self._summary = self._summary.merge(failed)
            self._processed += len(failed.outcomes)
