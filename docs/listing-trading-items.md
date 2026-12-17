# List Trading Items

First, read `reading-prices.md`and make that one work.
Then try this code:

```python
"""List the trading items in the local Market Database: EODHD code and name."""

import sys

from tis_client.sinks import SinkError
from tis_client.sinks.mysql import MySqlSink

MARKET_DB_MYSQL_URL = 'mysql+pymysql://market_database:market_database@localhost:3306/market_database'
TIS_SINK_TABLE_PREFIX = "tis_"

def list_trading_items():
    # auto_migrate=False: never create or change tables, only read.
    with MySqlSink(
        MARKET_DB_MYSQL_URL,
        table_prefix=TIS_SINK_TABLE_PREFIX,
        auto_migrate=False,
    ) as db:
        items = [item for item in db.read_trading_items() if item.subscribed]
    return sorted(items, key=lambda item: item.market_code)


def main():
    try:
        items = list_trading_items()
    except SinkError as error:
        sys.exit(f"Could not read trading items: {error}")

    for item in items:
        print(f"{item.market_code:<15} {item.name}")
    print(f"\n{len(items)} trading items")


if __name__ == "__main__":
    main()
```

The output looks like this:

```text
AAPL.US         Apple Inc.
ERIC-B.ST       Telefonaktiebolaget LM Ericsson (publ)
VOLV-B.ST       AB Volvo (publ)
XLE.US          State Street® Energy Select Sector SPDR® ETF
XLF.US          Financial Select Sector SPDR® Fund
XLRE.US         The Real Estate Select Sector SPDR Fund
```
