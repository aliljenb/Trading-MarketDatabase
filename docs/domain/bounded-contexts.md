# Bounded Contexts

| Context | Owner (spec) | Responsibility | Key terms |
|---------|--------------|----------------|-----------|
| Subscription Management | `specs/subscription/` | Maintains the internal list of Subscribed Trading Items and keeps the `TradingItemStore` Subscription in step with it: add, import, delete. | Subscribed Trading Item, EODHD code, Trading Items file, Import Job |
| Store Sync | `specs/store-sync-integration/` | Runs Sync Runs that copy price data for the Subscription from the `TradingItemStore` into the local sink, and records their status. | Sync Run, Sync status, Price data |
| TradingItemStore (external) | separate project | The source of truth for Trading Items, price data and Subscriptions. | Trading Item, Trading Item ID, Subscription |

## Relationships

```
Subscription Management ──(ACL: TisTradingItemStoreGateway via tis-client)──▶ TradingItemStore
Subscription Management ──(ports: SyncStatusReader, SyncTrigger, SyncExclusion)──▶ Store Sync
Store Sync ──(conformist: tis-client SyncEngine + MySqlSink)──▶ TradingItemStore
```

- **Subscription Management → TradingItemStore:** customer/supplier
  through an anti-corruption layer. `tis-client` types and exceptions stay
  inside `infrastructure/tis/`, and the domain sees only `EodhdCode`,
  `TradingItemId` and `TradingItemStoreError`.
- **Subscription Management → Store Sync:** Subscription Management only
  reads the latest Sync Run, starts a manual one, and excludes deletes
  while a run holds the shared sink lock. Membership changes reach Store
  Sync through the `TradingItemStore` change feed, not directly.
- **Shared resource:** both contexts use the same MySQL database and
  `tis-client` sink (same URL and table prefix). Price data is written by
  Store Sync and purged by Subscription Management on delete.
