# Read prices from a Python app

How to read daily prices from the local Market Database in your own Python app. The app reads
from MySQL through `tis-client`, so it makes no calls to the `TradingItemStore` and needs no
API key.

## Before you start

- The Market Database is installed and at least one sync has succeeded. See
  [installation.md](installation.md).
- The code you want, such as `AAPL.US`, is in the list in the desktop app.
- Your app uses Python 3.12 or later.
- Your SSH key can read the private `Trading-TIS-Client` repository.

## 1. Install

In your app's own folder:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install "tis-client[mysql] @ git+ssh://git@github.com/aliljenb/Trading-TIS-Client.git@v0.18.0"
```

Use the same `tis-client` version as the Market Database's `requirements.txt`. Another version
may expect different tables.

## 2. Save the code

Save this as `read_prices.py`:

```python
"""Print the daily prices of one code from the local Market Database."""

import os
import sys
from datetime import date

from tis_client.price_adjustment import AdjustmentError, adjust
from tis_client.sinks import SinkError
from tis_client.sinks.mysql import MySqlSink


def read_prices(code, start, end, mode="split"):
    """Return the daily bars of `code` from `start` to `end`, both included."""
    url = os.environ["MARKET_DB_MYSQL_URL"]
    prefix = os.environ.get("TIS_SINK_TABLE_PREFIX") or "tis_"

    # auto_migrate=False: never create or change tables, only read.
    with MySqlSink(url, table_prefix=prefix, auto_migrate=False) as db:
        items = {i.market_code: i for i in db.read_trading_items() if i.subscribed}
        if code not in items:
            raise LookupError(f"{code} is not in the Market Database")
        item = items[code]

        # Adjust the whole history first, then cut it to the dates asked for.
        bars = db.read_bars([item.trading_item_id], date(1900, 1, 1), date(9999, 12, 31))
        actions = db.read_actions([item.trading_item_id])

    adjusted = adjust(bars, actions, mode, currency=item.currency).bars
    return [bar for bar in adjusted if start <= bar.date <= end]


def main():
    if len(sys.argv) != 4:
        sys.exit("Usage: python read_prices.py CODE START END")
    code = sys.argv[1].upper()
    start, end = date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])

    try:
        bars = read_prices(code, start, end)
    except (LookupError, SinkError, AdjustmentError) as error:
        sys.exit(f"Could not read prices: {error}")

    for bar in bars:
        note = "  (provisional)" if bar.provisional else ""
        print(f"{bar.date}  close {bar.close:>12.4f}  volume {bar.volume:>14,}{note}")
    print(f"{len(bars)} daily bars for {code}")


if __name__ == "__main__":
    main()
```

## 3. Run it

Set the database URL, then give a code, a start date and an end date:

```bash
export MARKET_DB_MYSQL_URL='mysql+pymysql://user:password@localhost:3306/market_database'
python read_prices.py AAPL.US 2026-12-14 2026-12-16
```

The URL is the one in the Market Database's settings. If those settings also have
`TIS_SINK_TABLE_PREFIX`, export that too.

The output looks like this:

```text
2026-12-14  close     332.6700  volume     46,800,344
2026-12-15  close     327.6800  volume     39,990,611
2026-12-16  close     326.5700  volume     53,950,178
3 daily bars for AAPL.US
```

## Use it in your own code

```python
from datetime import date

from read_prices import read_prices

bars = read_prices("AAPL.US", date(2026, 1, 1), date(2026, 12, 16), mode="total_return")
closes = [bar.close for bar in bars]
```

Each bar has `date`, `open`, `high`, `low`, `close`, `volume` and `provisional`. Prices are exact
`Decimal` values. Use `float(bar.close)` if a library needs floats.

`mode` decides how prices are adjusted:

| Mode | Prices are |
|------|------------|
| `split` (default here) | Adjusted for splits |
| `total_return` | Adjusted for splits and dividends |
| `none` | As traded, not adjusted |

## Good to know

- **Adjusted prices can change.** They are adjusted back from the latest bar, so a new split (or
  a new dividend, with `total_return`) changes the older prices. Read them again after a sync
  instead of saving them.
- **Provisional bars can change.** A bar with `provisional=True` is from a session that isn't
  final yet. Skip those bars if you only want final prices.
- **Avoid reading during a sync.** You can, but prices and splits are read one after the other,
  so a sync that saves in between can give a mixed result. Read again when it has finished.
- **Keep `auto_migrate=False`.** Without it, `tis-client` may create or change tables.
- **Consider a read-only MySQL user.** The code only needs `SELECT`. As a MySQL administrator:

  ```sql
  CREATE USER 'price_reader'@'localhost' IDENTIFIED BY 'choose-a-password';
  GRANT SELECT ON market_database.* TO 'price_reader'@'localhost';
  ```

## Troubleshooting

Each message comes after `Could not read prices:`, except the last one.

| What you see | What to do |
|--------------|------------|
| `'MARKET_DB_MYSQL_URL'` | The variable isn't set in this shell. See step 3 |
| `… is not in the Market Database` | Add the code in the desktop app, then run a sync |
| `… cannot connect (MySQL 2003)` | MySQL isn't running, or the host or port in the URL is wrong |
| `schema version is None, expected 4: run migrate()` | The price tables weren't found. Check the database name and `TIS_SINK_TABLE_PREFIX`, and that a sync has succeeded. Don't run `migrate()` |
| `currency_mismatch: …` | With `total_return`, a dividend is in another currency than the prices. Use `split` |
| `0 daily bars for …` | No prices are stored for those dates, for example a weekend |
