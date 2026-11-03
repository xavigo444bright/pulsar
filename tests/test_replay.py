from pathlib import Path

import numpy as np

from pulsar.backtest.engine import downsample_equity
from pulsar.config import Settings
from pulsar.runtime import build_runtime


def test_downsample_equity_caps_points():
    curve = downsample_equity(np.linspace(1, 2, 400), points=48)
    assert len(curve) == 48
    assert curve[0] == 1.0
    assert abs(curve[-1] - 2.0) < 1e-9


def test_research_run_is_replayable(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    result = rt.research()
    detail = result[0]["detail"]
    run_id = detail["run_id"]
    assert run_id
    index = rt.replay_index()
    assert index["latest_run_id"] == run_id
    replay = rt.replay(run_id)
    assert replay["ok"] is True
    evaluations = replay["run"]["evaluations"]
    assert evaluations
    curves = [ev["metrics"].get("equity_curve") for ev in evaluations if isinstance(ev.get("metrics"), dict)]
    assert any(isinstance(curve, list) and len(curve) > 4 for curve in curves)
    ov = rt.overview()
    assert ov["fx"]["usd_cny"] == 7.25
    assert ov["fx"]["base"] == "USD"
    assert {row["sleeve_id"] for row in ov["watchlists"]} == {"crypto_spot", "us_equity", "us_future"}
    btc = next(row for row in ov["watchlists"] if row["sleeve_id"] == "crypto_spot")
    assert {item["symbol"] for item in btc["symbols"]} >= {"BTCUSDT", "ETHUSDT", "SOLUSDT"}
    public_metrics = ov["evaluations"][0]["metrics"]
    assert "equity_curve" not in public_metrics
    assert "rsi_last" in public_metrics
