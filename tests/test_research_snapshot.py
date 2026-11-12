from datetime import datetime, timezone
from pathlib import Path

import pytest

from pulsar.markets.research_snapshot import (
    ResearchSnapshotStore,
    SnapshotFrozenError,
    SnapshotPermissionError,
    load_snapshot_bars,
    plus_two_quarters,
)
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar


def _bars(closes: list[float], day: int = 1) -> list[Bar]:
    rows = []
    for index, close in enumerate(closes):
        rows.append(
            Bar(
                ts=datetime(2026, 1, day, index, tzinfo=timezone.utc),
                open=close,
                high=close,
                low=close,
                close=close,
                volume=1.0,
            )
        )
    return rows


def _freeze(store: ResearchSnapshotStore, closes: list[float], *, as_of: str, day: int = 1) -> dict:
    return store.freeze(
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=_bars(closes, day=day),
        as_of=as_of,
        tape="binance_public",
    )


def test_freeze_is_stable_and_immutable(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    first = _freeze(store, [10, 11, 12], as_of="2026-01-02T00:00:00+00:00")
    path = store._frozen_path(first["snapshot_id"])
    blob = path.read_bytes()
    second = _freeze(store, [10, 11, 12], as_of="2026-01-02T00:00:00+00:00")
    assert second["snapshot_id"] == first["snapshot_id"]
    assert path.read_bytes() == blob
    assert first["frozen"] is True
    with pytest.raises(SnapshotFrozenError):
        store.amend_bars(first["snapshot_id"], _bars([10, 11, 13]))
    assert path.read_bytes() == blob
    replayed = store.replay(first["snapshot_id"])
    assert [bar.close for bar in replayed] == [10, 11, 12]


def test_backfill_mints_a_new_id_and_keeps_the_old_file(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    original = _freeze(store, [10, 11], as_of="2026-01-02T00:00:00+00:00")
    old_path = store._frozen_path(original["snapshot_id"])
    old_blob = old_path.read_bytes()
    later = store.backfill(
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=_bars([10, 11, 12, 13], day=2),
        as_of="2026-03-01T00:00:00+00:00",
        tape="binance_public",
    )
    assert later["snapshot_id"] != original["snapshot_id"]
    assert old_path.read_bytes() == old_blob
    assert [bar.close for bar in store.replay(original["snapshot_id"])] == [10, 11]
    replayed = load_snapshot_bars(tmp_path, later["snapshot_id"])
    assert [bar.close for bar in replayed] == [10, 11, 12, 13]


def test_short_cache_cannot_cover_a_research_snapshot(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    frozen = _freeze(store, [100, 101, 102, 103], as_of="2026-01-02T00:00:00+00:00")
    frozen_path = store._frozen_path(frozen["snapshot_id"])
    blob = frozen_path.read_bytes()
    tape = TapeStore(tmp_path, "binance_spot")
    tape.save("BTCUSDT", "1h", _bars([1, 2]), "binance_public")
    loaded = tape.load("BTCUSDT", "1h")
    assert loaded is not None
    assert [bar.close for bar in loaded["bars"]] == [1, 2]
    assert frozen_path.read_bytes() == blob
    assert [bar.close for bar in store.replay(frozen["snapshot_id"])] == [100, 101, 102, 103]
    assert "research_snapshots" not in str(tape._path("BTCUSDT", "1h"))


def test_short_save_refuses_to_replace_a_snapshot_file(tmp_path: Path):
    tape = TapeStore(tmp_path, "ibkr_equity")
    path = tape._path("SPY", "1d")
    path.parent.mkdir(parents=True)
    path.write_text(
        "{"
        '"kind":"research_snapshot","frozen":true,"tape":"ibkr",'
        '"bars":[{"ts":"2026-01-01T00:00:00Z","open":1,"high":1,"low":1,"close":9,"volume":1}]'
        "}",
        encoding="utf-8",
    )
    before = path.read_bytes()
    tape.save("SPY", "1d", _bars([4, 5]), "ibkr")
    assert path.read_bytes() == before


def test_discarded_snapshot_expires_after_two_quarters(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    row = _freeze(store, [7, 8], as_of="2026-01-02T00:00:00+00:00")
    snapshot_id = row["snapshot_id"]
    discarded_at = datetime(2026, 1, 15, tzinfo=timezone.utc)
    store.discard(snapshot_id, now=discarded_at)
    assert plus_two_quarters(discarded_at) == datetime(2026, 7, 15, tzinfo=timezone.utc)
    assert store.purge_expired(now=datetime(2026, 7, 14, tzinfo=timezone.utc)) == []
    assert store.replay(snapshot_id)
    removed = store.purge_expired(now=datetime(2026, 7, 15, tzinfo=timezone.utc))
    assert removed == [snapshot_id]
    with pytest.raises(KeyError):
        store.replay(snapshot_id)


def test_pin_and_binding_keep_a_snapshot(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    pinned = _freeze(store, [1, 2], as_of="2026-01-02T00:00:00+00:00")
    bound = _freeze(store, [3, 4], as_of="2026-02-02T00:00:00+00:00")
    later = datetime(2027, 1, 1, tzinfo=timezone.utc)
    store.discard(pinned["snapshot_id"], now=datetime(2026, 1, 15, tzinfo=timezone.utc))
    store.pin(pinned["snapshot_id"])
    store.bind(bound["snapshot_id"], conclusion_id="concl_1", state="published")
    with pytest.raises(SnapshotPermissionError):
        store.discard(bound["snapshot_id"])
    with pytest.raises(SnapshotPermissionError):
        store.release(bound["snapshot_id"], approved=False)
    assert store.purge_expired(now=later) == []
    assert store.replay(pinned["snapshot_id"])
    assert store.replay(bound["snapshot_id"])
    store.release(bound["snapshot_id"], approved=True)
    with pytest.raises(KeyError):
        store.replay(bound["snapshot_id"])
    assert store.replay(pinned["snapshot_id"])
