"""Mediates between the list panel and the list use case."""

from typing import Protocol

from PySide6.QtCore import QObject, Signal

from market_database.api.desktop.background_task import run_in_background
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.application.errors import PersistenceError
from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto


class ItemLister(Protocol):
    def execute(self) -> list[SubscribedTradingItemDto]: ...


class SubscribedTradingItemsPresenter(QObject):
    selection_changed = Signal(list)
    delete_requested = Signal(str)

    def __init__(
        self,
        view: SubscribedTradingItemsView,
        list_items: ItemLister,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._list_items = list_items
        view.delete_requested.connect(self.delete_requested)
        view.selection_changed.connect(self.selection_changed)

    def load(self) -> None:
        run_in_background(
            self._list_items.execute, self._show_items, self._show_load_error, owner=self._view
        )

    def set_sync_running(self, running: bool) -> None:
        self._view.set_sync_running(running)

    def set_deletion_running(self, running: bool) -> None:
        self._view.set_deletion_running(running)

    def _show_items(self, items: list[SubscribedTradingItemDto]) -> None:
        self._view.show_message("")
        self._view.set_items(items)

    def _show_load_error(self, error: Exception) -> None:
        if isinstance(error, PersistenceError):
            self._view.show_message("Could not read the list from the Market Database.")
        else:
            self._view.show_message(f"Could not load the list ({type(error).__name__}).")
