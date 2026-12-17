import pytest
from tis_client.sinks.mysql import MySqlSink

from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sink_factory import build_sink
from market_database.infrastructure.tis.sync_lock_probe import TisSyncLockProbe

pytestmark = pytest.mark.integration


def make_sink(mysql_url: str, prefix: str) -> MySqlSink:
    return build_sink(Settings(mysql_url, "https://tis.example", "k", "market-database", prefix))


def test_false_when_free_and_the_lock_is_free_again_afterwards(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    other = make_sink(mysql_url, table_prefix)
    try:
        assert TisSyncLockProbe(sink).is_held() is False
        with other.acquire_lock(owner="someone-else"):
            pass
    finally:
        sink.close()
        other.close()


def test_true_while_another_sink_holds_the_lock(
    mysql_url: str, table_prefix: str, clean_database: None
) -> None:
    sink = make_sink(mysql_url, table_prefix)
    other = make_sink(mysql_url, table_prefix)
    try:
        with other.acquire_lock(owner="sync-run"):
            assert TisSyncLockProbe(sink).is_held() is True
        assert TisSyncLockProbe(sink).is_held() is False
    finally:
        sink.close()
        other.close()
