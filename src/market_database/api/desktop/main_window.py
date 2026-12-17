"""The app window: the list with its deletion panel, and three panels side by side, wired together through presenter signals."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow, QSplitter, QVBoxLayout, QWidget

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.deletion_presenter import DeletionPresenter
from market_database.api.desktop.deletion_view import DeletionView
from market_database.api.desktop.import_presenter import ImportPresenter
from market_database.api.desktop.import_view import ImportView
from market_database.api.desktop.subscribed_trading_items_presenter import (
    SubscribedTradingItemsPresenter,
)
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.api.desktop.sync_status_presenter import SyncStatusPresenter
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.api.desktop.window_layout import WindowLayout

INITIAL_SIZE = (1350, 750)
INITIAL_PANEL_WIDTHS = [300, 1050]  # the list, and the panels beside it


class MainWindow(QMainWindow):
    def __init__(
        self,
        list_view: SubscribedTradingItemsView,
        add_view: AddTradingItemView,
        import_view: ImportView,
        sync_view: SyncStatusView,
        deletion_view: DeletionView,
        list_presenter: SubscribedTradingItemsPresenter,
        add_presenter: AddTradingItemPresenter,
        import_presenter: ImportPresenter,
        sync_presenter: SyncStatusPresenter,
        deletion_presenter: DeletionPresenter,
        window_layout: WindowLayout | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Market Database - subscriptions")
        # Keep every presenter: nothing else refers to them, and a signal connection does not
        # keep its receiver alive, so a dropped presenter would leave its panel dead.
        self._list_presenter = list_presenter
        self._add_presenter = add_presenter
        self._import_presenter = import_presenter
        self._sync_presenter = sync_presenter
        self._deletion_presenter = deletion_presenter

        side_panel = QWidget()
        side = QVBoxLayout(side_panel)
        side.addWidget(add_view)
        side.addWidget(import_view, 1)  # spare height goes to the import's outcome table
        side.addWidget(sync_view)
        self._panels = QSplitter(Qt.Orientation.Horizontal)
        list_panel = QWidget()
        left = QVBoxLayout(list_panel)
        left.addWidget(list_view, 1)
        left.addWidget(deletion_view)
        self._panels.addWidget(list_panel)
        self._panels.addWidget(side_panel)
        self._panels.setChildrenCollapsible(False)
        self._panels.setStretchFactor(0, 0)  # widening the window widens the side panels
        self._panels.setStretchFactor(1, 1)
        self.setCentralWidget(self._panels)
        self.resize(*INITIAL_SIZE)
        self._panels.setSizes(INITIAL_PANEL_WIDTHS)
        self._window_layout = window_layout
        if window_layout is not None:
            window_layout.restore(self, self._panels)

        add_presenter.items_changed.connect(list_presenter.load)
        import_presenter.items_changed.connect(list_presenter.load)
        sync_presenter.sync_running_changed.connect(list_presenter.set_sync_running)
        sync_presenter.sync_running_changed.connect(deletion_presenter.set_sync_running)
        deletion_presenter.items_changed.connect(list_presenter.load)
        list_presenter.selection_changed.connect(deletion_presenter.set_selection)
        list_presenter.delete_requested.connect(deletion_presenter.delete_code)
        deletion_presenter.deletion_running_changed.connect(list_presenter.set_deletion_running)
        # A new action removes the summary of the last deletion (design § Removing the summary).
        for presenter in (add_presenter, import_presenter, sync_presenter):
            presenter.action_started.connect(deletion_presenter.dismiss_summary)

    def start(self) -> None:
        """Load the list and the sync status. Called once, after the window is shown."""
        self._list_presenter.load()
        self._sync_presenter.start()

    def panel_widths(self) -> list[int]:
        """The widths of the list and of the panels beside it."""
        return self._panels.sizes()

    def set_panel_widths(self, widths: list[int]) -> None:
        self._panels.setSizes(widths)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._window_layout is not None:
            self._window_layout.save(self, self._panels)
        self._deletion_presenter.shutdown()
        self._import_presenter.shutdown()
        self._sync_presenter.shutdown()
        event.accept()
