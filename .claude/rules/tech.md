# Tech Stack

> The agent will not introduce packages or tools not listed here without asking first.

## Language

- **Python 3.12+**

## Package management

- **pip** + `requirements.txt`
  _(swap to uv or poetry if preferred — update this doc if you do)_

## Testing

- **pytest** — unit and integration tests
- **pytest-cov** — coverage reporting
- **pytest-qt** — tests for the PySide6 desktop UI (views and presenters)

## Database

- **MySQL 8.0.19+** (InnoDB) — holds the internal list and, through the
  `tis-client` MySQL sink, the local price data

## Code quality

- **ruff** — linting and formatting
- **mypy** — static type checking

## Runtime dependencies

| Package | Purpose |
|---------|---------|
| `tis-client[http,mysql]` (≥ 0.18.0, < 0.19) | `TradingItemStore` HTTP client, sync engine and MySQL sink; brings in `httpx`, `PyMySQL` and `pydantic` |
| `PySide6` | Native desktop UI (`src/market_database/api/desktop/`) |

## Decision log

| Date | Decision | Alternatives considered | Rationale |
|------|----------|------------------------|-----------|
| 2026-12-15 | PySide6 native desktop app for subscription management | FastAPI + React in the browser; the same wrapped in Tauri or Electron | Single Python process with no HTTP API or JS toolchain to maintain; the UI calls use cases directly (`specs/subscription/design.md`) |
| 2026-12-15 | MySQL via PyMySQL, no ORM | SQLAlchemy | PyMySQL already comes with `tis-client[mysql]`; this feature owns a single table |
| 2026-12-15 | `pytest-qt` for UI tests | Playwright | The UI is Qt, not a browser, so Playwright cannot drive it |
| 2026-12-17 | Pin `tis-client` to `≥ 0.18.0, < 0.19`; installed from its private Git tag `v0.18.0` | Unpinned; a PyPI index (not published) | The sync driver and the sink schema version 4 query depend on 0.18 behaviour (`specs/store-sync-integration/design.md`). It is not on PyPI, so `requirements.txt` uses the `git+ssh` tag form, as `Trading-Analytics` does |
