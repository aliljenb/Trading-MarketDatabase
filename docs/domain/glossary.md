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
| Subscription | The Market Database's named membership list in the `TradingItemStore`. It decides which Trading Items' price data the sync downloads. |
| Subscribed Trading Item | One EODHD code in the internal list together with its Trading Item ID. A code is never stored here without having been added to the Subscription first. Entity and aggregate root `SubscribedTradingItem`. |
| Internal list | The set of all Subscribed Trading Items, stored in the Market Database's MySQL table `subscribed_trading_items`. |
| Trading Items file | A trader-submitted file with one EODHD code per line (at most 2,000 distinct codes). Value object `TradingItemsFile`. |
| Import Job | The background processing of one Trading Items file, in chunks, with progress and cancellation. |
| Import outcome | The result for one submitted code: Added, Already present, Rejected – malformed, Rejected – unknown, or Failed. |
| Import summary | The import outcome of every code in one submission. |
| Price data | The bars and corporate actions of a Trading Item, held locally in the `tis-client` MySQL sink. |
| Sync Run | One run of the sync that brings local price data up to date with the `TradingItemStore`. It is triggered manually or by cron, and has a state of running, succeeded or failed. Owned by `store-sync-integration`. |
| Sync status | The latest Sync Run as shown to the trader. Value object `SyncRunSnapshot`. |
