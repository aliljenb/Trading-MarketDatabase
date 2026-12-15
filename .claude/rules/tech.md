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
| PyQt6   | Desktop GUI toolkit |=======
| `tis-client[http,mysql]` (≥ 0.18.0) | `TradingItemStore` HTTP client, sync engine and MySQL sink; brings in `httpx`, `PyMySQL` and `pydantic` |
| `PySide6` | Native desktop UI (`src/market_database/api/desktop/`) |

## Decision log

| Date | Decision | Alternatives considered | Rationale |
|------|----------|------------------------|-----------|
| 2026-12-15 | PySide6 native desktop app for subscription management | FastAPI + React in the browser; the same wrapped in Tauri or Electron | Single Python process with no HTTP API or JS toolchain to maintain; the UI calls use cases directly (`specs/subscription/design.md`) |
| 2026-12-15 | MySQL via PyMySQL, no ORM | SQLAlchemy | PyMySQL already comes with `tis-client[mysql]`; this feature owns a single table |
| 2026-12-15 | `pytest-qt` for UI tests | Playwright | The UI is Qt, not a browser, so Playwright cannot drive it |
