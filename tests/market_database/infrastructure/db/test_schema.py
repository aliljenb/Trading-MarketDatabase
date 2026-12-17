import pytest

from market_database.infrastructure.db.connection import ConnectionFactory
from market_database.infrastructure.db.schema import ensure_schema

pytestmark = pytest.mark.integration


def test_runs_twice_and_creates_the_table(mysql_url: str, clean_database: None) -> None:
    factory = ConnectionFactory(mysql_url)
    ensure_schema(factory)
    ensure_schema(factory)
    connection = factory.open()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT column_name, column_key FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = 'subscribed_trading_items' "
                "ORDER BY ordinal_position"
            )
            rows = cursor.fetchall()
    finally:
        connection.close()
    assert [(name.lower(), key) for name, key in rows] == [
        ("eodhd_code", "PRI"),
        ("trading_item_id", ""),
        ("added_at", ""),
    ]


def test_both_tables_exist_and_a_second_call_changes_nothing(
    mysql_url: str, clean_database: None
) -> None:
    factory = ConnectionFactory(mysql_url)
    ensure_schema(factory)
    before = _describe(factory)
    ensure_schema(factory)
    assert _describe(factory) == before
    tables = {name for name, _, _ in before}
    assert {"subscribed_trading_items", "sync_runs"} <= tables


def test_sync_runs_has_its_primary_key_and_two_indexes(
    mysql_url: str, clean_database: None
) -> None:
    factory = ConnectionFactory(mysql_url)
    ensure_schema(factory)
    connection = factory.open()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT index_name, GROUP_CONCAT(column_name ORDER BY seq_in_index) "
                "FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = 'sync_runs' "
                "GROUP BY index_name"
            )
            indexes = {name.lower(): columns.lower() for name, columns in cursor.fetchall()}
    finally:
        connection.close()
    assert indexes == {
        "primary": "id",
        "ix_sync_runs_started": "started_at",
        "ix_sync_runs_state_started": "state,started_at",
    }


def _describe(factory: ConnectionFactory) -> list[tuple[str, str, str]]:
    connection = factory.open()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT table_name, column_name, column_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() ORDER BY table_name, ordinal_position"
            )
            return [
                (str(a).lower(), str(b).lower(), str(c).lower()) for a, b, c in cursor.fetchall()
            ]
    finally:
        connection.close()
