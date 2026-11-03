from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.research.harness import HarnessSpec
from pulsar.recursive_self_improvement import (
    Budget,
    RecursiveSelfImprovement,
    assert_writable,
    sleeve_holdout,
)
from pulsar.runtime import build_runtime
from pulsar.sleeves import sleeve_ids


def test_harness_universe_keeps_baseline_and_noise():
    spec = HarnessSpec(sleeve_id="crypto_spot", max_hypotheses=3)
    ids = {item.id for item in spec.universe()}
    assert "rsi14_mr" in ids
    assert "noise_control" in ids


def test_improve_writes_snapshot_and_does_not_add_fills(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    out = rt.improve(mode="thrifty", sleeve_id="crypto_spot")
    assert out["mode"] == "thrifty"
    assert out["steps"]
    assert out["steps"][0]["sleeve_id"] == "crypto_spot"
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    current = rt.get_harness("crypto_spot")
    assert current.version >= 1
    history = rt.db.list_harness_snapshots("crypto_spot")
    assert history


def test_worse_holdout_rolls_back_harness_not_orders(monkeypatch, tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    scores = iter([1.0, -0.5])
    monkeypatch.setattr("pulsar.runtime.sleeve_holdout", lambda _db, _sleeve: next(scores))
    out = rt.improve(mode="thrifty", sleeve_id="us_equity")
    assert out["steps"][0]["kept"] is False
    assert out["steps"][0]["keep_noul"] < 0.35
    assert rt.get_harness("us_equity").version == 1
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    logged = rt.db.fetchall("SELECT request FROM decisions")
    assert any("keep_harness" in row["request"] for row in logged)


def test_budget_rejects_unknown_mode(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    with pytest.raises(ValueError):
        Budget.from_settings(settings, "infinite")


def test_global_mode_visits_sleeves_until_budget(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_improve_max_rounds=2,
        pulsar_improve_max_seconds=60,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    out = rt.improve(mode="global")
    visited = [step["sleeve_id"] for step in out["steps"]]
    assert visited
    assert set(visited) <= set(sleeve_ids())
    assert len(visited) <= 2
    assert out["budget"]["rounds_used"] == len(visited)


def test_thrifty_mode_bumps_memory_topk(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    before = rt.get_harness("crypto_spot").memory_topk
    out = rt.improve(mode="thrifty", sleeve_id="crypto_spot")
    assert out["steps"][0]["knob"] == "memory_topk"
    if out["steps"][0]["kept"]:
        assert rt.get_harness("crypto_spot").memory_topk == before + 5


def test_chunked_mode_bumps_max_hypotheses(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    before = rt.get_harness("us_future").max_hypotheses
    out = rt.improve(mode="chunked", sleeve_id="us_future")
    assert out["steps"][0]["knob"] == "max_hypotheses"
    if out["steps"][0]["kept"]:
        assert rt.get_harness("us_future").max_hypotheses == before + 1


def test_failure_memories_are_sleeve_scoped(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    rows = rt.db.fetchall("SELECT sleeve_id FROM memories WHERE sleeve_id IS NOT NULL")
    assert rows
    assert {row["sleeve_id"] for row in rows} <= set(sleeve_ids())
    prompt = rt.researcher.prompt_block(
        rt.get_harness("crypto_spot"),
        rt.db.recent_memories("crypto_spot", 5),
    )
    assert "memory_topk" in prompt
    assert "RSI" in prompt


def test_sleeve_holdout_ignores_other_books(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.db.add_evaluation(
        "rsi14_mr", "crypto_spot", "binance_spot", "BTCUSDT", {"test_sharpe": 2.0}, True
    )
    rt.db.add_evaluation(
        "rsi14_mr", "us_equity", "ibkr_equity", "SPY", {"test_sharpe": -9.0}, False
    )
    rt.db.add_evaluation(
        "noise_control", "crypto_spot", "binance_spot", "BTCUSDT", {"test_sharpe": 99.0}, False
    )
    assert sleeve_holdout(rt.db, "crypto_spot") == 2.0
    assert sleeve_holdout(rt.db, "us_equity") == -9.0


def test_file_patches_cannot_touch_frozen_kernel():
    loop = RecursiveSelfImprovement()
    with pytest.raises(PermissionError):
        assert_writable("src/pulsar/risk/killswitch.py")
    with pytest.raises(PermissionError):
        loop.apply_file_patch("src/pulsar/agents/operator.py", "print('nope')")
