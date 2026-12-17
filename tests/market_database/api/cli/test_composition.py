from typing import Any

import pytest
from tis_client.sinks.memory import MemorySink
from tis_client.testing import FakeStore

from market_database.api.cli import composition
from market_database.api.cli.composition import build_run_sync_run
from market_database.application.sync_run.commands import RunSyncRun
from market_database.domain.sync_run.value_objects import SyncRunTrigger
from market_database.infrastructure.settings import Settings
from tests.market_database.store_fixtures import make_store

SETTINGS = Settings(
    mysql_url="mysql+pymysql://u:p@192.0.2.1:1/market_test",
    tis_base_url="https://tis.example",
    tis_api_key="key",
    tis_subscription="market-database",
)


class Recorder:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.store: FakeStore = make_store([])

    def connections(self, url: str) -> Any:
        self.events.append(f"connections:{url}")
        return "factory"

    def schema(self, factory: Any) -> None:
        self.events.append(f"schema:{factory}")

    def store_client(self, settings: Settings) -> FakeStore:
        self.events.append("store_client")
        return self.store

    def sink(self, settings: Settings) -> MemorySink:
        self.events.append("sink")
        return MemorySink()


def build(recorder: Recorder) -> RunSyncRun:
    return build_run_sync_run(
        SETTINGS,
        connections=recorder.connections,
        store_client=recorder.store_client,
        sink=recorder.sink,
        schema=recorder.schema,
    )


def test_it_returns_the_use_case_and_creates_the_schema_once() -> None:
    recorder = Recorder()
    assert isinstance(build(recorder), RunSyncRun)
    assert recorder.events.count("schema:factory") == 1
    assert recorder.events[:2] == [f"connections:{SETTINGS.mysql_url}", "schema:factory"]


def test_the_synchronizer_is_built_for_the_cron_trigger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[tuple[Any, ...]] = []

    class SpySynchronizer:
        def __init__(self, *args: Any) -> None:
            built.append(args)

    monkeypatch.setattr(composition, "TisStoreSynchronizer", SpySynchronizer)
    build(Recorder())
    [(_, _, subscription, trigger, api_key)] = built
    assert subscription == SETTINGS.tis_subscription
    assert trigger is SyncRunTrigger.CRON
    assert api_key == SETTINGS.tis_api_key


def test_nothing_contacts_the_store_while_building() -> None:
    recorder = Recorder()
    build(recorder)
    assert recorder.store.calls == []
