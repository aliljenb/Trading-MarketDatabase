# Tasks: store-sync-integration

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
  Tasks of the `subscription` feature are always written as
  `subscription D14`.
- **Checks after every pair:** `pytest`, `ruff check . && ruff format .`
  and `mypy`.
- **Paths.** `src/` means `src/market_database/`, and `tests/` means
  `tests/market_database/`. Tests mirror the source tree.
- **References.** `design §` names a section of
  `specs/store-sync-integration/design.md`. `Story n` names a story of
  `specs/store-sync-integration/requirements.md`.
- **Integration tests** are marked `@pytest.mark.integration`, need a MySQL
  8.0.19+ server, and read `MARKET_DB_TEST_MYSQL_URL` (`testing.md`).
- **UI tests** use `pytest-qt` (`testing.md`). Playwright doesn't apply.

## Prerequisite

`subscription` is implemented first (its `tasks.md`). This feature reuses
these of its tasks: S1–S4 (dependencies, tooling, test fixtures), D1–D3
(`PersistenceError`, `EodhdCode`, `TradingItemId`), D8 (repository
protocol), D11–D15 (the `sync_run` value objects, exceptions and ports),
F1 (`tests/fakes.py`), I2–I6 and I9 (settings, connection, schema, sink
factory, repository, `Unavailable*` adapters) and U8–U12 (sync status
panel, window, desktop composition).
`SyncStatusReader.latest_succeeded()` and `SyncTrigger.shutdown(timeout)`
are already defined there, so this file has no task for them.

## Clarifications (not in design.md)

The approved design leaves some small points open. These tasks settle
them. They can be back-ported into design.md through
`/spec-design store-sync-integration` if you want the design to say so.

1. **Record write fails at the start (your decision).** `tis-client`
   swallows exceptions raised inside `on_state_change` callbacks, so
   `RunWatcher` catches an error from `listener.started()`, stops the
   engine before any data is synced, and remembers it.
   `TisStoreSynchronizer.synchronize` re-raises it after `run_forever`
   returns. The cron command exits `1` and logs the exception type only.
   `ManualSyncTrigger.start_manual()` raises it, and
   `SyncStatusPresenter` shows "Could not start sync: <ExceptionType>"
   (task U2).
2. **Clock.** `_RunRecorder`, `RunSyncRun`, `ManualSyncTrigger` and
   `RecordedSyncStatusReader` take `now: Callable[[], datetime]`
   (default `lambda: datetime.now(UTC)`), so tests are deterministic.
3. **`SyncRun.restore(...)`.** A classmethod that rebuilds a stored run
   (`id`, `trigger`, `state`, `started_at`, `finished_at`, `error`,
   `counts`) and checks the same invariants. The repository needs it
   because `SyncRun.start` always creates a `RUNNING` run.
4. **`RunSyncRun.execute(trigger, cancel, on_started=None)`.**
   `on_started` is called right after the `running` record exists.
   `ManualSyncTrigger` uses it to return once the run is recorded
   (design § `ManualSyncTrigger`).
5. **`CancelSignal`** declares `is_set()` and `wait(timeout)`.
   `threading.Event` satisfies both, and `SyncEngine.run_forever(stop=…)`
   waits on it. The cron command passes a plain unset `threading.Event()`.
6. **`TisStoreSynchronizer` constructor.** The `StoreApi` is injected (the
   composition roots build the `StoreClient`, tests pass `FakeStore`).
   `trigger` is used only for the lock owner string. Also taken: `sink`,
   `subscription`, `api_key` (for redaction), and optional `clock` and
   `work_dir` (tests pass a fake clock and `tmp_path`).
7. **Callback shape and clock.** `tis-client` calls state listeners as
   `(old: SyncState, new: SyncState, reason: str)`. It ships no fake
   clock, so task F1 adds `FakeSyncClock`.
8. **`rebuilt`** is true only when a resync starts **after** verification
   began. A resync before verification doesn't count, because
   verification still runs afterwards and may find unrepaired drift.
9. **Defensive case.** If the engine stops normally with no
   reconciliation report, `RunWatcher` reports `FAILED` with "Verification
   did not run" instead of `COMPLETED`.
10. **Stale reference.** design § Aggregates mentions `StartSyncRun`;
    this means `_RunRecorder.started()`. `_RunRecorder` is a private class
    in `application/sync_run/commands.py`, as the design table says.

## Domain Layer

All files are under `src/domain/sync_run/` and import only the standard
library and other domain modules.

- [ ] **D1** `exceptions.py` — add `IllegalSyncRunTransition(run_id,
      from_state, action)` next to the existing `SyncInProgress` and
      `SyncNotConfigured` (`subscription D12`) per design § Domain
      Exceptions.
- [ ] **D1t** `tests/domain/sync_run/test_exceptions.py` — add a case: the
      exception keeps its three arguments and its message names them.
- [ ] **D2** `value_objects.py` — add `SyncRunId` (frozen; 32 lowercase hex
      characters, else `ValueError`; `SyncRunId.new()` returns
      `uuid4().hex`) per design § Value Objects (Story 5).
- [ ] **D2t** `tests/domain/sync_run/test_value_objects.py` — add cases: a
      valid id, wrong length, uppercase, non-hex, and `new()` makes valid
      distinct ids.
- [ ] **D3** `value_objects.py` — add `VerificationCounts`
      (`trading_items_checked`, `months_repaired`; both `>= 0`) per design
      § Value Objects (Story 4).
- [ ] **D3t** same test file — zero is valid, a negative value in either
      field is rejected.
- [ ] **D4** `value_objects.py` — add `UnrepairedDrift` (`trading_item_id:
      TradingItemId`, `months: tuple[str, ...]` as sorted `YYYY-MM`,
      `corporate_actions: bool`; needs at least one month or
      `corporate_actions=True`) per design § Value Objects (Story 4).
- [ ] **D4t** same test file — month-only, actions-only and both are
      valid; an empty entry is rejected; unsorted or badly formatted
      months are rejected.
- [ ] **D5** `value_objects.py` — add `VerificationResult` (`counts`,
      `unrepaired`, `rebuilt`; `is_clean`; `failure_message(code_of:
      Callable[[TradingItemId], str]) -> str`; `rebuilt=True` with
      `unrepaired` is rejected) per design § Value Objects (Story 4).
- [ ] **D5t** same test file — `is_clean`; the message
      `"Verification failed: AAPL.US 2026-11, 2026-12; MSFT.US corporate
      actions"` for a mixed case; entries sorted by EODHD code, not by id;
      an item with both months and corporate actions; `code_of` falling
      back to the id string.
- [ ] **D6** `sync_outcome.py` — implement `OutcomeKind` (`COMPLETED`,
      `FAILED`, `INTERRUPTED`) and `SyncOutcome` (`kind`, `verification`,
      `error`): `COMPLETED` has a verification and no error, `FAILED` has
      a non-empty error, `INTERRUPTED` has neither (Story 5).
- [ ] **D6t** `tests/domain/sync_run/test_sync_outcome.py` — each valid
      kind, and each invalid combination rejected.
- [ ] **D7** `entities.py` — implement `SyncRun` (`id`, `trigger`,
      `state`, `started_at`, `finished_at`, `error`, `counts`):
      `SyncRun.start(id, trigger, at)`, `succeed(at, counts)`,
      `fail(at, error, counts=None)`, `interrupt(at)` (= `fail` with
      `"Interrupted"`), `snapshot() -> SyncRunSnapshot`,
      `SyncRun.restore(...)` (clarification 3); equality on `id`; the
      invariants of design § Entities (Stories 3, 5).
- [ ] **D7t** `tests/domain/sync_run/test_entities.py` — start gives
      `RUNNING`; each of the three ways out; a second change raises
      `IllegalSyncRunTransition`; `finished_at` before `started_at`
      rejected; empty error rejected; naive datetimes rejected;
      `snapshot()` fields; equality by id; `restore` accepts every valid
      stored shape and rejects inconsistent ones (a `RUNNING` run with an
      end time, a `FAILED` run without an error).
- [ ] **D8** `retention.py` — implement `SyncRunRetention` (`max_age`
      default 90 days; `cutoff(now)`; `kept(latest, latest_succeeded) ->
      frozenset[SyncRunId]`, ignoring `None`) per design § Value Objects
      (Story 5).
- [ ] **D8t** `tests/domain/sync_run/test_retention.py` — the cutoff is
      exactly 90 days before `now`; `kept` with both, one, none, and the
      same run twice.
- [ ] **D9** `transient_failure_streak.py` — implement
      `TransientFailureStreak` (frozen; `limit = 8`, `count`; `failed()`,
      `progressed()`, `exhausted`; each method returns a new instance)
      per design § Value Objects (Story 1, give-up rule).
- [ ] **D9t** `tests/domain/sync_run/test_transient_failure_streak.py` —
      7 failures not exhausted, the 8th exhausted, `progressed()` resets
      to 0, the original instance is unchanged, `limit < 1` rejected.
- [ ] **D10** `repository.py` — define the `SyncRunRepository` protocol
      (`add`, `save`, `running`, `latest`, `latest_succeeded`,
      `delete_started_before(cutoff, keep) -> int`; all raise
      `PersistenceError`) per design § Repository Interfaces.
- [ ] **D10t** `tests/domain/sync_run/repository_contract.py` — a reusable
      class `SyncRunRepositoryContract` (abstract fixture `repository`):
      `add` then `running()`; `save` persists state, end time, error and
      counts; `latest()` is the newest by start time; `latest_succeeded()`
      skips failed and running runs; `delete_started_before` removes only
      older runs outside `keep` and returns the number removed (also with
      an empty `keep`). It is run against the in-memory fake (F1t) and the
      MySQL adapter (I2t).
- [ ] **D11** `store_synchronizer.py` — define the `StoreSynchronizer`
      protocol (`synchronize(listener, cancel) -> None`), the
      `SyncRunListener` protocol (`started() -> None`,
      `finished(outcome: SyncOutcome) -> None`) and the `CancelSignal`
      protocol (`is_set()`, `wait(timeout)`; clarification 5) per design §
      Repository Interfaces.
- [ ] **D11t** Covered by F1t (the scripted fake satisfies the protocol
      under `mypy`) and I8t (the real adapter).
- [ ] **D12** `sync_lock_probe.py` — define the `SyncLockProbe` protocol
      (`is_held() -> bool`) per design § Repository Interfaces (Story 5).
- [ ] **D12t** Covered by F1t and I3t.

## Test fakes

- [ ] **F1** `tests/fakes.py` — add to the `subscription F1` fakes:
      `InMemorySyncRunRepository` (with `fail_next`),
      `InMemorySyncLockProbe` (settable `held`),
      `InMemoryStoreSynchronizer` (scripted: call `started()` then
      `finished(outcome)`; raise `SyncInProgress` without calling the
      listener; raise a given error before or after `started()`; block
      until cancelled; ignore cancel until released) and `FakeSyncClock`
      (implements `tis_client`'s `SyncClock`: virtual `now()` in UTC;
      `wait(wake, seconds)` advances the time by `seconds` and returns
      `wake.is_set()`). Per design § Testing Strategy.
- [ ] **F1t** `tests/test_fakes_sync_run.py` — each fake satisfies its
      protocol (`mypy`); `InMemorySyncRunRepository` passes
      `SyncRunRepositoryContract` (D10t); `FakeSyncClock` advances time
      on `wait`; the scripted synchroniser follows each script.

## Application Layer

All files are under `src/application/sync_run/`.

- [ ] **A1** `commands.py` — implement the private `_RunRecorder` class
      with `started()`: with `SyncRunRepository`, `SyncRunRetention`,
      `trigger` and `now` (clarification 2). Steps: a leftover `running()`
      record is `interrupt(now)`ed and saved; `delete_started_before(
      retention.cutoff(now), retention.kept(latest, latest_succeeded))`;
      `SyncRun.start(SyncRunId.new(), trigger, now)` and `add`; then call
      `on_started` if given. Per design § Commands (Story 5).
- [ ] **A1t** `tests/application/sync_run/test_run_recorder_started.py` —
      with the in-memory fakes: a first run is stored as `RUNNING`; a
      leftover running record becomes `failed` "Interrupted"; runs older
      than 90 days are deleted but the latest run and the latest
      succeeded run stay; `on_started` is called after the record exists;
      a `PersistenceError` from `add` propagates and `on_started` is not
      called.
- [ ] **A2** `commands.py` — add `_RunRecorder.finished(outcome)`:
      `COMPLETED` and `is_clean` → `succeed(now, counts)`; `COMPLETED` with
      unrepaired drift → `fail(now, failure_message(code_of), counts)`
      where `code_of` uses `SubscribedTradingItemRepository.list_all()`
      and falls back to the Trading Item ID; `FAILED` → `fail(now,
      error)`; `INTERRUPTED` → `interrupt(now)`; then `save`. Per design §
      Commands (Stories 3, 4, 5).
- [ ] **A2t** `tests/application/sync_run/test_run_recorder_finished.py` —
      a succeeded run stores the counts; unrepaired drift stores a failed
      run whose error lists the EODHD codes and months, with the counts
      kept; a Trading Item missing from the internal list shows its id;
      failed and interrupted outcomes; the stored record matches the
      returned snapshot.
- [ ] **A3** `commands.py` — implement `RunSyncRun(synchronizer,
      repository, subscribed_items, now)` with `execute(trigger, cancel,
      on_started=None) -> SyncRunSnapshot` (clarification 4): builds a
      `_RunRecorder`, calls `synchronizer.synchronize(recorder, cancel)`,
      returns the finished run's snapshot. `SyncInProgress` passes
      through with no record. An unexpected error after `started()` fails
      the run with `"Unexpected error (<type>)"`, saves it (a failing save
      is logged and doesn't hide the original error) and is raised again.
      An error before `started()` (clarification 1) passes through with no
      record. Per design § Commands (Stories 2, 3, 5).
- [ ] **A3t** `tests/application/sync_run/test_run_sync_run.py` — each
      outcome kind returns the right snapshot; `SyncInProgress` creates no
      record; an error after `started()` leaves a failed record and is
      raised again; a `PersistenceError` at the start leaves no record
      and is raised; a failing save during error handling is swallowed.
- [ ] **A4** `manual_sync_trigger.py` — implement
      `ManualSyncTrigger(run_sync_run, repository, now)` (implements
      `SyncTrigger`): `available` is always `True`; `start_manual()` starts
      `RunSyncRun.execute(MANUAL, cancel, on_started)` on a daemon
      `threading.Thread`, waits until `on_started` fires or the thread
      ends, then returns; if the thread raised before the record existed
      (`SyncInProgress` or `PersistenceError`), `start_manual()` raises
      that error; `shutdown(timeout)` is a no-op without an active run,
      otherwise sets `cancel`, waits up to `timeout`, and if the thread is
      still alive saves `interrupt(now)` on the `running()` record. Per
      design § `ManualSyncTrigger` (Story 3).
- [ ] **A4t** `tests/application/sync_run/test_manual_sync_trigger.py` —
      with the scripted synchroniser: returns once the run is recorded
      `running`; the thread keeps running afterwards; `SyncInProgress` is
      raised to the caller; a `PersistenceError` at the start is raised;
      `shutdown` with no run does nothing; `shutdown` on a run that
      stops on cancel records "Interrupted" (outcome `INTERRUPTED`);
      `shutdown` on a run that ignores cancel marks the record
      "Interrupted" after the timeout (use a 0.2 s timeout).
- [ ] **A5** `sync_status_reader.py` — implement
      `RecordedSyncStatusReader(repository, probe, now)` (implements
      `SyncStatusReader`): `latest()` first interrupts a `running()` record
      when `probe.is_held()` is `False`, saves it, then returns the latest
      snapshot or `None`; `latest_succeeded()` returns that snapshot or
      `None` without the check. Per design § Queries (Stories 5, 6).
- [ ] **A5t** `tests/application/sync_run/test_recorded_sync_status_reader.py`
      — an abandoned run becomes `failed` "Interrupted" on the next
      `latest()`; a running run with the lock held stays `running`; no
      runs gives `None` for both methods; `latest_succeeded()` skips
      failed and running runs; `latest_succeeded()` never changes a record.

## Infrastructure Layer

All files are under `src/infrastructure/`.

- [ ] **I1** `db/schema.py` — extend `ensure_schema(factory)` (from
      `subscription I4`) with the `CREATE TABLE IF NOT EXISTS sync_runs`
      statement and its two indexes, exactly as in design § Persistence.
- [ ] **I1t** `tests/infrastructure/db/test_schema.py` — add integration
      cases: both tables exist after one call, a second call changes
      nothing, and the primary key and the two indexes exist.
- [ ] **I2** `repositories/mysql_sync_run_repository.py` — implement
      `MySqlSyncRunRepository(factory)`: `add` (INSERT), `save` (UPDATE
      state, `finished_at`, `error`, counts), `running`, `latest` and
      `latest_succeeded` (`ORDER BY started_at DESC LIMIT 1`),
      `delete_started_before` (`DELETE … WHERE started_at < %s AND id NOT
      IN (…)`, leaving out the `NOT IN` when `keep` is empty, returning the
      row count); rows are rebuilt with `SyncRun.restore`; every
      `pymysql.MySQLError` becomes `PersistenceError`. Per design §
      Repository Implementations (Story 5).
- [ ] **I2t** `tests/infrastructure/repositories/test_mysql_sync_run_repository.py`
      — integration: runs `SyncRunRepositoryContract` (D10t) against
      MySQL, a UTC round trip of the times, a long error text, and an
      unreachable server raises `PersistenceError`.
- [ ] **I3** `tis/sync_lock_probe.py` — implement `TisSyncLockProbe(sink)`:
      `is_held()` calls `sink.acquire_lock(owner="market-database-probe")`
      and releases it at once, giving `False`; `SinkLocked` gives `True`.
      Per design § Repository Implementations (Story 5).
- [ ] **I3t** `tests/infrastructure/tis/test_sync_lock_probe.py` —
      integration: `False` when free (and the lock is free again
      afterwards), `True` while a second `MySqlSink` holds it.
- [ ] **I4** `tis/sync_failure_messages.py` — implement the function
      `redact(text, api_key) -> str` (replaces every occurrence of the key
      with `***`; an empty key changes nothing) and `SyncFailureMessages(
      api_key)` with `readable(last_error: str) -> str`, which maps the
      `"<ExceptionType>: <message>"` string by type name using the table in
      design § `SyncFailureMessages`, falls back to `"Sync failed
      (<ExceptionType>)"`, and always redacts. Per Story 5.
- [ ] **I4t** `tests/infrastructure/tis/test_sync_failure_messages.py` —
      one case per row of the table (`AuthError`, `RateLimited`,
      `TransientError`, `SnapshotNotReady`, `OSError`, `SinkUnavailable`,
      `SinkConfigurationError`, `SinkSchemaMismatch`, `NotFound`,
      `StoreError`, `ContractError`); an unknown type and a string with no
      colon use the fallback; a message containing the API key never
      returns it; `redact` with an empty key.
- [ ] **I5** `tis/run_watcher.py` — implement `RunWatcher(engine, listener,
      cancel, messages, streak)` with `on_transition(old, new, reason)`
      (clarification 7), part 1, control flow: the first transition calls
      `listener.started()` (an exception is caught, `engine.stop()` is
      called, and the error is remembered as `start_error`;
      clarification 1); entering `RECONCILING` marks verification as
      started; `IN_SYNC` after that calls `engine.stop()`. Per design §
      `RunWatcher` (Stories 1, 4).
- [ ] **I5t** `tests/infrastructure/tis/test_run_watcher_control.py` —
      with a fake engine (records `stop()` calls, returns a given
      `SyncStatus`): `started()` once on the first transition only; no
      stop at the first `IN_SYNC` before verification; stop at the first
      `IN_SYNC` after `RECONCILING`; stop after a resync followed by
      `IN_SYNC`; a failing `started()` stops the engine and is kept in
      `start_error`.
- [ ] **I6** `tis/run_watcher.py` — add to `RunWatcher` part 2, the
      give-up rule: a transition to `BACKOFF` (except from
      `RESYNC_REQUIRED`) calls `streak.failed()`; a reason ending in
      `applied` or `merged`, the reason `reconciled`, or any move to
      `IN_SYNC` calls `streak.progressed()`; when the streak is exhausted
      it calls `engine.stop()` once and remembers "gave up". Per design §
      `RunWatcher` (Story 1).
- [ ] **I6t** `tests/infrastructure/tis/test_run_watcher_streak.py` —
      7 backoffs then success never stops; 8 in a row stops once; a
      `resync_deferred` backoff is not counted; progress reasons reset
      the count (`snapshot applied`, `page applied`, `backfill merged`,
      `reconciled`); `retry` transitions are not progress.
- [ ] **I7** `tis/run_watcher.py` — add to `RunWatcher` part 3, outcomes:
      on `STOPPED` or `FAILED` build the `SyncOutcome` and call
      `listener.finished(outcome)` (a failing `finished` is logged, not
      raised). Order of checks on `STOPPED`: `start_error` set → no call;
      gave up → `FAILED` with `"Gave up after 8 failed attempts: " +
      messages.readable(status.last_error)`; `cancel.is_set()` →
      `INTERRUPTED`; no reconciliation report → `FAILED` "Verification did
      not run" (clarification 9); otherwise `COMPLETED` with a
      `VerificationResult` from `status.last_reconciliation`:
      `VerificationCounts(trading_items_checked, months_repaired)`,
      `report.failed` grouped by item into `UnrepairedDrift`
      (`period=None` → `corporate_actions=True`), and `rebuilt` per
      clarification 8 (then `unrepaired` is empty). On `FAILED`:
      `FAILED` with `messages.readable(status.last_error)`. Per design §
      `RunWatcher` (Stories 4, 5).
- [ ] **I7t** `tests/infrastructure/tis/test_run_watcher_outcome.py` —
      a clean report; months and corporate actions grouped per item;
      `RESYNC_REQUIRED` followed by a rebuild gives `rebuilt=True` and no
      unrepaired entries; a resync before verification does not set
      `rebuilt`; gave up; cancelled; the engine's `FAILED` with an
      `AuthError` string gives "TradingItemStore authentication failed";
      no report; `start_error` set gives no `finished` call; a raising
      `finished` is swallowed.
- [ ] **I8** `tis/store_synchronizer.py` — implement
      `TisStoreSynchronizer(store, sink, subscription, trigger, api_key,
      clock=None, work_dir=None)` (clarification 6).
      `synchronize(listener, cancel)` builds a `tis_client.sync.SyncEngine`
      with `SyncConfig(subscription=…, removal_policy=RemovalPolicy.PURGE,
      poll_schedule=PollSchedule.every(86_400),
      reconcile=ReconcileConfig(schedule=PollSchedule.every(0.001),
      scope=ReconcileScope.recent(3), max_trading_items_per_run=None),
      lock_owner="market-database:<host>:<pid>:<trigger>", work_dir=…)`,
      creates a `RunWatcher` (with `SyncFailureMessages(api_key)` and a
      new `TransientFailureStreak`), registers it with
      `engine.on_state_change`, and calls `engine.run_forever(stop=cancel)`.
      `SinkLocked` becomes `SyncInProgress` (the listener is never called).
      After `run_forever` returns it re-raises the watcher's `start_error`.
      Other exceptions pass through. Per design § `TisStoreSynchronizer`
      (Stories 1, 2, 3, 4).
- [ ] **I8t** `tests/infrastructure/tis/test_store_synchronizer_sync.py` —
      over `FakeStore`, `MemorySink` and `FakeSyncClock` (F1): the first
      run bootstraps and ends `COMPLETED`; a run when nothing changed
      makes no snapshot request and no bar download (`FakeStore.calls`);
      an item added to the Subscription is backfilled; a removed item's
      data is purged (not frozen); a run stopped part-way is continued by
      the next run from the saved cursor, with nothing lost or duplicated.
- [ ] **I8t-b** `tests/infrastructure/tis/test_store_synchronizer_verification.py`
      — same setup: verification compares only the last 3 calendar months
      and downloads only months that differ; repairable drift gives
      `COMPLETED` clean with the counts; repairs that still differ give
      `UnrepairedDrift` for the right items and months; `RESYNC_REQUIRED`
      rebuilds in the same run and gives `COMPLETED` with `rebuilt`;
      readers of the sink see consistent data during the rebuild.
- [ ] **I8t-c** `tests/infrastructure/tis/test_store_synchronizer_failure.py`
      — same setup: 8 transient failures (`fail_next`) give `FAILED`
      "Gave up…" after no more than 8 attempts; an `AuthError` gives
      "TradingItemStore authentication failed"; setting `cancel` gives
      `INTERRUPTED`; the lock is held from `started()` to `finished()`
      (a second sink can't acquire it in between, and can afterwards); a
      held lock gives `SyncInProgress` with the listener never called; a
      failing `started()` raises its error and syncs no data; the API
      key appears in no outcome, error or log record.

## API Layer (cron command)

All files are under `src/api/cli/`.

- [ ] **C1** `composition.py` (and an empty `__init__.py` for the new
      `api/cli` package) — implement `build_run_sync_run(settings) ->
      RunSyncRun`: `ConnectionFactory`, `ensure_schema`, `build_sink`,
      `MySqlSyncRunRepository`, `MySqlSubscribedTradingItemRepository`,
      `StoreClient(settings.tis_base_url, settings.tis_api_key,
      client_name="market-database")`, `TisStoreSynchronizer(trigger=CRON)`
      and `RunSyncRun`. Per design § API Layer (Story 2).
- [ ] **C1t** `tests/api/cli/test_composition.py` — with patched
      connection and client factories: it returns a `RunSyncRun`,
      `ensure_schema` runs once, the synchroniser's trigger is `CRON`, and
      nothing contacts the `TradingItemStore` while building.
- [ ] **C2** `sync.py` — implement `configure_logging()`: a stderr handler
      on the `market_database.sync` logger (level `INFO`, format
      `%(message)s`, `propagate=False`) and a `NullHandler` with
      `propagate=False` on the `tis_client` logger. Per design § API
      Layer, Logging (Story 2).
- [ ] **C2t** `tests/api/cli/test_logging.py` — `market_database.sync`
      lines reach stderr; `tis_client` and `tis_client.sync` records reach
      no handler on stderr; calling it twice doesn't duplicate handlers.
- [ ] **C3** `sync.py` — implement `main() -> int` and the
      `if __name__ == "__main__": sys.exit(main())` guard, following the
      five steps of design § API Layer: `Settings.from_env()` (a
      `MissingSetting` writes one line naming the setting and returns `1`
      before any composition), `build_run_sync_run`, the start line "Sync
      Run started (trigger=cron)", `RunSyncRun.execute(CRON,
      threading.Event())`, and the end line "Sync Run succeeded" or "Sync
      Run failed: <error>". `SyncInProgress` writes "Sync Run skipped:
      another sync holds the lock" and returns `2`; any other exception
      returns `1` and logs the exception type only. Exit `0` on success,
      `1` on a failed run (Story 2).
- [ ] **C3t** `tests/api/cli/test_sync.py` — with patched settings and a
      fake `RunSyncRun`: exit codes 0, 1, 2; a missing setting is named and
      composition is never called; exactly two stderr lines for a normal
      run and one for the skipped case; the API key appears in no output
      or log (also when the fake raises an error whose text contains it);
      an unexpected exception logs its type only and exits 1.
- [ ] **C4** `README.md` — add a "Scheduled sync" section: the command
      `python -m market_database.api.cli.sync` (with `PYTHONPATH=src`),
      the five environment variables, the exit codes, an example crontab
      entry and an example launchd plist (Story 2).
- [ ] **C4t** `tests/test_readme_sync.py` — the README contains the
      command, the word `crontab`, a `launchd` plist example
      (`<key>StartCalendarInterval</key>` or `StartInterval`), and the exit
      codes `0`, `1` and `2`.

## API Layer (desktop)

- [ ] **U1** `src/api/desktop/composition.py` — change
      `build_main_window` (from `subscription U11`) to wire
      `RecordedSyncStatusReader` (with `MySqlSyncRunRepository` and
      `TisSyncLockProbe`) and `ManualSyncTrigger` (over `RunSyncRun`,
      `MySqlSyncRunRepository` and `TisStoreSynchronizer(trigger=MANUAL)`)
      instead of the `Unavailable*` adapters. The `StoreClient` that the
      gateway already uses is shared. Per design § API Layer (Stories 3, 5).
- [ ] **U1t** `tests/api/desktop/test_composition.py` — update the
      existing test: the window's sync status panel is backed by a
      `RecordedSyncStatusReader`, `StartManualSync.available` is `True`,
      and the `Unavailable*` adapters are no longer used.
- [ ] **U2** `src/api/desktop/sync_status_presenter.py` — change
      `SyncStatusPresenter` (from `subscription U9`): for any exception
      from `StartManualSync` other than `SyncInProgress`, show "Could not
      start sync: <ExceptionType>" (clarification 1). The message never
      contains an exception's text.
- [ ] **U2t** `tests/api/desktop/test_sync_status_presenter.py` — add
      cases: `PersistenceError` and an arbitrary exception give the message
      with the type name; `SyncInProgress` still gives "a sync is already
      in progress".
- [ ] **U3t** `tests/api/desktop/test_sync_close_flow.py` — test-only
      (design § Testing Strategy, Desktop): with `ManualSyncTrigger` over
      the in-memory repository and a scripted synchroniser that blocks
      until cancelled, build the real `MainWindow` with its presenters,
      start a sync, close the window, and check that `shutdown` ran and the
      latest run is `failed` "Interrupted".

## End-to-end check

- [ ] **E1** `tests/test_sync_flow.py` — integration over MySQL with
      `FakeStore` and the real `MySqlSink`, `MySqlSyncRunRepository`,
      `TisSyncLockProbe`, `TisSyncExclusion` and `TisStoreSynchronizer`:
      two runs in a row (the second makes no data requests) leave two
      `succeeded` records; a held `TisSyncExclusion` makes a run raise
      `SyncInProgress` with no new record, and a running sync makes
      `TisSyncExclusion.hold()` raise `SyncInProgress` (Stories 1, 5); a
      `running` record left with no lock holder is shown as `failed`
      "Interrupted" by `RecordedSyncStatusReader.latest()`; records older
      than 90 days are removed at the next run while the latest succeeded
      run stays.

## Task Dependencies

- **Everything** needs the `subscription` tasks listed under Prerequisite.
- **D2–D6 → D7.** `SyncRun` uses the ids, counts and `VerificationResult`.
  D4 needs `TradingItemId` (`subscription D3`).
- **D7 → D10.** The repository protocol returns `SyncRun`.
- **D6, D10–D12 → F1.** The fakes implement those protocols; F1 also needs
  `subscription F1`.
- **D7, D8, D10, F1 → A1 → A2 → A3.** A2 also needs
  `SubscribedTradingItemRepository` (`subscription D8`).
- **A3 → A4.** **D10, D12, D7 → A5.**
- **D7 → I2** (needs `SyncRun.restore`); **I1 → I2.** I1 needs
  `subscription I4`; I2 needs `subscription I3`.
- **D12 → I3.** I3 needs `subscription I5` (`build_sink`).
- **I4 → I7.** **I5 → I6 → I7** (same class, built in three steps).
  I5–I7 need D6, D9 and I4.
- **I5–I7, D11 → I8.** I8 also needs F1 (`FakeSyncClock`).
- **A3, I1–I3, I8 → C1.** **C1 → C3.** **C2 → C3.** C3 needs
  `subscription I2` (`Settings`, `MissingSetting`). **C4** comes after C3.
- **A4, A5, I2, I3, I8 → U1.** U1 needs `subscription U11`.
  **U2** needs `subscription U9`. **U3t** needs A4, U1 and U2.
- **E1** needs everything in the domain, application and infrastructure
  layers (A1–A5, I1–I8).

## Known limits (accepted, from `tis-client` behaviour)

- `tis-client` swallows errors raised by `finished()`. If MySQL rejects the
  final write, the run stays `running` until the next status read or run
  start records it as `failed` "Interrupted", even though the sync
  succeeded (design § Open Questions, accepted edge case).
- If reading the cursor fails right after the lock is taken, the engine
  retries silently with no state transition. `RunWatcher` sees nothing to
  count, so that run neither records itself nor gives up until the
  database answers. This is not in the design; it is rare, because the
  lock needed a working connection a moment earlier.

## Requirements coverage

| Story | Tasks |
|-------|-------|
| 1 Bring local price data up to date | D9, I5, I6, I8, I8t, I8t-b, E1 |
| 2 Run a scheduled sync from cron | A3, C1–C4, I8 |
| 3 Run a sync manually from the desktop app | D7, A4, I8, U1, U2, U3t |
| 4 Check and repair recent data | D3, D4, D5, D6, A2, I7, I8t-b |
| 5 Record every Sync Run | D1, D2, D6, D7, D8, D10, D12, A1, A2, A3, A5, I1–I4, I7, E1 |
