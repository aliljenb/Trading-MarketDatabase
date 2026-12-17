# Design: subscription

## Status

- [x] Draft
- [x] In Review
- [x] Approved (amended 2026-12-17: requesting codes, file limit 500, progress bars, failed lookup message; re-approved 2026-12-17; amended 2026-12-17: duration of a finished Sync Run, refresh every 0.5 s while one is running; re-approved 2026-12-17)

## Overview

A native desktop app written in Python with PySide6 manages the **internal
list** of **Subscribed Trading Items**, which is a table in the Market
Database's MySQL database. It also keeps the Market Database's
**Subscription** in the `TradingItemStore` matching that list. The whole
app runs as one process: the Qt UI is a driving adapter under
`api/desktop/` and calls application use cases directly. There is no HTTP
API. All `TradingItemStore` access goes through one infrastructure adapter
built on `tis-client`'s `StoreClient`. That adapter uses
`resolve_trading_items` to turn EODHD codes into Trading Item IDs,
`request_trading_item` to onboard codes the store doesn't hold yet, and
`add_to_subscription` / `remove_from_subscription` to change membership.

- **Adding a code (manual or file):** the code is subscribed in the
  `TradingItemStore` first and only then written to the internal list.
- **Requesting a code:** a code the store doesn't resolve is requested. One
  call onboards it and adds it to the Subscription in the same store
  transaction, so a requested code is never left onboarded but not
  subscribed. The app stores it at once and doesn't wait for the store's
  Backfill: its price data reaches the local copy through the change feed
  in a later Sync Run, with no change to `store-sync-integration`.
- **Deleting a code:** it is unsubscribed first. Then its price data is
  purged through `tis-client`'s MySQL sink. Then the code is removed from
  the internal list. The whole delete runs while holding the sink lock
  that a sync run also holds, so a delete can never overlap a sync.
- **CSV import:** a background **Import Job** processes the file in
  chunks of 50 codes. Each chunk uses one resolve call and one subscribe
  call, plus one request call per code that isn't onboarded. Results
  arrive in steps, so progress moves and the job can be cancelled between
  two requests. The UI polls the job for progress and cancels it when the
  window closes.
- **Progress bars:** the import bar shows codes processed. A manual add
  and a Sync Run show a busy bar, and a Sync Run also shows elapsed time.
- **Sync duration:** a finished Sync Run shows how long it took next to its
  end time. Most runs take less than a second, so the start and end time
  alone usually look the same. While a run is `running`, the status is read
  every 0.5 s, so the app doesn't show a run as running long after it ended.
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
  a list-wide aggregate, which would have to load every row to add one.

### Entities

| Entity | Identity | Key attributes | Invariants |
|--------|----------|-----------------|------------|
| `SubscribedTradingItem` (`domain/subscribed_trading_item/entities.py`) | `code: EodhdCode` | `trading_item_id: TradingItemId`, `added_at: datetime` (UTC, tz-aware) | Always has a `trading_item_id`. An instance exists only for a code that has been subscribed in the `TradingItemStore` (Story 4). It is created only through `SubscribedTradingItem.subscribed(code, trading_item_id, at)`. Equality and hash use `code` only. |

### Value Objects

| Value Object | Attributes | Validation rules |
|--------------|------------|-------------------|
| `EodhdCode` (`domain/subscribed_trading_item/value_objects.py`) | `value: str` | `EodhdCode.parse(raw)` **normalises** the input by trimming whitespace and converting to uppercase. It then requires `^[A-Z0-9_-]+\.[A-Z]+$` and raises `MalformedEodhdCode(raw)` if the input doesn't match. Instances are always normalised. Ordering is by `value`, which gives Story 1's alphabetical sort. |
| `TradingItemId` (same module) | `value: str` | Must be non-empty and start with `itm_`. The format belongs to the `TradingItemStore`, so this is only a sanity check. |
| `TradingItemsFile` (`domain/subscribed_trading_item/trading_items_file.py`) | `codes: tuple[EodhdCode, ...]` (distinct, in first-seen order), `malformed: tuple[str, ...]` (distinct normalised lines) | Built by `TradingItemsFile.parse(content: bytes)`, in this order: decode as UTF-8, otherwise raise `UnreadableTradingItemsFile`. Strip a leading BOM. Split on `\r\n`/`\n`. Strip one pair of surrounding `"`. Normalise each line and drop blank ones. If no lines remain, raise `EmptyTradingItemsFile`. De-duplicate. If more than `MAX_CODES = 500` distinct lines remain, raise `TooManyCodes(count, MAX_CODES)`. Finally, split the lines into well-formed codes and `malformed`. Multi-column lines are not split, so they end up malformed. |
| `ImportOutcome` (`domain/subscribed_trading_item/import_outcome.py`) | enum: `ADDED`, `REQUESTED`, `ALREADY_PRESENT`, `REJECTED_MALFORMED`, `REJECTED_UNKNOWN`, `REJECTED_UNSUPPORTED`, `FAILED` | Exactly the seven categories from Story 2. |
| `ImportSummary` (`domain/subscribed_trading_item/import_summary.py`) | `outcomes: Mapping[str, ImportOutcome]` (key = normalised code or malformed line) | Each key has exactly one outcome. `merge(other)` refuses overlapping keys. `count(outcome)` and `codes(outcome)` give sorted lists for the summary view. |
| `SyncRunSnapshot` (`domain/sync_run/value_objects.py`) | `state: SyncRunState` (`RUNNING`/`SUCCEEDED`/`FAILED`), `trigger: SyncRunTrigger` (`MANUAL`/`CRON`), `started_at: datetime`, `finished_at: datetime \| None`, `error: str \| None` | `finished_at` is `None` exactly when the state is `RUNNING`. `error` is non-`None` only when the state is `FAILED`. Datetimes are tz-aware UTC. This is a read-only view. The Sync Run itself belongs to `store-sync-integration`. `duration -> timedelta \| None` is derived, not stored: `finished_at - started_at`, or `None` when the run is `RUNNING` or its error is `INTERRUPTED` ("Interrupted"), because an abandoned run's end time is when it was noticed (Story 6). The constant `INTERRUPTED` moves from `entities.py` to `value_objects.py`, and `entities.py` imports it. |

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
| `TooManyCodes(count, limit)` | the file has more than 500 distinct lines (Story 2) |
| `UnknownEodhdCode(code)` | the `TradingItemStore` refuses a request because the code is not in its Symbols (Stories 2 and 3) |
| `UnsupportedEodhdCode(code, reason)` | the `TradingItemStore` refuses a request because of the code's exchange or asset type (Stories 2 and 3). `reason` is the enum `UnsupportedReason` (`EXCHANGE`, `ASSET_TYPE`) in the same module. |
| `RequestNotPermitted(cause)` | the `TradingItemStore` refuses a request because the API key may not request trading items (Stories 2 and 3). A subclass of `TradingItemStoreError`, so code that handles any store failure also handles this one. |
| `LookupFailed(cause)` | the read-only lookup of a code fails, or gives no answer for it, so it is unknown whether the code is onboarded (Story 3). A subclass of `TradingItemStoreError`, like `RequestNotPermitted`. |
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
    `unknown` means "not onboarded": the code may still be onboardable.
    Every failure is raised as `LookupFailed`.
  - `request(code: EodhdCode) -> TradingItemId`: onboards the code and
    adds it to the Subscription, both or neither. A code that has been
    onboarded in the meantime counts as success, so a retry is safe. It
    raises `UnknownEodhdCode`, `UnsupportedEodhdCode` or
    `RequestNotPermitted` on a refusal.
  - `subscribe(ids: Sequence[TradingItemId]) -> None`: an id that is
    already a member counts as success.
  - `unsubscribe(ids: Sequence[TradingItemId]) -> None`: an id that is not
    a member counts as success.

  Every method raises `TradingItemStoreError` on any other failure. The
  subscription name comes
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
| `SubscribeCodes.execute(codes)` | `Sequence[EodhdCode]` (at most one chunk) | repository `present`/`add`, gateway `resolve`/`subscribe`/`request`, `SubscribedTradingItem.subscribed`, `ImportSummary` | `Iterator[SubscribeResult]`. This is the shared core of Stories 2–4; its steps are listed under § Subscribing a chunk. |
| `AddTradingItem.execute(raw)` | `str` | `EodhdCode.parse`, `SubscribeCodes` | `AddResultDto` with `outcome` `"added"`, `"requested"` or `"already_present"`. `MalformedEodhdCode` is raised before any outbound call. For a rejected or failed code it raises the cause from the `SubscribeResult`: `UnknownEodhdCode`, `UnsupportedEodhdCode`, `RequestNotPermitted`, `LookupFailed`, `TradingItemStoreError` or `PersistenceError`. |
| `ImportTradingItemsFile.start(content)` | `bytes` | `TradingItemsFile.parse` | `ImportJob`. Parsing errors (`UnreadableTradingItemsFile`, `EmptyTradingItemsFile`, `TooManyCodes`) are raised synchronously, before any change. On success it returns a started job. |
| `ImportJob` (`application/subscribed_trading_item/import_job.py`) | built by `ImportTradingItemsFile` | `TradingItemsFile`, `SubscribeCodes`, `ImportSummary` | Runs on a `threading.Thread(daemon=True)`. It first records every malformed line as `REJECTED_MALFORMED`, then calls `SubscribeCodes` on chunks of `CHUNK_SIZE = 50`. It merges each `SubscribeResult` as it arrives and adds its codes to `processed`. After each result, and between chunks, it checks a cancel flag. If a chunk raises an unexpected exception, the chunk's codes without an outcome become `FAILED` and the job carries on. Once a result's causes contain `RequestNotPermitted`, the job sets `request_not_permitted`. `progress() -> ImportProgressDto` is safe to call from another thread because it takes a lock. `cancel()` stops the job after the step in progress. `wait(timeout)` waits for the job to end. |
| `DeleteTradingItem.execute(raw)` | `str` | `SyncExclusion.hold`, repository `get`/`remove`, gateway `unsubscribe`, `PriceDataStore.purge` | `None`. Inside `hold()`: `get`, and return if absent (no-op); otherwise `unsubscribe([id])`, then `purge(id)`, then `remove(code)`. Any exception stops the sequence, and the steps already done stay done. The fixed order guarantees Story 5's rule that the code is "still in the list, or gone with no price data". A retry finishes the job, because `unsubscribe` and `purge` are idempotent. |
| `StartManualSync.execute()` | none | `SyncTrigger` | `None`; passes `SyncInProgress` through |
| `StopManualSync.execute(timeout=5.0)` (`application/sync_run/commands.py`) | `float` | `SyncTrigger` | `None`; calls `shutdown(timeout)` |

### Subscribing a chunk

`SubscribeCodes.execute(codes)` is a generator. Each `SubscribeResult`
(frozen dataclass: `summary: ImportSummary`, `causes: Mapping[str,
Exception]` with the cause of every `REJECTED_*` and `FAILED` code) covers
codes that no earlier result covered. Together they cover every code in
the chunk. It replaces today's `execute` and `execute_detailed`.

1. Read the codes already present → `ALREADY_PRESENT`. A
   `PersistenceError` here makes the whole chunk `FAILED`.
2. Resolve the rest in one call. `LookupFailed` makes them all `FAILED`,
   and nothing is requested: a failed lookup says nothing about whether a
   code is onboarded (Story 3). If the answer leaves out a code, only that
   code is `FAILED`, with `LookupFailed` as its cause.
3. Subscribe all resolved ids in one call and `add` each code → `ADDED`.
   If the call fails, the resolved codes are `FAILED`. If one `add`
   raises `PersistenceError`, that one code is `FAILED`.
4. **Yield** one result for steps 1–3, unless it is empty.
5. For each code the store did not resolve, one at a time: `request` it,
   `add` it → `REQUESTED`, and **yield** a result for that code.
   - `UnknownEodhdCode` → `REJECTED_UNKNOWN`.
   - `UnsupportedEodhdCode` → `REJECTED_UNSUPPORTED`.
   - `TradingItemStoreError` or `PersistenceError` → `FAILED`; the next
     code is still tried.
   - `RequestNotPermitted` → this code and every remaining code of step 5
     are `FAILED` in one last result. Trying them would only be refused
     again.

The caller cancels by not asking for the next result. Because a yield
comes only after the codes it covers are stored, cancelling between two
results leaves no code subscribed but not stored. Nothing is rolled back
after a failure. A retry repairs it (Story 4): a requested code whose
`add` failed is onboarded by then, so it is resolved, subscribed and
reported as `ADDED`.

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
- `AddResultDto(code: str, outcome: Literal["added", "requested",
  "already_present"])`
- `ImportProgressDto(processed: int, total: int, state: Literal["running",
  "finished", "cancelled"], summary: ImportSummaryDto,
  request_not_permitted: bool)`
- `ImportSummaryDto(counts: dict[str, int], codes: dict[str, list[str]])`.
  The keys are the `ImportOutcome` names. `codes` omits
  `ALREADY_PRESENT`, which shows a count only (Story 2).
- `SyncStatusDto(state: str, trigger: str, started_at: datetime,
  finished_at: datetime | None, error: str | None, duration: timedelta |
  None)`. Times are UTC, and the UI converts them to local time.
  `GetSyncStatus` copies `duration` from the snapshot, so the UI never
  decides when a duration is meaningful.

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
| `TisTradingItemStoreGateway` (`infrastructure/tis/trading_item_store_gateway.py`) | `TradingItemStoreGateway` | Wraps `StoreApi` (a `StoreClient` in production, `FakeStore` in tests) and maps `resolve_trading_items(codes=…)`, `request_trading_item(code, subscribe=[subscription])`, `add_to_subscription` and `remove_from_subscription`. Request refusals are mapped by `request_refusals.py`. Any failure of `resolve_trading_items`, including a malformed answer, is mapped to `LookupFailed`; every other failure is mapped to `TradingItemStoreError`. The store returns full `Subscription`s; the adapter ignores them. |
| `request_refusals.py` (`infrastructure/tis/request_refusals.py`, `refusal_of(code, error)`) | none (helper of the gateway) | Maps a `StoreApiError` to a domain exception by its problem code, or returns `None` if it is not a refusal: `unknown_provider_symbol` → `UnknownEodhdCode`; `unsupported_exchange` and `unsupported_asset_type` → `UnsupportedEodhdCode`; `insufficient_scope` → `RequestNotPermitted`. An invalid key (401) and `subscription_forbidden` are not refusals, so they stay a `TradingItemStoreError`. |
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
| `AddTradingItemView` (`add_trading_item_view.py`) | Text field and Add button. Blank input is rejected locally (Story 3). Shows a one-line message. While busy it shows a busy bar, which is a `QProgressBar` with range 0–0. | — |
| `AddTradingItemPresenter` (`add_trading_item_presenter.py`) | Sets the view busy, runs `AddTradingItem` in the background and maps each result or exception to a message that names the code (see § Messages). Emits `items_changed` when the code was added or requested. | `AddTradingItem` |
| `ImportView` (`import_view.py`) | File-picker button, a `QProgressBar` with range 0–`total` and value `processed`, the label "_n_ of _N_ codes processed", a note line (see § Messages) and a summary table of counts plus code lists. The bar is shown only while `state` is `running`; the label stays. | `ImportProgressDto` |
| `ImportPresenter` (`import_presenter.py`) | Reads the chosen file and calls `ImportTradingItemsFile.start`. Polls `job.progress()` every 1 s with a `QTimer` (satisfying the 2 s rule), and emits `items_changed` when the job finishes. `shutdown()` cancels the job and waits up to 5 s. | `ImportTradingItemsFile`, `ImportJob` |
| `SyncStatusView` (`sync_status_view.py`) | Shows state, trigger, start and end time in local time, the error or "Never synced", and the duration in parentheses after the end time when `duration` is not `None`, e.g. "2026-12-17 16:07:41 (0.1 s)", and a "Sync now" button that is disabled while running. `show_elapsed(text \| None)` shows a busy bar with the elapsed time, or hides both for `None`. | `SyncStatusDto \| None` |
| `SyncStatusPresenter` (`sync_status_presenter.py`) | Refreshes on start, after "Sync now" and then for as long as the app is open: every 0.5 s while the last status read is `running`, otherwise every 5 s (Story 6 requires at least every 10 s while `running`). See § Refresh interval. While `running`, a second `QTimer` updates the elapsed time every 1 s from `started_at` and an injected clock, without reading the database. It never shows a negative time. Emits `sync_running_changed` to the list presenter. `shutdown()` stops both timers and calls `StopManualSync` (5 s). | `GetSyncStatus`, `StartManualSync`, `StopManualSync` |

The busy bar works the same for a manual run and a cron run, because the
presenter only uses the recorded Sync Run. Today the presenter stops
refreshing when no run is `running`, so a cron run that starts while the
app is open goes unnoticed. Refreshing all the time fixes that: the run
appears, and Delete is disabled, within 5 s. Each refresh is a few small
reads from the Market Database.

### Refresh interval

- **One timer, two intervals.** The presenter's refresh `QTimer` gets a new
  interval when a status read shows that a run started or ended:
  `RUNNING_REFRESH_INTERVAL_MS = 500` or `REFRESH_INTERVAL_MS = 5000`. Both
  are constructor arguments, so tests can shorten them. The interval is only
  set when it changes, because `QTimer.setInterval` restarts the timer.
- **Reads never pile up.** A refresh is skipped while the previous one is
  still going, as today. A failed read keeps the current interval.
- **Cron runs too.** The presenter only uses the recorded Sync Run, so a cron
  run is refreshed every 0.5 s once it has been noticed. A cron run shorter
  than 5 s can start and end between two reads. The app then shows it as
  finished without having shown it as running.
- **The sync lock is not disturbed.** The abandoned-run check tries the lock
  only when a run is recorded as `running`. The live run holds the lock then,
  so the try fails at once.

### Duration text

`format_duration(duration: timedelta) -> str` (`elapsed_time.py`) rounds down
to the precision shown:

| Duration | Text |
|----------|------|
| below 0.1 s | `< 0.1 s` |
| from 0.1 s, below 1 minute | `0.4 s`, `59.9 s` |
| from 1 minute, below 1 hour | `2:05` |
| from 1 hour | `1:02:05` |

It works in whole microseconds, so no float rounding can turn 59.96 s into
"60.0 s". It shares the `M:SS` / `H:MM:SS` part with `format_elapsed`, whose
own text doesn't change.

### Messages

| Case | Text |
|------|------|
| Requested (manual) | "Requested {code}. Its price data arrives with a later sync." |
| `UnknownEodhdCode` | "{code} is not in the TradingItemStore's Symbols." |
| `UnsupportedEodhdCode`, `EXCHANGE` | "{code} can't be added: the TradingItemStore doesn't support its exchange." |
| `UnsupportedEodhdCode`, `ASSET_TYPE` | "{code} can't be added: the TradingItemStore doesn't support its asset type." |
| `RequestNotPermitted` (manual) | "Could not add {code}: the API key may not request trading items. It needs the scope trading_items:request." |
| `LookupFailed` (manual) | "{code} could not be checked: the TradingItemStore call failed. Nothing was changed. Try again." |
| Import note, at least one `REQUESTED` | "Price data for the requested codes arrives with a later sync." |
| Import note, `request_not_permitted` | "Codes that aren't onboarded failed: the API key may not request trading items. It needs the scope trading_items:request." |

The other messages are unchanged. A `TradingItemStoreError` that is not a
`LookupFailed` comes from the subscribe or request call, so it keeps "Could
not add {code}: …". That text doesn't say that nothing was changed, because
the store may have subscribed the code before the failure. An import shows
no separate text for a failed lookup: the codes are counted as Failed. The
presenter checks `RequestNotPermitted` and `LookupFailed` before their base
class `TradingItemStoreError`. The
summary table labels the new outcomes "Requested" and "Rejected -
unsupported". `application/errors.py` re-exports the new exceptions and
`UnsupportedReason`.

### State management

Each presenter owns the state for its own panel. Panels communicate only
through Qt signals that `MainWindow` connects: `items_changed` →
list reload, and `sync_running_changed` → Delete enabled/disabled.
Nothing is cached across panels. The internal list is always re-read from
MySQL, so it stays correct across restarts (Story 1). Closing the window
mid-import cancels the job, which stops after the step in progress.
Finished codes stay added. If that step outlasts the 5 s wait (a store
call can take up to 60 s to time out), its codes may be subscribed
without being stored. Resubmitting the file repairs those codes
(Story 2/4).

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
| `UnsupportedReason` | Names why the store doesn't support a code. |
| `LookupFailed` | Reports that a code could not be checked in the store. |
| `SubscribedTradingItemRepository` | Port for persisting Subscribed Trading Items. |
| `TradingItemStoreGateway` | Port for this context's calls to the `TradingItemStore`. |
| `PriceDataStore` | Port for deleting local price data of one Trading Item. |
| `SyncExclusion` | Port for keeping a change from overlapping a Sync Run. |
| `SyncStatusReader` | Port for reading the latest Sync Run. |
| `SyncTrigger` | Port for starting a manual Sync Run. |
| `SubscribeCodes` | Turns one chunk of codes into subscriptions with an import outcome per code. |
| `SubscribeResult` | Reports the outcomes of one step of a chunk. |
| `AddTradingItem` | Runs the manual-add use case for one raw input. |
| `ImportTradingItemsFile` | Starts an Import Job for a submitted file. |
| `ImportJob` | Runs one file's import in the background. |
| `ChunkSubscriber` (`import_job.py`) | Protocol for the one call `ImportJob` makes to `SubscribeCodes`. |
| `StepResult` (`import_job.py`) | Protocol for what `ImportJob` reads from a `SubscribeResult`. |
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
| `refusal_of` | Maps a refused request to its domain exception. |
| `TisPriceDataStore` | Purges one Trading Item's data through the `tis-client` sink. |
| `TisSyncExclusion` | Maps the `tis-client` sink lock to `SyncExclusion`. |
| `Unavailable*` sync adapters | Stand in for sync ports until `store-sync-integration` provides them. |
| `composition.py` | Builds the desktop app's object graph. |
| Each `*_view.py` | Renders one panel. |
| Each `*_presenter.py` | Mediates between one panel's view and its use cases. |
| `format_elapsed` (`elapsed_time.py`) | Formats how long a Sync Run has been running. |
| `format_duration` (`elapsed_time.py`) | Formats how long a finished Sync Run took. |
| `MainWindow` | Composes the panels into one window. |

## Testing Strategy

Tests mirror `src/` under `tests/market_database/…`.

- **Domain** (pure, no mocks):
  - `EodhdCode` normalisation, plus the well-formed and malformed examples
    from the requirements
  - `TradingItemsFile`: BOM, quotes, CRLF, blanks, duplicates, header
    line, multi-column line, non-UTF-8, empty file, and 500 vs 501
    distinct lines
  - `ImportSummary` merge and counts
  - `SubscribedTradingItem` identity
  - `SyncRunSnapshot` invariants
  - `SyncRunSnapshot.duration`: succeeded, failed, running (`None`) and
    interrupted (`None`)
- **Application**: in-memory fakes for the repository, `PriceDataStore`,
  `SyncExclusion` and sync ports. The gateway is
  `TisTradingItemStoreGateway` over `tis_client.testing.FakeStore`, using
  `fail_next` to simulate outages. Cases:
  - every Story 2/3/4 outcome, with onboardable codes seeded through
    `FakeStore.add_listings` and refusals through `fail_next`
  - a request subscribes the code in the same call, and a failed lookup
    requests nothing
  - a failed lookup and a code missing from the answer have `LookupFailed`
    as cause; a failed subscribe or request call doesn't
  - one failed request leaves the other codes unaffected, while
    `RequestNotPermitted` stops further requests in the chunk
  - a requested code whose local `add` fails is `ADDED` on retry
  - cancelling between two requests: finished codes are stored, the rest
    are neither requested nor stored
  - a chunk failure leaves the other chunks unaffected
  - a local `add` failure followed by a retry
  - every failure point of the delete sequence, followed by a retry
  - delete while `SyncInProgress`
  - `ImportJob` cancel between chunks, progress after every requested
    code, and an unexpected exception halfway through a chunk
  - resubmitting the same file → all `ALREADY_PRESENT` and zero
    `TradingItemStore` writes, checked with `FakeStore.calls`
- **Infrastructure integration** (`@pytest.mark.integration`, needs a
  MySQL 8 test database from `MARKET_DB_TEST_MYSQL_URL`):
  - the repository adapter: idempotent add and remove, sorting
  - `ensure_schema` run twice
  - `TisPriceDataStore` purge
  - `TisSyncExclusion` against a lock held by a second sink instance
- **Refusal mapping** (no server): each problem code in
  `request_refusals.py`, plus a 401, a 422 with another code and an error
  without a problem body, which are not refusals.
- **UI**: `pytest-qt` drives the PySide6 views and presenters with
  fake use cases. It covers the empty state, the delete confirmation and
  cancel, Delete disabled while syncing, every message in § Messages, the
  busy bar during an add, the import bar's value and its hiding at the
  end, the import summary, the sync busy bar and elapsed time (manual and
  cron, with a fake clock) and their hiding when the run ends, the duration
  after the end time and its absence for a running and an interrupted run,
  the switch to the running refresh interval and back, a cron run
  that starts while the app is idle, "Never synced", the "Sync now" disabled state,
  close-during-import calling `cancel`, and close calling
  `StopManualSync`.
- **Duration text** (pure): `format_duration` on both sides of each limit
  (0.1 s, 1 minute, 1 hour), and 59.96 s as `59.9 s`.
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
- [x] **Accepted risk: an orphaned subscription can remain**
      (2026-12-17). The requirements put reconciliation and rollback out
      of scope. A code is subscribed but not stored only when:
  - its local `add` fails, or
  - the app closes or crashes during a step, before that step's `add`.

  The code then stays subscribed, and the sync downloads its data, until
  the trader adds it again. Storing each requested code before the next
  request keeps this to one code in the request step. In the batch step it
  can be up to 50.
- [x] **Requesting confirmed against the `TradingItemStore` and
      `tis-client` 0.18.0 source** (2026-12-17).
  - `request_trading_item(code, subscribe=[name])` registers the item and
    adds it to the subscription in one transaction. It returns at once
    and is idempotent.
  - The symbol check reads the store's saved Symbol Lists, so a request
    makes no external call itself. The Backfill it queues does.
  - The Backfill emits one change event per bar, so the sync picks the
    data up from the feed.
- [x] **Accepted risk: external quota** (checked 2026-12-17 against the
      `TradingItemStore`'s specs and code, default settings).
  - **Once per code:** a Backfill takes about 3 calls to the external
    provider (splits, dividends, daily bars), so a full file takes about
    1,500 of the 100,000 daily calls.
  - **Every trading day per code:** live updates take about 7 calls (`US`)
    or 9 (`ST`) at the hourly production cadence. 500 codes take about
    3,500–4,500 calls a day for as long as they stay onboarded.
  - The store defers Backfills to the next day when the day's quota runs
    low, so a large import delays price data but doesn't use up the quota.
  - The store's capacity check covers subscription rules, not single
    requests, so nothing stops many large files from adding up. The 500
    limit is per file. The store's console shows the projected daily cost.
- [x] **Rate limiting during a large import: no extra code** (2026-12-17).
      The store allows 20 calls a second per client with bursts of 100, and
      the job sends one call at a time. `tis-client` waits when the store
      reports that no calls are left. A refusal is still possible if a
      Sync Run on the same client takes the last call. That code is
      `FAILED` and can be resubmitted.
- [x] **The API key needs `trading_items:request`.** The user confirmed
      on 2026-12-17 that their key has it.
  - The tasks must still update `docs/installation.md`, which asks only
    for `read` and `subscriptions:write`: the scope, the 500-code limit
    and troubleshooting.
  - With a key that lacks the scope, adding codes that are already
    onboarded still works.
