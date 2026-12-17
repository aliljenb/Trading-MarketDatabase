"""Shared fixtures for the MySQL integration tests (`testing.md`)."""

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pymysql
import pytest

PROJECT_TABLES = ("subscribed_trading_items", "sync_runs")


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give every test its own home folder.

    `tis-client` keeps snapshot downloads under `~/.cache/tis-client/<subscription>`, so without
    this a test would share that folder with a real sync.
    """
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


@pytest.fixture
def mysql_url() -> str:
    """The test database URL, or skip the test when it is not configured."""
    url = os.environ.get("MARKET_DB_TEST_MYSQL_URL")
    if not url:
        pytest.skip("MARKET_DB_TEST_MYSQL_URL is not set")
    # `clean_database` drops tables, so refuse anything that is not clearly a test database.
    database = urlsplit(url).path.lstrip("/")
    if "test" not in database.lower():
        pytest.fail(
            f"MARKET_DB_TEST_MYSQL_URL names database {database!r}; "
            "its name must contain 'test' because the fixtures drop tables"
        )
    return url


@pytest.fixture
def table_prefix() -> str:
    return "tist_"


def _connect(url: str) -> pymysql.connections.Connection:
    parts = urlsplit(url)
    return pymysql.connect(
        host=parts.hostname or "localhost",
        port=parts.port or 3306,
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
        database=parts.path.lstrip("/"),
        charset="utf8mb4",
        autocommit=False,
    )


def _drop_project_tables(url: str, prefix: str) -> None:
    connection = _connect(url)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            row = cursor.fetchone()
            database = row[0] if row else None
            cursor.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
                (database,),
            )
            names = [str(r[0]) for r in cursor.fetchall()]
            owned = [n for n in names if n in PROJECT_TABLES or n.startswith(prefix)]
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            try:
                for name in owned:
                    cursor.execute(f"DROP TABLE IF EXISTS `{name}`")
            finally:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        connection.commit()
    except pymysql.MySQLError:
        connection.rollback()
        raise
    finally:
        connection.close()


@pytest.fixture
def clean_database(mysql_url: str, table_prefix: str) -> Iterator[None]:
    """Drop only this project's tables before and after the test."""
    _drop_project_tables(mysql_url, table_prefix)
    yield
    _drop_project_tables(mysql_url, table_prefix)
