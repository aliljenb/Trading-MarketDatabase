# Trading-MarketDatabase

A local Market Database that gives your trading apps price data without each app calling an
external data provider. It stays in sync with the central `TradingItemStore` through
`tis-client`.

## Subscription desktop app

A PySide6 desktop app manages the list of codes (Subscribed Trading Items) that the Market
Database follows. It keeps the Market Database's Subscription in the `TradingItemStore`
matching that list.

### Requirements

- Python 3.12 or later
- A MySQL 8.0.19+ server (InnoDB) and an empty database for the Market Database. The app
  creates its own tables.
- Access to the `TradingItemStore` and a subscription name registered there.

### Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` installs `tis-client` from its private Git repository over SSH, so your
SSH key needs access to it.

### Configure

The app reads five environment variables. Only the last one has a default.

| Variable | Meaning |
|----------|---------|
| `MARKET_DB_MYSQL_URL` | `mysql+pymysql://user:password@host[:port]/database` |
| `TIS_BASE_URL` | Base URL of the `TradingItemStore` |
| `TIS_API_KEY` | API key for the `TradingItemStore` |
| `TIS_SUBSCRIPTION` | Name of the Market Database's subscription in the store |
| `TIS_SINK_TABLE_PREFIX` | Prefix of the price-data tables. Default: `tis_`. Must match the prefix the sync uses |

If a required variable is missing or empty, the app names it in a dialog and exits with
code 1.

### Run

```bash
PYTHONPATH=src python -m market_database.api.desktop
```

"Sync now" is disabled and shows "Sync not configured" until the `store-sync-integration`
feature is built.

## Development

```bash
pip install -r requirements-dev.txt
pytest                          # unit tests; integration tests are skipped
ruff check . && ruff format .
mypy
```

Integration tests need a MySQL server. Set `MARKET_DB_TEST_MYSQL_URL` to a **dedicated test
database whose name contains `test`**. The tests drop `subscribed_trading_items`, `sync_runs`
and every table starting with `tist_` in that database before and after each test.
