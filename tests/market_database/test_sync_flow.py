"""End to end over MySQL: real sink, run records and lock; a `FakeStore` stands in for the store."""

import threading
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from tis_client.sinks.mysql import MySqlSink

from market_database.application.sync_run.commands import RunSyncRun
from market_database.application.sync_run.sync_status_reader import RecordedSyncStatusReader
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_subscribed_trading_item_repository import (
    MySqlSubscribedTradingItemRepository,
)
from market_database.infrastructure.repositories.mysql_sync_run_repository import (
    MySqlSyncRunRepository,
)
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.sync_exclusion import TisSyncExclusion
from market_database.infrastructure.tis.sync_lock_probe import TisSyncLockProbe
from tests.market_database.infrastructure.tis.sync_world import World
from tests.market_database.store_fixtures import SUBSCRIPTION, bar_on, item_id

pytestmark = pytest.mark.integration


class Setup:
    def __init__(self, mysql_url: str, prefix: str) -> None:
        settings = Settings(mysql_url, "https://tis.example", "k", SUBSCRIPTION, prefix)
        factory = ConnectionFactory(mysql_url)
        ensure_schema(factory)
        self.factory = factory
        self.sinks: list[MySqlSink] = []
        self.sink = self._sink(settings)
        self.other_sink = self._sink(settings)  # another process, as far as the lock can tell
        self.world = World(sink=self.sink)
        self.runs = MySqlSyncRunRepository(factory)
        self.use_case = RunSyncRun(
            self.world.synchronizer(),
            self.runs,
            MySqlSubscribedTradingItemRepository(factory),
        )
        self.reader = RecordedSyncStatusReader(self.runs, TisSyncLockProbe(self.other_sink))

    def _sink(self, settings: Settings) -> MySqlSink:
        sink = build_sink(settings)
        self.sinks.append(sink)
        return sink

    def run(self, on_started: Callable[[], None] | None = None) -> SyncRunSnapshot:
        return self.use_case.execute(SyncRunTrigger.CRON, threading.Event(), on_started)

    def run_ids(self) -> set[str]:
        connection = self.factory.open()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id FROM sync_runs")
                return {str(row[0]) for row in cursor.fetchall()}
        finally:
            connection.close()


@pytest.fixture
def setup(mysql_url: str, table_prefix: str, clean_database: None) -> Iterator[Setup]:
    prepared = Setup(mysql_url, table_prefix)
    yield prepared
    for sink in prepared.sinks:
        sink.close()


def test_two_runs_in_a_row_leave_two_succeeded_records_and_the_second_requests_no_data(
    setup: Setup,
) -> None:
    first = setup.run()
    setup.world.store.calls.clear()
    second = setup.run()
    assert first.state is second.state is SyncRunState.SUCCEEDED
    assert len(setup.run_ids()) == 2
    assert setup.world.calls("create_snapshot") == []
    assert setup.world.calls("get_bars") == []


def test_a_held_exclusion_makes_a_run_raise_sync_in_progress_with_no_new_record(
    setup: Setup,
) -> None:
    with TisSyncExclusion(setup.other_sink).hold(), pytest.raises(SyncInProgress):
        setup.run()
    assert setup.run_ids() == set()


def test_a_running_sync_makes_the_exclusion_raise_sync_in_progress(setup: Setup) -> None:
    refused: list[bool] = []

    def while_running() -> None:
        try:
            with TisSyncExclusion(setup.other_sink).hold():
                refused.append(False)
        except SyncInProgress:
            refused.append(True)

    setup.run(on_started=while_running)
    assert refused == [True]
    with TisSyncExclusion(setup.other_sink).hold():
        pass  # free again once the run is over


def test_a_running_record_with_no_lock_holder_is_shown_as_failed_interrupted(
    setup: Setup,
) -> None:
    started = datetime.now(UTC) - timedelta(hours=1)
    setup.runs.add(SyncRun.start(SyncRunId.new(), SyncRunTrigger.MANUAL, started))
    snapshot = setup.reader.latest()
    assert snapshot is not None
    assert (snapshot.state, snapshot.error) == (SyncRunState.FAILED, "Interrupted")
    stored = setup.runs.latest()
    assert stored is not None and stored.state is SyncRunState.FAILED


def test_a_running_record_while_the_lock_is_held_stays_running(setup: Setup) -> None:
    setup.runs.add(SyncRun.start(SyncRunId.new(), SyncRunTrigger.MANUAL, datetime.now(UTC)))
    with setup.sink.acquire_lock("a-running-sync"):
        snapshot = setup.reader.latest()
    assert snapshot is not None and snapshot.state is SyncRunState.RUNNING


def test_records_older_than_90_days_go_at_the_next_run_but_the_latest_succeeded_stays(
    setup: Setup,
) -> None:
    now = datetime.now(UTC)
    ancient_ok = SyncRun.start(SyncRunId("a" * 32), SyncRunTrigger.CRON, now - timedelta(days=200))
    ancient_ok.succeed(now - timedelta(days=200), VerificationCounts(1, 0))
    ancient_failed = SyncRun.start(
        SyncRunId("b" * 32), SyncRunTrigger.CRON, now - timedelta(days=150)
    )
    ancient_failed.fail(now - timedelta(days=150), "boom")
    stale_failed = SyncRun.start(
        SyncRunId("c" * 32), SyncRunTrigger.CRON, now - timedelta(days=100)
    )
    stale_failed.fail(now - timedelta(days=100), "boom")
    for run in (ancient_ok, ancient_failed, stale_failed):
        setup.runs.add(run)

    setup.run()

    remaining = setup.run_ids()
    assert "a" * 32 in remaining  # the latest succeeded run at that time
    assert "c" * 32 in remaining  # the latest run at that time
    assert "b" * 32 not in remaining
    assert len(remaining) == 3  # a, c and the new run


def test_readers_see_whole_data_while_a_rebuild_swaps_the_tables(setup: Setup) -> None:
    world = setup.world
    setup.run()
    ids = [item_id(n) for n in world.numbers]
    before = setup.other_sink.count_bars(ids)
    world.store.add_bars([bar_on(1, date(2026, 11, 10)), bar_on(2, date(2026, 12, 1))])
    world.restage()
    during_load: list[dict[str, int]] = []
    world.store.on_download = lambda: during_load.append(setup.other_sink.count_bars(ids))
    seen: list[dict[str, int]] = []
    failures: list[Exception] = []
    done = threading.Event()

    def read_all_the_time() -> None:
        while not done.is_set():
            try:
                seen.append(setup.other_sink.count_bars(ids))
            except Exception as error:  # noqa: BLE001 - handed to the test
                failures.append(error)
                return

    reader = threading.Thread(target=read_all_the_time, daemon=True)
    reader.start()
    try:
        assert setup.run().state is SyncRunState.SUCCEEDED
    finally:
        done.set()
        reader.join(10)
    after = setup.other_sink.count_bars(ids)
    assert failures == []
    assert during_load and all(counts == before for counts in during_load)
    assert after != before
    assert seen and all(counts in (before, after) for counts in seen)
