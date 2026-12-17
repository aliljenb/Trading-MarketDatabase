# Requirements: local-market-data

## Status

- [x] Draft
- [x] In Review
- [x] Approved

## Introduction

The Market Database keeps a local copy of the price data of every Trading
Item in its `TradingItemStore` Subscription. The `store-sync-integration`
feature keeps that copy up to date. This feature **serves the data**: the
trader's other Python apps read prices through a local Python library,
without calling any external API. Terms follow `docs/domain/glossary.md`.

## Definitions used below

- **Price data**: the daily bars and corporate actions of a Trading Item.
- **Price data reader**: the Python library this feature provides to other
  apps for reading price data.
- **Adjustment basis**: the date of the latest daily bar held locally for a
  Trading Item when a read was made. Adjusted prices are adjusted as of
  this date, so a Sync Run that adds a bar or corporate action can change
  them.

## User stories

### Group A — Reading price data from other apps

#### Story 1: See which Trading Items have data, and how fresh it is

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
      Run (`store-sync-integration`), or none if no run has ever
      succeeded.

#### Story 2: Read adjusted daily bars

> As a **trader writing an app**, I want to **read split-adjusted or
> total-return-adjusted daily bars for one EODHD code and date range**, so
> that **my analysis is not distorted by splits and dividends**.

**Acceptance criteria:**

- [ ] The trader asks for an EODHD code (normalised as in `subscription`),
      a start date and an end date (inclusive), and a mode of `split` or
      `total_return`.
- [ ] The reader returns one row for each daily bar held locally in the
      range, ordered by date. Missing days are not filled in. Each row has
      date, open, high, low, close and volume. Adjustment follows
      `tis-client`'s `adjust()` rules: adjusted as of the adjustment basis,
      with exact decimal prices.
- [ ] Each result states its adjustment basis. All rows of one result are
      read from the same data state, even while a Sync Run is committing
      changes. If two results for the same code have the same adjustment
      basis and no corporate action changed in between, the same date has
      the same adjusted price in both.
- [ ] Adjustment uses all corporate actions held for the item, including
      those after the end date, so the same date returns the same
      adjusted price whatever range is requested.
- [ ] A code not in the internal list, a start date after the end date,
      or an unknown mode raises the matching error from Story 5.
- [ ] In `total_return` mode, a dividend in a currency other than the
      item's currency raises the unsupported dividend currency error
      (Story 5). In `split` mode, dividends are not used, so such a
      dividend does not cause an error. Currency conversion is out of
      scope.
- [ ] A range with no bars returns an empty result, not an error.
- [ ] Reading 10 years (about 2,500 bars) of adjusted daily bars for one
      code takes under 1 second. This is measured on the trader's machine
      against a local MySQL database that has already served one read.

#### Story 3: Read corporate actions

> As a **trader writing an app**, I want to **read the splits and dividends
> of one EODHD code**, so that **I can see why adjusted prices differ from
> traded prices**.

**Acceptance criteria:**

- [ ] For an EODHD code in the internal list, the reader returns all
      splits and dividends held locally, ordered by ex-date.
- [ ] Each split has its ex-date and ratio (from and to). Each dividend
      has its ex-date, amount and currency.
- [ ] A code not in the internal list raises the unknown code error
      (Story 5). A code with no corporate actions returns an empty result.

#### Story 4: Price data reads never depend on the network

> As a **trader writing an app**, I want **reads to work from the local
> database alone**, so that **my apps keep working when the
> `TradingItemStore` is down and never use its quota**.

**Acceptance criteria:**

- [ ] Stories 1–3 read only the Market Database's MySQL database and work
      when the `TradingItemStore` is unreachable.
- [ ] Reads during a Sync Run return the data as it was before or after
      each change the run commits, never a half-applied change.
- [ ] The reader is read-only. It offers no way to change price data,
      Sync Runs or the internal list.
- [ ] A Python app can use it after installing this project's package and
      providing the MySQL URL and sink table prefix. No `TradingItemStore`
      setting (URL, API key, Subscription name) is needed.
- [ ] By default the reader takes these from the same environment
      variables as the desktop app and the sync command:
      `MARKET_DB_MYSQL_URL` and `TIS_SINK_TABLE_PREFIX`. The prefix
      defaults to `tis_` when it is not set.
- [ ] An app may pass the MySQL URL, the prefix, or both in code instead.
      A value passed in code takes precedence over the environment
      variable.

#### Story 5: Failures my app can handle

> As a **trader writing an app**, I want **each kind of reader failure to
> raise its own error type**, so that **my app can handle each one in
> code instead of parsing messages**.

**Acceptance criteria:**

- [ ] Every error the reader raises derives from one common reader error
      type, so an app can catch them all at once.
- [ ] Each of these failures raises its own error type:
  - **unknown code**: the EODHD code is not in the internal list. The
    message names the code.
  - **invalid request**: a start date after the end date, or an unknown
    mode. The message names the problem.
  - **unsupported dividend currency**: see Story 2. The message names the
    code and the dividend's currency.
  - **configuration missing**: the MySQL URL is neither passed in code nor
    set in `MARKET_DB_MYSQL_URL`. The message names the setting. This is
    raised before the database is contacted.
  - **data unavailable**: the MySQL database cannot be reached, the
    credentials are rejected, or the price data tables do not exist yet
    (no Sync Run has created them).
- [ ] No error message contains the MySQL password or any other
      credential.

## Out of scope

- Running, verifying and recording Sync Runs. These are in the
  `store-sync-integration` feature.
- Managing the Subscription or internal list. This is in the
  `subscription` feature.
- Keeping several reads on one fixed data state. Each read is consistent
  on its own and reports its adjustment basis (Story 2). An app that
  combines reads compares the bases itself.
- Unadjusted (raw) bars through the price data reader _(not selected;
  easy to add later because `tis-client` supports mode `none`)_.
- An HTTP API or support for non-Python apps.
- Currency conversion of dividends, intraday data, and anything other
  than daily bars and corporate actions.
- Any external data source other than the `TradingItemStore`.

## Open questions

- [x] The 1-second read target (Story 2) is confirmed.
- [x] Settings (Story 4) come from `MARKET_DB_MYSQL_URL` and
      `TIS_SINK_TABLE_PREFIX`, and values passed in code take precedence.
