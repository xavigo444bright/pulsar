"""斯普特尼克数仓底座、关注名单编辑持久化、以及回测/第二沙箱专业 K 线图表契约测试。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.backtest.engine import extract_trades, run_signal
from pulsar.backtest.planet import evaluate_planet
from pulsar.config import Settings
from pulsar.datawarehouse import split_regime, sputnik_context, sputnik_regimes
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.mining_eval import research_mining_names
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVE_BY_ID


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


def test_datawarehouse_sputnik_regimes_missing_vs_real_and_fundamentals(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    # 缺真 K 线时：不得编造趋势/波动率/宽度
    empty_dw = client.get("/v1/datawarehouse").json()
    assert empty_dw["ok"] is True
    assert empty_dw["live_pull"] is False
    assert "sleeves" in empty_dw and "side" in empty_dw
    sputnik = empty_dw["sputnik"]
    assert sputnik["fundamentals"]["pit_available"] is False
    assert "禁用于历史回测" in sputnik["fundamentals"]["notice"]
    assert sputnik["fundamentals"]["current_snapshot"] == []
    assert isinstance(sputnik["watchlist"], list)
    assert isinstance(sputnik["intel"], list)
    regimes_by_sleeve = {row["sleeve_id"]: row for row in sputnik["regimes"]}
    assert set(regimes_by_sleeve) == {"crypto_spot", "us_equity", "us_future"}
    for sid, reg in regimes_by_sleeve.items():
        assert reg["tape"] == "unavailable", sid
        assert reg["tape_zh"] == "无真K线"
        assert reg["trend_zh"] is None
        assert reg["vol_percentile"] is None
        assert reg["vol_level_zh"] is None
        assert reg["breadth_zh"] is None
        assert reg["last_bar_at"] is None

    # 离线 screen_quotes 的合成 K 线不得污染市场环境计算
    rt.screen_quotes(force=True)
    after_screen = sputnik_regimes(
        data_dir=tmp_path,
        bars_by_key=rt._bars_by_key,
        tape_by_key=rt._cached_watch_tapes(),
    )
    assert all(row["trend_zh"] is None and row["tape"] == "unavailable" for row in after_screen)

    # 写入本机已存真 K 线后，计算趋势、波动率分位与宽度
    spy_bars = generate_bars("SPY", n=80, timeframe="1d")
    btc_bars = generate_bars("BTCUSDT", n=80, timeframe="1h")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", spy_bars, "ibkr")
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", btc_bars, "binance_public")
    rt._watch_at = 0.0

    filled_dw = client.get("/v1/datawarehouse").json()
    filled_regimes = {row["sleeve_id"]: row for row in filled_dw["sputnik"]["regimes"]}
    spy_reg = filled_regimes["us_equity"]
    assert spy_reg["tape"] == "ibkr_stored"
    assert spy_reg["tape_zh"] == "已存真K线"
    assert spy_reg["trend_zh"] in {"偏多", "偏空", "震荡"}
    assert isinstance(spy_reg["vol_percentile"], float)
    assert spy_reg["vol_level_zh"] in {"低", "中", "高"}
    assert spy_reg["breadth_zh"] is not None
    assert spy_reg["last_bar_at"] == spy_bars[-1].ts.isoformat()

    btc_reg = filled_regimes["crypto_spot"]
    assert btc_reg["tape"] == "binance_stored"
    assert btc_reg["trend_zh"] in {"偏多", "偏空", "震荡"}
    assert filled_regimes["us_future"]["trend_zh"] is None

    # split_regime 与 sputnik_context 只读门面及 Pulse 工具
    single = split_regime(None, sleeve_id="us_equity", symbol="SPY", data_dir=tmp_path)
    assert single["trend_zh"] == spy_reg["trend_zh"]
    ctx = sputnik_context("us_equity", "SPY", db=rt.db, data_dir=tmp_path)
    assert ctx["ok"] is True
    assert ctx["live_pull"] is False
    assert ctx["promotion_eligible"] is False
    assert ctx["fundamentals"]["pit_available"] is False
    assert ctx["regime"]["symbol"] == "SPY"
    dispatched = rt.pulse_dispatch(
        "sputnik_context", {"sleeve_id": "us_equity", "symbol": "SPY"}, "看看斯普特尼克上下文", None
    )
    assert dispatched["ok"] is True
    assert dispatched["promotion_eligible"] is False
    refused = rt.pulse_dispatch(
        "sputnik_context", {"sleeve_id": "us_equity", "live_pull": True}, "拉全量", None
    )
    assert refused["live_pull"] is False
    assert "不会从这里拉全量" in refused["reply"]


def test_sputnik_intel_round_trip_and_promotion_blocked(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    promo_before = rt.db.fetchall("SELECT * FROM promotions")
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))

    bad_kind = client.post(
        "/v1/sputnik/intel",
        json={
            "sleeve_id": "us_equity",
            "symbol": "SPY",
            "kind": "alpha_signal",
            "title": "坏类别",
            "body": "内容",
            "source": "券商研报",
        },
    )
    assert bad_kind.status_code == 400

    cross = client.post(
        "/v1/sputnik/intel",
        json={
            "sleeve_id": "crypto_spot",
            "symbol": "SPY",
            "kind": "research_report",
            "title": "跨线测试",
            "body": "内容",
            "source": "券商研报",
        },
    )
    assert cross.status_code == 400
    assert cross.json()["detail"] == "cross_sleeve"

    posted = client.post(
        "/v1/sputnik/intel",
        json={
            "sleeve_id": "us_equity",
            "symbol": "spy",
            "kind": "research_report",
            "title": "美股宏观流动性周报",
            "body": "美联储缩表放缓，仅作研究记录。",
            "source": "公开研报",
            "published_at": "2026-12-10",
        },
    )
    assert posted.status_code == 200
    body = posted.json()
    assert body["ok"] is True
    assert body["promotion_eligible"] is False
    assert "不作晋升依据" in body["note"]
    assert body["item"]["symbol"] == "SPY"
    assert body["item"]["promotion_eligible"] is False

    rt.db.add_sentiment_snapshot({"ok": True, "as_of": "2026-12-11T00:00:00+00:00", "note": "BTC 恐惧贪婪 52"})
    listed = client.get("/v1/sputnik/intel").json()
    assert listed["promotion_eligible"] is False
    assert any(item["kind"] == "research_report" and item["symbol"] == "SPY" for item in listed["items"])
    assert any(item["kind"] == "sentiment" and item["source"] == "sentiment_snapshots" for item in listed["items"])
    for item in listed["items"]:
        assert item["promotion_eligible"] is False
        assert "不作晋升依据" in item["note"]

    filtered = client.get("/v1/sputnik/intel", params={"sleeve_id": "us_equity", "kind": "research_report"}).json()
    assert len(filtered["items"]) == 1
    assert filtered["items"][0]["title"] == "美股宏观流动性周报"

    # 写入情报不得触发任何研究或晋升或模拟成交
    assert rt.db.fetchall("SELECT * FROM promotions") == promo_before
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before


def test_watchlist_seed_removal_and_order_persistence(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    mining_before = research_mining_names("us_equity", "2021-11-01")

    # 默认删除种子保持 seed_watch_locked
    locked = client.delete("/v1/tape/watch/us_equity/AAPL")
    assert locked.status_code == 400
    assert locked.json()["detail"] == "seed_watch_locked"

    # 不带 allow_seed 尝试在 order 里删种子也被拒
    order_locked = client.put(
        "/v1/tape/watch/order",
        json={"sleeve_id": "us_equity", "symbols": ["SPY", "QQQ"], "allow_seed": False},
    )
    assert order_locked.status_code == 400
    assert order_locked.json()["detail"] == "seed_watch_locked"

    # 跨线拒收
    cross = client.put(
        "/v1/tape/watch/order",
        json={"sleeve_id": "crypto_spot", "symbols": ["BTCUSDT", "SPY"], "allow_seed": True},
    )
    assert cross.status_code == 400
    assert cross.json()["detail"] == "cross_sleeve"

    # allow_seed=true 删除种子 AAPL
    removed = client.delete("/v1/tape/watch/us_equity/AAPL", params={"allow_seed": True})
    assert removed.status_code == 200
    us_names = [row["symbol"] for row in removed.json()["tape"]["watchlist"] if row["sleeve_id"] == "us_equity"]
    assert "AAPL" not in us_names
    assert "SPY" in us_names

    # PUT /v1/tape/watch/order 保存同线自定义排序与增删（移除了 TSLA、加上了 AMD）
    reordered = client.put(
        "/v1/tape/watch/order",
        json={
            "sleeve_id": "us_equity",
            "symbols": ["NVDA", "AMD", "SPY", "QQQ", "MSFT"],
            "allow_seed": True,
        },
    )
    assert reordered.status_code == 200
    new_names = [row["symbol"] for row in reordered.json()["tape"]["watchlist"] if row["sleeve_id"] == "us_equity"]
    assert new_names == ["NVDA", "AMD", "SPY", "QQQ", "MSFT"]

    # 重建 Runtime 验证持久化
    rt2 = _runtime(tmp_path)
    persisted = [row["symbol"] for row in rt2.tape_board(force=True)["watchlist"] if row["sleeve_id"] == "us_equity"]
    assert persisted == ["NVDA", "AMD", "SPY", "QQQ", "MSFT"]

    # 绝不影响策略主品种和历史成员挖掘名单
    assert SLEEVE_BY_ID["us_equity"].symbol == "SPY"
    assert research_mining_names("us_equity", "2021-11-01") == mining_before


def test_extract_trades_exit_reasons_and_fees():
    close = np.array([100.0, 100.0, 94.0, 94.0, 100.0, 108.0, 108.0, 100.0, 101.0], dtype=float)
    signal = np.array([1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0, -1.0, -1.0], dtype=float)
    stamps = [f"2026-01-0{i}T00:00:00+00:00" for i in range(1, len(close) + 1)]
    res = run_signal(close, signal, fee_bps=10.0, next_bar=True, stop_loss_pct=0.05, take_profit_pct=0.06)
    trades, omitted = extract_trades(
        close,
        res.pos,
        stamps,
        symbol="SPY",
        fee_bps=10.0,
        stop_reasons=res.stop_reasons,
    )
    assert omitted == 0
    assert len(trades) == 3
    assert trades[0]["exit_reason"] == "stop_loss"
    assert trades[0]["exit_ts"] == stamps[2]
    assert trades[0]["entry_price"] == 100.0
    assert trades[0]["exit_price"] == 94.0
    assert trades[0]["fee_paid"] > 0

    assert trades[1]["exit_reason"] == "take_profit"
    assert trades[1]["exit_ts"] == stamps[5]

    assert trades[2]["side"] == "short"
    assert trades[2]["open"] is True
    assert trades[2]["exit_ts"] is None
    assert trades[2]["exit_reason"] == "end_of_window"


def test_backtest_charts_overview_lightweight_and_sandbox_chart(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    # 存入美股两只真 K 线（SPY + AAPL，满 5 年窗口以通过 history_gate）以测试完整 OHLCV 与多标的切换
    spy_bars = generate_bars("SPY", n=1850, timeframe="1d")
    aapl_bars = generate_bars("AAPL", n=1850, timeframe="1d")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", spy_bars, "ibkr")
    TapeStore(tmp_path, "ibkr_equity").save("AAPL", "1d", aapl_bars, "ibkr")

    # 1) evaluate_planet 当 tape == "unavailable" 时 bars 必须为空
    unavail = evaluate_planet(
        ["rsi14_mr"],
        spy_bars,
        1.0,
        "conservative",
        symbol="SPY",
        sleeve_id="us_equity",
        timeframe="1d",
        tape="unavailable",
        primary=True,
    )
    assert unavail.metrics["bars"] == []

    # 2) evaluate_planet 正常返回完整 OHLCV（不做 96 点降采样）+ 指标
    full = evaluate_planet(
        ["rsi14_mr"],
        spy_bars,
        1.0,
        "conservative",
        symbol="SPY",
        sleeve_id="us_equity",
        timeframe="1d",
        tape="ibkr_stored",
        primary=True,
    )
    assert len(full.metrics["bars"]) == 1850
    assert full.metrics["holdout_start_ts"] == full.metrics["oos_first_ts"]
    assert full.metrics["indicators"][0]["thresholds"] == [30.0, 70.0]

    # 3) 尘埃云回测 + /v1/dust/{dust_id}/chart 多标的切换 + overview 保持轻量
    made = rt.import_dust("均线交叉 5/20", "us_equity", "经典均线")
    dust_id = made["dust"]["id"]
    assert rt.permit_dust(dust_id)["ok"] is True
    dust_bt = client.post(f"/v1/dust/{dust_id}/backtest")
    assert dust_bt.status_code == 200
    dust_body = dust_bt.json()
    assert dust_body["ok"] is True
    assert len(dust_body["bars"]) == 1850
    assert dust_body["overlays"]
    assert dust_body["holdout_start_ts"]

    dust_chart_spy = client.get(f"/v1/dust/{dust_id}/chart").json()
    assert dust_chart_spy["symbol"] == "SPY"
    assert "AAPL" in dust_chart_spy["symbols"]
    assert len(dust_chart_spy["bars"]) == 1850
    assert dust_chart_spy["overlays"]

    dust_chart_aapl = client.get(f"/v1/dust/{dust_id}/chart", params={"symbol": "AAPL"}).json()
    assert dust_chart_aapl["symbol"] == "AAPL"
    assert len(dust_chart_aapl["bars"]) == 1850
    assert dust_chart_aapl["bars"][-1]["close"] == aapl_bars[-1].close

    # 4) 小行星回测 + /v1/asteroids/{id}/chart?mode=backtest
    aid = "ast_rsi14_mr_us_equity"
    ast_bt = client.post(f"/v1/asteroids/{aid}/backtest")
    assert ast_bt.status_code == 200
    ast_body = ast_bt.json()
    assert len(ast_body["bars"]) == 1850
    assert ast_body["indicators"][0]["thresholds"] == [30.0, 70.0]
    assert ast_body["holdout_start_ts"]

    ov = client.get("/v1/overview").json()
    for drow in ov["dust"]["rows"]:
        lb = drow.get("last_backtest") or {}
        lbm = lb.get("metrics") or {}
        assert "bars" not in lbm
        assert "overlays" not in lbm
        assert "indicators" not in lbm
    for ev in ov["evaluations"]:
        assert "bars" not in (ev.get("metrics") or {})
        assert "indicators" not in (ev.get("metrics") or {})

    ast_chart = client.get(f"/v1/asteroids/{aid}/chart", params={"mode": "backtest"}).json()
    assert ast_chart["mode"] == "backtest"
    assert len(ast_chart["bars"]) == 1850
    assert ast_chart["fill_clock"] == "next_bar_close"

    # 5) 已冻住小行星 mode=sandbox 返回第二沙箱实测 K 线与 fills，且不与回测混在一起
    cutoff = spy_bars[-10].ts.isoformat()
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi14_mr",
        "us_equity",
        {"legs": [], "style": "conservative", "tape": "ibkr_stored"},
        cutoff,
    )
    rt.db.add_order(
        {
            "id": "sbx-fill-1",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 10.0,
            "price": float(spy_bars[-5].open) * 1.0005,
            "fee": 0.5,
            "mode": "paper",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr_stored",
            "ts": spy_bars[-5].ts.isoformat(),
            "sandbox": "second",
            "delay_bars": 1,
            "slippage_bps": 5.0,
            "mid_price": float(spy_bars[-5].open),
            "signal_ts": spy_bars[-6].ts.isoformat(),
        }
    )
    sbx_chart = client.get(f"/v1/asteroids/{aid}/chart", params={"mode": "sandbox"}).json()
    assert sbx_chart["mode"] == "sandbox"
    assert sbx_chart["fill_clock"] == "next_bar_open_plus_costs"
    assert sbx_chart["trade_list"] == []
    assert len(sbx_chart["bars"]) == 1850
    assert len(sbx_chart["fills"]) == 1
    assert sbx_chart["fills"][0]["id"] == "sbx-fill-1"
    assert sbx_chart["fills"][0]["sandbox"] == "second"


def test_vendor_lightweight_charts_mounted(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    vendor = client.get("/vendor/lightweight-charts.standalone.production.js")
    assert vendor.status_code == 200
    assert "LightweightCharts" in vendor.text

    home = client.get("/")
    assert home.status_code == 200
    assert '<script src="/vendor/lightweight-charts.standalone.production.js" defer></script>' in home.text
    for cdn in ("unpkg.com", "cdn.jsdelivr.net", "cdnjs."):
        assert cdn not in home.text


def test_board_removes_mod_tape_and_keeps_three_rows():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")
    assert 'id="mod-tape"' not in html
    assert 'class="module mod-tape"' not in html
    assert "grid-area: tape" not in html
    assert '"tape     pulse"' not in html
    assert '"asteroids"' in html
    assert '"factors"' in html
    assert '"pulse"' in html
    assert "过门" not in html
    assert "真宇宙" not in html


def test_sputnik_page_hooks_and_editing_contract():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")
    assert 'id="chrome-datawarehouse"' in html
    assert 'data-surface="sputnik"' in html
    assert "斯普特尼克" in html
    assert 'class="sputnik-subtitle">Sputnik<' in html
    assert 'id="datawarehouse-close"' in html
    assert 'aria-label="关闭斯普特尼克"' in html
    assert "回到自转" in html
    assert 'q === "sputnik"' in html
    assert "sputnik-slide-in" in html
    assert "市场环境、关注名单、档案覆盖与投研留痕（只读）" in html
    assert "旁路归档与研究主档隔离存放" in html
    for var_name in ("--kline-grid", "--kline-axis-border", "--kline-crosshair", "--kline-holdout-line"):
        line = next(ln for ln in html.splitlines() if f"{var_name}:" in ln)
        assert "color-mix(" not in line, f"{var_name} 不得传 color-mix 给 LightweightCharts"
    assert "function resolveChartColor(" in html
    assert 'resolveChartColor("--kline-grid"' in html
    assert "Plus Jakarta Sans" not in html

    for hook in (
        'id="sputnik-market-watch"',
        'data-editing="false"',
        'id="sputnik-regime"',
        'id="sputnik-regime-crypto_spot"',
        'id="sputnik-regime-us_equity"',
        'id="sputnik-regime-us_future"',
        'id="watchlist-edit-toggle"',
        'id="watchlist-edit-save"',
        'id="watchlist-edit-cancel"',
        'id="tape-search-form"',
        'id="tape-suggest"',
        'id="tape-search-hint"',
        'id="tape-watchlist"',
        'id="sputnik-archive"',
        'id="dw-membership"',
        'id="dw-coverage"',
        'id="dw-side"',
        'id="dw-gaps"',
        'id="sputnik-intel"',
        'id="intel-filter-sleeve"',
        'id="intel-filter-symbol"',
        'id="intel-filter-kind"',
        'id="intel-list"',
        'id="intel-add-toggle"',
        'id="intel-add-form"',
        'id="sputnik-fundamentals"',
    ):
        assert hook in html

    assert "仅作研究笔记 · 不作晋升依据" in html
    assert "尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。" in html
    assert "tape-drag-handle" in html
    assert "tape-remove" in html
    assert "/v1/tape/watch/order" in html
    assert "allow_seed: true" in html
    assert 'sr-status' in html and "已移至第" in html
    assert "/v1/sputnik/intel" in html
    assert 'id="dw-backfill"' not in html
    assert 'id="dw-pull-all"' not in html
    assert "trial_run" not in html

    sputnik_html = html[html.index('id="page-datawarehouse"') : html.index('id="board"')]
    assert "风控" not in sputnik_html


def test_paint_backtest_kline_and_trades_contract():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")
    assert "--kline-up: #2BB8C4;" in html
    assert "--kline-up-wick: #0E7490;" in html
    assert "--pepper-500: #E23D28;" in html
    assert "--kline-down: var(--pepper-500);" in html

    for hook in (
        "backtest-chart-toolbar",
        "backtest-symbol-pills",
        "backtest-view-switch",
        'data-view="full"',
        'data-view="holdout"',
        'data-view="second_sandbox"',
        "backtest-kline-main",
        "backtest-kline-tooltip",
        "backtest-kline-empty",
        "backtest-holdout-line",
        "backtest-sub-indicator",
        "backtest-sub-equity",
        "LightweightCharts.createChart",
        "setMarkers",
        "setVisibleRange",
        "selectBacktestTrade",
        "data-trade-idx",
        "tr.is-selected",
        "ResizeObserver",
        "暂无该标的真实 K 线数据，无法绘制蜡烛图与买卖点；不会编造假 K 线。",
    ):
        assert hook in html

    dust_tpl = html[html.index("function dustBacktestHtml(") : html.index("function dustRowHtml(")]
    for forbidden_id in ('id="backtest-meta"', 'id="backtest-trades"', 'id="backtest-benchmarks"', 'id="backtest-folds"'):
        assert forbidden_id not in dust_tpl
    assert "backtest-kline-main" in dust_tpl
    assert "backtest-sub-equity" in dust_tpl

    destroy_js = html[html.index("function destroyBacktestCharts(") : html.index("function cssVar(")]
    assert "mainChart.remove()" in destroy_js
    assert "indChart.remove()" in destroy_js

    kline_js = html[html.index("function paintBacktestKline(") : html.index("function paintBacktest(")]
    assert 'exit_reason === "stop_loss"' in kline_js
    assert 'exit_reason === "take_profit"' in kline_js
    assert '"买"' in kline_js and '"平"' in kline_js and '"止"' in kline_js
    assert "/v1/dust/" in kline_js and "/v1/asteroids/" in kline_js
    assert "风控" not in kline_js


def test_chart_readonly_no_snapshot_write_and_serialize_bars_research_only(tmp_path: Path, monkeypatch):
    from pulsar.backtest.charts import serialize_bars

    sample_bars = generate_bars("SPY", n=20, timeframe="1d")
    assert serialize_bars(sample_bars, tape="synthetic") == []
    assert serialize_bars(sample_bars, tape="unavailable") == []
    assert serialize_bars(sample_bars, tape="") == []
    assert serialize_bars([], tape="ibkr_stored") == []
    assert len(serialize_bars(sample_bars, tape="ibkr_stored")) == 20

    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    spy_bars = generate_bars("SPY", n=1850, timeframe="1d")
    meta_bars = generate_bars("META", n=1850, timeframe="1d")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", spy_bars, "ibkr")

    made = rt.import_dust("均线交叉 5/20", "us_equity", "经典均线")
    dust_id = made["dust"]["id"]
    assert rt.permit_dust(dust_id)["ok"] is True
    assert client.post(f"/v1/dust/{dust_id}/backtest").status_code == 200

    aid = "ast_rsi14_mr_us_equity"
    assert client.post(f"/v1/asteroids/{aid}/backtest").status_code == 200

    snap_dir = tmp_path / "research_snapshots"
    snaps_before = {p.name: p.read_bytes() for p in snap_dir.glob("*.json")}

    # 图表接口不得触发 market.candles
    market = rt.markets.get("ibkr_equity")
    assert market is not None
    monkeypatch.setattr(
        market,
        "candles",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("chart endpoint must not pull candles")),
    )

    # 1) 切到本机尚未存档也无 snapshot_id 的同资产线新标的 AMD：不写快照，也不产出合成 K 线
    dust_amd = client.get(f"/v1/dust/{dust_id}/chart", params={"symbol": "AMD"}).json()
    ast_amd = client.get(f"/v1/asteroids/{aid}/chart", params={"mode": "backtest", "symbol": "AMD"}).json()
    assert dust_amd["tape"] == "unavailable" and dust_amd["bars"] == []
    assert ast_amd["tape"] == "unavailable" and ast_amd["bars"] == []

    # 2) 存入 META 本地研究磁带后切换查看（无 snapshot_id）：只读本地磁带，不新增 ResearchSnapshot 文件
    TapeStore(tmp_path, "ibkr_equity").save("META", "1d", meta_bars, "ibkr")
    dust_meta = client.get(f"/v1/dust/{dust_id}/chart", params={"symbol": "META"}).json()
    ast_meta = client.get(f"/v1/asteroids/{aid}/chart", params={"mode": "backtest", "symbol": "META"}).json()
    assert dust_meta["tape"] == "ibkr_stored" and len(dust_meta["bars"]) == 1850
    assert dust_meta["bars"][-1]["close"] == meta_bars[-1].close
    assert ast_meta["tape"] == "ibkr_stored" and len(ast_meta["bars"]) == 1850
    assert ast_meta["bars"][-1]["close"] == meta_bars[-1].close

    # 3) 回放已有 snapshot_id（SPY）也不改写快照目录与 index.json
    dust_spy = client.get(f"/v1/dust/{dust_id}/chart", params={"symbol": "SPY"}).json()
    ast_spy = client.get(f"/v1/asteroids/{aid}/chart", params={"mode": "backtest", "symbol": "SPY"}).json()
    assert len(dust_spy["bars"]) == 1850
    assert len(ast_spy["bars"]) == 1850

    snaps_after = {p.name: p.read_bytes() for p in snap_dir.glob("*.json")}
    assert snaps_after == snaps_before


def test_frontend_backtest_cache_sandbox_trades_and_watchlist_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) 缓存命中路径同步刷新 st.tradeList / st.sandboxFills 与成交表
    fetch_js = html[html.index("async function fetchBacktestChart(") : html.index("function selectBacktestTrade(")]
    cache_branch = fetch_js[: fetch_js.index("backtestChartCache.set(cacheKey, { loading: true });")]
    assert "st.tradeList" in cache_branch
    assert "st.sandboxFills" in cache_branch
    assert "renderBacktestTrades(" in cache_branch

    # 2) 第二沙箱视角不得渲染历史回测 trade_list，而渲染第二沙箱 fills 或诚实空态
    trades_js = html[html.index("function klineSandboxFillsHtml(") : html.index("function paintBacktestToolbar(")]
    assert 'st.view === "second_sandbox"' in trades_js
    assert "klineSandboxFillsHtml(" in trades_js
    assert "data-fill-idx" in trades_js
    assert "slippage_bps" in trades_js
    assert "不混入历史回测成交" in trades_js
    assert "selectBacktestFill" in html

    # 3) enterWatchlistEdit 与保存逻辑有就绪校验，并在未就绪时于 #tape-search-hint 提示
    edit_js = html[html.index("function watchlistDataReady(") : html.index("function moveWatchDraftItem(")]
    assert "ov.tape" in edit_js and "Array.isArray(ov.tape.watchlist)" in edit_js
    assert "watchlistDataReady(lastOverview)" in edit_js
    assert "setTapeSearchHint(" in edit_js

    # 4) 遗留死代码已彻底清除
    for dead in ("sortWatchItems", "removeWatchItemDirect", ".tape-remove-spacer"):
        assert dead not in html


def test_tsmom_values_shared_between_indicators_and_charts():
    from pulsar.backtest.charts import compute_overlays_and_indicators
    from pulsar.research.rsi.family import FactorSpec
    from pulsar.research.rsi.indicators import tsmom_signal, tsmom_values

    bars = generate_bars("BTCUSDT", n=600, timeframe="1h")
    close = np.array([b.close for b in bars], dtype=float)
    vals = tsmom_values(close, lookback=120, skip=12)
    sig = tsmom_signal(close, lookback=120, skip=12)
    assert np.all(sig[vals > 0] == 1.0)
    assert np.all(sig[vals < 0] == -1.0)
    assert np.all(sig[vals == 0] == 0.0)

    spec = FactorSpec(
        id="test_tsmom",
        name="TSMOM",
        family="momentum",
        kind="tsmom",
        params={"lookback": 120, "skip": 12},
        description="tsmom",
        complexity=1,
    )
    arrays = {
        "close": close,
        "high": np.array([b.high for b in bars], dtype=float),
        "low": np.array([b.low for b in bars], dtype=float),
        "volume": np.array([b.volume for b in bars], dtype=float),
    }
    _, indicators = compute_overlays_and_indicators([spec], arrays, [b.ts for b in bars], 0, len(bars))
    assert len(indicators) == 1
    assert indicators[0]["values"][-1]["value"] == float(vals[-1])
