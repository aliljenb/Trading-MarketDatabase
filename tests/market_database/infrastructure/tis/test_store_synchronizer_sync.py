import threading
import time
from datetime import date, timedelta
from pathlib import Path

from market_database.domain.sync_run.sync_outcome import OutcomeKind
from tests.market_database.infrastructure.tis.sync_world import Hooks, World
from tests.market_database.store_fixtures import (
    SUBSCRIPTION,
    bar_event,
    bar_on,
    item_id,
    membership_event,
)

FORWARD_STOP_SECONDS = 0.7


def test_the_first_run_bootstraps_and_completes() -> None:
    world = World()
    result = world.run()
    assert result.error is None
    assert result.started == 1
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert world.stored_items() == {item_id(1), item_id(2)}
    assert world.stored_bars() == {item_id(1): 1, item_id(2): 1, item_id(3): 0}
    assert len(world.calls("create_snapshot")) == 1


def test_a_run_when_nothing_changed_requests_no_snapshot_and_downloads_no_bars() -> None:
    world = World()
    world.run()
    world.store.calls.clear()
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert world.calls("create_snapshot") == []
    assert world.calls("get_bars") == []
    assert world.calls("get_checksums")  # it only verified


def test_an_item_added_to_the_subscription_is_backfilled() -> None:
    world = World()
    world.run()
    world.store.add_to_subscription(SUBSCRIPTION, [item_id(3)])
    world.store.append_events([membership_event(1, 3, added=True)])
    world.restage((1, 2, 3))
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert world.stored_items() == {item_id(1), item_id(2), item_id(3)}
    assert world.stored_bars()[item_id(3)] == 1


def test_a_removed_items_data_is_purged_not_frozen() -> None:
    world = World()
    world.run()
    world.store.remove_from_subscription(SUBSCRIPTION, [item_id(2)])
    world.store.append_events([membership_event(1, 2, added=False)])
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert world.stored_items() == {item_id(1)}
    assert world.stored_bars()[item_id(2)] == 0


def test_new_bars_are_applied_from_the_saved_cursor() -> None:
    world = World()
    world.run()
    assert world.sink.get_cursor() == 0
    world.store.add_bars([bar_on(1, date(2026, 12, 16))])
    world.store.append_events([bar_event(1, 1, date(2026, 12, 16))])
    world.store.calls.clear()
    world.run()
    assert world.sink.get_cursor() == 1
    assert world.stored_bars()[item_id(1)] == 2
    assert world.calls("create_snapshot") == []
    assert next(c["after"] for c in world.calls("get_changes")) == 0


def test_a_run_stopped_early_is_continued_by_the_next_run_with_nothing_lost_or_doubled() -> None:
    world = World()
    world.run()
    for seq, day in ((1, 16), (2, 17)):
        world.store.add_bars([bar_on(1, date(2026, 12, day))])
        world.store.append_events([bar_event(seq, 1, date(2026, 12, day))])
    cancel = threading.Event()

    def stop_before_any_work() -> None:
        cancel.set()
        time.sleep(FORWARD_STOP_SECONDS)  # the engine polls the signal every 0.2 s

    stopped = world.run(cancel, Hooks(on_started=stop_before_any_work))
    assert stopped.outcome.kind is OutcomeKind.INTERRUPTED
    assert world.sink.get_cursor() == 0  # nothing was applied
    world.store.calls.clear()
    resumed = world.run()
    assert resumed.outcome.kind is OutcomeKind.COMPLETED
    assert world.sink.get_cursor() == 2
    assert world.stored_bars()[item_id(1)] == 3
    assert world.calls("create_snapshot") == []


def test_the_lock_is_free_again_after_the_run() -> None:
    world = World()
    world.run()
    with world.sink.acquire_lock("someone-else"):
        pass


def test_a_run_keeps_its_downloads_out_of_the_real_home_folder(home: Path) -> None:
    World().run()
    assert (home / ".cache" / "tis-client" / SUBSCRIPTION).is_dir()


def test_a_run_stopped_between_two_pages_is_continued_from_the_first_page() -> None:
    world = World()
    world.run()
    days = [date(2022, 1, 1) + timedelta(days=n) for n in range(1500)]  # a page holds 1000
    world.store.add_bars([bar_on(1, day) for day in days])
    world.store.append_events([bar_event(seq, 1, day) for seq, day in enumerate(days, start=1)])
    cancel = threading.Event()

    def stop_during_the_first_page() -> None:
        cancel.set()
        time.sleep(FORWARD_STOP_SECONDS)

    world.store.on_changes = stop_during_the_first_page
    stopped = world.run(cancel)
    assert stopped.outcome.kind is OutcomeKind.INTERRUPTED
    assert world.sink.get_cursor() == 1000
    assert world.stored_bars()[item_id(1)] == 1001

    world.store.on_changes = None
    world.store.calls.clear()
    resumed = world.run()
    assert resumed.outcome.kind is OutcomeKind.COMPLETED
    assert world.stored_bars()[item_id(1)] == 1501
    assert world.calls("create_snapshot") == []
    assert next(c["after"] for c in world.calls("get_changes")) == 1000


def test_a_first_load_that_breaks_half_way_is_completed_by_the_next_run() -> None:
    world = World()
    served: list[bool] = []

    def break_at_the_third_file() -> None:
        served.append(True)
        if len(served) == 3:
            raise RuntimeError("killed")

    world.store.on_download = break_at_the_third_file
    assert isinstance(world.run().error, RuntimeError)
    assert world.stored_items() == set()

    world.store.on_download = None
    assert world.run().outcome.kind is OutcomeKind.COMPLETED
    assert world.stored_bars() == {item_id(1): 1, item_id(2): 1, item_id(3): 0}
