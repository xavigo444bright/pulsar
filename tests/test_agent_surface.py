from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.backtest.engine import extract_trades, run_signal
from pulsar.backtest.planet import evaluate_planet, mix_signal
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.research.planet import combine_raw
from pulsar.runtime import _quote_from_bars, build_runtime
from pulsar.config import Settings
from pulsar.sleeves import SLEEVES, watchlist_for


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


def test_mix_signal_matches_combine_raw():
    a = np.array([1.0, 1.0, -1.0, 0.0])
    b = np.array([1.0, -1.0, -1.0, 1.0])
    cons = mix_signal([a, b], "conservative")
    aggr = mix_signal([a, b], "aggressive")
    for i in range(4):
        assert cons[i] == combine_raw([float(a[i]), float(b[i])], "conservative")
        assert aggr[i] == combine_raw([float(a[i]), float(b[i])], "aggressive")


def test_evaluate_planet_vs_rsi14_without_fills(tmp_path: Path):
    bars = generate_bars("BTCUSDT", n=400)
    report = evaluate_planet(
        ["rsi2_mr"],
        bars,
        5.0,
        "conservative",
        symbol="BTCUSDT",
        sleeve_id="crypto_spot",
        tape="binance_public",
    )
    m = report.metrics
    assert "sharpe" in m
    assert "equity_curve" in m
    assert m["placed_fills"] is False
    assert "baseline_equity_curve" in m
    assert "buy_hold_curve" in m
    assert "cash_curve" in m
    assert m["symbol"] == "BTCUSDT"
    assert m["bar_count"] == 400
    assert m["first_ts"] and m["last_ts"]
    assert isinstance(m["trade_list"], list)
    assert "buy_hold_return" in m
    assert m["incumbent_id"] == "rsi14_mr"
    assert m["incumbent_label"] == "RSI(14)"
    assert m["benchmarks"]["rsi14"]["label"] == "RSI(14)"
    assert m["benchmarks"]["incumbent"]["label"] == "RSI(14)"
    assert m["benchmarks"]["self"]["label"] == "这颗"
    assert m["benchmarks"]["buy_hold"]["label"] == "买入持有"
    assert m["benchmarks"]["cash"]["label"] == "现金"
    assert m["initial_nav"] == 1.0
    assert m["fold_rows"]
    assert m["oos_first_ts"] and m["sharpe_basis"]
    assert m["annualization"].startswith("Sharpe ")
    assert m["oos_window"]
    assert m["wf_kind"] == "slice_diagnostics"
    assert m["holdout_label"] == "时段留出"
    assert m["packet"]["schema"] == "pulsar.backtest.v1"
    assert "total_return_gross" in m


def test_evaluate_planet_compares_to_passed_champion():
    from pulsar.research.rsi.miner import spec_by_id

    bars = generate_bars("BTCUSDT", n=400)
    champ = spec_by_id("macd_12269")
    assert champ is not None
    report = evaluate_planet(
        ["rsi2_mr"],
        bars,
        5.0,
        "conservative",
        symbol="BTCUSDT",
        sleeve_id="crypto_spot",
        tape="binance_public",
        benchmark_spec=champ,
    )
    m = report.metrics
    assert m["incumbent_id"] == "macd_12269"
    assert m["incumbent_label"] == "MACD"
    assert m["benchmarks"]["incumbent"]["id"] == "macd_12269"
    assert m["benchmarks"]["incumbent"]["label"] == "MACD"
    assert m["benchmarks"]["rsi14"]["label"] == "MACD"
    assert "did_not_beat_rsi14_baseline" not in report.reasons
    assert "holdout_did_not_beat_baseline" not in report.reasons
    assert "baseline_reference" not in report.reasons
    self_report = evaluate_planet(
        ["macd_12269"],
        bars,
        5.0,
        "conservative",
        symbol="BTCUSDT",
        sleeve_id="crypto_spot",
        tape="binance_public",
        benchmark_spec=champ,
    )
    assert self_report.passed is True
    assert self_report.reasons == ["champion_reference"]
    assert self_report.metrics["is_baseline"] is True


def test_backtest_asteroid_reads_sleeve_champion(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.set_champion("crypto_spot", "macd_12269")
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    out = rt.backtest_asteroid("ast_rsi2_mr_crypto_spot")
    assert out["ok"] is True
    assert out["placed_fills"] is False
    m = out["backtest"]["metrics"]
    assert m["incumbent_id"] == "macd_12269"
    assert m["incumbent_label"] == "MACD"
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before


def test_extract_trades_round_trip():
    close = np.array([100.0, 101.0, 102.0, 101.0, 100.0, 99.0], dtype=float)
    pos = np.array([0.0, 1.0, 1.0, 0.0, -1.0, -1.0], dtype=float)
    stamps = [f"t{i}" for i in range(len(close))]
    trades, omitted = extract_trades(close, pos, stamps, symbol="BTCUSDT")
    assert omitted == 0
    assert len(trades) == 2
    assert trades[0]["side"] == "long" and trades[0]["open"] is False
    assert trades[0]["entry"] == 101.0 and trades[0]["exit"] == 101.0
    assert trades[1]["side"] == "short" and trades[1]["open"] is True
    assert trades[1]["symbol"] == "BTCUSDT"
    result = run_signal(close, pos, 0.0, next_bar=False)
    assert result.trades >= 1


def test_sessions_memory_chat_and_backtest_api(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert 'id="pulse-sessions"' in home.text
    assert 'id="pulse-model"' in home.text
    assert 'id="pulse-context"' not in home.text
    assert 'id="pulse-self-improve"' not in home.text
    assert 'id="pulse-quote-stream"' not in home.text
    assert 'id="pulse-membership"' not in home.text
    assert 'class="pulse-suggestions"' in home.text
    assert "pulse-context-notice" in home.text
    assert "self-improve-card" in home.text
    assert 'id="sputnik-quote-stream"' in home.text
    assert 'id="sputnik-quote-detail"' in home.text
    assert 'id="pulse-memory"' not in home.text
    assert 'id="pulse-memory-filters"' not in home.text
    assert 'id="pulse-session-search"' in home.text
    assert 'id="mod-tape"' not in home.text
    assert 'id="sputnik-market-watch"' in home.text
    assert "<h2>市场环境与关注名单</h2>" in home.text
    assert 'id="mod-mining-universe"' not in home.text
    assert "选股宇宙" not in home.text
    assert "挖因子宇宙" not in home.text
    assert "trial_run" not in home.text
    assert 'id="sec-backtest"' in home.text
    assert 'id="sec-mining"' in home.text
    assert 'id="asteroid-save"' in home.text
    assert 'id="asteroid-pin"' in home.text
    assert "钉到脉冲" not in home.text
    assert 'id="mod-asteroids"' in home.text
    assert 'id="chrome-assets-dot"' in home.text
    assert 'id="mod-paper"' not in home.text
    assert 'id="assets-body"' not in home.text
    assert 'id="asteroid-backtest"' in home.text
    assert 'id="asteroid-mine"' not in home.text
    assert "针对挖掘" not in home.text
    assert 'id="backtest-meta"' in home.text
    assert 'id="backtest-trades"' in home.text
    assert 'id="backtest-benchmarks"' in home.text
    assert 'id="backtest-folds"' in home.text
    assert 'id="backtest-months"' in home.text
    assert 'id="backtest-packet"' in home.text
    assert 'id="backtest-presets"' in home.text
    assert 'id="backtest-start"' in home.text
    assert 'class="pulse-orb-core"' in home.text
    assert 'class="pulse-orb-halo"' in home.text
    assert "研究策略、查明细或调停机，默认模拟实盘" in home.text

    created = client.post("/v1/sessions", json={"title": "试一试", "model": "rules"})
    assert created.status_code == 200
    sid = created.json()["session"]["id"]
    chat = client.post("/v1/chat", json={"message": "风控", "session_id": sid})
    assert chat.status_code == 200
    assert chat.json()["session_id"] == sid
    got = client.get(f"/v1/sessions/{sid}")
    assert got.status_code == 200
    roles = [row["role"] for row in got.json()["messages"]]
    assert roles[0] == "user"
    assert "assistant" in roles

    mem = client.post("/v1/memories", json={"body": "只看 BTC 现货"})
    assert mem.status_code == 200
    listed = client.get("/v1/memories")
    assert any("BTC" in (row.get("body") or "") for row in listed.json()["memories"])
    coach = client.post("/v1/coaching", json={"kind": "constraint", "body": "不要混 RKLB", "status": "pinned"})
    assert coach.status_code == 200
    assert coach.json()["coaching"]["status"] == "pinned"
    coaches = client.get("/v1/coaching").json()["coaching"]
    assert any("RKLB" in (row.get("body") or "") for row in coaches)

    before = len(rt.db.fetchall("SELECT id FROM orders"))
    aid = "ast_rsi14_mr_crypto_spot"
    bt = client.post(f"/v1/asteroids/{aid}/backtest")
    assert bt.status_code == 200
    body = bt.json()
    assert body["ok"] is True
    assert body["placed_fills"] is False
    assert body["orders_unchanged"] is True
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    detail = client.get(f"/v1/asteroids/{aid}")
    last = detail.json()["last_backtest"]
    assert last["id"] == body["backtest"]["id"]
    metrics = last["metrics"]
    assert metrics["symbol"] == "BTCUSDT"
    assert metrics["timeframe"] == "1h"
    us_bt = client.post("/v1/asteroids/ast_rsi14_mr_us_equity/backtest")
    assert us_bt.status_code == 200
    us_metrics = us_bt.json()["backtest"]["metrics"]
    assert us_metrics["symbol"] == "SPY"
    assert us_metrics["timeframe"] == "1d"
    assert "√252" in (us_metrics.get("annualization") or us_metrics.get("sharpe_basis") or "")
    assert metrics["bar_count"] >= 200
    assert metrics["first_ts"] and metrics["last_ts"]
    assert "buy_hold_curve" in metrics
    assert "cash_curve" in metrics
    assert metrics["wf_kind"] == "slice_diagnostics"
    assert metrics["packet"]["execution_clock"]["backtest"] == "next_bar_close"
    assert "total_return_gross" in metrics
    assert isinstance(metrics.get("trade_list"), list)
    names = {row["symbol"] for row in (metrics.get("universe") or [])}
    assert "BTCUSDT" in names
    assert "ETHUSDT" in names

    chat_bt = client.post(
        "/v1/chat",
        json={"message": "回测这颗", "session_id": sid, "asteroid_id": aid},
    )
    assert chat_bt.status_code == 200
    assert "没有记模拟成交" in chat_bt.json()["reply"]


def test_tape_board_watchlist_custom_remove_and_last_bar_at(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    tape_resp = client.get("/v1/tape")
    assert tape_resp.status_code == 200
    http_tape = tape_resp.json()
    assert "markets" not in http_tape
    assert "movers" not in http_tape
    assert "picks" not in http_tape
    assert http_tape["watchlist"]
    assert all(
        row["tape"] == "unavailable" and row["last"] is None and row["stale"] is False
        for row in http_tape["watchlist"]
    )
    for sleeve in SLEEVES:
        market = rt.markets.get(sleeve.market_id)
        assert market is not None
        assert market.book._last == {}

    ov = rt.overview()
    tape = ov["tape"]
    assert "markets" not in tape
    assert "movers" not in tape
    assert "picks" not in tape
    assert tape["watchlist"]
    for row in tape["watchlist"]:
        assert row["tape"] == "unavailable"
        assert row["last"] is None
        assert row["prev"] is None
        assert row["change_pct"] is None
        assert row["rsi14"] is None
        assert row["sparkline"] == []
        assert row["last_bar_at"] is None
        assert row["stale"] is False
    for group in ov["watchlists"]:
        assert all(item["tape"] == "unavailable" and item["last"] is None for item in group["symbols"])
    # 离线 screen_quotes 不会把合成缓存污染到行情看盘
    rt.screen_quotes(force=True)
    after_screen = rt.tape_board(force=True)
    assert all(row["tape"] == "unavailable" and row["last"] is None for row in after_screen["watchlist"])

    crypto = watchlist_for("crypto_spot")
    assert "BNBUSDT" in crypto
    known = generate_bars("SPY", n=80, timeframe="1d")
    quoted = _quote_from_bars("SPY", known, "ibkr", primary=True, timeframe="1d")
    assert quoted["last_bar_at"] == known[-1].ts.isoformat()
    assert _quote_from_bars("SPY", [], "ibkr", primary=True, timeframe="1d")["last_bar_at"] is None

    # 写入本机已存真 K 线后，离线行情能读出真实价格并诚实标注过时
    spy_bars = generate_bars("SPY", n=80, timeframe="1d")
    btc_bars = generate_bars("BTCUSDT", n=80, timeframe="1h")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", spy_bars, "ibkr")
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", btc_bars, "binance_public")
    rt._watch_at = 0.0
    stored_resp = client.get("/v1/tape")
    assert stored_resp.status_code == 200
    stored_board = stored_resp.json()
    assert "markets" not in stored_board
    assert "movers" not in stored_board
    assert "picks" not in stored_board
    spy = next(row for row in stored_board["watchlist"] if row["symbol"] == "SPY")
    btc = next(row for row in stored_board["watchlist"] if row["symbol"] == "BTCUSDT")
    aapl = next(row for row in stored_board["watchlist"] if row["symbol"] == "AAPL")
    assert spy["tape"] == "ibkr_stored"
    assert spy["stale"] is True
    assert spy["last"] == spy_bars[-1].close
    assert spy["change_pct"] is not None
    assert spy["sparkline"]
    assert spy["last_bar_at"] == spy_bars[-1].ts.isoformat()
    assert spy["custom"] is False
    assert btc["tape"] == "binance_stored"
    assert btc["stale"] is True
    assert btc["last"] == btc_bars[-1].close
    assert btc["last_bar_at"] == btc_bars[-1].ts.isoformat()
    assert aapl["tape"] == "unavailable"
    assert aapl["last"] is None
    assert aapl["change_pct"] is None
    assert aapl["sparkline"] == []
    assert aapl["last_bar_at"] is None

    # POST /v1/tape/watch 不传 sleeve_id 自动归线 + 去重 + 非法代码 + 显式跨线
    eth_dup = rt.add_watch(None, "ETHUSDT")
    assert eth_dup["ok"] is False
    assert eth_dup["reason"] == "already_watched"
    assert eth_dup["sleeve_id"] == "crypto_spot"
    eth_http = client.post("/v1/tape/watch", json={"symbol": "ETHUSDT"})
    assert eth_http.status_code == 400
    assert eth_http.json()["detail"] == "already_watched"

    xrp_http = client.post("/v1/tape/watch", json={"symbol": "xrpusdt"})
    assert xrp_http.status_code == 200
    assert xrp_http.json()["sleeve_id"] == "crypto_spot"
    assert xrp_http.json()["symbol"] == "XRPUSDT"
    xrp_dup = client.post("/v1/tape/watch", json={"symbol": "XRPUSDT"})
    assert xrp_dup.status_code == 400
    assert xrp_dup.json()["detail"] == "already_watched"

    amd_http = client.post("/v1/tape/watch", json={"symbol": "amd"})
    assert amd_http.status_code == 200
    assert amd_http.json()["sleeve_id"] == "us_equity"
    amd = next(row for row in amd_http.json()["tape"]["watchlist"] if row["symbol"] == "AMD")
    assert amd["custom"] is True
    assert amd["tape"] == "unavailable"
    assert amd["last"] is None
    amd_dup = client.post("/v1/tape/watch", json={"symbol": "AMD"})
    assert amd_dup.status_code == 400
    assert amd_dup.json()["detail"] == "already_watched"

    mnq_http = client.post("/v1/tape/watch", json={"symbol": "MNQ"})
    assert mnq_http.status_code == 200
    assert mnq_http.json()["sleeve_id"] == "us_future"
    mnq_dup = client.post("/v1/tape/watch", json={"symbol": "MNQ"})
    assert mnq_dup.status_code == 400
    assert mnq_dup.json()["detail"] == "already_watched"

    bad_http = client.post("/v1/tape/watch", json={"symbol": "12345!"})
    assert bad_http.status_code == 400
    assert bad_http.json()["detail"] == "unknown_symbol"

    cross = rt.add_watch("crypto_spot", "RKLB")
    assert cross["ok"] is False
    assert cross["reason"] == "cross_sleeve"
    assert cross["belongs_to"] == "us_equity"
    cross_http = client.post("/v1/tape/watch", json={"sleeve_id": "crypto_spot", "symbol": "RKLB"})
    assert cross_http.status_code == 400
    assert cross_http.json()["detail"] == "cross_sleeve"

    equity_rklb = rt.add_watch("us_equity", "RKLB")
    assert equity_rklb["ok"] is True
    crypto_names = {row["symbol"] for row in equity_rklb["tape"]["watchlist"] if row["sleeve_id"] == "crypto_spot"}
    assert "RKLB" not in crypto_names
    equity_names = {row["symbol"] for row in equity_rklb["tape"]["watchlist"] if row["sleeve_id"] == "us_equity"}
    assert "RKLB" in equity_names
    assert "AMD" in equity_names

    locked = rt.remove_watch("us_equity", "SPY")
    assert locked["ok"] is False
    assert locked["reason"] == "seed_watch_locked"
    seed_http = client.delete("/v1/tape/watch/us_equity/SPY")
    assert seed_http.status_code == 400
    # FastAPI 失败口径走 detail；前端据此显示「种子关注不能移除。」
    assert seed_http.json()["detail"] == "seed_watch_locked"
    gone = client.delete("/v1/tape/watch/us_equity/AMD")
    assert gone.status_code == 200
    assert rt.overview()["live_enabled"] is False
