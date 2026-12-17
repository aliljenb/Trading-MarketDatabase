"""Mediates between the add panel and the manual-add use case."""

from typing import Protocol

from PySide6.QtCore import QObject, Signal

from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.background_task import run_in_background
from market_database.application.errors import (
    LookupFailed,
    MalformedEodhdCode,
    PersistenceError,
    RequestNotPermitted,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
    UnsupportedReason,
)
from market_database.application.subscribed_trading_item.dto import AddResultDto


class ItemAdder(Protocol):
    def validate(self, raw: str) -> None: ...
    def execute(self, raw: str) -> AddResultDto: ...


class AddTradingItemPresenter(QObject):
    items_changed = Signal()
    action_started = Signal()

    def __init__(
        self, view: AddTradingItemView, add_item: ItemAdder, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._add_item = add_item
        view.add_requested.connect(self.on_add_requested)

    def on_add_requested(self, raw: str) -> None:
        try:
            self._add_item.validate(raw)
        except MalformedEodhdCode as error:
            self._view.show_message(self._describe(raw.strip().upper(), error))
            return
        self.action_started.emit()
        self._view.set_busy(True)
        run_in_background(
            lambda: self._add_item.execute(raw),
            self._added,
            lambda error: self._failed(raw, error),
            owner=self._view,
        )

    def _added(self, result: AddResultDto) -> None:
        self._view.set_busy(False)
        if result.outcome == "already_present":
            self._view.show_message(f"{result.code} is already in the list.")
            return
        if result.outcome == "requested":
            self._view.show_message(
                f"Requested {result.code}. Its price data arrives with a later sync."
            )
        else:
            self._view.show_message(f"Added {result.code}.")
        self._view.clear_input()
        self.items_changed.emit()

    def _failed(self, raw: str, error: Exception) -> None:
        self._view.set_busy(False)
        self._view.show_message(self._describe(raw.strip().upper(), error))

    @staticmethod
    def _describe(code: str, error: Exception) -> str:
        if isinstance(error, MalformedEodhdCode):
            return f"{code!r} is not a valid code. Use the form SYMBOL.EXCHANGE, e.g. AAPL.US."
        if isinstance(error, UnknownEodhdCode):
            return f"{code} is not in the TradingItemStore's Symbols."
        if isinstance(error, UnsupportedEodhdCode):
            what = "exchange" if error.reason is UnsupportedReason.EXCHANGE else "asset type"
            return f"{code} can't be added: the TradingItemStore doesn't support its {what}."
        if isinstance(error, RequestNotPermitted):
            return (
                f"Could not add {code}: the API key may not request trading items. "
                "It needs the scope trading_items:request."
            )
        if isinstance(error, LookupFailed):
            return (
                f"{code} could not be checked: the TradingItemStore call failed. "
                "Nothing was changed. Try again."
            )
        if isinstance(error, TradingItemStoreError):
            return f"Could not add {code}: the TradingItemStore call failed. Try again."
        if isinstance(error, PersistenceError):
            return f"Could not add {code}: the Market Database failed. Try again."
        return f"Could not add {code} ({type(error).__name__})."
