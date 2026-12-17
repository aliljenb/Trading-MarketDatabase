import pytest
from tis_client.sinks.mysql import MySqlSink

from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.sync_exclusion import LOCK_OWNER, TisSyncExclusion

pytestmark = pytest.mark.integration


def make_sink(mysql_url: str, prefix: str) -> MySqlSink:
    return build_sink(Settings(mysql_url, "https://tis.example", "k", "market-database", prefix))


def test_hold_works_alone_and_releases(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    other = make_sink(mysql_url, table_prefix)
    try:
        with TisSyncExclusion(sink).hold():
            pass
        with other.acquire_lock(owner="someone-else"):
            pass  # free again after the block
    finally:
        sink.close()
        other.close()


def test_a_lock_held_by_another_sink_raises_sync_in_progress(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    other = make_sink(mysql_url, table_prefix)
    try:
        with (
            other.acquire_lock(owner="sync-run"),
            pytest.raises(SyncInProgress),
            TisSyncExclusion(sink).hold(),
        ):
            pytest.fail("the block must not run")
        with TisSyncExclusion(sink).hold():
            pass  # free again once the other holder let go
    finally:
        sink.close()
        other.close()


def test_the_lock_is_released_after_an_exception(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    other = make_sink(mysql_url, table_prefix)
    try:
        with pytest.raises(RuntimeError), TisSyncExclusion(sink).hold():
            raise RuntimeError
        with other.acquire_lock(owner=LOCK_OWNER):
            pass
    finally:
        sink.close()
        other.close()
