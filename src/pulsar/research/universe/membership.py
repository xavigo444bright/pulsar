"""Read the homemade US equity membership tables.

This is the mining-universe source. Selection stays on the watchlist.
Offline adjusted prices are never written into TWS tapes.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pulsar.research.universe.us_equity_seed import IBKR_SYMBOL, RENAMED

DATASET_START = date(1996, 1, 2)
DATASET_END = date(2026, 10, 14)
NEAR_END = frozenset({date(2026, 10, 14), date(2026, 10, 13), date(2026, 10, 12)})
SNAPSHOT_TIME = "2026-11-14T19:12:00+08:00"

EXCLUDE_NOTE_MARKERS = (
    "possible_unit_suffix",
    "possible_warrant_suffix",
    "test_symbol",
)
# Incomplete StockAnalysis pairs. Do not treat as identity.
REFUSED_CHANGE_PAIRS = frozenset({("BBBY", "NXH"), ("OSTK", "BBBY")})


def identity_pair_refused(left: str, right: str) -> bool:
    """StockAnalysis reuse pairs are not the same instrument."""

    a = str(left or "").strip().upper()
    b = str(right or "").strip().upper()
    if not a or not b or a == b:
        return False
    return (a, b) in REFUSED_CHANGE_PAIRS or (b, a) in REFUSED_CHANGE_PAIRS


VERIFIED_TABLES = (
    "members_from_source.csv",
    "members_web_supplement.csv",
    "instruments.csv",
    "verified_instrument_windows.csv",
    "verified_delistings.csv",
    "hyphen_share_classes.csv",
)

_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_HYPHEN_CACHE: dict[str, tuple[float, dict[str, dict[str, str]]]] = {}


def membership_dir(data_dir: Path | None = None) -> Path | None:
    """Find the copied membership tables. Do not require them under tmp test dirs."""

    candidates: list[Path] = []
    if data_dir is not None:
        root = Path(data_dir)
        candidates.append(root / "universe" / "us_equity" / "membership")
        candidates.append(root / "data" / "universe" / "us_equity" / "membership")
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent / "data" / "universe" / "us_equity" / "membership")
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if (path / "members_from_source.csv").is_file():
            return path
    return None


def tables_mtime(folder: Path | None) -> float:
    if folder is None:
        return 0.0
    total = 0.0
    for name in VERIFIED_TABLES:
        path = folder / name
        if path.is_file():
            total += path.stat().st_mtime
    return total


def _parse_day(value: object) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return date.fromisoformat(text[:10])
    return None


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_hyphen_share_classes(data_dir: Path | None = None) -> dict[str, dict[str, str]]:
    folder = membership_dir(data_dir)
    if folder is None:
        return {}
    path = folder / "hyphen_share_classes.csv"
    mtime = path.stat().st_mtime if path.is_file() else 0.0
    key = str(folder)
    hit = _HYPHEN_CACHE.get(key)
    if hit and hit[0] == mtime:
        return dict(hit[1])
    rows: dict[str, dict[str, str]] = {}
    for raw in _read_csv(path):
        symbol = str(raw.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        rows[symbol] = {
            "symbol": symbol,
            "hyphen_suffix": str(raw.get("hyphen_suffix") or ""),
            "class": str(raw.get("class") or ""),
            "mining_action": str(raw.get("mining_action") or "").strip().lower(),
            "ibkr_symbol": str(raw.get("ibkr_symbol") or "").strip() or symbol.replace("-", " "),
            "notes": str(raw.get("notes") or ""),
        }
    _HYPHEN_CACHE[key] = (mtime, rows)
    return dict(rows)


def listing_symbol_for(symbol: str, data_dir: Path | None = None) -> str:
    """名单写法。连字符类股保留连字符；BRKB 收成 BRK-B。"""

    name = str(symbol or "").strip().upper()
    if not name:
        return ""
    cleaned = "".join(ch for ch in name if ch.isalnum() or ch == "-").strip("-")
    if not cleaned:
        return ""
    rows = load_hyphen_share_classes(data_dir)
    if cleaned in rows:
        return cleaned
    compact = "".join(ch for ch in cleaned if ch.isalnum())
    for key in rows:
        if "".join(ch for ch in key if ch.isalnum()) == compact:
            return key
    return cleaned


def ibkr_symbol_for(symbol: str, data_dir: Path | None = None) -> str:
    name = str(symbol or "").strip().upper()
    if not name:
        return ""
    listing = listing_symbol_for(name, data_dir)
    hyphen = load_hyphen_share_classes(data_dir).get(listing)
    if hyphen and hyphen.get("ibkr_symbol"):
        return str(hyphen["ibkr_symbol"])
    compact = "".join(ch for ch in listing if ch.isalnum())
    mapped = IBKR_SYMBOL.get(listing) or IBKR_SYMBOL.get(compact) or IBKR_SYMBOL.get(name)
    if mapped:
        return mapped
    if "-" in listing:
        return listing.replace("-", " ")
    return listing


def is_excluded_share(symbol: str, notes: str, data_dir: Path | None = None) -> bool:
    name = str(symbol or "").strip().upper()
    text = str(notes or "")
    hyphen = load_hyphen_share_classes(data_dir).get(name)
    if hyphen:
        return hyphen.get("mining_action") != "include"
    if name == "ZXZZT":
        return True
    if "-" in name:
        return True
    return any(marker in text for marker in EXCLUDE_NOTE_MARKERS)


def coverage_still_open(last_bar: date | None, *, status: str = "") -> bool:
    """last_bar_date is coverage, not an official delist.

    The dataset end is not a mass delisting. Names that stop on
    2026-10-14 / 13 / 12 stay listed after that day unless a checked
    event says otherwise.
    """

    if str(status or "") in {"listed", "absent_from_offline_tape"}:
        return True
    if last_bar is None:
        return True
    if last_bar in NEAR_END or last_bar >= DATASET_END:
        return True
    return False


def _windows_from_renamed() -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in RENAMED:
        iid = str(row["instrument_id"])
        tickers = [dict(item) for item in (row.get("tickers") or ())]
        current = ""
        for item in tickers:
            if item.get("end") in (None, ""):
                current = str(item.get("symbol") or "").upper()
            item["ibkr_symbol"] = ibkr_symbol_for(str(item.get("symbol") or ""))
        groups[iid] = {
            "instrument_id": iid,
            "listed_from": row.get("listed_from"),
            "listed_from_kind": row.get("listed_from_kind"),
            "exchange": row.get("exchange"),
            "tickers": tickers,
            "current_symbol": current,
            "note": row.get("note") or "",
            "windows_verified": False,
        }
    return groups


def _windows_from_instruments(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        key = str(row.get("instrument_id") or "").strip().upper()
        if not key:
            continue
        grouped.setdefault(key, []).append(row)
    out: dict[str, dict[str, Any]] = {}
    for key, items in grouped.items():
        iid = f"us.{key.lower()}"
        tickers: list[dict[str, Any]] = []
        current = key
        exchange = None
        listed_from = None
        official_name = ""
        for item in items:
            symbol = str(item.get("symbol") or "").strip().upper()
            start = item.get("ticker_valid_from") or item.get("official_listed_from")
            end = item.get("ticker_valid_to") or None
            if end == "":
                end = None
            exch = str(item.get("current_exchange") or "").strip() or None
            tickers.append(
                {
                    "symbol": symbol,
                    "start": start,
                    "end": end,
                    "exchange": exch,
                    "ibkr_symbol": ibkr_symbol_for(symbol),
                }
            )
            if str(item.get("is_current_symbol") or "").lower() == "true":
                current = symbol
                exchange = exch
                official_name = item.get("official_name") or official_name
            listed_from = listed_from or item.get("official_listed_from")
        out[iid] = {
            "instrument_id": iid,
            "listed_from": listed_from,
            "listed_from_kind": "official",
            "exchange": exchange,
            "tickers": tickers,
            "current_symbol": current,
            "note": official_name,
            "windows_verified": False,
        }
    return out


def _windows_from_verified(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        iid = str(row.get("instrument_id") or "").strip()
        if not iid:
            continue
        grouped.setdefault(iid, []).append(row)
    out: dict[str, dict[str, Any]] = {}
    for iid, items in grouped.items():
        tickers: list[dict[str, Any]] = []
        current = ""
        exchange = None
        listed_from = None
        official_listed = None
        official_name = ""
        cik = ""
        note = ""
        role = ""
        for item in items:
            symbol = str(item.get("symbol") or "").strip().upper()
            start = item.get("ticker_valid_from")
            end = item.get("ticker_valid_to") or None
            if end == "":
                end = None
            exch = str(item.get("exchange") or "").strip() or None
            tickers.append(
                {
                    "symbol": symbol,
                    "start": start,
                    "end": end,
                    "exchange": exch,
                    "ibkr_symbol": ibkr_symbol_for(symbol),
                }
            )
            if str(item.get("is_current_symbol") or "").lower() == "true":
                current = symbol
                exchange = exch
            listed_from = listed_from or item.get("pulsar_listed_from")
            official_listed = official_listed or item.get("official_listed_from") or None
            official_name = item.get("official_name") or official_name
            cik = item.get("cik") or cik
            note = item.get("notes") or note
            role = item.get("role") or role
            if not current and end in (None, ""):
                current = symbol
                exchange = exchange or exch
        out[iid] = {
            "instrument_id": iid,
            "listed_from": listed_from,
            "listed_from_kind": "verified",
            "official_listed_from": official_listed or None,
            "exchange": exchange,
            "tickers": tickers,
            "current_symbol": current,
            "note": official_name,
            "cik": cik,
            "role": role,
            "membership_notes": note,
            "windows_verified": True,
        }
    return out


def _delistings_by_id(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for raw in rows:
        if str(raw.get("applies_to_as_of_filter") or "").strip().lower() != "true":
            continue
        iid = str(raw.get("instrument_id") or "").strip()
        if not iid:
            continue
        out[iid] = {
            "delisted_at": raw.get("delisted_at") or None,
            "membership_last_day": raw.get("membership_last_day") or None,
            "event_kind": raw.get("event_kind") or "",
            "event_date": raw.get("event_date") or "",
            "notes": raw.get("notes") or "",
        }
    return out


def _apply_verified_delistings(
    by_id: dict[str, dict[str, Any]],
    delistings: dict[str, dict[str, Any]],
) -> None:
    """Official delist events close listing. last_bar_date stays coverage."""

    for iid, event in delistings.items():
        row = by_id.get(iid)
        if row is None:
            continue
        delisted_at = event.get("delisted_at") or None
        last_day = event.get("membership_last_day") or None
        if delisted_at:
            row["delisted_at"] = delisted_at
            row["coverage_open"] = False
        last = _parse_day(last_day)
        if last is None:
            continue
        for item in row.get("tickers") or []:
            end = _parse_day(item.get("end"))
            if end is None or end > last:
                item["end"] = last_day


def _merge_groups(*packs: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for pack in packs:
        for iid, row in pack.items():
            if iid not in out:
                out[iid] = {
                    **row,
                    "tickers": [dict(item) for item in (row.get("tickers") or [])],
                }
                continue
            current = out[iid]
            if row.get("windows_verified"):
                current["tickers"] = [dict(item) for item in (row.get("tickers") or [])]
                for key in (
                    "listed_from",
                    "listed_from_kind",
                    "official_listed_from",
                    "exchange",
                    "current_symbol",
                    "note",
                    "cik",
                    "role",
                    "membership_notes",
                    "windows_verified",
                ):
                    if row.get(key) not in (None, ""):
                        current[key] = row.get(key)
                continue
            if current.get("windows_verified"):
                continue
            have = {
                (str(item.get("symbol")), str(item.get("start")))
                for item in current["tickers"]
            }
            for item in row.get("tickers") or []:
                key = (str(item.get("symbol")), str(item.get("start")))
                if key not in have:
                    current["tickers"].append(dict(item))
                    have.add(key)
            if row.get("current_symbol"):
                current["current_symbol"] = row["current_symbol"]
            if row.get("exchange"):
                current["exchange"] = row.get("exchange")
    return out


def _alias_index(groups: dict[str, dict[str, Any]]) -> dict[str, str]:
    aliases: dict[str, str] = {}
    verified_symbols: set[str] = set()
    for iid, row in groups.items():
        if row.get("windows_verified"):
            for item in row.get("tickers") or []:
                symbol = str(item.get("symbol") or "").upper()
                if symbol:
                    verified_symbols.add(symbol)
    for iid, row in groups.items():
        if row.get("windows_verified"):
            continue
        for item in row.get("tickers") or []:
            symbol = str(item.get("symbol") or "").upper()
            if symbol and symbol not in verified_symbols:
                aliases[symbol] = iid
        current = str(row.get("current_symbol") or "").upper()
        if current and current not in verified_symbols:
            aliases[current] = iid
    for left, right in REFUSED_CHANGE_PAIRS:
        if identity_pair_refused(left, right):
            aliases.pop(left, None)
            aliases.pop(right, None)
    aliases.pop("BYON", None)
    return aliases


def _verified_symbol_iids(groups: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for iid, row in groups.items():
        if not row.get("windows_verified"):
            continue
        for item in row.get("tickers") or []:
            symbol = str(item.get("symbol") or "").upper()
            if not symbol:
                continue
            bucket = out.setdefault(symbol, [])
            if iid not in bucket:
                bucket.append(iid)
    return out


def _member_from_verified(
    template: dict[str, Any],
    delistings: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    iid = str(template["instrument_id"])
    event = delistings.get(iid) or {}
    delisted_at = event.get("delisted_at") or None
    return {
        "instrument_id": iid,
        "listed_from": template.get("listed_from"),
        "listed_from_kind": template.get("listed_from_kind") or "verified",
        "official_listed_from": template.get("official_listed_from") or None,
        "delisted_at": delisted_at,
        "exchange": template.get("exchange"),
        "tickers": [dict(item) for item in (template.get("tickers") or [])],
        "note": template.get("note") or "",
        "cik": template.get("cik") or "",
        "tws_history": "gap" if str(template.get("role") or "").startswith("verified_delist") else "available",
        "last_bar_date": None,
        "coverage_open": delisted_at in (None, ""),
        "windows_verified": True,
        "source": "verified_instrument_windows",
        "membership_notes": template.get("membership_notes") or "",
        "role": template.get("role") or "",
    }


def load_membership_instruments(data_dir: Path | None = None) -> list[dict[str, Any]]:
    """Point-in-time instruments from the homemade tables, plus verified maps."""

    folder = membership_dir(data_dir)
    if folder is None:
        return []
    source_path = folder / "members_from_source.csv"
    mtime = tables_mtime(folder)
    cache_key = str(folder)
    hit = _CACHE.get(cache_key)
    if hit and hit[0] == mtime:
        return [dict(row) for row in hit[1]]

    source_rows = _read_csv(source_path)
    supplement = _read_csv(folder / "members_web_supplement.csv")
    instruments = _read_csv(folder / "instruments.csv")
    verified_rows = _read_csv(folder / "verified_instrument_windows.csv")
    delist_rows = _read_csv(folder / "verified_delistings.csv")
    hyphen = load_hyphen_share_classes(data_dir)
    groups = _merge_groups(
        _windows_from_renamed(),
        _windows_from_instruments(instruments),
        _windows_from_verified(verified_rows),
    )
    aliases = _alias_index(groups)
    verified_map = _verified_symbol_iids(groups)
    verified_iids = {iid for iid, row in groups.items() if row.get("windows_verified")}
    delistings = _delistings_by_id(delist_rows)

    by_id: dict[str, dict[str, Any]] = {}
    for iid in verified_iids:
        by_id[iid] = _member_from_verified(groups[iid], delistings)

    excluded_n = 0
    for raw in source_rows:
        symbol = str(raw.get("symbol") or "").strip().upper()
        notes = raw.get("notes") or ""
        if not symbol:
            continue
        if is_excluded_share(symbol, notes, data_dir):
            excluded_n += 1
            continue
        if symbol in verified_map:
            continue
        listed = raw.get("listed_from") or raw.get("first_bar_date")
        last = _parse_day(raw.get("last_bar_date"))
        iid = aliases.get(symbol) or f"us.{symbol.lower()}"
        if iid in verified_iids:
            continue
        if iid not in by_id:
            template = groups.get(iid, {})
            tickers = [dict(item) for item in (template.get("tickers") or [])]
            if not tickers:
                tickers = [
                    {
                        "symbol": symbol,
                        "start": listed,
                        "end": None,
                        "exchange": template.get("exchange"),
                        "ibkr_symbol": ibkr_symbol_for(symbol, data_dir),
                    }
                ]
            else:
                for item in tickers:
                    item["ibkr_symbol"] = ibkr_symbol_for(str(item.get("symbol") or ""), data_dir)
            by_id[iid] = {
                "instrument_id": iid,
                "listed_from": listed,
                "listed_from_kind": raw.get("listed_from_rule") or "first_bar",
                "delisted_at": None,
                "exchange": template.get("exchange"),
                "tickers": tickers,
                "note": template.get("note") or "",
                "tws_history": "available",
                "last_bar_date": raw.get("last_bar_date"),
                "coverage_open": coverage_still_open(last),
                "windows_verified": False,
                "source": "members_from_source",
                "membership_notes": notes,
            }
        else:
            current = by_id[iid]
            have = {str(item.get("symbol") or "").upper() for item in current["tickers"]}
            if symbol not in have:
                current["tickers"].append(
                    {
                        "symbol": symbol,
                        "start": listed,
                        "end": None,
                        "exchange": current.get("exchange"),
                        "ibkr_symbol": ibkr_symbol_for(symbol, data_dir),
                    }
                )
            cur_listed = _parse_day(current.get("listed_from"))
            new_listed = _parse_day(listed)
            if new_listed is not None and (cur_listed is None or new_listed < cur_listed):
                current["listed_from"] = listed
                current["listed_from_kind"] = raw.get("listed_from_rule") or current.get("listed_from_kind")
            cur_last = _parse_day(current.get("last_bar_date"))
            if last is not None and (cur_last is None or last > cur_last):
                current["last_bar_date"] = raw.get("last_bar_date")
            current["coverage_open"] = bool(current.get("coverage_open")) or coverage_still_open(last)

    for raw in supplement:
        symbol = str(raw.get("symbol") or "").strip().upper()
        status = raw.get("status") or ""
        maps_to = str(raw.get("maps_to_symbol") or "").strip().upper()
        if not symbol:
            continue
        if status.startswith("alias_of") or maps_to:
            continue
        iid = aliases.get(symbol) or f"us.{symbol.lower()}"
        if iid in verified_iids:
            continue
        pulsar_listed = raw.get("pulsar_listed_from") or raw.get("official_listed_from")
        template = groups.get(iid, {})
        tickers = [dict(item) for item in (template.get("tickers") or [])]
        if not tickers:
            tickers = [
                {
                    "symbol": symbol,
                    "start": pulsar_listed,
                    "end": None,
                    "exchange": raw.get("instrument_type"),
                    "ibkr_symbol": ibkr_symbol_for(symbol, data_dir),
                }
            ]
        by_id[iid] = {
            "instrument_id": iid,
            "listed_from": pulsar_listed,
            "listed_from_kind": "pulsar_listed_from",
            "official_listed_from": raw.get("official_listed_from"),
            "delisted_at": None,
            "exchange": template.get("exchange"),
            "tickers": tickers,
            "note": raw.get("official_name") or template.get("note") or "",
            "tws_history": "available",
            "last_bar_date": None,
            "cache_first_bar": raw.get("first_bar_date"),
            "cache_last_bar": raw.get("last_bar_date"),
            "coverage_open": True,
            "windows_verified": bool(template.get("windows_verified")),
            "source": "members_web_supplement",
            "membership_notes": "TWS short cache is coverage, not listing day.",
        }

    for iid, template in groups.items():
        if iid in verified_iids:
            continue
        if iid not in by_id:
            continue
        current = by_id[iid]
        have = {(str(item.get("symbol")), str(item.get("start"))) for item in current["tickers"]}
        for item in template.get("tickers") or []:
            key = (str(item.get("symbol")), str(item.get("start")))
            if key not in have:
                row = dict(item)
                row["ibkr_symbol"] = ibkr_symbol_for(str(row.get("symbol") or ""), data_dir)
                current["tickers"].append(row)
                have.add(key)
        verified = [dict(item) for item in (template.get("tickers") or [])]
        if verified:
            for item in verified:
                item["ibkr_symbol"] = ibkr_symbol_for(str(item.get("symbol") or ""), data_dir)
            current["tickers"] = verified
        if template.get("exchange"):
            current["exchange"] = template.get("exchange")

    leftover = []
    for iid in list(by_id):
        if iid in verified_iids:
            continue
        names = {str(item.get("symbol") or "").upper() for item in by_id[iid].get("tickers") or []}
        if names and names.issubset(set(verified_map)) and iid not in verified_iids:
            leftover.append(iid)
    for iid in leftover:
        by_id.pop(iid, None)

    hyphen_included = 0
    for symbol, row in hyphen.items():
        if row.get("mining_action") != "include":
            continue
        iid = f"us.{symbol.lower()}"
        if iid in by_id:
            for item in by_id[iid].get("tickers") or []:
                item["ibkr_symbol"] = row["ibkr_symbol"]
            hyphen_included += 1
            continue
        source = next((raw for raw in source_rows if str(raw.get("symbol") or "").upper() == symbol), None)
        if source is None:
            continue
        listed = source.get("listed_from") or source.get("first_bar_date")
        last = _parse_day(source.get("last_bar_date"))
        by_id[iid] = {
            "instrument_id": iid,
            "listed_from": listed,
            "listed_from_kind": source.get("listed_from_rule") or "first_bar",
            "delisted_at": None,
            "exchange": None,
            "tickers": [
                {
                    "symbol": symbol,
                    "start": listed,
                    "end": None,
                    "exchange": None,
                    "ibkr_symbol": row["ibkr_symbol"],
                }
            ],
            "note": row.get("notes") or "",
            "tws_history": "available",
            "last_bar_date": source.get("last_bar_date"),
            "coverage_open": coverage_still_open(last),
            "windows_verified": False,
            "source": "members_from_source",
            "membership_notes": source.get("notes") or "",
            "share_class": row.get("class") or "common_share_class",
        }
        hyphen_included += 1

    _apply_verified_delistings(by_id, delistings)

    rows = [by_id[key] for key in sorted(by_id)]
    for row in rows:
        row["excluded_share_classes_n"] = excluded_n
        row["membership_snapshot"] = SNAPSHOT_TIME
        row["source_n"] = len(source_rows)
        row["hyphen_included_n"] = hyphen_included
        row["verified_instrument_n"] = len(verified_iids)
    _CACHE[cache_key] = (mtime, rows)
    return [dict(row) for row in rows]


def membership_stats(data_dir: Path | None = None) -> dict[str, Any]:
    folder = membership_dir(data_dir)
    rows = load_membership_instruments(data_dir)
    excluded = int(rows[0]["excluded_share_classes_n"]) if rows else 0
    hyphen_included = int(rows[0].get("hyphen_included_n") or 0) if rows else 0
    verified_n = int(rows[0].get("verified_instrument_n") or 0) if rows else 0
    return {
        "folder": str(folder) if folder else None,
        "source_n": int(rows[0]["source_n"]) if rows else 0,
        "instrument_n": len(rows),
        "excluded_share_classes_n": excluded,
        "hyphen_included_n": hyphen_included,
        "verified_instrument_n": verified_n,
        "snapshot": SNAPSHOT_TIME,
        "dataset_start": DATASET_START.isoformat(),
        "dataset_end": DATASET_END.isoformat(),
        "seed_is_reference": True,
        "ticker_changes_csv_complete": False,
        "delistings_csv_complete": False,
        "verified_windows_complete_for_reuse": True,
    }
