# Glossary

Ubiquitous language shared between product, specs and code. Entity,
value-object and aggregate names in `specs/*/design.md` and in code must
use these terms. Updated during `/spec-design`.

| Term | Meaning |
|------|---------|
| TradingItemStore | The central, external service that is the single source of truth for Trading Items and their price data. The Market Database reaches it only through `tis-client`. |
| tis-client | The Python library that holds the `TradingItemStore` wire contract, its HTTP client, the sync engine and the MySQL sink. |
| Trading Item | An instrument (stock, ETF, index, …) held by the `TradingItemStore`. |
| Trading Item ID | The opaque, immutable `TradingItemStore` identifier of a Trading Item (`itm_<ULID>`). Value object `TradingItemId`. |
| EODHD code | A Trading Item's market code in the form `<SYMBOL>.<EXCHANGE>`, e.g. `AAPL.US` or `VOLV-B.ST`. It is how a trader names a Trading Item. Value object `EodhdCode`. |
| Normalise | Trim surrounding whitespace and convert to uppercase. Every EODHD code is normalised before it is validated, stored or displayed. |
| Well-formed code | A normalised EODHD code matching `^[A-Z0-9_-]+\.[A-Z]+$`. |
| Known code | A well-formed code that the `TradingItemStore` resolves to a Trading Item ID. |
| Symbols | The `TradingItemStore`'s saved lists of the codes its external data provider offers. A code in Symbols is not necessarily onboarded. |
| Onboard | Make a code a Trading Item in the `TradingItemStore`, which then loads its price data in a Backfill. |
| Onboardable code | A well-formed code that is not a known code, but that the `TradingItemStore` accepts when asked to onboard it. |
| Request | Ask the `TradingItemStore` to onboard a code. The Market Database's request also adds the code to the Subscription. |
| Backfill | The `TradingItemStore`'s background loading of a newly onboarded Trading Item's price data. |
| Subscription | The Market Database's named membership list in the `TradingItemStore`. It decides which Trading Items' price data the sync downloads. |
| Subscribed Trading Item | One EODHD code in the internal list together with its Trading Item ID. A code is never stored here without having been added to the Subscription first. Entity and aggregate root `SubscribedTradingItem`. |
| Internal list | The set of all Subscribed Trading Items, stored in the Market Database's MySQL table `subscribed_trading_items`. |
| Trading Items file | A trader-submitted file with one EODHD code per line (at most 1,000 distinct codes). Value object `TradingItemsFile`. |
| Import Job | The background processing of one Trading Items file, in chunks, with progress and cancellation. |
| Import outcome | The result for one submitted code: Added, Requested, Already present, Rejected – malformed, Rejected – unknown, Rejected – unsupported, or Failed. |
| Import summary | The import outcome of every code in one submission. |
| Deletion Job | The background deletion of the one or more codes of one delete action, one code at a time, with progress and cancellation. |
| Deletion summary | The result for every code of one Deletion Job: deleted, or failed with a reason. |
| Price data | The bars and corporate actions of a Trading Item, held locally in the `tis-client` MySQL sink. |
| Sync Run | One run of the sync that brings local price data up to date with the `TradingItemStore`. It is triggered manually or by cron, and has a state of running, succeeded or failed. Owned by `store-sync-integration`. |
| Sync status | The latest Sync Run as shown to the trader. Value object `SyncRunSnapshot`. |
| Sync lock | The single lock (the `tis-client` sink lock) that only one Sync Run, or one `subscription` delete, can hold at a time. |
| In sync | The local copy has applied every `TradingItemStore` change up to the store's head when the run checked it. |
| Verification | The end of every Sync Run: a checksum comparison of the last 3 calendar months of every subscribed Trading Item with the `TradingItemStore`, repairing months that differ. Result: value object `VerificationResult`. |
| Unrepaired drift | A month or corporate-action set that still differs from the `TradingItemStore` after its repair. It makes the Sync Run fail. Value object `UnrepairedDrift`. |
| Rebuild | Replacing the whole local copy from a fresh snapshot within a Sync Run, when verification finds too much drift (`tis-client`'s `RESYNC_REQUIRED`). |
| Abandoned run | A Sync Run recorded as running while no process holds the sync lock. It is recorded as failed with the error "Interrupted". |
| Daily bar | One trading day's open, high, low, close (exact decimals) and volume for a Trading Item, flagged when provisional. Value object `DailyBar`. |
| Provisional bar | The current session's daily bar, which the `TradingItemStore` hasn't finalised yet. Its values can still change. The price data reader returns it flagged (`provisional=True`). |
| Corporate action | A split or a dividend of a Trading Item, dated by its ex-date. Value objects `Split` (ratio from → to) and `Dividend` (amount and currency); together `CorporateAction`. |
| Adjustment mode | How bars are adjusted for corporate actions: `split` (splits only) or `total_return` (splits and dividends). Value object `AdjustmentMode`. |
| Adjustment basis | The date of the latest daily bar held locally for a Trading Item when a read was made. Adjusted prices are adjusted as of this date. A Sync Run that adds a bar or corporate action can change them. |
| Price history | All daily bars and corporate actions held for one Trading Item, read from one data state. The input to adjustment. Value object `PriceHistory`. |
| Price data reader | The read-only Python library through which the trader's other apps read price data (`market_database.api.reader`). Owned by `local-market-data`. |
