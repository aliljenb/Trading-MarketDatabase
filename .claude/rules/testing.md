# Testing

- Use Playwright for UI/end-to-end tests whenever the behavior under test involves the browser or user-facing web UI.
- Prefer Playwright over alternative browser automation tools.
- UI acceptance criteria should be covered by Playwright tests where technically applicable, unless specifically requested to skip them.
- The PySide6 desktop UI (`src/<python_module>/api/desktop/`) is not a browser UI, so Playwright does not apply. Test its views and presenters with `pytest-qt`, and cover its UI acceptance criteria there instead.
- Do not introduce another browser- or UI-testing framework without approval.
- Do not use Claude in Chrome or any other agent-driven browser automation for UI testing.
- Integration tests that need a MySQL server are marked `@pytest.mark.integration` and read their connection URL from `MARKET_DB_TEST_MYSQL_URL`.
