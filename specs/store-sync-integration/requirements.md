# Requirements: store-sync-integration

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## Introduction

The Market Database keeps a local copy of the price data (daily bars and
corporate actions) of every Trading Item in its `TradingItemStore`
Subscription. Which items those are is managed by the `subscription`
feature, and other apps read the data through the `local-market-data`
feature. This feature does two things:

- **Runs the sync.** A **Sync Run** brings the local copy up to date with
  the `TradingItemStore`, transferring only what changed wherever
  possible. Runs start from a cron-scheduled command or from the desktop
  app's "Sync now".
- **Verifies the data.** Each run ends by checking recent data against the
  `TradingItemStore` and repairing any drift.

All `TradingItemStore` communication, synchronisation and verification use
the `tis-client` library. Terms follow `docs/domain/glossary.md`.

## Definitions used below

- **Sync lock**: the single lock that only one Sync Run, or one
  `subscription` delete, can hold at a time. It is the `tis-client` sink
  lock on the Market Database's MySQL database.
- **In sync**: the local copy has applied every `TradingItemStore` change
  up to the store's head at the time the run checked it.
- **Price data**: the daily bars and corporate actions of a Trading Item.

## User stories

### Group A — Running a sync

#### Story 1: Bring local price data up to date

> As a **trader**, I want **a Sync Run to bring the Market Database's price
> data up to date with the `TradingItemStore`**, so that **my apps read
> correct, current prices**.

**Acceptance criteria:**

- [ ] A Sync Run continues until the local copy is in sync, then ends.
- [ ] The very first run, on an empty Market Database, loads the full
      price data of every subscribed Trading Item.
- [ ] Later runs transfer only the changes since the previous run. A run
      when nothing has changed in the `TradingItemStore` requests no
      snapshot and downloads no bars. This is checked by the calls made
      to the `TradingItemStore`.
- [ ] A Trading Item added to the Subscription since the last run gets its
      full history loaded in the next run.
- [ ] A Trading Item removed from the Subscription has all its local price
      data deleted by the next run.
- [ ] Only the `TradingItemStore` is contacted. No other external API is
      called.
- [ ] If a run stops part-way for any reason, nothing that was applied is
      lost or duplicated. The next run continues from the last point that
      was saved.
- [ ] Price data that is readable before a run stays readable, and
      consistent, while the run is in progress. This includes a full
      rebuild (Story 4).

#### Story 2: Run a scheduled sync from cron

> As a **trader**, I want **a command that runs one Sync Run and exits**,
> so that **I can schedule regular syncs with cron or launchd**.

**Acceptance criteria:**

- [ ] The command `python -m market_database.api.cli.sync` runs one Sync
      Run, recorded with trigger `cron` (Story 5), and exits.
- [ ] It exits with code `0` when the run succeeded and `1` when it
      failed. It exits with `2` when another Sync Run already holds the
      sync lock. In that case it starts no run and creates no run record.
- [ ] It reads its settings from the same environment variables as the
      desktop app (MySQL URL, `TradingItemStore` URL, API key,
      Subscription name, sink table prefix). A missing setting gives exit
      code `1` and a message naming the setting, before anything is
      contacted.
- [ ] It writes one log line when it starts and one when it ends (with the
      outcome) to standard error. Neither the log nor any stored error
      message ever contains the API key.
- [ ] The README documents an example crontab entry and an example
      launchd entry. The schedule itself is set up outside the app.

#### Story 3: Run a sync manually from the desktop app

> As a **trader**, I want **"Sync now" in the desktop app to start a Sync
> Run**, so that **I get fresh prices without waiting for the schedule**.

**Acceptance criteria:**

- [ ] "Sync now" starts a Sync Run inside the desktop app, recorded with
      trigger `manual`. The control returns at once, and the rest of the
      app stays usable during the run.
- [ ] If another Sync Run (cron or manual) holds the sync lock, no run is
      started and the app says a sync is already in progress.
- [ ] If the desktop app is closed during a manual run, the run stops and
      is recorded as `failed` with the error "Interrupted". The next run
      continues from the last saved point (Story 1).

### Group B — Verifying the data

#### Story 4: Check and repair recent data at the end of each run

> As a **trader**, I want **each Sync Run to verify recent data against the
> `TradingItemStore` and repair differences**, so that **I can trust the
> local data even if something went wrong earlier**.

**Acceptance criteria:**

- [ ] Once the run is in sync, it compares the local price data of every
      subscribed Trading Item with the `TradingItemStore`, using
      checksums, for the last 3 calendar months, the current month
      included. Only months that differ are downloaded again. Drift in
      older months is not detected.
- [ ] Each month that differs is replaced from the `TradingItemStore` and
      then checked again.
- [ ] If the comparison finds too much drift for repairs to be worthwhile,
      the run rebuilds the whole local copy from a fresh snapshot within
      the same run. The run succeeds if the rebuild succeeds. The
      threshold is `tis-client`'s `RESYNC_REQUIRED` outcome.
- [ ] If any month or corporate-action set still differs after its repair,
      the run is recorded as `failed`. The error lists each affected
      EODHD code with the months or corporate actions that could not be
      repaired. All data synced and repaired so far is kept.
- [ ] The run record stores the number of Trading Items checked and the
      number of months repaired (Story 5).

### Group C — Recording Sync Runs

#### Story 5: Record every Sync Run

> As a **trader**, I want **every Sync Run recorded with its outcome**, so
> that **the desktop app can show whether my data is up to date**.

**Acceptance criteria:**

- [ ] Each started Sync Run is stored in the Market Database with:
  - state (`running`, `succeeded` or `failed`)
  - trigger (`manual` or `cron`)
  - start time and end time, both in UTC
  - an error message when the state is `failed`
  - the reconciliation counts from Story 4
- [ ] A run is recorded as `running` from the moment it holds the sync
      lock. When it ends, it is updated to `succeeded` or `failed` with
      its end time.
- [ ] At most one run is `running` at any time.
- [ ] A run left `running` by a process that died (killed, crashed, or
      the machine stopped) is recorded as `failed` with the error
      "Interrupted". This happens no later than the next status read or
      run start. A run counts as abandoned when no process holds the sync
      lock for it.
- [ ] Error messages are readable by the trader, for example
      "TradingItemStore authentication failed" rather than a stack trace,
      and never contain the API key.
- [ ] Run records whose start time is more than 90 days old are deleted
      when a new run starts. The most recent run and the most recent
      `succeeded` run are always kept.
- [ ] The latest run is available through the `subscription` feature's
      `SyncStatusReader` port. The latest `succeeded` run is available
      through the same port. The `local-market-data` price data reader
      uses it. Starting a manual run is available through
      its `SyncTrigger` port, and the `SyncExclusion` port uses the same
      sync lock.

## Out of scope

- Managing the Subscription or internal list, and the desktop UI for sync
  status. Both are in the `subscription` feature; this feature only
  implements its sync ports.
- Reading price data from other apps. This is in the `local-market-data`
  feature.
- Notifications or alerts for failed runs; failures show only in the
  desktop app and the logs.
- A UI for setting up the cron schedule, and a separate "full resync" or
  "reconcile now" action.
- Showing sync history beyond the latest run.
- Currency conversion of dividends, intraday data, and anything other
  than daily bars and corporate actions.
- Any external data source other than the `TradingItemStore`.

## Open questions

- [x] The reconciliation window of the last 3 calendar months (Story 4)
      is confirmed.
- [x] The latest `succeeded` run is exposed and kept by the cleanup
      (Story 5), as `local-market-data` Story 1 requires.
