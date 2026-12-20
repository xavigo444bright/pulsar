import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import (
    CHANNEL_CRYPTO,
    CHANNEL_EXCLUDE,
    CHANNEL_FIVE_YEAR,
    CHANNEL_MES,
    CHANNEL_SHORT_PAPER,
    classify_history,
)
from pulsar.research.mining_eval import (
    RECENT_COVERAGE_END_EXAMPLES,
    estimate_factor_on_mining,
    research_mining_names,
    universe_display,
)
from pulsar.runtime import build_runtime
from pulsar.sleeves import SCREEN, WATCHLISTS, screen_for


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close, volume=1.0))
    return bars


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def test_us_equity_research_names_come_from_as_of_mining_not_screen_or_today():
    past = _symbols(research_mining_names("us_equity", "2021-11-01"))
    today = _symbols(research_mining_names("us_equity", "2024-06-01"))
    screen = set(screen_for("us_equity"))
    assert past != screen
    assert len(past) > len(screen)
    assert len(past) > 12
    for symbol, _ended in RECENT_COVERAGE_END_EXAMPLES:
        assert symbol in past
    assert "BBBY" not in screen
    assert "BBBY" in past
    assert "BBBY" not in today
    assert "BYON" in today
    assert "FB" in _symbols(research_mining_names("us_equity", "2018-06-01"))
    assert "META" not in _symbols(research_mining_names("us_equity", "2018-06-01"))
    assert "META" in today
    assert "FB" not in today
    later = _symbols(research_mining_names("us_equity", "2026-11-14"))
    assert "XYZ" in later
    assert "SQ" not in later
    assert "FI" in later
    assert "FISV" not in later


def test_delisted_after_as_of_stay_in_mining_until_that_day():
    before = _symbols(research_mining_names("us_equity", "2021-11-01"))
    assert "ATVI" in before
    assert "ATVI" in _symbols(research_mining_names("us_equity", "2023-10-12"))
    assert "ATVI" not in _symbols(research_mining_names("us_equity", "2023-10-13"))
    assert "ATVI" not in _symbols(research_mining_names("us_equity", "2023-10-21"))
    assert "RAD" in before
    assert "RAD" in _symbols(research_mining_names("us_equity", "2023-10-16"))
    assert "RAD" not in _symbols(research_mining_names("us_equity", "2023-10-17"))
    assert "XLNX" in _symbols(research_mining_names("us_equity", "2022-02-11"))
    assert "XLNX" not in _symbols(research_mining_names("us_equity", "2022-02-14"))
    after = _symbols(research_mining_names("us_equity", "2024-06-01"))
    assert "TWTR" not in after
    assert "SIVB" not in after
    assert "FRC" not in after
    assert "BBBY" not in after
    assert "BYON" in after
    assert "BBBY" not in _symbols(research_mining_names("us_equity", "2026-08-18"))
    assert "JCP" not in _symbols(research_mining_names("us_equity", "2026-11-13"))
    assert "SBNY" not in _symbols(research_mining_names("us_equity", "2026-11-13"))
    assert "SHLD" not in _symbols(research_mining_names("us_equity", "2026-11-13"))


def test_selection_promotion_paper_stay_on_watchlist(tmp_path: Path):
    rt = _runtime(tmp_path)
    selection = set(WATCHLISTS["us_equity"])
    names = rt._backtest_universe("us_equity", ["rsi14_mr"])
    paper = rt._paper_symbols("us_equity", ["rsi14_mr"])
    assert set(names) <= selection
    assert "BBBY" not in names
    assert "XLNX" not in names
    assert "IWM" not in names
    assert len(names) <= 12
    assert paper[0] == "SPY"
    assert "BBBY" not in paper
    assert set(paper) <= selection
    mining = rt.research_mining_names("us_equity", "2021-11-01")
    assert len(mining) > 12
    assert "BBBY" in _symbols(mining)


def test_factor_estimate_uses_mining_as_of_and_local_tapes(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    long_bars = _daily(date(2013, 1, 1), 9 * 365)
    store.save("BBBY", "1d", long_bars, tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    before = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2021-11-01",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    after = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2023-10-01",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    assert before["source"] == "mining_universe_as_of"
    assert before["capped"] is False
    assert before["live_pull"] is False
    assert before["n"] > 12
    assert before["n"] > len(SCREEN["us_equity"])
    assert "BBBY" in before["fetched"]
    assert "AAPL" in before["fetched"]
    estimated = {row["symbol"] for row in before["estimated"]}
    assert "BBBY" in estimated
    assert "AAPL" in estimated
    assert before["channels"].get(CHANNEL_FIVE_YEAR, 0) >= 2
    assert "BBBY" not in after["fetched"]
    later = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-08-18",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    assert "BBBY" not in later["fetched"]
    assert "BBBY" not in {row["symbol"] for row in later["estimated"]}
    assert set(before["selection"]) == set(WATCHLISTS["us_equity"])
    assert "BBBY" not in before["selection"]


def test_research_stamps_mining_fetch_and_keeps_scan_on_watchlist(tmp_path: Path):
    rt = _runtime(tmp_path)
    rows = rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    assert rows
    evals = rt.db.fetchall(
        "SELECT factor_id, symbol, metrics FROM evaluations WHERE sleeve_id = ?",
        ("us_equity",),
    )
    primary = [row for row in evals if row["symbol"] == "SPY"]
    scans = [row for row in evals if row["symbol"] != "SPY"]
    assert primary
    metrics = None
    for row in evals:
        packed = json.loads(row["metrics"]) if isinstance(row["metrics"], str) else row["metrics"]
        if row["symbol"] == "SPY" and packed.get("mining_estimate"):
            metrics = packed
            break
    assert metrics is not None
    as_of = metrics.get("mining_universe_as_of")
    expected = _symbols(research_mining_names("us_equity", as_of, data_dir=tmp_path))
    assert metrics.get("mining_source") == "mining_universe_as_of"
    assert metrics.get("mining_capped") is False
    assert "mining_symbols" not in metrics
    assert "mining_estimate_detail" not in metrics
    estimate = metrics.get("mining_estimate") or {}
    assert estimate.get("source") == "mining_universe_as_of"
    assert estimate.get("live_pull") is False
    assert "estimated" not in estimate
    assert "skipped" not in estimate
    assert "fetched" not in estimate
    assert int(estimate.get("n") or 0) == int(metrics.get("mining_universe_n") or 0)
    assert int(metrics.get("mining_universe_n") or 0) == len(expected)
    assert expected != set(screen_for("us_equity"))
    assert int(metrics.get("mining_universe_n") or 0) > 12
    assert int(metrics.get("mining_universe_n") or 0) > len(SCREEN["us_equity"])
    assert "BBBY" not in expected
    assert "META" in expected
    assert int(estimate.get("fetched_n") or 0) != int(estimate.get("n") or 0)
    assert list(metrics.get("selection_universe") or []) == list(WATCHLISTS["us_equity"])
    assert {row["symbol"] for row in scans} <= set(WATCHLISTS["us_equity"])
    assert "BBBY" not in {row["symbol"] for row in evals}
    promo = rt.db.fetchall("SELECT sleeve_id, state FROM promotions WHERE factor_id = ?", ("rsi14_mr",))
    assert all(row["sleeve_id"] in {"us_equity", "us_equity_short"} for row in promo)


def test_backtest_keeps_twelve_cap_on_selection_walk_only(tmp_path: Path):
    rt = _runtime(tmp_path)
    bars = _daily(date(2013, 1, 1), 9 * 365, close=430.0)
    equity = rt.markets.get("ibkr_equity")
    equity.candles = lambda symbol, timeframe="1h", limit=500, _bars=bars: list(_bars)[:limit]
    equity.tape_source = "ibkr"
    bt = rt.backtest_asteroid("ast_rsi14_mr_us_equity", end="2021-11-01")
    assert bt["ok"] is True
    metrics = (bt.get("backtest") or {}).get("metrics") or {}
    extras = [row for row in (metrics.get("universe") or []) if isinstance(row, dict)]
    assert len(extras) <= 12
    assert all(row.get("symbol") != "BBBY" for row in extras)
    assert metrics.get("mining_source") == "mining_universe_as_of"
    assert metrics.get("mining_capped") is False
    assert metrics.get("mining_universe_as_of") == "2021-11-01"
    roster = _symbols(research_mining_names("us_equity", "2021-11-01", data_dir=tmp_path))
    assert "mining_symbols" not in metrics
    assert "mining_estimate_detail" not in metrics
    assert int(metrics.get("mining_universe_n") or 0) == len(roster)
    assert "BBBY" in roster
    assert "XLNX" in roster
    assert {row.get("symbol") for row in extras} <= set(WATCHLISTS["us_equity"])
    assert len(roster) > 12
    estimate = metrics.get("mining_estimate") or {}
    assert estimate.get("capped") is False
    assert int(estimate.get("n") or 0) > 12
    assert estimate.get("live_pull") is False
    assert "BBBY" not in set(WATCHLISTS["us_equity"])


def test_five_year_and_short_sample_still_apply_on_mining_sample(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAPL", "1d", _daily(date(2013, 1, 1), 9 * 365), tape="ibkr")
    store.save("ARM", "1d", _daily(date(2023, 9, 14), 3 * 365 + 2), tape="ibkr")
    store.save("SPY", "1d", _daily(date(2026, 8, 1), 80), tape="ibkr")
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-11-13",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=False,
    )
    by_symbol = {row["symbol"]: row for row in out["estimated"]}
    skipped = {row["symbol"]: row["reason"] for row in out["skipped"]}
    assert by_symbol["AAPL"]["history_channel"] == CHANNEL_FIVE_YEAR
    assert by_symbol["ARM"]["history_channel"] == CHANNEL_SHORT_PAPER
    assert skipped["SPY"] in {"tws_history_incomplete", "cache_too_short", "tws_unavailable"}
    spy = classify_history(
        "us_equity",
        "SPY",
        _daily(date(2026, 8, 1), 80),
        tape="ibkr_stored",
        pull_limit=2000,
        listed_from="1993-01-29",
    )
    assert spy.channel == CHANNEL_EXCLUDE
    assert spy.channel != CHANNEL_SHORT_PAPER


def test_crypto_and_mes_not_hit_by_equity_mining_fetch(tmp_path: Path):
    rt = _runtime(tmp_path)
    assert research_mining_names("crypto_spot", "2024-06-01") == []
    assert research_mining_names("us_future", "2024-06-01") == []
    crypto = classify_history(
        "crypto_spot",
        "BTCUSDT",
        generate_bars("BTCUSDT", n=80, timeframe="1h"),
        tape="binance_public",
    )
    assert crypto.channel == CHANNEL_CRYPTO
    mes = classify_history(
        "us_future",
        "MES",
        _daily(date(2023, 1, 1), 3 * 365 + 2),
        tape="ibkr",
        pull_limit=1200,
    )
    assert mes.channel == CHANNEL_MES
    crypto_bt = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")
    assert crypto_bt["ok"] is True
    crypto_metrics = (crypto_bt.get("backtest") or {}).get("metrics") or {}
    assert crypto_metrics.get("mining_source") == "not_us_equity_mining"
    assert "mining_symbols" not in crypto_metrics
    assert "mining_estimate_detail" not in crypto_metrics
    mes_bt = rt.backtest_asteroid("ast_rsi14_mr_us_future")
    assert mes_bt["ok"] is True
    mes_metrics = (mes_bt.get("backtest") or {}).get("metrics") or {}
    assert mes_metrics.get("mining_source") == "not_us_equity_mining"


def test_universe_display_and_api_keep_two_rosters(tmp_path: Path):
    rt = _runtime(tmp_path)
    board = rt.universe_display("us_equity", "2021-11-01")
    assert board["separate"] is True
    assert board["live_pull"] is False
    assert board["mining"]["kind"] == "factor_mining"
    assert board["mining"]["n"] > 12
    assert board["mining"]["capped"] is False
    assert board["mining"]["display_limit"] == 200
    assert board["mining"]["n"] > board["mining"]["display_limit"]
    assert board["mining"]["display_n"] == board["mining"]["display_limit"]
    assert len(board["mining"]["members"]) == board["mining"]["n"]
    mining_names = _symbols(board["mining"]["members"])
    assert "BBBY" in mining_names
    assert "XLNX" in mining_names
    assert board["selection"]["kind"] == "selection"
    assert board["selection"]["members"] == list(WATCHLISTS["us_equity"])
    assert "BBBY" not in board["selection"]["members"]
    assert board["selection"]["primary"] == "SPY"
    assert board["source"] == "members_from_source"
    assert board["incomplete"]["events_n"] == 0
    assert int(board["incomplete"]["membership_source_n"] or 0) == 10084
    assert int(board["incomplete"]["seed_reference_n"] or 0) > 400
    assert board["incomplete"]["ticker_changes_csv_complete"] is False
    assert board["incomplete"]["delistings_csv_complete"] is False
    client = TestClient(create_app(rt))
    resp = client.get("/v1/universe", params={"as_of": "2021-11-01", "sleeve_id": "us_equity"})
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["mining"]["n"] == board["mining"]["n"]
    assert payload["selection"]["members"] == list(WATCHLISTS["us_equity"])
    assert "BBBY" in _symbols(payload["mining"]["members"])
    assert "BBBY" not in payload["selection"]["members"]
    bad = client.get("/v1/universe", params={"as_of": "yesterday"})
    assert bad.status_code == 400
    home = client.get("/")
    assert home.status_code == 200
    assert 'id="mod-mining-universe"' not in home.text
    assert 'id="mining-as-of"' not in home.text
    assert 'id="mining-members"' not in home.text
    assert 'id="pulse-membership"' not in home.text
    assert "<h2>市场环境与关注名单</h2>" in home.text
    assert 'id="dw-membership"' in home.text
    assert 'id="fact-membership"' in home.text
    assert "选股宇宙" not in home.text
    assert "挖因子宇宙" not in home.text
    assert "trial_run" not in home.text
    assert "不能加入关注" in home.text
