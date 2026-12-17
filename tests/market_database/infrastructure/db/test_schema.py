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
