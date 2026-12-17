"""Opens MySQL connections from a `mysql+pymysql://` URL."""

from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

import pymysql

SCHEME = "mysql+pymysql"
DEFAULT_PORT = 3306


class InvalidDatabaseUrl(ValueError):
    """The URL is not a usable `mysql+pymysql://user:pass@host[:port]/db`."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Invalid database URL: {reason}")


@dataclass(frozen=True)
class ConnectionParameters:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    database: str


def parse_url(url: str) -> ConnectionParameters:
    parts = urlsplit(url)
    if parts.scheme != SCHEME:
        raise InvalidDatabaseUrl(f"the scheme must be {SCHEME}")
    if not parts.hostname:
        raise InvalidDatabaseUrl("the host is missing")
    database = parts.path.lstrip("/")
    if not database:
        raise InvalidDatabaseUrl("the database name is missing")
    try:
        port = parts.port or DEFAULT_PORT
    except ValueError as error:
        raise InvalidDatabaseUrl("the port is not a number") from error
    return ConnectionParameters(
        host=parts.hostname,
        port=port,
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
        database=database,
    )


class ConnectionFactory:
    """Builds connections on demand. Nothing connects until `open()`."""

    def __init__(self, url: str) -> None:
        self._parameters = parse_url(url)

    def open(self) -> pymysql.connections.Connection:
        p = self._parameters
        return pymysql.connect(
            host=p.host,
            port=p.port,
            user=p.user,
            password=p.password,
            database=p.database,
            charset="utf8mb4",
            autocommit=False,
        )
