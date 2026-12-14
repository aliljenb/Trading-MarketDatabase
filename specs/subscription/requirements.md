# Requirements: subscription

## Status

- [x] Draft
- [ ] In Review
- [ ] Approved

## Introduction

The Market Database only holds price data for the trading items it is
subscribed to in the `TradingItemStore`. This feature lets a trader manage
that subscription — list, add and remove subscribed trading items — from a
desktop app built in this repository (`frontend/`). All communication with
the `TradingItemStore` goes through the `tis-client` library. Syncing price
data for subscribed items is a separate feature and out of scope here.

## User stories

### Story 1: View subscribed trading items

> As a **trader**, I want to **see which trading items the Market Database is
> subscribed to**, so that **I know which price data my apps can rely on**.

**Acceptance criteria:**

- [ ] The desktop app shows a list of all currently subscribed trading items,
      identified by their ticker/symbol.
- [ ] The list is sorted alphabetically by ticker/symbol.
- [ ] When no trading items are subscribed, the app shows an empty-state
      message instead of an empty list.
- [ ] The list reflects the persisted subscription: after restarting the
      Market Database and the desktop app, the same items are shown.

### Story 2: Subscribe to a trading item

> As a **trader**, I want to **add a trading item to the subscription**, so
> that **the Market Database will hold its price data for my apps**.

**Acceptance criteria:**

- [ ] The trader can enter a ticker/symbol in the desktop app and submit it
      to subscribe.
- [ ] Input is trimmed of surrounding whitespace and normalised to
      uppercase before validation (e.g. ` aapl ` is treated as `AAPL`);
      the normalised ticker/symbol is what is stored and displayed.
- [ ] Before subscribing, the ticker/symbol is validated with a read-only
      `tis-client` lookup that does not change any subscription; an item
      unknown to the `TradingItemStore` is rejected with an error message
      naming the item, and neither the `TradingItemStore` nor the Market
      Database subscription is changed.
- [ ] On success, the item is subscribed in the `TradingItemStore` via
      `tis-client`, persisted in the Market Database, and appears in the list
      without a manual refresh.
- [ ] Subscribing to an already-subscribed item (after normalisation)
      succeeds as a no-op: no error is shown, and the item appears exactly
      once in the list.
- [ ] Empty or whitespace-only input is rejected in the desktop app without
      calling the `TradingItemStore`.

### Story 3: Unsubscribe from a trading item

> As a **trader**, I want to **remove a trading item from the subscription**,
> so that **the Market Database stops holding data I no longer need**.

**Acceptance criteria:**

- [ ] The trader can choose to unsubscribe from any item in the list.
- [ ] Because unsubscribing deletes data, the desktop app asks the trader to
      confirm before proceeding; cancelling leaves everything unchanged.
- [ ] On confirmation, the item is unsubscribed in the `TradingItemStore` via
      `tis-client`, removed from the Market Database's subscription, and all
      of its locally stored price data is deleted.
- [ ] After unsubscribing, the item no longer appears in the list, and the
      Market Database returns no price data for it.
- [ ] Unsubscribing from an item that is not subscribed succeeds as a no-op:
      no error is returned and no data is changed.

### Story 4: Consistency when the TradingItemStore is unavailable

> As a **trader**, I want **subscription changes to either fully succeed or
> fully fail**, so that **the Market Database and the `TradingItemStore`
> never disagree about what is subscribed**.

**Acceptance criteria:**

- [ ] If the `TradingItemStore` cannot be reached or returns an error during
      subscribe or unsubscribe, the desktop app shows an error message and
      the Market Database's subscription and price data are left unchanged.
- [ ] A failed unsubscribe never deletes local price data.
- [ ] Viewing the subscribed list (Story 1) works from the Market Database
      alone and does not require the `TradingItemStore` to be reachable.

## Out of scope

- Syncing price data for subscribed items (manual or cron bot) — separate
  feature.
- Subscribing by time interval/granularity; the unit of subscription is the
  trading item only.
- Subscribing to the whole `TradingItemStore` without item selection.
- Searching/browsing the `TradingItemStore` catalogue for items.
- Bulk subscribe/unsubscribe of multiple items in one action.
- Subscription management by internal trading apps or a CLI; only the desktop
  app manages the subscription.
- Authentication/multi-user access control.
- Any external data source other than the `TradingItemStore`.

## Open questions

None.
