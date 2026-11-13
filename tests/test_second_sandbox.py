from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.markets.sandbox import FirstSandboxReadOnly, costs_for, quote_fill
from pulsar.ports.market import Bar, Order
from pulsar.recursive_self_improvement.evolve import diagnose
from pulsar.research.report import ReportStore
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.second_sandbox import dump_spec, load_spec, metrics_from_orders, second_sample, walk_intents
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVE_BY_ID


def _bar(i: int, close: float, open_px: float | None = None) -> Bar:
    return Bar(
        ts=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i),
        open=float(open_px if open_px is not None else close),
        high=float(close) * 1.001,
        low=float(close) * 0.999,
        close=float(close),
        volume=10_000.0,
    )


def test_buy_fill_is_worse_than_mid_and_sell_is_worse():
    costs = costs_for(SLEEVE_BY_ID["crypto_spot"])
    bar = _bar(1, 100.0, open_px=100.0)
    buy = quote_fill("buy", bar, 0.01, costs, signal_ts="t0")
    sell = quote_fill("sell", bar, 0.01, costs, signal_ts="t0")
    assert buy.price > buy.mid
    assert sell.price < sell.mid
    assert buy.delay_bars == 1
    assert buy.commission_bps == costs.commission_bps
    assert buy.venue_touched is False


def test_second_sample_starts_after_cutoff():
    bars = [_bar(i, 100 + i) for i in range(5)]
    got = second_sample(bars, bars[2].ts.isoformat())
    assert [bar.ts for bar in got] == [bars[3].ts, bars[4].ts]


def test_walk_fills_next_open_not_signal_close():
    costs = costs_for(SLEEVE_BY_ID["crypto_spot"])
    bars = [_bar(i, 50.0, open_px=41.0 if i >= 3 else 50.0) for i in range(6)]

    intents, _pending, last = walk_intents(
        bars,
        symbol="BTCUSDT",
        cutoff=bars[2].ts.isoformat(),
        last_replay=None,
        pending=None,
        signal_fn=lambda prefix: 1.0,
        asset_class="crypto_spot",
        costs=costs,
        current_qty=0.0,
        unit=0.01,
    )
    assert last == bars[-1].ts.isoformat()
    assert intents
    first = intents[0]
    assert first.quote.signal_ts == bars[3].ts.isoformat()
    assert first.quote.fill_ts == bars[4].ts.isoformat()
    assert first.quote.mid == pytest.approx(41.0)
    assert first.quote.price > first.quote.mid


def test_metrics_from_orders_carry_drawdown_and_curve():
    orders = [
        {"side": "buy", "quantity": 1.0, "price": 100.0, "fee": 0.0},
        {"side": "sell", "quantity": 1.0, "price": 80.0, "fee": 0.0},
    ]
    got = metrics_from_orders(orders, starting_cash=100.0, snapshot_id="snap_sb")
    assert got["total_return"] == pytest.approx(-0.2)
    assert got["max_drawdown"] == pytest.approx(0.2)
    assert got["win_rate"] == 0.0
    assert got["equity_curve"][0] == 1.0
    assert got["snapshot_id"] == "snap_sb"
    assert got["packet"]["sandbox"] == "second"


def test_frozen_spec_roundtrip_keeps_params():
    spec = FactorSpec(
        id="rsi14_mr",
        name="RSI(14)",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )
    got = load_spec(dump_spec(spec))
    assert got is not None
    assert got.params["period"] == 14
    assert got.source == "Wilder 1978"


def test_first_sandbox_adapters_refuse_orders(tmp_path: Path):
    rt = build_runtime(
        Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, ibkr_enabled=False),
        db_path=tmp_path / "p.db",
    )
    for market_id in ("binance_spot", "ibkr_equity", "ibkr_futures"):
        with pytest.raises(FirstSandboxReadOnly):
            rt.markets.get(market_id).place_order(Order(symbol="BTCUSDT", side="buy", quantity=0.001))


def test_research_freezes_then_second_sample_can_fill(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25, ibkr_enabled=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research(sleeve_ids=("crypto_spot",), factor_ids=("rsi14_mr",), place_fills=False)
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    spec = FactorSpec(
        id="rsi14_mr",
        name="RSI(14)",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
    )
    rt.db._conn.execute("DELETE FROM sandbox_freezes WHERE asteroid_id = ?", ("ast_rsi14_mr_crypto_spot",))
    rt.db._conn.commit()
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["ok"] is True
    assert out["venue_touched"] is False
    assert out["sandbox"] == "second"
    assert out["fills"]
    fill = out["fills"][0]
    assert fill["sandbox"] == "second"
    assert fill["price"] > fill.get("mid_price") or fill["delay_bars"] == 1
    row = rt.db.fetchone("SELECT sandbox, venue_touched FROM orders WHERE asteroid_id = ?", ("ast_rsi14_mr_crypto_spot",))
    assert row["sandbox"] == "second"
    assert int(row["venue_touched"] or 0) == 0
    again = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert again["fills"] == []


def _paper_runtime(tmp_path: Path, monkeypatch):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_improve_max_rounds=1,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    spec = FactorSpec(
        id="rsi14_mr",
        name="RS Index(14)",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    return rt


def test_second_sandbox_walk_calls_load_research_bars(tmp_path: Path, monkeypatch):
    rt = _paper_runtime(tmp_path, monkeypatch)
    calls: list[dict] = []
    real = rt._sandbox_bar_pack

    def wrapped(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(rt, "_sandbox_bar_pack", wrapped)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["ok"] is True
    assert calls
    assert any(str(row.get("conclusion_id") or "").startswith("sandbox_") for row in calls)
    assert out["fills"]


def test_second_sandbox_writes_drawdown_report_for_rsi(tmp_path: Path, monkeypatch):
    rt = _paper_runtime(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "pulsar.runtime.metrics_from_orders",
        lambda *args, **kwargs: {
            "total_return": -0.18,
            "max_drawdown": 0.12,
            "win_rate": 0.2,
            "sharpe": -0.5,
            "excess_sharpe": -0.2,
            "equity_curve": [1.0, 0.88],
            "snapshot_id": kwargs.get("snapshot_id"),
            "packet": {"sandbox": "second"},
        },
    )
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["ok"] is True
    assert out["hard_stop"] is False
    assert out["reports"]
    card = out["reports"][0]
    loaded = ReportStore(tmp_path).read(card["report_id"])
    assert "回撤" in loaded["summary"]["text"]
    assert loaded["summary"]["drawdown"] == pytest.approx(0.12)
    assert loaded["rsi_verdict"]["verdict"] == "factor_failure"
    assert loaded["rsi_verdict"]["hard_stop"] is False
    assert loaded["proposal"]["status"] == "proposed"
    assert loaded["proposal"]["requires_human"] is True
    assert not loaded["proposal"]["granted_scopes"]
    assert rt.kill.tripped is False
    diag = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "synthetic"},
        drawdown_reports=ReportStore(tmp_path).search()["rows"],
    )
    assert diag["rsi_drawdown"]
    assert diag["rsi_drawdown"][0]["hard_stop"] is False
    assert any("须人准许" in note for note in diag["next_human"])
    proposed = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert proposed["ok"] is True
    assert proposed["stage"]["inventory"]["rsi_drawdown"][0]["verdict"] == "factor_failure"
    assert proposed["stage"]["status"] == "proposed"
    assert not proposed["stage"].get("granted_scopes")


def test_second_sandbox_runs_inside_granted_rsi_stage(tmp_path: Path, monkeypatch):
    rt = _paper_runtime(tmp_path, monkeypatch)
    stage_id = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["paper_trade", "briefing"])
    assert out["ok"] is True
    trade = out["briefing"]["trade"]
    assert trade["sandbox"] == "second"
    assert trade["hard_stop"] is False
    assert trade["live_used"] is False
    assert out["live_opened_by_loop"] is False
    assert rt.kill.tripped is False
    step = next(row for row in out["briefing"]["steps"] if row.get("id") == "trade")
    assert step["sandbox"] == "second"
    assert step["hard_stop"] is False


def test_harness_rollback_does_not_drop_second_sandbox_fills(tmp_path: Path, monkeypatch):
    rt = _paper_runtime(tmp_path, monkeypatch)
    filled = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert filled["fills"]
    ids = [row["id"] for row in rt.db.fetchall("SELECT id FROM orders ORDER BY ts")]
    spec = rt.get_harness("crypto_spot")
    data = spec.to_dict()
    parent = int(spec.version)
    if rt.db.load_harness_snapshot("crypto_spot", parent) is None:
        rt.db.add_harness_snapshot("crypto_spot", parent, data, "seed", None)
    rt.db.add_harness_snapshot("crypto_spot", parent + 1, {**data, "version": parent + 1}, "test", parent)
    rolled = rt.rollback_harness("crypto_spot", parent)
    assert rolled["ok"] is True
    assert [row["id"] for row in rt.db.fetchall("SELECT id FROM orders ORDER BY ts")] == ids
    assert all(row["sandbox"] == "second" for row in rt.db.fetchall("SELECT sandbox FROM orders"))
