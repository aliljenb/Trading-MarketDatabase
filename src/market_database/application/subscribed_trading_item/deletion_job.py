"""The background deletion of the codes selected in one action."""

import threading
from collections.abc import Sequence
from typing import Protocol

from market_database.application.subscribed_trading_item.dto import (
    DeletionFailureDto,
    DeletionProgressDto,
)
from market_database.domain.subscribed_trading_item.exceptions import (
    PersistenceError,
    TradingItemStoreError,
)
from market_database.domain.sync_run.exceptions import SyncInProgress


class CodeDeleter(Protocol):
    """What the job needs from `DeleteTradingItem`."""

    def execute(self, raw: str) -> None: ...


def _reason_of(error: Exception) -> str:
    if isinstance(error, SyncInProgress):
        return "sync_in_progress"
    if isinstance(error, TradingItemStoreError):
        return "trading_item_store"
    if isinstance(error, PersistenceError):
        return "market_database"
    return "unexpected"


class DeletionJob:
    """Deletes the given codes one at a time on a daemon thread; a failure never stops it."""

    def __init__(self, codes: Sequence[str], deleter: CodeDeleter) -> None:
        self._codes = tuple(codes)
        self._deleter = deleter
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._run, name="deletion-job", daemon=True)
        self._deleted: list[str] = []
        self._failed: list[DeletionFailureDto] = []
        self._state: str = "running"

    def start(self) -> None:
        self._thread.start()

    def progress(self) -> DeletionProgressDto:
        with self._lock:
            return DeletionProgressDto(
                processed=len(self._deleted) + len(self._failed),
                total=len(self._codes),
                state=self._state,  # type: ignore[arg-type]
                deleted=tuple(self._deleted),
                failed=tuple(self._failed),
            )

    def cancel(self) -> None:
        """Stop after the code in progress."""
        self._cancel.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the job to end; `True` if it has ended."""
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        cancelled = False
        for code in self._codes:
            if self._cancel.is_set():
                cancelled = True
                break
            self._delete(code)
        with self._lock:
            self._state = "cancelled" if cancelled else "finished"

    def _delete(self, code: str) -> None:
        try:
            self._deleter.execute(code)
        except Exception as error:  # noqa: BLE001 - one bad code must not stop the others
            failure = DeletionFailureDto(code, _reason_of(error))  # type: ignore[arg-type]
            with self._lock:
                self._failed.append(failure)
        else:
            with self._lock:
                self._deleted.append(code)
