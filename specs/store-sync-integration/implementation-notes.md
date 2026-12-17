# Implementation notes: store-sync-integration

Deviations from `design.md` / `tasks.md` that came up during implementation, and where the
choice was mine. N1–N6 and N8 are now in `design.md` (updated with the review fixes R1–R6,
2026-12-17).

## N1: `InvalidSyncRunData` (new exception)

D2–D9 reject invalid values (a bad `SyncRunId`, negative counts, an empty drift entry, a
`SyncOutcome` with the wrong fields, `limit < 1`, a `SyncRun` that ends before it starts).
No task names the exception, so `domain/sync_run/exceptions.py` gains
`InvalidSyncRunData(ValueError)` with a `reason`.

## N2: `_RunRecorder` and `RunSyncRun` take more than the tasks list

- `_RunRecorder` also takes `SubscribedTradingItemRepository` (to turn item ids into EODHD
  codes in the failure message; an unreadable list falls back to ids), a `SyncRunRetention`
  and the optional `on_started` callback. It has a `fail_unexpectedly(error)` method that
  `RunSyncRun` uses.
- `RunSyncRun` also treats a synchroniser that returns without calling `finished()` as a
  failed run ("Unexpected error (RuntimeError)"), so a record is never left `running`.
- `RunSyncRun(synchronizer, repository, subscribed_items, now, retention)`: the design
  names the first three; `retention` defaults to `SyncRunRetention()`.

## N3: `RunWatcher` edge cases the design does not mention

- A last report of `RESYNC_REQUIRED` with no rebuild in the same run gives `FAILED`
  "Verification did not finish", not a clean `COMPLETED`.
- A run that ends in the engine's `FAILED` while `start_error` is set makes no `finished()`
  call (there is no record to finish).

## N4: `TisSyncLockProbe` maps other sink errors

Besides `SinkLocked` → `True`, any other `SinkError` becomes `PersistenceError`, the same
as `TisSyncExclusion` does.

## N5: the CLI start line is logged from `on_started`

C3 says to log "Sync Run started" before `execute`. Then a skipped run would print two
lines, and C3t requires one. The line is logged from the `on_started` callback, so it appears
only once the run holds the lock and has its record.

## N6: `SyncNotConfigured` branch removed from `SyncStatusPresenter`

U2 says every start error other than `SyncInProgress` shows "Could not start sync:
<ExceptionType>". The old special case for `SyncNotConfigured` is gone. The button is still
disabled with "Sync not configured" when the trigger is unavailable.

## N7: test helpers added beyond the tasks

- `tests/market_database/store_fixtures.py`: `membership_event`, `bar_on`, `bar_event`, and a
  `store_type` argument for `make_store`.
- `tests/market_database/snapshot_fixtures.py`: `stage_snapshot_of(store, ids)` builds the
  `csv.gz` snapshot files that `Bootstrap` reads.
- `tests/market_database/infrastructure/tis/sync_world.py` (a `FakeStore` + `MemorySink` +
  `FakeSyncClock` harness, also used by E1 with a MySQL sink) and `watcher_support.py`.
- `FakeStore` filters the change feed by current membership, so it would hide the removal of
  an item that just left the Subscription. `StoreWithMembershipFeed` (in `sync_world.py`)
  also delivers `subscription.*` events, as the real store does.
- Tests that cancel a run set the signal and then sleep 0.7 s. `run_forever` forwards the
  signal to the engine from a thread that polls every 0.2 s, so there is no event to wait for.

## N8: `application/sync_run/enums.py` (new task A6)

The CLI and both composition roots need `SyncRunTrigger` (the CLI also `SyncRunState`), but
`domain-driven-design.md` says `api/` never depends on `domain/` directly. A6 adds a module
that only re-exports the two enums, like `application/errors.py` (`subscription` A11). A6t
also checks that no module under `api/` imports `domain/`.
Approved by the user on 2026-12-17.

## N9: tests get a temporary home folder instead of a `work_dir`

Clarification 6 says tests pass `tmp_path` as `work_dir`. Instead, an autouse fixture in
`tests/market_database/conftest.py` points `HOME` at a temporary folder for every test. It
covers the default `work_dir` (`~/.cache/tis-client/<subscription>`) everywhere, also in tests
written later.

## MySQL integration run

The user ran `pytest -m integration` against a local MySQL test database on 2026-12-17: 38
passed, none skipped. That covers I1t, I2t, I3t and E1 here, and the integration tests of
`subscription`.

After the review fixes (R1–R6) the user ran them again on the same day: 40 passed, none
skipped. The two new tests cover R1 (a finished run is final) and R6t (reads during a rebuild).
