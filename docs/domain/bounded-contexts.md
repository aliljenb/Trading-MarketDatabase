# Bounded Contexts

| Context | Owner (spec) | Responsibility | Key terms |
|---------|--------------|----------------|-----------|
| Subscription Management | `specs/subscription/` | Maintains the internal list of Subscribed Trading Items and keeps the `TradingItemStore` Subscription in step with it: add, request, import, delete. | Subscribed Trading Item, EODHD code, Trading Items file, Import Job, Deletion Job |
| Store Sync | `specs/store-sync-integration/` | Runs Sync Runs that copy price data for the Subscription from the `TradingItemStore` into the local sink, verify and repair recent data, and record their status. | Sync Run, Sync status, Sync lock, Verification, Unrepaired drift, Rebuild, Price data |
| Price Data Access | `specs/local-market-data/` | Serves the local price data to the trader's other Python apps through the read-only price data reader. Reads, never writes. | Price data reader, Daily bar, Corporate action, Adjustment mode, Adjustment basis, Price history |
| TradingItemStore (external) | separate project | The source of truth for Trading Items, price data and Subscriptions. | Trading Item, Trading Item ID, Subscription |

## Relationships

```
Subscription Management ──(ACL: TisTradingItemStoreGateway via tis-client)──▶ TradingItemStore
Subscription Management ──(ports: SyncStatusReader, SyncTrigger, SyncExclusion)──▶ Store Sync
Store Sync ──(conformist: tis-client SyncEngine + MySqlSink)──▶ TradingItemStore
Price Data Access ──(reuses SubscribedTradingItemRepository, read-only)──▶ Subscription Management
Price Data Access ──(port: SyncStatusReader.latest_succeeded)──▶ Store Sync
Price Data Access ──(conformist: tis-client ReplicaReads + adjust())──▶ local sink written by Store Sync
```

- **Subscription Management → TradingItemStore:** customer/supplier
  through an anti-corruption layer. `tis-client` types and exceptions stay
  inside `infrastructure/tis/`, and the domain sees only `EodhdCode`,
  `TradingItemId` and its own exceptions, such as `TradingItemStoreError`.
  It also requests codes that aren't onboarded yet. The store owns the
  onboarding and the Backfill that follow.
- **Subscription Management → Store Sync:** Subscription Management only
  reads the latest Sync Run, starts a manual one, and excludes deletes
  while a run holds the shared sink lock. Membership changes reach Store
  Sync through the `TradingItemStore` change feed, not directly.
- **Shared resource:** both contexts use the same MySQL database and
  `tis-client` sink (same URL and table prefix). Price data is written by
  Store Sync and purged by Subscription Management on delete.
- **Price Data Access → Subscription Management:** reads the internal
  list through `SubscribedTradingItemRepository` (`list_all`, `get`) and
  reuses `EodhdCode`, `TradingItemId` and `SubscribedTradingItem`. It
  never writes.
- **Price Data Access → Store Sync:** reads only the latest succeeded
  Sync Run, through `SyncStatusReader.latest_succeeded()`.
- **Price Data Access → sink:** conformist to `tis-client`'s read API
  (`ReplicaReads`, `adjust()`), with the sink opened `auto_migrate=False`
  so it never creates tables. One exception is a `MAX(date)` query on the
  sink's bars table, isolated in `SinkLatestBarDates`
  (`specs/local-market-data/design.md`).
- **Store Sync → Subscription Management:** implements its sync ports
  (`SyncStatusReader` including `latest_succeeded()`, `SyncTrigger`) and
  reads the internal list only to name EODHD codes in error messages.
  One Sync Run is one `tis-client` `SyncEngine.run_forever()` call,
  stopped after verification (`specs/store-sync-integration/design.md`).
