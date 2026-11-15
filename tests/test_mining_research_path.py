import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import CHANNEL_FIVE_YEAR, CHANNEL_SHORT_PAPER, classify_history
from pulsar.research.experiments import ExperimentStore
from pulsar.research.mining_eval import (
    compact_mining_estimate,
    estimate_factor_on_mining,
    research_mining_names,
    window_as_of,
)
from pulsar.research.report import ReportStore, ResearcherReadOnly
from pulsar.research.rsi.miner import candidate_universe
from pulsar.research.universe.store import _is_tradable, known_members, selection_symbols
from pulsar.runtime import build_runtime
from pulsar.sleeves import WATCHLISTS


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


def test_research_writes_mining_estimate_from_as_of_roster(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    long_bars = _daily(date(2013, 1, 1), 9 * 365, close=430.0)
    store.save("SPY", "1d", long_bars, tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    rt = _runtime(tmp_path)
    rows = rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    detail = rows[0]["detail"]
    digest = detail.get("mining_estimate") or {}
    assert digest.get("source") == "mining_universe_as_of"
    assert digest.get("live_pull") is False
    evals = rt.db.fetchall(
        "SELECT factor_id, symbol, metrics FROM evaluations WHERE sleeve_id = ?",
        ("us_equity",),
    )
    noise_ids = {spec.id for spec in candidate_universe() if spec.kind == "noise"}
    primary = [
        json.loads(row["metrics"]) if isinstance(row["metrics"], str) else row["metrics"]
        for row in evals
        if row["symbol"] == "SPY" and row["factor_id"] == "rsi14_mr"
    ]
    assert primary
    estimate = primary[0].get("mining_estimate") or {}
    assert "mining_estimate_detail" not in primary[0]
    assert "mining_symbols" not in primary[0]
    assert estimate.get("source") == "mining_universe_as_of"
    assert estimate.get("live_pull") is False
    assert int(estimate.get("n") or 0) > 12
    assert "estimated" not in estimate
    assert "skipped" not in estimate
    assert "fetched" not in estimate
    assert int(estimate.get("fetched_n") or 0) != int(estimate.get("n") or 0)
    assert estimate.get("as_of") == long_bars[-1].ts.date().isoformat()
    assert estimate.get("as_of") != date.today().isoformat() or long_bars[-1].ts.date() == date.today()
    noise_metrics = [
        json.loads(row["metrics"]) if isinstance(row["metrics"], str) else row["metrics"]
        for row in evals
        if row["factor_id"] in noise_ids and row["symbol"] == "SPY"
    ]
    assert noise_metrics
    assert "mining_estimate" not in noise_metrics[0]
    reports = detail.get("reports") or []
    assert reports
    loaded = ReportStore(tmp_path).read(reports[0]["report_id"])
    mining = (loaded.get("summary") or {}).get("mining") or {}
    assert mining.get("source") == "mining_universe_as_of"
    assert mining.get("live_pull") is False
    assert int(mining.get("estimated_n") or 0) >= 2
    assert mining.get("skipped_n") == estimate.get("skipped_n")
    assert mining.get("fetched_n") == estimate.get("fetched_n")
    assert "挖因子宽样本" in loaded["summary"]["text"]
    assert "IWM" not in loaded["summary"]["text"]
    assert "SHLD" not in loaded["summary"]["text"]
    report_estimate = (loaded.get("agent") or {}).get("mining_estimate") or {}
    assert "estimated" not in report_estimate
    assert "skipped" not in report_estimate
    sidecar = ReportStore(tmp_path).read_mining_detail(loaded["report_id"])
    assert sidecar is not None
    estimated = {row["symbol"] for row in (sidecar.get("estimated") or [])}
    assert "SPY" in estimated
    assert "AAPL" in estimated
    spy_row = next(row for row in (sidecar.get("estimated") or []) if row["symbol"] == "SPY")
    assert spy_row["history_channel"] == CHANNEL_FIVE_YEAR
    assert spy_row["five_year_backtest"] is True
    experiments = ExperimentStore(tmp_path).all()
    report_experiments = [
        row
        for row in experiments
        if (row.get("applicability") or {}).get("mining_source") == "mining_universe_as_of"
        and (row.get("applicability") or {}).get("mining_as_of") == mining["as_of"]
    ]
    assert report_experiments
    applicability = report_experiments[0]["applicability"]
    assert applicability.get("mining_skipped_n") == mining.get("skipped_n")
    assert applicability.get("mining_fetched_n") == mining.get("fetched_n")
    assert applicability.get("mining_n") == mining.get("n")
    assert applicability.get("mining_estimated_n") == mining.get("estimated_n")
    reader = ResearcherReadOnly(ReportStore(tmp_path))
    done = reader.read_at("experiment_complete", loaded["report_id"])
    assert done["ok"] is True
    assert done["mining"]["as_of"] == mining["as_of"]
    assert done["mining"]["estimated_n"] == mining["estimated_n"]
    assert done["mining"]["skipped_n"] == mining["skipped_n"]
    assert done["mining"]["fetched_n"] == mining["fetched_n"]
    assert done["mining"]["channels"] == mining["channels"]
    briefing = reader.read_at("outer_loop_briefing", loaded["report_id"])
    assert briefing["ok"] is True
    assert briefing["mining"]["estimated_n"] == mining["estimated_n"]
    found = ReportStore(tmp_path).search(strategy_id="rsi14_mr")
    mining_rows = [row for row in found["rows"] if row.get("universe_kind") == "factor_mining"]
    assert mining_rows
    assert mining_rows[0]["mining_source"] == "mining_universe_as_of"
    assert mining_rows[0]["mining_skipped_n"] == mining.get("skipped_n")
    ledger = rt.search_experiments(strategy_id="rsi14_mr")
    assert any(
        row.get("mining_source") == "mining_universe_as_of"
        and row.get("mining_skipped_n") == mining.get("skipped_n")
        for row in (ledger.get("rows") or [])
    )


def test_abandoned_and_wrong_contract_are_skipped_even_with_local_tape(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    long_bars = _daily(date(2010, 1, 1), 9 * 365)
    store.save("SHLD", "1d", long_bars, tape="ibkr")
    store.save("CTRA", "1d", long_bars, tape="ibkr")
    store.save("SBNY", "1d", long_bars, tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    shld = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2018-06-01",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    skipped = {row["symbol"]: row for row in shld["skipped"]}
    estimated = {row["symbol"] for row in shld["estimated"]}
    assert "SHLD" in skipped
    assert skipped["SHLD"]["reason"] == "tws_wrong_contract"
    assert skipped["SHLD"]["kept_in_archive"] is True
    assert "SHLD" not in estimated
    assert "JCP" in skipped
    assert skipped["JCP"]["reason"] == "tws_qualify_abandoned"
    assert "AAPL" in estimated
    later = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2021-11-01",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    later_skip = {row["symbol"]: row["reason"] for row in later["skipped"]}
    later_est = {row["symbol"] for row in later["estimated"]}
    assert later_skip.get("SBNY") == "tws_history_unavailable"
    assert later_skip.get("CTRA") == "tws_qualify_abandoned"
    assert "SBNY" not in later_est
    assert "CTRA" not in later_est
    assert "AAPL" in later_est
    ids = {row["instrument_id"] for row in known_members(data_dir=tmp_path)}
    assert {"us.shld", "us.sbny", "us.jcp", "us.ctra", "us.wbd"}.issubset(ids)


def test_short_sample_is_not_stamped_five_year_and_spy_stays_out_of_short_channel(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAPL", "1d", _daily(date(2013, 1, 1), 9 * 365), tape="ibkr")
    store.save("ARM", "1d", _daily(date(2023, 9, 14), 3 * 365 + 2), tape="ibkr")
    store.save("SPY", "1d", _daily(date(2018, 11, 29), 3 * 365), tape="ibkr")
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-11-13",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=False,
    )
    by_symbol = {row["symbol"]: row for row in out["estimated"]}
    skipped = {row["symbol"]: row for row in out["skipped"]}
    assert by_symbol["AAPL"]["history_channel"] == CHANNEL_FIVE_YEAR
    assert by_symbol["AAPL"]["five_year_backtest"] is True
    assert by_symbol["ARM"]["history_channel"] == CHANNEL_SHORT_PAPER
    assert by_symbol["ARM"]["five_year_backtest"] is False
    assert out["by_channel"][CHANNEL_SHORT_PAPER]["five_year_backtest"] is False
    assert "SPY" not in by_symbol
    assert skipped["SPY"]["reason"] in {"tws_history_incomplete", "cache_too_short", "tws_unavailable"}
    spy = classify_history(
        "us_equity",
        "SPY",
        _daily(date(2018, 11, 29), 3 * 365),
        tape="ibkr_stored",
        pull_limit=2000,
        listed_from="1996-01-02",
        as_of="2026-11-13",
    )
    assert spy.channel != CHANNEL_SHORT_PAPER


def test_selection_and_backtest_cap_stay_on_watchlist(tmp_path: Path):
    rt = _runtime(tmp_path)
    assert selection_symbols("us_equity") == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert selection_symbols("us_equity") == WATCHLISTS["us_equity"]
    names = rt._backtest_universe("us_equity", ["rsi14_mr"])
    assert len(names) <= 12
    assert set(names) <= set(WATCHLISTS["us_equity"])
    mining = research_mining_names("us_equity", "2021-11-01", data_dir=tmp_path)
    assert len(mining) > 12
    assert "IWM" in _symbols(mining)
    assert "IWM" not in names
    promo = rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    states = rt.db.fetchall("SELECT sleeve_id, state FROM promotions WHERE factor_id = ?", ("rsi14_mr",))
    assert all(row["sleeve_id"] in {"us_equity", "us_equity_short"} for row in states)
    assert promo


def test_crypto_and_mes_single_name_paths_still_run(tmp_path: Path):
    rt = _runtime(tmp_path)
    crypto = rt.research(sleeve_ids=("crypto_spot",), factor_ids=("rsi14_mr",), place_fills=False)
    mes = rt.research(sleeve_ids=("us_future",), factor_ids=("rsi14_mr",), place_fills=False)
    crypto_metrics = json.loads(
        rt.db.fetchone(
            "SELECT metrics FROM evaluations WHERE sleeve_id = ? AND factor_id = ? AND symbol = ?",
            ("crypto_spot", "rsi14_mr", "BTCUSDT"),
        )["metrics"]
    )
    mes_metrics = json.loads(
        rt.db.fetchone(
            "SELECT metrics FROM evaluations WHERE sleeve_id = ? AND factor_id = ? AND symbol = ?",
            ("us_future", "rsi14_mr", "MES"),
        )["metrics"]
    )
    assert crypto[0]["ok"] is True
    assert mes[0]["ok"] is True
    assert crypto_metrics.get("mining_source") == "not_us_equity_mining"
    assert mes_metrics.get("mining_source") == "not_us_equity_mining"
    assert crypto_metrics.get("mining_estimate", {}).get("live_pull") is False
    crypto_hist = classify_history(
        "crypto_spot",
        "BTCUSDT",
        generate_bars("BTCUSDT", n=80, timeframe="1h"),
        tape="binance_public",
    )
    assert crypto_hist.channel == "crypto_hourly"
    assert crypto_hist.channel != CHANNEL_SHORT_PAPER
    mes_hist = classify_history(
        "us_future",
        "MES",
        _daily(date(2023, 1, 1), 3 * 365 + 2),
        tape="ibkr",
        pull_limit=1200,
    )
    assert mes_hist.channel == "mes_three_year"
    assert mes_hist.channel != CHANNEL_SHORT_PAPER
    assert rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")["ok"] is True
    assert rt.backtest_asteroid("ast_rsi14_mr_us_future")["ok"] is True


def test_stale_last_bar_keeps_still_listed_name_on_roster():
    still_listed = {
        "listed_from": "2010-01-01",
        "delisted_at": None,
        "windows_verified": False,
        "coverage_open": False,
        "last_bar_date": "2026-05-07",
        "tickers": [{"symbol": "FOO", "start": "2010-01-01", "end": None}],
    }
    official_delist = {
        "listed_from": "2005-03-28",
        "delisted_at": "2018-10-24",
        "windows_verified": True,
        "coverage_open": False,
        "last_bar_date": None,
        "tickers": [{"symbol": "SHLD", "start": "2005-03-28", "end": "2018-10-23"}],
    }
    assert _is_tradable(still_listed, date(2026, 11, 13)) is True
    assert _is_tradable(official_delist, date(2018, 10, 23)) is True
    assert _is_tradable(official_delist, date(2018, 10, 24)) is False
    now = _symbols(research_mining_names("us_equity", "2026-11-13"))
    past = _symbols(research_mining_names("us_equity", "2021-11-01"))
    assert "CTRA" in now
    assert "WBD" in now
    assert "JCP" not in now
    assert "SBNY" not in now
    assert "SHLD" not in now
    for symbol in ("TWTR", "SIVB", "FRC", "ATVI", "XLNX", "RAD"):
        assert symbol in past
        assert symbol not in now
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-11-13",
        data_dir=None,
        fee_bps=1.0,
        evaluate=False,
    )
    skipped = {row["symbol"]: row for row in out["skipped"]}
    estimated = {row["symbol"] for row in out["estimated"]}
    assert skipped["CTRA"]["reason"] == "tws_qualify_abandoned"
    assert skipped["WBD"]["reason"] == "tws_qualify_abandoned"
    assert skipped["CTRA"]["kept_in_archive"] is True
    assert "CTRA" not in estimated
    assert "WBD" not in estimated
    ids = {row["instrument_id"] for row in known_members()}
    assert {"us.ctra", "us.wbd", "us.jcp", "us.sbny", "us.shld"}.issubset(ids)
    compact = compact_mining_estimate(out)
    assert "estimated" not in compact
    assert "skipped" not in compact
    assert "fetched" not in compact
    assert compact["n"] == out["n"]
    assert compact["fetched_n"] == out["fetched_n"]
    assert compact["fetched_n"] != compact["n"]


def test_research_as_of_follows_last_bar_not_wall_clock(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    bars = _daily(date(2016, 6, 1), 8 * 365, close=400.0)
    store.save("SPY", "1d", bars, tape="ibkr")
    last = bars[-1].ts.date().isoformat()
    assert last != date.today().isoformat()
    assert window_as_of(bars).isoformat() == last
    rt = _runtime(tmp_path)
    rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    row = rt.db.fetchone(
        "SELECT metrics FROM evaluations WHERE sleeve_id = ? AND factor_id = ? AND symbol = ?",
        ("us_equity", "rsi14_mr", "SPY"),
    )
    metrics = json.loads(row["metrics"])
    assert metrics["mining_universe_as_of"] == last
    assert (metrics.get("mining_estimate") or {}).get("as_of") == last
