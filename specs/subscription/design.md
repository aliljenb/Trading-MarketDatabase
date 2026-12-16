# Design: subscription

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## Overview

A native desktop app written in Python with PySide6 manages the **internal
list** of **Subscribed Trading Items**, which is a table in the Market
Database's MySQL database. It also keeps the Market Database's
**Subscription** in the `TradingItemStore` matching that list. The whole
app runs as one process: the Qt UI is a driving adapter under
`api/desktop/` and calls application use cases directly. There is no HTTP
API. All `TradingItemStore` access goes through one infrastructure adapter
built on `tis-client`'s `StoreClient`. That adapter uses
`resolve_trading_items` to turn EODHD codes into Trading Item IDs and
`add_to_subscription` / `remove_from_subscription` to change membership.

- **Adding a code (manual or file):** the code is subscribed in the
  `TradingItemStore` first and only then written to the internal list.
- **Deleting a code:** it is unsubscribed first. Then its price data is
  purged through `tis-client`'s MySQL sink. Then the code is removed from
  the internal list. The whole delete runs while holding the sink lock
  that a sync run also holds, so a delete can never overlap a sync.
- **CSV import:** a background **Import Job** processes the file in
  chunks of 50 codes. Each chunk uses one resolve call and one subscribe
  call, which keeps `TradingItemStore` traffic low. The UI polls the job
  for progress and cancels it when the window closes.
- **Sync status and trigger:** this feature only defines the ports
  (`SyncStatusReader`, `SyncTrigger`). `store-sync-integration` owns the
  Sync Run and implements both (`RecordedSyncStatusReader`,
  `ManualSyncTrigger`). `SyncStatusReader.latest_succeeded()` exists for
  `local-market-data`. `SyncTrigger.shutdown()` lets the window close
  stop a manual run.

Every outbound failure leaves the system in a state that retrying the same
action repairs (requirements Stories 4 and 5).

## Domain Model

> Pure business logic. Zero framework/infra imports. Lives under
> `src/market_database/domain/<aggregate_name>/`.

- Bounded context: **Subscription Management** (new; see
  `docs/domain/bounded-contexts.md`). It talks to the external
  **TradingItemStore** context through an anti-corruption adapter. It reads
  from and triggers the **Store Sync** context (owned by
  `store-sync-integration`) through ports only.
- New/changed aggregates: `SubscribedTradingItem` (new).
- New domain events: none. Nothing in this feature reacts to a change
  asynchronously. The sync engine learns about membership changes from the
  `TradingItemStore`'s own change feed (`subscription.trading_item_added`
  / `_removed`), so a local event has no consumer.
- Repository interface changes: new `SubscribedTradingItemRepository`.
  New non-repository ports: `TradingItemStoreGateway`, `PriceDataStore`,
  `SyncExclusion`, `SyncStatusReader`, `SyncTrigger`.

### Aggregates

- **SubscribedTradingItem**: root `SubscribedTradingItem`. Each code is
  its own consistency boundary. Adding or deleting one code never has to
  be atomic with another (Story 2: "other codes in the same CSV submission
  are unaffected"). The "each code at most once" rule is enforced by the
  repository's primary key and an idempotent `add`. It is not enforced by
  a list-wide aggregate, which would have to load 2,000 rows to add one.

### Entities

| Entity | Identity | Key attributes | Invariants |
|--------|----------|-----------------|------------|
| `SubscribedTradingItem` (`domain/subscribed_trading_item/entities.py`) | `code: EodhdCode` | `trading_item_id: TradingItemId`, `added_at: datetime` (UTC, tz-aware) | Always has a `trading_item_id`. An instance exists only for a code that has been subscribed in the `TradingItemStore` (Story 4). It is created only through `SubscribedTradingItem.subscribed(code, trading_item_id, at)`. Equality and hash use `code` only. |

### Value Objects

| Value Object | Attributes | Validation rules |
|--------------|------------|-------------------|
| `EodhdCode` (`domain/subscribed_trading_item/value_objects.py`) | `value: str` | `EodhdCode.parse(raw)` **normalises** the input by trimming whitespace and converting to uppercase. It then requires `^[A-Z0-9_-]+\.[A-Z]+$` and raises `MalformedEodhdCode(raw)` if the input doesn't match. Instances are always normalised. Ordering is by `value`, which gives Story 1's alphabetical sort. |
| `TradingItemId` (same module) | `value: str` | Must be non-empty and start with `itm_`. The format belongs to the `TradingItemStore`, so this is only a sanity check. |
| `TradingItemsFile` (`domain/subscribed_trading_item/trading_items_file.py`) | `codes: tuple[EodhdCode, ...]` (distinct, in first-seen order), `malformed: tuple[str, ...]` (distinct normalised lines) | Built by `TradingItemsFile.parse(content: bytes)`, in this order: decode as UTF-8, otherwise raise `UnreadableTradingItemsFile`. Strip a leading BOM. Split on `\r\n`/`\n`. Strip one pair of surrounding `"`. Normalise each line and drop blank ones. If no lines remain, raise `EmptyTradingItemsFile`. De-duplicate. If more than `MAX_CODES = 2_000` distinct lines remain, raise `TooManyCodes(count, MAX_CODES)`. Finally, split the lines into well-formed codes and `malformed`. Multi-column lines are not split, so they end up malformed. |
| `ImportOutcome` (`domain/subscribed_trading_item/import_outcome.py`) | enum: `ADDED`, `ALREADY_PRESENT`, `REJECTED_MALFORMED`, `REJECTED_UNKNOWN`, `FAILED` | Exactly the five categories from Story 2. |
| `ImportSummary` (`domain/subscribed_trading_item/import_summary.py`) | `outcomes: Mapping[str, ImportOutcome]` (key = normalised code or malformed line) | Each key has exactly one outcome. `merge(other)` refuses overlapping keys. `count(outcome)` and `codes(outcome)` give sorted lists for the summary view. |
| `SyncRunSnapshot` (`domain/sync_run/value_objects.py`) | `state: SyncRunState` (`RUNNING`/`SUCCEEDED`/`FAILED`), `trigger: SyncRunTrigger` (`MANUAL`/`CRON`), `started_at: datetime`, `finished_at: datetime \| None`, `error: str \| None` | `finished_at` is `None` exactly when the state is `RUNNING`. `error` is non-`None` only when the state is `FAILED`. Datetimes are tz-aware UTC. This is a read-only view. The Sync Run itself belongs to `store-sync-integration`. |

### Domain Events

None. See the reasoning in the summary above.

### Domain Exceptions

All of these live in `domain/subscribed_trading_item/exceptions.py`
unless noted.

| Exception | Raised when |
|-----------|-------------|
| `MalformedEodhdCode(raw)` | `EodhdCode.parse` gets a normalised value that isn't well-formed (Story 3, malformed input) |
| `UnreadableTradingItemsFile` | the file isn't valid UTF-8 (Story 2) |
| `EmptyTradingItemsFile` | the file has no non-blank lines (Story 2) |
| `TooManyCodes(count, limit)` | the file has more than 2,000 distinct lines (Story 2) |
| `UnknownEodhdCode(code)` | a manual add resolves to "unknown" (Story 3) |
| `TradingItemStoreError(cause)` | any `TradingItemStore` failure, including unreachable, timeout or an error response. Raised by the `TradingItemStoreGateway` adapter so `tis-client` exceptions never reach the domain or application layers. |
| `PersistenceError(cause)` | the Market Database rejects a read or write on the internal list or price data (Story 4/5 local-failure paths) |
| `SyncInProgress` (`domain/sync_run/exceptions.py`) | a delete or a sync start is attempted while a Sync Run holds the sink lock (Stories 5 and 7) |

### Repository Interfaces (ports)

All ports are `typing.Protocol` classes.

- `SubscribedTradingItemRepository`
  (`domain/subscribed_trading_item/repository.py`):
  - `list_all() -> list[SubscribedTradingItem]`, sorted by code
  - `get(code: EodhdCode) -> SubscribedTradingItem | None`
  - `present(codes: Iterable[EodhdCode]) -> set[EodhdCode]`
  - `add(item: SubscribedTradingItem) -> None`: idempotent; a no-op if
    the code exists
  - `remove(code: EodhdCode) -> None`: a no-op if the code is absent

  Every method raises `PersistenceError`.

Other ports (not repositories), each in its own module:

- `TradingItemStoreGateway`
  (`domain/subscribed_trading_item/trading_item_store_gateway.py`):
  - `resolve(codes: Sequence[EodhdCode]) -> Resolution`. `Resolution` is a
    frozen dataclass in the same module, with `resolved: Mapping[EodhdCode,
    TradingItemId]` and `unknown: frozenset[EodhdCode]`.
  - `subscribe(ids: Sequence[TradingItemId]) -> None`: an id that is
    already a member counts as success.
  - `unsubscribe(ids: Sequence[TradingItemId]) -> None`: an id that is not
    a member counts as success.

  Every method raises `TradingItemStoreError`. The subscription name comes
  from configuration and is held by the adapter.
- `PriceDataStore` (`domain/subscribed_trading_item/price_data_store.py`):
  `purge(trading_item_id: TradingItemId) -> None` deletes all local price
  data for the item in one transaction and raises `PersistenceError`.
- `SyncExclusion` (`domain/sync_run/sync_exclusion.py`):
  `hold() -> AbstractContextManager[None]` takes the lock that a Sync Run
  also holds, and raises `SyncInProgress` if it is already taken.
- `SyncStatusReader` (`domain/sync_run/sync_status_reader.py`):
  - `latest() -> SyncRunSnapshot | None`
  - `latest_succeeded() -> SyncRunSnapshot | None`: the latest run in
    state `SUCCEEDED`. This feature doesn't use it; `local-market-data`
    reads it (see `specs/local-market-data/design.md`).
- `SyncTrigger` (`domain/sync_run/sync_trigger.py`): `available: bool`
  (read-only property) and `start_manual() -> None`. `start_manual`
  returns once the run is recorded as `RUNNING`, without waiting for the
  run to finish (Story 7), and raises `SyncInProgress` if a run is
  already in progress. It also has `shutdown(timeout: float) -> None`,
  called when the app closes. It stops a manual run that this process
  started, waits up to `timeout` seconds, and makes sure the run ends up
  recorded as failed "Interrupted" (`store-sync-integration` Story 3).
  It is a no-op when no manual run is active.

## Application Layer (Use Cases)

> Orchestrates domain objects. No framework code. Lives under
> `src/market_database/application/<aggregate_name>/`.

- Use cases: list codes, add one code, import a file, delete one code,
  read the sync status, start a sync.

### Commands (write use cases)

All of these are in `application/subscribed_trading_item/commands.py`,
except `StartManualSync` and `StopManualSync`
(`application/sync_run/commands.py`) and `ImportJob` (its own module).

| Command | Input DTO | Domain objects touched | Output |
|--------|-----------|--------------------------|--------|
| `SubscribeCodes.execute(codes)` | `Sequence[EodhdCode]` (at most one chunk) | repository `present`/`add`, gateway `resolve`/`subscribe`, `SubscribedTradingItem.subscribed`, `ImportSummary` | `ImportSummary`. This is the shared core of Stories 2–4. Steps: (1) codes already present → `ALREADY_PRESENT`; (2) resolve the rest, and unknown codes → `REJECTED_UNKNOWN`; (3) subscribe all resolved ids in one call; (4) `add` each code. If step 2 or 3 raises `TradingItemStoreError`, every remaining code in the chunk is `FAILED`. If step 4 raises `PersistenceError`, that one code is `FAILED`. The subscription is not rolled back; a retry repairs it (Story 4). |
| `AddTradingItem.execute(raw)` | `str` | `EodhdCode.parse`, `SubscribeCodes` | `AddResultDto`. `MalformedEodhdCode` is raised before any outbound call. `REJECTED_UNKNOWN` becomes `UnknownEodhdCode`. `FAILED` becomes `TradingItemStoreError` or `PersistenceError` with the code named. `ALREADY_PRESENT` becomes a result with `already_present=True`. |
| `ImportTradingItemsFile.start(content)` | `bytes` | `TradingItemsFile.parse` | `ImportJob`. Parsing errors (`UnreadableTradingItemsFile`, `EmptyTradingItemsFile`, `TooManyCodes`) are raised synchronously, before any change. On success it returns a started job. |
| `ImportJob` (`application/subscribed_trading_item/import_job.py`) | built by `ImportTradingItemsFile` | `TradingItemsFile`, `SubscribeCodes`, `ImportSummary` | Runs on a `threading.Thread(daemon=True)`. It first records every malformed line as `REJECTED_MALFORMED`, then calls `SubscribeCodes` on chunks of `CHUNK_SIZE = 50`, merging each chunk's summary. Between chunks it checks a cancel flag. `progress() -> ImportProgressDto` (`processed`, `total`, `state`, `summary`) is safe to call from another thread because it takes a lock. `cancel()` stops the job before the next chunk. `wait(timeout)` waits for the job to end. |
| `DeleteTradingItem.execute(raw)` | `str` | `SyncExclusion.hold`, repository `get`/`remove`, gateway `unsubscribe`, `PriceDataStore.purge` | `None`. Inside `hold()`: `get`, and return if absent (no-op); otherwise `unsubscribe([id])`, then `purge(id)`, then `remove(code)`. Any exception stops the sequence, and the steps already done stay done. The fixed order guarantees Story 5's rule that the code is "still in the list, or gone with no price data". A retry finishes the job, because `unsubscribe` and `purge` are idempotent. |
| `StartManualSync.execute()` | none | `SyncTrigger` | `None`; passes `SyncInProgress` through |
| `StopManualSync.execute(timeout=5.0)` (`application/sync_run/commands.py`) | `float` | `SyncTrigger` | `None`; calls `shutdown(timeout)` |

### Queries (read use cases)

| Query | Input | Output DTO |
|-------|-------|------------|
| `ListSubscribedTradingItems` (`application/subscribed_trading_item/queries.py`) | none | `list[SubscribedTradingItemDto]`, sorted by code; reads the repository only (Story 1) |
| `GetSyncStatus` (`application/sync_run/queries.py`) | none | `SyncStatusDto \| None`; reads `SyncStatusReader` only (Story 6) |

### DTOs

These are frozen dataclasses of primitives and live in
`application/subscribed_trading_item/dto.py` and
`application/sync_run/dto.py`:

- `SubscribedTradingItemDto(code: str, trading_item_id: str, added_at:
  datetime)`
- `AddResultDto(code: str, already_present: bool)`
- `ImportProgressDto(processed: int, total: int, state: Literal["running",
  "finished", "cancelled"], summary: ImportSummaryDto)`
- `ImportSummaryDto(counts: dict[str, int], codes: dict[str, list[str]])`.
  The keys are the `ImportOutcome` names. `codes` omits
  `ALREADY_PRESENT`, which shows a count only (Story 2).
- `SyncStatusDto(state: str, trigger: str, started_at: datetime,
  finished_at: datetime | None, error: str | None)`. Times are UTC, and
  the UI converts them to local time.

## Infrastructure

> Everything that talks to the outside world. Lives under
> `src/market_database/infrastructure/`.

### Persistence

- **Database:** MySQL 8.0.19 or later (InnoDB), the same database the
  `tis-client` MySQL sink uses for price data. Driver: PyMySQL, which
  `tis-client[mysql]` already brings in. No ORM is added for a single
  table.
- **Connections** (`infrastructure/db/connection.py`, `ConnectionFactory`):
  opens PyMySQL connections from a `MARKET_DB_MYSQL_URL` setting.
- **Schema** (`infrastructure/db/schema.py`, `ensure_schema(factory)`):
  runs at startup and is idempotent:

  ```sql
  CREATE TABLE IF NOT EXISTS subscribed_trading_items (
      eodhd_code       VARCHAR(64)  NOT NULL PRIMARY KEY,
      trading_item_id  VARCHAR(64)  NOT NULL,
      added_at         DATETIME(6)  NOT NULL  -- UTC
  ) ENGINE=InnoDB;
  ```

  `ensure_schema` also creates the `sync_runs` table. Its definition is
  owned by `store-sync-integration` (see that design), and it lives in
  the same function so that one idempotent schema step serves both the
  desktop app and the cron command.

- **Settings** (`infrastructure/settings.py`, `Settings.from_env()`): reads
  `MARKET_DB_MYSQL_URL`, `TIS_BASE_URL`, `TIS_API_KEY`,
  `TIS_SUBSCRIPTION` and `TIS_SINK_TABLE_PREFIX`. Only
  `TIS_SINK_TABLE_PREFIX` has a default, `tis_`. Any other variable that
  is unset or empty raises `MissingSetting(name)`, an exception declared
  in the same module. Its message names the variable, it is raised
  before anything is contacted, and it never contains a secret value.
  The desktop app shows it and exits. The cron command
  (`store-sync-integration` Story 2) turns it into exit code `1`. The value must match the prefix `store-sync-integration`
  configures for the same sink.
- **Shared sink** (`infrastructure/tis/sink_factory.py`,
  `build_sink(settings)`): builds the `MySqlSink` with the same URL and
  prefix the sync uses.

### Repository Implementations (adapters)

| Adapter | Implements | Notes |
|---------|-----------|-------|
| `MySqlSubscribedTradingItemRepository` (`infrastructure/repositories/mysql_subscribed_trading_item_repository.py`) | `SubscribedTradingItemRepository` | `add` uses `INSERT IGNORE`. `remove` uses `DELETE`. `present` uses `SELECT … WHERE eodhd_code IN (…)`. PyMySQL errors are mapped to `PersistenceError`. |
| `TisTradingItemStoreGateway` (`infrastructure/tis/trading_item_store_gateway.py`) | `TradingItemStoreGateway` | Wraps `StoreApi` (a `StoreClient` in production, `FakeStore` in tests) and maps `resolve_trading_items(codes=…)`, `add_to_subscription` and `remove_from_subscription`. Every `tis_client.client.StoreApiError` is mapped to `TradingItemStoreError`. The store returns full `Subscription`s; the adapter ignores them. |
| `TisPriceDataStore` (`infrastructure/tis/price_data_store.py`) | `PriceDataStore` | `with sink.transaction() as tx: tx.remove_trading_item(id, RemovalPolicy.PURGE)` |
| `TisSyncExclusion` (`infrastructure/tis/sync_exclusion.py`) | `SyncExclusion` | `sink.acquire_lock(owner="market-database-desktop")` wraps the delete. `tis_client.sinks.SinkLocked` is mapped to `SyncInProgress`. The lock is released on exit. |
| `SyncStatusReader` / `SyncTrigger` adapters | ports in `domain/sync_run/` | **Not built by this feature.** `store-sync-integration` implements them (`RecordedSyncStatusReader` and `ManualSyncTrigger`, both in `application/sync_run/`). Until then, the composition root wires `UnavailableSyncStatusReader` and `UnavailableSyncTrigger`, both in `infrastructure/sync_run/unavailable.py`. `UnavailableSyncStatusReader` returns `None` from both methods, so the UI shows "Never synced". `UnavailableSyncTrigger` has `available` set to `False`, so the UI disables "Sync now" with a "Sync not configured" tooltip, and its `shutdown` is a no-op. Once `store-sync-integration` is built, `api/desktop/composition.py` wires the real adapters instead. |

## API Layer

> Lives under `src/market_database/api/`. This feature has no HTTP API.
> Its driving adapter is the PySide6 desktop app in
> `src/market_database/api/desktop/`, which sits next to the planned
> `api/cli/`.

### Endpoints

| Method | Path | Command/Query used | Request schema | Response schema |
|--------|------|---------------------|------------------|-------------------|
| n/a | n/a | n/a | n/a | n/a |

The desktop entry point is `python -m market_database.api.desktop`
(`api/desktop/__main__.py`), and the composition root is
`api/desktop/composition.py`.

## Frontend Design

The UI is the PySide6 app under `src/market_database/api/desktop/`, not
`frontend/src/` (see Open Questions). It follows `frontend.md`'s
container/presentation split. **Presenters** (`*_presenter.py`) call use
cases, own state and run outbound calls off the UI thread through
`QThreadPool`. **Views** (`*_view.py`) are `QWidget`s that only render and
emit signals. Names follow the glossary.

### Components

| Component | Responsibility | Consumes (API/state) |
|-----------|-----------------|------------------------|
| `MainWindow` (`main_window.py`) | Lays out the three panels and handles window close. On close it calls `ImportPresenter.shutdown()` and `SyncStatusPresenter.shutdown()`. | the presenters |
| `SubscribedTradingItemsView` (`subscribed_trading_items_view.py`) | Renders the sorted code list or an empty-state label. Each row has a Delete button, and Delete is disabled while `sync_running`. | `SubscribedTradingItemDto` list, `sync_running: bool` |
| `SubscribedTradingItemsPresenter` (`subscribed_trading_items_presenter.py`) | Loads the list. Runs `DeleteTradingItem` after a `QMessageBox` confirmation that names the code. Shows the error from `SyncInProgress`, `TradingItemStoreError` or `PersistenceError`. Reloads after any change. | `ListSubscribedTradingItems`, `DeleteTradingItem` |
| `AddTradingItemView` (`add_trading_item_view.py`) | Text field and Add button. Blank input is rejected locally (Story 3). Shows a one-line message. | — |
| `AddTradingItemPresenter` (`add_trading_item_presenter.py`) | Runs `AddTradingItem` and maps each result or exception to a message that names the code. Emits `items_changed`. | `AddTradingItem` |
| `ImportView` (`import_view.py`) | File-picker button, a progress label ("_n_ of _N_ codes processed") and a summary table of counts plus code lists. | `ImportProgressDto` |
| `ImportPresenter` (`import_presenter.py`) | Reads the chosen file and calls `ImportTradingItemsFile.start`. Polls `job.progress()` every 1 s with a `QTimer` (satisfying the 2 s rule), and emits `items_changed` when the job finishes. `shutdown()` cancels the job and waits up to 5 s. | `ImportTradingItemsFile`, `ImportJob` |
| `SyncStatusView` (`sync_status_view.py`) | Shows state, trigger, start and end time in local time, the error or "Never synced", and a "Sync now" button that is disabled while running. | `SyncStatusDto \| None` |
| `SyncStatusPresenter` (`sync_status_presenter.py`) | Refreshes on start and after "Sync now", then every 5 s while `running` (Story 6 requires at least every 10 s). Emits `sync_running_changed` to the list presenter. `shutdown()` stops its timer and calls `StopManualSync` (5 s). | `GetSyncStatus`, `StartManualSync`, `StopManualSync` |

### State management

Each presenter owns the state for its own panel. Panels communicate only
through Qt signals that `MainWindow` connects: `items_changed` →
list reload, and `sync_running_changed` → Delete enabled/disabled.
Nothing is cached across panels. The internal list is always re-read from
MySQL, so it stays correct across restarts (Story 1). Closing the window
mid-import cancels the job. Chunks that have finished stay added, and
codes in an unfinished chunk may already be subscribed without being
stored. Resubmitting the file repairs those codes (Story 2/4).

## Single Responsibility Check

| Module/Class | Single responsibility |
|---------------|-------------------------|
| `SubscribedTradingItem` | Represents one code that the Market Database is subscribed to. |
| `EodhdCode` | Represents a normalised, well-formed EODHD code. |
| `TradingItemId` | Represents a `TradingItemStore` identifier. |
| `TradingItemsFile` | Parses submitted file bytes into a classified list of lines. |
| `ImportOutcome` | Names the possible results for one submitted code. |
| `ImportSummary` | Records the outcome per submitted code. |
| `SyncRunSnapshot` | Describes the most recent Sync Run as read by this feature. |
| `subscribed_trading_item/exceptions.py` | Declares this aggregate's domain errors. |
| `SubscribedTradingItemRepository` | Port for persisting Subscribed Trading Items. |
| `TradingItemStoreGateway` | Port for this context's calls to the `TradingItemStore`. |
| `PriceDataStore` | Port for deleting local price data of one Trading Item. |
| `SyncExclusion` | Port for keeping a change from overlapping a Sync Run. |
| `SyncStatusReader` | Port for reading the latest Sync Run. |
| `SyncTrigger` | Port for starting a manual Sync Run. |
| `SubscribeCodes` | Turns one chunk of codes into subscriptions with an import outcome per code. |
| `AddTradingItem` | Runs the manual-add use case for one raw input. |
| `ImportTradingItemsFile` | Starts an Import Job for a submitted file. |
| `ImportJob` | Runs one file's import in the background. |
| `DeleteTradingItem` | Runs the delete sequence for one code. |
| `ListSubscribedTradingItems` | Returns the internal list for display. |
| `GetSyncStatus` / `StartManualSync` / `StopManualSync` | Each forwards one sync use case to its port. |
| `ConnectionFactory` | Opens MySQL connections from settings. |
| `ensure_schema` | Creates the internal-list table if missing. |
| `Settings` | Reads runtime configuration from the environment. |
| `MissingSetting` | Reports one missing required setting by name. |
| `build_sink` | Builds the shared `tis-client` MySQL sink. |
| `MySqlSubscribedTradingItemRepository` | Persists Subscribed Trading Items in MySQL. |
| `TisTradingItemStoreGateway` | Translates gateway calls to `tis-client` `StoreApi` calls. |
| `TisPriceDataStore` | Purges one Trading Item's data through the `tis-client` sink. |
| `TisSyncExclusion` | Maps the `tis-client` sink lock to `SyncExclusion`. |
| `Unavailable*` sync adapters | Stand in for sync ports until `store-sync-integration` provides them. |
| `composition.py` | Builds the desktop app's object graph. |
| Each `*_view.py` | Renders one panel. |
| Each `*_presenter.py` | Mediates between one panel's view and its use cases. |
| `MainWindow` | Composes the panels into one window. |

## Testing Strategy

Tests mirror `src/` under `tests/market_database/…`.

- **Domain** (pure, no mocks):
  - `EodhdCode` normalisation, plus the well-formed and malformed examples
    from the requirements
  - `TradingItemsFile`: BOM, quotes, CRLF, blanks, duplicates, header
    line, multi-column line, non-UTF-8, empty file, and 2,000 vs 2,001
    distinct lines
  - `ImportSummary` merge and counts
  - `SubscribedTradingItem` identity
  - `SyncRunSnapshot` invariants
- **Application**: in-memory fakes for the repository, `PriceDataStore`,
  `SyncExclusion` and sync ports. The gateway is
  `TisTradingItemStoreGateway` over `tis_client.testing.FakeStore`, using
  `fail_next` to simulate outages. Cases:
  - every Story 2/3/4 outcome
  - a chunk failure leaves the other chunks unaffected
  - a local `add` failure followed by a retry
  - every failure point of the delete sequence, followed by a retry
  - delete while `SyncInProgress`
  - `ImportJob` cancel between chunks, and progress counts
  - resubmitting the same file → all `ALREADY_PRESENT` and zero
    `TradingItemStore` writes, checked with `FakeStore.calls`
- **Infrastructure integration** (`@pytest.mark.integration`, needs a
  MySQL 8 test database from `MARKET_DB_TEST_MYSQL_URL`):
  - the repository adapter: idempotent add and remove, sorting
  - `ensure_schema` run twice
  - `TisPriceDataStore` purge
  - `TisSyncExclusion` against a lock held by a second sink instance
- **UI**: `pytest-qt` drives the PySide6 views and presenters with
  fake use cases. It covers the empty state, the delete confirmation and
  cancel, Delete disabled while syncing, the add messages, import
  progress and summary, "Never synced", the "Sync now" disabled state,
  close-during-import calling `cancel`, and close calling
  `StopManualSync`.
- **Settings:** each required variable missing or empty →
  `MissingSetting` naming it; the prefix default; the API key value never
  appears in the message. Playwright doesn't apply
  because there is no browser UI.

## Open Questions / Risks

- [x] **New dependencies approved** and recorded in `tech.md` (runtime
      table and decision log, 2026-12-15).
  - `PySide6`: the UI
  - `tis-client[http,mysql]`: this brings in `httpx`, `PyMySQL` and
    `pydantic`
  - `pytest-qt`: UI tests
  - a MySQL 8.0.19+ server
- [x] **`structure.md` and `testing.md` updated** (2026-12-15).
  - **`structure.md`:** the desktop UI lives in
    `src/market_database/api/desktop/` instead of `frontend/src/`. Add it
    to the tree.
  - **`testing.md`:** it mandates Playwright for UI, so it needs a note
    that Qt UIs use `pytest-qt`.
- [x] **`TradingItemStore` behaviour confirmed** (2026-12-16).
  - Adding an id that is already a member, and removing a non-member,
    succeed rather than raise.
  - `resolve_trading_items` accepts 50 codes in one call, so
    `CHUNK_SIZE = 50` stays.
- [x] **The sink lock spans the whole run.** Confirmed by
      `specs/store-sync-integration/design.md`. One Sync Run is a single
      `SyncEngine.run_forever()` call under the sink lock, through
      verification and any rebuild. It uses the same sink (`build_sink`,
      the same URL and prefix) and records trigger `MANUAL` or `CRON`.
- [x] **Stories 6 and 7 end to end.** `store-sync-integration` now
      designs `RecordedSyncStatusReader` and `ManualSyncTrigger`. This
      feature's tests still use fakes. The end-to-end check belongs to
      `store-sync-integration`, which also wires the real adapters into
      `api/desktop/composition.py`.
- [ ] **Risk: an orphaned subscription can remain.** A code subscribed
      but not stored (failed add, or a window closed mid-chunk) stays
      subscribed in the `TradingItemStore` until it is retried. This is
      accepted by the requirements (reconciliation is out of scope), but
      the sync will download its data in the meantime.
