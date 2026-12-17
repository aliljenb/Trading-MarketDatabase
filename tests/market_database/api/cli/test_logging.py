import logging
from collections.abc import Iterator

import pytest

from market_database.api.cli.sync import configure_logging


@pytest.fixture(autouse=True)
def reset_loggers() -> Iterator[None]:
    yield
    for name in ("market_database", "market_database.sync", "tis_client"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True


def test_sync_lines_reach_stderr_with_the_message_only(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    logging.getLogger("market_database.sync").info("Sync Run succeeded")
    assert capsys.readouterr().err == "Sync Run succeeded\n"


def test_tis_client_records_reach_no_stderr_handler(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    logging.getLogger("tis_client").warning("library noise")
    logging.getLogger("tis_client.sync").error("sync failed: key sk-123")
    assert capsys.readouterr().err == ""


def test_calling_it_twice_does_not_duplicate_lines(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    configure_logging()
    logging.getLogger("market_database.sync").info("once")
    assert capsys.readouterr().err == "once\n"
    assert len(logging.getLogger("market_database.sync").handlers) == 1
    assert len(logging.getLogger("tis_client").handlers) == 1


def test_sync_lines_do_not_propagate_to_the_root_logger(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    configure_logging()
    with caplog.at_level(logging.INFO):
        logging.getLogger("market_database.sync").info("quiet")
    assert caplog.records == []


def test_other_lines_of_this_package_stay_off_stderr(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    configure_logging()
    logging.getLogger("market_database.application.sync_run.commands").error("detail")
    assert capsys.readouterr().err == ""
    assert caplog.records == []  # it did not reach the root logger either
