from datetime import UTC, datetime, timedelta, timezone

import pytest

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.repository import SyncRunRepository
from market_database.domain.sync_run.value_objects import SyncRunId, SyncRunTrigger
from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema
from market_database.infrastructure.repositories.mysql_sync_run_repository import (
    MySqlSyncRunRepository,
)
from tests.market_database.domain.sync_run.repository_contract import SyncRunRepositoryContract

pytestmark = pytest.mark.integration


def make(mysql_url: str) -> MySqlSyncRunRepository:
    factory = ConnectionFactory(mysql_url)
    ensure_schema(factory)
    return MySqlSyncRunRepository(factory)


class TestMySqlSyncRunRepositoryContract(SyncRunRepositoryContract):
    @pytest.fixture
    def repository(self, mysql_url: str, clean_database: None) -> SyncRunRepository:
        return make(mysql_url)


def test_times_round_trip_in_utc(mysql_url: str, clean_database: None) -> None:
    repository = make(mysql_url)
    plus_two = timezone(timedelta(hours=2))
    started = datetime(2026, 12, 17, 12, 30, 45, 123456, tzinfo=plus_two)
    run = SyncRun.start(SyncRunId("a" * 32), SyncRunTrigger.CRON, started)
    repository.add(run)
    run.interrupt(started + timedelta(minutes=1, microseconds=5))
    repository.save(run)
    stored = repository.latest()
    assert stored is not None
    assert stored.started_at == started
    assert stored.started_at.tzinfo == UTC
    assert stored.started_at.hour == 10
    assert stored.finished_at == started + timedelta(minutes=1, microseconds=5)


def test_a_long_error_text_is_kept(mysql_url: str, clean_database: None) -> None:
    repository = make(mysql_url)
    run = SyncRun.start(SyncRunId("a" * 32), SyncRunTrigger.MANUAL, datetime.now(UTC))
    repository.add(run)
    long_error = "Verification failed: " + "; ".join(f"AAPL{n}.US 2026-12" for n in range(2000))
    run.fail(datetime.now(UTC), long_error)
    repository.save(run)
    stored = repository.latest()
    assert stored is not None and stored.error == long_error


def test_an_unreachable_server_raises_persistence_error() -> None:
    repository = MySqlSyncRunRepository(
        ConnectionFactory("mysql+pymysql://u:p@127.0.0.1:1/market_test")
    )
    with pytest.raises(PersistenceError):
        repository.latest()
    with pytest.raises(PersistenceError):
        repository.add(SyncRun.start(SyncRunId("a" * 32), SyncRunTrigger.CRON, datetime.now(UTC)))
