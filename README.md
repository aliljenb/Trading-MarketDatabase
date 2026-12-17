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

For a new machine, follow the step-by-step guide in [docs/installation.md](docs/installation.md).
It also covers the MySQL user and the subscription. In short:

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

`.env.example` lists them all. Copy it to `sync.env`, which git ignores, and fill in your
values:

```bash
cp .env.example sync.env && chmod 600 sync.env
```

Nothing loads `sync.env` automatically. Load it in each new shell before you start the app or
the sync:

```bash
set -a && . ./sync.env && set +a
```

If a required variable is missing or empty, the app names it in a dialog and exits with
code 1.

### Run

```bash
PYTHONPATH=src python -m market_database.api.desktop
```

"Sync now" starts a Sync Run in the background. The status panel shows the latest run and the
last successful one. If you close the window during a run, the run is stopped and recorded as
failed with the error "Interrupted".

### Deleting codes

Each row has a **Delete** button that removes that one code. To delete several codes in one
action, tick their checkboxes (Shift+click a second checkbox to tick or untick the range
between them) and press **Delete selected**. The app lists every code and asks you to confirm.
There is no "select all". Each code is deleted on its own, and a progress bar and a summary
show which were deleted and which failed.

A code is deleted only while no sync runs. If a sync starts during the deletion, the codes
still waiting fail with "sync in progress". They stay selected, so you can press **Delete
selected** again when the sync has ended.

## Scheduled sync

One command runs one Sync Run and exits. It catches the local copy up with the
`TradingItemStore`, then verifies the last 3 months of price data and repairs what differs
(it rebuilds the copy when too much differs). Run it from cron or launchd.

```bash
PYTHONPATH=src python -m market_database.api.cli.sync
```

It reads the same five environment variables as the desktop app (see **Configure**). A
missing variable is named on stderr and the command exits before it touches anything.

It writes exactly two lines to stderr for a normal run, `Sync Run started (trigger=cron)` and
then `Sync Run succeeded` or `Sync Run failed: <reason>`. The API key is never written.

| Exit code | Meaning |
|-----------|---------|
| `0` | The run succeeded: the local copy is in sync and verified |
| `1` | The run failed, a setting is missing, the result could not be saved, or something unexpected went wrong |
| `2` | Skipped: another sync (the desktop app or another cron run) holds the sync lock |

Only one sync runs at a time. A skipped run (exit `2`) is normal when a run is still going.

### Example: crontab

Every weekday at 18:30, after the markets close. Cron doesn't load your shell's environment,
so this reads the settings from `sync.env` (see **Configure**). Keep the single quotes around
the values: the shell would otherwise act on characters such as `&`, `;`, `$` and spaces.
`set -a` passes the settings on to the command.

```cron
30 18 * * 1-5 cd /path/to/Trading-MarketDatabase && set -a && . ./sync.env && set +a && PYTHONPATH=src .venv/bin/python -m market_database.api.cli.sync 2>> sync.log
```

### Example: launchd (macOS)

Save as `~/Library/LaunchAgents/com.example.market-database-sync.plist`, then run
`launchctl load ~/Library/LaunchAgents/com.example.market-database-sync.plist`.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.example.market-database-sync</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/Trading-MarketDatabase/.venv/bin/python</string>
    <string>-m</string>
    <string>market_database.api.cli.sync</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/path/to/Trading-MarketDatabase</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PYTHONPATH</key>
    <string>src</string>
    <key>MARKET_DB_MYSQL_URL</key>
    <string>mysql+pymysql://user:password@localhost/market_database</string>
    <key>TIS_BASE_URL</key>
    <string>https://tis.example</string>
    <key>TIS_API_KEY</key>
    <string>your-api-key</string>
    <key>TIS_SUBSCRIPTION</key>
    <string>market-database</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>18</integer>
    <key>Minute</key>
    <integer>30</integer>
  </dict>
  <key>StandardErrorPath</key>
  <string>/path/to/Trading-MarketDatabase/sync.log</string>
</dict>
</plist>
```

## Read prices from your own app

[docs/reading-prices.md](docs/reading-prices.md) has a short Python script that reads daily prices
from the Market Database, and shows how to run it.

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
