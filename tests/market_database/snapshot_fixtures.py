"""Stages store snapshots (`csv.gz` files) for a `FakeStore`, built from what it holds."""

import io
from collections.abc import Iterable
from datetime import date
from typing import Any

from tis_client.contract.enums import SnapshotFormat
from tis_client.contract.snapshot_files import LAYOUTS, SnapshotRecordType, write_csv_gz
from tis_client.testing import FakeStore

_FAR_PAST = date(1990, 1, 1)
_FAR_FUTURE = date(2100, 1, 1)


def stage_snapshot_of(store: FakeStore, trading_item_ids: Iterable[str]) -> None:
    """Make the next snapshots hold `trading_item_ids` and their bars, as the store has them."""
    records: dict[SnapshotRecordType, list[Any]] = {layout.record_type: [] for layout in LAYOUTS}
    for item_id in sorted(trading_item_ids):
        records[SnapshotRecordType.TRADING_ITEMS].append(store.get_trading_item(item_id))
        records[SnapshotRecordType.BARS].extend(
            store.get_bars(item_id, _FAR_PAST, _FAR_FUTURE).bars
        )
    files: dict[str, bytes] = {}
    rows: dict[str, int] = {}
    for layout in LAYOUTS:
        buffer = io.BytesIO()
        write_csv_gz(buffer, layout, records[layout.record_type])
        name = layout.file_name(SnapshotFormat.CSV_GZ)
        files[name] = buffer.getvalue()
        rows[name] = len(records[layout.record_type])
    store.stage_snapshot(files, rows)
