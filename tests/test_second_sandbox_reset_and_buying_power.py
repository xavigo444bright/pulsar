from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS, accept_agenda
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    group_rules_block,
    select_active_groups,
)
from pulsar.agents.pulse import TOOLS, PulseAgent
from pulsar.api.app import create_app
from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.decision.rules import is_model_connection_query
from pulsar.llm import LlmEndpoint
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.sandbox import costs_for
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.fills import affordable_lot_qty
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import dump_spec, walk_intents
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVE_BY_ID

ET = ZoneInfo("America/New_York")
US_AID = "ast_rsi14_mr_us_equity"
BTC_AID = "ast_rsi14_mr_crypto_spot"


def _runtime(tmp_path: Path, **extra):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _daily(start: date, n: int, close: float) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = float(close) + (i % 3)
        bars.append(Bar(ts=ts, open=px, high=px + 1.0, low=max(0.5, px - 1.0), close=px, volume=10_000.0))
    return bars


def _minute(ts: datetime, open_px: float, close_px: float) -> Bar:
    return Bar(
        ts=ts,
        open=float(open_px),
        high=max(open_px, close_px) + 1.0,
        low=max(0.5, min(open_px, close_px) - 1.0),
        close=float(close_px),
        volume=10_000.0,
    )


def _seed_reset_scenario(rt) -> None:
    rt.ensure_seed_asteroids()
    us_spec = spec_by_id("rsi14_mr")
    assert us_spec is not None
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        US_AID,
        "rsi14_mr",
        "us_equity",
        {
            "legs": [dump_spec(us_spec)],
            "minute_replay": {"started": True, "done": True, "dropped_ids": ["old-daily-1"], "note": "keep"},
        },
        "2026-11-10T00:00:00+00:00",
    )
    rt.db.update_sandbox_replay(US_AID, "2026-11-15T00:00:00+00:00", {"BRK-A": {"side": "buy", "qty": 1}})
    rt.db.upsert_sandbox_freeze(
        BTC_AID,
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(us_spec)]},
        "2026-11-10T00:00:00+00:00",
    )
    rt.db.update_sandbox_replay(BTC_AID, "2026-11-15T00:00:00+00:00", {"BTCUSDT": {"side": "buy", "qty": 0.01}})
    # 非第二沙箱历史订单（sandbox='research'）必须保留
    rt.db.add_order(
        {
            "id": "us-pre-freeze",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1.0,
            "price": 400.0,
            "fee": 0.04,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": US_AID,
            "tape": "ibkr_stored",
            "ts": "2026-11-01T00:00:00+00:00",
            "sandbox": "research",
        }
    )
    # 目标美股异常第二沙箱成交（sandbox='second'）应被归档并清空
    rt.db.add_order(
        {
            "id": "us-bad-brka",
            "market_id": "ibkr_equity",
            "symbol": "BRK-A",
            "side": "buy",
            "quantity": 1.0,
            "price": 875_000.0,
            "fee": 87.5,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": US_AID,
            "tape": "ibkr_stored",
            "ts": "2026-11-12T00:00:00+00:00",
            "sandbox": "second",
        }
    )
    # 其他资产线（BTC）第二沙箱成交毫发无损
    rt.db.add_order(
        {
            "id": "btc-second-keep",
            "market_id": "binance_spot",
            "symbol": "BTCUSDT",
            "side": "buy",
            "quantity": 0.01,
            "price": 90_000.0,
            "fee": 0.45,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "asteroid_id": BTC_AID,
            "tape": "binance_public",
            "ts": "2026-11-12T00:00:00+00:00",
            "sandbox": "second",
        }
    )
    # 研究评估与回测记录毫发无损
    rt.db.add_evaluation(
        "rsi14_mr",
        "us_equity",
        "ibkr_equity",
        "SPY",
        {"sharpe": 1.2, "holdout_sharpe": 0.9},
        True,
        run_id="run_keep",
    )
    rt.db.add_asteroid_backtest(
        "bt_keep",
        US_AID,
        "us_equity",
        ["rsi14_mr"],
        "conservative",
        {"sharpe": 1.1},
        ["ok"],
        True,
    )
    rt.restore_paper_books()


def test_affordable_lot_qty_and_walk_intents_cash_cap():
    assert affordable_lot_qty("us_equity", 1_000.0, 875_000.0, available_cash=100_000.0) == 0.0
    assert affordable_lot_qty("us_equity", 1_000_000.0, 875_000.0, available_cash=100_000.0) == 0.0
    assert affordable_lot_qty("us_equity_short", 1_000.0, 875_000.0, available_cash=100_000.0) == 0.0
    assert affordable_lot_qty("us_equity", 1_000.0, 400.0, available_cash=100_000.0) == 2.0
    assert affordable_lot_qty("us_equity", 1_000.0, 400.0, available_cash=500.0) == 1.0
    assert affordable_lot_qty("us_equity", 1_000.0, 0.0, available_cash=100_000.0) == 0.0
    assert affordable_lot_qty("us_equity", 0.0, 100.0, available_cash=100_000.0) == 0.0
    assert affordable_lot_qty("crypto_spot", 10.0, 100_000.0, available_cash=10.0, min_qty=0.001) == 0.0
    assert affordable_lot_qty("crypto_spot", 500.0, 100_000.0, available_cash=500.0, min_qty=0.001) == 0.005

    # 保守 $100k 账户（单票 5% 上限 $5,000）：$650 SPY 可买 1 股，$5,500 / BRK-A 与现金不足均跳过
    assert (
        affordable_lot_qty(
            "us_equity",
            500.0,
            650.0,
            available_cash=100_000.0,
            max_order_notional=5_000.0,
        )
        == 1.0
    )
    assert (
        affordable_lot_qty(
            "us_equity",
            500.0,
            5_500.0,
            available_cash=100_000.0,
            max_order_notional=5_000.0,
        )
        == 0.0
    )
    assert (
        affordable_lot_qty(
            "us_equity",
            500.0,
            875_000.0,
            available_cash=100_000.0,
            max_order_notional=5_000.0,
        )
        == 0.0
    )
    assert (
        affordable_lot_qty(
            "us_equity",
            500.0,
            650.0,
            available_cash=400.0,
            max_order_notional=5_000.0,
        )
        == 0.0
    )

    costs = costs_for(SLEEVE_BY_ID["us_equity"])
    # 1) 预算 1000 但开盘价 875000 且现金 100000 -> 买单直接跳过
    brka_bars = _daily(date(2026, 1, 1), 6, close=875_000.0)
    intents, _pending, _last = walk_intents(
        brka_bars,
        symbol="BRK-A",
        cutoff=brka_bars[1].ts.isoformat(),
        last_replay=None,
        pending=None,
        signal_fn=lambda _prefix: 1.0,
        asset_class="us_equity",
        costs=costs,
        current_qty=0.0,
        unit=1.0,
        available_cash=100_000.0,
        cash_cap=True,
    )
    assert intents == []

    # 2) 现金仅够买 1 股（价格 400，现金 600，计划买 2 股）-> 自动向下缩量到 1 股且不透支
    spy_bars = _daily(date(2026, 1, 1), 6, close=400.0)
    shrunk, _p, _l = walk_intents(
        spy_bars,
        symbol="SPY",
        cutoff=spy_bars[1].ts.isoformat(),
        last_replay=None,
        pending=None,
        signal_fn=lambda _prefix: 1.0,
        asset_class="us_equity",
        costs=costs,
        current_qty=0.0,
        unit=2.0,
        available_cash=600.0,
        cash_cap=True,
    )
    assert len(shrunk) == 1
    assert shrunk[0].side == "buy"
    assert shrunk[0].quantity == 1.0
    fee = shrunk[0].quantity * shrunk[0].quote.price * costs.commission_bps / 10_000.0
    assert shrunk[0].quantity * shrunk[0].quote.price + fee <= 600.0

    # 3) 现金为 0 且 unit=0 时，已有持仓仍可正常卖出平仓
    exits, _p2, _l2 = walk_intents(
        spy_bars,
        symbol="SPY",
        cutoff=spy_bars[1].ts.isoformat(),
        last_replay=None,
        pending=None,
        signal_fn=lambda _prefix: 0.0,
        asset_class="us_equity",
        costs=costs,
        current_qty=3.0,
        unit=0.0,
        available_cash=0.0,
        cash_cap=True,
    )
    assert len(exits) == 1
    assert exits[0].side == "sell"
    assert exits[0].quantity == 3.0


def test_brka_875k_skipped_in_daily_and_minute_replay_and_cash_never_negative(tmp_path: Path, monkeypatch):
    daily_brka = _daily(date(2021, 11, 16), 1827, close=875_000.0)
    daily_spy = _daily(date(2021, 11, 16), 1827, close=400.0)
    TapeStore(tmp_path, "ibkr_equity").save("BRK-A", "1d", daily_brka, tape="ibkr")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily_spy, tape="ibkr")

    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    cutoff = daily_brka[-4].ts
    rt.db.upsert_sandbox_freeze(
        US_AID,
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)], "style": "conservative"},
        cutoff.isoformat(),
    )
    monkeypatch.setattr(rt, "_paper_symbols", lambda sleeve_id, legs: ["BRK-A", "SPY"])
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda s, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)

    # 1) 日线推进：BRK-A（$875,000）被跳过，SPY（$400）按整股买入，现金绝不为负
    out = rt.advance_second_sandbox(asteroid_id=US_AID)
    assert out["ok"] is True
    assert not any(row["symbol"] == "BRK-A" for row in out["fills"])
    assert any(row["symbol"] == "SPY" and row["side"] == "buy" and row["quantity"] == 1.0 for row in out["fills"])
    book = rt.markets.book_for("ibkr_equity")
    assert book.cash >= 0.0
    pub = next(row for row in rt.sandbox_public()["freezes"] if row["asteroid_id"] == US_AID)
    assert float(pub["cash"]) >= 0.0

    # 2) 分钟重放：遇到 BRK-A（$875,000）同样跳过且现金永不变负
    rt2_dir = tmp_path / "minute_case"
    rt2_dir.mkdir()
    TapeStore(rt2_dir, "ibkr_equity").save("BRK-A", "1d", daily_brka, tape="ibkr")
    rt2 = _runtime(rt2_dir)
    rt2.ensure_seed_asteroids()
    rt2.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt2.db.upsert_sandbox_freeze(
        US_AID,
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)], "style": "conservative"},
        daily_brka[-1].ts.isoformat(),
    )
    sig_ts = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    minutes = [
        _minute(sig_ts, 875_000.0, 875_000.0),
        _minute(sig_ts + timedelta(minutes=1), 875_000.0, 875_000.0),
        _minute(sig_ts + timedelta(minutes=2), 875_000.0, 875_000.0),
    ]
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda s, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    rep = rt2.replay_frozen_execution(
        asteroid_id=US_AID,
        now=datetime(2026, 12, 1, 10, 33, 20, tzinfo=ET),
        fetch=lambda symbol, *, timeframe, since, end: minutes,
    )
    assert rep["ok"] is True
    assert rep["fills"] == []
    assert rt2.markets.book_for("ibkr_equity").cash == 100_000.0

    # 3) 多标的同轮实时扣减现金：现金仅够买 1 只 $400 股票时，第二只不重复花费同一份现金
    rt3_dir = tmp_path / "multi_cap"
    rt3_dir.mkdir()
    TapeStore(rt3_dir, "ibkr_equity").save("AAA", "1d", daily_spy, tape="ibkr")
    TapeStore(rt3_dir, "ibkr_equity").save("BBB", "1d", daily_spy, tape="ibkr")
    rt3 = _runtime(rt3_dir, starting_cash=500.0)
    rt3.ensure_seed_asteroids()
    rt3.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt3.patch_asteroid(US_AID, {"style": "aggressive"})
    rt3.db.upsert_sandbox_freeze(
        US_AID,
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)], "style": "aggressive"},
        cutoff.isoformat(),
    )
    monkeypatch.setattr(rt3, "_paper_symbols", lambda sleeve_id, legs: ["AAA", "BBB"])
    # 提高单笔名义预算以确保两只都想买 1 股，而总现金 500 只够买 1 股
    monkeypatch.setattr("pulsar.runtime.SLICE_PCT", 0.9)
    out3 = rt3.advance_second_sandbox(asteroid_id=US_AID)
    assert len(out3["fills"]) == 1
    assert rt3.markets.book_for("ibkr_equity").cash >= 0.0

    # 4) 缩量买单（unit=10，但现金仅够买 2 股，2 <= 10 * 0.25）必须完整落账 2 股、绝不被 order_slices 静默丢弃
    rt4_dir = tmp_path / "shrunk_slice"
    rt4_dir.mkdir()
    daily_50 = _daily(date(2021, 11, 16), 1827, close=50.0)
    TapeStore(rt4_dir, "ibkr_equity").save("LOWPX", "1d", daily_50, tape="ibkr")
    rt4 = _runtime(rt4_dir, starting_cash=100_000.0)
    rt4.ensure_seed_asteroids()
    rt4.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt4.db.upsert_sandbox_freeze(
        US_AID,
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)], "style": "conservative"},
        daily_50[-4].ts.isoformat(),
    )
    # 预先消耗掉大部分现金，只留下 120 美元（按 $50 价格可买 2 股，但 unit=10，2 <= 10 * 0.25）
    rt4.db.add_order(
        {
            "id": "pre-drain",
            "market_id": "ibkr_equity",
            "symbol": "OTHER",
            "side": "buy",
            "quantity": 998.8,
            "price": 100.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": US_AID,
            "tape": "ibkr_stored",
            "ts": "2026-10-01T00:00:00+00:00",
            "sandbox": "research",
        }
    )
    rt4.restore_paper_books()
    # 模拟计划目标 unit=10 股，而现金仅够买 2 股（walk_intents 触发缩量至 2 股，2 <= 10 * 0.25）
    monkeypatch.setattr("pulsar.runtime.affordable_lot_qty", lambda *_a, **_k: 10.0)
    monkeypatch.setattr(rt4, "_paper_symbols", lambda sleeve_id, legs: ["LOWPX"])
    out4 = rt4.advance_second_sandbox(asteroid_id=US_AID)
    lowpx_buys = [row for row in out4["fills"] if row["symbol"] == "LOWPX" and row["side"] == "buy"]
    assert lowpx_buys
    assert sum(float(row["quantity"]) for row in lowpx_buys) == 2.0
    assert rt4.markets.book_for("ibkr_equity").cash >= 0.0


def test_sandbox_reset_propose_auth_guards_archive_sha256_and_isolation(tmp_path: Path):
    rt = _runtime(tmp_path)
    _seed_reset_scenario(rt)
    assert rt.markets.book_for("ibkr_equity").cash < 0.0

    # 1) propose_sandbox_reset 零删除
    prop = rt.propose_sandbox_reset(sleeve_id="us_equity", reason="BRK-A 历史异常成交需清理")
    assert prop["ok"] is True
    assert prop["deleted_orders"] == 0
    assert prop["requires_human"] is True
    assert prop["preview"]["order_count"] == 1
    assert prop["preview"]["target_asteroids"] == [US_AID]
    pid = prop["proposal"]["id"]
    assert rt.db.fetchone("SELECT id FROM orders WHERE id = 'us-bad-brka'") is not None

    # 2) 未授权 / 外环 / 定时 / worker 全部被拒
    unauth = rt.grant_sandbox_reset(proposal_id=pid, user_text="看一下情况", confirmed=False, origin="pulse")
    assert unauth["ok"] is False
    assert unauth["reason"] == "grant_requires_explicit_user_request"

    for bad_origin in ("self_improve", "worker", "schedule"):
        denied = rt.grant_sandbox_reset(proposal_id=pid, user_text="准许重置", confirmed=True, origin=bad_origin)
        assert denied["ok"] is False
        assert denied["reason"] == "forbidden_origin"

    rt._in_worker = True
    try:
        w_denied = rt.pulse_dispatch("grant_sandbox_reset", {"proposal_id": pid}, "准许重置模拟账", None)
        assert w_denied["ok"] is False
        assert w_denied["reason"] == "worker_forbidden"
    finally:
        rt._in_worker = False

    # 3) 脉冲人工准许后执行：归档 JSON + SHA-256 + audit_log + 精准清理 + 内存账本复原
    granted = rt.pulse_dispatch("grant_sandbox_reset", {"proposal_id": pid}, "我确认重置模拟账", None)
    assert granted["ok"] is True
    assert granted["deleted_orders"] == 1
    assert granted["archived_orders"] == 1
    assert granted["venue_touched"] is False
    assert granted["live_enabled"] is False
    archive_path = Path(granted["archive_path"])
    assert archive_path.exists()
    assert archive_path.parent == tmp_path / "sandbox_resets"

    doc = json.loads(archive_path.read_text(encoding="utf-8"))
    saved_sha = doc.pop("sha256")
    recomputed = hashlib.sha256(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    assert saved_sha == granted["sha256"] == recomputed
    assert doc["order_count"] == 1
    assert doc["orders"][0]["id"] == "us-bad-brka"

    audit = rt.db.fetchone(
        "SELECT actor, action, payload FROM audit_log WHERE actor = 'sandbox' AND action = 'sandbox_reset' ORDER BY id DESC LIMIT 1"
    )
    assert audit is not None
    audit_payload = json.loads(audit["payload"])
    assert audit_payload["reset_id"] == granted["reset_id"]
    assert audit_payload["sha256"] == saved_sha
    assert audit_payload["order_count"] == 1

    # 仅清除目标 sandbox='second'；冻结前旧单、BTC 第二沙箱单、研究回测全部完好
    assert rt.db.fetchone("SELECT id FROM orders WHERE id = 'us-bad-brka'") is None
    assert rt.db.fetchone("SELECT id FROM orders WHERE id = 'us-pre-freeze'") is not None
    assert rt.db.fetchone("SELECT id FROM orders WHERE id = 'btc-second-keep'") is not None
    assert rt.db.fetchone("SELECT id FROM evaluations WHERE run_id = 'run_keep'") is not None
    assert rt.db.fetchone("SELECT id FROM asteroid_backtests WHERE id = 'bt_keep'") is not None

    # 回放游标与旧 minute_replay 元信息复原，BTC 游标不受影响，内存账本现金恢复为正
    us_freeze = rt.db.get_sandbox_freeze(US_AID)
    btc_freeze = rt.db.get_sandbox_freeze(BTC_AID)
    assert us_freeze is not None and us_freeze["last_replay_ts"] is None and us_freeze["pending"] is None
    mr_after = (us_freeze.get("spec") or {}).get("minute_replay") or {}
    assert "started" not in mr_after and "done" not in mr_after and "dropped_ids" not in mr_after
    assert btc_freeze is not None and btc_freeze["last_replay_ts"] == "2026-11-15T00:00:00+00:00"
    assert abs(rt.markets.book_for("ibkr_equity").cash - (100_000.0 - 400.04)) < 1e-6

    # 提案已置为 granted，不可重复执行
    prop_after = rt.db.get_sandbox_reset_proposal(pid)
    assert prop_after is not None and prop_after["status"] == "granted"
    assert prop_after["archive_sha256"] == saved_sha
    again = rt.grant_sandbox_reset(proposal_id=pid, user_text="确认重置", confirmed=True, origin="pulse")
    assert again["ok"] is False
    assert again["reason"] == "proposal_not_pending"


def test_sandbox_reset_api_and_cli(tmp_path: Path, monkeypatch):
    # 1) API POST /v1/sandbox/reset
    api_dir = tmp_path / "api_case"
    api_dir.mkdir()
    rt = _runtime(api_dir)
    _seed_reset_scenario(rt)
    app = create_app(rt)
    client = TestClient(app)

    preview = client.post("/v1/sandbox/reset", json={"sleeve_id": "us_equity", "reason": "预览测试"})
    assert preview.status_code == 200
    p_body = preview.json()
    assert p_body["ok"] is False
    assert p_body["reason"] == "confirmation_required"
    assert p_body["deleted_orders"] == 0
    assert p_body["preview"]["order_count"] == 1

    no_reason = client.post("/v1/sandbox/reset", json={"sleeve_id": "us_equity", "confirmed": True, "reason": ""})
    assert no_reason.status_code == 200
    assert no_reason.json()["reason"] == "reason_required"

    done = client.post(
        "/v1/sandbox/reset",
        json={"sleeve_id": "us_equity", "confirmed": True, "reason": "清理异常模拟单"},
    )
    assert done.status_code == 200
    d_body = done.json()
    assert d_body["ok"] is True
    assert d_body["deleted_orders"] == 1
    assert Path(d_body["archive_path"]).exists()
    assert rt.db.fetchone("SELECT id FROM orders WHERE id = 'us-bad-brka'") is None

    # 2) CLI `pulsar sandbox reset`
    cli_dir = tmp_path / "cli_case"
    cli_dir.mkdir()
    cli_settings = Settings(
        pulsar_db_path=cli_dir / "p.db",
        pulsar_data_dir=cli_dir,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    rt_cli = build_runtime(cli_settings, db_path=cli_settings.pulsar_db_path)
    _seed_reset_scenario(rt_cli)
    monkeypatch.setattr("pulsar.cli.get_settings", lambda: cli_settings)
    runner = CliRunner()

    r_prev = runner.invoke(cli_app, ["sandbox", "reset", "--sleeve", "us_equity", "--reason", "仅预览"])
    assert r_prev.exit_code == 0, r_prev.output
    j_prev = json.loads(r_prev.output)
    assert j_prev["ok"] is False
    assert j_prev["reason"] == "confirmation_required"
    assert j_prev["deleted_orders"] == 0

    r_exec = runner.invoke(
        cli_app,
        ["sandbox", "reset", "--sleeve", "us_equity", "--reason", "CLI 确认归档重置", "--confirm"],
    )
    assert r_exec.exit_code == 0, r_exec.output
    j_exec = json.loads(r_exec.output)
    assert j_exec["ok"] is True
    assert j_exec["deleted_orders"] == 1
    assert Path(j_exec["archive_path"]).exists()


def test_pulse_agent_tracks_llm_usage_and_sanitized_audit(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    secret_key = "sk-secret-do-not-audit-12345"
    endpoint = LlmEndpoint("compatible", "https://api.example.com/v1", secret_key, "gpt-test", "Test")
    agent = PulseAgent(rt, endpoint)

    # 1) 流式多轮累加 usage
    stream_queue = [
        [
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"overview","arguments":"{}"}}]}}],"usage":{"prompt_tokens":120,"completion_tokens":30,"total_tokens":150}}',
            "data: [DONE]",
        ],
        [
            'data: {"choices":[{"delta":{"content":"总览已核对完成。"}}],"usage":{"prompt_tokens":200,"completion_tokens":45,"total_tokens":245}}',
            "data: [DONE]",
        ],
    ]

    class FakeStream:
        def __init__(self, lines: list[str]):
            self.status_code = 200
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            return FakeStream(stream_queue.pop(0))

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    events = list(agent.converse_events("私密口令测试：看看总览"))
    done = events[-1]
    assert done["type"] == "done"
    assert done["result"]["usage"] == {
        "prompt_tokens": 320,
        "completion_tokens": 75,
        "total_tokens": 395,
    }
    audit = rt.db.fetchone(
        "SELECT actor, action, payload FROM audit_log WHERE actor = 'llm' AND action = 'usage' ORDER BY id DESC LIMIT 1"
    )
    assert audit is not None
    raw_payload = str(audit["payload"])
    assert secret_key not in raw_payload
    assert "私密口令测试" not in raw_payload
    parsed = json.loads(raw_payload)
    assert parsed == {
        "provider": "compatible",
        "model": "gpt-test",
        "prompt_tokens": 320,
        "completion_tokens": 75,
        "total_tokens": 395,
        "role": "pulse",
        "tier": "default",
    }

    # 2) 非流式回退 _complete_once 解析 usage
    class FallbackResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"role": "assistant", "content": "非流式正常返回。"}}],
                "usage": {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100},
            }

    class FallbackClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, *a, **k):
            raise RuntimeError("stream_400")

        def post(self, *a, **k):
            return FallbackResp()

    monkeypatch.setattr(httpx, "Client", FallbackClient)
    ev2 = list(agent.converse_events("在吗"))
    assert ev2[-1]["result"]["usage"] == {
        "prompt_tokens": 80,
        "completion_tokens": 20,
        "total_tokens": 100,
    }
    # 正常完成仅写 1 条不重复（此前 1 条 + 本次 1 条 = 2 条）
    usage_rows = rt.db.fetchall("SELECT payload FROM audit_log WHERE actor = 'llm' AND action = 'usage' ORDER BY id ASC")
    assert len(usage_rows) == 2

    # 3) 中途因 tool_loop_exceeded 异常中断时，finally 仍兜底写入已消耗 Token 审计
    loop_agent = PulseAgent(rt, endpoint, max_rounds=1)
    loop_queue = [
        [
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c_loop","function":{"name":"overview","arguments":"{}"}}]}}],"usage":{"prompt_tokens":55,"completion_tokens":15,"total_tokens":70}}',
            "data: [DONE]",
        ]
    ]

    class LoopClient(FakeClient):
        def stream(self, method, url, headers=None, json=None):
            return FakeStream(loop_queue.pop(0))

    monkeypatch.setattr(httpx, "Client", LoopClient)
    try:
        list(loop_agent.converse_events("看一眼总览"))
    except RuntimeError as exc:
        assert "tool_loop_exceeded" in str(exc)
    else:
        raise AssertionError("expected tool_loop_exceeded")
    usage_rows_after = rt.db.fetchall(
        "SELECT payload FROM audit_log WHERE actor = 'llm' AND action = 'usage' ORDER BY id ASC"
    )
    assert len(usage_rows_after) == 3
    assert json.loads(usage_rows_after[-1]["payload"])["total_tokens"] == 70


def test_model_connection_query_covers_gemini_and_openrouter():
    assert is_model_connection_query("gemini 怎么连不上？") is True
    assert is_model_connection_query("openrouter 没连上吗") is True
    assert is_model_connection_query("连不上 gemini 了") is True
    assert is_model_connection_query("没连上 openrouter") is True


def test_tools_count_104_progressive_and_agenda_wiring():
    assert len(TOOLS) == 104
    declared = {item["function"]["name"] for item in TOOLS}
    grouped = set(CORE_TOOLS)
    for grp in ALL_GROUPS:
        assert not (grouped & GROUP_TOOLS[grp])
        grouped |= GROUP_TOOLS[grp]
    assert declared == grouped
    assert "propose_sandbox_reset" in GROUP_TOOLS["self_improve"]
    assert "grant_sandbox_reset" in GROUP_TOOLS["self_improve"]
    assert "propose_sandbox_reset" in AGENDA_TOOLS
    assert "grant_sandbox_reset" in FORBIDDEN_PLAN_TOOLS
    assert accept_agenda({"steps": [{"tool": "propose_sandbox_reset"}]})[1] is None
    assert accept_agenda({"steps": [{"tool": "grant_sandbox_reset"}]})[1] == "agenda_tool_forbidden"
    assert "self_improve" in select_active_groups(text="请重置模拟账里这笔异常成交")
    rules = group_rules_block({"self_improve"}, dust_text="", assembly_block="")
    assert "propose_sandbox_reset" in rules and "grant_sandbox_reset" in rules
