# Requirements: subscription

## Status

- [x] Draft
- [x] In Review
- [x] Approved (amended 2026-12-17: requesting codes that are not onboarded, Stories 2 and 3; file limit 500; progress bars, Stories 2, 3 and 6; re-approved 2026-12-17; amended 2026-12-17: duration of a finished sync run, Story 6; re-approved 2026-12-17; amended 2026-12-17: deleting several codes in one action, Stories 5 and 8; re-approved 2026-12-17; amended 2026-12-17: removing the deletion summary when a new action starts, Story 8; re-approved 2026-12-17; amended 2026-12-17: deleting one code is confirmed and reported like deleting several, Stories 5 and 8; re-approved 2026-12-17; amended 2026-12-18: file limit raised from 500 to 1,000 distinct codes, Story 2; re-approved 2026-12-18)

## Introduction

The Market Database only holds price data for the trading items it is
subscribed to in the `TradingItemStore`. Trading items are identified by
their **EODHD code** (`<SYMBOL>.<EXCHANGE>`, e.g. `AAPL.US`, `MSFT.US`,
`VOLV-B.ST`). This feature gives a trader a simple desktop app, built in
this repository (`frontend/`), to manage the Market Database's internal
list of EODHD codes (a table in its MySQL database) together with the
Market Database's subscription in the `TradingItemStore`: bulk-adding
codes from a CSV file, adding single codes, deleting one or several codes,
and viewing and triggering the `TradingItemStore` sync. All communication with the
`TradingItemStore` goes through the `tis-client` library. How a sync run
transfers price data is a separate feature (`store-sync-integration`); this
feature only shows its status and lets the trader start it.

## Definitions used below

- **Normalise**: trim surrounding whitespace and convert to uppercase
  (` volv-b.st ` → `VOLV-B.ST`). The normalised code is what is validated,
  stored and displayed.
- **Well-formed code**: a normalised code matching
  `^[A-Z0-9_-]+\.[A-Z]+$` — a symbol of one or more `A–Z`, `0–9`, `-`,
  `_`; exactly one `.`; and an exchange code of one or more `A–Z`. Examples
  that are well-formed: `AAPL.US`, `VOLV-B.ST`, `GSPC.INDX`, `0700.HK`,
  `BTC-USD.CC`, `EURUSD.FOREX`. Examples that are malformed: `AAPL`,
  `BRK.B.US`, `AAPL.`, `.US`, `AAPL.U1`.
- **Known code**: a well-formed code that a read-only `tis-client` lookup
  confirms exists in the `TradingItemStore`. The lookup never changes any
  subscription.
- **Onboardable code**: a well-formed code that is not a known code, but that
  the `TradingItemStore` accepts when asked to onboard it: its Symbols
  contain the code, on an exchange and of an asset type it supports.
- **Request**: ask the `TradingItemStore`, via `tis-client`, to onboard a
  code. The store registers the trading item at once, which makes the code
  known, and loads its price data in the background.
- **Internal list**: the set of EODHD codes stored in the Market Database's
  MySQL table. Each code appears at most once.

## User stories

### Group A — Viewing the internal list

#### Story 1: View the internal list of EODHD codes

> As a **trader**, I want to **see the EODHD codes the Market Database is
> subscribed to**, so that **I know which price data my apps can rely on**.

**Acceptance criteria:**

- [ ] The desktop app shows every EODHD code in the internal list, sorted
      alphabetically, each exactly once.
- [ ] When the internal list is empty, the app shows an empty-state message
      instead of an empty table.
- [ ] The list reflects the persisted internal list: after restarting the
      Market Database and the desktop app, the same codes are shown.
- [ ] Viewing the list reads from the Market Database only and works when
      the `TradingItemStore` is unreachable.

### Group B — Adding EODHD codes

#### Story 2: Submit a CSV file of EODHD codes

> As a **trader**, I want to **submit a CSV file with the EODHD codes I want
> to follow**, so that **I can subscribe to many trading items in one
> action**.

**Acceptance criteria:**

- [ ] The trader can choose a local file in the desktop app and submit it.
- [ ] The file is read as UTF-8 text with one EODHD code per line
      (`\n` or `\r\n` line endings). A leading UTF-8 byte-order mark is
      ignored. Each line has one pair of surrounding double quotes removed
      if present (`"AAPL.US"` → `AAPL.US`) and is then normalised; blank
      lines are ignored; duplicate codes within the file are treated as one.
      Lines with more than one column (e.g. `AAPL.US,Apple`) are not split
      and end up as "Rejected – malformed".
- [ ] A file that is not readable as UTF-8 text, or contains no non-blank
      lines, is rejected with an error message and nothing is changed.
- [ ] A file with more than 1,000 distinct codes (after normalisation and
      de-duplication, counting every distinct non-blank line) is rejected
      before any code is processed, with an error message stating the
      limit; nothing is changed.
- [ ] Each well-formed code in the file that is not in the internal list, and
      that the `TradingItemStore` lookup answers does not exist, is requested
      from the `TradingItemStore`, as for a manual add (Story 3). The app
      does not wait for the `TradingItemStore` to load the price data.
- [ ] Each distinct code in the file ends up in exactly one outcome
      category, shown to the trader in a summary after submission:
  - **Added** — new, known, and successfully subscribed (see Story 4);
  - **Requested** — new, onboardable, and successfully requested and
    subscribed (see Story 4). The summary says that the price data of these
    codes arrives with a later sync;
  - **Already present** — already in the internal list; nothing done;
  - **Rejected – malformed** — not a well-formed code (a header line such
    as `code` lands here);
  - **Rejected – unknown** — well-formed, and the `TradingItemStore`
    refused the request because the code is not in its Symbols;
  - **Rejected – unsupported** — well-formed, and the `TradingItemStore`
    refused the request because it does not support the code's exchange or
    asset type;
  - **Failed** — any `TradingItemStore` or Market Database error while
    looking up, requesting, subscribing or storing the code (including the
    `TradingItemStore` being unreachable or timing out, or the API key not
    being allowed to request trading items; the summary names that last
    cause). A failed code is
    not in the internal list and can be resubmitted.
- [ ] While the file is processed, the desktop app shows a progress bar that
      fills from 0 to 100 % as codes are processed, with the text
      "_n_ of _N_ codes processed". Both are updated at least every
      2 seconds, also while codes are being requested, and the rest of the
      app stays usable. The bar is hidden when processing has ended.
- [ ] If the desktop app is closed while a file is being processed,
      processing stops: codes already "Added" or "Requested" stay added (and
      subscribed in the `TradingItemStore`), and unprocessed codes are not
      added.
      Resubmitting the same file then processes only the remaining codes
      (the others are reported "Already present").
- [ ] The summary shows the count per category and lists the codes in
      every category except "Already present", which shows a count only.
- [ ] Only codes in the **Added** and **Requested** categories are written to
      the internal list;
      rejected and failed codes are not.
- [ ] Submitting a file never deletes or alters any code already in the
      internal list, including codes not present in the file.
- [ ] Submitting the same file twice in a row results, on the second
      submission, in every valid code being reported as "Already present"
      and no change to the internal list or the `TradingItemStore`.
- [ ] After the submission completes, the list (Story 1) shows the added
      codes without a manual refresh.

#### Story 3: Manually add a single EODHD code

> As a **trader**, I want to **type in a single EODHD code and add it**, so
> that **I can follow one more trading item without preparing a file**.

**Acceptance criteria:**

- [ ] The trader can enter a code in the desktop app and submit it.
- [ ] Empty or whitespace-only input is rejected in the desktop app without
      calling the Market Database backend or the `TradingItemStore`.
- [ ] A code that is not well-formed is rejected with an error message
      naming the code, without calling the `TradingItemStore`.
- [ ] A well-formed code that the `TradingItemStore` lookup answers does
      not exist is requested from the `TradingItemStore`, without asking the
      trader to confirm.
- [ ] If the request is accepted (an onboardable code), the code is
      subscribed per Story 4 and appears in the list without a manual
      refresh. The message names the code and says that it was requested and
      that its price data arrives with a later sync. The app does not wait
      for the `TradingItemStore` to load the price data.
- [ ] If the `TradingItemStore` refuses the request because the code is not
      in its Symbols, or its exchange or asset type is not supported, the
      app shows an error message naming the code and which of these reasons
      applies; neither the internal list nor the `TradingItemStore`
      subscription is changed.
- [ ] If the `TradingItemStore` refuses the request because the API key may
      not request trading items, the error message names the code and says
      so; nothing is changed.
- [ ] If the request fails in any other way, the app shows an error message
      naming the code, and the code is not in the internal list. Adding the
      code again completes the add, also when the `TradingItemStore` had
      already onboarded it.
- [ ] From submitting a well-formed code until its result is shown, the app
      shows a busy indicator (a progress bar without a percentage), and the
      rest of the app stays usable.
- [ ] If the lookup fails (the `TradingItemStore` is unreachable, times out
      or returns an error), the app shows an error message naming the code
      and saying it could not be checked; nothing is changed.
- [ ] A known code not yet in the internal list is subscribed per Story 4
      and appears in the list without a manual refresh.
- [ ] Adding a code already in the internal list (after normalisation)
      succeeds as a no-op: an informational message says it is already
      present, and the code appears exactly once in the list.

#### Story 4: Adding a code keeps the internal list and the TradingItemStore consistent

> As a **trader**, I want **every added code to be subscribed in the
> `TradingItemStore` before it counts as added**, so that **a code in the
> internal list is always backed by a `TradingItemStore` subscription**.

**Acceptance criteria:**

- [ ] For each code being added (from a CSV file or manually), the code is
      first subscribed in the `TradingItemStore` via `tis-client`, and only
      if that succeeds is it written to the internal list. A code is never
      in the internal list without having been subscribed.
- [ ] If the `TradingItemStore` is unreachable or returns an error for a
      code, that code is not written to the internal list and is reported
      as failed (CSV: "Failed" category; manual add: error message naming
      the code); other codes in the same CSV submission are unaffected.
- [ ] If the `TradingItemStore` subscription succeeds but writing the code
      to the internal list fails, the code is reported as failed in the
      same way. The code then stays subscribed in the `TradingItemStore`
      only until the trader retries; it is not rolled back.
- [ ] Subscribing a code that the `TradingItemStore` already reports as
      subscribed is treated as success, so retrying a failed add (manually
      or by resubmitting a file) completes it: after a successful retry the
      code is in the internal list exactly once.
- [ ] Resubmitting a code that previously failed is processed as a new code
      (no leftover state blocks it).

### Group C — Deleting EODHD codes

#### Story 5: Delete an EODHD code

> As a **trader**, I want to **delete an EODHD code from the list**, so that
> **the Market Database stops subscribing to and holding data I no longer
> need**.

**Acceptance criteria:**

- [ ] The trader can choose to delete any code shown in the list with the
      delete control on its row, which deletes that code only, whatever is
      selected. The selection is left as it is, except that a deleted code
      is no longer part of it. Deleting selected codes is Story 8.
- [ ] Deleting one code looks and works the same whether the trader uses the
      control on its row or selects only that code and uses "Delete selected"
      (Story 8). Both use Story 8's confirmation (stating one code and listing
      it), progress bar and summary, and the same rules for when the summary
      is removed.
- [ ] The result of a delete, successful or failed, is shown only in that
      summary. No other message or label reports it, e.g. no
      "Deleted AAPL.US" below the list.
- [ ] Because deleting removes price data, nothing is deleted before the
      trader confirms; cancelling leaves everything unchanged.
- [ ] On confirmation, the code is unsubscribed in the `TradingItemStore`
      via `tis-client`; only if that succeeds is the code removed from the
      internal list and all of its locally stored price data deleted.
- [ ] If the `TradingItemStore` is unreachable or returns an error, the
      summary lists the code as failed with that reason, and the internal
      list and the code's price data are left unchanged.
- [ ] Unsubscribing a code that the `TradingItemStore` already reports as
      not subscribed is treated as success, and the local removal goes
      ahead.
- [ ] If the `TradingItemStore` unsubscribe succeeds but removing the code
      or its price data from the Market Database fails, the summary
      lists the code as failed with that reason and the code stays in the
      list (with any price data not yet deleted). The `TradingItemStore` change is not
      rolled back. Deleting the same code again completes the removal.
- [ ] Removing a code from the internal list and deleting its price data
      succeed or fail together: after any delete attempt, the code either
      is still in the list, or is gone from the list with no price data
      left for it.
- [ ] While a sync run is `running` (Story 6), deleting a code is not
      possible: the delete controls are disabled, and a code whose delete was
      already confirmed is listed in the summary as failed because a sync is
      in progress. This prevents the sync from writing price data back for a
      deleted code.
- [ ] After a successful delete, the code no longer appears in the list and
      the Market Database returns no price data for it.
- [ ] Deleting a code that is not in the internal list (e.g. deleted
      concurrently) succeeds as a no-op: the summary lists it as deleted, and no data is
      changed.

#### Story 8: Delete several EODHD codes in one action

> As a **trader**, I want to **select several codes in the list and delete
> them in one action**, so that **I can clean up the list without deleting
> and confirming each code separately**.

**Acceptance criteria:**

Selecting

- [ ] The trader can select and deselect individual codes in the list, and
      select a contiguous range of codes. There is no control or keyboard
      shortcut that selects the whole list at once.
- [ ] The app shows how many codes are selected.
- [ ] When the list refreshes (e.g. after an add), codes that were selected
      and are still in the list stay selected; newly added codes are not
      selected.
- [ ] A "Delete selected" control deletes the selected codes. It is disabled
      when no code is selected, while a sync run is `running` (Story 6), and
      while another delete is in progress. The delete controls on the rows
      are also disabled while a delete is in progress. There is no limit on
      the number of codes; one is enough.

Confirming

- [ ] The app asks the trader to confirm once per action. The confirmation
      states the number of codes, lists every one of them (scrolling if they
      do not fit), and says that their local price data is deleted.
- [ ] Cancelling leaves the internal list, the price data, the
      `TradingItemStore` subscription and the selection unchanged.
- [ ] Exactly the codes listed in the confirmation are deleted, even if the
      list or the selection changes afterwards.

Deleting

- [ ] Each code is deleted independently, under the same rules as in
      Story 5: unsubscribed in the `TradingItemStore` first, then removed
      from the internal list together with its price data. A code that fails
      does not stop the remaining codes, and does not undo codes already
      deleted.
- [ ] No code is deleted while a sync run is `running`. If a sync run is
      `running` when a code is about to be deleted (e.g. cron started it
      after the trader confirmed), that code is reported as failed because a
      sync is in progress, and is left unchanged.
- [ ] While codes are being deleted, the app shows a progress bar that fills
      from 0 to 100 % with the text "_n_ of _N_ codes processed", both
      updated at least every 2 seconds. The rest of the app stays usable.
      The bar is hidden when the deletion has ended.
- [ ] If the app is closed during the deletion, the deletion stops: codes
      already deleted stay deleted, and codes not yet processed are
      unchanged. The code being processed at that moment is left in one of
      the states Story 5 allows, and deleting it again completes it.

Result

- [ ] When the deletion has ended, a summary shows each code in exactly one
      category, with the count per category:
  - **Deleted** — gone from the internal list with its price data,
    including a code that was no longer in the internal list when its turn
    came;
  - **Failed** — not deleted. Each failed code is listed with its reason: a
    `TradingItemStore` error, a Market Database error, or a sync in
    progress.
- [ ] After the deletion, the list no longer shows the deleted codes,
      without a manual refresh. Failed codes are still in the list, and those
      that were selected stay selected, so that the trader can retry them with
      one more action.
- [ ] The summary stays visible until the trader starts a new action. It is
      then removed at once, without waiting for that action to finish, and
      leaves no empty summary behind. These actions remove it:
  - deleting one code (Story 5) or several codes, once confirmed. The new
    deletion shows its own summary when it has ended;
  - submitting a file (Story 2), once its processing starts;
  - adding a code (Story 3), once a well-formed code is submitted, whatever
    the result of the add;
  - starting a sync manually (Story 7), once the run has started.
- [ ] The summary stays visible when no action starts: the trader cancels a
      confirmation or the file selection, a blank or malformed code or an
      invalid file is rejected, or a manual sync is refused.
- [ ] The summary also stays visible when a sync is started by cron, when the
      list or the sync status refreshes, and when the trader selects or
      deselects codes.
- [ ] Removing the summary changes neither the internal list nor the
      selection: failed codes that are still in the list stay selected.

### Group D — TradingItemStore sync

#### Story 6: View the TradingItemStore sync status

> As a **trader**, I want to **see the status of the `TradingItemStore`
> sync**, so that **I know whether the price data my apps read is up to
> date**.

**Acceptance criteria:**

- [ ] The desktop app shows, for the most recent sync run: its state
      (`running`, `succeeded` or `failed`), its start time, its end time
      (when finished), and how it was triggered (`manual` or `cron`).
- [ ] For a `succeeded` or `failed` run, the app shows the run's duration
      next to its end time: the recorded end time minus the recorded start
      time, rounded down to the precision shown:
  - below 0.1 seconds as `< 0.1 s`;
  - from 0.1 seconds and below 1 minute in seconds with one decimal, e.g.
    `0.4 s`;
  - from 1 minute and below 1 hour as `M:SS`, e.g. `2:05`;
  - from 1 hour as `H:MM:SS`, e.g. `1:02:05`.
- [ ] No duration is shown for a run that is `running`, or for a run that
      failed with the error "Interrupted". The end time of an interrupted
      run can be the time the interruption was noticed, long after the run
      stopped.
- [ ] For a failed run, the error message recorded for that run is shown.
- [ ] When no sync has ever run, the app shows "Never synced" instead of
      run details.
- [ ] Times are shown in the trader's local time zone.
- [ ] The status is read from the Market Database only and is shown even
      when the `TradingItemStore` is unreachable.
- [ ] While a run is `running`, the status refreshes automatically (at
      least every 10 seconds) until it finishes, without a manual refresh.
- [ ] While a run is `running`, whether started manually or by cron, the app
      shows a busy indicator (a progress bar without a percentage) and the
      time elapsed since the run started, updated at least every 2 seconds.
      Both are hidden when the app shows the run as finished.

#### Story 7: Trigger a sync manually

> As a **trader**, I want to **start a `TradingItemStore` sync from the
> desktop app**, so that **I can get fresh price data without waiting for
> the cron schedule**.

**Acceptance criteria:**

- [ ] The desktop app has a control to start a sync; using it starts a sync
      run recorded with trigger `manual`, and the status (Story 6) changes
      to `running`.
- [ ] While a sync run is `running` (whether started manually or by cron),
      the control is disabled and a request to start another run is
      rejected; at most one sync run is in progress at a time.
- [ ] The control returns immediately; the trader can keep using the rest
      of the app while the sync runs.

## Out of scope

- Showing the progress of the `TradingItemStore`'s loading of price data for
  a requested code, which continues in the store after the request.
- Showing a percentage or time remaining for a sync run.
- How a sync run transfers price data (diffs, scheduling the cron bot) —
  covered by `store-sync-integration`. This feature depends on that feature
  recording sync-run state, start/end time, trigger and error message.
- Per-code sync details (e.g. latest price date per code) and sync history
  beyond the most recent run.
- Reconciling the internal list with the `TradingItemStore` subscription:
  codes subscribed in the `TradingItemStore` but not in the internal list
  (pre-existing, or left after a failed add that was never retried) are
  not detected, imported or unsubscribed.
- Rolling back a `TradingItemStore` change when the following Market
  Database step fails; recovery is by retrying the same action.
- Multi-column CSV files; only one code per line is supported.
- Exporting the internal list to a CSV file.
- Replacing the internal list from a CSV file (a submission never deletes).
- Selecting the whole list with one control, and deleting codes listed in a
  file.
- A control to cancel a deletion of several codes after it is confirmed.
- Undoing a delete.
- Searching/browsing the `TradingItemStore` catalogue.
- Subscribing by time interval/granularity; the unit of subscription is the
  EODHD code.
- Subscription management by internal trading apps or a CLI; only the
  desktop app manages the internal list.
- Authentication/multi-user access control.
- Any external data source other than the `TradingItemStore`.

## Open questions

None.
