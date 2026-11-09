import ast
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.backtest.engine import run_signal
from pulsar.backtest.planet import evaluate_planet
from pulsar.config import Settings
from pulsar.markets.synthetic import bars_to_arrays, generate_bars
from pulsar.research.rsi.family import signal_from_spec
from pulsar.research.rsi.formula import factor_catalog, public_factor, spec_by_id
from pulsar.research.rsi.miner import candidate_universe
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


_SAFE_EXEC = {
    "__name__": "strategy",
    "__builtins__": {
        "range": range,
        "len": len,
        "float": float,
        "int": int,
        "enumerate": enumerate,
        "min": min,
        "max": max,
        "sum": sum,
        "list": list,
        "abs": abs,
        "True": True,
        "False": False,
        "None": None,
        "object": object,
        "__name__": "strategy",
    },
}


def _fn_names(python: str) -> set[str]:
    tree = ast.parse(python)
    assert not any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree))
    assert not any(isinstance(node, ast.ClassDef) for node in tree.body)
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


def _exec_signal(python: str, close, volume, high=None, low=None):
    ns = dict(_SAFE_EXEC)
    exec(python, ns)  # noqa: S102 — reconstructability test
    return np.asarray(ns["compute_signal"](close, volume, high, low), dtype=float)


def test_every_factor_python_matches_signal():
    bars = generate_bars("BTCUSDT", n=260)
    arrays = bars_to_arrays(bars)
    for spec in candidate_universe():
        pub = public_factor(spec)
        assert spec.id in pub["formula"] or "RSI" in pub["formula"] or "随机" in pub["formula"]
        assert pub["rule"]
        assert "signal[" in pub["formula"] or spec.kind == "noise"
        if spec.family == "rsi" or spec.kind == "noise":
            assert "Wilder" in pub["formula"] or spec.kind == "noise"
        else:
            assert spec.id in pub["formula"]
        jq = _fn_names(pub["python"])
        assert {"initialize", "handle_data", "compute_signal"} <= jq
        assert {"initialize", "handle_data", "compute_signal"} <= _fn_names(pub["python_ptrade"])
        assert {"init", "handlebar", "compute_signal"} <= _fn_names(pub["python_qmt"])
        assert "import" not in pub["python"]
        assert "numpy" not in pub["python"]
        assert "pulsar" not in pub["python"]
        got = _exec_signal(
            pub["python"],
            arrays["close"],
            arrays["volume"],
            arrays["high"],
            arrays["low"],
        )
        if spec.kind == "noise":
            assert len(got) == len(arrays["close"])
            continue
        expected = signal_from_spec(spec)(arrays)
        np.testing.assert_allclose(got, expected)
    mr = public_factor(spec_by_id("rsi14_mr"))
    assert "RSI[t] = 100 - 100 / (1 + AG[t] / AL[t])" in mr["formula"]
    assert "RSI(14) < 30" in mr["rule"]
    assert "def rsi(" in mr["python"]
    assert "attribute_history" in mr["python"]
    assert "set_universe" in mr["python_ptrade"]
    assert mr["python_qmt"].splitlines()[0] == "#coding:gbk"
    assert "handlebar" in mr["python_qmt"]
    assert "def stoch_rsi(" not in mr["python"]
    assert "def rsi_slope(" not in mr["python"]
    assert "import" not in mr["python"]


def test_catalog_has_seeds_and_no_noise():
    rows = factor_catalog()
    ids = {row["id"] for row in rows}
    assert "rsi14_mr" in ids
    assert "rsi2_mr" in ids
    assert "noise_control" not in ids
    assert spec_by_id("rsi7_mr") is not None


def test_stops_flatten_position():
    close = np.array([100.0, 101.0, 90.0, 90.0, 90.0], dtype=float)
    signal = np.ones(5, dtype=float)
    result = run_signal(
        close,
        signal,
        0.0,
        next_bar=False,
        size=1.0,
        stop_loss_pct=0.05,
        take_profit_pct=0.5,
    )
    assert list(result.pos) == [1.0, 1.0, 0.0, 0.0, 0.0]


def test_style_changes_single_factor_backtest():
    bars = generate_bars("BTCUSDT", n=400)
    cons = evaluate_planet(["rsi2_mr"], bars, 5.0, "conservative", symbol="BTCUSDT", sleeve_id="crypto_spot")
    aggr = evaluate_planet(["rsi2_mr"], bars, 5.0, "aggressive", symbol="BTCUSDT", sleeve_id="crypto_spot")
    assert cons.metrics["style"] == "conservative"
    assert aggr.metrics["style"] == "aggressive"
    assert cons.metrics["size"] == 0.5
    assert aggr.metrics["size"] == 1.0
    assert cons.metrics["stop_loss_pct"] == 0.03
    assert aggr.metrics["stop_loss_pct"] == 0.08
    assert cons.metrics["factor_legs"]
    assert cons.metrics["factor_legs"][0]["formula"]
    assert cons.metrics["factor_legs"][0]["rule"]
    assert cons.metrics["factor_legs"][0]["python"]
    assert cons.metrics["exposure"] != aggr.metrics["exposure"] or cons.metrics["total_return"] != aggr.metrics["total_return"]


def test_backtest_api_uses_style_and_window_on_each_factor(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    aid = "ast_rsi2_mr_crypto_spot"
    cons = client.post(
        f"/v1/asteroids/{aid}/backtest",
        json={"window": "1m", "style": "conservative"},
    )
    aggr = client.post(
        f"/v1/asteroids/{aid}/backtest",
        json={"window": "1m", "style": "aggressive"},
    )
    assert cons.status_code == 200
    assert aggr.status_code == 200
    cm = cons.json()["backtest"]["metrics"]
    am = aggr.json()["backtest"]["metrics"]
    assert cm["window_id"] == "1m"
    assert am["window_id"] == "1m"
    assert cm["style"] == "conservative"
    assert am["style"] == "aggressive"
    assert cm["factor_legs"]
    for leg in cm["factor_legs"]:
        assert leg["style"] == "conservative"
        assert leg["window_id"] == "1m"
        assert leg["window_label"]
        assert leg["formula"]
        assert leg["rule"]
        assert "def initialize(" in (leg.get("python") or "")
        assert "def handle_data(" in (leg.get("python") or "")
        assert "def compute_signal(" in (leg.get("python") or "")
    assert cm["exposure"] != am["exposure"] or cm["total_return"] != am["total_return"]
    detail = client.get(f"/v1/asteroids/{aid}")
    body = detail.json()
    assert body["factors"]
    assert body["factors"][0]["formula"]
    assert "Wilder" in body["factors"][0]["formula"]
    assert body["factors"][0]["rule"]
    assert "def initialize(" in body["factors"][0]["python"]
    assert "def handle_data(" in body["factors"][0]["python"]
    assert "def compute_signal(" in body["factors"][0]["python"]
    assert "def handlebar(" in body["factors"][0]["python_qmt"]
    assert "set_universe" in body["factors"][0]["python_ptrade"]
    listed = client.get("/v1/asteroids")
    assert listed.json()["factor_catalog"]
    assert any(row["id"] == "rsi2_mr" for row in listed.json()["factor_catalog"])
