from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.backtest.gates import GateReport
from pulsar.config import Settings
from pulsar.markets.offline_daily import existing_equity_daily_symbols, mes_daily_present
from pulsar.markets.remote import ibkr_daily_duration, ibkr_equity_qualify_plan, ibkr_history_roots
from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.markets.synthetic import generate_bars
from pulsar.ports.market import Bar
from pulsar.research.history_gate import (
    CHANNEL_CRYPTO,
    CHANNEL_EXCLUDE,
    CHANNEL_FIVE_YEAR,
    CHANNEL_MES,
    CHANNEL_OBSERVE,
    CHANNEL_SHORT_PAPER,
    allows_paper_fill,
    classify_history,
    listing_day_as_of,
)
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.rsi.miner import candidate_universe
from pulsar.runtime import build_runtime
from pulsar.sleeves import SHORT_EQUITY_SLEEVE_ID, SLEEVE_BY_ID


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(
            Bar(ts=ts, open=close, high=close, low=close, close=close, volume=1.0)
        )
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


def test_five_natural_years_enters_champion_pool():
    bars = _daily(date(2019, 1, 1), 5 * 365 + 2)
    out = classify_history("us_equity", "SPY", bars, tape="ibkr", pull_limit=2000)
    assert out.channel == CHANNEL_FIVE_YEAR
    assert out.five_year_backtest is True
    assert out.admit_champion is True
    assert out.admit_paper is True
    assert out.promotion_sleeve_id == "us_equity"


def test_two_to_five_years_isolated_paper_without_five_year_stamp():
    bars = _daily(date(2023, 1, 1), 3 * 365 + 2)
    out = classify_history("us_equity", "NEWIPO", bars, tape="ibkr", pull_limit=2000)
    assert out.channel == CHANNEL_SHORT_PAPER
    assert out.five_year_backtest is False
    assert out.admit_paper is True
    assert out.admit_champion is False
    assert out.promotion_sleeve_id == SHORT_EQUITY_SLEEVE_ID
    assert allows_paper_fill(SHORT_EQUITY_SLEEVE_ID, out) is True
    assert allows_paper_fill("us_equity", out) is False


def test_one_to_two_years_observe_no_auto_promote():
    bars = _daily(date(2025, 1, 1), 365 + 30)
    out = classify_history("us_equity", "SHORT1", bars, tape="ibkr", pull_limit=2000)
    assert out.channel == CHANNEL_OBSERVE
    assert out.five_year_backtest is False
    assert out.admit_eval is True
    assert out.admit_paper is False
    assert out.admit_champion is False


def test_under_one_natural_year_is_excluded():
    bars = _daily(date(2026, 6, 1), 200)
    out = classify_history("us_equity", "TINY", bars, tape="ibkr", pull_limit=2000)
    assert out.channel == CHANNEL_EXCLUDE
    assert out.reason == "shorter_than_one_year"
    assert out.admit_eval is False
    assert out.five_year_backtest is False


def test_long_history_name_with_short_cache_is_not_short_sample():
    bars = _daily(date(2026, 8, 14), 80)
    stored = classify_history(
        "us_equity", "SPY", bars, tape="ibkr_stored", pull_limit=2000
    )
    assert stored.channel == CHANNEL_EXCLUDE
    assert stored.reason == "tws_unavailable"
    assert stored.five_year_backtest is False
    small_window = classify_history(
        "us_equity", "SPY", bars, tape="ibkr", pull_limit=80
    )
    assert small_window.channel == CHANNEL_EXCLUDE
    assert small_window.reason == "cache_too_short"
    assert small_window.channel != CHANNEL_SHORT_PAPER


def test_mes_three_year_own_source_does_not_splice_es():
    bars = _daily(date(2023, 1, 1), 3 * 365 + 2)
    out = classify_history("us_future", "MES", bars, tape="ibkr", pull_limit=1200)
    assert out.channel == CHANNEL_MES
    assert out.mes_three_year is True
    assert out.five_year_backtest is False
    assert out.channel != CHANNEL_SHORT_PAPER
    short = _daily(date(2025, 1, 1), 400)
    skipped = classify_history(
        "us_future", "MES", short, tape="ibkr", pull_limit=1200, coverage_complete=True
    )
    assert skipped.channel == CHANNEL_EXCLUDE
    assert skipped.reason == "mes_too_short"
    assert skipped.channel != CHANNEL_OBSERVE
    assert ibkr_history_roots("MES", "us_future") == ("MES",)
    assert "ES" not in ibkr_history_roots("MES", "us_future")
    assert listing_day_as_of("1990-01-02", date(2026, 11, 14), None) == date(1990, 1, 2)
    fi_plan = ibkr_equity_qualify_plan("FI", as_of="2026-11-14")
    assert fi_plan[0][0] == "FI"
    assert any(item[0] == "FISV" for item in fi_plan)


def test_crypto_hourly_is_not_hit_by_five_year_or_short_rules():
    bars = generate_bars("BTCUSDT", n=80, timeframe="1h")
    out = classify_history("crypto_spot", "BTCUSDT", bars, tape="binance_public")
    assert out.channel == CHANNEL_CRYPTO
    assert out.five_year_backtest is False
    assert out.admit_eval is True
    assert out.admit_paper is True
    assert out.promotion_sleeve_id == "crypto_spot"
    assert research_bar_limit("crypto_spot") == 800
    assert research_bar_limit("us_equity") == 2000
    assert research_bar_limit("us_future") == 1200
    assert ibkr_daily_duration(2000) == "10 Y"
    assert ibkr_daily_duration(1200) == "5 Y"


def test_backtest_uses_channels(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("pulsar.runtime.listed_from_for_symbol", lambda symbol, data_dir=None: None)
    rt = _runtime(tmp_path)
    five = _daily(date(2019, 1, 1), 5 * 365 + 2, close=430.0)
    equity = rt.markets.get("ibkr_equity")
    equity.candles = lambda symbol, timeframe="1h", limit=500, _bars=five: list(_bars)[:limit]
    equity.tape_source = "ibkr"
    ok = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert ok["ok"] is True
    assert ok["history"]["history_channel"] == CHANNEL_FIVE_YEAR
    assert ok["history"]["five_year_backtest"] is True

    short = _daily(date(2023, 1, 1), 3 * 365 + 2, close=430.0)
    equity.candles = lambda symbol, timeframe="1h", limit=500, _bars=short: list(_bars)[:limit]
    isolated = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert isolated["ok"] is True
    assert isolated["history"]["history_channel"] == CHANNEL_SHORT_PAPER
    assert isolated["history"]["five_year_backtest"] is False

    year = _daily(date(2025, 1, 1), 400, close=430.0)
    equity.candles = lambda symbol, timeframe="1h", limit=500, _bars=year: list(_bars)[:limit]
    observe = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert observe["ok"] is True
    assert observe["history"]["history_channel"] == CHANNEL_OBSERVE
    assert observe["history"]["admit_paper"] is False

    tiny = _daily(date(2026, 6, 1), 80, close=430.0)
    equity.candles = lambda symbol, timeframe="1h", limit=500, _bars=tiny: list(_bars)[:limit]
    equity.tape_source = "ibkr_stored"
    excluded = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert excluded["ok"] is False
    assert excluded["history"]["history_channel"] == CHANNEL_EXCLUDE
    assert excluded["reason"] == "tws_unavailable"

    futures = rt.markets.get("ibkr_futures")
    mes = _daily(date(2023, 1, 1), 3 * 365 + 2, close=5200.0)
    futures.candles = lambda symbol, timeframe="1h", limit=500, _bars=mes: list(_bars)[:limit]
    futures.tape_source = "ibkr"
    mes_out = rt.backtest_asteroid("ast_rsi14_mr_us_future")
    assert mes_out["ok"] is True
    assert mes_out["history"]["history_channel"] == CHANNEL_MES
    assert mes_out["history"]["mes_three_year"] is True
    assert mes_out["history"]["five_year_backtest"] is False

    rt.begin_assembly_round()
    binance = rt.markets.get("binance_spot")
    btc = generate_bars("BTCUSDT", n=80, timeframe="1h")
    binance.candles = lambda symbol, timeframe="1h", limit=500, _bars=btc: list(_bars)[:limit]
    binance.tape_source = "binance_public"
    crypto = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")
    assert crypto["ok"] is True
    assert crypto["history"]["history_channel"] == CHANNEL_CRYPTO
    assert crypto["history"]["five_year_backtest"] is False


def test_backfill_only_lists_existing_daily_archives(tmp_path: Path):
    equity = tmp_path / "tapes" / "ibkr_equity"
    equity.mkdir(parents=True)
    (equity / "SPY_1d.json").write_text("{}", encoding="utf-8")
    (equity / "AAPL_1d.json").write_text("{}", encoding="utf-8")
    (equity / "SPY_1h.json").write_text("{}", encoding="utf-8")
    futures = tmp_path / "tapes" / "ibkr_futures"
    futures.mkdir(parents=True)
    (futures / "MES_1d.json").write_text("{}", encoding="utf-8")
    (futures / "MNQ_1d.json").write_text("{}", encoding="utf-8")
    assert existing_equity_daily_symbols(tmp_path) == ["AAPL", "SPY"]
    assert mes_daily_present(tmp_path) is True
    assert "MNQ" not in existing_equity_daily_symbols(tmp_path)


def _challenger():
    return next(spec for spec in candidate_universe() if spec.id != BASELINE_ID and spec.kind != "noise")


def test_machine_observe_and_short_paper_stay_isolated(tmp_path: Path):
    rt = _runtime(tmp_path)
    sleeve = SLEEVE_BY_ID["us_equity"]
    spec = _challenger()
    passed = GateReport(passed=True, reasons=[], metrics={})
    observe = classify_history(
        "us_equity",
        "SHORT1",
        _daily(date(2025, 1, 1), 400),
        tape="ibkr",
        pull_limit=2000,
    )
    rec = rt.validator.machine._dispose_sleeve(spec, sleeve, passed, False, verdict=observe)
    assert rec.state == "candidate"
    assert rec.reason == "observe_only_short_history"
    assert rec.sleeve_id == "us_equity"

    short = classify_history(
        "us_equity",
        "NEWIPO",
        _daily(date(2023, 1, 1), 3 * 365 + 2),
        tape="ibkr",
        pull_limit=2000,
    )
    rec = rt.validator.machine._dispose_sleeve(spec, sleeve, passed, False, verdict=short)
    assert rec.state == "paper"
    assert rec.sleeve_id == SHORT_EQUITY_SLEEVE_ID
    assert rec.reason == "isolated_short_paper"
    assert rt.db.champion_factor("us_equity") in {None, BASELINE_ID}

    five = classify_history(
        "us_equity",
        "SPY",
        _daily(date(2019, 1, 1), 5 * 365 + 2),
        tape="ibkr",
        pull_limit=2000,
    )
    rec = rt.validator.machine._dispose_sleeve(spec, sleeve, passed, False, verdict=five)
    assert rec.state == "paper"
    assert rec.sleeve_id == "us_equity"
    assert "isolated_short_paper" not in rec.reason
