"""MySQL adapter for Sync Run records."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

import pymysql

from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.exceptions import InvalidSyncRunData
from market_database.domain.sync_run.value_objects import (
    SyncRunId,
    SyncRunState,
    SyncRunTrigger,
    VerificationCounts,
)
from market_database.infrastructure.db.connection import ConnectionFactory

_T = TypeVar("_T")
_COLUMNS = (
    "id, trigger_kind, state, started_at, finished_at, error, "
    "trading_items_checked, months_repaired"
)


def _naive_utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None)


class MySqlSyncRunRepository:
    """Persists Sync Runs in `sync_runs`.

    Each call uses its own short connection, so it is safe to call from any thread.
    """

    def __init__(self, factory: ConnectionFactory) -> None:
        self._factory = factory

    def add(self, run: SyncRun) -> None:
        def statement(cursor: Any) -> None:
            cursor.execute(
                f"INSERT INTO sync_runs ({_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    run.id.value,
                    run.trigger.value,
                    run.state.value,
                    _naive_utc(run.started_at),
                    None if run.finished_at is None else _naive_utc(run.finished_at),
                    run.error,
                    None if run.counts is None else run.counts.trading_items_checked,
                    None if run.counts is None else run.counts.months_repaired,
                ),
            )

        self._run(statement)

    def save(self, run: SyncRun) -> None:
        def statement(cursor: Any) -> None:
            cursor.execute(
                "UPDATE sync_runs SET state = %s, finished_at = %s, error = %s, "
                "trading_items_checked = %s, months_repaired = %s "
                "WHERE id = %s AND state = 'running'",
                (
                    run.state.value,
                    None if run.finished_at is None else _naive_utc(run.finished_at),
                    run.error,
                    None if run.counts is None else run.counts.trading_items_checked,
                    None if run.counts is None else run.counts.months_repaired,
                    run.id.value,
                ),
            )

        self._run(statement)

    def running(self) -> SyncRun | None:
        return self._one("WHERE state = 'running'")

    def latest(self) -> SyncRun | None:
        return self._one("")

    def latest_succeeded(self) -> SyncRun | None:
        return self._one("WHERE state = 'succeeded'")

    def delete_started_before(self, cutoff: datetime, keep: frozenset[SyncRunId]) -> int:
        def statement(cursor: Any) -> int:
            sql = "DELETE FROM sync_runs WHERE started_at < %s"
            parameters: list[Any] = [_naive_utc(cutoff)]
            if keep:
                sql += f" AND id NOT IN ({', '.join(['%s'] * len(keep))})"
                parameters.extend(sorted(run_id.value for run_id in keep))
            return int(cursor.execute(sql, parameters))

        return self._run(statement)

    def _one(self, where: str) -> SyncRun | None:
        def query(cursor: Any) -> SyncRun | None:
            cursor.execute(
                f"SELECT {_COLUMNS} FROM sync_runs {where} ORDER BY started_at DESC LIMIT 1"
            )
            row = cursor.fetchone()
            return None if row is None else self._to_run(row)

        return self._run(query)

    def _run(self, work: Callable[[Any], _T]) -> _T:
        try:
            connection = self._factory.open()
            try:
                with connection.cursor() as cursor:
                    result = work(cursor)
                connection.commit()
                return result
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.close()
        except (pymysql.MySQLError, InvalidSyncRunData, ValueError) as error:
            raise PersistenceError(error) from error

    @staticmethod
    def _to_run(row: tuple[Any, ...]) -> SyncRun:
        run_id, trigger, state, started_at, finished_at, error, checked, repaired = row
        counts = None if checked is None else VerificationCounts(checked, repaired)
        return SyncRun.restore(
            SyncRunId(run_id),
            SyncRunTrigger(trigger),
            SyncRunState(state),
            started_at.replace(tzinfo=UTC),
            None if finished_at is None else finished_at.replace(tzinfo=UTC),
            error,
            counts,
        )
