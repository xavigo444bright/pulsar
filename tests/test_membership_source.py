from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.markets.tapes import TapeStore
from pulsar.research.history_gate import CHANNEL_SHORT_PAPER, classify_history
from pulsar.research.mining_eval import research_mining_names, universe_display
from pulsar.research.universe.membership import (
    is_excluded_share,
    load_membership_instruments,
    membership_stats,
)
from pulsar.research.universe.store import (
    listed_from_for_symbol,
    member_for_symbol,
    mining_universe_as_of,
    selection_symbols,
    tape_symbols_for,
    tradable_as_of,
)
from pulsar.research.universe.us_equity_seed import seed_members
from pulsar.sleeves import WATCHLISTS
from pulsar.ports.market import Bar


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def _row(rows: list[dict], symbol: str) -> dict:
    return next(item for item in rows if item["symbol"] == symbol)


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close, volume=1.0))
    return bars


def test_membership_table_is_mining_source_not_seed():
    stats = membership_stats()
    assert stats["source_n"] == 10084
    assert stats["instrument_n"] > 9000
    assert stats["excluded_share_classes_n"] > 300
    assert stats["ticker_changes_csv_complete"] is False
    assert stats["delistings_csv_complete"] is False
    mining = mining_universe_as_of("us_equity", "2021-11-01")
    assert mining["source"] == "members_from_source"
    assert mining["n"] > 1000
    assert mining["n"] > len(seed_members())
    assert mining["n"] > len(selection_symbols("us_equity"))


def test_as_of_rebuilds_including_later_ended_names():
    past = _symbols(research_mining_names("us_equity", "2021-11-01"))
    later = _symbols(research_mining_names("us_equity", "2024-06-01"))
    assert "TWTR" in past
    assert "SIVB" in past
    assert "XLNX" in past
    assert "ATVI" in past
    assert "TWTR" not in later
    assert "SIVB" not in later
    assert "AAPL" in later
    assert "ARM" not in past
    assert "ARM" in later
    assert "ABNB" in later


def test_watchlist_is_not_replaced_by_wide_table():
    selection = selection_symbols("us_equity")
    assert selection == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert selection == WATCHLISTS["us_equity"]
    mining = mining_universe_as_of("us_equity", "2024-06-01")
    names = _symbols(mining["members"])
    assert set(selection).issubset(names)
    assert mining["n"] > len(selection)
    assert "IWM" in names
    assert "IWM" not in selection
    assert "BBBY" not in selection
    board = universe_display("us_equity", "2021-11-01")
    assert board["separate"] is True
    assert board["selection"]["members"] == list(selection)
    assert board["selection"]["primary"] == "SPY"
    assert board["mining"]["n"] > 12
    assert "BBBY" in _symbols(board["mining"]["members"])
    assert "BBBY" not in board["selection"]["members"]


def test_fb_is_meta_alias_and_qqq_windows():
    assert member_for_symbol("FB")["instrument_id"] == member_for_symbol("META")["instrument_id"]
    assert member_for_symbol("QQQQ")["instrument_id"] == member_for_symbol("QQQ")["instrument_id"]
    instruments = load_membership_instruments()
    ids = {row["instrument_id"] for row in instruments}
    assert "us.fb" not in ids
    assert "us.qqqq" not in ids
    assert "us.meta" in ids
    assert "us.qqq" in ids
    meta_tickers = {str(item.get("symbol") or "") for item in member_for_symbol("META")["tickers"]}
    assert "MVRS" not in meta_tickers
    assert "FB" in _symbols(tradable_as_of("2018-06-01"))
    assert "META" not in _symbols(tradable_as_of("2018-06-01"))
    assert "META" in _symbols(tradable_as_of("2022-06-09"))
    assert "FB" not in _symbols(tradable_as_of("2022-06-09"))
    assert "QQQ" in _symbols(tradable_as_of("2004-11-30"))
    assert "QQQQ" not in _symbols(tradable_as_of("2004-11-30"))
    assert "QQQQ" in _symbols(tradable_as_of("2008-06-01"))
    assert "QQQ" not in _symbols(tradable_as_of("2008-06-01"))
    assert "QQQQ" in _symbols(tradable_as_of("2010-06-01"))
    assert "QQQ" in _symbols(tradable_as_of("2011-03-23"))
    assert "QQQQ" not in _symbols(tradable_as_of("2011-03-23"))


def test_spy_listed_from_is_not_tws_cache_start():
    assert listed_from_for_symbol("SPY") == "1996-01-02"
    assert listed_from_for_symbol("SPY") != "2018-11-29"
    assert listed_from_for_symbol("QQQ") == "1999-03-10"
    assert listed_from_for_symbol("IWM") == "2000-05-22"
    spy = next(row for row in load_membership_instruments() if row["instrument_id"] == "us.spy")
    assert spy.get("cache_first_bar") == "2018-11-29"
    assert spy["listed_from"] == "1996-01-02"
    bars = _daily(date(2018, 11, 29), 80)
    verdict = classify_history(
        "us_equity",
        "SPY",
        bars,
        tape="ibkr",
        pull_limit=2000,
        listed_from=listed_from_for_symbol("SPY"),
        as_of=date(2026, 11, 13),
    )
    assert verdict.channel != CHANNEL_SHORT_PAPER
    assert verdict.reason == "tws_history_incomplete"


def test_dataset_end_is_not_mass_delist():
    end = _symbols(tradable_as_of("2026-10-14"))
    after = _symbols(tradable_as_of("2026-11-14"))
    assert "AAPL" in end
    assert "AAPL" in after
    assert "MSFT" in after
    assert "SPY" in after
    assert "QQQ" in after
    assert len(after) > 1000
    aapl = _row(tradable_as_of("2026-11-14"), "AAPL")
    assert aapl.get("delisted_at") in (None, "")
    assert aapl.get("coverage_open") is True
    current = _symbols(tradable_as_of("2026-11-13"))
    assert "CTRA" in current
    assert "WBD" in current
    assert "JCP" not in current
    assert "SBNY" not in current
    assert "SHLD" not in current


def test_warrants_units_and_test_symbols_are_excluded():
    now = _symbols(tradable_as_of("2026-10-14"))
    assert "ZXZZT" not in now
    assert "AAC-UN" not in now
    assert "ATH-PA" not in now
    assert "AACOU" not in now
    assert "AACOW" not in now
    assert "BBBYW" not in now
    assert "BRK-B" in now
    assert "BRK-A" in now
    assert "BF-B" in now
    assert is_excluded_share("ZXZZT", "test_symbol") is True
    assert is_excluded_share("AAC-UN", "hyphen_suffix:UN(unit)") is True
    assert is_excluded_share("ATH-PA", "") is True
    assert is_excluded_share("BRK-B", "hyphen_suffix:B") is False
    assert is_excluded_share("AAPL", "") is False


def test_bbby_is_not_merged_with_nxh():
    original = member_for_symbol("BBBY", as_of="2021-11-01")
    reused = member_for_symbol("BBBY", as_of="2025-08-29")
    nxh = member_for_symbol("NXH", as_of="2026-08-17")
    assert original is not None
    assert reused is not None
    assert nxh is not None
    assert original["instrument_id"] == "us.bbby"
    assert reused["instrument_id"] == "us.nxh"
    assert nxh["instrument_id"] == "us.nxh"
    assert original["instrument_id"] != reused["instrument_id"]
    assert original["delisted_at"] == "2023-05-03"
    assert original["listed_from"] == "1996-01-02"
    assert nxh["listed_from"] == "2002-05-30"
    assert nxh["listed_from"] != "1996-01-02"
    assert _row(tradable_as_of("2023-05-02"), "BBBY")["instrument_id"] == "us.bbby"
    assert "BBBY" not in _symbols(tradable_as_of("2023-05-03"))
    assert "BBBY" not in _symbols(tradable_as_of("2024-06-01"))
    assert _row(tradable_as_of("2025-08-29"), "BBBY")["instrument_id"] == "us.nxh"
    assert _row(tradable_as_of("2026-08-14"), "BBBY")["instrument_id"] == "us.nxh"
    assert "BBBY" not in _symbols(tradable_as_of("2026-08-17"))
    assert _row(tradable_as_of("2026-08-17"), "NXH")["instrument_id"] == "us.nxh"


def test_fi_and_fisv_share_identity_but_not_tapes():
    assert member_for_symbol("FI")["instrument_id"] == "us.fi"
    assert member_for_symbol("FISV")["instrument_id"] == "us.fi"
    assert "FISV" in tape_symbols_for("FI")
    fi_path = TapeStore(Path("data"), "ibkr_equity")._path("FI", "1d")
    fisv_path = TapeStore(Path("data"), "ibkr_equity")._path("FISV", "1d")
    assert fi_path != fisv_path
