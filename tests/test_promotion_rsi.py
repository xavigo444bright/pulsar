import json
from pathlib import Path

from pulsar.backtest.gates import GateReport, fragility, fragility_diagnostic
from pulsar.config import Settings
from pulsar.db import Database
from pulsar.ports.market import Order
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVES, sleeve_ids


def test_research_cycle_promotes_only_rsi_and_never_noise(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_live=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    board = rt.overview()["board"]
    keys = {(row["factor_id"], row["sleeve_id"]) for row in board}
    expected_sleeves = set(sleeve_ids())
    by_factor: dict[str, set[str]] = {}
    for factor_id, sleeve_id in keys:
        by_factor.setdefault(factor_id, set()).add(sleeve_id)
    assert "noise_control" in by_factor
    assert by_factor["noise_control"] == expected_sleeves
    for sleeve_id in expected_sleeves:
        noise = next(r for r in board if r["factor_id"] == "noise_control" and r["sleeve_id"] == sleeve_id)
        assert noise["state"] == "rejected"
    for factor_id, sids in by_factor.items():
        assert sids == expected_sleeves, factor_id
    for row in board:
        if row["factor_id"] == BASELINE_ID:
            assert row["state"] in {"candidate", "paper", "rejected"}
        if row["state"] == "paper":
            family = str(row.get("family") or "rsi")
            assert family in {"rsi", "momentum", "trend", "volatility", "oscillator", "volume"}
    assert rt.settings.live_enabled() is False
    ov = rt.overview()
    for acct in ov["accounts"]:
        assert acct["mode"] != "live"
        assert acct["sleeve_id"] in expected_sleeves
    rsi14 = next(r for r in ov["board"] if r["factor_id"] == BASELINE_ID)
    assert rsi14["params"]["period"] == 14
    assert rsi14["params"]["oversold"] == 30
    assert rsi14["params"]["overbought"] == 70
    assert ov["evaluations"]
    metrics = ov["evaluations"][0]["metrics"]
    parsed = json.loads(metrics) if isinstance(metrics, str) else metrics
    assert parsed.get("rsi_last") is not None
    assert 0 <= float(parsed["rsi_last"]) <= 100
    assert parsed.get("rsi_period")


def test_live_requires_confirm_phrase(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_live=True,
        pulsar_live_confirm="nope",
    )
    assert settings.live_enabled() is False
    settings.pulsar_live_confirm = "I_UNDERSTAND_THE_RISK"
    assert settings.live_enabled() is True


def test_same_factor_can_pass_one_sleeve_only(monkeypatch, tmp_path: Path):
    def fake_evaluate(spec, bars, fee_bps, baseline):
        if spec.kind == "noise":
            return GateReport(False, ["rejected_family_or_noise"], {"sharpe": -1.0})
        if spec.id == BASELINE_ID:
            return GateReport(True, ["baseline_reference"], {"sharpe": 0.2, "is_baseline": True})
        if fee_bps >= 4.5:
            return GateReport(
                True,
                [],
                {"sharpe": 1.4, "excess_sharpe": 0.5, "turnover": 0.1, "max_drawdown": 0.1},
            )
        return GateReport(False, ["did_not_beat_rsi14_baseline"], {"sharpe": -0.9, "excess_sharpe": -0.4})

    monkeypatch.setattr("pulsar.promotion.machine.evaluate_factor", fake_evaluate)
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research()
    board = {(r["factor_id"], r["sleeve_id"]): r for r in rt.overview()["board"]}
    probe = next(fid for fid, sid in board if fid not in {BASELINE_ID, "noise_control"} and sid == "crypto_spot")
    assert board[(probe, "crypto_spot")]["state"] == "paper"
    assert board[(probe, "us_equity")]["state"] == "rejected"
    assert board[(probe, "us_future")]["state"] == "rejected"
    freeze = rt.db.get_sandbox_freeze(f"ast_{probe}_crypto_spot")
    assert freeze is not None
    assert freeze["cutoff_ts"]
    assert not rt.markets.get("ibkr_equity").positions()
    assert not rt.markets.get("ibkr_futures").positions()
    denied = rt.operator.place(
        "ibkr_equity",
        Order(symbol="SPY", side="buy", quantity=0.01, factor_id=probe),
        live_enabled=False,
    )
    assert denied["ok"] is False
    assert denied["reason"] == "not_promoted_on_sleeve"
    diagnostics = rt.db.fetchall("SELECT payload FROM audit_log WHERE action = 'fragility_diagnostic'")
    assert diagnostics
    payload = json.loads(diagnostics[0]["payload"])
    assert "fragile_pairs" in payload


def test_fragility_is_diagnostic_not_a_hard_gate():
    strong = GateReport(True, [], {"sharpe": 1.2})
    disaster = GateReport(False, ["holdout"], {"sharpe": -2.0})
    note = fragility_diagnostic({"crypto_spot": strong, "us_equity": disaster})
    assert note["fragile_pairs"]
    assert note["by_sleeve"]["us_equity"]["disaster"] is True
    legacy = fragility(strong, disaster)
    assert legacy.passed is True


def test_promotions_migrate_legacy_primary_key(tmp_path: Path):
    path = tmp_path / "legacy.db"
    import sqlite3

    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE promotions (factor_id TEXT PRIMARY KEY, state TEXT NOT NULL, reason TEXT NOT NULL, updated TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO promotions VALUES ('rsi14_mr', 'paper', 'old_row', '2026-01-01T00:00:00+00:00')"
    )
    conn.commit()
    conn.close()
    db = Database(path)
    row = db.fetchone("SELECT * FROM promotions WHERE factor_id = ?", ("rsi14_mr",))
    assert row is not None
    assert row["sleeve_id"] == "crypto_spot"
    db.set_promotion("rsi14_mr", "us_equity", "rejected", "sleeve_split")
    both = db.fetchall("SELECT sleeve_id, state FROM promotions WHERE factor_id = ? ORDER BY sleeve_id", ("rsi14_mr",))
    assert {r["sleeve_id"] for r in both} == {"crypto_spot", "us_equity"}
    assert len(SLEEVES) == 3
