# Requirements: store-sync-integration

## Status

- [x] Draft
- [ ] In Review
- [ ] Approved

## Introduction

The Market Database keeps a local copy of the price data (daily bars and
corporate actions) of every Trading Item in its `TradingItemStore`
Subscription. Which items those are is managed by the `subscription`
feature. This feature does three things:

- **Runs the sync.** A **Sync Run** brings the local copy up to date with
  the `TradingItemStore`, transferring only what changed wherever
  possible. Runs start from a cron-scheduled command or from the desktop
  app's "Sync now".
- **Verifies the data.** Each run ends by checking recent data against the
  `TradingItemStore` and repairing any drift.
- **Serves the data.** The trader's other Python apps read prices through
  a local Python library, without calling any external API.

All `TradingItemStore` communication, synchronisation and verification use
the `tis-client` library. Terms follow `docs/domain/glossary.md`.

## Definitions used below

- **Sync lock**: the single lock that only one Sync Run, or one
  `subscription` delete, can hold at a time. It is the `tis-client` sink
  lock on the Market Database's MySQL database.
- **In sync**: the local copy has applied every `TradingItemStore` change
  up to the store's head at the time the run checked it.
- **Price data**: the daily bars and corporate actions of a Trading Item.
- **Price data reader**: the Python library this feature provides to other
  apps for reading price data (Group D).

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
      checksums, for the last 3 months _(assumption)_. Only months that
      differ are downloaded again.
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
      when a new run starts. The most recent run is always kept.
- [ ] The latest run is available through the `subscription` feature's
      `SyncStatusReader` port. Starting a manual run is available through
      its `SyncTrigger` port, and the `SyncExclusion` port uses the same
      sync lock.

### Group D — Reading price data from other apps

#### Story 6: See which Trading Items have data, and how fresh it is

> As a **trader writing an app**, I want to **list the Trading Items the
> Market Database holds, with the latest date for each**, so that **my
> app knows what it can ask for and how current it is**.

**Acceptance criteria:**

- [ ] The price data reader returns every Trading Item in the internal
      list. For each one it gives:
  - EODHD code
  - name
  - currency
  - date of the latest daily bar held locally, or none if no data has
    been loaded yet
- [ ] The list is sorted by EODHD code.
- [ ] The reader also returns the end time of the latest `succeeded` Sync
      Run, or none if no run has ever succeeded.

#### Story 7: Read adjusted daily bars

> As a **trader writing an app**, I want to **read split-adjusted or
> total-return-adjusted daily bars for one EODHD code and date range**, so
> that **my analysis is not distorted by splits and dividends**.

**Acceptance criteria:**

- [ ] The trader asks for an EODHD code (normalised as in `subscription`),
      a start date and an end date (inclusive), and a mode of `split` or
      `total_return`.
- [ ] The reader returns one row per trading day in the range, ordered by
      date. Each row has date, open, high, low, close and volume.
      Adjustment follows `tis-client`'s `adjust()` rules: adjusted as of
      the latest bar held, with exact decimal prices.
- [ ] Adjustment uses all corporate actions held for the item, including
      those after the end date, so the same date returns the same
      adjusted price whatever range is requested.
- [ ] A code not in the internal list, a start date after the end date,
      or an unknown mode raises a clear error naming the problem.
- [ ] A dividend in a currency other than the item's currency raises an
      error naming the code. Currency conversion is out of scope.
- [ ] A range with no bars returns an empty result, not an error.
- [ ] Reading 10 years of daily bars for one code takes under 1 second
      on a local MySQL database _(assumption)_.

#### Story 8: Read corporate actions

> As a **trader writing an app**, I want to **read the splits and dividends
> of one EODHD code**, so that **I can see why adjusted prices differ from
> traded prices**.

**Acceptance criteria:**

- [ ] For an EODHD code in the internal list, the reader returns all
      splits and dividends held locally, ordered by ex-date.
- [ ] Each split has its ex-date and ratio (from and to). Each dividend
      has its ex-date, amount and currency.
- [ ] A code not in the internal list raises a clear error naming the
      code. A code with no corporate actions returns an empty result.

#### Story 9: Price data reads never depend on the network

> As a **trader writing an app**, I want **reads to work from the local
> database alone**, so that **my apps keep working when the
> `TradingItemStore` is down and never use its quota**.

**Acceptance criteria:**

- [ ] Stories 6–8 read only the Market Database's MySQL database and work
      when the `TradingItemStore` is unreachable.
- [ ] Reads during a Sync Run return the data as it was before or after
      each change the run commits, never a half-applied change.
- [ ] The reader is read-only. It offers no way to change price data,
      Sync Runs or the internal list.
- [ ] A Python app can use it after installing this project's package and
      setting the MySQL URL and sink table prefix.

## Out of scope

- Managing the Subscription or internal list, and the desktop UI for sync
  status. Both are in the `subscription` feature; this feature only
  implements its sync ports.
- Unadjusted (raw) bars through the price data reader _(not selected;
  easy to add later because `tis-client` supports mode `none`)_.
- An HTTP API or support for non-Python apps.
- Notifications or alerts for failed runs; failures show only in the
  desktop app and the logs.
- A UI for setting up the cron schedule, and a separate "full resync" or
  "reconcile now" action.
- Showing sync history beyond the latest run.
- Currency conversion of dividends, intraday data, and anything other
  than daily bars and corporate actions.
- Any external data source other than the `TradingItemStore`.

## Open questions

- [ ] Confirm the reconciliation window of the last 3 months (Story 4)
      and the 1-second read target (Story 7). Both are stated as
      assumptions and are non-blocking.
