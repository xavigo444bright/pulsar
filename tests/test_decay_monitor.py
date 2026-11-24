import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.agents.pulse import TOOLS as PULSE_TOOLS
from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.decay import cadence_days, confirmation_days, observe_version
from pulsar.research.report import ReportStore, ResearcherReadOnly
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.second_sandbox import dump_spec
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, monkeypatch, spec: FactorSpec | None = None):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
        pulsar_improve_max_rounds=1,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.ensure_seed_asteroids()
    horse = spec or FactorSpec(
        id="rsi14_mr",
        name="RS Index(14)",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )
    rt.db.set_promotion(horse.id, "crypto_spot", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        f"ast_{horse.id}_crypto_spot",
        horse.id,
        "crypto_spot",
        {"legs": [dump_spec(horse)], "kind": horse.kind, "params": dict(horse.params or {})},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    return rt


def _loud_metrics(*_args, **_kwargs):
    return {
        "total_return": -0.18,
        "max_drawdown": 0.12,
        "win_rate": 0.2,
        "sharpe": -0.5,
        "excess_sharpe": -0.2,
        "equity_curve": [1.0, 0.88],
        "packet": {"sandbox": "second", "decay": True},
        "symbol": "BTCUSDT",
    }


def _quiet_metrics(*_args, **_kwargs):
    return {
        "total_return": 0.02,
        "max_drawdown": 0.01,
        "win_rate": 0.55,
        "sharpe": 0.8,
        "excess_sharpe": 0.1,
        "equity_curve": [1.0, 1.02],
        "packet": {"sandbox": "second", "decay": True},
        "symbol": "BTCUSDT",
        "versioned": True,
    }


def test_cadence_is_two_weeks_unless_microstructure_marked():
    assert cadence_days({"kind": "rsi_mean_reversion"}) == 14
    assert confirmation_days(14) == 28
    assert cadence_days({"kind": "microstructure"}) == 7
    assert cadence_days({"monitor_cadence": "weekly"}) == 7
    assert confirmation_days(7) == 14


def test_decay_needs_confirmation_before_alert(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.observe_version", _loud_metrics)
    first = rt.monitor_decay(force=True)
    assert first["hard_stop"] is False
    assert first["auto_drop"] is False
    assert first["auto_retrain"] is False
    assert first["pending"]
    assert not first["alerts"]
    assert rt.db.fetchone(
        "SELECT state FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
        ("rsi14_mr", "crypto_spot"),
    )["state"] == "paper"
    later = datetime.now(timezone.utc) + timedelta(days=30)
    second = rt.monitor_decay(now=later, force=True)
    assert second["alerts"]
    assert second["hard_stop"] is False
    card = second["reports"][0]
    loaded = ReportStore(tmp_path).read(card["report_id"])
    assert "decay_alert" in loaded["triggers"]
    assert loaded["rsi_verdict"]["verdict"] == "factor_failure"
    assert loaded["rsi_verdict"]["hard_stop"] is False
    assert loaded["proposal"]["status"] == "proposed"
    assert loaded["proposal"]["requires_human"] is True
    assert not loaded["proposal"]["granted_scopes"]
    assert rt.kill.tripped is False
    reader = ResearcherReadOnly(ReportStore(tmp_path))
    seen = reader.read_at("decay_alert", card["report_id"])
    assert seen["ok"] is True
    assert seen["writable"] is False
    assert rt.db.fetchone(
        "SELECT state FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
        ("rsi14_mr", "crypto_spot"),
    )["state"] == "paper"
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    assert freeze["spec"]["params"]["period"] == 14


def test_decay_skips_inside_cadence(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.observe_version", _loud_metrics)
    rt.monitor_decay(force=True)
    again = rt.monitor_decay()
    assert any(row.get("reason") == "cadence" for row in again["skipped"])


def test_decay_only_watches_layer1_symbols_and_uses_snapshot_entry(
    tmp_path: Path, monkeypatch
):
    rt = _runtime(tmp_path, monkeypatch)
    calls = []

    def wrapped(data_dir, market, symbol, **kwargs):
        calls.append({"symbol": symbol, **kwargs})
        from pulsar.markets.research_snapshot import load_research_bars as real

        return real(data_dir, market, symbol, **kwargs)

    monkeypatch.setattr("pulsar.research.decay.load_research_bars", wrapped)
    out = rt.monitor_decay(force=True)
    assert out["symbols"] == ["BTCUSDT", "SPY", "MES"]
    assert all(row["symbol"] in {"BTCUSDT", "SPY", "MES"} for row in out["watched"])
    assert calls
    assert {row.get("symbol") for row in calls if row.get("symbol")} <= {"BTCUSDT", "SPY", "MES"}
    assert all(not row.get("conclusion_id") for row in calls)


def test_decay_walks_frozen_spec_not_existing_fills(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.research.decay.combine_raw", lambda signs, style: 1.0)
    rt.db.add_order(
        {
            "id": "poison",
            "market_id": "binance_spot",
            "symbol": "BTCUSDT",
            "side": "buy",
            "quantity": 1000.0,
            "price": 1.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "asteroid_id": "ast_rsi14_mr_crypto_spot",
            "ts": "2026-01-01T00:00:00+00:00",
        }
    )
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    metrics = observe_version(rt, freeze, "BTCUSDT")
    assert metrics["versioned"] is True
    assert metrics["n_intents"] >= 1
    assert metrics["packet"]["walk"] == "versioned"
    assert str(metrics.get("snapshot_id") or "").startswith("snap_")
    assert abs(float(metrics["total_return"])) < 2.0


def test_decay_reuses_snapshot_when_bars_unchanged(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.research.decay.combine_raw", lambda signs, style: 1.0)
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    first = observe_version(rt, freeze, "BTCUSDT")
    second = observe_version(rt, freeze, "BTCUSDT")
    assert first["snapshot_id"]
    assert first["snapshot_id"] == second["snapshot_id"]
    snaps = list((tmp_path / "research_snapshots").glob("snap_*.json"))
    assert sum(1 for path in snaps if path.stem == first["snapshot_id"]) == 1


def test_decay_can_alert_again_after_recovery(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.observe_version", _loud_metrics)
    rt.monitor_decay(force=True)
    later = datetime.now(timezone.utc) + timedelta(days=30)
    first_alert = rt.monitor_decay(now=later, force=True)
    assert first_alert["alerts"]
    first_id = first_alert["reports"][0]["report_id"]
    monkeypatch.setattr("pulsar.research.decay.observe_version", _quiet_metrics)
    recovered = rt.monitor_decay(now=later + timedelta(days=14), force=True)
    assert not recovered["alerts"]
    assert recovered["watched"]
    monkeypatch.setattr("pulsar.research.decay.observe_version", _loud_metrics)
    pending = rt.monitor_decay(now=later + timedelta(days=28), force=True)
    assert pending["pending"]
    assert not pending["alerts"]
    again = rt.monitor_decay(now=later + timedelta(days=60), force=True)
    assert again["alerts"]
    assert again["reports"][0]["report_id"] != first_id


def test_pulse_dispatch_monitor_decay_is_independent(tmp_path: Path, monkeypatch):
    names = [item["function"]["name"] for item in PULSE_TOOLS]
    assert "monitor_decay" in names
    rt = _runtime(tmp_path, monkeypatch)
    monkeypatch.setattr("pulsar.research.decay.observe_version", _loud_metrics)
    out = rt.pulse_dispatch("monitor_decay", {}, "跑衰减监控", None)
    assert out["ok"] is True
    assert out["layer"] == 1
    assert out["hard_stop"] is False
    assert out["auto_drop"] is False
    assert out["auto_retrain"] is False


def test_not_paper_is_not_watched(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "rejected", "test")
    out = rt.monitor_decay(force=True)
    assert any(row.get("reason") == "not_paper" for row in out["skipped"])
    assert not out["watched"]


def test_unqualified_archive_keeps_the_old_alert(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, monkeypatch)
    key = "ast_rsi14_mr_crypto_spot:BTCUSDT"
    prior = {
        key: {
            "asteroid_id": "ast_rsi14_mr_crypto_spot",
            "strategy_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "symbol": "BTCUSDT",
            "alerted": True,
            "first_hit": "2026-01-01T00:00:00+00:00",
            "report_id": "rpt_old",
            "last_verdict": "factor_failure",
            "recovered": None,
            "last_check": None,
        }
    }
    path = tmp_path / "decay" / "watches.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
    start = datetime(2026, 11, 20, 10, tzinfo=timezone.utc)
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        [
            Bar(ts=start, open=90_000.0, high=90_100.0, low=89_900.0, close=90_000.0, volume=1.0),
            Bar(
                ts=start + timedelta(hours=3),
                open=90_100.0,
                high=90_200.0,
                low=90_000.0,
                close=90_100.0,
                volume=1.0,
            ),
        ],
        tape="binance_public",
    )
    out = rt.monitor_decay(force=True)
    assert out["watched"] == []
    assert out["alerts"] == []
    assert any(row.get("reason") == "unqualified" for row in out["skipped"])
    saved = json.loads(path.read_text(encoding="utf-8"))
    row = saved[key]
    assert row["alerted"] is True
    assert row["first_hit"] == "2026-01-01T00:00:00+00:00"
    assert row["report_id"] == "rpt_old"
    assert row["last_verdict"] == "factor_failure"
    assert row.get("recovered") is None
