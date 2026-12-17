"""Runs a blocking call off the UI thread and reports back on the calling thread."""

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from shiboken6 import isValid

# Relays stay referenced here until they have delivered, so they are not collected mid-flight.
_pending: set["_Relay"] = set()


class _Relay(QObject):
    """Lives on the calling thread; the worker emits, Qt queues the call across threads."""

    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(
        self,
        on_done: Callable[[Any], None],
        on_error: Callable[[Exception], None],
        owner: QObject | None,
    ) -> None:
        super().__init__()
        self._on_done = on_done
        self._on_error = on_error
        self._owner = owner
        self.succeeded.connect(self._deliver_result)
        self.failed.connect(self._deliver_error)

    @Slot(object)
    def _deliver_result(self, result: Any) -> None:
        self._release()
        if self._owner_is_alive():
            self._on_done(result)

    @Slot(object)
    def _deliver_error(self, error: Any) -> None:
        self._release()
        if self._owner_is_alive():
            self._on_error(error)

    def _owner_is_alive(self) -> bool:
        return self._owner is None or isValid(self._owner)

    def _release(self) -> None:
        _pending.discard(self)
        self.deleteLater()


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any], relay: _Relay) -> None:
        super().__init__()
        self._fn = fn
        self._relay = relay

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as error:  # noqa: BLE001 - every failure goes to `on_error`
            self._relay.failed.emit(error)
        else:
            self._relay.succeeded.emit(result)


def run_in_background(
    fn: Callable[[], Any],
    on_done: Callable[[Any], None],
    on_error: Callable[[Exception], None],
    *,
    owner: QObject | None = None,
) -> None:
    """Run `fn` on the global thread pool.

    Then call `on_done(result)` or `on_error(exception)` on the thread that called this
    function, which must run a Qt event loop. If `owner` (the widget the callbacks update)
    has been destroyed by then, for example because the window closed, neither is called.
    """
    relay = _Relay(on_done, on_error, owner)
    _pending.add(relay)
    QThreadPool.globalInstance().start(_Task(fn, relay))
