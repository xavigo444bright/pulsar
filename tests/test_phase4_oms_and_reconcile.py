"""Phase 4 Batch 4A 专项单测：纸面优先 OMS、组合再平衡、独立对账、滑点漂移与灰度准入体检。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.db import Database
from pulsar.execution import (
    CANARY_MIN_DAYS,
    MainnetLockedError,
    PaperFirstOMS,
    PortfolioRebalancer,
    aggregate_oms_positions,
    deterministic_client_order_id,
    evaluate_canary_readiness,
    reconcile_sleeve,
    slippage_drift_report,
)
from pulsar.markets.paper import PaperBook
from pulsar.markets.sandbox import costs_for
from pulsar.ports.market import Bar
from pulsar.risk.killswitch import KillSwitch
from pulsar.sleeves import SLEEVE_BY_ID


def _bar(
    day_offset: int = 0,
    *,
    open_px: float = 100.0,
    high_px: float = 102.0,
    low_px: float = 98.0,
    close_px: float = 101.0,
    volume: float = 1000.0,
    start: datetime | None = None,
) -> Bar:
    base = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    return Bar(
        ts=base + timedelta(days=day_offset),
        open=float(open_px),
        high=float(high_px),
        low=float(low_px),
        close=float(close_px),
        volume=float(volume),
    )


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        pulsar_db_path=tmp_path / "p4.db",
        pulsar_data_dir=tmp_path,
        pulsar_live=False,
        pulsar_live_confirm="",
        ibkr_enabled=False,
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )


def test_phase4_schema_and_mainnet_hard_lock(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    tables = {
        row["name"]
        for row in db.fetchall("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"oms_orders", "oms_fills", "reconciliation_events"}.issubset(tables)

    oms = PaperFirstOMS(db, settings=settings)
    fill_bar = _bar(1)
    for bad_mode in ("live", "mainnet", "first", "binance_live"):
        with pytest.raises(MainnetLockedError):
            oms.submit_intent(
                sleeve_id="crypto_spot",
                symbol="BTCUSDT",
                side="buy",
                qty_target=1.0,
                fill_bar=fill_bar,
                signal_ts="2026-01-01T00:00:00+00:00",
                venue_mode=bad_mode,
            )

    audits = db.fetchall("SELECT * FROM audit_log WHERE action = 'mainnet_blocked'")
    assert len(audits) == 4
    assert db.list_oms_orders("crypto_spot") == []
    assert db.list_oms_fills("crypto_spot") == []


def test_oms_idempotent_dedup_prevents_double_fill_and_fee(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    oms = PaperFirstOMS(db, settings=settings)
    book = PaperBook("binance_spot", 100_000.0, fee_bps=5.0, mode="sim")
    bar = _bar(1, open_px=100.0, high_px=101.0, low_px=99.5, close_px=100.5, volume=1000.0)

    cid = deterministic_client_order_id(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        signal_ts="2026-01-01T00:00:00+00:00",
        symbol="BTCUSDT",
        side="buy",
        slice_index=0,
    )
    assert cid.startswith("cid_")

    first = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=bar,
        signal_ts="2026-01-01T00:00:00+00:00",
        book=book,
    )
    assert first["ok"] is True
    assert first["deduped"] is False
    assert first["order"]["client_order_id"] == cid
    assert first["order"]["status"] == "filled"
    assert len(first["fills"]) == 1
    cash_after_first = book.cash

    second = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=bar,
        signal_ts="2026-01-01T00:00:00+00:00",
        book=book,
    )
    assert second["ok"] is True
    assert second["deduped"] is True
    assert second["order"]["client_order_id"] == cid
    assert len(second["fills"]) == 1
    assert len(db.list_oms_orders("crypto_spot")) == 1
    assert len(db.list_oms_fills("crypto_spot")) == 1
    assert book.cash == pytest.approx(cash_after_first)


def test_maker_full_partial_cancel_fallback_and_expired_matching(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    oms = PaperFirstOMS(db, settings=settings)
    costs = costs_for(SLEEVE_BY_ID["crypto_spot"])

    # 1) Maker 完全成交：买单微让利 2 bps 挂在 99.98，low=99.90 触达且量在 5% 参与度内
    bar_maker = _bar(1, open_px=100.0, high_px=101.0, low_px=99.90, close_px=100.5, volume=1000.0)
    res_full = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=10.0,
        fill_bar=bar_maker,
        signal_ts="t1",
        order_type="limit_maker",
    )
    assert res_full["order"]["status"] == "filled"
    assert res_full["order"]["qty_filled"] == pytest.approx(10.0)
    assert res_full["fills"][0]["liquidity_role"] == "maker"
    assert res_full["fills"][0]["slippage_bps"] == pytest.approx(0.0)
    assert res_full["fills"][0]["price"] == pytest.approx(100.0 * (1.0 - 2.0 / 10_000.0))
    assert res_full["order"]["realized_cost_bps"] == pytest.approx(costs.commission_bps * 0.4)

    # 2) 低成交量部分成交 + 超时撤单：volume=100 -> 5% 上限 = 5.0 < qty_target=10.0
    bar_thin = _bar(2, open_px=100.0, high_px=101.0, low_px=99.5, close_px=100.2, volume=100.0)
    res_cancel = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=10.0,
        fill_bar=bar_thin,
        signal_ts="t2",
        order_type="limit_maker",
        cancel_unfilled=True,
        fallback_to_taker=False,
    )
    assert res_cancel["order"]["status"] == "cancelled"
    assert res_cancel["order"]["reason"] == "timeout_partial_cancel"
    assert res_cancel["order"]["qty_filled"] == pytest.approx(5.0)
    assert "partial_filled" in res_cancel["order"]["meta"]["lifecycle"]
    assert len(res_cancel["fills"]) == 1

    # 3) 美股部分成交按整股向下取整：volume=70 * 5% = 3.5 -> 3 股
    res_eq_partial = oms.submit_intent(
        sleeve_id="us_equity",
        symbol="SPY",
        side="buy",
        qty_target=8.0,
        fill_bar=_bar(2, open_px=500.0, high_px=502.0, low_px=498.0, close_px=501.0, volume=70.0),
        signal_ts="t2_eq",
        order_type="limit_maker",
        cancel_unfilled=False,
    )
    assert res_eq_partial["order"]["status"] == "partial_filled"
    assert res_eq_partial["order"]["qty_filled"] == pytest.approx(3.0)

    # 4) 部分成交后允许降级 Taker 补齐
    res_fb = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="ETHUSDT",
        side="buy",
        qty_target=10.0,
        fill_bar=bar_thin,
        signal_ts="t3",
        order_type="limit_maker",
        fallback_to_taker=True,
    )
    assert res_fb["order"]["status"] == "filled"
    assert res_fb["order"]["qty_filled"] == pytest.approx(10.0)
    assert [f["liquidity_role"] for f in res_fb["fills"]] == ["maker", "taker"]

    # 5) 价格未触及挂单价 -> expired，零成交不造假价
    bar_miss = _bar(4, open_px=100.0, high_px=103.0, low_px=100.0, close_px=102.0, volume=1000.0)
    res_miss = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=bar_miss,
        signal_ts="t4",
        order_type="limit_maker",
        expire_on_miss=True,
    )
    assert res_miss["order"]["status"] == "expired"
    assert res_miss["order"]["reason"] == "limit_not_touched"
    assert res_miss["order"]["qty_filled"] == 0.0
    assert res_miss["fills"] == []

    # 6) 市价单按 quote_fill 真实滑点与佣金撮合
    res_mkt = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=2.0,
        fill_bar=_bar(5, open_px=100.0, high_px=101.0, low_px=99.0, close_px=100.5, volume=1000.0),
        signal_ts="t5_mkt",
        order_type="market",
    )
    assert res_mkt["order"]["status"] == "filled"
    assert res_mkt["fills"][0]["liquidity_role"] == "taker"
    assert res_mkt["fills"][0]["price"] > 100.0
    assert res_mkt["order"]["realized_cost_bps"] > costs.commission_bps

    summary = oms.status_summary("crypto_spot")
    assert summary["ok"] is True
    assert summary["status_counts"]["filled"] == 3
    assert summary["status_counts"]["cancelled"] == 1
    assert summary["status_counts"]["expired"] == 1
    assert 0.0 < summary["maker_fill_ratio"] < 1.0
    assert summary["venue_touched"] is False
    assert summary["mainnet_opened"] is False


def test_rebalancer_long_only_whole_shares_twap_and_kill_switch(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    kill = KillSwitch()
    oms = PaperFirstOMS(db, settings=settings, kill_switch=kill)
    reb = PortfolioRebalancer(oms)

    # 1) 现货与美股纯多头零卖空；美股整股取整；< 1% 权重漂移跳过；TWAP 拆单
    eq_planned = reb.plan_target_orders(
        sleeve_id="us_equity",
        asteroid_id="ast_eq",
        target_weights={"SPY": 0.20, "QQQ": -0.15, "AAPL": 0.104},
        current_positions={"AAPL": 50.0},  # AAPL 当前权重 50*200/100_000 = 10.0%，差 0.4% < 1%
        prices={"SPY": 500.0, "QQQ": 400.0, "AAPL": 200.0},
        portfolio_equity=100_000.0,
        signal_ts="2026-01-05T00:00:00+00:00",
        min_rebalance_weight=0.01,
        max_slice_notional=8_000.0,
    )
    # QQQ 负权重强制归 0 且无持仓 -> 不卖空；AAPL 差 0.4% < 1% -> 跳过
    # SPY 目标 = 20_000 / 500 = 40 股，每片 <= 8_000/500 = 16 股 -> [16, 16, 8]
    assert all(p["symbol"] == "SPY" for p in eq_planned)
    assert [p["qty_target"] for p in eq_planned] == [16.0, 16.0, 8.0]
    assert all(p["side"] == "buy" for p in eq_planned)
    assert len({p["parent_batch_id"] for p in eq_planned}) == 1
    assert len({p["client_order_id"] for p in eq_planned}) == 3

    # 期货允许做空
    fut_planned = reb.plan_target_orders(
        sleeve_id="us_future",
        asteroid_id="ast_fut",
        target_weights={"MES": -0.10},
        current_positions={},
        prices={"MES": 5000.0},
        portfolio_equity=100_000.0,
        signal_ts="2026-01-05T00:00:00+00:00",
    )
    assert len(fut_planned) == 1
    assert fut_planned[0]["side"] == "sell"

    # 目标权重全平 (0.0) 即使当前仓位不足 1% 阈值也会触发清仓，且 PaperBook + gates 协同对账一致
    book = PaperBook("binance_spot", 100_000.0, fee_bps=5.0, mode="sim")
    reb_out = reb.rebalance_on_bar(
        sleeve_id="crypto_spot",
        asteroid_id="ast_spot",
        target_weights={"BTCUSDT": 0.20, "ETHUSDT": -0.05},
        current_positions={},
        bars_by_symbol={
            "BTCUSDT": _bar(1, open_px=100.0, high_px=101.0, low_px=99.0, close_px=100.5, volume=10_000.0),
            "ETHUSDT": _bar(1, open_px=50.0, high_px=51.0, low_px=49.0, close_px=50.2, volume=10_000.0),
        },
        portfolio_equity=100_000.0,
        signal_ts="2026-01-05T01:00:00+00:00",
        book=book,
    )
    assert reb_out["ok"] is True
    assert reb_out["filled_n"] == 1
    assert reb_out["orders"][0]["symbol"] == "BTCUSDT"
    assert "position_cap" in reb_out["orders"][0]["meta"]["gate_warnings"]
    rec_book = reconcile_sleeve(
        db,
        "crypto_spot",
        reference_positions={p.symbol: p.quantity for p in book.positions()},
        reference_cash=book.cash,
    )
    assert rec_book["status"] == "ok"

    flatten_planned = reb.plan_target_orders(
        sleeve_id="crypto_spot",
        asteroid_id="ast_spot",
        target_weights={},
        current_positions={"BTCUSDT": 4.0},
        prices={"BTCUSDT": 100.0},
        portfolio_equity=100_000.0,
        signal_ts="2026-01-05T02:00:00+00:00",
        min_rebalance_weight=0.01,
    )
    assert len(flatten_planned) == 1
    assert flatten_planned[0]["side"] == "sell"
    assert flatten_planned[0]["qty_target"] == pytest.approx(4.0)

    # 2) KillSwitch 触发时再平衡全拒单
    kill.trip("manual_stop", "spot")
    out = reb.rebalance_on_bar(
        sleeve_id="us_equity",
        asteroid_id="ast_eq",
        target_weights={"SPY": 0.20},
        current_positions={},
        bars_by_symbol={
            "SPY": _bar(1, open_px=500.0, high_px=505.0, low_px=495.0, close_px=502.0, volume=10_000.0)
        },
        portfolio_equity=100_000.0,
        signal_ts="2026-01-06T00:00:00+00:00",
    )
    assert out["ok"] is False
    assert out["reason"] == "kill_switch_tripped"
    assert out["rejected_n"] == 1
    assert out["fills"] == []
    assert out["orders"][0]["status"] == "rejected"
    assert out["venue_touched"] is False
    assert out["mainnet_opened"] is False


def test_reconciler_ok_warning_critical_and_optional_kill(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    kill = KillSwitch()
    oms = PaperFirstOMS(db, settings=settings, kill_switch=kill)

    bar = _bar(1, open_px=100.0, high_px=102.0, low_px=99.0, close_px=101.0, volume=10_000.0)
    res = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=10.0,
        fill_bar=bar,
        signal_ts="t_rec",
        order_type="limit_maker",
    )
    assert res["order"]["status"] == "filled"

    agg = aggregate_oms_positions(db, "crypto_spot")
    assert agg["positions"] == {"BTCUSDT": pytest.approx(10.0)}
    exact_cash = 100_000.0 + agg["cash_delta"]

    # 1) 一致 -> ok
    rec_ok = reconcile_sleeve(
        db,
        "crypto_spot",
        reference_positions={"BTCUSDT": 10.0},
        reference_cash=exact_cash,
    )
    assert rec_ok["status"] == "ok"
    assert rec_ok["discrepancies"] == []
    assert rec_ok["ledger_modified"] is False

    # 2) 轻微偏差（同向 0.5% 数量差、0.3% 现金差）-> drift_warning
    rec_warn = reconcile_sleeve(
        db,
        "crypto_spot",
        reference_positions={"BTCUSDT": 10.05},
        reference_cash=exact_cash * 1.003,
    )
    assert rec_warn["status"] == "drift_warning"
    assert rec_warn["kill_tripped"] is False
    assert not kill.tripped

    # 3) 严重偏差（方向反转 + 现金差 > 1%）-> drift_critical，默认不自动强停机，也不篡改账本
    rec_crit_default = reconcile_sleeve(
        db,
        "crypto_spot",
        reference_positions={"BTCUSDT": -10.0},
        reference_cash=exact_cash * 1.05,
        kill_switch=kill,
    )
    assert rec_crit_default["status"] == "drift_critical"
    assert rec_crit_default["kill_tripped"] is False
    assert not kill.tripped
    assert aggregate_oms_positions(db, "crypto_spot")["positions"] == {
        "BTCUSDT": pytest.approx(10.0)
    }

    # 4) 显式允许触发停机时，精确触发 KillSwitch
    rec_crit_trip = reconcile_sleeve(
        db,
        "crypto_spot",
        reference_positions={"BTCUSDT": -10.0},
        reference_cash=exact_cash * 1.05,
        trip_kill_on_critical=True,
        kill_switch=kill,
    )
    assert rec_crit_trip["status"] == "drift_critical"
    assert rec_crit_trip["kill_tripped"] is True
    assert kill.tripped is True
    assert len(db.list_reconciliation_events("crypto_spot")) == 4


def test_slippage_drift_report_alerts_at_1_8x(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)

    # 样本不足不误报
    empty_rep = slippage_drift_report(db, "crypto_spot")
    assert empty_rep["status"] == "insufficient_samples"
    assert empty_rep["cost_model_alert"] is False

    # 写入 12 笔实测磨损达预期 1.8x 的成交
    expected_bps = 10.0
    for i in range(12):
        cid = f"cid_drift_{i}"
        db.upsert_oms_order(
            client_order_id=cid,
            sleeve_id="crypto_spot",
            symbol="BTCUSDT",
            side="buy",
            order_type="market",
            qty_target=1.0,
            qty_filled=1.0,
            expected_mid=100.0,
            expected_cost_bps=expected_bps,
            realized_cost_bps=18.0,
            status="filled",
        )
        # fee = 5 bps (0.05 on notional 100), slippage = 13 bps -> total 18 bps = 1.8x
        db.add_oms_fill(
            fill_id=f"fill_drift_{i}",
            client_order_id=cid,
            sleeve_id="crypto_spot",
            symbol="BTCUSDT",
            side="buy",
            quantity=1.0,
            price=100.0,
            fee=0.05,
            liquidity_role="taker",
            slippage_bps=13.0,
            fill_ts=f"2026-01-{i + 1:02d}T00:00:00+00:00",
        )

    rep = slippage_drift_report(db, "crypto_spot", min_samples=10, alert_ratio=1.5)
    assert rep["sufficient_samples"] is True
    assert rep["drift_ratio"] == pytest.approx(1.8)
    assert rep["cost_model_alert"] is True
    assert rep["status"] == "drift_alert"


def _seed_forward_fills(
    db: Database,
    *,
    sleeve_id: str,
    symbol: str,
    days: int,
    start: datetime | None = None,
) -> None:
    base = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(days):
        ts = base + timedelta(days=i)
        cid_buy = f"cid_{sleeve_id}_b_{i}"
        cid_sell = f"cid_{sleeve_id}_s_{i}"
        buy_px = 100.0 + (i % 5) * 0.2
        sell_px = buy_px * (1.008 + (i % 3) * 0.002)
        for cid, side, px in ((cid_buy, "buy", buy_px), (cid_sell, "sell", sell_px)):
            db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id=sleeve_id,
                symbol=symbol,
                side=side,
                order_type="limit_maker",
                qty_target=5.0,
                qty_filled=5.0,
                expected_mid=px,
                expected_cost_bps=10.0,
                realized_cost_bps=2.0,
                status="filled",
            )
            db.add_oms_fill(
                fill_id=f"fill_{cid}",
                client_order_id=cid,
                sleeve_id=sleeve_id,
                symbol=symbol,
                side=side,
                quantity=5.0,
                price=px,
                fee=0.01,
                liquidity_role="maker",
                slippage_bps=0.0,
                fill_ts=(ts + timedelta(hours=1 if side == "sell" else 0)).isoformat(),
            )


def test_evaluate_canary_readiness_gates_and_ready_state(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    kill = KillSwitch()

    # 1) 仅 5 天数据 -> ready=False
    _seed_forward_fills(db, sleeve_id="crypto_spot", symbol="BTCUSDT", days=5)
    short_check = evaluate_canary_readiness(
        db,
        "crypto_spot",
        canary_alloc_pct=0.02,
        kill_switch=kill,
    )
    assert short_check["ready"] is False
    assert short_check["total_checks_n"] == 6
    assert short_check["mainnet_auto_open"] is False
    by_id = {c["id"]: c for c in short_check["checks"]}
    assert by_id["forward_days"]["passed"] is False

    # 2) 补齐到 30 天正向收益 -> 6/6 全达标 -> ready=True，但绝不开主网
    _seed_forward_fills(
        db,
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        days=CANARY_MIN_DAYS["crypto_spot"],
    )
    ready_check = evaluate_canary_readiness(
        db,
        "crypto_spot",
        canary_alloc_pct=0.02,
        kill_switch=kill,
    )
    assert ready_check["ready"] is True
    assert ready_check["passed_checks_n"] == 6
    assert ready_check["mainnet_auto_open"] is False
    assert ready_check["requires_offline_human_dual_switch"] is True
    assert ready_check["net_return"] > 0
    assert ready_check["net_sharpe"] > 0

    # 3) 灰度比例超限 (10% > 5%) -> ready=False
    over_cap = evaluate_canary_readiness(
        db,
        "crypto_spot",
        canary_alloc_pct=0.10,
        kill_switch=kill,
    )
    assert over_cap["ready"] is False
    assert {c["id"]: c for c in over_cap["checks"]}["canary_cap_bound"]["passed"] is False

    # 4) 存在未解 drift_critical -> ready=False
    db.add_reconciliation_event(
        event_id="rec_bad",
        sleeve_id="crypto_spot",
        status="drift_critical",
        local_cash=100_000.0,
        ref_cash=90_000.0,
        cash_diff_pct=0.10,
        max_qty_diff=1.0,
        discrepancies=[{"kind": "cash_drift_critical"}],
        kill_tripped=False,
    )
    dirty_check = evaluate_canary_readiness(
        db,
        "crypto_spot",
        canary_alloc_pct=0.02,
        kill_switch=kill,
    )
    assert dirty_check["ready"] is False
    assert {c["id"]: c for c in dirty_check["checks"]}["reconciliation_clean"]["passed"] is False

    # 5) 美股至少需 60 交易日
    _seed_forward_fills(db, sleeve_id="us_equity", symbol="SPY", days=60)
    eq_ready = evaluate_canary_readiness(
        db,
        "us_equity",
        canary_alloc_pct=0.03,
        kill_switch=kill,
    )
    assert eq_ready["ready"] is True
    assert eq_ready["forward_days"] >= 60
    assert eq_ready["mainnet_auto_open"] is False


def test_rebalancer_blocks_mainnet_even_on_empty_plan(tmp_path: Path):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    oms = PaperFirstOMS(db, settings=settings)
    reb = PortfolioRebalancer(oms)

    with pytest.raises(MainnetLockedError):
        reb.rebalance_on_bar(
            sleeve_id="crypto_spot",
            asteroid_id="ast_seed",
            target_weights={},
            current_positions={},
            bars_by_symbol={},
            portfolio_equity=100_000.0,
            signal_ts="2026-01-02T00:00:00+00:00",
            venue_mode="live",
        )

    with pytest.raises(MainnetLockedError):
        reb.rebalance_on_bar(
            sleeve_id="crypto_spot",
            asteroid_id="ast_seed",
            target_weights={"BTCUSDT": 0.0},
            current_positions={},
            bars_by_symbol={"BTCUSDT": _bar(1)},
            portfolio_equity=100_000.0,
            signal_ts="2026-01-02T00:00:00+00:00",
            venue_mode="mainnet",
        )

    audits = db.fetchall("SELECT * FROM audit_log WHERE action = 'mainnet_blocked' ORDER BY id ASC")
    assert len(audits) == 2
    first_detail = json.loads(audits[0]["payload"])
    assert first_detail["venue_mode"] == "live"
    assert first_detail["sleeve_id"] == "crypto_spot"
    assert db.list_oms_orders("crypto_spot") == []
    assert db.list_oms_fills("crypto_spot") == []


def test_submitted_awaiting_bar_order_advances_on_bar_once_and_records_reject_lifecycle(
    tmp_path: Path,
):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    kill = KillSwitch()
    oms = PaperFirstOMS(db, settings=settings, kill_switch=kill)
    book = PaperBook("binance_spot", 100_000.0, fee_bps=5.0, mode="sim")
    bar = _bar(1, open_px=100.0, high_px=101.0, low_px=99.5, close_px=100.5, volume=1000.0)

    # 1) 无 fill_bar 落为 submitted (awaiting_bar)
    wait_res = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=None,
        signal_ts="2026-01-03T00:00:00+00:00",
        book=book,
        meta={"note": "queued", "tag": "v1"},
    )
    assert wait_res["ok"] is True
    assert wait_res["deduped"] is False
    assert wait_res["order"]["status"] == "submitted"
    assert wait_res["order"]["reason"] == "awaiting_bar"
    assert wait_res["order"]["meta"]["lifecycle"] == ["created", "submitted"]
    assert wait_res["fills"] == []
    assert book.cash == pytest.approx(100_000.0)

    # 2) 仍无 fill_bar 重提交保持幂等去重
    wait_dup = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=None,
        signal_ts="2026-01-03T00:00:00+00:00",
        book=book,
    )
    assert wait_dup["ok"] is True
    assert wait_dup["deduped"] is True
    assert wait_dup["order"]["status"] == "submitted"
    assert wait_dup["fills"] == []

    # 3) 到 bar 后推进撮合：保留基底 meta 与原目标数量，PaperBook 只更新 1 次
    fill_res = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=99.0,
        fill_bar=bar,
        signal_ts="2026-01-03T00:00:00+00:00",
        book=book,
        meta={"tag": "v2", "venue_touched": True, "mainnet_opened": True},
    )
    assert fill_res["ok"] is True
    assert fill_res["deduped"] is False
    assert fill_res["order"]["status"] == "filled"
    assert fill_res["order"]["qty_target"] == pytest.approx(5.0)
    assert fill_res["order"]["qty_filled"] == pytest.approx(5.0)
    assert fill_res["order"]["meta"]["note"] == "queued"
    assert fill_res["order"]["meta"]["tag"] == "v2"
    assert fill_res["order"]["meta"]["venue_touched"] is False
    assert fill_res["order"]["meta"]["mainnet_opened"] is False
    assert fill_res["order"]["meta"]["lifecycle"] == ["created", "submitted", "filled"]
    assert len(fill_res["fills"]) == 1
    assert len(db.list_oms_orders("crypto_spot")) == 1
    assert len(db.list_oms_fills("crypto_spot")) == 1
    cash_after_fill = book.cash
    pos_after_fill = {p.symbol: p.quantity for p in book.positions()}["BTCUSDT"]
    assert cash_after_fill < 100_000.0
    assert pos_after_fill == pytest.approx(5.0)

    # 4) 已成交后再次提交严格去重，不重复扣费或更新 PaperBook
    post_dup = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="BTCUSDT",
        side="buy",
        qty_target=5.0,
        fill_bar=bar,
        signal_ts="2026-01-03T00:00:00+00:00",
        book=book,
    )
    assert post_dup["ok"] is True
    assert post_dup["deduped"] is True
    assert post_dup["order"]["status"] == "filled"
    assert len(post_dup["fills"]) == 1
    assert book.cash == pytest.approx(cash_after_fill)
    assert {p.symbol: p.quantity for p in book.positions()}["BTCUSDT"] == pytest.approx(pos_after_fill)

    # 5) 挂起委托在推进时若遇停机开关触发，生命周期记录 created -> submitted -> rejected
    sub_rej = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="ETHUSDT",
        side="buy",
        qty_target=2.0,
        fill_bar=None,
        signal_ts="2026-01-04T00:00:00+00:00",
    )
    assert sub_rej["order"]["status"] == "submitted"
    kill.trip("unit_test_trip", "crypto_spot")
    adv_rej = oms.submit_intent(
        sleeve_id="crypto_spot",
        asteroid_id="ast_seed",
        symbol="ETHUSDT",
        side="buy",
        qty_target=2.0,
        fill_bar=bar,
        signal_ts="2026-01-04T00:00:00+00:00",
    )
    assert adv_rej["ok"] is False
    assert adv_rej["deduped"] is False
    assert adv_rej["order"]["status"] == "rejected"
    assert adv_rej["order"]["meta"]["lifecycle"] == ["created", "submitted", "rejected"]
    assert adv_rej["fills"] == []


def test_status_summary_isolates_recent_order_window_and_returns_none_without_fills(
    tmp_path: Path,
):
    settings = _settings(tmp_path)
    db = Database(settings.pulsar_db_path)
    kill = KillSwitch()
    oms = PaperFirstOMS(db, settings=settings, kill_switch=kill)
    bar = _bar(1, open_px=100.0, high_px=101.0, low_px=99.5, close_px=100.5, volume=1000.0)

    # 空窗口：fills_n == 0 且 maker_fill_ratio is None
    empty_summary = oms.status_summary("crypto_spot", limit=2)
    assert empty_summary["orders_n"] == 0
    assert empty_summary["fills_n"] == 0
    assert empty_summary["maker_fill_ratio"] is None

    # 先成交 1 笔，再触发停机连续拒单 2 笔
    filled = oms.submit_intent(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        side="buy",
        qty_target=3.0,
        fill_bar=bar,
        signal_ts="t_win_0",
    )
    assert filled["order"]["status"] == "filled"

    kill.trip("window_isolation", "crypto_spot")
    for ts in ("t_win_1", "t_win_2"):
        rej = oms.submit_intent(
            sleeve_id="crypto_spot",
            symbol="BTCUSDT",
            side="buy",
            qty_target=3.0,
            fill_bar=bar,
            signal_ts=ts,
        )
        assert rej["order"]["status"] == "rejected"

    win = oms.status_summary("crypto_spot", limit=2)
    assert win["orders_n"] == 2
    assert win["status_counts"]["rejected"] == 2
    assert win["status_counts"]["filled"] == 0
    assert win["fills_n"] == 0
    assert win["maker_fill_ratio"] is None
