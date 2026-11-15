from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.markets.remote import ibkr_equity_qualify_plan, ibkr_history_roots
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import (
    CHANNEL_EXCLUDE,
    CHANNEL_SHORT_PAPER,
    classify_history,
    listing_day_as_of,
)
from pulsar.research.mining_eval import estimate_factor_on_mining, research_mining_names
from pulsar.research.universe.store import (
    equity_quote_specs,
    known_members,
    member_for_symbol,
    record_tws_gap,
    selection_symbols,
    tape_symbols_for,
    tradable_as_of,
)
from pulsar.sleeves import WATCHLISTS


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close, volume=1.0))
    return bars


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def _row(rows: list[dict], symbol: str) -> dict:
    return next(item for item in rows if item["symbol"] == symbol)


def test_as_of_uses_then_ticker_not_today_for_known_renames():
    past = tradable_as_of("2018-06-01")
    names = _symbols(past)
    assert "FB" in names
    assert "META" not in names
    assert "FISV" in names
    assert "FI" not in names
    assert "SQ" in names
    assert "XYZ" not in names
    assert "COG" in names
    assert "CTRA" not in names
    assert "DISCA" in names
    assert "WBD" not in names
    assert "ANTM" in names
    assert "ELV" not in names
    assert "ABC" in names
    assert "COR" not in names
    assert "PKI" in names
    assert "RVTY" not in names
    assert _row(past, "FB")["instrument_id"] == "us.meta"
    assert _row(past, "FISV")["instrument_id"] == "us.fi"

    mid = tradable_as_of("2024-06-01")
    mid_names = _symbols(mid)
    assert "META" in mid_names
    assert "FB" not in mid_names
    assert "FI" in mid_names
    assert "FISV" not in mid_names
    assert "SQ" in mid_names
    assert "XYZ" not in mid_names
    assert "CTRA" in mid_names
    assert "COG" not in mid_names
    assert "WBD" in mid_names
    assert "DISCA" not in mid_names

    now = tradable_as_of("2026-11-14")
    now_names = _symbols(now)
    assert "META" in now_names
    assert "FI" in now_names
    assert "XYZ" in now_names
    assert "SQ" not in now_names
    assert _row(now, "META")["instrument_id"] == "us.meta"
    assert _row(now, "FI")["instrument_id"] == "us.fi"
    assert _row(now, "XYZ")["instrument_id"] == "us.sq"
    assert _row(mid, "CTRA")["instrument_id"] == "us.ctra"
    assert _row(mid, "WBD")["instrument_id"] == "us.wbd"


def test_research_names_keep_then_ticker_and_same_instrument():
    past = research_mining_names("us_equity", "2018-06-01")
    now = research_mining_names("us_equity", "2026-11-14")
    assert "FB" in _symbols(past)
    assert "META" not in _symbols(past)
    assert "META" in _symbols(now)
    assert "FB" not in _symbols(now)
    assert _row(past, "FB")["instrument_id"] == _row(now, "META")["instrument_id"]
    assert _row(past, "FISV")["instrument_id"] == _row(now, "FI")["instrument_id"]
    assert member_for_symbol("FB")["instrument_id"] == member_for_symbol("META")["instrument_id"]
    assert member_for_symbol("FISV")["instrument_id"] == member_for_symbol("FI")["instrument_id"]
    assert "FISV" in tape_symbols_for("FI")
    assert "META" in tape_symbols_for("FB")
    assert "XYZ" in tape_symbols_for("SQ")


def test_qualify_plan_uses_identity_and_does_not_invent_maps():
    fi = equity_quote_specs("FI", as_of="2026-11-14")
    assert fi[0]["ibkr_symbol"] == "FI"
    assert fi[0]["exchange"] == "NYSE"
    assert any(row["ibkr_symbol"] == "FISV" for row in fi)
    past_fi = equity_quote_specs("FISV", as_of="2018-06-01")
    assert past_fi[0]["ibkr_symbol"] == "FISV"
    assert any(row["ibkr_symbol"] == "FI" for row in past_fi)
    meta = ibkr_equity_qualify_plan("META", as_of="2026-11-14")
    assert meta[0][0] == "META"
    assert ("FB", "NASDAQ") in meta or any(item[0] == "FB" for item in meta)
    avb = equity_quote_specs("AVB", as_of="2026-11-14")
    assert {row["symbol"] for row in avb} == {"AVB"}
    wba = equity_quote_specs("WBA", as_of="2026-11-14")
    assert {row["symbol"] for row in wba} == {"WBA"}
    assert ibkr_history_roots("MES", "us_future") == ("MES",)
    assert "ES" not in ibkr_history_roots("MES", "us_future")
    assert ibkr_history_roots("FI", "us_equity") == ("FI",)


def test_mining_loads_same_instrument_tape_under_old_ticker(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    long_bars = _daily(date(2013, 1, 1), 9 * 365)
    store.save("META", "1d", long_bars, tape="ibkr")
    store.save("FI", "1d", long_bars, tape="ibkr")
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2018-06-01",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=False,
    )
    fetched = set(out["fetched"])
    estimated = {row["symbol"] for row in out["estimated"]}
    assert "FB" in fetched
    assert "META" not in fetched
    assert "FISV" in fetched
    assert "FI" not in fetched
    assert "FB" in estimated
    assert "FISV" in estimated
    assert set(out["selection"]) == set(WATCHLISTS["us_equity"])
    assert "FB" not in out["selection"]
    assert "FISV" not in out["selection"]


def test_cannot_qualify_gap_keeps_known_member(tmp_path: Path):
    before = {row["instrument_id"] for row in known_members(data_dir=tmp_path)}
    record_tws_gap(
        tmp_path,
        instrument_id="us.fi",
        symbol="FI",
        reason="tws_cannot_qualify",
        as_of="2026-11-14",
        detail="TWS 无法识别该合约。名单仍保留。",
    )
    after = known_members(data_dir=tmp_path)
    assert "us.fi" in {row["instrument_id"] for row in after}
    assert "us.fi" in before
    now = _symbols(tradable_as_of("2026-11-14", data_dir=tmp_path))
    assert "FI" in now
    assert selection_symbols("us_equity") == WATCHLISTS["us_equity"]
    assert "FI" not in selection_symbols("us_equity")
    assert "BBBY" not in selection_symbols("us_equity")


def test_five_year_listing_day_follows_backtest_as_of():
    as_of = date(2026, 11, 14)
    assert listing_day_as_of("1990-01-02", as_of, _daily(date(2024, 5, 7), 80)) == date(1990, 1, 2)
    short_bars = _daily(date(2023, 9, 14), 3 * 365 + 2)
    assert listing_day_as_of("2023-09-14", as_of, short_bars) == date(2023, 9, 14)
    long_short_cache = classify_history(
        "us_equity",
        "ODFL",
        _daily(date(2024, 5, 7), 920),
        tape="ibkr",
        pull_limit=2000,
        listed_from="1990-01-02",
        as_of=as_of,
        coverage_complete=True,
    )
    assert long_short_cache.channel == CHANNEL_EXCLUDE
    assert long_short_cache.reason == "tws_history_incomplete"
    short_ipo = classify_history(
        "us_equity",
        "ARM",
        short_bars,
        tape="ibkr",
        pull_limit=2000,
        listed_from="2023-09-14",
        as_of=as_of,
    )
    assert short_ipo.channel == CHANNEL_SHORT_PAPER
    assert short_ipo.channel != CHANNEL_EXCLUDE


def test_selection_and_delist_rules_stay_split():
    mining = research_mining_names("us_equity", "2021-11-01")
    names = _symbols(mining)
    assert "BBBY" in names
    assert "XLNX" in names
    assert selection_symbols("us_equity") == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert "BBBY" not in selection_symbols("us_equity")
    assert "FB" not in selection_symbols("us_equity")
    after = _symbols(research_mining_names("us_equity", "2023-10-01"))
    assert "BBBY" not in after
    assert "OSTK" in after
    assert "TWTR" not in after
    assert "SIVB" not in after
    crypto = research_mining_names("crypto_spot", "2021-11-01")
    mes = research_mining_names("us_future", "2021-11-01")
    assert crypto == []
    assert mes == []
