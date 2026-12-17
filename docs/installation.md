# Installation

How to install the Market Database on a new machine: the database, the desktop app and the
scheduled sync. The commands are for macOS and Linux. Run them from the project folder unless
the text says otherwise.

1. [Check what you need](#1-check-what-you-need)
2. [Get the code and install it](#2-get-the-code-and-install-it)
3. [Create the MySQL database](#3-create-the-mysql-database)
4. [Fill in the settings](#4-fill-in-the-settings)
5. [Create the subscription](#5-create-the-subscription)
6. [Add codes in the desktop app](#6-add-codes-in-the-desktop-app)
7. [Run the first sync](#7-run-the-first-sync)
8. [Schedule the sync](#8-schedule-the-sync)

## 1. Check what you need

| What | Details |
|------|---------|
| Python | 3.12 or later. Check with `python3.12 --version` |
| MySQL | 8.0.19 or later, with permission to create a database and a user. MariaDB is not supported |
| GitHub access | An SSH key that can read this repository and `Trading-TIS-Client`. Both are private |
| `TradingItemStore` | Its base URL, and an API key with the scopes `read`, `subscriptions:write` and `trading_items:request` |
| A desktop session | Only for the desktop app. The scheduled sync runs without one |

The operator of the `TradingItemStore` issues the API key and sees it only once, so save it in
a password manager.

## 2. Get the code and install it

```bash
git clone git@github.com:aliljenb/Trading-MarketDatabase.git
cd Trading-MarketDatabase
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Check that it worked:

```bash
PYTHONPATH=src python -c "import market_database.api.cli.sync; print('installed')"
```

## 3. Create the MySQL database

Sign in to MySQL as an administrator (`mysql -u root -p`) and run this with your own password:

```sql
CREATE DATABASE market_database CHARACTER SET utf8mb4;
CREATE USER 'market_database'@'localhost' IDENTIFIED BY 'choose-a-password';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER
  ON market_database.* TO 'market_database'@'localhost';
```

If MySQL runs on another machine, replace `localhost` with the host the app connects from.

Don't create any tables. The app and the sync create their own the first time they need them.
`DROP` and `ALTER` are needed because a full load fills new tables and then swaps them in.

## 4. Fill in the settings

```bash
cp .env.example sync.env && chmod 600 sync.env
```

Open `sync.env` and set these four. Keep the single quotes.

| Setting | Value |
|---------|-------|
| `MARKET_DB_MYSQL_URL` | `mysql+pymysql://market_database:<password>@localhost:3306/market_database` |
| `TIS_BASE_URL` | The store's base URL, starting with `https://` and without `/v1` |
| `TIS_API_KEY` | Your API key |
| `TIS_SUBSCRIPTION` | The name of your subscription, for example `market-database`: 2 to 63 lowercase letters, digits or `-`, starting with a letter |

Percent-encode special characters in the database password, for example `@` as `%40` and `/` as
`%2F`. Leave `TIS_SINK_TABLE_PREFIX` out unless you need a prefix other than `tis_`.

Nothing loads `sync.env` automatically. Load it now, and again in every new shell:

```bash
set -a && . ./sync.env && set +a
```

## 5. Create the subscription

The subscription must exist in the `TradingItemStore` before you can add codes to it. This
creates an empty one, and leaves it alone if it already exists:

```bash
python - <<'PY'
import os

from tis_client.client import NotFound, StoreClient

name = os.environ["TIS_SUBSCRIPTION"]
with StoreClient(
    os.environ["TIS_BASE_URL"],
    os.environ["TIS_API_KEY"],
    client_name="<your-client-name-in-trading-item-store>",
) as client:
    try:
        client.get_subscription(name)
        print(f"{name} already exists, nothing changed")
    except NotFound:
        client.put_subscription(name, [])
        print(f"{name} created")
PY
```

It also shows that the URL and the API key work.

> **Warning:** Don't create it with a plain `PUT` request without checking first. `PUT` replaces
> an existing subscription, and the store may delete the price data of items that nobody else
> subscribes to.

Give each Market Database its own subscription, not one that another app uses.

## 6. Run the desktop app and add codes

```bash
PYTHONPATH=src python -m market_database.api.desktop
```

Add codes one at a time with **Add**, or many at once with **Submit a file of codes...**. The
file is UTF-8 text with one code per line, such as `AAPL.US`, and at most 500 codes. While a
file is processed, a progress bar shows how many codes are done. A single add shows a moving
bar until the result appears.

If the `TradingItemStore` doesn't hold a code yet, the app asks it to onboard the code, which
needs the scope `trading_items:request`. This works for codes in the store's Symbols, on an
exchange and of an asset type the store supports. The code is added to your list at once, and
the store loads its price data in the background, so the data arrives with a later sync (step
7). The app reports a code the store refuses as unknown (not in its Symbols) or unsupported
(its exchange or asset type).

Requested codes use the store's quota for the external data provider: each code costs a few
calls once, and a few calls every trading day for as long as it stays. Request only what you
need.

On a machine without a desktop, run the app on another machine with the same settings.
`MARKET_DB_MYSQL_URL` must then point to the same database, and the MySQL user must be allowed
to connect from that machine.

## 7. Run the first sync

Click **Sync now** in the app. While a sync runs, the app shows a moving bar and the time
elapsed since it started. It doesn't show a percentage. A sync started by the scheduled
command shows up in the app within a few seconds. Or run:

```bash
PYTHONPATH=src python -m market_database.api.cli.sync; echo "exit code $?"
```

The first run loads the whole price history of your codes, so it takes longer than later runs.
It worked if you see this:

```text
Sync Run started (trigger=cron)
Sync Run succeeded
exit code 0
```

The app then shows the run as the latest successful one, and the price data is in the tables
that start with `tis_`.

## 8. Schedule the sync

Run the sync every weekday with cron or launchd. The README has an example for each, and lists
the exit codes: see [Scheduled sync](../README.md#scheduled-sync). The cron example reads the
`sync.env` you made in step 4.

## Upgrade

Close the desktop app and make sure that no sync is running. Then:

```bash
git pull
source .venv/bin/activate
pip install -r requirements.txt
```

Compare `.env.example` with your `sync.env` in case there are new settings, and run one sync by
hand as in step 7.

## Troubleshooting

| What you see | What to do |
|--------------|------------|
| `pip` fails with `Permission denied (publickey)` | Your SSH key can't read `Trading-TIS-Client`. Test the key with `ssh -T git@github.com`, and ask for access to the repository |
| `Missing required setting: …` | The setting is empty, or `sync.env` isn't loaded in this shell. See step 4 |
| `Sync Run failed: unexpected error (PersistenceError)` | MySQL refused the connection or a query. Check that it's running, and check the URL and the privileges. The desktop app shows the full error when it starts |
| `Sync Run failed: unexpected error (InvalidDatabaseUrl)` | `MARKET_DB_MYSQL_URL` must look like the one in step 4 |
| `'cryptography' package is required for …` | MySQL doesn't offer an encrypted connection. Turn on TLS in the MySQL server |
| `Market Database configuration error (privileges or schema version)` | The MySQL user lacks a privilege from step 3, the server is too old, or the tables come from another `tis-client` version |
| `TradingItemStore authentication failed` | The API key is wrong or revoked, or lacks a scope from step 1 |
| "The API key may not request trading items" in the app | The key lacks the scope `trading_items:request`. Ask the operator for a new key with `read`, `subscriptions:write` and `trading_items:request`, and put it in `TIS_API_KEY` for the app and the scheduled sync. Codes the store already holds can still be added |
| `TradingItemStore: Subscription or resource not found` | `TIS_SUBSCRIPTION` is misspelt or belongs to another API client, or step 5 was skipped |
| `TradingItemStore unreachable` | Check `TIS_BASE_URL` and the network |
| `Sync Run skipped: another sync holds the lock` | Another sync is running, so this is normal. Wait for it to finish |
