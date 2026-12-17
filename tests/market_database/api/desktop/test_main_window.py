import pytest
from pytestqt.qtbot import QtBot

from market_database.api.desktop.add_trading_item_presenter import AddTradingItemPresenter
from market_database.api.desktop.add_trading_item_view import AddTradingItemView
from market_database.api.desktop.deletion_presenter import DeletionPresenter
from market_database.api.desktop.deletion_view import DeletionView
from market_database.api.desktop.import_presenter import ImportPresenter
from market_database.api.desktop.import_view import ImportView
from market_database.api.desktop.main_window import MainWindow
from market_database.api.desktop.subscribed_trading_items_presenter import (
    SubscribedTradingItemsPresenter,
)
from market_database.api.desktop.subscribed_trading_items_view import (
    SubscribedTradingItemsView,
)
from market_database.api.desktop.sync_status_presenter import SyncStatusPresenter
from market_database.api.desktop.sync_status_view import SyncStatusView
from market_database.application.subscribed_trading_item.dto import (
    AddResultDto,
    SubscribedTradingItemDto,
)
from market_database.application.sync_run.dto import SyncStatusDto


class _Lister:
    def execute(self) -> list[SubscribedTradingItemDto]:
        return []


class _Adder:
    def validate(self, raw: str) -> None:
        return None

    def execute(self, raw: str) -> AddResultDto:
        return AddResultDto(raw, "added")


class _Importer:
    def start(self, content: bytes):  # type: ignore[no-untyped-def]
        raise NotImplementedError


class _Status:
    def execute(self) -> SyncStatusDto | None:
        return None


class _Starter:
    available = True

    def execute(self) -> None:
        return None


class _Stopper:
    def execute(self, timeout: float = 5.0) -> None:
        return None


class _Starter2:
    def start(self, codes):  # type: ignore[no-untyped-def]
        raise NotImplementedError


class Window:
    """A window over real views and presenters, with the presenter methods spied on."""

    def __init__(self, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[str] = []
        list_view = SubscribedTradingItemsView()
        add_view = AddTradingItemView()
        import_view = ImportView()
        sync_view = SyncStatusView()
        deletion_view = DeletionView()
        self.list_presenter = SubscribedTradingItemsPresenter(list_view, _Lister())
        self.add_presenter = AddTradingItemPresenter(add_view, _Adder())
        self.import_presenter = ImportPresenter(import_view, _Importer())
        self.sync_presenter = SyncStatusPresenter(sync_view, _Status(), _Starter(), _Stopper())
        self.deletion_presenter = DeletionPresenter(deletion_view, _Starter2(), lambda codes: True)
        record = self.calls.append
        monkeypatch.setattr(self.list_presenter, "load", lambda: record("list.load"))
        monkeypatch.setattr(
            self.list_presenter, "set_sync_running", lambda running: record(f"list.sync={running}")
        )
        monkeypatch.setattr(self.import_presenter, "shutdown", lambda: record("import.shutdown"))
        monkeypatch.setattr(self.sync_presenter, "shutdown", lambda: record("sync.shutdown"))
        monkeypatch.setattr(self.sync_presenter, "start", lambda: record("sync.start"))
        self.window = MainWindow(
            list_view,
            add_view,
            import_view,
            sync_view,
            deletion_view,
            self.list_presenter,
            self.add_presenter,
            self.import_presenter,
            self.sync_presenter,
            self.deletion_presenter,
        )
        qtbot.addWidget(self.window)


@pytest.fixture
def app(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> Window:
    return Window(qtbot, monkeypatch)


def test_items_changed_from_add_reloads_the_list(app: Window) -> None:
    app.add_presenter.items_changed.emit()
    assert app.calls == ["list.load"]


def test_items_changed_from_import_reloads_the_list(app: Window) -> None:
    app.import_presenter.items_changed.emit()
    assert app.calls == ["list.load"]


@pytest.mark.parametrize("running", [True, False])
def test_sync_running_changed_reaches_the_list(app: Window, running: bool) -> None:
    app.sync_presenter.sync_running_changed.emit(running)
    assert app.calls == [f"list.sync={running}"]


def test_start_loads_the_list_and_the_sync_status(app: Window) -> None:
    app.window.start()
    assert app.calls == ["list.load", "sync.start"]


def test_closing_shuts_down_the_import_and_the_sync_presenters(app: Window) -> None:
    app.window.close()
    assert sorted(app.calls) == ["import.shutdown", "sync.shutdown"]


def test_the_initial_size_gives_the_list_a_narrow_panel(app: Window) -> None:
    app.window.show()
    assert app.window.width() == 1350
    list_width, side_width = app.window.panel_widths()
    assert list_width == pytest.approx(300, abs=10)
    assert side_width > 3 * list_width


def test_widening_the_window_widens_the_side_panels_only(app: Window) -> None:
    app.window.show()
    list_width, side_width = app.window.panel_widths()
    app.window.resize(app.window.width() + 300, app.window.height())
    assert app.window.panel_widths() == [list_width, side_width + 300]
