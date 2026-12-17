"""Mediates between the list panel and the list and delete use cases."""

from typing import Protocol

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMessageBox

from market_database.api.desktop.background_task import run_in_background
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.application.errors import (
    PersistenceError,
    SyncInProgress,
    TradingItemStoreError,
)
from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto


class ItemLister(Protocol):
    def execute(self) -> list[SubscribedTradingItemDto]: ...


class ItemDeleter(Protocol):
    def execute(self, raw: str) -> None: ...


class SubscribedTradingItemsPresenter(QObject):
    def __init__(
        self,
        view: SubscribedTradingItemsView,
        list_items: ItemLister,
        delete_item: ItemDeleter,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._list_items = list_items
        self._delete_item = delete_item
        self._deleting = False
        view.delete_requested.connect(self.on_delete_requested)

    def load(self) -> None:
        run_in_background(
            self._list_items.execute, self._show_items, self._show_load_error, owner=self._view
        )

    def set_sync_running(self, running: bool) -> None:
        self._view.set_sync_running(running)

    def on_delete_requested(self, code: str) -> None:
        if self._deleting:
            return
        answer = QMessageBox.question(
            self._view,
            "Delete code",
            f"Delete {code}?\n\nIt is removed from the subscription and its local price data "
            "is deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._deleting = True
        run_in_background(
            lambda: self._delete_item.execute(code),
            lambda _result: self._deleted(code),
            lambda error: self._delete_failed(code, error),
            owner=self._view,
        )

    def _show_items(self, items: list[SubscribedTradingItemDto]) -> None:
        self._view.set_items(items)

    def _show_load_error(self, error: Exception) -> None:
        if isinstance(error, PersistenceError):
            self._view.show_message("Could not read the list from the Market Database.")
        else:
            self._view.show_message(f"Could not load the list ({type(error).__name__}).")

    def _deleted(self, code: str) -> None:
        self._deleting = False
        self._view.show_message(f"Deleted {code}.")
        self.load()

    def _delete_failed(self, code: str, error: Exception) -> None:
        self._deleting = False
        self._view.show_message(self._describe(code, error))
        self.load()

    @staticmethod
    def _describe(code: str, error: Exception) -> str:
        if isinstance(error, SyncInProgress):
            return f"Could not delete {code}: a sync is in progress. Try again when it ends."
        if isinstance(error, TradingItemStoreError):
            return f"Could not delete {code}: the TradingItemStore call failed. Try again."
        if isinstance(error, PersistenceError):
            return f"Could not delete {code}: the Market Database failed. Try again."
        return f"Could not delete {code} ({type(error).__name__})."
