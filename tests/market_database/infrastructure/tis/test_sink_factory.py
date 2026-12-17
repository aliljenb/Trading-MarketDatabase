import pytest
from tis_client.sinks import SinkConfigurationError
from tis_client.sinks.mysql import MySqlSink

from market_database.infrastructure.settings import Settings
from market_database.infrastructure.tis.sink_factory import build_sink


def settings(prefix: str) -> Settings:
    return Settings(
        mysql_url="mysql+pymysql://u:p@192.0.2.1:1/db",
        tis_base_url="https://tis.example",
        tis_api_key="k",
        tis_subscription="market-database",
        table_prefix=prefix,
    )


def test_returns_a_mysql_sink_without_connecting() -> None:
    # The address is unroutable; building must not try to reach it.
    assert isinstance(build_sink(settings("tist_")), MySqlSink)


def test_an_invalid_prefix_is_a_configuration_error() -> None:
    with pytest.raises(SinkConfigurationError):
        build_sink(settings("Not Valid!"))
