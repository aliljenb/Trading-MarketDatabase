"""The app window: three panels side by side, wired together through presenter signals."""

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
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


class MainWindow(QMainWindow):
    def __init__(
        self,
        list_view: SubscribedTradingItemsView,
        add_view: AddTradingItemView,
        import_view: ImportView,
        sync_view: SyncStatusView,
        list_presenter: SubscribedTradingItemsPresenter,
        add_presenter: AddTradingItemPresenter,
        import_presenter: ImportPresenter,
        sync_presenter: SyncStatusPresenter,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Market Database - subscriptions")
        # Keep every presenter: nothing else refers to them, and a signal connection does not
        # keep its receiver alive, so a dropped presenter would leave its panel dead.
        self._list_presenter = list_presenter
        self._add_presenter = add_presenter
        self._import_presenter = import_presenter
        self._sync_presenter = sync_presenter

        side = QVBoxLayout()
        side.addWidget(add_view)
        side.addWidget(import_view)
        side.addWidget(sync_view)
        side.addStretch(1)
        layout = QHBoxLayout()
        layout.addWidget(list_view, 2)
        layout.addLayout(side, 1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.resize(900, 600)

        add_presenter.items_changed.connect(list_presenter.load)
        import_presenter.items_changed.connect(list_presenter.load)
        sync_presenter.sync_running_changed.connect(list_presenter.set_sync_running)

    def start(self) -> None:
        """Load the list and the sync status. Called once, after the window is shown."""
        self._list_presenter.load()
        self._sync_presenter.start()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._import_presenter.shutdown()
        self._sync_presenter.shutdown()
        event.accept()
