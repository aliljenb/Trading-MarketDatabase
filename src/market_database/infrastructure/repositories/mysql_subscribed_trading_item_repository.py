"""MySQL adapter for the internal list."""

from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any, TypeVar

import pymysql

from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    MalformedTradingItemId,
    PersistenceError,
)
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.infrastructure.db.connection import ConnectionFactory

_T = TypeVar("_T")
_COLUMNS = "eodhd_code, trading_item_id, added_at"


class MySqlSubscribedTradingItemRepository:
    """Persists Subscribed Trading Items in `subscribed_trading_items`.

    Each call uses its own short connection, so it is safe to call from any thread.
    """

    def __init__(self, factory: ConnectionFactory) -> None:
        self._factory = factory

    def list_all(self) -> list[SubscribedTradingItem]:
        def query(cursor: Any) -> list[SubscribedTradingItem]:
            cursor.execute(f"SELECT {_COLUMNS} FROM subscribed_trading_items ORDER BY eodhd_code")
            items = [self._to_item(row) for row in cursor.fetchall()]
            return sorted(items, key=lambda item: item.code)

        return self._run(query)

    def get(self, code: EodhdCode) -> SubscribedTradingItem | None:
        def query(cursor: Any) -> SubscribedTradingItem | None:
            cursor.execute(
                f"SELECT {_COLUMNS} FROM subscribed_trading_items WHERE eodhd_code = %s",
                (code.value,),
            )
            row = cursor.fetchone()
            return None if row is None else self._to_item(row)

        return self._run(query)

    def present(self, codes: Iterable[EodhdCode]) -> set[EodhdCode]:
        wanted = sorted({code.value for code in codes})
        if not wanted:
            return set()

        def query(cursor: Any) -> set[EodhdCode]:
            marks = ", ".join(["%s"] * len(wanted))
            cursor.execute(
                f"SELECT eodhd_code FROM subscribed_trading_items WHERE eodhd_code IN ({marks})",
                wanted,
            )
            return {EodhdCode(row[0]) for row in cursor.fetchall()}

        return self._run(query)

    def add(self, item: SubscribedTradingItem) -> None:
        def statement(cursor: Any) -> None:
            cursor.execute(
                f"INSERT IGNORE INTO subscribed_trading_items ({_COLUMNS}) VALUES (%s, %s, %s)",
                (
                    item.code.value,
                    item.trading_item_id.value,
                    item.added_at.astimezone(UTC).replace(tzinfo=None),
                ),
            )

        self._run(statement)

    def remove(self, code: EodhdCode) -> None:
        def statement(cursor: Any) -> None:
            cursor.execute(
                "DELETE FROM subscribed_trading_items WHERE eodhd_code = %s", (code.value,)
            )

        self._run(statement)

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
        except (pymysql.MySQLError, MalformedTradingItemId, ValueError) as error:
            raise PersistenceError(error) from error

    @staticmethod
    def _to_item(row: tuple[str, str, datetime]) -> SubscribedTradingItem:
        code, trading_item_id, added_at = row
        return SubscribedTradingItem.subscribed(
            EodhdCode(code), TradingItemId(trading_item_id), added_at.replace(tzinfo=UTC)
        )
