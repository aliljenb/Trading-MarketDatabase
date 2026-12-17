# Design: store-sync-integration

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## Overview

A **Sync Run** is one call of `tis-client`'s `SyncEngine.run_forever()`.
The engine is set up so that a single call does the whole run under the
**sync lock**, and is then stopped. In order:

1. Catch up, bootstrap or backfill until **in sync** (Story 1).
2. Verify the last 3 calendar months with checksums, and repair them
   (Story 4).
3. If verification returns `RESYNC_REQUIRED`, rebuild from a fresh
   snapshot inside the same lock (Story 4).

`run_once()` never reconciles, and `reconcile_now()` takes the lock again
and never rebuilds. That is why the design uses `run_forever()`. It uses
only public `tis-client` API:

- The reconcile schedule is due almost at once (`PollSchedule.every(0.001)`)
  and the poll schedule is a day away, so the first idle step after
  reaching in sync is the reconcile.
- A state listener (`on_state_change`) calls `engine.stop()` at the first
  `IN_SYNC` after verification ran, whether that follows the reconcile or a
  rebuild.
- `run_forever(stop=cancel)` lets the desktop app interrupt a run.
- The same listener counts transient failures. After **8 in a row** with
  no progress, it stops the run, which is recorded as `failed`. Without
  this, `tis-client` retries forever. Failed verifications are counted
  separately (see `RunWatcher`).

The Sync Run record (Story 5) is written **while the lock is held**:

- It is created on the engine's first state transition. A refused lock
  (`SinkLocked`) therefore never creates a record (Story 2, exit code 2).
- It is finished on the terminal transition (`STOPPED` or `FAILED`),
  before the lock is released.
- A finished record is final: `SyncRunRepository.save` changes only a run
  that is still stored as `running`. A status read that saw the run just
  before it finished, and the free lock just after, therefore can't
  overwrite the result with "Interrupted".

Two driving adapters start runs:

- the cron command `python -m market_database.api.cli.sync` (Story 2)
- the desktop app's "Sync now", through the `subscription` feature's
  `SyncTrigger` port (Story 3)

This feature implements the `subscription` ports `SyncStatusReader` (now
including `latest_succeeded()`) and `SyncTrigger` (including
`shutdown(timeout)`). `SyncExclusion` already
uses the same `tis-client` sink lock, so there is nothing to add for it.

## Domain Model

> Pure business logic. Zero framework/infra imports. Lives under
> `src/market_database/domain/sync_run/`.

- Bounded context: **Store Sync** (existing; see
  `docs/domain/bounded-contexts.md`).
- New/changed aggregates: `SyncRun` (new). `subscription` already defined
  `SyncRunSnapshot`, `SyncRunState`, `SyncRunTrigger`, `SyncInProgress`
  and the ports `SyncStatusReader`, `SyncTrigger` and `SyncExclusion` in
  the same package. They are reused, and `SyncStatusReader` is extended.
- New domain events: none. The run's outcome is stored and read by
  polling (the desktop app refreshes every 5 s), so an event would have
  no consumer.
- Repository interface changes: new `SyncRunRepository`. New
  non-repository ports `StoreSynchronizer` and `SyncLockProbe`.
  `SyncStatusReader` gains `latest_succeeded()`.

### Aggregates

- **SyncRun**: root `SyncRun`. One run is its own consistency boundary.
  Its state changes (start, then succeed, fail or interrupt) must be
  atomic and valid. No rule spans two runs except "at most one
  `running`", and the sync lock enforces that. Only the lock holder
  creates a run, and it first interrupts any leftover `running` record
  (see `StartSyncRun`).

### Entities

| Entity | Identity | Key attributes | Invariants |
|--------|----------|-----------------|------------|
| `SyncRun` (`entities.py`) | `id: SyncRunId` | `trigger: SyncRunTrigger`, `state: SyncRunState`, `started_at: datetime`, `finished_at: datetime \| None`, `error: str \| None`, `counts: VerificationCounts \| None` | Created only by `SyncRun.start(id, trigger, at)`, in state `RUNNING`. It leaves `RUNNING` exactly once, through one of: `succeed(at, counts)`, `fail(at, error, counts=None)` or `interrupt(at)`. `interrupt` is `fail` with the error `"Interrupted"`. Any further change raises `IllegalSyncRunTransition`. `finished_at` is set exactly when the state isn't `RUNNING`, and `finished_at >= started_at`. `error` is non-empty exactly when the state is `FAILED`. Datetimes are tz-aware UTC. `snapshot() -> SyncRunSnapshot` gives the read-only view. Equality uses `id`. |

### Value Objects

These live in `domain/sync_run/value_objects.py` unless noted. `SyncRunState`,
`SyncRunTrigger` and `SyncRunSnapshot` already exist there (`subscription`).

| Value Object | Attributes | Validation rules |
|--------------|------------|-------------------|
| `SyncRunId` | `value: str` | 32 lowercase hex characters. `SyncRunId.new()` makes a `uuid4().hex`, so the identity doesn't depend on the database. |
| `VerificationCounts` | `trading_items_checked: int`, `months_repaired: int` | Both `>= 0` (Story 4). |
| `UnrepairedDrift` | `trading_item_id: TradingItemId`, `months: tuple[str, ...]` (`YYYY-MM`, sorted), `corporate_actions: bool` | At least one month, or `corporate_actions=True`. |
| `VerificationResult` | `counts: VerificationCounts`, `unrepaired: tuple[UnrepairedDrift, ...]`, `rebuilt: bool` | `is_clean` is `not unrepaired`. `failure_message(code_of: Callable[[TradingItemId], str]) -> str` builds Story 4's error, sorted by code. For example: `"Verification failed: AAPL.US 2026-11, 2026-12; MSFT.US corporate actions"`. After a rebuild (`rebuilt=True`), `unrepaired` is empty. |
| `SyncOutcome` (`sync_outcome.py`) | `kind: OutcomeKind` (`COMPLETED`, `FAILED`, `INTERRUPTED`), `verification: VerificationResult \| None`, `error: str \| None` | `COMPLETED` has a `verification` and no error. `FAILED` has a readable error. `INTERRUPTED` has neither. This is the port result from `StoreSynchronizer`. |
| `TransientFailureStreak` (`transient_failure_streak.py`) | `limit: int = 8`, `count: int` | `failed()` increments the count. `progressed()` resets it to 0. `exhausted` means `count >= limit`. It is a frozen value: each method returns a new instance. |
| `SyncRunRetention` (`retention.py`) | `max_age: timedelta = 90 days` | `cutoff(now) = now - max_age`. `kept(latest, latest_succeeded) -> frozenset[SyncRunId]` gives the runs that are never pruned (Story 5). |

### Domain Events

None. See the summary above.

### Domain Exceptions

These live in `domain/sync_run/exceptions.py`.

| Exception | Raised when |
|-----------|-------------|
| `SyncInProgress` (existing) | Another holder has the sync lock when a run tries to start (Stories 2 and 3). |
| `IllegalSyncRunTransition(run_id, from_state, action)` | A finished `SyncRun` is changed again. This is a programming error. |
| `InvalidSyncRunData(reason)` (a `ValueError`) | A value object or `SyncRun` would break one of the invariants above. |
| `PersistenceError` (existing, `subscribed_trading_item`) | A Sync Run cannot be read or written. |

### Repository Interfaces (ports)

All ports are `typing.Protocol` classes, each in its own module under
`domain/sync_run/`.

- `SyncRunRepository` (`repository.py`). Every method raises
  `PersistenceError`.
  - `add(run: SyncRun) -> None`
  - `save(run: SyncRun) -> None`: updates the state, `finished_at`,
    `error` and counts, only if the stored run is still `running`
    (one atomic statement). Otherwise it changes nothing.
  - `running() -> SyncRun | None`
  - `latest() -> SyncRun | None`: by `started_at`.
  - `latest_succeeded() -> SyncRun | None`
  - `delete_started_before(cutoff: datetime, keep: frozenset[SyncRunId])
    -> int`
- `StoreSynchronizer` (`store_synchronizer.py`):
  `synchronize(listener: SyncRunListener, cancel: CancelSignal) -> None`
  runs one Sync Run.
  - It raises `SyncInProgress` if the lock is held. In that case the
    listener is never called.
  - Otherwise it calls `listener.started()` once, as soon as it holds the
    lock. It calls `listener.finished(outcome: SyncOutcome)` once, while
    still holding the lock, and then returns.
  - An error raised by the listener is raised again once the lock is free.
  - `SyncRunListener` and `CancelSignal` (`is_set() -> bool`) are
    Protocols in the same module.
- `SyncLockProbe` (`sync_lock_probe.py`): `is_held() -> bool` tells
  whether any process holds the sync lock now (Story 5, abandoned runs).
- **Changed:** `SyncStatusReader` gains `latest_succeeded() ->
  SyncRunSnapshot | None`. This is the decision recorded in
  `specs/local-market-data/design.md`.
- **Reused:** `SubscribedTradingItemRepository.list_all()`, to turn
  Trading Item IDs into EODHD codes in error messages.

## Application Layer (Use Cases)

> Orchestrates domain objects. No framework code. Lives under
> `src/market_database/application/sync_run/`.

- Use cases: run one Sync Run, read the latest or latest succeeded run
  (detecting abandoned runs on the way), and start and shut down a manual
  run from the desktop app.

### Commands (write use cases)

| Command | Input DTO | Domain objects touched | Output |
|--------|-----------|--------------------------|--------|
| `RunSyncRun.execute(trigger, cancel)` (`commands.py`) | `SyncRunTrigger`, `CancelSignal` | `StoreSynchronizer`, plus a private `_RunRecorder` (the `SyncRunListener`) | `SyncRunSnapshot` of the finished run. It passes `SyncInProgress` through. If `synchronize` raises an unexpected error after `started()`, the run is failed with `"Unexpected error (<type>)"` and the error is raised again. A synchroniser that returns without a result fails the run the same way. If the result can't be saved, that error is raised, so no caller reports a success that isn't recorded. Logs carry exception types only, never text or tracebacks. |
| `_RunRecorder.started()` | none | `SyncRunRepository`, `SyncRunRetention`, `SyncRun` | Called while the lock is held. Steps: (1) a leftover `running()` record is abandoned, because this process now holds the lock, so it is `interrupt(now)`ed and saved; (2) `delete_started_before(cutoff, kept(latest, latest_succeeded))`; (3) `SyncRun.start(SyncRunId.new(), trigger, now)` and `add`. |
| `_RunRecorder.finished(outcome)` | `SyncOutcome` | `SyncRun`, `VerificationResult`, `SubscribedTradingItemRepository` | Called while the lock is held. `COMPLETED` with a clean result → `succeed(now, counts)`. `COMPLETED` with unrepaired drift → `fail(now, result.failure_message(code_of), counts)`. `code_of` uses the internal list and falls back to the Trading Item ID. `FAILED` → `fail(now, outcome.error)`. `INTERRUPTED` → `interrupt(now)`. Then `save`. |
| `ManualSyncTrigger` (`manual_sync_trigger.py`) | implements `SyncTrigger` | `RunSyncRun`, `SyncRunRepository` | See the subsection below the table. |

#### `ManualSyncTrigger`

- **`available`** is always `True`.
- **`start_manual()`** starts `RunSyncRun(MANUAL, cancel)` on a
  `threading.Thread(daemon=True)`. It waits until the recorder's
  `started()` has run, then returns (Story 3: it returns at once, with
  the run recorded as `running`). If the thread raised `SyncInProgress`
  first, `start_manual()` raises it instead.
- **`shutdown(timeout)`** is the `SyncTrigger` port method. The desktop
  app calls it on close, through `MainWindow` →
  `SyncStatusPresenter.shutdown()` → `StopManualSync` (5 s); all three are
  `subscription` code. It is a no-op when no manual run is active.
  Otherwise it sets `cancel` and waits for the thread up to `timeout`. If the thread
  is still alive after that, it marks the `running()` record
  `interrupt(now)` itself, and the process exit ends the daemon thread
  (Story 3: the run is recorded as `failed` "Interrupted").

### Queries (read use cases)

| Query | Input | Output DTO |
|-------|-------|------------|
| `RecordedSyncStatusReader` (`sync_status_reader.py`), which implements `SyncStatusReader` | none | `latest()` and `latest_succeeded()` → `SyncRunSnapshot \| None`. Before reading, `latest()` runs the abandoned check (Story 5: "no later than the next status read"): if `running()` exists and `not probe.is_held()`, the run is interrupted and saved. `latest_succeeded()` skips the check, because a succeeded run can't be abandoned. |

`RecordedSyncStatusReader` lives in the application layer although it
implements a domain port. It only orchestrates domain objects and ports,
and its abandoned-run rule must not live in an infrastructure adapter.
The same holds for `ManualSyncTrigger`.

### DTOs

No new DTOs. The ports return the existing `SyncRunSnapshot`, and the
`subscription` feature's `SyncStatusDto` and `GetSyncStatus` stay as they
are. The CLI only needs the snapshot's state and error.
`application/sync_run/enums.py` re-exports `SyncRunState` and
`SyncRunTrigger`, so that `api/` never imports `domain/`.

## Infrastructure

> Everything that talks to the outside world. Lives under
> `src/market_database/infrastructure/`.

### Persistence

- **Table** (`infrastructure/db/schema.py`): `ensure_schema` gains this
  statement and stays idempotent. It runs at CLI start and at desktop
  start.

  ```sql
  CREATE TABLE IF NOT EXISTS sync_runs (
      id                     CHAR(32)     NOT NULL PRIMARY KEY,
      trigger_kind           VARCHAR(8)   NOT NULL,  -- 'manual' | 'cron'
      state                  VARCHAR(10)  NOT NULL,  -- 'running' | 'succeeded' | 'failed'
      started_at             DATETIME(6)  NOT NULL,  -- UTC
      finished_at            DATETIME(6)  NULL,      -- UTC
      error                  TEXT         NULL,
      trading_items_checked  INT          NULL,
      months_repaired        INT          NULL,
      KEY ix_sync_runs_started (started_at),
      KEY ix_sync_runs_state_started (state, started_at)
  ) ENGINE=InnoDB;
  ```

- **Sink:** the shared `build_sink(settings)` (`subscription`) builds the
  sink with the default `auto_migrate=True`. The sync owns the sink
  schema, so it is allowed to create and upgrade it.
- **Settings:** the existing `Settings.from_env()` (`subscription`) reads
  all five variables. A missing or empty variable raises
  `MissingSetting(name)`, before any connection (Story 2). This is
  defined in `specs/subscription/design.md`.

### Repository Implementations (adapters)

| Adapter | Implements | Notes |
|---------|-----------|-------|
| `MySqlSyncRunRepository` (`infrastructure/repositories/mysql_sync_run_repository.py`) | `SyncRunRepository` | Runs plain SQL over the existing `ConnectionFactory`. `latest()` and `latest_succeeded()` use `ORDER BY started_at DESC LIMIT 1`. `delete_started_before` runs `DELETE … WHERE started_at < %s AND id NOT IN (…)`. `save` updates `WHERE id = %s AND state = 'running'`. PyMySQL errors become `PersistenceError`. |
| `TisStoreSynchronizer` (`infrastructure/tis/store_synchronizer.py`) | `StoreSynchronizer` | See the subsection below the table. |
| `RunWatcher` (`infrastructure/tis/run_watcher.py`) | (used by `TisStoreSynchronizer`) | See the subsection below the table. |
| `SyncFailureMessages` (`infrastructure/tis/sync_failure_messages.py`) | (used by `RunWatcher`) | See the subsection below the table. |
| `TisSyncLockProbe` (`infrastructure/tis/sync_lock_probe.py`) | `SyncLockProbe` | `sink.acquire_lock(owner="market-database-probe")`, then release it at once, gives `False`. `SinkLocked` gives `True`; any other `SinkError` becomes `PersistenceError`. The probe writes the visibility-only `lock_owner` and heartbeat columns of the sink's `sync_state`. `TisSyncExclusion` already does the same. |
| `TisSyncExclusion` (existing, `subscription`) | `SyncExclusion` | Unchanged; it uses the same lock. |
| `UnavailableSyncStatusReader` (existing) | `SyncStatusReader` | It gains `latest_succeeded() -> None`. After this feature, it is only used by `local-market-data` tests. |

#### `TisStoreSynchronizer`

For each run it builds a `SyncEngine` from:

- `StoreClient(TIS_BASE_URL, TIS_API_KEY, client_name="market-database")`
- the shared sink
- `SyncConfig`, with:
  - `subscription=TIS_SUBSCRIPTION`
  - `removal_policy=RemovalPolicy.PURGE`, because Story 1 requires a
    removed item's data to be deleted, and the `tis-client` default
    `FREEZE` keeps it
  - `poll_schedule=PollSchedule.every(86_400)`
  - `reconcile=ReconcileConfig(schedule=PollSchedule.every(0.001),
    scope=ReconcileScope.recent(3), max_trading_items_per_run=None)`
  - `lock_owner="market-database:<host>:<pid>:<trigger>"`

It then registers a `RunWatcher` as `on_state_change` and calls
`engine.run_forever(stop=cancel)`.

- `SinkLocked` from the lock acquire becomes `SyncInProgress`.
- An exception from `run_forever` passes through to `RunSyncRun`.
- The API key is held only by the `StoreClient`.

#### `RunWatcher`

It turns engine state transitions into calls on the listener and on the
engine. It is called on the engine thread, inside the lock.

- **First transition:** calls `listener.started()`.
- **Entering `RECONCILING`:** marks that verification has started. If it
  then moves to `BACKOFF`, the mark is cleared: `tis-client` resumes
  through catch-up, and verification has to run again.
- **`IN_SYNC` after verification has started:** calls `engine.stop()`.
  This covers both a finished reconcile and a finished rebuild.
- **Transient failures:** each transition to `BACKOFF`, except a
  `resync_deferred`, records a failure on its `TransientFailureStreak`.
  Any `*_applied` or `*_merged`, `reconciled` or `IN_SYNC` transition
  records progress. When the streak is exhausted, it calls `engine.stop()`
  and remembers the reason "gave up".
  Verifications that fail are also counted on a second streak that
  progress elsewhere doesn't reset. Every retry of a verification first
  catches up successfully, which resets the first streak, so without the
  second one a verification that always fails would never end.
- **`STOPPED`:**
  - If the run gave up, the outcome is `FAILED` with the readable
    `last_error`, prefixed "Gave up after 8 failed attempts:".
  - If `cancel` is set, the outcome is `INTERRUPTED`.
  - Otherwise the outcome is `COMPLETED`, with a `VerificationResult`
    built from `engine.status().last_reconciliation`:
    - the counts are `trading_items_checked` and `months_repaired`
    - `failed` entries are grouped by item into `UnrepairedDrift`
      (`period=None` means corporate actions)
    - `rebuilt` is true if a `RESYNC_REQUIRED` was followed by a rebuild
  - If the last report is `RESYNC_REQUIRED` but no rebuild followed, or
    there is no report, the outcome is `FAILED`, never `COMPLETED`.
- **`FAILED`:** the outcome is `FAILED` with the readable `last_error`.

The watcher then calls `listener.finished(outcome)`. `tis-client` swallows
errors raised in a state listener, so the watcher keeps an error from
`started()` or `finished()`, and `TisStoreSynchronizer` raises it after
`run_forever` returns.

#### `SyncFailureMessages`

It turns `tis-client`'s `last_error` (`"<ExceptionType>: <message>"`)
into a message the trader can read (Story 5). The mapping goes by
exception type:

| Exception type | Message |
|----------------|---------|
| `AuthError` | "TradingItemStore authentication failed" |
| `RateLimited` | "TradingItemStore rate limit exceeded" |
| `TransientError`, `SnapshotNotReady` or `OSError` | "TradingItemStore unreachable" |
| `SinkUnavailable` | "Market Database (MySQL) unreachable" |
| `SinkConfigurationError` or `SinkSchemaMismatch` | "Market Database configuration error (privileges or schema version)" |
| `NotFound` | "TradingItemStore: Subscription or resource not found" |
| `StoreError` | "TradingItemStore reported an error" |
| `ContractError` | "TradingItemStore response not understood (check the tis-client version)" |
| anything else | "Sync failed (<ExceptionType>)" |

Every message also goes through `redact(text, api_key)`, which replaces
any occurrence of the API key with `***`. This is defence in depth for
Stories 2 and 5.

## API Layer

> Lives under `src/market_database/api/`.

### Endpoints

| Method | Path | Command/Query used | Request schema | Response schema |
|--------|------|---------------------|------------------|-------------------|
| n/a | n/a | n/a | n/a | n/a |

There is no HTTP API. The driving adapters are:

- **CLI** (`api/cli/sync.py`, run as `python -m market_database.api.cli.sync`)
  - `main() -> int`, with `sys.exit(main())`, does this in order:
    1. `Settings.from_env()`: `MissingSetting` → one stderr line naming
       the setting, exit `1`.
    2. Composition (`api/cli/composition.py`) and `ensure_schema`.
    3. `RunSyncRun.execute(CRON, never_cancelled, on_started)`.
    4. `on_started` writes one `INFO` log line "Sync Run started
       (trigger=cron)", once the run holds the lock and has its record.
       A skipped run therefore writes only its own line.
    5. One log line "Sync Run succeeded" or "Sync Run failed: <error>".
  - Exit codes: `0` succeeded, `1` failed or the result couldn't be
    saved. `SyncInProgress` gives one log
    line "Sync Run skipped: another sync holds the lock" and exit `2`,
    with no run record. Any other exception gives exit `1`, and its log
    line carries the exception type only.
  - **Logging:** the CLI configures its own `market_database.sync` logger
    with a stderr handler. It adds a `NullHandler` with
    `propagate=False` to the `tis_client` and `market_database` loggers,
    so no other lines break the "one line at start, one at end" rule.
  - **README:** gets example crontab and launchd entries (Story 2).
- **Desktop** (existing `api/desktop/composition.py`, `subscription`):
  this feature's tasks change one thing there. The composition wires
  `RecordedSyncStatusReader` and `ManualSyncTrigger` instead of the
  `Unavailable*` adapters. The close path (`MainWindow` →
  `SyncStatusPresenter.shutdown()` → `StopManualSync` →
  `SyncTrigger.shutdown`) is already part of the approved `subscription`
  design.

## Frontend Design

No new UI. The sync status panel and "Sync now" belong to `subscription`
and work unchanged through the ports.

### Components

| Component | Responsibility | Consumes (API/state) |
|-----------|-----------------|------------------------|
| n/a | n/a | n/a |

### State management

None new.

## Single Responsibility Check

| Module/Class | Single responsibility |
|---------------|-------------------------|
| `SyncRun` | Represents one Sync Run through its lifecycle. |
| `SyncRunId` | Identifies one Sync Run. |
| `VerificationCounts` | Holds the counts of one verification. |
| `UnrepairedDrift` | Describes what stayed different for one Trading Item. |
| `VerificationResult` | Summarises one verification of the local copy. |
| `SyncOutcome` | Describes how one Sync Run ended. |
| `TransientFailureStreak` | Decides when consecutive transient failures should end a run. |
| `SyncRunRetention` | Decides which old run records may be deleted. |
| `sync_run/exceptions.py` | Declares this aggregate's domain errors. |
| `SyncRunRepository` | Port for persisting Sync Runs. |
| `StoreSynchronizer` | Port for running one synchronisation under the sync lock. |
| `SyncLockProbe` | Port for telling whether the sync lock is held. |
| `RunSyncRun` | Executes one recorded Sync Run. |
| `_RunRecorder` | Turns synchroniser callbacks into Sync Run record changes. |
| `ManualSyncTrigger` | Runs manual Sync Runs in the background for the desktop app. |
| `RecordedSyncStatusReader` | Serves recorded Sync Runs to readers. |
| `MySqlSyncRunRepository` | Persists Sync Runs in MySQL. |
| `TisStoreSynchronizer` | Runs `tis-client`'s `SyncEngine` as one Sync Run. |
| `RunWatcher` | Interprets the engine's state transitions for one Sync Run. |
| `SyncFailureMessages` | Turns `tis-client` errors into readable messages. |
| `TisSyncLockProbe` | Probes the `tis-client` sink lock. |
| `application/sync_run/enums.py` | Re-exports the Sync Run enums for the entrypoints. |
| `api/cli/sync.py` | Runs one cron Sync Run as a process with an exit code. |
| `api/cli/composition.py` | Wires adapters into `RunSyncRun` for the CLI. |

## Testing Strategy

Tests mirror `src/` under `tests/market_database/…`.

- **Domain** (pure):
  - `SyncRun`: every allowed and forbidden transition, and the
    invariants
  - `VerificationResult.failure_message`: ordering, and a mix of months
    and corporate actions
  - `TransientFailureStreak`: 7 failures, then the 8th, and a reset on
    progress
  - `SyncRunRetention`: the cutoff, and keeping the latest run and the
    latest succeeded run
- **Application** (fakes for the repository, synchroniser, probe and
  internal list):
  - `RunSyncRun`: each outcome kind, a leftover `running` record
    interrupted on start, pruning at start, `SyncInProgress` creating no
    record, and an unexpected error after start recorded as failed
  - `RecordedSyncStatusReader`: an abandoned run when the lock is free,
    and no change when the lock is held
  - `ManualSyncTrigger`: returns once the run is recorded, refused while
    locked, and `shutdown` both before and after the timeout
- **Infrastructure without MySQL:** `TisStoreSynchronizer` and
  `RunWatcher` over `tis_client.testing.FakeStore` and `MemorySink`. Cases:
  - first run bootstraps
  - a no-change run makes no snapshot or bar download calls
    (`FakeStore.calls`, Story 1)
  - an added item is backfilled, and a removed item is purged
  - verification checks only the last 3 months, and only differing
    months are downloaded again
  - drift that can be repaired → `COMPLETED` clean
  - repairs that fail → `UnrepairedDrift`
  - `RESYNC_REQUIRED` → rebuild in the same run → `COMPLETED` with
    `rebuilt`
  - 8 transient failures (`fail_next`) → `FAILED` "Gave up…"
  - `AuthError` → "TradingItemStore authentication failed"
  - cancel → `INTERRUPTED`
  - a stop part-way and a second run continue from the saved cursor
  - the lock is held from `started()` to `finished()`, checked with a
    second sink acquiring it

  `SyncFailureMessages` gets one test per exception type, and a redaction
  test.
- **Integration** (`@pytest.mark.integration`,
  `MARKET_DB_TEST_MYSQL_URL`):
  - `MySqlSyncRunRepository` and its retention delete
  - `ensure_schema` run twice
  - `TisSyncLockProbe` against a lock held by a second `MySqlSink`
  - reads by `local-market-data` while a bootstrap swap runs see whole
    data (Story 1, readable during a rebuild)
- **CLI:** `main()` with monkeypatched settings and a fake synchroniser.
  Cases: exit codes 0, 1 and 2, a missing setting (named, before any
  contact), exactly two stderr lines, and no API key in the output.
- **Desktop:** a `pytest-qt` test that closing the window during a fake
  long run calls `shutdown` and records "Interrupted". Playwright doesn't
  apply.

## Open Questions / Risks

- [x] **`tis-client` version pinned to `>=0.18,<0.19`** (2026-12-16).
      The run driver (`run_forever()` with an almost-immediate reconcile
      schedule and a stopping listener) relies on documented behaviour of
      0.18's idle loop. `local-market-data`'s `SinkLatestBarDates` relies
      on sink schema version 4. An upgrade is therefore a deliberate step:
      raise the bound, then run the pinned driver tests and the
      sink-schema integration test. `tech.md`'s runtime table
      (`≥ 0.18.0`) and `pyproject.toml` get the pin in the first
      implementation task, because this phase may not edit them. A future
      `run_once(reconcile=…)` would replace `RunWatcher`'s stop logic.
- [x] **Changes to `subscription` are in its approved design**
      (2026-12-16): `SyncStatusReader.latest_succeeded()`,
      `SyncTrigger.shutdown(timeout)` with `StopManualSync`, `sync_runs`
      in `ensure_schema`, `MissingSetting(name)`, and the close path
      through `SyncStatusPresenter`. The only `subscription` file this
      feature's tasks change is `api/desktop/composition.py`, to wire the
      real adapters.
- [x] **Reconciler behaviour checked** in `tis-client` 0.18.0.
      `RepairDrift` checks each repaired month and corporate-action set
      again, and reports only the ones that still differ ("checksum
      differs after repair").
- [x] **`FakeStore` checked** in `tis-client` 0.18.0. It offers
      `get_checksums`, `create_snapshot`/`get_snapshot`, `fail_next` and
      `calls`, which is enough for the infrastructure tests.
- [ ] **Sequencing.** `subscription` is implemented first. This feature
      needs its sync ports, `Settings`, `build_sink`, `ConnectionFactory`
      and `ensure_schema`. `tasks.md` handles the ordering.
- [ ] **Accepted risk: readable errors parse `last_error`.** In
      `run_forever` mode, `tis-client` exposes the failure only as the
      string `"<Type>: <message>"`. An unknown type falls back to "Sync
      failed (…)".
- [ ] **Accepted edge case.** If `run_forever` raises an unexpected error,
      the lock is released before `RunSyncRun` records the failure. A
      status read in that gap may record "Interrupted" first. The run is
      `failed` either way.
- [ ] **Remaining assumptions (non-blocking):**
  - a 5 s wait on desktop close
  - the probe's writes to the sink's `sync_state.lock_owner` and
    heartbeat columns are harmless, since they are for visibility only
