# Design: local-market-data

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## Overview

A read-only Python library, the **price data reader**, lets the trader's
other apps read price data from the Market Database's MySQL database.
Another app imports it from `market_database.api.reader`, opens it with
`open_price_data_reader()`, and calls three reads:

- `trading_items()` (Story 1)
- `adjusted_bars(code, start, end, mode)` (Story 2)
- `corporate_actions(code)` (Story 3)

Nothing else is offered, so the reader cannot change data (Story 4).

The reader looks up codes in the **internal list** through the existing
`SubscribedTradingItemRepository` (`subscription`). It reads price data
from the `tis-client` MySQL sink through `tis-client`'s public
`ReplicaReads` (`read_trading_items`, `read_bars`, `read_actions`,
`item_versions`). The sink is opened with `auto_migrate=False`, so the
reader never creates or changes tables. Adjustment is done by `tis-client`'s
`adjust()`, which works in exact `Decimal`s.

Three points decide most of the design:

- **One data state per read (Story 2).** An adjusted-bars read takes the
  item's `ItemVersion`, reads all of its bars and corporate actions, then
  takes the version again. If the version changed, a Sync Run committed in
  between, and the read starts over. After 3 attempts it raises
  **data unavailable**. This is the pattern `tis-client` documents for
  `ReplicaReads`.
- **Adjust over the full history, then cut to the range (Story 2).**
  `adjust()` adjusts as of the last bar it is given. A total-return factor
  also needs the close before each ex-date. So the reader adjusts the
  item's whole stored history and then keeps only the requested range.
  That makes the **adjustment basis** the latest bar held, and the same
  date gets the same price whatever range is asked for.
- **Latest bar date per code (Story 1).** `ReplicaReads` has no such read,
  and reading every bar of up to 2,000 codes is too slow. One adapter
  runs a single `SELECT trading_item_id, MAX(date) … GROUP BY` on the
  sink's live bars table. It runs only after the sink's schema-version
  check has passed. This is the reader's only direct SQL on a sink table.

## Domain Model

> Pure business logic. Zero framework/infra imports. Lives under
> `src/market_database/domain/<aggregate_name>/`.

- Bounded context: **Price Data Access** (new; see
  `docs/domain/bounded-contexts.md`). It reads the internal list of
  **Subscription Management**, the latest succeeded Sync Run of
  **Store Sync**, and the sink that Store Sync writes. It changes none of
  them.
- New/changed aggregates: **none.** This feature only reads, so it has no
  write invariants and no consistency boundary to protect. Its concepts
  are value objects. It reuses the `SubscribedTradingItem` entity, the
  `EodhdCode` and `TradingItemId` value objects, and
  `MalformedEodhdCode` and `PersistenceError` from
  `domain/subscribed_trading_item/`, without changing them.
- New domain events: none. Nothing happens; the reader only reads.
- Repository interface changes: none. New non-repository ports
  `PriceDataSource` and `PriceAdjuster`. **Changed port:**
  `SyncStatusReader` (`domain/sync_run/sync_status_reader.py`) gets
  `latest_succeeded()`.

### Aggregates

None (see above).

### Entities

None new. `SubscribedTradingItem` is reused to turn a code into its
Trading Item ID.

### Value Objects

All of these live in `domain/price_data/value_objects.py` and are frozen
dataclasses or enums.

| Value Object | Attributes | Validation rules |
|--------------|------------|-------------------|
| `AdjustmentMode` | enum: `SPLIT = "split"`, `TOTAL_RETURN = "total_return"` | `AdjustmentMode.parse(raw: str)` accepts exactly these two values and raises `InvalidPriceDataRequest` otherwise, naming the value. `applies_dividends` is `True` only for `TOTAL_RETURN`. |
| `DateRange` | `start: date`, `end: date` | Both bounds are inclusive. `start > end` raises `InvalidPriceDataRequest` naming both dates. `contains(day) -> bool`. |
| `DailyBar` | `date: date`, `open`, `high`, `low`, `close: Decimal`, `volume: int`, `provisional: bool` | Prices are `Decimal`, never `float` (Story 2: exact decimal prices). `volume >= 0`. A **provisional** bar is the current session's bar, which the `TradingItemStore` hasn't finalised yet. It is kept and flagged, never dropped, and only the last bar of a history can be provisional. |
| `Split` | `ex_date: date`, `ratio_from: int`, `ratio_to: int` | Both ratio parts are `> 0`. |
| `Dividend` | `ex_date: date`, `amount: Decimal`, `currency: str` | `amount >= 0`. `currency` is 3 uppercase letters. |
| `CorporateAction` | type alias `Split \| Dividend` | none |
| `StoredItemFacts` | `name: str`, `currency: str`, `latest_bar_date: date \| None` | What the sink holds for one Trading Item (Story 1). |
| `PriceHistory` | `code: EodhdCode`, `currency: str \| None`, `bars: tuple[DailyBar, ...]`, `actions: tuple[CorporateAction, ...]` | All bars held for one item, read from **one** data state, in ascending date order with no repeated date. Actions are ordered by ex-date. `currency` is `None` only when the sink doesn't hold the item yet, and then `bars` and `actions` are empty. `adjustment_basis` is the last bar's date, or `None` with no bars. |
| `AdjustedBarSeries` | `code: EodhdCode`, `mode: AdjustmentMode`, `adjustment_basis: date \| None`, `bars: tuple[DailyBar, ...]` | Ascending by date. `within(range: DateRange) -> AdjustedBarSeries` keeps the bars inside the range **and keeps the same `adjustment_basis`** (Story 2). An empty result is valid. |

### Domain Events

None.

### Domain Exceptions

These live in `domain/price_data/exceptions.py`. They make up the
reader's public error contract (Story 5), so adapters raise them directly,
the same way `subscription` adapters raise `PersistenceError` and
`TradingItemStoreError`.

| Exception | Raised when |
|-----------|-------------|
| `PriceDataReaderError` | Base class of all of the below; never raised itself (Story 5: one common type). |
| `CodeNotInInternalList(code)` | The normalised code is not in the internal list, including a malformed code, which can never be listed. The message names the code. |
| `InvalidPriceDataRequest(problem)` | A start date after the end date, or an unknown mode. The message names the problem. |
| `UnsupportedDividendCurrency(code, currency)` | A `total_return` read finds a dividend whose currency isn't the item's (Story 2). The message names both. |
| `ReaderConfigurationMissing(setting)` | No MySQL URL was passed in code and `MARKET_DB_MYSQL_URL` is unset or empty. The message names `MARKET_DB_MYSQL_URL`. |
| `PriceDataUnavailable(reason)` | The cause is one of: MySQL unreachable, credentials rejected, internal-list or sink tables missing or at another schema version, the data kept changing over 3 read attempts, or stored data that `adjust()` refuses (see Infrastructure). The message never contains a URL or password. |

### Repository Interfaces (ports)

All ports are `typing.Protocol` classes. Every method raises
`PriceDataUnavailable`, besides the errors listed for it.

- `PriceDataSource` (`domain/price_data/price_data_source.py`), reads the
  local copy of price data:
  - `item_facts(ids: Collection[TradingItemId]) -> Mapping[TradingItemId,
    StoredItemFacts]`. An id that the sink doesn't hold is left out.
  - `price_history(item: SubscribedTradingItem) -> PriceHistory`. The
    result comes from one data state. For an item the sink doesn't hold,
    it returns an empty history with `currency=None`.
  - `corporate_actions(trading_item_id: TradingItemId) ->
    tuple[CorporateAction, ...]`, ordered by ex-date.
- `PriceAdjuster` (`domain/price_data/price_adjuster.py`):
  `adjust(history: PriceHistory, mode: AdjustmentMode) ->
  AdjustedBarSeries` adjusts as of `history.adjustment_basis`. It raises
  `UnsupportedDividendCurrency`, but only in `TOTAL_RETURN` mode.
- **Changed:** `SyncStatusReader` (`domain/sync_run/sync_status_reader.py`)
  gets `latest_succeeded() -> SyncRunSnapshot | None`, the latest run in
  state `SUCCEEDED`. `store-sync-integration` implements it. Until then
  `UnavailableSyncStatusReader.latest_succeeded()` returns `None`.
- **Reused unchanged:** `SubscribedTradingItemRepository`. Only
  `list_all()` and `get(code)` are used. Its `PersistenceError` is
  translated into `PriceDataUnavailable` in the application layer.

## Application Layer (Use Cases)

> Orchestrates domain objects. No framework code. Lives under
> `src/market_database/application/price_data/`.

- Use cases: list held Trading Items, read adjusted bars, read corporate
  actions.

### Commands (write use cases)

None. The reader is read-only (Story 4).

### Queries (read use cases)

| Query | Input | Output DTO |
|-------|-------|------------|
| `ListHeldTradingItems` (`queries.py`) | none | `PriceDataOverviewDto`. Steps: `repository.list_all()` (already sorted by code), `source.item_facts(ids)`, `sync_status.latest_succeeded()`. Each code gets its facts, or `None` for name, currency and date when the sink doesn't hold it yet. Name and currency come from synced data, so they stay `None` until the first Sync Run loads the code (settled in design, 2026-12-16). The latest bar date may be a provisional day. |
| `ReadAdjustedBars` (`queries.py`) | `code: str`, `start: date`, `end: date`, `mode: str` | `AdjustedBarsDto`. Order: `AdjustmentMode.parse(mode)`, `DateRange(start, end)`, `lookup.find(code)`, `source.price_history(item)`, `adjuster.adjust(history, mode).within(range)`. The two parses come first, so an invalid request is raised before the database is contacted. |
| `ReadCorporateActions` (`queries.py`) | `code: str` | `list[SplitDto \| DividendDto]` ordered by ex-date. Steps: `lookup.find(code)`, then `source.corporate_actions(item.trading_item_id)`. |

Helper (not a use case):

- `InternalListLookup` (`internal_list_lookup.py`): `find(raw: str) ->
  SubscribedTradingItem`.
  - It parses with `EodhdCode.parse`. `MalformedEodhdCode` becomes
    `CodeNotInInternalList` with the normalised input.
  - It then calls `repository.get(code)`. A `None` result becomes
    `CodeNotInInternalList`.
  - A `PersistenceError` becomes `PriceDataUnavailable`.

`ListHeldTradingItems` translates `PersistenceError` the same way.

`errors.py` re-exports the six domain exceptions so that `api/` never
imports `domain/`, as the layering rule requires.

### DTOs

These are frozen dataclasses in `application/price_data/dto.py`.

- `HeldTradingItemDto(code: str, name: str | None, currency: str | None,
  latest_bar_date: date | None)`
- `PriceDataOverviewDto(items: tuple[HeldTradingItemDto, ...],
  last_succeeded_sync_at: datetime | None)`. The time is UTC and tz-aware.
- `DailyBarDto(date: date, open: Decimal, high: Decimal, low: Decimal,
  close: Decimal, volume: int, provisional: bool)`. Apps that want final
  data only drop rows with `provisional=True`.
- `AdjustedBarsDto(code: str, mode: str, adjustment_basis: date | None,
  bars: tuple[DailyBarDto, ...])`
- `SplitDto(ex_date: date, ratio_from: int, ratio_to: int)`
- `DividendDto(ex_date: date, amount: Decimal, currency: str)`

## Infrastructure

> Everything that talks to the outside world. Lives under
> `src/market_database/infrastructure/`.

### Persistence

- **No new tables and no DDL.** The reader opens
  `MySqlSink(url, table_prefix=prefix, auto_migrate=False)`. Missing sink
  tables then raise `SinkSchemaMismatch` instead of being created. The
  internal-list table is read through the existing repository, and
  `ensure_schema` is **not** called.
- **Connections:**
  - The internal list and the latest-bar-date query use the existing
    `ConnectionFactory` (`infrastructure/db/connection.py`), built from the
    reader's URL.
  - The sink manages its own connections. They are autocommit and READ
    COMMITTED, with one connection per thread.
- **Settings** (`infrastructure/reader_settings.py`, `ReaderSettings`): a
  frozen dataclass of `mysql_url` and `table_prefix`.
  `ReaderSettings.resolve(mysql_url: str | None, table_prefix: str | None,
  environ: Mapping[str, str]) -> ReaderSettings` works like this:
  - A non-empty argument is used before the environment variable (Story 4).
  - The URL comes from `MARKET_DB_MYSQL_URL`. If it is unset or empty,
    `ReaderConfigurationMissing("MARKET_DB_MYSQL_URL")` is raised.
  - The prefix comes from `TIS_SINK_TABLE_PREFIX`, with default `tis_`.
  - It reads no `TIS_BASE_URL`, `TIS_API_KEY` or `TIS_SUBSCRIPTION`.
  - It does no I/O.

  The desktop app's `Settings` is not reused, because it needs those
  `TradingItemStore` settings.

### Repository Implementations (adapters)

| Adapter | Implements | Notes |
|---------|-----------|-------|
| `TisPriceDataSource` (`infrastructure/tis/price_data_source.py`) | `PriceDataSource` | See the subsections below the table. |
| `SinkLatestBarDates` (`infrastructure/tis/sink_latest_bar_dates.py`) | (used by `TisPriceDataSource`) | `latest(ids) -> dict[str, date]` runs `SELECT trading_item_id, MAX(date) FROM {prefix}bars WHERE trading_item_id IN (…) GROUP BY trading_item_id` in chunks of 1,000 ids, over `ConnectionFactory`. It uses the bars primary key `(trading_item_id, date)`. The table name is built from the validated prefix. Provisional bars count, the same as in `price_history`. This is the only SQL on a `tis-client` table; it depends on sink schema version 4. PyMySQL errors become `PriceDataUnavailable`. |
| `TisPriceAdjuster` (`infrastructure/tis/price_adjuster.py`) | `PriceAdjuster` | See the subsections below the table. |
| `MySqlSubscribedTradingItemRepository` | `SubscribedTradingItemRepository` | Existing (`subscription`), reused as is. |
| `UnavailableSyncStatusReader` (`infrastructure/sync_run/unavailable.py`) | `SyncStatusReader` | Existing. It gains `latest_succeeded() -> None`. |

#### `TisPriceDataSource`

It wraps a `tis-client` `ReplicaReads`: a `MySqlSink` in production, a
`MemorySink` in unit tests. It also uses `SinkLatestBarDates`.

- **`item_facts`:** calls `read_trading_items()`, which also runs the
  schema check. It keeps only the requested ids, frozen items included,
  then adds `latest_bar_date` from `SinkLatestBarDates`.
- **`price_history`:** up to `MAX_ATTEMPTS = 3` attempts, each doing:
  1. `v1 = item_versions([id])`
  2. `read_bars([id], date(1000, 1, 1), date(9999, 12, 31))`, which is
     the full MySQL `DATE` range
  3. `read_actions([id])`
  4. the item's currency from `read_trading_items()`
  5. `v2 = item_versions([id])`

  If `v1 == v2`, it returns the `PriceHistory`. If every attempt sees a
  change, it raises `PriceDataUnavailable("price data changed during the
  read; try again")`.

  `StoredBar` and `StoredAction` become `DailyBar`, `Split` and `Dividend`.
  Provisional bars are included, as `read_bars` returns them, with
  `StoredBar.provisional` copied to `DailyBar.provisional`.
- **`corporate_actions`:** `read_actions([id])`.
- **Errors:** every `tis_client` `SinkError` becomes
  `PriceDataUnavailable(str(exc))`. `tis-client` guarantees that its
  messages contain no URL or password. `SinkSchemaMismatch` gets the
  reason "price data tables are missing or at another schema version; run
  a Sync Run first".

#### `TisPriceAdjuster`

- **Pure computation, no I/O.** It wraps each `DailyBar` and action in
  small adapter objects that satisfy `tis-client`'s `PriceBar` and
  `PriceAction`. `trading_item_id` is the code, `provisional` is the
  bar's own flag (carried back from `AdjustedBar.provisional`), and
  `action_id` is a positional id. It then calls
  `adjust(bars, actions, mode.value, currency=history.currency)` with no
  `fx`, so currency conversion stays out of scope.
- **Split mode never fails on currency.** `adjust()` only resolves
  dividend amounts when the mode applies dividends.
- **Error mapping:**
  - `AdjustmentError` with `CURRENCY_MISMATCH` becomes
    `UnsupportedDividendCurrency(code, currency)`. The currency is taken
    from the first dividend in effect whose currency differs from the
    item's.
  - Any other `AdjustmentError` becomes `PriceDataUnavailable` naming the
    code and the reason, because the stored data cannot be adjusted.
- `AdjustmentWarning`s (for example, a dividend with no prior bar) are
  dropped.

## API Layer

> Lives under `src/market_database/api/reader/`. This is a Python library
> facade, not an HTTP API (HTTP is out of scope).

### Endpoints

| Method | Path | Command/Query used | Request schema | Response schema |
|--------|------|---------------------|------------------|-------------------|
| n/a | n/a | n/a | n/a | n/a |

The public surface is `api/reader/__init__.py`, which re-exports the
facade, the opener, the DTOs and the errors:

```python
from market_database.api.reader import open_price_data_reader

with open_price_data_reader() as reader:          # or mysql_url=…, table_prefix=…
    overview = reader.trading_items()             # PriceDataOverviewDto
    bars = reader.adjusted_bars("AAPL.US", date(2016, 1, 1), date(2025, 12, 31), "total_return")
    actions = reader.corporate_actions("AAPL.US")
```

- `open_price_data_reader(mysql_url: str | None = None, table_prefix: str
  | None = None) -> PriceDataReader` is in `api/reader/composition.py`.
  - It resolves `ReaderSettings` from `os.environ` first, so
    `ReaderConfigurationMissing` is raised before any connection.
  - It then builds the sink, the repository, `SinkLatestBarDates`, the
    adapters, the lookup and the three queries.
  - Neither `MySqlSink` nor `ConnectionFactory` connects when it is
    built, so the first database contact happens on the first read.
- `PriceDataReader` (`api/reader/price_data_reader.py`) is a facade with
  exactly `trading_items()`, `adjusted_bars(...)`, `corporate_actions(...)`
  and `close()`, plus `__enter__` and `__exit__`. It only forwards to the
  queries. There are no write methods (Story 4). One instance per thread
  is the supported use _(assumption)_.

## Frontend Design

None. This feature has no UI.

### Components

| Component | Responsibility | Consumes (API/state) |
|-----------|-----------------|------------------------|
| n/a | n/a | n/a |

### State management

None. The reader keeps no cache. Every call reads the current committed
data.

## Single Responsibility Check

| Module/Class | Single responsibility |
|---------------|-------------------------|
| `AdjustmentMode` | Names the two supported adjustment modes. |
| `DateRange` | Represents a valid inclusive date range. |
| `DailyBar` | Represents one trading day's bar. |
| `Split` / `Dividend` | Each represents one kind of corporate action. |
| `StoredItemFacts` | Describes what the local copy holds for one Trading Item. |
| `PriceHistory` | Holds one Trading Item's stored price data from one data state. |
| `AdjustedBarSeries` | Holds adjusted bars together with their adjustment basis. |
| `price_data/exceptions.py` | Declares the reader's error contract. |
| `PriceDataSource` | Port for reading the local copy of price data. |
| `PriceAdjuster` | Port for adjusting a price history. |
| `SyncStatusReader` (changed) | Port for reading recorded Sync Runs. |
| `InternalListLookup` | Turns raw code input into a listed Subscribed Trading Item. |
| `ListHeldTradingItems` | Returns the overview of held Trading Items (Story 1). |
| `ReadAdjustedBars` | Returns one code's adjusted bars within a date range (Story 2). |
| `ReadCorporateActions` | Returns one code's corporate actions (Story 3). |
| `application/price_data/errors.py` | Re-exports the error contract for the API layer. |
| `application/price_data/dto.py` | Declares the data that leaves the application layer. |
| `ReaderSettings` | Resolves the reader's connection settings. |
| `TisPriceDataSource` | Translates `PriceDataSource` reads to `tis-client` replica reads. |
| `SinkLatestBarDates` | Queries the latest stored bar date per Trading Item. |
| `TisPriceAdjuster` | Translates `PriceAdjuster` calls to `tis-client`'s `adjust()`. |
| `api/reader/composition.py` | Builds a reader's object graph. |
| `PriceDataReader` | Exposes the three reads to other apps. |

## Testing Strategy

Tests mirror `src/` under `tests/market_database/…`.

- **Domain** (pure, no mocks):
  - `AdjustmentMode.parse` with both valid values and invalid ones
  - `DateRange` with equal bounds and with start after end
  - `Split` and `Dividend` validation
  - `PriceHistory.adjustment_basis` (with bars, and with none)
  - `AdjustedBarSeries.within`: an inner range, a range with no bars, and
    the basis kept
- **Infrastructure without a database:**
  - `TisPriceAdjuster` is pure, so its tests are unit tests:
    - split adjustment and total-return adjustment against
      `tis_client.testing.adjustment_fixtures`
    - a foreign dividend: an error in `total_return`, but not in `split`
    - an action after the end date still changes earlier prices
    - the same date gives the same price for two different ranges
    - a provisional last bar keeps its flag after adjustment and sets
      the adjustment basis
  - `TisPriceDataSource` over `tis_client`'s `MemorySink`, with
    `SinkLatestBarDates` faked:
    - mapping of bars and actions
    - an item the sink doesn't hold
    - the version-retry loop, using a sink wrapper that bumps the version
      between reads, both once (succeeds) and every time
      (`PriceDataUnavailable` after 3 attempts)
    - `SinkError` mapping
  - `ReaderSettings`:
    - argument over environment
    - prefix default
    - unset or empty URL gives `ReaderConfigurationMissing`
    - no `TIS_*` settings needed
- **Application:** in-memory fakes for the repository, `PriceDataSource`
  and `SyncStatusReader`, with the real `TisPriceAdjuster`. Cases:
  - Story 1: sort order, a not-yet-synced code, never succeeded, and the
    latest succeeded run
  - each Story 5 error
  - an invalid mode or range is raised before any port is called
  - `PersistenceError` becomes `PriceDataUnavailable`
- **Infrastructure integration** (`@pytest.mark.integration`,
  `MARKET_DB_TEST_MYSQL_URL`). Sink data is written with
  `MySqlSink.transaction()`. Cases:
  - `SinkLatestBarDates` against real sink tables. This guards the one
    direct SQL query against `tis-client` schema changes.
  - an empty database, with no sink tables and no internal-list table:
    `PriceDataUnavailable`, and **no tables are created**
  - wrong password: `PriceDataUnavailable`, and the message doesn't
    contain the password
  - unreachable port: `PriceDataUnavailable`
  - **Performance (Story 2):** 2,500 bars and 40 actions. After one
    warm-up read, `adjusted_bars` in `total_return` mode for 10 years
    takes under 1 s.
- **API:**
  - `open_price_data_reader` with no URL raises
    `ReaderConfigurationMissing` and opens no connection (checked with a
    spy `ConnectionFactory`)
  - the public methods of `PriceDataReader` are exactly the four read and
    close methods (Story 4)
  - an end-to-end smoke test over the integration database
- **UI:** none, so Playwright and `pytest-qt` don't apply.

## Open Questions / Risks

- [x] **Story 1, codes not yet synced** (settled in design, 2026-12-16).
      Such a code is listed with `name`, `currency` and `latest_bar_date`
      all `None`, because name and currency come from synced data. The
      requirements are unchanged.
- [x] **Provisional bars** (2026-12-16). They are included and flagged:
      `DailyBar.provisional` and `DailyBarDto.provisional`. The adjustment
      basis and the latest bar date can therefore be a provisional day, so
      the result can change again in the same session. Apps that want
      final data only drop flagged rows.
- [x] **`SyncStatusReader.latest_succeeded()`** is in the approved
      `subscription` and `store-sync-integration` designs.
- [x] **`tis-client` pinned to `>=0.18,<0.19`** (decided in
      `store-sync-integration`, 2026-12-16). This covers
      `SinkLatestBarDates`' dependency on sink schema version 4. An upgrade
      means raising the bound and running the sink-schema integration
      test. `tech.md` and `pyproject.toml` get the pin in the first
      implementation task.
- [ ] **Sequencing.** `subscription` is implemented first. This feature
      reuses `EodhdCode`, `TradingItemId`, `SubscribedTradingItem`,
      `MalformedEodhdCode`, `PersistenceError`, the repository and its
      MySQL adapter, `ConnectionFactory`, `SyncStatusReader`,
      `SyncRunSnapshot` and `UnavailableSyncStatusReader`.
      `store-sync-integration` provides the real
      `RecordedSyncStatusReader`. `tasks.md` handles the ordering.
- [ ] **Accepted risk: full-history reads.** Story 2 reads and adjusts the
      whole stored history, then cuts it to the range. 10 years is well
      within 1 s. Much longer histories cost more, but no target covers
      them.
- [ ] **Remaining assumptions (non-blocking):**
  - 3 read attempts before `PriceDataUnavailable`
  - one `PriceDataReader` per thread
