import logging
import threading
import time

import pytest
from tis_client.client import AuthError, StoreApiError, TransientError
from tis_client.sinks import SinkLocked

from market_database.domain.sync_run.exceptions import SyncInProgress
from market_database.domain.sync_run.sync_outcome import OutcomeKind
from tests.market_database.infrastructure.tis.sync_world import API_KEY, Hooks, World


def test_eight_transient_failures_give_up_after_no_more_than_eight_attempts() -> None:
    world = World()
    world.store.fail_next(TransientError("down"), times=100, method="create_snapshot")
    result = world.run()
    assert result.outcome.kind is OutcomeKind.FAILED
    assert result.outcome.error == "Gave up after 8 failed attempts: TradingItemStore unreachable"
    assert len(world.calls("create_snapshot")) <= 8
    assert world.stored_items() == set()


def test_an_authentication_error_ends_the_run_with_a_readable_message() -> None:
    world = World()
    world.store.fail_next(AuthError("401"), times=100, method="create_snapshot")
    result = world.run()
    assert result.outcome.kind is OutcomeKind.FAILED
    assert result.outcome.error == "TradingItemStore authentication failed"
    assert len(world.calls("create_snapshot")) == 1


def test_a_cancelled_run_is_interrupted() -> None:
    world = World()
    cancel = threading.Event()

    def stop() -> None:
        cancel.set()
        time.sleep(0.7)  # the engine polls the signal every 0.2 s

    result = world.run(cancel, Hooks(on_started=stop))
    assert result.outcome.kind is OutcomeKind.INTERRUPTED


def test_the_lock_is_held_from_started_to_finished_and_free_afterwards() -> None:
    world = World()
    attempts: list[str] = []

    def try_to_take_the_lock(label: str) -> None:
        try:
            with world.sink.acquire_lock("intruder"):
                attempts.append(f"{label}: taken")
        except SinkLocked:
            attempts.append(f"{label}: locked")

    result = world.run(
        hooks=Hooks(
            on_started=lambda: try_to_take_the_lock("started"),
            on_finished=lambda: try_to_take_the_lock("finished"),
        )
    )
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert attempts == ["started: locked", "finished: locked"]
    with world.sink.acquire_lock("after"):
        pass


def test_a_held_lock_is_sync_in_progress_and_the_listener_is_never_called() -> None:
    world = World()
    with world.sink.acquire_lock("another-sync"):
        result = world.run()
    assert isinstance(result.error, SyncInProgress)
    assert result.started == 0
    assert result.outcomes == []


def test_a_failing_started_raises_its_error_and_syncs_no_data() -> None:
    world = World()

    def refuse() -> None:
        raise RuntimeError("could not write the record")

    result = world.run(hooks=Hooks(on_started=refuse))
    assert isinstance(result.error, RuntimeError)
    assert result.outcomes == []
    assert world.stored_items() == set()
    assert world.sink.get_cursor() is None
    with world.sink.acquire_lock("after"):
        pass


@pytest.mark.parametrize("error_type", [TransientError, AuthError])
def test_the_api_key_is_in_no_outcome_error_or_log_record(
    error_type: type[StoreApiError], caplog: pytest.LogCaptureFixture
) -> None:
    world = World()
    world.store.fail_next(error_type(f"request with {API_KEY} failed"), times=100)
    with caplog.at_level(logging.DEBUG):
        result = world.run()
    assert API_KEY not in repr(result)
    mine = [r for r in caplog.records if r.name.startswith("market_database")]
    assert all(API_KEY not in r.getMessage() for r in mine)


def test_a_failing_finished_raises_its_error_after_the_run() -> None:
    world = World()

    def refuse() -> None:
        raise RuntimeError("could not save the result")

    result = world.run(hooks=Hooks(on_finished=refuse))
    assert isinstance(result.error, RuntimeError)
    with world.sink.acquire_lock("after"):
        pass
