"""Builds the `tis-client` MySQL sink shared with the sync."""

from tis_client.sinks.mysql import MySqlSink

from market_database.infrastructure.settings import Settings


def build_sink(settings: Settings) -> MySqlSink:
    """The sink for the configured URL and table prefix. Does no I/O until first used."""
    return MySqlSink(settings.mysql_url, table_prefix=settings.table_prefix)
