from datetime import date

from tis_client.client import TransientError

from market_database.domain.subscribed_trading_item.value_objects import TradingItemId
from market_database.domain.sync_run.sync_outcome import OutcomeKind
from market_database.domain.sync_run.value_objects import UnrepairedDrift, VerificationCounts
from tests.market_database.infrastructure.tis.sync_world import World
from tests.market_database.store_fixtures import bar_on, item_id

TEN = tuple(range(1, 11))
"""With ten items, one drifting item is under the 20 % share that forces a rebuild."""


def world_with_ten_items() -> World:
    world = World(count=10, members=TEN)
    world.run()
    world.store.calls.clear()
    return world


def test_verification_compares_only_the_last_three_calendar_months() -> None:
    world = world_with_ten_items()
    world.run()
    windows = {(a["from_date"], a["to_date"]) for a in world.calls("get_checksums")}
    assert windows == {(date(2026, 10, 1), date(2026, 12, 17))}  # the clock says 2026-12-17


def test_only_the_months_that_differ_are_downloaded_and_old_drift_is_ignored() -> None:
    world = world_with_ten_items()
    world.store.add_bars([bar_on(1, date(2026, 11, 10)), bar_on(2, date(2026, 6, 10))])
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    downloads = [
        (a["trading_item_id"], a["from_date"], a["to_date"]) for a in world.calls("get_bars")
    ]
    assert downloads == [(item_id(1), date(2026, 11, 1), date(2026, 11, 30))]
    assert world.stored_bars()[item_id(1)] == 2  # repaired
    assert world.stored_bars()[item_id(2)] == 1  # June is outside the verified months


def test_repairable_drift_completes_clean_with_the_counts() -> None:
    world = world_with_ten_items()
    world.store.add_bars([bar_on(1, date(2026, 11, 10)), bar_on(3, date(2026, 12, 1))])
    result = world.run()
    verification = result.outcome.verification
    assert verification is not None
    assert verification.is_clean
    assert not verification.rebuilt
    assert verification.counts == VerificationCounts(10, 2)


def test_repairs_that_still_differ_are_reported_for_the_right_item_and_month() -> None:
    world = world_with_ten_items()
    world.store.add_bars([bar_on(4, date(2026, 11, 10))])
    world.store.stale_bars_for = frozenset({item_id(4)})
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    verification = result.outcome.verification
    assert verification is not None
    assert verification.unrepaired == (UnrepairedDrift(TradingItemId(item_id(4)), ("2026-11",)),)


def test_a_cursor_the_store_cannot_serve_rebuilds_in_the_same_run() -> None:
    world = World(count=2, members=(1, 2))
    world.run()
    world.store.add_bars([bar_on(1, date(2026, 11, 10)), bar_on(2, date(2026, 12, 1))])
    world.restage()  # the next snapshot has the new bars
    result = world.run()
    verification = result.outcome.verification
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert verification is not None
    assert verification.rebuilt
    assert verification.unrepaired == ()
    assert world.stored_bars() == {item_id(1): 2, item_id(2): 2}


def test_readers_see_the_old_data_in_full_until_the_rebuild_is_done() -> None:
    world = World(count=2, members=(1, 2))
    world.run()
    before = world.stored_bars()
    seen: list[dict[str, int]] = []
    world.store.on_download = lambda: seen.append(world.stored_bars())
    world.store.add_bars([bar_on(1, date(2026, 11, 10)), bar_on(2, date(2026, 12, 1))])
    world.restage()
    result = world.run()
    assert result.outcome.verification is not None and result.outcome.verification.rebuilt
    assert seen
    assert all(counts == before for counts in seen)


def test_a_transient_failure_during_verification_is_retried() -> None:
    world = world_with_ten_items()
    world.store.fail_next(TransientError("blip"), method="get_checksums")
    result = world.run()
    assert result.outcome.kind is OutcomeKind.COMPLETED
    assert result.outcome.verification is not None
    assert result.outcome.verification.counts == VerificationCounts(10, 0)


def test_a_verification_that_keeps_failing_gives_up_after_eight_attempts() -> None:
    world = world_with_ten_items()
    world.store.fail_next(TransientError("down"), times=100, method="get_checksums")
    result = world.run()
    assert result.outcome.kind is OutcomeKind.FAILED
    assert result.outcome.error == "Gave up after 8 failed attempts: TradingItemStore unreachable"
    assert len(world.calls("get_checksums")) == 8
