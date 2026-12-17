from datetime import UTC, datetime, timedelta

from market_database.domain.sync_run.entities import SyncRun
from market_database.domain.sync_run.retention import SyncRunRetention
from market_database.domain.sync_run.value_objects import SyncRunId, SyncRunTrigger

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


def run(char: str) -> SyncRun:
    return SyncRun.start(SyncRunId(char * 32), SyncRunTrigger.CRON, NOW)


def test_the_cutoff_is_exactly_90_days_before_now() -> None:
    assert SyncRunRetention().cutoff(NOW) == NOW - timedelta(days=90)
    assert SyncRunRetention(timedelta(days=7)).cutoff(NOW) == NOW - timedelta(days=7)


def test_kept_with_both_one_none_and_the_same_run_twice() -> None:
    retention = SyncRunRetention()
    a, b = run("a"), run("b")
    assert retention.kept(a, b) == {a.id, b.id}
    assert retention.kept(a, None) == {a.id}
    assert retention.kept(None, b) == {b.id}
    assert retention.kept(None, None) == frozenset()
    assert retention.kept(a, a) == {a.id}
