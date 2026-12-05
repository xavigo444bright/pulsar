from pathlib import Path

from pulsar.markets.identity_tws_audit import (
    HISTORY_SYMBOLS,
    QUALIFY_ONLY_SYMBOLS,
    load_identity_tws_audit,
)
from pulsar.markets.remote import ibkr_equity_qualify_plan
from pulsar.research.mining_eval import research_mining_names, universe_display
from pulsar.research.universe.membership import ibkr_symbol_for, is_excluded_share
from pulsar.research.universe.store import (
    equity_quote_specs,
    known_members,
    listed_from_for_symbol,
    member_for_symbol,
    mining_universe_as_of,
    selection_symbols,
    tradable_as_of,
)
from pulsar.sleeves import WATCHLISTS


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def _row(rows: list[dict], symbol: str) -> dict:
    return next(item for item in rows if item["symbol"] == symbol)


def test_original_bbby_leaves_mining_on_verified_delist():
    past = tradable_as_of("2021-11-01")
    last = tradable_as_of("2023-05-02")
    after = tradable_as_of("2023-05-03")
    later = tradable_as_of("2024-06-01")
    assert _row(past, "BBBY")["instrument_id"] == "us.bbby"
    assert _row(last, "BBBY")["instrument_id"] == "us.bbby"
    assert member_for_symbol("BBBY", as_of="2021-11-01")["instrument_id"] == "us.bbby"
    assert member_for_symbol("BBBY", as_of="2023-05-02")["instrument_id"] == "us.bbby"
    assert "BBBY" not in _symbols(after)
    assert "BBBY" not in _symbols(later)
    original = next(row for row in known_members() if row["instrument_id"] == "us.bbby")
    assert original["delisted_at"] == "2023-05-03"
    assert original["listed_from"] == "1996-01-02"
    assert original["delisted_at"] != "2023-09-29"


def test_reused_bbby_belongs_to_nxh_not_original():
    mid = tradable_as_of("2025-08-29")
    last = tradable_as_of("2026-08-14")
    nxh_day = tradable_as_of("2026-08-17")
    assert _row(mid, "BBBY")["instrument_id"] == "us.nxh"
    assert _row(last, "BBBY")["instrument_id"] == "us.nxh"
    assert "BBBY" not in _symbols(nxh_day)
    assert _row(nxh_day, "NXH")["instrument_id"] == "us.nxh"
    nxh = member_for_symbol("NXH", as_of="2026-08-17")
    assert nxh["instrument_id"] == "us.nxh"
    assert nxh["listed_from"] == "2002-05-30"
    assert nxh["listed_from"] != "1996-01-02"
    original = member_for_symbol("BBBY", as_of="2021-11-01")
    assert original["instrument_id"] != nxh["instrument_id"]
    assert {row["instrument_id"] for row in known_members() if row["instrument_id"] in {"us.bbby", "us.nxh"}} == {
        "us.bbby",
        "us.nxh",
    }


def test_verified_absent_delistings_are_in_archive_with_checked_dates():
    mining_2021 = _symbols(research_mining_names("us_equity", "2021-11-01"))
    mining_halt = _symbols(research_mining_names("us_equity", "2023-03-13"))
    assert "SBNY" in mining_2021
    assert "SBNY" not in mining_halt
    assert "SBNY" not in _symbols(research_mining_names("us_equity", "2024-06-01"))
    assert "SHLD" not in mining_2021
    assert "JCP" not in mining_2021
    by_id = {row["instrument_id"]: row for row in known_members()}
    assert by_id["us.sbny"]["listed_from"] == "2004-03-23"
    assert by_id["us.sbny"]["delisted_at"] == "2023-03-13"
    assert by_id["us.sbny"]["delisted_at"] != "2023-03-12"
    assert by_id["us.shld"]["listed_from"] == "2005-03-28"
    assert by_id["us.shld"]["listed_from"] != "1990-01-02"
    assert by_id["us.shld"]["delisted_at"] == "2018-10-24"
    assert by_id["us.shld"]["delisted_at"] != "2018-10-15"
    assert by_id["us.jcp"]["listed_from"] == "1996-01-02"
    assert by_id["us.jcp"]["delisted_at"] == "2020-05-18"
    assert by_id["us.jcp"]["delisted_at"] != "2020-05-20"


def test_verified_ended_names_leave_current_roster_and_stay_in_archive():
    past = _symbols(research_mining_names("us_equity", "2021-11-01"))
    now = _symbols(research_mining_names("us_equity", "2026-11-13"))
    by_id = {row["instrument_id"]: row for row in known_members()}
    assert "TWTR" in past
    assert "TWTR" not in _symbols(research_mining_names("us_equity", "2022-10-28"))
    assert "TWTR" in _symbols(research_mining_names("us_equity", "2022-10-27"))
    assert by_id["us.twtr"]["delisted_at"] == "2022-10-28"
    assert by_id["us.twtr"]["delisted_at"] != "2022-10-27"
    assert "SIVB" in past
    assert "SIVB" not in _symbols(research_mining_names("us_equity", "2023-03-10"))
    assert "SIVB" in _symbols(research_mining_names("us_equity", "2023-03-09"))
    assert by_id["us.sivb"]["delisted_at"] == "2023-03-10"
    assert by_id["us.sivb"]["delisted_at"] != "2023-03-27"
    assert by_id["us.sivb"]["listed_from"] == "2003-09-10"
    assert "FRC" in past
    assert "FRC" not in _symbols(research_mining_names("us_equity", "2023-05-02"))
    assert "FRC" in _symbols(research_mining_names("us_equity", "2023-05-01"))
    assert by_id["us.frc"]["delisted_at"] == "2023-05-02"
    assert by_id["us.frc"]["delisted_at"] != "2023-05-01"
    assert "ATVI" in past
    assert "ATVI" not in _symbols(research_mining_names("us_equity", "2023-10-13"))
    assert by_id["us.atvi"]["delisted_at"] == "2023-10-13"
    assert "XLNX" in past
    assert "XLNX" not in _symbols(research_mining_names("us_equity", "2022-02-14"))
    assert by_id["us.xlnx"]["delisted_at"] == "2022-02-14"
    assert "RAD" in past
    assert "RAD" not in _symbols(research_mining_names("us_equity", "2023-10-17"))
    assert by_id["us.rad"]["delisted_at"] == "2023-10-17"
    assert by_id["us.rad"]["delisted_at"] != "2023-10-18"
    for symbol in ("TWTR", "SIVB", "FRC", "ATVI", "XLNX", "RAD"):
        assert symbol not in now
    assert "CTRA" in now
    assert "WBD" in now
    assert {"us.twtr", "us.sivb", "us.frc", "us.atvi", "us.xlnx", "us.rad"}.issubset(set(by_id))


def test_hyphen_common_shares_included_preferreds_excluded():
    now = _symbols(tradable_as_of("2026-10-14"))
    for symbol in ("BRK-B", "BRK-A", "BF-B"):
        assert symbol in now
        assert is_excluded_share(symbol, "") is False
    assert "AAC-UN" not in now
    assert "ATH-PA" not in now
    assert "ZXZZT" not in now
    assert "BBBYW" not in now
    assert ibkr_symbol_for("BRK-B") == "BRK B"
    assert ibkr_symbol_for("BRK-A") == "BRK A"
    assert ibkr_symbol_for("BRKB") == "BRK B"
    assert ibkr_symbol_for("BRKA") == "BRK A"
    from pulsar.research.universe.membership import listing_symbol_for

    assert listing_symbol_for("BRKB") == "BRK-B"
    assert listing_symbol_for("BRKA") == "BRK-A"
    assert listing_symbol_for("BRK-B") == "BRK-B"
    brk_b = equity_quote_specs("BRK-B", as_of="2026-11-14")
    assert brk_b[0]["ibkr_symbol"] == "BRK B"
    plan = ibkr_equity_qualify_plan("BRK-B", as_of="2026-11-14")
    assert plan[0][0] == "BRK B"
    assert plan[0][0] != "BRK-B"
    assert ibkr_equity_qualify_plan("BRKB", as_of="2026-11-14")[0][0] == "BRK B"


def test_watchlist_and_spy_listing_and_dataset_end_unchanged():
    assert selection_symbols("us_equity") == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert selection_symbols("us_equity") == WATCHLISTS["us_equity"]
    mining = mining_universe_as_of("us_equity", "2024-06-01")
    assert mining["n"] > len(selection_symbols("us_equity"))
    assert "IWM" in _symbols(mining["members"])
    assert "IWM" not in selection_symbols("us_equity")
    board = universe_display("us_equity", "2021-11-01")
    assert board["separate"] is True
    assert board["selection"]["members"] == list(WATCHLISTS["us_equity"])
    assert "BBBY" in _symbols(board["mining"]["members"])
    assert "BBBY" not in board["selection"]["members"]
    assert listed_from_for_symbol("SPY") == "1996-01-02"
    assert listed_from_for_symbol("SPY") != "2018-11-29"
    after = tradable_as_of("2026-11-14")
    assert "AAPL" in _symbols(after)
    assert "SPY" in _symbols(after)
    assert _row(after, "AAPL").get("delisted_at") in (None, "")


def test_identity_tws_audit_record_keeps_delisted_in_archive():
    payload = load_identity_tws_audit(Path("data"))
    assert payload
    assert payload.get("kind") == "identity_tws_audit"
    assert payload.get("wrote_overlay") is False
    assert payload.get("wrote_gaps_jsonl") is False
    assert payload.get("wrote_backfill_progress") is False
    assert payload.get("wrote_offline_prices_into_tws") is False
    by_symbol = {str(row.get("symbol")): row for row in (payload.get("rows") or [])}
    for symbol in (*HISTORY_SYMBOLS, *QUALIFY_ONLY_SYMBOLS):
        assert symbol in by_symbol
        assert by_symbol[symbol].get("kept_in_archive") is True
        assert by_symbol[symbol].get("listed_from") != "2018-11-29"
    for symbol in QUALIFY_ONLY_SYMBOLS:
        row = by_symbol[symbol]
        assert row.get("qualify_only") is True
        assert row.get("history") is None
    assert by_symbol["FI"].get("qualified") is True
    assert (by_symbol["FI"].get("qualify") or {}).get("ibkr_symbol") == "FISV"
    assert (by_symbol["FI"].get("history") or {}).get("tape_kind") == "short_cache"
    assert (by_symbol["FI"].get("history") or {}).get("history_channel") == "short_cache"
    assert (by_symbol["FI"].get("history") or {}).get("history_channel") != "five_year"
    assert by_symbol["XYZ"].get("qualified") is True
    assert (by_symbol["XYZ"].get("qualify") or {}).get("ibkr_symbol") == "XYZ"
    assert (by_symbol["XYZ"].get("history") or {}).get("tape_kind") == "short_cache"
    assert by_symbol["CTRA"].get("qualified") is False
    assert (by_symbol["CTRA"].get("gap") or {}).get("reason") == "tws_qualify_abandoned"
    assert by_symbol["WBD"].get("qualified") is False
    assert (by_symbol["WBD"].get("gap") or {}).get("reason") == "tws_qualify_abandoned"
    assert (by_symbol["BRK-A"].get("qualify") or {}).get("ibkr_symbol") == "BRK A"
    assert (by_symbol["BRK-B"].get("qualify") or {}).get("ibkr_symbol") == "BRK B"
    assert (by_symbol["BRK-B"].get("ibkr_plan") or [{}])[0].get("ibkr_symbol") == "BRK B"
    assert (by_symbol["BRK-A"].get("history") or {}).get("tape_kind") == "short_cache"
    assert (by_symbol["BRK-B"].get("history") or {}).get("tape_kind") == "short_cache"
    assert by_symbol["SBNY"].get("qualified") is False
    assert (by_symbol["SBNY"].get("gap") or {}).get("reason") == "tws_history_unavailable"
    assert by_symbol["SBNY"].get("pink_treated_as_nasdaq_history") is False
    assert by_symbol["SBNY"].get("history_complete") is False
    assert by_symbol["SHLD"].get("qualified") is False
    assert (by_symbol["SHLD"].get("gap") or {}).get("reason") == "tws_wrong_contract"
    assert by_symbol["SHLD"].get("refused_con_id") == 653579427
    assert by_symbol["SHLD"].get("used_for_backfill") is False
    assert by_symbol["JCP"].get("qualified") is False
    assert (by_symbol["JCP"].get("gap") or {}).get("reason") == "tws_qualify_abandoned"
    assert by_symbol["FI"].get("cache_start_used_as_listed_from") is not True
