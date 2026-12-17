import logging
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from market_database.api.cli import sync
from market_database.application.sync_run.commands import RunSyncRun
from market_database.domain.subscribed_trading_item.exceptions import PersistenceError
from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.store_synchronizer import CancelSignal
from market_database.domain.sync_run.value_objects import (
    SyncRunSnapshot,
    SyncRunState,
    SyncRunTrigger,
)
from market_database.infrastructure.settings import Settings
from tests.market_database.fakes import (
    InMemoryStoreSynchronizer,
    InMemorySubscribedTradingItemRepository,
    InMemorySyncRunRepository,
)

API_KEY = "sk-very-secret"
SETTINGS = Settings(
    mysql_url=f"mysql+pymysql://user:{API_KEY}@h/db",
    tis_base_url="https://tis.example",
    tis_api_key=API_KEY,
    tis_subscription="market-database",
)
NOW = datetime(2026, 12, 17, tzinfo=UTC)


def snapshot(state: SyncRunState, error: str | None = None) -> SyncRunSnapshot:
    return SyncRunSnapshot(
        state=state,
        trigger=SyncRunTrigger.CRON,
        started_at=NOW,
        finished_at=NOW,
        error=error,
    )


class FakeRunSyncRun:
    def __init__(self, result: SyncRunSnapshot | Exception, *, started: bool = True) -> None:
        self.result = result
        self.started = started
        self.triggers: list[SyncRunTrigger] = []
        self.cancels: list[CancelSignal] = []

    def execute(
        self,
        trigger: SyncRunTrigger,
        cancel: CancelSignal,
        on_started: Callable[[], None] | None = None,
    ) -> SyncRunSnapshot:
        self.triggers.append(trigger)
        self.cancels.append(cancel)
        if self.started and on_started is not None:
            on_started()
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture(autouse=True)
def reset_loggers() -> Iterator[None]:
    yield
    for name in ("market_database", "market_database.sync", "tis_client"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True


class Env:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.built: list[Settings] = []
        self._monkeypatch = monkeypatch
        monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls, environ=None: SETTINGS))

    def use(self, fake: FakeRunSyncRun) -> FakeRunSyncRun:
        def build(settings: Settings) -> Any:
            self.built.append(settings)
            return fake

        self._monkeypatch.setattr(sync, "build_run_sync_run", build)
        return fake


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Env:
    return Env(monkeypatch)


def lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.splitlines()


def test_a_succeeded_run_exits_0_with_exactly_two_lines(
    env: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = env.use(FakeRunSyncRun(snapshot(SyncRunState.SUCCEEDED)))
    assert sync.main() == 0
    assert lines(capsys) == ["Sync Run started (trigger=cron)", "Sync Run succeeded"]
    assert fake.triggers == [SyncRunTrigger.CRON]
    assert isinstance(fake.cancels[0], threading.Event) and not fake.cancels[0].is_set()


def test_a_failed_run_exits_1_and_says_why(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.use(FakeRunSyncRun(snapshot(SyncRunState.FAILED, "TradingItemStore unreachable")))
    assert sync.main() == 1
    assert lines(capsys) == [
        "Sync Run started (trigger=cron)",
        "Sync Run failed: TradingItemStore unreachable",
    ]


def test_a_held_lock_exits_2_with_one_line(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.use(FakeRunSyncRun(SyncInProgress(), started=False))
    assert sync.main() == 2
    assert lines(capsys) == ["Sync Run skipped: another sync holds the lock"]


def test_a_missing_setting_is_named_and_nothing_is_composed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TIS_API_KEY", raising=False)
    for name in ("MARKET_DB_MYSQL_URL", "TIS_BASE_URL", "TIS_SUBSCRIPTION"):
        monkeypatch.setenv(name, "x")
    monkeypatch.delenv("TIS_API_KEY", raising=False)
    composed: list[Settings] = []
    monkeypatch.setattr(sync, "build_run_sync_run", lambda s: composed.append(s))
    assert sync.main() == 1
    assert composed == []
    assert lines(capsys) == ["Sync Run failed: Missing required setting: TIS_API_KEY"]


def test_an_unexpected_error_logs_its_type_only_and_exits_1(
    env: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    env.use(FakeRunSyncRun(RuntimeError(f"connection to {API_KEY} refused")))
    assert sync.main() == 1
    output = lines(capsys)
    assert output == [
        "Sync Run started (trigger=cron)",
        "Sync Run failed: unexpected error (RuntimeError)",
    ]
    assert API_KEY not in "".join(output)


def test_an_error_while_composing_logs_its_type_only_and_exits_1(
    monkeypatch: pytest.MonkeyPatch, env: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    def explode(settings: Settings) -> Any:
        raise OSError(f"cannot reach {settings.mysql_url}")

    monkeypatch.setattr(sync, "build_run_sync_run", explode)
    assert sync.main() == 1
    output = lines(capsys)
    assert output == ["Sync Run failed: unexpected error (OSError)"]
    assert API_KEY not in "".join(output)


def test_the_api_key_is_redacted_even_in_a_recorded_error(
    env: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    env.use(FakeRunSyncRun(snapshot(SyncRunState.FAILED, f"oops {API_KEY}")))
    assert sync.main() == 1
    output = lines(capsys)
    assert API_KEY not in "".join(output)
    assert output[-1] == "Sync Run failed: oops ***"


def test_library_logs_do_not_reach_stderr(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    class Noisy(FakeRunSyncRun):
        def execute(
            self, trigger: SyncRunTrigger, cancel: CancelSignal, on_started: Any = None
        ) -> SyncRunSnapshot:
            logging.getLogger("tis_client.sync").error("sync failed with %s", API_KEY)
            return super().execute(trigger, cancel, on_started)

    env.use(Noisy(snapshot(SyncRunState.SUCCEEDED)))
    sync.main()
    output = lines(capsys)
    assert API_KEY not in "".join(output)
    assert len(output) == 2


@pytest.mark.parametrize("error", [None, RuntimeError(f"boom {API_KEY}")])
def test_a_result_that_cannot_be_saved_exits_1_with_two_lines_and_no_key(
    env: Env,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception | None,
) -> None:
    repository = InMemorySyncRunRepository()
    repository.fail_next(PersistenceError(OSError("gone")), "save")
    use_case = RunSyncRun(
        InMemoryStoreSynchronizer(error_after_started=error),
        repository,
        InMemorySubscribedTradingItemRepository(),
    )
    monkeypatch.setattr(sync, "build_run_sync_run", lambda settings: use_case)
    assert sync.main() == 1
    name = type(error or PersistenceError(OSError())).__name__
    assert lines(capsys) == [
        "Sync Run started (trigger=cron)",
        f"Sync Run failed: unexpected error ({name})",
    ]
