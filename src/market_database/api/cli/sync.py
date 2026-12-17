"""Entry point of the scheduled sync: `python -m market_database.api.cli.sync`."""

import logging
import sys
import threading

from market_database.api.cli.composition import build_run_sync_run
from market_database.application.errors import SyncInProgress
from market_database.application.sync_run.enums import SyncRunState, SyncRunTrigger
from market_database.infrastructure.settings import MissingSetting, Settings
from market_database.infrastructure.tis.sync_failure_messages import redact

logger = logging.getLogger("market_database.sync")

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_SKIPPED = 2


def configure_logging() -> None:
    """Send this command's own lines to stderr, and keep every other log line off it."""
    own = logging.getLogger("market_database.sync")
    own.handlers.clear()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    own.addHandler(handler)
    own.setLevel(logging.INFO)
    own.propagate = False

    for name in ("market_database", "tis_client"):
        silenced = logging.getLogger(name)
        silenced.handlers.clear()
        silenced.addHandler(logging.NullHandler())
        silenced.propagate = False


def main() -> int:
    """Run one Sync Run. Exit 0 on success, 1 on failure, 2 if another sync holds the lock."""
    configure_logging()
    try:
        settings = Settings.from_env()
    except MissingSetting as error:
        logger.error("Sync Run failed: %s", error)
        return EXIT_FAILED
    try:
        run_sync_run = build_run_sync_run(settings)
        snapshot = run_sync_run.execute(
            SyncRunTrigger.CRON,
            threading.Event(),
            on_started=lambda: logger.info("Sync Run started (trigger=cron)"),
        )
    except SyncInProgress:
        logger.info("Sync Run skipped: another sync holds the lock")
        return EXIT_SKIPPED
    except Exception as error:  # noqa: BLE001 - the type is logged; the text may hold secrets
        logger.error("Sync Run failed: unexpected error (%s)", type(error).__name__)
        return EXIT_FAILED
    if snapshot.state is SyncRunState.SUCCEEDED:
        logger.info("Sync Run succeeded")
        return EXIT_OK
    logger.error("Sync Run failed: %s", redact(snapshot.error or "unknown", settings.tis_api_key))
    return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
