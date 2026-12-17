import pytest

from market_database.infrastructure.db.connection import (
    ConnectionFactory,
    InvalidDatabaseUrl,
    parse_url,
)


def test_parses_every_part() -> None:
    p = parse_url("mysql+pymysql://alice:pw@db.example:3307/market")
    assert (p.host, p.port, p.user, p.password, p.database) == (
        "db.example",
        3307,
        "alice",
        "pw",
        "market",
    )


def test_default_port_and_no_password() -> None:
    p = parse_url("mysql+pymysql://alice@localhost/market")
    assert (p.port, p.password) == (3306, "")


def test_special_characters_in_the_password_are_decoded() -> None:
    p = parse_url("mysql+pymysql://alice:p%40ss%2Fw%3Ard@localhost/market")
    assert p.password == "p@ss/w:rd"


@pytest.mark.parametrize(
    "url",
    [
        "mysql://alice@localhost/market",
        "postgresql://alice@localhost/market",
        "mysql+pymysql://alice@/market",
        "mysql+pymysql://alice@localhost",
        "mysql+pymysql://alice@localhost:abc/market",
        "not a url",
    ],
)
def test_bad_urls_are_rejected(url: str) -> None:
    with pytest.raises(InvalidDatabaseUrl):
        parse_url(url)


def test_the_password_is_not_in_errors_or_repr() -> None:
    with pytest.raises(InvalidDatabaseUrl) as caught:
        parse_url("mysql://alice:topsecret@localhost/market")
    assert "topsecret" not in str(caught.value)
    assert "topsecret" not in repr(parse_url("mysql+pymysql://alice:topsecret@localhost/m"))


def test_building_a_factory_does_not_connect() -> None:
    ConnectionFactory("mysql+pymysql://alice:pw@192.0.2.1:1/market")


@pytest.mark.integration
def test_open_runs_a_query(mysql_url: str) -> None:
    connection = ConnectionFactory(mysql_url).open()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            assert cursor.fetchone() == (1,)
    finally:
        connection.close()
