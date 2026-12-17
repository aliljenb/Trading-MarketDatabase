import pytest

from market_database.infrastructure.settings import MissingSetting, Settings

FULL = {
    "MARKET_DB_MYSQL_URL": "mysql+pymysql://user:secret-pw@localhost/db",
    "TIS_BASE_URL": "https://tis.example",
    "TIS_API_KEY": "super-secret-key",
    "TIS_SUBSCRIPTION": "market-database",
    "TIS_SINK_TABLE_PREFIX": "mdb_",
}
REQUIRED = ["MARKET_DB_MYSQL_URL", "TIS_BASE_URL", "TIS_API_KEY", "TIS_SUBSCRIPTION"]


def test_all_set() -> None:
    settings = Settings.from_env(FULL)
    assert settings == Settings(
        mysql_url="mysql+pymysql://user:secret-pw@localhost/db",
        tis_base_url="https://tis.example",
        tis_api_key="super-secret-key",
        tis_subscription="market-database",
        table_prefix="mdb_",
    )


def test_the_prefix_has_a_default() -> None:
    env = {k: v for k, v in FULL.items() if k != "TIS_SINK_TABLE_PREFIX"}
    assert Settings.from_env(env).table_prefix == "tis_"
    assert Settings.from_env({**env, "TIS_SINK_TABLE_PREFIX": ""}).table_prefix == "tis_"


@pytest.mark.parametrize("name", REQUIRED)
def test_a_missing_variable_is_named(name: str) -> None:
    env = {k: v for k, v in FULL.items() if k != name}
    with pytest.raises(MissingSetting) as caught:
        Settings.from_env(env)
    assert caught.value.name == name
    assert name in str(caught.value)


@pytest.mark.parametrize("name", REQUIRED)
@pytest.mark.parametrize("blank", ["", "   "])
def test_an_empty_variable_is_named(name: str, blank: str) -> None:
    with pytest.raises(MissingSetting) as caught:
        Settings.from_env({**FULL, name: blank})
    assert caught.value.name == name


def test_secret_values_never_appear_in_messages_or_repr() -> None:
    env = {**FULL, "TIS_SUBSCRIPTION": ""}
    with pytest.raises(MissingSetting) as caught:
        Settings.from_env(env)
    for text in (str(caught.value), repr(caught.value), repr(Settings.from_env(FULL))):
        assert "super-secret-key" not in text
        assert "secret-pw" not in text


def test_reads_the_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in FULL.items():
        monkeypatch.setenv(name, value)
    assert Settings.from_env().tis_subscription == "market-database"
