"""Creates the Market Database's own tables."""

import pymysql

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.infrastructure.db.connection import ConnectionFactory

SUBSCRIBED_TRADING_ITEMS_DDL = """
CREATE TABLE IF NOT EXISTS subscribed_trading_items (
    eodhd_code       VARCHAR(64)  NOT NULL PRIMARY KEY,
    trading_item_id  VARCHAR(64)  NOT NULL,
    added_at         DATETIME(6)  NOT NULL
) ENGINE=InnoDB
"""

SYNC_RUNS_DDL = """
CREATE TABLE IF NOT EXISTS sync_runs (
    id                     CHAR(32)     NOT NULL PRIMARY KEY,
    trigger_kind           VARCHAR(8)   NOT NULL,
    state                  VARCHAR(10)  NOT NULL,
    started_at             DATETIME(6)  NOT NULL,
    finished_at            DATETIME(6)  NULL,
    error                  TEXT         NULL,
    trading_items_checked  INT          NULL,
    months_repaired        INT          NULL,
    KEY ix_sync_runs_started (started_at),
    KEY ix_sync_runs_state_started (state, started_at)
) ENGINE=InnoDB
"""


def ensure_schema(factory: ConnectionFactory) -> None:
    """Create the missing tables. Safe to run any number of times."""
    try:
        connection = factory.open()
        try:
            with connection.cursor() as cursor:
                cursor.execute(SUBSCRIBED_TRADING_ITEMS_DDL)
                cursor.execute(SYNC_RUNS_DDL)
            connection.commit()
        finally:
            connection.close()
    except pymysql.MySQLError as error:
        raise PersistenceError(error) from error
