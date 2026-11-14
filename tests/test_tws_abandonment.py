from collections import Counter
from pathlib import Path

from pulsar.markets.identity_tws_audit import HISTORY_KEEP, load_identity_tws_audit
from pulsar.markets.remote import qualify_ibkr_equity
from pulsar.research.mining_eval import MINING_DISPLAY_LIMIT, research_mining_names, universe_display
from pulsar.research.universe.membership import REFUSED_CHANGE_PAIRS, identity_pair_refused
from pulsar.research.universe.store import (
    equity_quote_specs,
    known_members,
    load_gaps,
    member_for_symbol,
    mining_universe_as_of,
    selection_symbols,
)
from pulsar.research.universe.tws_status import (
    TWS_ABANDONED,
    reject_qualified_contract,
    tws_contract_refused,
    tws_qualify_blocked,
)
from pulsar.research.universe.us_equity_seed import LIVE_SYMBOLS, seed_members
from pulsar.sleeves import WATCHLISTS


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def test_sbny_shld_jcp_stay_in_archive_after_tws_abandonment():
    by_id = {row["instrument_id"]: row for row in known_members()}
    assert "us.sbny" in by_id
    assert "us.shld" in by_id
    assert "us.jcp" in by_id
    assert by_id["us.sbny"]["delisted_at"] == "2023-03-13"
    assert by_id["us.shld"]["delisted_at"] == "2018-10-24"
    assert by_id["us.jcp"]["delisted_at"] == "2020-05-18"
    mining_2021 = _symbols(research_mining_names("us_equity", "2021-11-01"))
    assert "SBNY" in mining_2021
    assert "SHLD" not in mining_2021
    assert "JCP" not in mining_2021


def test_shld_arca_contract_is_not_used_for_backfill():
    blocked = tws_qualify_blocked("us.shld", "SHLD")
    assert blocked is not None
    assert blocked["reason"] == "tws_wrong_contract"
    assert tws_contract_refused("SHLD", "ARCA", 653579427) == "tws_wrong_contract"
    refused = reject_qualified_contract(
        {
            "ok": True,
            "symbol": "SHLD",
            "ibkr_symbol": "SHLD",
            "primary_exchange": "ARCA",
            "con_id": 653579427,
        }
    )
    assert refused["ok"] is False
    assert refused["history_complete"] is False
    assert refused["reason"] == "tws_wrong_contract"
    out = qualify_ibkr_equity("SHLD", "127.0.0.1", 7497, 1)
    assert out["ok"] is False
    assert out["reason"] == "tws_wrong_contract"
    assert out["history_complete"] is False


def test_sbny_pink_is_not_nasdaq_history_complete():
    blocked = tws_qualify_blocked("us.sbny", "SBNY")
    assert blocked is not None
    assert blocked["reason"] == "tws_history_unavailable"
    assert tws_contract_refused("SBNY", "PINK", 28488706) == "tws_history_unavailable"
    refused = reject_qualified_contract(
        {
            "ok": True,
            "symbol": "SBNY",
            "ibkr_symbol": "SBNY",
            "primary_exchange": "PINK",
            "con_id": 28488706,
        }
    )
    assert refused["ok"] is False
    assert refused["history_complete"] is False
    out = qualify_ibkr_equity("SBNY", "127.0.0.1", 7497, 1)
    assert out["ok"] is False
    assert out["reason"] == "tws_history_unavailable"
    assert out["history_complete"] is False


def test_ctra_wbd_keep_as_of_maps_and_are_not_requalified():
    assert tws_qualify_blocked("us.ctra", "CTRA")["reason"] == "tws_qualify_abandoned"
    assert tws_qualify_blocked("us.wbd", "WBD")["reason"] == "tws_qualify_abandoned"
    ctra_now = equity_quote_specs("CTRA", as_of="2024-06-01")
    ctra_then = equity_quote_specs("CTRA", as_of="2018-06-01")
    wbd_now = equity_quote_specs("WBD", as_of="2024-06-01")
    wbd_then = equity_quote_specs("WBD", as_of="2018-06-01")
    assert any(spec.get("ibkr_symbol") == "COG" for spec in ctra_then)
    assert any(spec.get("ibkr_symbol") == "CTRA" for spec in ctra_now)
    assert any(spec.get("ibkr_symbol") == "DISCA" for spec in wbd_then)
    assert any(spec.get("ibkr_symbol") == "WBD" for spec in wbd_now)
    assert qualify_ibkr_equity("CTRA", "127.0.0.1", 7497, 1)["reason"] == "tws_qualify_abandoned"
    assert qualify_ibkr_equity("WBD", "127.0.0.1", 7497, 1)["reason"] == "tws_qualify_abandoned"
    for symbol in ("AVB", "BK", "DFS", "EA", "EQR", "HOLX", "IPG", "K", "KVUE", "MMC", "WBA"):
        assert tws_qualify_blocked(f"us.{symbol.lower()}", symbol) is None


def test_member_for_symbol_without_as_of_keeps_bbby_and_nxh_split():
    assert member_for_symbol("BBBY") is None
    assert member_for_symbol("NXH")["instrument_id"] == "us.nxh"
    assert member_for_symbol("BBBY", as_of="2021-11-01")["instrument_id"] == "us.bbby"
    assert member_for_symbol("BBBY", as_of="2025-08-29")["instrument_id"] == "us.nxh"
    assert member_for_symbol("FB")["instrument_id"] == member_for_symbol("META")["instrument_id"]
    assert identity_pair_refused("BBBY", "NXH") is True
    assert identity_pair_refused("OSTK", "BBBY") is True
    assert ("BBBY", "NXH") in REFUSED_CHANGE_PAIRS


def test_default_gap_read_sees_tws_abandonment_without_data_dir():
    gaps = load_gaps()
    by_id = {str(row.get("instrument_id")): row for row in gaps}
    assert by_id["us.ctra"]["reason"] == "tws_qualify_abandoned"
    assert by_id["us.wbd"]["reason"] == "tws_qualify_abandoned"
    assert by_id["us.jcp"]["reason"] == "tws_qualify_abandoned"
    assert by_id["us.sbny"]["reason"] == "tws_history_unavailable"
    assert by_id["us.shld"]["reason"] == "tws_wrong_contract"
    members = {row["instrument_id"]: row for row in known_members()}
    assert members["us.ctra"]["tws_history"] == "tws_qualify_abandoned"
    assert members["us.shld"]["tws_history"] == "tws_wrong_contract"
    board = universe_display("us_equity", "2021-11-01")
    gap_ids = {str(row.get("instrument_id")) for row in board["gaps"]["rows"]}
    assert {"us.ctra", "us.wbd", "us.jcp", "us.sbny", "us.shld"}.issubset(gap_ids)


def test_watchlist_is_not_replaced_and_display_cap_does_not_shrink_mining():
    assert selection_symbols("us_equity") == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert selection_symbols("us_equity") == WATCHLISTS["us_equity"]
    mining = mining_universe_as_of("us_equity", "2021-11-01")
    names = research_mining_names("us_equity", "2021-11-01")
    board = universe_display("us_equity", "2021-11-01")
    assert mining["n"] == len(names)
    assert board["mining"]["n"] == len(names)
    assert board["mining"]["capped"] is False
    assert board["mining"]["display_limit"] == MINING_DISPLAY_LIMIT
    assert board["mining"]["n"] > board["mining"]["display_limit"]
    assert len(board["mining"]["members"]) == board["mining"]["n"]
    assert board["selection"]["members"] == list(WATCHLISTS["us_equity"])
    assert "IWM" in _symbols(names)
    assert "IWM" not in board["selection"]["members"]


def test_seed_live_symbols_drop_sq_and_duplicate_tail():
    counts = Counter(LIVE_SYMBOLS)
    assert "SQ" not in LIVE_SYMBOLS
    assert "XYZ" in LIVE_SYMBOLS
    assert counts["WBA"] == 1
    assert counts["INTC"] == 1
    assert counts["GE"] == 1
    assert counts["PARA"] == 1
    assert counts["PYPL"] == 1
    seed = {row["instrument_id"]: row for row in seed_members()}
    assert seed["us.bbby"]["delisted_at"] == "2023-05-03"
    assert seed["us.sbny"]["delisted_at"] == "2023-03-13"
    assert seed["us.shld"]["delisted_at"] == "2018-10-24"
    assert seed["us.jcp"]["delisted_at"] == "2020-05-18"


def test_identity_audit_keeps_fi_xyz_brk_success_as_short_cache():
    payload = load_identity_tws_audit(Path("data"))
    by_symbol = {str(row.get("symbol")): row for row in (payload.get("rows") or [])}
    assert HISTORY_KEEP == ("FI", "XYZ", "BRK-A", "BRK-B")
    for symbol in HISTORY_KEEP:
        assert by_symbol[symbol].get("qualified") is True
        assert (by_symbol[symbol].get("history") or {}).get("tape_kind") == "short_cache"
        assert (by_symbol[symbol].get("history") or {}).get("history_channel") != "five_year"
    assert by_symbol["FI"].get("listed_from") != "2018-11-29"
    abandoned = set(TWS_ABANDONED)
    assert abandoned == {"us.ctra", "us.wbd", "us.jcp", "us.sbny", "us.shld"}
