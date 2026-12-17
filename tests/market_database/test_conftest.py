import pytest


def test_mysql_url_fixture_skips_when_unset(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MARKET_DB_TEST_MYSQL_URL", raising=False)
    with pytest.raises(pytest.skip.Exception):
        request.getfixturevalue("mysql_url")


def test_table_prefix_fixture(table_prefix: str) -> None:
    assert table_prefix == "tist_"


def test_mysql_url_fixture_refuses_a_database_that_is_not_a_test_database(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MARKET_DB_TEST_MYSQL_URL", "mysql+pymysql://u:p@localhost/market")
    with pytest.raises(pytest.fail.Exception, match="must contain 'test'"):
        request.getfixturevalue("mysql_url")


def test_mysql_url_fixture_accepts_a_test_database(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "mysql+pymysql://u:p@localhost/market_test"
    monkeypatch.setenv("MARKET_DB_TEST_MYSQL_URL", url)
    assert request.getfixturevalue("mysql_url") == url
