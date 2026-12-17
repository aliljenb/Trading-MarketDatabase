# Tasks: subscription

## Status

- [x] Draft
- [x] In Review
- [x] Approved (amended 2026-12-17 for the amended requirements and design, and with the Failed lookup message tasks; the tasks above the Amendment heading are done and unchanged; re-approved 2026-12-17; amended 2026-12-17 with the Sync duration and refresh tasks; re-approved 2026-12-17)

## How to use this file

Each task must name the exact file(s) and function/class/method it creates
or changes, and cite the design.md section it implements. Vague tasks
("wire up the backend") are not allowed — split them until each one is a
single, independently completable unit of work with a clear file target.

Conventions used below:

- **IDs.** Each implementation task has an ID (`D4`). Its test task has the
  same ID plus `t` (`D4t`) and comes right after it. Do both, then run the
  checks, then stop (one task pair at a time).
- **Checks after every pair:** `pytest`, `ruff check . && ruff format .`
  and `mypy`.
- **Paths.** `src/` means `src/market_database/`, and `tests/` means
  `tests/market_database/`. Tests mirror the source tree.
- **References.** `design §` names a section of `specs/subscription/design.md`.
  `Story n` names a story of `specs/subscription/requirements.md`.
- **Integration tests** are marked `@pytest.mark.integration`, need a MySQL
  8.0.19+ server, and read `MARKET_DB_TEST_MYSQL_URL` (`testing.md`). They
  are skipped when it is unset.
- **UI tests** use `pytest-qt` (`testing.md`). Playwright doesn't apply.

## Clarifications (not in design.md)

The design leaves four small points open. These tasks settle them, with
your answers. They can be back-ported into design.md through
`/spec-design subscription` if you want the design to say so too.

1. **`UnavailableSyncTrigger.start_manual()`** raises a new
   `SyncNotConfigured` domain exception (`domain/sync_run/exceptions.py`).
   The UI never calls it, because the button is disabled when
   `available` is `False`.
2. **Shared worker helper.** Presenters run outbound calls off the UI
   thread through one small module, `api/desktop/background_task.py`
   (`run_in_background`), instead of each carrying its own `QRunnable`.
3. **`StartManualSync.available`.** The use case also exposes a read-only
   `available: bool` that forwards `SyncTrigger.available`, so
   `SyncStatusPresenter` can disable "Sync now" with the "Sync not
   configured" tooltip (design § Components) without importing the domain.
4. **`MalformedTradingItemId`.** The design says a `TradingItemId` must be
   non-empty and start with `itm_`, but names no exception. Task D3 adds
   `MalformedTradingItemId` to `exceptions.py` so the domain doesn't
   raise a bare `ValueError` (`backend.md`).

## Amendment 2026-12-17

Requirements and design were amended: codes the `TradingItemStore` has in
its Symbols but hasn't onboarded are requested (Stories 2 and 3), the file
limit is 500, and progress bars are shown (Stories 2, 3 and 6). Every task
before this heading is done and stays ticked. The tasks under
**Amendment tasks** change that code. Where one overrides an earlier task,
it says so. Do them in the order of § Task Dependencies. Deviations found
during implementation go in `implementation-notes.md`, as before. The one
that is already known: design § Subscribing a chunk replaces
`execute_detailed` (note A3/A4 there).

Four small points the design leaves open, settled here:

1. **Elapsed time format** (U17, U18): `M:SS` below one hour, `H:MM:SS`
   from one hour, shown as `Elapsed 1:23`.
2. **Clock for the elapsed time** (U18): `SyncStatusPresenter` takes
   `clock: Callable[[], datetime] = lambda: datetime.now(UTC)` so tests
   can fake the time.
3. **`ImportProgressDto.request_not_permitted`** (A12) defaults to `False`,
   so the many tests that build the DTO without it keep working.
4. **`FakeStore` refusals.** `FakeStore.request_trading_item` only
   reproduces `unknown_provider_symbol`. Tests get the other refusals
   with `FakeStore.fail_next(StoreError(context=CallContext(status=422,
   problem=Problem(...))), method="request_trading_item")` (F2 adds a
   builder for it).

## Task order

This follows domain → application → infrastructure → API, with one
exception. `TisTradingItemStoreGateway` (task I1) is built **before** the
application layer, because design § Testing Strategy has the application
tests run over it with `FakeStore`. Infrastructure depends only on domain
ports, so this respects the dependency direction.

## Project setup

- [x] **S1** `requirements.txt` and `requirements-dev.txt` (new, repo root)
      — `requirements.txt`: `tis-client[http,mysql]>=0.18,<0.19` and
      `PySide6`. `requirements-dev.txt`: `-r requirements.txt`, `pytest`,
      `pytest-cov`, `pytest-qt`, `ruff`, `mypy`. Per `tech.md` (pip +
      `requirements.txt`) and design § Open Questions (dependencies
      approved). The `<0.19` bound is the decision recorded in
      `specs/store-sync-integration/design.md` § Open Questions.
      **Test:** `pip install -r requirements-dev.txt` succeeds in a clean
      venv, and `python -c "import tis_client, PySide6, pytestqt"` exits 0.
- [x] **S2** `pyproject.toml` — extend `[tool.pytest.ini_options]` with
      `pythonpath = ["src"]`, `testpaths = ["tests"]` and the marker
      `integration: needs MARKET_DB_TEST_MYSQL_URL`. Add `[tool.ruff]`
      (`line-length = 100`, `target-version = "py312"`) and `[tool.mypy]`
      (`python_version = "3.12"`, `strict = true`, `mypy_path = "src"`,
      `packages = ["market_database"]`). Per `tech.md` (ruff, mypy,
      pytest). **Test:** `pytest --collect-only`, `ruff check .` and `mypy`
      all exit 0 on the current package stubs.
- [x] **S3** `.claude/rules/tech.md` — change the `tis-client` row to
      `≥ 0.18.0, < 0.19`, and add a Decision-log row for the pin (reason:
      the sync driver and the sink schema version 4 query depend on 0.18
      behaviour; see `store-sync-integration` design). Remove the stray
      `PyQt6` row and the `=======` merge leftover in the runtime table
      (PySide6 is the decided toolkit, Decision log 2026-12-15).
      **Test:** the table renders with only the `tis-client` and `PySide6`
      rows (read it back).
- [x] **S4** `tests/market_database/conftest.py` — fixtures
      `mysql_url` (returns `MARKET_DB_TEST_MYSQL_URL`, or
      `pytest.skip`s when unset), `table_prefix` (returns `"tist_"`) and
      `clean_database(mysql_url, table_prefix)`. The last one drops, before
      and after the test, only the tables this project creates
      (`subscribed_trading_items`, `sync_runs` and every table starting
      with `table_prefix`), through PyMySQL. Per `testing.md`.
      **Test:** `tests/market_database/test_conftest.py` — the fixture
      skips when the variable is unset (using `monkeypatch.delenv`).

## Domain Layer

All files are under `src/domain/subscribed_trading_item/` unless noted.
They import only the standard library and other domain modules.

- [x] **D1** `exceptions.py` — implement `MalformedEodhdCode(raw)`,
      `UnreadableTradingItemsFile`, `EmptyTradingItemsFile`,
      `TooManyCodes(count, limit)`, `UnknownEodhdCode(code)`,
      `TradingItemStoreError(cause)` and `PersistenceError(cause)` per
      design § Domain Exceptions (Stories 2, 3, 4, 5).
- [x] **D1t** `tests/domain/subscribed_trading_item/test_exceptions.py` —
      each exception keeps its arguments as attributes and has a message
      naming them (code, count and limit).
- [x] **D2** `value_objects.py` — implement `EodhdCode` (frozen,
      ordered by `value`; `EodhdCode.parse(raw)` trims, uppercases, then
      requires `^[A-Z0-9_-]+\.[A-Z]+$`, else raises `MalformedEodhdCode`)
      per design § Value Objects (Stories 1, 3).
- [x] **D2t** `tests/domain/subscribed_trading_item/test_value_objects.py`
      — `EodhdCode`: normalisation (`" aapl.us "` → `AAPL.US`), the
      well-formed examples `AAPL.US` and `VOLV-B.ST`, malformed cases
      (empty, no dot, two dots, a digit in the exchange part, spaces
      inside), ordering and hashing.
- [x] **D3** `value_objects.py` — add `TradingItemId` (frozen; non-empty
      and starting with `itm_`, else `ValueError` subclass declared in
      `exceptions.py` as `MalformedTradingItemId`) per design § Value
      Objects. Add `MalformedTradingItemId` to `exceptions.py` in this
      task.
- [x] **D3t** same test file as D2t — valid ids, empty id, wrong prefix.
- [x] **D4** `entities.py` — implement `SubscribedTradingItem`
      (`code`, `trading_item_id`, `added_at`; classmethod
      `subscribed(code, trading_item_id, at)`; `at` must be tz-aware UTC;
      `__eq__` and `__hash__` on `code` only) per design § Entities
      (Stories 1, 4).
- [x] **D4t** `tests/domain/subscribed_trading_item/test_entities.py` —
      equal by code regardless of id or time, a naive datetime is
      rejected, usable in a set.
- [x] **D5** `trading_items_file.py` — implement `TradingItemsFile`
      (`codes`, `malformed`, `MAX_CODES = 2_000`, `parse(content: bytes)`)
      with the exact parse order in design § Value Objects: UTF-8 decode
      (`UnreadableTradingItemsFile`), strip BOM, split `\r\n` and `\n`,
      strip one pair of `"`, normalise and drop blanks
      (`EmptyTradingItemsFile`), de-duplicate (`TooManyCodes` above 2,000
      distinct lines), split into well-formed and malformed (Story 2).
- [x] **D5t** `tests/domain/subscribed_trading_item/test_trading_items_file.py`
      — BOM, quoted lines, CRLF, blank lines, duplicates, header line,
      multi-column line (malformed), non-UTF-8, empty file, whitespace-only
      file, and exactly 2,000 vs 2,001 distinct lines.
- [x] **D6** `import_outcome.py` — implement `ImportOutcome` enum
      (`ADDED`, `ALREADY_PRESENT`, `REJECTED_MALFORMED`,
      `REJECTED_UNKNOWN`, `FAILED`) per design § Value Objects (Story 2).
- [x] **D6t** `tests/domain/subscribed_trading_item/test_import_outcome.py`
      — exactly those five members.
- [x] **D7** `import_summary.py` — implement `ImportSummary`
      (`outcomes: Mapping[str, ImportOutcome]`, `merge(other)` refusing
      overlapping keys, `count(outcome)`, `codes(outcome)` sorted) per
      design § Value Objects (Story 2).
- [x] **D7t** `tests/domain/subscribed_trading_item/test_import_summary.py`
      — merge of disjoint summaries, overlapping keys refused, counts,
      sorted code lists, immutability.
- [x] **D8** `repository.py` — define the `SubscribedTradingItemRepository`
      protocol (`list_all`, `get`, `present`, `add`, `remove`; `add` is
      idempotent and `remove` is a no-op for an absent code; all raise
      `PersistenceError`) per design § Repository Interfaces.
- [x] **D8t** `tests/domain/subscribed_trading_item/repository_contract.py`
      — a reusable contract class `SubscribedTradingItemRepositoryContract`
      (abstract fixture `repository`): `list_all` sorted by code and each
      code once, `add` twice leaves one row, `remove` of an absent code is
      fine, `get` returns `None` for an absent code, `present` returns only
      existing codes. It is run against the in-memory fake (F1t) and the
      MySQL adapter (I6t).
- [x] **D9** `trading_item_store_gateway.py` — define the
      `TradingItemStoreGateway` protocol (`resolve`, `subscribe`,
      `unsubscribe`; `subscribe` and `unsubscribe` are idempotent; all
      raise `TradingItemStoreError`) and the frozen dataclass
      `Resolution(resolved: Mapping[EodhdCode, TradingItemId],
      unknown: frozenset[EodhdCode])` per design § Repository Interfaces.
- [x] **D9t** `tests/domain/subscribed_trading_item/test_trading_item_store_gateway.py`
      — `Resolution` is frozen and compares by value. (Protocol behaviour
      is covered by I1t.)
- [x] **D10** `price_data_store.py` — define the `PriceDataStore` protocol
      (`purge(trading_item_id: TradingItemId) -> None`, raises
      `PersistenceError`) per design § Repository Interfaces (Story 5).
- [x] **D10t** Covered by F1t (the in-memory fake must satisfy the
      protocol under `mypy`) and I7t (the real adapter).
- [x] **D11** `src/domain/sync_run/value_objects.py` — implement
      `SyncRunState` (`RUNNING`, `SUCCEEDED`, `FAILED`),
      `SyncRunTrigger` (`MANUAL`, `CRON`) and `SyncRunSnapshot` (`state`,
      `trigger`, `started_at`, `finished_at`, `error`; `finished_at` is
      `None` exactly when `RUNNING`; `error` only when `FAILED`;
      datetimes tz-aware UTC) per design § Value Objects (Story 6).
- [x] **D11t** `tests/domain/sync_run/test_value_objects.py` — every valid
      combination, `finished_at` set on a running run rejected, `error` on a
      succeeded run rejected, naive datetimes rejected.
- [x] **D12** `src/domain/sync_run/exceptions.py` — implement
      `SyncInProgress` and `SyncNotConfigured` (clarification 1) per
      design § Domain Exceptions (Stories 5, 7).
- [x] **D12t** `tests/domain/sync_run/test_exceptions.py` — both are
      distinct exception types with readable messages.
- [x] **D13** `src/domain/sync_run/sync_exclusion.py` — define the
      `SyncExclusion` protocol (`hold() -> AbstractContextManager[None]`;
      raises `SyncInProgress` when already taken) per design §
      Repository Interfaces (Story 5).
- [x] **D13t** Covered by F1t and I8t.
- [x] **D14** `src/domain/sync_run/sync_status_reader.py` — define the
      `SyncStatusReader` protocol (`latest()` and `latest_succeeded()`,
      both `-> SyncRunSnapshot | None`) per design § Repository
      Interfaces (Story 6).
- [x] **D14t** Covered by F1t and I9t.
- [x] **D15** `src/domain/sync_run/sync_trigger.py` — define the
      `SyncTrigger` protocol (read-only `available: bool`,
      `start_manual() -> None` raising `SyncInProgress`,
      `shutdown(timeout: float) -> None`) per design § Repository
      Interfaces (Story 7).
- [x] **D15t** Covered by F1t and I9t.

## Test fakes

- [x] **F1** `tests/fakes.py` — in-memory implementations:
      `InMemorySubscribedTradingItemRepository`, `InMemoryPriceDataStore`,
      `InMemorySyncExclusion`, `InMemorySyncStatusReader` and
      `InMemorySyncTrigger`. Each records its calls and has
      `fail_next(exception, method=None)` to inject a failure. The
      exclusion fake can be pre-held to raise `SyncInProgress`. Per design
      § Testing Strategy (Application).
- [x] **F1t** `tests/test_fakes.py` — each fake satisfies its protocol
      (assigned to a protocol-typed variable, checked by `mypy`), failure
      injection works once and then clears, and
      `InMemorySubscribedTradingItemRepository` passes
      `SubscribedTradingItemRepositoryContract` (D8t).

## Infrastructure prerequisite for the application tests

- [x] **I1** `src/infrastructure/tis/trading_item_store_gateway.py` —
      implement `TisTradingItemStoreGateway(api: StoreApi,
      subscription: str)` over `tis_client`'s `StoreApi`: `resolve` →
      `resolve_trading_items(codes=…)` split into `Resolution`,
      `subscribe` → `add_to_subscription`, `unsubscribe` →
      `remove_from_subscription`; every `StoreApiError` becomes
      `TradingItemStoreError`; the returned `Subscription`s are ignored.
      Read `tis_client.application.ports.store_api` first for the exact
      signatures. Per design § Repository Implementations (Stories 2, 3, 4,
      5).
- [x] **I1t** `tests/infrastructure/tis/test_trading_item_store_gateway.py`
      — over `tis_client.testing.FakeStore`: resolve known and unknown
      codes, subscribe twice, unsubscribe a non-member, 50 codes in one
      resolve call, and `fail_next(...)` errors mapped to
      `TradingItemStoreError`. Checks the calls made with `FakeStore.calls`.

## Application Layer

All files are under `src/application/`.

- [x] **A1** `subscribed_trading_item/dto.py` — implement frozen
      dataclasses `SubscribedTradingItemDto`, `AddResultDto`,
      `ImportSummaryDto` and `ImportProgressDto` (`state` is
      `Literal["running", "finished", "cancelled"]`) per design § DTOs
      (Stories 1, 2, 3).
- [x] **A1t** `tests/application/subscribed_trading_item/test_dto.py` —
      the DTOs are frozen and hold only primitives, datetimes and dicts.
- [x] **A2** `sync_run/dto.py` — implement `SyncStatusDto` per design §
      DTOs (Story 6).
- [x] **A2t** `tests/application/sync_run/test_dto.py` — frozen, with
      optional `finished_at` and `error`.
- [x] **A3** `subscribed_trading_item/commands.py` — implement
      `SubscribeCodes.execute(codes) -> ImportSummary` with the four steps
      and the failure rules in design § Commands: already present →
      `ALREADY_PRESENT`; resolve, unknown → `REJECTED_UNKNOWN`; one
      subscribe call; `add` each code. A `TradingItemStoreError` in step 2
      or 3 marks every remaining code `FAILED`; a `PersistenceError` in
      step 4 marks only that code `FAILED`. No rollback (Stories 2, 3, 4).
- [x] **A3t** `tests/application/subscribed_trading_item/test_subscribe_codes.py`
      — fake repository and `TisTradingItemStoreGateway` over `FakeStore`:
      every outcome; a store failure in resolve and in subscribe; a local
      `add` failure followed by a retry that repairs it; resubmitting the
      same codes → all `ALREADY_PRESENT` and zero `FakeStore` writes.
- [x] **A4** `subscribed_trading_item/commands.py` — implement
      `AddTradingItem.execute(raw) -> AddResultDto`: `EodhdCode.parse`
      (a `MalformedEodhdCode` is raised before any outbound call), then
      `SubscribeCodes`; `REJECTED_UNKNOWN` → `UnknownEodhdCode`;
      `FAILED` → `TradingItemStoreError` or `PersistenceError` naming the
      code; `ALREADY_PRESENT` → `already_present=True` (Story 3).
- [x] **A4t** `tests/application/subscribed_trading_item/test_add_trading_item.py`
      — added, already present, malformed (no gateway call made), unknown,
      store failure, local failure.
- [x] **A5** `subscribed_trading_item/import_job.py` — implement
      `ImportJob` (`CHUNK_SIZE = 50`; daemon `threading.Thread`; records
      malformed lines as `REJECTED_MALFORMED` first; `SubscribeCodes` per
      chunk with merged summaries; cancel flag checked between chunks;
      `progress() -> ImportProgressDto` guarded by a lock; `cancel()`;
      `wait(timeout)`) per design § Commands (Story 2).
- [x] **A5t** `tests/application/subscribed_trading_item/test_import_job.py`
      — 120 codes run as chunks of 50, 50 and 20; progress counts; cancel
      between chunks leaves finished chunks added; a failing chunk leaves
      the other chunks unaffected; `ALREADY_PRESENT` omitted from the
      summary's code lists but counted.
- [x] **A6** `subscribed_trading_item/commands.py` — implement
      `ImportTradingItemsFile.start(content: bytes) -> ImportJob`:
      `TradingItemsFile.parse` errors (`UnreadableTradingItemsFile`,
      `EmptyTradingItemsFile`, `TooManyCodes`) are raised before any
      change; otherwise returns a started job (Story 2).
- [x] **A6t** `tests/application/subscribed_trading_item/test_import_trading_items_file.py`
      — each parse error raised synchronously with the repository and
      gateway untouched; a valid file returns a running job.
- [x] **A7** `subscribed_trading_item/commands.py` — implement
      `DeleteTradingItem.execute(raw)`: parse, then inside
      `SyncExclusion.hold()`: `get` (absent → return), `unsubscribe([id])`,
      `PriceDataStore.purge(id)`, `remove(code)`, in that fixed order and
      stopping at the first failure (Story 5).
- [x] **A7t** `tests/application/subscribed_trading_item/test_delete_trading_item.py`
      — success; an absent code is a no-op; a failure at each of the three
      steps followed by a retry that finishes; `SyncInProgress` when the
      exclusion is held, with nothing changed; the order of calls.
- [x] **A8** `subscribed_trading_item/queries.py` — implement
      `ListSubscribedTradingItems.execute() -> list[SubscribedTradingItemDto]`
      reading only the repository, sorted by code (Story 1).
- [x] **A8t** `tests/application/subscribed_trading_item/test_queries.py`
      — sorted, each code once, empty list, and no gateway call.
- [x] **A9** `sync_run/queries.py` — implement `GetSyncStatus.execute() ->
      SyncStatusDto | None` reading only `SyncStatusReader.latest()`
      (Story 6).
- [x] **A9t** `tests/application/sync_run/test_queries.py` — `None` when
      never synced; each state maps to the DTO.
- [x] **A10** `sync_run/commands.py` — implement
      `StartManualSync` (`execute()` passes `SyncInProgress` through; a
      read-only `available` property forwards `SyncTrigger.available`;
      clarification 3) and `StopManualSync.execute(timeout=5.0)` calling
      `SyncTrigger.shutdown(timeout)` (Story 7, close path).
- [x] **A10t** `tests/application/sync_run/test_commands.py` — start
      forwards to the trigger, `SyncInProgress` passes through, `available`
      mirrors the trigger, stop passes the timeout (default 5.0).

- [x] **A11** `errors.py` (new, `src/application/`) — re-export the domain
      exceptions the desktop UI handles (`MalformedEodhdCode`,
      `UnknownEodhdCode`, `UnreadableTradingItemsFile`, `EmptyTradingItemsFile`,
      `TooManyCodes`, `TradingItemStoreError`, `PersistenceError`,
      `SyncInProgress`, `SyncNotConfigured`) so `api/` never imports `domain/`
      (`domain-driven-design.md`: "`api/` depends on `application/`, never
      `domain/` directly"). Added during implementation; see
      `implementation-notes.md`.
- [x] **A11t** `tests/application/test_errors.py` — each name is the same
      class as the domain one.

## Infrastructure Layer

All files are under `src/infrastructure/`.

- [x] **I2** `settings.py` — implement `MissingSetting(name)` and the
      frozen `Settings` (`mysql_url`, `tis_base_url`, `tis_api_key`,
      `tis_subscription`, `table_prefix`) with
      `Settings.from_env(environ=None)`. It reads `MARKET_DB_MYSQL_URL`,
      `TIS_BASE_URL`, `TIS_API_KEY`, `TIS_SUBSCRIPTION` and
      `TIS_SINK_TABLE_PREFIX`. Only the prefix has a default (`tis_`). Any
      other variable that is unset or empty raises `MissingSetting`,
      naming the variable and never containing a value. Does no I/O. Per
      design § Persistence (Settings).
- [x] **I2t** `tests/infrastructure/test_settings.py` — all set; each
      required variable missing, then empty; the prefix default; the API
      key value never appears in the exception message or in `repr` of
      `MissingSetting`.
- [x] **I3** `db/connection.py` — implement `ConnectionFactory(url)`:
      parses `mysql+pymysql://user:pass@host:port/db` (standard library
      only; no `tis-client` internals) and `open()` returns a PyMySQL
      connection with `utf8mb4` and autocommit off. Per design §
      Persistence (Connections).
- [x] **I3t** `tests/infrastructure/db/test_connection.py` — URL parsing
      (user, password with special characters, default port, database
      name, a bad scheme rejected) as a unit test. An integration test
      opens a connection to `MARKET_DB_TEST_MYSQL_URL` and runs
      `SELECT 1`.
- [x] **I4** `db/schema.py` — implement `ensure_schema(factory)` creating
      `subscribed_trading_items` with the DDL in design § Persistence,
      using `CREATE TABLE IF NOT EXISTS`. (The `sync_runs` table is added
      to this function by `store-sync-integration`'s tasks.)
- [x] **I4t** `tests/infrastructure/db/test_schema.py` — integration:
      run twice without error, the table exists with the primary key on
      `eodhd_code`.
- [x] **I5** `tis/sink_factory.py` — implement `build_sink(settings) ->
      MySqlSink` using `settings.mysql_url` and `settings.table_prefix`
      with the default `auto_migrate=True`, per design § Persistence
      (Shared sink).
- [x] **I5t** `tests/infrastructure/tis/test_sink_factory.py` — returns a
      `MySqlSink` with the configured prefix, makes no connection when
      built, and an invalid prefix raises `SinkConfigurationError`.
- [x] **I6** `repositories/mysql_subscribed_trading_item_repository.py` —
      implement `MySqlSubscribedTradingItemRepository(factory)`: `add`
      with `INSERT IGNORE`, `remove` with `DELETE`, `present` with
      `SELECT … WHERE eodhd_code IN (…)`, `list_all` ordered by
      `eodhd_code`, `get`; every `pymysql.MySQLError` becomes
      `PersistenceError` (design § Repository Implementations).
- [x] **I6t** `tests/infrastructure/repositories/test_mysql_subscribed_trading_item_repository.py`
      — integration: runs `SubscribedTradingItemRepositoryContract` (D8t)
      against MySQL, UTC round trip of `added_at`, and an unreachable
      server raises `PersistenceError`.
- [x] **I7** `tis/price_data_store.py` — implement
      `TisPriceDataStore(sink)`: `purge(id)` runs
      `with sink.transaction() as tx: tx.remove_trading_item(id,
      RemovalPolicy.PURGE)`; `SinkError` becomes `PersistenceError`
      (design § Repository Implementations, Story 5).
- [x] **I7t** `tests/infrastructure/tis/test_price_data_store.py` —
      integration: write bars for two items, purge one, only the other's
      bars remain; purging an unknown id is not an error.
- [x] **I8** `tis/sync_exclusion.py` — implement
      `TisSyncExclusion(sink)`: `hold()` is a context manager calling
      `sink.acquire_lock(owner="market-database-desktop")`; `SinkLocked`
      becomes `SyncInProgress`; the lock is released on exit, also after
      an exception (design § Repository Implementations, Story 5).
- [x] **I8t** `tests/infrastructure/tis/test_sync_exclusion.py` —
      integration: `hold()` works alone; with a lock held by a second
      `MySqlSink` it raises `SyncInProgress`; after the block the lock is
      free again.
- [x] **I9** `sync_run/unavailable.py` — implement
      `UnavailableSyncStatusReader` (both methods return `None`) and
      `UnavailableSyncTrigger` (`available` is `False`; `start_manual()`
      raises `SyncNotConfigured`; `shutdown(timeout)` is a no-op), per
      design § Repository Implementations (Stories 6, 7; clarification 1).
- [x] **I9t** `tests/infrastructure/sync_run/test_unavailable.py` — both
      readers return `None`, `available` is `False`, `start_manual` raises
      `SyncNotConfigured`, `shutdown` does nothing; both classes satisfy
      their protocols (`mypy`).

## API Layer (desktop)

All files are under `src/api/desktop/`. Views only render and emit
signals. Presenters hold state and call use cases (design § Frontend
Design). Names follow the glossary.

- [x] **U1** `background_task.py` — implement
      `run_in_background(fn, on_done, on_error)`: runs `fn` on the global
      `QThreadPool`, then calls `on_done(result)` or `on_error(exception)`
      on the thread of the calling `QObject` (clarification 2; design §
      Frontend Design).
- [x] **U1t** `tests/api/desktop/test_background_task.py` — `pytest-qt`
      with `qtbot.waitSignal`: a result reaches `on_done`, an exception
      reaches `on_error`, and the callbacks run on the main thread.
- [x] **U2** `subscribed_trading_items_view.py` — implement
      `SubscribedTradingItemsView(QWidget)`: shows the sorted codes or an
      empty-state label; each row has a Delete button, disabled while
      `sync_running`; emits `delete_requested(code: str)` (Stories 1, 5).
- [x] **U2t** `tests/api/desktop/test_subscribed_trading_items_view.py` —
      `pytest-qt`: codes in order, the empty-state label, the signal on
      click, Delete disabled while syncing.
- [x] **U3** `subscribed_trading_items_presenter.py` — implement
      `SubscribedTradingItemsPresenter`: loads the list through
      `ListSubscribedTradingItems`; on `delete_requested` confirms with a
      `QMessageBox` naming the code, then runs `DeleteTradingItem` through
      `run_in_background`; shows the error from `SyncInProgress`,
      `TradingItemStoreError` or `PersistenceError`; reloads after any
      change (Stories 1, 5).
- [x] **U3t** `tests/api/desktop/test_subscribed_trading_items_presenter.py`
      — fake use cases and a patched `QMessageBox`: load, cancel keeps the
      code, confirm deletes and reloads, each error is shown and the list
      stays correct.
- [x] **U4** `add_trading_item_view.py` — implement
      `AddTradingItemView(QWidget)`: a text field and an Add button; blank
      input is rejected locally with a message; emits
      `add_requested(raw: str)`; shows a one-line result message (Story 3).
- [x] **U4t** `tests/api/desktop/test_add_trading_item_view.py` — blank and
      whitespace-only input emits nothing and shows a message; valid input
      emits the raw text.
- [x] **U5** `add_trading_item_presenter.py` — implement
      `AddTradingItemPresenter`: runs `AddTradingItem` through
      `run_in_background`, maps each result or exception to a message
      naming the code (added, already present, malformed, unknown, store
      or database failure), and emits `items_changed` after a change
      (Story 3, 4).
- [x] **U5t** `tests/api/desktop/test_add_trading_item_presenter.py` — one
      case per result and exception, and `items_changed` only when a code
      was added.
- [x] **U6** `import_view.py` — implement `ImportView(QWidget)`: a
      file-picker button, a progress label ("_n_ of _N_ codes processed")
      and a summary table of counts plus code lists; emits
      `file_chosen(path: str)` (Story 2).
- [x] **U6t** `tests/api/desktop/test_import_view.py` — the progress text,
      the summary counts per outcome, code lists, and `ALREADY_PRESENT`
      shown as a count only.
- [x] **U7** `import_presenter.py` — implement `ImportPresenter`: reads the
      chosen file and calls `ImportTradingItemsFile.start`; shows a parse
      error at once; polls `job.progress()` every 1 s with a `QTimer`;
      emits `items_changed` when the job ends; `shutdown()` cancels the
      job and waits up to 5 s (Story 2).
- [x] **U7t** `tests/api/desktop/test_import_presenter.py` — a fake job:
      progress updates, the summary at the end, `items_changed` emitted
      once, each parse error shown, `shutdown` calls `cancel` and `wait(5)`.
- [x] **U8** `sync_status_view.py` — implement `SyncStatusView(QWidget)`:
      shows state, trigger, start and end time in local time, the error,
      or "Never synced"; a "Sync now" button disabled while running or
      when the trigger is unavailable, with the "Sync not configured"
      tooltip; emits `sync_now_requested` (Stories 6, 7).
- [x] **U8t** `tests/api/desktop/test_sync_status_view.py` — "Never
      synced", a running run, a succeeded run, a failed run with its error,
      UTC shown as local time (set `TZ` for the test), button states.
- [x] **U9** `sync_status_presenter.py` — implement
      `SyncStatusPresenter`: refreshes on start and after "Sync now", then
      every 5 s while `running`; starts a run through `StartManualSync`
      and shows "a sync is already in progress" on `SyncInProgress`; reads
      `StartManualSync.available`; emits `sync_running_changed`;
      `shutdown()` stops its timer and calls `StopManualSync` with 5 s
      (Stories 6, 7).
- [x] **U9t** `tests/api/desktop/test_sync_status_presenter.py` — timer
      only while running (`qtbot` with a fake clock or short interval),
      `sync_running_changed` on each change, `SyncInProgress` message,
      unavailable trigger disables the button, `shutdown` calls
      `StopManualSync`.
- [x] **U10** `main_window.py` — implement `MainWindow(QMainWindow)`: lays
      out the three panels, connects `items_changed` → list reload and
      `sync_running_changed` → Delete enabled state, and on close calls
      `ImportPresenter.shutdown()` and `SyncStatusPresenter.shutdown()`
      (design § State management, Stories 2, 5, 7).
- [x] **U10t** `tests/api/desktop/test_main_window.py` — signal wiring with
      fake presenters, and closing the window calls both `shutdown`s.
- [x] **U11** `composition.py` — implement `build_main_window(settings)`
      wiring the adapters (`ConnectionFactory`, `ensure_schema`,
      `build_sink`, `MySqlSubscribedTradingItemRepository`,
      `TisTradingItemStoreGateway` over a `StoreClient`,
      `TisPriceDataStore`, `TisSyncExclusion`, and the `Unavailable*`
      sync adapters) into the use cases and presenters. It is the only
      place that imports concrete adapters (design § API Layer).
- [x] **U11t** `tests/api/desktop/test_composition.py` — `build_main_window`
      with fake settings and patched connection and client factories
      returns a window, makes no connection while building the objects,
      and uses the `Unavailable*` adapters.
- [x] **U12** `__main__.py` — implement `main() -> int`: `Settings.from_env()`
      (a `MissingSetting` is shown in a `QMessageBox` naming the variable,
      exit code 1), `build_main_window`, show and run the event loop.
      Run as `python -m market_database.api.desktop`.
- [x] **U12t** `tests/api/desktop/test_main.py` — with
      `QT_QPA_PLATFORM=offscreen`: a missing setting returns 1 and names
      the variable; the happy path shows the window (event loop patched
      out).

## End-to-end check and documentation

- [x] **E1** `tests/test_subscription_flow.py` — integration: wire the
      real repository, `TisPriceDataStore` and `TisSyncExclusion` over
      MySQL with the gateway over `FakeStore`. Add three codes, list them,
      delete one while a second sink holds the lock (rejected, nothing
      changed), delete again without the lock (code and price data gone),
      restart (new objects) and list again (Stories 1, 3, 4, 5).
- [x] **E2** `README.md` — add a "Subscription desktop app" section: the
      five environment variables (which one has a default), the MySQL
      requirement, `pip install -r requirements.txt`, and
      `python -m market_database.api.desktop` (run with `PYTHONPATH=src`).

## Amendment tasks

Paths as above (`src/` = `src/market_database/`, `tests/` =
`tests/market_database/`). Each task pair ends with the three checks.

### Domain (`src/domain/subscribed_trading_item/`)

- [x] **D16** `trading_items_file.py` — change `MAX_CODES` from `2_000` to
      `500` (design § Value Objects; Story 2).
- [x] **D16t** `tests/domain/subscribed_trading_item/test_trading_items_file.py`
      — replace the 2,000 and 2,001 cases with exactly 500 accepted and
      501 rejected (`TooManyCodes(501, 500)`), and with 500 distinct plus
      duplicates accepted. Also change the example numbers in
      `tests/domain/subscribed_trading_item/test_exceptions.py` and
      `tests/api/desktop/test_import_presenter.py` from `2001`/`2000` to
      `501`/`500` (the expected text "501 distinct codes; the limit is
      500").
- [x] **D17** `import_outcome.py` — add `REQUESTED` and
      `REJECTED_UNSUPPORTED` to `ImportOutcome` (design § Value Objects;
      Story 2). Overrides D6.
- [x] **D17t** `tests/domain/subscribed_trading_item/test_import_outcome.py`
      — exactly the seven members.
- [x] **D18** `exceptions.py` — add the enum `UnsupportedReason`
      (`EXCHANGE`, `ASSET_TYPE`), `UnsupportedEodhdCode(code, reason)`
      and `RequestNotPermitted(cause)` as a subclass of
      `TradingItemStoreError`. Reword the `UnknownEodhdCode` docstring:
      the store refuses a request because the code isn't in its Symbols
      (design § Domain Exceptions; Stories 2, 3).
- [x] **D18t** `tests/domain/subscribed_trading_item/test_exceptions.py` —
      `UnsupportedEodhdCode` keeps `code` and `reason` and its message
      names both; `RequestNotPermitted` keeps `cause` and
      `isinstance(error, TradingItemStoreError)` is true.
- [x] **D19** `trading_item_store_gateway.py` — add
      `request(code: EodhdCode) -> TradingItemId` to
      `TradingItemStoreGateway`, with a docstring: onboards the code and
      adds it to the Subscription, both or neither; a code onboarded in the
      meantime counts as success; raises `UnknownEodhdCode`,
      `UnsupportedEodhdCode` or `RequestNotPermitted` on a refusal and
      `TradingItemStoreError` otherwise. Add to the `resolve` docstring
      that `unknown` means "not onboarded" (design § Repository
      Interfaces; Stories 2, 3).
- [x] **D19t** Covered by I11t, which runs the real adapter, and by `mypy`
      on every caller.

### Test fixtures

- [x] **F2** `tests/store_fixtures.py` — add `listing(code: str) ->
      Listing` (a stock listing for `code`, `trading_item_id=None`),
      `refusal(code: str, status: int) -> StoreError` (a 422 or 403
      `StoreError` carrying a `Problem` with the given problem code, built
      with `CallContext`), and an optional `listings: Iterable[str] = ()`
      argument of `make_store` that seeds them with
      `FakeStore.add_listings`. Per design § Testing Strategy
      (Application) and clarification 4.
- [x] **F2t** `tests/test_store_fixtures.py` (new) — a seeded listing is
      onboarded by `FakeStore.request_trading_item` and an unseeded code is
      refused with `unknown_provider_symbol`; `refusal(...)` raised through
      `fail_next` carries its `problem.code`; existing `make_store` calls
      without `listings` behave as before.

### Infrastructure (`src/infrastructure/tis/`)

- [x] **I10** `request_refusals.py` (new) — implement
      `refusal_of(code: EodhdCode, error: StoreApiError) -> Exception |
      None`, keyed on `error.problem.code`:
      `unknown_provider_symbol` → `UnknownEodhdCode`;
      `unsupported_exchange` → `UnsupportedEodhdCode(code, EXCHANGE)`;
      `unsupported_asset_type` → `UnsupportedEodhdCode(code, ASSET_TYPE)`;
      `insufficient_scope` → `RequestNotPermitted(error)`; anything else,
      including a 401, `subscription_forbidden` and an error without a
      problem body, → `None`. Use `tis_client`'s `ProblemCode` where it has
      the value (it has no entry for the unsupported and scope codes, so
      keep those as module constants). Per design § Repository
      Implementations (Stories 2, 3).
- [x] **I10t** `tests/infrastructure/tis/test_request_refusals.py` (new) —
      one case per mapped code, and the non-refusals listed above map to
      `None` (design § Testing Strategy, Refusal mapping).
- [x] **I11** `trading_item_store_gateway.py` — add
      `TisTradingItemStoreGateway.request(code)`: call
      `self._api.request_trading_item(code.value,
      subscribe=[self._subscription])` and return
      `TradingItemId(result.trading_item.trading_item_id)`. On a
      `StoreApiError`, raise `refusal_of(code, error)` if it is not `None`,
      otherwise `TradingItemStoreError`; a `ValidationError` or
      `MalformedTradingItemId` also becomes `TradingItemStoreError`. Per
      design § Repository Implementations (Stories 2, 3, 4).
- [x] **I11t** `tests/infrastructure/tis/test_trading_item_store_gateway.py`
      — over `FakeStore` with `make_store(..., listings=[...])`: a seeded
      listing is onboarded and is a member afterwards, with
      `request_trading_item` called once and no `add_to_subscription`
      call; a code that is already onboarded returns its id and is a
      member; an unseeded code raises `UnknownEodhdCode`; `refusal(...)`
      errors raise `UnsupportedEodhdCode` (both reasons) and
      `RequestNotPermitted`; a `TransientError` and a 401 raise plain
      `TradingItemStoreError`, and `RequestNotPermitted` is not raised
      for them.

### Application (`src/application/`)

- [x] **A12** `subscribed_trading_item/dto.py` — change `AddResultDto` to
      `(code: str, outcome: Literal["added", "requested",
      "already_present"])`, and add `request_not_permitted: bool = False`
      as the last field of `ImportProgressDto` (clarification 3). Per
      design § DTOs. Overrides A1.
- [x] **A12t** `tests/application/subscribed_trading_item/test_dto.py` —
      frozen and primitive; `ImportSummaryDto.counts` has all seven
      outcome names; `request_not_permitted` defaults to `False`. Also
      change the `AddResultDto(...)` construction in
      `tests/api/desktop/test_main_window.py` (line 36) to
      `AddResultDto(raw, "added")`.
- [x] **A13** `subscribed_trading_item/commands.py` — replace
      `SubscribeResult.failures` with `causes: Mapping[str, Exception]`
      (the cause of every `REJECTED_*` and `FAILED` code), delete
      `execute_detailed`, and make `SubscribeCodes.execute(codes)` a
      generator of `SubscribeResult`: steps 1–4 of design § Subscribing a
      chunk (already present; resolve; one subscribe call and `add` each
      code → `ADDED`; yield one result unless it is empty). Codes the
      store did not resolve are not decided here: they are passed on to
      A14, and until A14 is done they are yielded as `REJECTED_UNKNOWN`,
      as today. Update the one direct caller in
      `tests/application/subscribed_trading_item/test_delete_trading_item.py`
      (line 67) to consume the generator with `list(...)`: a generator
      that nobody iterates does nothing.
- [x] **A13t** `tests/application/subscribed_trading_item/test_subscribe_codes.py`
      — the existing outcome, failure and retry cases rewritten for the
      generator (`list(use_case.execute(...))`, merging the summaries): a
      persistence failure on the presence read fails the whole chunk; a
      store failure in resolve fails every remaining code and requests
      nothing; a subscribe failure fails the resolved codes; a local `add`
      failure followed by a retry that repairs it; resubmitting the same
      codes gives all `ALREADY_PRESENT` with zero `FakeStore` writes.
- [x] **A14** `subscribed_trading_item/commands.py` — add step 5 of
      design § Subscribing a chunk: for each unresolved code, one at a
      time, `gateway.request(code)`, then `repository.add(...)` →
      `REQUESTED`, then yield a result for that code.
      `UnknownEodhdCode` → `REJECTED_UNKNOWN`; `UnsupportedEodhdCode` →
      `REJECTED_UNSUPPORTED`; `TradingItemStoreError` or
      `PersistenceError` → `FAILED` and the next code is still tried;
      `RequestNotPermitted` → this code and every remaining code `FAILED`
      in one last result. Each cause goes into `SubscribeResult.causes`
      (Stories 2, 3, 4).
- [x] **A14t** same test file — with `make_store(..., listings=[...])`:
      an onboardable code is `REQUESTED` and stored, and is a member
      after one `request_trading_item` call; each refusal gives its
      outcome and cause; one failed request leaves the others unaffected;
      `RequestNotPermitted` fails the rest without calling the store
      again; a failed lookup requests nothing; a requested code whose
      local `add` fails is `ADDED` on retry; one result is yielded per
      requested code, in order, and stopping the iteration early leaves
      the rest neither requested nor stored.
- [x] **A15** `subscribed_trading_item/commands.py` — change
      `AddTradingItem.execute(raw)` to read the single `SubscribeResult`,
      return `AddResultDto(code, "added" | "requested" |
      "already_present")`, and for `REJECTED_UNKNOWN`,
      `REJECTED_UNSUPPORTED` or `FAILED` raise the cause from
      `SubscribeResult.causes` (`UnknownEodhdCode`,
      `UnsupportedEodhdCode`, `RequestNotPermitted`,
      `TradingItemStoreError` or `PersistenceError`; a failure keeps the
      code in its message as today). Overrides A4 (Story 3).
- [x] **A15t** `tests/application/subscribed_trading_item/test_add_trading_item.py`
      — added, requested, already present, malformed (no gateway call),
      unknown, each unsupported reason, `RequestNotPermitted`, store
      failure, local failure; the `AddResultDto(...)` assertions rewritten
      for `outcome`.
- [x] **A16** `subscribed_trading_item/import_job.py` — change
      `ChunkSubscriber.execute` to return `Iterator[SubscribeResult]`.
      `ImportJob._process` merges each result as it arrives, adds
      `len(result.summary.outcomes)` to `processed`, and checks the cancel
      flag after each result as well as between chunks. If the chunk
      raises an unexpected exception, the chunk's codes that have no
      outcome yet become `FAILED` and the job carries on. After a result
      whose causes contain a `RequestNotPermitted` the job sets
      `request_not_permitted`, which `progress()` returns in
      `ImportProgressDto`. Per design § Commands (Story 2). Overrides A5.
- [x] **A16t** `tests/application/subscribed_trading_item/test_import_job.py`
      — the `Spy` wrapper iterates the generator; 120 codes still run as
      chunks of 50, 50 and 20; progress moves after every requested code;
      cancel between two requests keeps the finished codes and leaves the
      rest neither requested nor stored; an unexpected exception halfway
      through a chunk fails only the codes without an outcome;
      `request_not_permitted` is set and the remaining codes are
      `FAILED`; `ALREADY_PRESENT` is still counted but not listed.
- [x] **A17** `errors.py` — re-export `UnsupportedEodhdCode`,
      `UnsupportedReason` and `RequestNotPermitted` (design § Messages).
- [x] **A17t** `tests/application/test_errors.py` — the set of exported
      names includes the three new ones, each the same class as the
      domain one.

### API layer, desktop (`src/api/desktop/`)

- [x] **U13** `add_trading_item_view.py` — add a `QProgressBar` with range
      `(0, 0)`, shown by `set_busy(True)` and hidden by `set_busy(False)`;
      add `is_busy_bar_visible() -> bool` for tests (design § Components;
      Story 3). Overrides U4.
- [x] **U13t** `tests/api/desktop/test_add_trading_item_view.py` — the bar
      is hidden at first, visible while busy, hidden again afterwards, and
      its range is `(0, 0)`.
- [x] **U14** `add_trading_item_presenter.py` — map each result and
      exception to the texts in design § Messages: "Requested {code}. Its
      price data arrives with a later sync." for `"requested"`, and
      messages for `UnknownEodhdCode`, each `UnsupportedEodhdCode` reason
      and `RequestNotPermitted`. Check `RequestNotPermitted` before
      `TradingItemStoreError`. Read `result.outcome` instead of
      `already_present`, and emit `items_changed` for `"added"` and
      `"requested"` only. Overrides U5 (Stories 3, 4).
- [x] **U14t** `tests/api/desktop/test_add_trading_item_presenter.py` —
      one case per row of § Messages and per outcome; `items_changed`
      only for added and requested; the busy bar is visible while the call
      runs; the existing `AddResultDto(..., already_present=...)` calls
      rewritten.
- [x] **U15** `import_view.py` — add a `QProgressBar` (range
      `0`–`total`, value `processed`) shown only while
      `progress.state == "running"`; add `Requested` (after `Added`) and
      `Rejected - unsupported` (after `Rejected - unknown`) to
      `OUTCOME_LABELS`; add a note label that shows "Price data for the
      requested codes arrives with a later sync." when the `REQUESTED`
      count is above 0, and "Codes that aren't onboarded failed: the API
      key may not request trading items. It needs the scope
      trading_items:request." when `progress.request_not_permitted` (both
      when both apply). Add `progress_bar_value() -> tuple[int, int]`,
      `is_progress_bar_visible() -> bool` and `note() -> str` for tests
      (design § Components, § Messages; Story 2). Overrides U6.
- [x] **U15t** `tests/api/desktop/test_import_view.py` — bar value and
      maximum follow `processed` and `total`, visible while running and
      hidden when finished or cancelled while the text stays; seven rows
      in the summary; each note case; `ALREADY_PRESENT` still a count
      only.
- [x] **U16** `sync_status_view.py` — add a `QProgressBar` with range
      `(0, 0)` and an elapsed-time `QLabel`, and `show_elapsed(text: str |
      None)`, which shows both with the text, or hides both for `None`;
      add `is_busy_bar_visible()` and `elapsed_text()` for tests (design §
      Components; Story 6). Overrides U8.
- [x] **U16t** `tests/api/desktop/test_sync_status_view.py` — hidden at
      first, shown with the text, hidden again for `None`.
- [x] **U17** `api/desktop/elapsed_time.py` (new) — implement
      `format_elapsed(started_at: datetime, now: datetime) -> str`:
      `Elapsed M:SS` below one hour and `Elapsed H:MM:SS` from one hour,
      and `Elapsed 0:00` when `now` is before `started_at`
      (clarification 1; design § Components, "never shows a negative
      time").
- [x] **U17t** `tests/api/desktop/test_elapsed_time.py` (new) — 0 s, 5 s,
      59 s, 60 s, 3,599 s, 3,600 s, 25 h, and `now` before `started_at`.
- [x] **U18** `sync_status_presenter.py` — refresh every 5 s for as long as
      the app is open (start the refresh timer in `start()`, and stop it
      only in `shutdown()`); add a second `QTimer`, 1 s, that is active
      only while the run is `running` and calls
      `view.show_elapsed(format_elapsed(status.started_at, clock()))`
      without reading the database; call `view.show_elapsed(None)` when the
      run is not `running`; take `clock` (clarification 2); `shutdown()`
      stops both timers. Per design § Components and § Frontend Design
      (Stories 6, 7). Overrides U9.
- [x] **U18t** `tests/api/desktop/test_sync_status_presenter.py` — rewrite
      the three timer tests: the refresh timer runs while idle (a cron run
      that starts while the app is idle appears and emits
      `sync_running_changed(True)` at the next refresh); the elapsed text
      follows a fake clock while running and disappears when the run ends;
      the elapsed update makes no `GetSyncStatus` call; a manual run and a
      cron run (`trigger="cron"`) behave the same; `shutdown` stops both
      timers. The other tests stay.

### End to end and documentation

- [x] **E3** `tests/test_subscription_flow.py` — extend the integration
      flow (real MySQL repository and sink, gateway over `FakeStore`
      seeded with `listings`): add an onboardable code through
      `AddTradingItem` (outcome `requested`, it is listed and a member in
      the store), add it again after a restart (`already_present`, no
      store write), import a file with one known, one onboardable and one
      unknown code (`Added`, `Requested`, `Rejected - unknown`), and
      change the two existing `.already_present` assertions to
      `.outcome == ...` (Stories 2, 3, 4).
- [x] **E4** `docs/installation.md` — in § 1 list the scope
      `trading_items:request` with `read` and `subscriptions:write`; in §
      6 replace "at most 2,000 codes" with 500 and replace the paragraph
      "The `TradingItemStore` must already hold a code…" with a short
      description of requesting (the code must be in the store's Symbols;
      the store loads its price data in the background; the price data
      arrives with a later sync; unsupported exchange or asset type is
      refused); add a troubleshooting row for "the API key may not request
      trading items" (the key lacks `trading_items:request`) next to the
      existing authentication row. Also describe the progress bars in one
      sentence in § 6 and § 7. Per design § Open Questions (deployment).
      **Test:** `tests/test_readme_sync.py` still passes, and the three
      checks pass (the docs are not Python, so there is no new test;
      read the changed sections back).

### Review follow-up (2026-12-17)

Found by `/review subscription`; the user approved adding and implementing
these two pairs.

- [x] **U19** `sync_status_presenter.py` — when a status read succeeds,
      clear the message "Could not read the sync status (…)" that an
      earlier failed read left. Clear only that message: "A sync is already
      in progress." and "Could not start sync: …" stay until the next
      "Sync now". Needed since U18 refreshes all the time, so one brief
      failure would otherwise stay on screen (design § Components,
      `SyncStatusPresenter`; Story 6).
- [x] **U19t** `tests/api/desktop/test_sync_status_presenter.py` — the
      message goes away after the next successful read; a start error is
      still shown after a later successful read, also when it replaced a
      read failure.
- [x] **A18t** `tests/application/subscribed_trading_item/test_subscribe_codes.py`
      — a code that the gateway reports as neither resolved nor unknown is
      `FAILED` with a `TradingItemStoreError`, is neither requested nor
      stored, and leaves the other codes unaffected. Test only: A13 already
      implements it (`implementation-notes.md`, "codes with no answer").

### Failed lookup message (2026-12-17)

From the design amendment "failed lookup message" (design § Domain
Exceptions, § Subscribing a chunk, § Messages; Story 3: a failed lookup
says the code "could not be checked"). Paths as above. Each task pair ends
with the three checks.

- [x] **D20** `src/domain/subscribed_trading_item/exceptions.py` — add
      `LookupFailed(TradingItemStoreError)`, with the docstring "A lookup
      of a code failed, so it is unknown whether the code is onboarded."
      It takes `cause` like its base class. Also change the docstring of
      `TradingItemStoreGateway.resolve`
      (`trading_item_store_gateway.py`): every failure is raised as
      `LookupFailed`. Per design § Domain Exceptions and § Repository
      Interfaces.
- [x] **D20t** `tests/domain/subscribed_trading_item/test_exceptions.py` —
      `LookupFailed` keeps `cause`, is an instance of
      `TradingItemStoreError`, and is not a `RequestNotPermitted`.
- [x] **I12** `src/infrastructure/tis/trading_item_store_gateway.py` —
      `TisTradingItemStoreGateway.resolve` raises `LookupFailed(error)`
      instead of `TradingItemStoreError(error)` for every failure
      (`_Failure` and `MalformedTradingItemId`). `request`, `subscribe`
      and `unsubscribe` still raise `TradingItemStoreError`. Per design §
      Repository Implementations (Story 3). Needs D20.
- [x] **I12t** `tests/infrastructure/tis/test_trading_item_store_gateway.py`
      — the parametrised `test_store_failures_become_trading_item_store_errors`
      expects `LookupFailed` for `resolve` and a plain
      `TradingItemStoreError` (not a `LookupFailed`) for `subscribe` and
      `unsubscribe`; `test_a_malformed_id_from_the_store_is_a_store_error`
      expects `LookupFailed`; the other `request` tests assert that
      `LookupFailed` is not raised.
- [x] **A19** `src/application/subscribed_trading_item/commands.py` — in
      `SubscribeCodes.execute`, the code the store gave no answer for gets
      `LookupFailed("the store gave no answer for the code")` as its cause
      instead of `TradingItemStoreError`. The `resolve` failure path needs
      no change: the gateway now raises `LookupFailed`, which the existing
      `except TradingItemStoreError` catches. Per design § Subscribing a
      chunk, step 2. Needs D20.
- [x] **A19t** `tests/application/subscribed_trading_item/test_subscribe_codes.py`
      — a failed `resolve` (via `fail_next`) gives every missing code the
      cause `LookupFailed` and requests nothing; the "no answer" test
      (A18t) expects `LookupFailed`; a failed subscribe call and a failed
      request give a `TradingItemStoreError` that is not a
      `LookupFailed`.
- [x] **A20** `src/application/errors.py` — re-export `LookupFailed`
      (design § Messages). Needs D20.
- [x] **A20t** `tests/application/test_errors.py` — the set of exported
      names includes `LookupFailed`, the same class as the domain one.
- [x] **A21t** `tests/application/subscribed_trading_item/test_add_trading_item.py`
      — `AddTradingItem.execute` raises `LookupFailed`, naming the code in
      its message, when the lookup fails and when the store gives no
      answer for the code, and a plain `TradingItemStoreError` when the
      subscribe call fails. Test only: `AddTradingItem._named` already
      rebuilds a `TradingItemStoreError` subclass with the code in its
      message, so it needs no change. Needs A19.
- [x] **U20** `src/api/desktop/add_trading_item_presenter.py` — in
      `_describe`, add a branch for `LookupFailed` before
      `TradingItemStoreError`: "{code} could not be checked: the
      TradingItemStore call failed. Nothing was changed. Try again." The
      `TradingItemStoreError` text stays "Could not add {code}: the
      TradingItemStore call failed. Try again." Per design § Messages
      (Story 3). Needs A20.
- [x] **U20t** `tests/api/desktop/test_add_trading_item_presenter.py` —
      the new message in full, with the code named, and the list is not
      told (`items_changed` not emitted); a plain `TradingItemStoreError`
      still shows "Could not add …" and not "could not be checked".
- [x] **E5** `tests/test_subscription_flow.py` — extend the integration
      flow: with `store.fail_next(..., method="resolve_trading_items")`,
      `AddTradingItem.execute` raises `LookupFailed`, the list is still
      empty and the store has no `request_trading_item` call; after the
      failure is gone the same add succeeds (Stories 3, 4). Needs I12 and
      A21t; run with `MARKET_DB_TEST_MYSQL_URL` set to a local test
      database.

### Sync duration and refresh (2026-12-17)

From the amendment "duration of a finished Sync Run, refresh every 0.5 s
while one is running" (Story 6; design § Value Objects, § DTOs, § Refresh
interval, § Duration text). Paths as above. Each task pair ends with the
three checks. The database and `composition.py` don't change.

- [x] **D21** `src/domain/sync_run/value_objects.py` — add the read-only
      property `SyncRunSnapshot.duration -> timedelta | None`:
      `finished_at - started_at`, or `None` when the state is `RUNNING` or
      `error` equals `INTERRUPTED`. Move the constant
      `INTERRUPTED = "Interrupted"` here from
      `src/domain/sync_run/entities.py`, which imports it. Per design §
      Value Objects (Story 6).
- [x] **D21t** `tests/domain/sync_run/test_value_objects.py` — the duration
      of a succeeded run and of a failed run; `None` for a running run and
      for a run that failed with "Interrupted".
      `tests/domain/sync_run/test_entities.py` — the snapshot of a
      `SyncRun` after `interrupt()` has no duration.
- [x] **A22** `src/application/sync_run/dto.py` — add
      `duration: timedelta | None = None` as the last field of
      `SyncStatusDto`. The default keeps existing constructor calls valid.
      Per design § DTOs.
- [x] **A22t** `tests/application/sync_run/test_dto.py` — `duration` is
      `None` by default and holds a given `timedelta`.
- [x] **A23** `src/application/sync_run/queries.py` —
      `GetSyncStatus.execute` copies `snapshot.duration` to the DTO. Per
      design § DTOs (Story 6). Needs D21 and A22.
- [x] **A23t** `tests/application/sync_run/test_queries.py` — the
      parametrised cases expect the duration for a succeeded run and
      `None` for a running and an interrupted run; add a case for a run
      that failed with another error, which has a duration.
- [x] **U21** `src/api/desktop/elapsed_time.py` — add
      `format_duration(duration: timedelta) -> str` per design § Duration
      text, with integer arithmetic on whole microseconds
      (`duration // timedelta(...)`). Move the `M:SS` / `H:MM:SS` part of
      `format_elapsed` to a private `_clock_text(seconds: int) -> str` that
      both use. The text of `format_elapsed` doesn't change.
- [x] **U21t** `tests/api/desktop/test_elapsed_time.py` — 0 s and 0.099 s →
      `< 0.1 s`; 0.1 s → `0.1 s`; 0.476 s → `0.4 s`; 59.96 s → `59.9 s`;
      60 s → `1:00`; 125 s → `2:05`; 3,599.9 s → `59:59`; 3,600 s →
      `1:00:00`; 3,725 s → `1:02:05`. The `format_elapsed` tests stay
      unchanged and pass.
- [x] **U22** `src/api/desktop/sync_status_view.py` — `set_status` shows
      "{end time} ({`format_duration(duration)`})" in the Finished row when
      `duration` is not `None`, and the end time alone otherwise. Per
      design § Components (Story 6). Needs A22 and U21.
- [ ] **U22t** `tests/api/desktop/test_sync_status_view.py` — a finished run
      with a duration shows both; an interrupted run shows the end time
      without parentheses; a running run shows an empty Finished row, also
      after a run with a duration was shown.
- [x] **U23** `src/api/desktop/sync_status_presenter.py` — add
      `RUNNING_REFRESH_INTERVAL_MS = 500` and the constructor argument
      `running_refresh_interval_ms: int = RUNNING_REFRESH_INTERVAL_MS`. In
      `_show_status`, where `running` differs from `self._running`, set the
      refresh timer to the running interval when a run started and to
      `refresh_interval_ms` when it ended. `_refresh_failed` leaves the
      interval alone. Per design § Refresh interval (Story 6).
- [ ] **U23t** `tests/api/desktop/test_sync_status_presenter.py` — with a
      slow idle interval and a fast running interval:
  - a manual run and a cron run that end are shown as finished without
    waiting for the idle interval;
  - after the run has ended, no more reads happen at the fast interval;
  - a failed read during a run keeps the fast interval, and the end of the
    run is still shown;
  - after `shutdown()` during a run, no more reads happen.

  The helper `build()` passes `running_refresh_interval_ms=interval`, so
  the existing tests keep one interval.
- [ ] **E6** Run the app against the local Market Database and click "Sync
      now": the duration is shown after the end time, and "Running" clears
      within about 1 second of the recorded end time. Needs U22 and U23.
      This writes one Sync Run and needs the `TradingItemStore`, so the
      trader does it or agrees to it first.

## Task Dependencies

- **S1 → everything.** S2 and S4 need S1; run `pytest`, `ruff` and `mypy`
  from S2 on.
- **D2, D3 → D4, D5.** `TradingItemsFile` uses `EodhdCode`; D1 comes
  before them for `MalformedEodhdCode`.
- **D5, D6 → D7.** `ImportSummary` keys use `ImportOutcome`.
- **D8–D10, D13–D15 → F1.** The fakes implement those protocols.
- **D9 → I1.** I1 also needs S1 (`tis-client` installed).
- **A1 → A3.** **A3 → A4, A5.** **A5 → A6.** A3–A7 tests need F1 and I1.
- **A7** needs D10 and D13. **A9, A10** need D14 and D15. **A11** comes
  before the desktop layer (U3 onwards import it).
- **I2 → I3 → I4 → I6.** I5, I7 and I8 need I2 and S4; I6t also needs D8t.
  I9 needs D12, D14 and D15.
- **U1 → U3, U5, U9** (they use `run_in_background`).
- **U2 → U3**, **U4 → U5**, **U6 → U7**, **U8 → U9.** The views are built
  before their presenters.
- **U10** needs U3, U5, U7 and U9. **U11** needs A1–A10, I1–I9 and U10.
  **U12** needs I2 and U11.
- **E1** needs I6–I8 and A7. **E2** comes last.
- **Amendment:**
  - **D16–D19** need nothing new. D18 needs D1; D19 needs D18 and D2/D3.
  - **F2 → I11t, A14t.** F2 needs S1.
  - **I10 → I11.** I10 needs D18. I11 needs D19 and the existing I1.
    I10 and I11 come before the application tasks (their tests run over
    the real gateway), as I1 did.
  - **D17 → A12 → A13 → A14 → A15.** A12 needs D17. A13 needs D19 and
    I11. A14 needs D18. A15 needs A12–A14.
  - **A13 → A16.** A16 needs A12 and A14. **A17** needs D18.
  - **U13 → U14** (U14 needs A15 and A17). **U15** needs A12, A16 and
    D17 (labels). **U16, U17 → U18.**
  - **U14, U15, U18** need nothing from `composition.py` and
    `main_window.py`, which stay unchanged: run `test_composition.py`
    and `test_main_window.py` after each to confirm.
  - **E3** needs A15, A16 and I11. **E4** comes last.
  - **U19** needs U18. **A18t** needs A13.
  - **Failed lookup message:** **D20 → I12, A19, A20.** **A19 → A21t.**
    **A20 → U20.** **E5** needs I12 and A21t. The tests of each task need
    nothing more than their own task.
  - **Sync duration and refresh:** **D21, A22 → A23.** **A22, U21 → U22.**
    **U23** needs nothing new. **E6** comes last.
- **Not in this feature:** `store-sync-integration` adds the `sync_runs`
  table to `ensure_schema` (I4) and replaces the `Unavailable*` adapters
  in `composition.py` (U11) with the real ones.

## Requirements coverage

| Story | Tasks |
|-------|-------|
| 1 View the internal list | D2, D4, D8, A1, A8, I6, U2, U3, E1 |
| 2 Submit a CSV file | D1, D5, D6, D7, A1, A3, A5, A6, U6, U7 |
| 3 Add a single code | D1, D2, A3, A4, U4, U5, E1 |
| 4 Consistency of list and store | D1, D4, I1, A3, A4, E1 |
| 5 Delete a code | D10, D13, A7, I7, I8, U2, U3, E1 |
| 6 Sync status | D11, D14, A2, A9, I9, U8, U9 |
| 7 Trigger a sync | D12, D15, A10, I9, U8, U9, U10 |

### Amendment coverage

| Story / design item | Tasks |
|---------------------|-------|
| 2 Requesting codes from a file, new outcomes | D17, D18, A13, A14, A16, A17, U15, E3 |
| 2 File limit 500 | D16 |
| 2 Import progress bar and notes | A12, A16, U15 |
| 3 Requesting a single code, refusal messages | D18, D19, F2, I10, I11, A14, A15, U14, E3 |
| 3 Busy bar for a single add | U13, U14 |
| 4 Consistency (request subscribes in the same call; retry repairs) | I11, A14, E3 |
| 6 Busy bar and elapsed time for a Sync Run, cron run noticed | U16, U17, U18 |
| 6 A failed status read doesn't stay on screen | U19 |
| 4 A code the store gives no answer for | A18t |
| 3 A failed lookup says the code could not be checked | D20, I12, A19, A20, A21t, U20, E5 |
| 6 Duration of a finished Sync Run | D21, A22, A23, U21, U22, E6 |
| 6 Refresh every 0.5 s while a run is running | U23, E6 |
| Open Questions: installation guide | E4 |
