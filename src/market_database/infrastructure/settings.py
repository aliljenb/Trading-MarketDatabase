"""Runtime configuration, read from the environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

DEFAULT_TABLE_PREFIX = "tis_"

MYSQL_URL = "MARKET_DB_MYSQL_URL"
TIS_BASE_URL = "TIS_BASE_URL"
TIS_API_KEY = "TIS_API_KEY"
TIS_SUBSCRIPTION = "TIS_SUBSCRIPTION"
TIS_SINK_TABLE_PREFIX = "TIS_SINK_TABLE_PREFIX"


class MissingSetting(Exception):
    """A required setting is unset or empty. The message names it, never a value."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"Missing required setting: {name}")


@dataclass(frozen=True)
class Settings:
    """Everything the app needs from its environment. Secrets stay out of `repr`."""

    mysql_url: str = field(repr=False)
    tis_base_url: str
    tis_api_key: str = field(repr=False)
    tis_subscription: str
    table_prefix: str = DEFAULT_TABLE_PREFIX

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Read the settings. Does no I/O; raises `MissingSetting` for the first gap."""
        env = os.environ if environ is None else environ

        def required(name: str) -> str:
            value = env.get(name, "").strip()
            if not value:
                raise MissingSetting(name)
            return value

        return cls(
            mysql_url=required(MYSQL_URL),
            tis_base_url=required(TIS_BASE_URL),
            tis_api_key=required(TIS_API_KEY),
            tis_subscription=required(TIS_SUBSCRIPTION),
            table_prefix=env.get(TIS_SINK_TABLE_PREFIX, "").strip() or DEFAULT_TABLE_PREFIX,
        )
