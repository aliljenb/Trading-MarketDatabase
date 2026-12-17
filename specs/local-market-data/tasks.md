# Tasks: local-market-data

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## How to use this file

Each task must name the exact file(s) and function/class/method it creates
or changes, and cite the design.md section it implements. Vague tasks
("wire up the backend") are not allowed — split them until each one is a
single, independently completable unit of work with a clear file target.

Conventions used below:

- **IDs.** Each implementation task has an ID (`D4`). Its test task has the
  same ID plus `t` (`D4t`) and comes right after it. Do both, then run the
  checks, then stop (one task pair at a time). IDs are local to this file.
  Tasks of the other features are written as `subscription D14` or
  `store-sync-integration A5`.
- **Checks after every pair:** `pytest`, `ruff check . && ruff format .`
  and `mypy`.
- **Paths.** `src/` means `src/market_database/`, and `tests/` means
  `tests/market_database/`. Tests mirror the source tree.
- **References.** `design §` names a section of
  `specs/local-market-data/design.md`. `Story n` names a story of
  `specs/local-market-data/requirements.md`.
- **Integration tests** are marked `@pytest.mark.integration`, need a MySQL
  8.0.19+ server, and read `MARKET_DB_TEST_MYSQL_URL` (`testing.md`).
- **No UI**, so neither Playwright nor `pytest-qt` applies.

## Prerequisite

`subscription` and then `store-sync-integration` are implemented first.
This feature reuses these tasks:

- **`subscription`:** S1–S4 (dependencies, tooling, MySQL test fixtures),
  D1 (`PersistenceError`, `MalformedEodhdCode`), D2 and D3 (`EodhdCode`,
  `TradingItemId`), D4 (`SubscribedTradingItem`), D8 (repository
  protocol), D11 and D14 (`SyncRunSnapshot`; `SyncStatusReader` with
  `latest_succeeded()`), F1 (`tests/fakes.py`), I3 (`ConnectionFactory`),
  I6 (`MySqlSubscribedTradingItemRepository`).
- **`store-sync-integration`:** A5 (`RecordedSyncStatusReader`), I2
  (`MySqlSyncRunRepository`) and I3 (`TisSyncLockProbe`), used by the
  reader's composition (R2).

## Clarifications (not in design.md)

The approved design leaves some points open or slightly off. These tasks
settle them. They can be back-ported into design.md through
`/spec-design local-market-data` if you want the design to say so.

1. **Packaging (your decision).** `pyproject.toml` gets a setuptools build
   (src layout), the core dependency `tis-client[mysql]>=0.18,<0.19`
   (all the reader needs) and extras `desktop` and `dev`. Other apps run
   `pip install /path/to/Trading-MarketDatabase` (tasks P1 and P2). This
   makes Story 4's "installing this project's package" literally true.
2. **`get_bars_for_checksum`, not `read_bars`.** The design names
   `read_bars` as part of `ReplicaReads`. In `tis-client` 0.18.0 it exists
   only on `MySqlSink` ("not part of the port") and not on `MemorySink`,
   which the unit tests use. `Sink.get_bars_for_checksum(id, from, to)` is
   a port method on both sinks and returns the same exact-`Decimal`
   `StoredBar`s (provisional included, ascending by date). `TisPriceDataSource`
   uses it, typed against a small local protocol of the four methods it
   calls.
3. **Configuration errors at construction.** A malformed MySQL URL
   (`ValueError`) or an invalid table prefix (`SinkConfigurationError`)
   would leak a non-reader error. `open_price_data_reader` turns both into
   `PriceDataUnavailable("invalid MySQL URL or table prefix")`, without
   repeating the URL (Story 5: every error derives from
   `PriceDataReaderError`).
4. **Internal value errors.** Violations of a value object's own rules
   (a float price, a repeated bar date, a provisional bar that isn't the
   last, …) raise `InvalidPriceDataValue`, a `ValueError` subclass in
   `exceptions.py` (`backend.md`: no bare `ValueError`). It is **not**
   part of the six-type public contract and is not re-exported.
   `TisPriceDataSource` turns it into
   `PriceDataUnavailable("stored price data is inconsistent")`.
5. **Sync status wiring.** The composition passes
   `RecordedSyncStatusReader(MySqlSyncRunRepository, TisSyncLockProbe(sink),
   now)` to `ListHeldTradingItems`. The reader only ever calls
   `latest_succeeded()`, so the probe never takes the lock and the reader
   writes nothing (a test checks that `latest()` is never called).
6. **Test helpers.** `tis-client` ships no helper for writing test data to
   a sink, so task F2 adds `seed_sink`. The version-change wrapper for the
   retry tests lives inside its test file.
7. **Reading a `succeeded` run's end time.** `last_succeeded_sync_at` is
   the snapshot's `finished_at`.

## Project setup

- [ ] **P1** `pyproject.toml` — add `[build-system]` (`setuptools>=68`,
      `setuptools.build_meta`), `requires-python = ">=3.12"`,
      `[project] dependencies = ["tis-client[mysql]>=0.18,<0.19"]`,
      `[project.optional-dependencies]` `desktop = ["PySide6",
      "tis-client[http,mysql]>=0.18,<0.19"]` and `dev` (`pytest`,
      `pytest-cov`, `pytest-qt`, `ruff`, `mypy`, extending the existing
      list), and `[tool.setuptools.packages.find] where = ["src"]`
      (clarification 1). Keep the existing pytest, ruff and mypy settings.
      Per design § Overview (Story 4).
- [ ] **P1t** `tests/test_packaging.py` — parse `pyproject.toml` with
      `tomllib`: the build backend, the core dependency, the `desktop`
      and `dev` extras, and the package discovery are as above; the
      `tis-client` bound equals the one in `requirements.txt`
      (`subscription S1`). **Manual check, recorded in the task when
      done:** in a clean venv `pip install .` then
      `python -c "from market_database.api.reader import
      open_price_data_reader"` exits 0 (after R3).
- [ ] **P2** `.claude/rules/tech.md` — add a Decision-log row for
      `setuptools` (build backend for `pip install` of the package;
      alternatives: hatchling, no packaging; rationale: it is pip's default
      backend, so it adds no new tool for users) and a note under the
      runtime table that `tis-client[mysql]` alone is the core dependency
      and `PySide6` and `tis-client[http]` belong to the `desktop` extra.
      **Test:** the table and log read back correctly.

## Domain Layer

All files are under `src/domain/price_data/` and import only the standard
library and other domain modules.

- [ ] **D1** `exceptions.py` — implement `PriceDataReaderError`,
      `CodeNotInInternalList(code)`, `InvalidPriceDataRequest(problem)`,
      `UnsupportedDividendCurrency(code, currency)`,
      `ReaderConfigurationMissing(setting)`, `PriceDataUnavailable(reason)`
      (all derive from the base) and the internal `InvalidPriceDataValue`
      (clarification 4, not derived from the base) per design § Domain
      Exceptions (Story 5).
- [ ] **D1t** `tests/domain/price_data/test_exceptions.py` — the five
      public types derive from `PriceDataReaderError`; each keeps its
      arguments as attributes and its message names them (code, problem,
      code and currency, setting); `InvalidPriceDataValue` is a
      `ValueError` and not a `PriceDataReaderError`.
- [ ] **D2** `value_objects.py` — implement `AdjustmentMode` (`SPLIT =
      "split"`, `TOTAL_RETURN = "total_return"`; `parse(raw)` raising
      `InvalidPriceDataRequest` naming the value, so `"none"` is rejected;
      `applies_dividends`) per design § Value Objects (Story 2).
- [ ] **D2t** `tests/domain/price_data/test_value_objects.py` — both modes
      parse, `"none"`, `""`, `"SPLIT"` and `None` are rejected with the
      value in the message, `applies_dividends` per mode.
- [ ] **D3** `value_objects.py` — add `DateRange` (`start`, `end`; start
      after end raises `InvalidPriceDataRequest` naming both dates;
      `contains(day)`, inclusive) per design § Value Objects (Story 2).
- [ ] **D3t** same test file — equal bounds are valid, start after end is
      rejected naming both dates, `contains` on both edges and just
      outside.
- [ ] **D4** `value_objects.py` — add `DailyBar` (`date`, `open`, `high`,
      `low`, `close` as `Decimal`, `volume >= 0`, `provisional`; a `float`
      price raises `InvalidPriceDataValue`) per design § Value Objects
      (Story 2).
- [ ] **D4t** same test file — a valid bar, a float price rejected, a
      negative volume rejected, frozen.
- [ ] **D5** `value_objects.py` — add `Split` (`ex_date`, `ratio_from`,
      `ratio_to`, both `> 0`), `Dividend` (`ex_date`, `amount >= 0`,
      `currency` as 3 uppercase letters) and the alias `CorporateAction =
      Split | Dividend` per design § Value Objects (Story 3).
- [ ] **D5t** same test file — valid values; zero or negative ratio parts;
      negative amount; currency `"usd"`, `"US"` and `"USDX"` rejected.
- [ ] **D6** `value_objects.py` — add `StoredItemFacts` (`name`,
      `currency`, `latest_bar_date | None`) per design § Value Objects
      (Story 1).
- [ ] **D6t** same test file — with and without a latest date; frozen.
- [ ] **D7** `value_objects.py` — add `PriceHistory` (`code`, `currency`,
      `bars`, `actions`; the `adjustment_basis` property) with the rules of
      design § Value Objects: bars ascending with no repeated date, actions
      ordered by ex-date, only the last bar may be provisional, and
      `currency=None` only with no bars and no actions (Story 2).
- [ ] **D7t** same test file — `adjustment_basis` with bars and with none;
      repeated date, unordered bars, unordered actions, a provisional bar
      that isn't last, and `currency=None` with data are each rejected.
- [ ] **D8** `value_objects.py` — add `AdjustedBarSeries` (`code`, `mode`,
      `adjustment_basis`, `bars`; ascending by date) and
      `within(range) -> AdjustedBarSeries` keeping the bars inside the
      range and the same `adjustment_basis` per design § Value Objects
      (Story 2).
- [ ] **D8t** same test file — an inner range, a range before and after
      all bars, equal bounds, the basis kept in every case, and an empty
      result is valid.
- [ ] **D9** `price_data_source.py` — define the `PriceDataSource`
      protocol (`item_facts(ids)`, `price_history(item)`,
      `corporate_actions(trading_item_id)`) per design § Repository
      Interfaces (Stories 1, 2, 3).
- [ ] **D9t** Covered by F1t (the in-memory fake satisfies the protocol
      under `mypy`) and I4t–I6t (the real adapter).
- [ ] **D10** `price_adjuster.py` — define the `PriceAdjuster` protocol
      (`adjust(history, mode) -> AdjustedBarSeries`, raising
      `UnsupportedDividendCurrency` only in `TOTAL_RETURN` mode) per
      design § Repository Interfaces (Story 2).
- [ ] **D10t** Covered by I1t (the real adapter).

## Test fakes

- [ ] **F1** `tests/fakes.py` — add `InMemoryPriceDataSource` (keyed by
      Trading Item ID; records its calls; `fail_next(exception,
      method=None)`; returns an empty history with `currency=None` for an
      unknown item, as the port requires) and the builders `make_bar(...)`
      and `make_history(...)`, per design § Testing Strategy
      (Application).
- [ ] **F1t** `tests/test_fakes_price_data.py` — the fake satisfies the
      protocol (`mypy`), unknown ids are left out of `item_facts`,
      `fail_next` fires once, and the builders produce valid values.
- [ ] **F2** `tests/sink_seed.py` — implement `seed_sink(sink, *, items,
      bars, actions)` writing `tis-client` `TradingItem`s, `Bar`s and
      `CorporateAction`s through `sink.transaction()` (`upsert_trading_items`,
      `apply_bars`, `apply_actions`, `set_cursor`), so the same helper
      seeds a `MemorySink` and a `MySqlSink` (clarification 6). Read
      `tis_client.application.ports.sink.SinkTransaction` first.
- [ ] **F2t** `tests/test_sink_seed.py` — seed a `MemorySink`, read it back
      with `read_trading_items`, `get_bars_for_checksum` and
      `read_actions`; seeding twice changes nothing.

## Infrastructure prerequisite for the application tests

- [ ] **I1** `src/infrastructure/tis/price_adjuster.py` — implement
      `TisPriceAdjuster` (`adjust(history, mode)`): private frozen
      dataclasses `_Bar` and `_Action` that satisfy `tis-client`'s
      `PriceBar` and `PriceAction` (`trading_item_id` is the code string,
      `provisional` is the bar's own flag, `action_id` is positional);
      call `tis_client.application.price_adjustment.adjust.adjust(bars,
      actions, mode.value, currency=history.currency)` with no `as_of` and
      no `fx`; map `AdjustedBar`s back to `DailyBar`s keeping `provisional`;
      return an `AdjustedBarSeries` with `history.adjustment_basis`.
      `AdjustmentError` with `CURRENCY_MISMATCH` becomes
      `UnsupportedDividendCurrency(code, currency)` using the first
      dividend (by ex-date) on or before the basis whose currency differs
      from the item's; any other `AdjustmentError` becomes
      `PriceDataUnavailable` naming the code and the reason; warnings are
      dropped. Per design § `TisPriceAdjuster` (Story 2).
- [ ] **I1t** `tests/infrastructure/tis/test_price_adjuster.py` — pure unit
      tests: every case of `tis_client.testing.adjustment_fixtures`
      (`case_names()`, `load_case(name)`) that has no `as_of`, no `fx` and a
      mode of `split` or `total_return`, with its expected bars; a
      foreign-currency dividend raises `UnsupportedDividendCurrency` in
      `total_return` but not in `split`, and a foreign dividend after the
      last bar does not raise; an action after the end of the requested
      range still changes earlier prices (adjust, then `within`); two
      different ranges give the same price for the same date; a
      provisional last bar keeps its flag and sets the basis; an empty
      history gives an empty series with basis `None`; other
      `AdjustmentError` reasons give `PriceDataUnavailable`.

## Application Layer

All files are under `src/application/price_data/`.

- [ ] **A1** `dto.py` — implement the frozen dataclasses
      `HeldTradingItemDto`, `PriceDataOverviewDto`, `DailyBarDto` (with
      `provisional`), `AdjustedBarsDto`, `SplitDto` and `DividendDto` per
      design § DTOs (Stories 1, 2, 3).
- [ ] **A1t** `tests/application/price_data/test_dto.py` — frozen, hold
      only primitives, `Decimal`s, dates and datetimes; `Decimal` prices
      stay `Decimal`.
- [ ] **A2** `errors.py` — re-export the six public exceptions from
      `domain/price_data/exceptions.py` (not `InvalidPriceDataValue`) with
      an `__all__`, so `api/` never imports `domain/` (design §
      Application Layer).
- [ ] **A2t** `tests/application/price_data/test_errors.py` — `__all__` is
      exactly the six names, and each is the same class object as in the
      domain module.
- [ ] **A3** `internal_list_lookup.py` — implement `InternalListLookup(
      repository)` with `find(raw) -> SubscribedTradingItem`:
      `EodhdCode.parse`; `MalformedEodhdCode` and a `None` from
      `repository.get` become `CodeNotInInternalList` naming the
      normalised input; `PersistenceError` becomes `PriceDataUnavailable`
      per design § Queries (Stories 2, 3, 5).
- [ ] **A3t** `tests/application/price_data/test_internal_list_lookup.py` —
      a listed code in any case and with spaces; an unlisted code; a
      malformed code (never reaches the repository); a repository failure.
- [ ] **A4** `queries.py` — implement `ListHeldTradingItems(repository,
      source, sync_status)` with `execute() -> PriceDataOverviewDto`:
      `list_all()`, `item_facts(ids)`, `sync_status.latest_succeeded()`;
      each code gets its facts or `None` for name, currency and date;
      `last_succeeded_sync_at` is the snapshot's `finished_at` or `None`
      (clarification 7); `PersistenceError` from the repository or the
      status reader becomes `PriceDataUnavailable` per design § Queries
      (Story 1).
- [ ] **A4t** `tests/application/price_data/test_list_held_trading_items.py`
      — sorted by code; a code the sink doesn't hold has all three fields
      `None`; the latest date can be a provisional day; no run ever
      succeeded gives `None`; the latest succeeded run's end time; both
      `PersistenceError` sources are translated; an empty internal list.
- [ ] **A5** `queries.py` — implement `ReadAdjustedBars(lookup, source,
      adjuster)` with `execute(code, start, end, mode) -> AdjustedBarsDto`
      in the order of design § Queries: `AdjustmentMode.parse`,
      `DateRange`, `lookup.find`, `source.price_history`, `adjuster.adjust`,
      `.within(range)`, then convert to DTOs (Story 2).
- [ ] **A5t** `tests/application/price_data/test_read_adjusted_bars.py` —
      with `InMemoryPriceDataSource` and the real `TisPriceAdjuster`: a
      split and a total-return read; an unknown mode or a start after the
      end raises before any port is called (the fakes record no calls);
      unknown and malformed codes; a foreign dividend in each mode; a range
      with no bars gives an empty result and keeps the basis; the same date
      has the same price in two ranges; `provisional` reaches the DTO; a
      source failure passes through.
- [ ] **A6** `queries.py` — implement `ReadCorporateActions(lookup,
      source)` with `execute(code) -> list[SplitDto | DividendDto]` ordered
      by ex-date per design § Queries (Story 3).
- [ ] **A6t** `tests/application/price_data/test_read_corporate_actions.py`
      — splits and dividends in ex-date order with all fields; a code with
      none gives an empty list; unknown code; source failure.

## Infrastructure Layer

All files are under `src/infrastructure/`.

- [ ] **I2** `reader_settings.py` — implement the frozen
      `ReaderSettings(mysql_url, table_prefix)` and
      `ReaderSettings.resolve(mysql_url, table_prefix, environ)`: a
      non-empty argument wins over `MARKET_DB_MYSQL_URL` and
      `TIS_SINK_TABLE_PREFIX`; the prefix defaults to `tis_`; an unset or
      empty URL raises `ReaderConfigurationMissing("MARKET_DB_MYSQL_URL")`;
      no `TIS_BASE_URL`, `TIS_API_KEY` or `TIS_SUBSCRIPTION`; no I/O. Per
      design § Persistence (Settings) (Story 4).
- [ ] **I2t** `tests/infrastructure/test_reader_settings.py` — argument
      over environment (URL and prefix separately), an empty-string
      argument falls back to the environment, the prefix default, an unset
      and an empty URL, and none of the `TIS_*` API variables is needed.
- [ ] **I3** `tis/sink_latest_bar_dates.py` — implement
      `SinkLatestBarDates(factory, table_prefix)`: the constructor
      validates the prefix against `^[a-z][a-z0-9_]{0,15}$` (else
      `PriceDataUnavailable("invalid MySQL URL or table prefix")`);
      `latest(ids: Collection[str]) -> dict[str, date]` runs `SELECT
      trading_item_id, MAX(date) FROM `{prefix}bars` WHERE trading_item_id
      IN (…) GROUP BY trading_item_id` in chunks of 1,000 ids; ids with no
      bar are absent; `pymysql.MySQLError` becomes `PriceDataUnavailable`.
      Per design § Repository Implementations.
- [ ] **I3t** `tests/infrastructure/tis/test_sink_latest_bar_dates.py` —
      unit: prefix validation (valid, uppercase, too long, quote
      characters), an empty id list makes no query, 2,500 ids are queried
      in 3 chunks (fake connection). Integration: seeded real sink tables
      (F2) — the latest date per item, a provisional bar counts, an
      unknown id is absent, missing tables raise `PriceDataUnavailable`.
      This test guards the one direct SQL query against `tis-client`
      schema changes (sink schema version 4).
- [ ] **I4** `tis/price_data_source.py` — implement `TisPriceDataSource(
      sink, latest_bar_dates)`, part 1: the module's local protocol
      `PriceReadableSink` (`read_trading_items`, `get_bars_for_checksum`,
      `read_actions`, `item_versions`; clarification 2) and
      `item_facts(ids)`: `read_trading_items()` first (this also runs the
      schema check), keep the requested ids (frozen items included), then
      add `latest_bar_date` from `SinkLatestBarDates`. Every `SinkError`
      becomes `PriceDataUnavailable(str(exc))`, and `SinkSchemaMismatch`
      gets "price data tables are missing or at another schema version;
      run a Sync Run first". Per design § `TisPriceDataSource` (Story 1).
- [ ] **I4t** `tests/infrastructure/tis/test_price_data_source_facts.py` —
      over a seeded `MemorySink` (F2) with `SinkLatestBarDates` faked:
      name and currency mapped; an unsubscribed (frozen) item is included;
      an unknown id is left out; the latest date from the fake; a failing
      sink gives `PriceDataUnavailable`; the schema-mismatch message.
- [ ] **I5** `tis/price_data_source.py` — add `price_history(item)`, part
      2: up to `MAX_ATTEMPTS = 3` attempts of `item_versions` →
      `get_bars_for_checksum(id, date(1000, 1, 1), date(9999, 12, 31))` →
      `read_actions` → currency from `read_trading_items` →
      `item_versions`; equal versions return the `PriceHistory`, three
      differing attempts raise `PriceDataUnavailable("price data changed
      during the read; try again")`. Map `StoredBar` to `DailyBar` (copying
      `provisional`) and `StoredAction` to `Split` and `Dividend`; an item
      the sink doesn't hold gives an empty history with `currency=None`;
      `InvalidPriceDataValue` becomes `PriceDataUnavailable("stored price
      data is inconsistent")` (clarification 4). Per design §
      `TisPriceDataSource` (Stories 2, 4).
- [ ] **I5t** `tests/infrastructure/tis/test_price_data_source_history.py`
      — over a seeded `MemorySink`: bars and actions mapped with exact
      decimals and the provisional flag; actions ordered by ex-date; an
      unknown item; a test-local sink wrapper that changes the item's
      version between the two reads once (succeeds on attempt 2) and on
      every attempt (`PriceDataUnavailable` after exactly 3 attempts,
      no more); inconsistent stored data (a provisional bar that isn't
      last) is reported as inconsistent; `SinkError` mapping.
- [ ] **I6** `tis/price_data_source.py` — add `corporate_actions(
      trading_item_id)`, part 3: `read_actions([id])` mapped to `Split` and
      `Dividend`, ordered by ex-date, `SinkError` mapped as above. Per
      design § `TisPriceDataSource` (Story 3).
- [ ] **I6t** `tests/infrastructure/tis/test_price_data_source_actions.py`
      — splits and dividends mapped; same-day split and dividend keep a
      stable order; none gives an empty tuple; failing sink.

## API Layer (library)

All files are under `src/api/reader/`. The package is new, so R1 also
creates `__init__.py` (filled in R3).

- [ ] **R1** `price_data_reader.py` — implement `PriceDataReader(
      list_held, read_bars, read_actions, on_close)` with exactly
      `trading_items()`, `adjusted_bars(code, start, end, mode)`,
      `corporate_actions(code)`, `close()`, `__enter__` and `__exit__`;
      each read only forwards to its query; `close()` calls `on_close`
      once and is idempotent. Per design § API Layer (Stories 1–4).
- [ ] **R1t** `tests/api/reader/test_price_data_reader.py` — forwarding
      with fake queries; `close()` twice calls `on_close` once; the context
      manager closes; the public attribute names are exactly those four
      methods (no write method exists, Story 4).
- [ ] **R2** `composition.py` — implement `open_price_data_reader(
      mysql_url=None, table_prefix=None) -> PriceDataReader`:
      `ReaderSettings.resolve(..., os.environ)` first (so
      `ReaderConfigurationMissing` comes before any connection); build
      `ConnectionFactory`, `MySqlSink(url, table_prefix=prefix,
      auto_migrate=False)`, `MySqlSubscribedTradingItemRepository`,
      `SinkLatestBarDates`, `TisPriceDataSource`, `TisPriceAdjuster`,
      `InternalListLookup`, `RecordedSyncStatusReader(MySqlSyncRunRepository,
      TisSyncLockProbe(sink), now)` (clarification 5) and the three
      queries; `ValueError` and `SinkConfigurationError` while building
      become `PriceDataUnavailable("invalid MySQL URL or table prefix")`
      (clarification 3); `on_close` closes the sink. No connection is
      opened and `ensure_schema` is not called. Per design § API Layer.
- [ ] **R2t** `tests/api/reader/test_composition.py` — with a spy
      `ConnectionFactory`: no URL anywhere raises
      `ReaderConfigurationMissing` and opens no connection; arguments win
      over the environment; the built reader opens no connection until
      the first read; a malformed URL and a prefix such as `"Bad;Prefix"`
      give `PriceDataUnavailable` with a message that doesn't contain the
      URL; `ensure_schema` is never called; the sync status reader's
      `latest()` is never called by any read.
- [ ] **R3** `__init__.py` — re-export `open_price_data_reader`,
      `PriceDataReader`, the DTOs of `application/price_data/dto.py` and
      the six errors of `application/price_data/errors.py`, with an
      `__all__` (design § API Layer).
- [ ] **R3t** `tests/api/reader/test_public_surface.py` — `__all__` lists
      exactly those names; and no source file under `src/api/reader/`
      imports `market_database.domain` (parse the files with `ast`), since
      `api/` depends on `application/` only.

## Integration and end-to-end checks

- [ ] **E1** `tests/api/reader/test_reader_integration.py` — integration
      through `open_price_data_reader`, per design § Testing Strategy: an
      empty database (no sink tables, no internal-list table) gives
      `PriceDataUnavailable` on every read **and creates no tables**
      (compare `SHOW TABLES` before and after); a wrong password gives
      `PriceDataUnavailable` and the message doesn't contain the password;
      an unreachable port gives `PriceDataUnavailable`; a missing
      `sync_runs` table gives `PriceDataUnavailable`.
- [ ] **E2** `tests/api/reader/test_reader_performance.py` — integration:
      seed 2,500 bars and 40 actions for one code (F2); after one warm-up
      read, `adjusted_bars(..., "total_return")` over the 10 years takes
      under 1 second (Story 2).
- [ ] **E3** `tests/api/reader/test_reader_smoke.py` — integration
      end-to-end: seed the internal list (three codes, one of them not yet
      in the sink), the sink data (F2) and a succeeded Sync Run; check
      `trading_items()` (sorted, the unsynced code has `None` fields, the
      sync end time), `adjusted_bars` for both modes, `corporate_actions`,
      each Story 5 error type, that no read changes any table (row counts
      before and after) and that reads work with the `TradingItemStore`
      unreachable (no network client exists in the reader process)
      (Stories 1–5).
- [ ] **E4** `README.md` — add a "Reading price data from other apps"
      section: `pip install /path/to/Trading-MarketDatabase`, the two
      settings (`MARKET_DB_MYSQL_URL`, `TIS_SINK_TABLE_PREFIX` default
      `tis_`) and passing them in code, an example of the three reads, the
      adjustment basis and the provisional flag, and the six error types
      (Stories 2, 4, 5).
- [ ] **E4t** `tests/test_readme_reader.py` — the README contains
      `open_price_data_reader`, both setting names, `provisional`, and
      every public error name.

## Task Dependencies

- **Everything** needs the `subscription` tasks listed under
  Prerequisite. **R2** also needs the three `store-sync-integration`
  tasks listed there.
- **P1 → P2.** P1t's manual check also needs R3.
- **D1 → D2–D8.** `InvalidPriceDataRequest` and `InvalidPriceDataValue`
  are used by the value objects. **D4, D5 → D7.** **D2, D7 → D8.**
- **D7, D8 → D9, D10.** The ports use `PriceHistory` and
  `AdjustedBarSeries`; D9 also needs `SubscribedTradingItem`
  (`subscription D4`).
- **D9 → F1.** **F2** needs `subscription S1` (`tis-client`) only.
- **D5, D7, D8, D10 → I1.** I1t needs F1's builders.
- **A1 → A4–A6.** **A2, A3 → A4–A6.** A4 needs F1 and
  `subscription F1` (`InMemorySyncStatusReader`). A5t needs I1.
- **I2, I3** need D1; I3t also needs F2 and `subscription I3`.
- **I3 → I4.** **I4 → I5 → I6** (same class, built in three steps). I4t–I6t
  need F2.
- **A1–A6, I1–I6, I2 → R2.** **R1 → R2.** **R2 → R3.**
- **E1–E3** need R3, F2 and the prerequisites for R2. **E4** comes last.
- **Not in this feature:** the real `RecordedSyncStatusReader` and the
  `sync_runs` table come from `store-sync-integration`.

## Requirements coverage

| Story | Tasks |
|-------|-------|
| 1 List Trading Items and freshness | D6, A1, A4, I3, I4, E3 |
| 2 Read adjusted daily bars | D2–D5, D7, D8, D10, A5, I1, I5, E2 |
| 3 Read corporate actions | D5, A6, I6, E3 |
| 4 Reads never depend on the network | D9, I2, I5, R1, R2, E1, E3, P1, E4 |
| 5 Failures my app can handle | D1, A2, A3, R2, R3, E1 |
