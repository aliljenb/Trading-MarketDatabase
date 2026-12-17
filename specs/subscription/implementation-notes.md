# Implementation notes: subscription

Approved deviations from `design.md` / `tasks.md`.

## S1: `tis-client` is installed from Git, not from an index

`tasks.md` S1 says `tis-client[http,mysql]>=0.18,<0.19`. `tis-client` is not
published to PyPI, so that line cannot be resolved by `pip`. `requirements.txt`
instead pins the private repository's tag, the same form `Trading-Analytics`
uses: `tis-client[http,mysql] @ git+ssh://git@github.com/aliljenb/Trading-TIS-Client.git@v0.18.0`.
This is an exact pin, which satisfies the `>=0.18,<0.19` intent.
Approved by the user on 2026-12-17.

## S2: mypy also checks `tests`, and `pymysql` has no stubs

- `[tool.mypy] packages` is `["market_database", "tests"]` (the spec says only
  `market_database`). F1t relies on mypy to check that each fake satisfies its
  protocol, which only works if mypy sees `tests/`.
- `pymysql` ships no type stubs. Adding `types-PyMySQL` would be a new
  dependency that `tech.md` doesn't list, so `pyproject.toml` has a mypy
  override with `ignore_missing_imports = true` for `pymysql`.

## A11: `application/errors.py` (new task)

`domain-driven-design.md` says `api/` depends on `application/` and never on
`domain/` directly. The presenters must catch `SyncInProgress`,
`TradingItemStoreError`, `PersistenceError`, `MalformedEodhdCode` and the other
domain errors, and no task provided a way to do that. Task A11 adds
`application/errors.py`, which only re-exports those exception classes.

## A3/A4: `SubscribeCodes.execute_detailed`

`AddTradingItem` has to raise `TradingItemStoreError` or `PersistenceError`
depending on why a code failed, but `SubscribeCodes.execute` returns only an
`ImportSummary`. `SubscribeCodes` therefore also has `execute_detailed`, which
returns the summary plus the cause of each `FAILED` code; `execute` returns its
`.summary`. Behaviour is otherwise as in design § Commands. If the presence
check itself raises `PersistenceError`, every code in the chunk is `FAILED`
(the design is silent on this).

## A5: `ImportJob` depends on a protocol, not on `SubscribeCodes`

`ImportTradingItemsFile` (A6, in `commands.py`) builds an `ImportJob`, and
`ImportJob` needs `SubscribeCodes` (also in `commands.py`). To avoid a circular
import, `import_job.py` declares a small `ChunkSubscriber` protocol
(`execute(codes) -> ImportSummary`) that `SubscribeCodes` satisfies. An
unexpected exception in one chunk marks that chunk's codes `FAILED` and the job
carries on.

## D4: `SubscribedTradingItem.added_at`

The task says `at` must be tz-aware UTC. The entity rejects a naive datetime
and converts any other offset to UTC, instead of rejecting it.

## S2: ruff skips `specs/` and `docs/`

`ruff format .` also formats the Python code blocks inside Markdown files, which
rewrote an approved spec (`specs/local-market-data/design.md`). `[tool.ruff]` now has
`extend-exclude = ["specs", "docs"]`, so the project's `ruff check . && ruff format .`
leaves the specs alone. The accidental edit was reverted.

## Amendment 2026-12-17 (requesting codes): small deviations

These follow `design.md` § Subscribing a chunk. None changes behaviour.

- **A13/A16: `Generator`, not `Iterator`.** `SubscribeCodes.execute` is annotated
  `Generator[SubscribeResult, None, None]`, so `ImportJob` can `close()` it when a cancel
  stops a chunk between two requests. This replaces `execute_detailed` (A3/A4 above).
- **A16: `StepResult` protocol.** `SubscribeResult` lives in `commands.py`, which imports
  `ImportJob`, so `import_job.py` describes the result with a small read-only protocol
  (`summary`, `causes`), as it does for `ChunkSubscriber` (A5 above).
- **A13: codes with no answer.** A code that is neither resolved nor unknown still fails with
  "the store gave no answer for the code". Only codes the store reports as unknown are
  requested.
- **D17: `test_dto.py`.** The new outcomes broke the five-key expectation in
  `test_dto.py`, which A12t covers. It was updated in D17 so the suite stayed green.
- **E3 was ticked before it had run.** `MARKET_DB_TEST_MYSQL_URL` was not set during the
  implementation. All integration tests, including E3, passed against MySQL 8.0.21 on
  2026-12-17, after the review.

## Window layout (2026-12-17)

Requested directly by the user and not in `design.md`: the window starts at 1350 × 750, the list
and the side panels are split by a draggable divider (300 and 1050 wide at first), and the
import's outcome table takes the spare height. `WindowLayout`
(`api/desktop/window_layout.py`) has one responsibility: it remembers the window's size and
panel widths between app starts, in the user's preferences through `QSettings` (part of
PySide6). Tests pass their own preferences file.
