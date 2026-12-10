"""Point-in-time US equity universe. Exact dates, not approximate search.

The mining universe is the wide sample. The selection stamp is the
watchlist (quote subscription). US equity strategies pick among local
research dailies; they are not caged to the watchlist or SCREEN.
Delisted names stay in the archive. TWS gaps are recorded; bars are never
invented.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from pulsar.research.universe.membership import (
    ibkr_symbol_for,
    load_membership_instruments,
    membership_dir,
    membership_stats,
    tables_mtime,
)
from pulsar.research.universe.tws_status import TWS_ABANDONED
from pulsar.sleeves import SCREEN, WATCHLISTS

UNIVERSE_DIR = ("universe", "us_equity")
OVERLAY_NAME = "overlay.json"
GAPS_NAME = "gaps.jsonl"
EVENTS_NAME = "events.jsonl"
_MEMBERS_CACHE: dict[
    str, tuple[tuple[Any, ...], list[dict[str, Any]], dict[str, list[dict[str, Any]]]]
] = {}


def parse_as_of(value: date | datetime | str | None) -> date:
    """Exact calendar day. No fuzzy retrieval."""

    if value is None:
        return datetime.now(timezone.utc).date()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return date.fromisoformat(text[:10])
    raise ValueError(f"时点必须是日历日期，不能近似检索：{value!r}")


def _parse_day(value: object) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) >= 10:
        return date.fromisoformat(text[:10])
    return None


def _copy_member(row: dict[str, Any]) -> dict[str, Any]:
    copied = dict(row)
    copied["tickers"] = [dict(item) for item in (row.get("tickers") or ())]
    return copied


def resolve_data_dir(data_dir: Path | None = None) -> Path | None:
    """Repo data/ is the default archive. Tests still pass an explicit tmp dir."""

    if data_dir is not None:
        return Path(data_dir)
    env = str(os.environ.get("PULSAR_DATA_DIR") or "").strip()
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "data"
        if (candidate / "universe" / "us_equity").exists():
            return candidate
    cwd = Path.cwd() / "data"
    if (cwd / "universe" / "us_equity").exists():
        return cwd
    return None


def _archive_root(data_dir: Path | None) -> Path | None:
    root = resolve_data_dir(data_dir)
    if root is None:
        return None
    return root.joinpath(*UNIVERSE_DIR)


def _load_overlay(data_dir: Path | None) -> dict[str, Any]:
    """只读成员状态和事件。缺口日志只走 gaps.jsonl，不进返回值。"""

    root = _archive_root(data_dir)
    if root is None:
        return {"members": [], "events": []}
    path = root / OVERLAY_NAME
    if not path.is_file():
        return {"members": [], "events": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"members": [], "events": []}
    if not isinstance(payload, dict):
        return {"members": [], "events": []}
    return {
        "members": list(payload.get("members") or []),
        "events": list(payload.get("events") or []),
    }


def _write_overlay(data_dir: Path | None, overlay: dict[str, Any]) -> None:
    """只写成员状态和事件。不把缺口日志再抄进来。"""

    root = _archive_root(data_dir)
    if root is None:
        return
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "members": [row for row in (overlay.get("members") or []) if isinstance(row, dict)],
        "events": [row for row in (overlay.get("events") or []) if isinstance(row, dict)],
    }
    (root / OVERLAY_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _members_cache_token(data_dir: Path | None) -> tuple[Any, ...]:
    folder = membership_dir(data_dir)
    root = _archive_root(data_dir)
    overlay = (root / OVERLAY_NAME) if root is not None else None
    overlay_mtime = overlay.stat().st_mtime if overlay is not None and overlay.is_file() else 0.0
    return (str(folder or ""), str(overlay or ""), tables_mtime(folder), overlay_mtime)


def _build_symbol_index(members: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for member in members:
        for name in _ticker_names(member):
            bucket = index.setdefault(name, [])
            if member not in bucket:
                bucket.append(member)
    return index


def _merged_bundle(
    data_dir: Path | None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    token = _members_cache_token(data_dir)
    cache_key = str(data_dir) if data_dir is not None else ""
    hit = _MEMBERS_CACHE.get(cache_key)
    if hit is not None and hit[0] == token:
        return hit[1], hit[2]
    rows = _build_merged_members(data_dir)
    index = _build_symbol_index(rows)
    _MEMBERS_CACHE[cache_key] = (token, rows, index)
    return rows, index


def _build_merged_members(data_dir: Path | None) -> list[dict[str, Any]]:
    """Mining members come from the homemade tables. Seed 508 is reference only."""

    by_id: dict[str, dict[str, Any]] = {}
    for row in load_membership_instruments(data_dir):
        by_id[str(row["instrument_id"])] = _copy_member(row)
    overlay = _load_overlay(data_dir)
    for row in overlay.get("members") or []:
        if not isinstance(row, dict):
            continue
        iid = str(row.get("instrument_id") or "").strip()
        if not iid:
            continue
        if iid not in by_id:
            by_id[iid] = _copy_member(row)
            continue
        current = by_id[iid]
        for key in ("con_id", "ibkr_symbol", "tws_history", "note", "exchange"):
            if row.get(key) not in (None, ""):
                current[key] = row.get(key)
        extra_tickers = [dict(item) for item in (row.get("tickers") or []) if isinstance(item, dict)]
        if extra_tickers:
            have = {(str(item.get("symbol")), str(item.get("start"))) for item in current["tickers"]}
            for item in extra_tickers:
                key = (str(item.get("symbol")), str(item.get("start")))
                if key not in have:
                    current["tickers"].append(item)
                    have.add(key)
        if row.get("last_bar_date") and not current.get("last_bar_date"):
            current["last_bar_date"] = row.get("last_bar_date")
    for iid, status in TWS_ABANDONED.items():
        current = by_id.get(iid)
        if current is None:
            continue
        current["tws_history"] = status["tws_history"]
        current["tws_qualify_blocked"] = True
        current["tws_abandon_reason"] = status["reason"]
    return [by_id[key] for key in sorted(by_id)]


def _merged_members(data_dir: Path | None) -> list[dict[str, Any]]:
    rows, _index = _merged_bundle(data_dir)
    return rows


def known_members(*, sleeve_id: str = "us_equity", data_dir: Path | None = None) -> list[dict[str, Any]]:
    """Every known name, including later-delisted ones. Nothing is dropped."""

    if sleeve_id != "us_equity":
        return _other_sleeve_members(sleeve_id)
    return _merged_members(data_dir)


def _other_sleeve_members(sleeve_id: str) -> list[dict[str, Any]]:
    names = SCREEN.get(sleeve_id) or WATCHLISTS.get(sleeve_id) or ()
    rows: list[dict[str, Any]] = []
    for symbol in names:
        rows.append(
            {
                "instrument_id": f"{sleeve_id}.{symbol.lower()}",
                "listed_from": None,
                "delisted_at": None,
                "exchange": None,
                "tickers": [{"symbol": symbol, "start": None, "end": None, "exchange": None}],
                "symbol": symbol,
                "tws_history": "available",
            }
        )
    return rows


def _ticker_on(member: dict[str, Any], as_of: date) -> dict[str, Any] | None:
    chosen: dict[str, Any] | None = None
    chosen_start: date | None = None
    for raw in member.get("tickers") or []:
        start = _parse_day(raw.get("start"))
        end = _parse_day(raw.get("end"))
        if start is not None and as_of < start:
            continue
        if end is not None and as_of > end:
            continue
        if chosen is None or (start is not None and (chosen_start is None or start >= chosen_start)):
            chosen = raw
            chosen_start = start
    return chosen


def _is_tradable(member: dict[str, Any], as_of: date) -> bool:
    """Keep still-listed names on the as_of roster.

    Official delisted_at and checked ticker windows decide listing.
    last_bar_date is source coverage, not a delist day. A name that is
    still listed, with an old last_bar or no TWS history, stays on the
    roster and is skipped later at estimate time.
    """

    listed = _parse_day(member.get("listed_from"))
    delisted = _parse_day(member.get("delisted_at"))
    if listed is not None and as_of < listed:
        return False
    if delisted is not None and as_of >= delisted:
        return False
    if _ticker_on(member, as_of) is None:
        return False
    return True


def tradable_as_of(
    as_of: date | datetime | str | None,
    *,
    sleeve_id: str = "us_equity",
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Names that were tradable on this exact day, with the ticker then in use."""

    day = parse_as_of(as_of)
    rows: list[dict[str, Any]] = []
    for member in known_members(sleeve_id=sleeve_id, data_dir=data_dir):
        if sleeve_id != "us_equity":
            ticker = (member.get("tickers") or [{}])[0]
            rows.append(
                {
                    "instrument_id": member.get("instrument_id"),
                    "symbol": ticker.get("symbol") or member.get("symbol"),
                    "exchange": member.get("exchange"),
                    "listed_from": member.get("listed_from"),
                    "delisted_at": member.get("delisted_at"),
                    "ibkr_symbol": ticker.get("ibkr_symbol") or ticker.get("symbol"),
                    "tws_history": member.get("tws_history"),
                }
            )
            continue
        if not _is_tradable(member, day):
            continue
        ticker = _ticker_on(member, day)
        if ticker is None:
            continue
        rows.append(_tradable_row(member, ticker))
    rows.sort(key=lambda item: (str(item.get("symbol") or ""), str(item.get("instrument_id") or "")))
    return rows


def _ticker_names(member: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for raw in member.get("tickers") or []:
        for key in ("symbol", "ibkr_symbol"):
            name = str(raw.get(key) or "").strip().upper()
            if name and name not in names:
                names.append(name)
    return names


def _tradable_row(member: dict[str, Any], ticker: dict[str, Any]) -> dict[str, Any]:
    symbol = str(ticker.get("symbol") or "").upper()
    aliases = _ticker_names(member)
    return {
        "instrument_id": member.get("instrument_id"),
        "symbol": symbol,
        "aliases": aliases,
        "exchange": ticker.get("exchange") or member.get("exchange"),
        "listed_from": member.get("listed_from"),
        "listed_from_kind": member.get("listed_from_kind"),
        "delisted_at": member.get("delisted_at"),
        "last_bar_date": member.get("last_bar_date"),
        "coverage_open": bool(member.get("coverage_open")),
        "ibkr_symbol": ticker.get("ibkr_symbol") or ibkr_symbol_for(symbol),
        "windows_verified": bool(member.get("windows_verified")),
        "tws_history": member.get("tws_history"),
        "tws_qualify_blocked": bool(member.get("tws_qualify_blocked")),
        "source": member.get("source") or "members_from_source",
    }


def member_for_symbol(
    symbol: str,
    *,
    as_of: date | datetime | str | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any] | None:
    """Look up one instrument by ticker.

    Historical queries must pass as_of. Without as_of, a unique alias still
    resolves (FB is META), but a reused ticker with no current window is
    empty: today BBBY is not a member, because the live code is NXH. Do not
    merge the two companies.
    """

    name = str(symbol or "").strip().upper()
    if not name:
        return None
    _rows, index = _merged_bundle(data_dir)
    hits = list(index.get(name) or [])
    if not hits:
        return None
    if as_of is not None:
        day = parse_as_of(as_of)
        then_match: list[dict[str, Any]] = []
        for member in hits:
            ticker = _ticker_on(member, day)
            if ticker is None:
                continue
            tname = str(ticker.get("symbol") or "").upper()
            tibkr = str(ticker.get("ibkr_symbol") or "").strip().upper()
            if name in {tname, tibkr}:
                then_match.append(member)
        if then_match:
            return then_match[0]
        return None
    if len(hits) == 1:
        return hits[0]
    for member in hits:
        for raw in member.get("tickers") or []:
            if str(raw.get("symbol") or "").upper() == name and raw.get("end") in (None, ""):
                return member
    return None


def members_for_symbol(symbol: str, *, data_dir: Path | None = None) -> list[dict[str, Any]]:
    """Every instrument that ever used this printed ticker. Reused codes stay split."""

    name = str(symbol or "").strip().upper()
    if not name:
        return []
    _rows, index = _merged_bundle(data_dir)
    return list(index.get(name) or [])


def tape_symbols_for(
    symbol: str,
    *,
    as_of: date | datetime | str | None = None,
    data_dir: Path | None = None,
) -> tuple[str, ...]:
    """Local daily files may be stored under today's ticker or an older one."""

    name = str(symbol or "").strip().upper()
    member = member_for_symbol(name, as_of=as_of, data_dir=data_dir)
    if member is None:
        return (name,) if name else tuple()
    names = _ticker_names(member)
    if name in names:
        names = [name, *[item for item in names if item != name]]
    return tuple(names)


def equity_quote_specs(
    symbol: str,
    *,
    as_of: date | datetime | str | None = None,
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Then-ticker first, then the same instrument's other codes.

    TWS uses ibkr_symbol plus exchange. A later user quote API can use
    the same then-ticker. This is not a second data vendor.
    """

    name = str(symbol or "").strip().upper()
    member = member_for_symbol(name, as_of=as_of, data_dir=data_dir)
    day = parse_as_of(as_of)
    if member is None:
        hits = members_for_symbol(name, data_dir=data_dir)
        if len(hits) == 1:
            member = hits[0]
    if member is None:
        ibkr = ibkr_symbol_for(name, data_dir)
        return [
            {
                "instrument_id": None,
                "symbol": name,
                "ibkr_symbol": ibkr,
                "exchange": None,
            }
        ]
    then = _ticker_on(member, day)
    windows = [dict(item) for item in (member.get("tickers") or [])]

    def _start_key(row: dict[str, Any]) -> date:
        return _parse_day(row.get("start")) or date.min

    ordered: list[dict[str, Any]] = []
    if then is not None:
        ordered.append(then)
    for row in sorted(windows, key=_start_key, reverse=True):
        if then is not None and str(row.get("symbol")) == str(then.get("symbol")):
            continue
        ordered.append(row)
    specs: list[dict[str, Any]] = []
    seen: set[tuple[str, str | None]] = set()
    for row in ordered:
        ticker = str(row.get("symbol") or "").strip().upper()
        ibkr = str(row.get("ibkr_symbol") or ibkr_symbol_for(ticker, data_dir) or "").strip()
        if " " not in ibkr:
            ibkr = ibkr.upper()
        exchange = str(row.get("exchange") or member.get("exchange") or "").strip().upper() or None
        key = (ibkr, exchange)
        if not ibkr or key in seen:
            continue
        seen.add(key)
        specs.append(
            {
                "instrument_id": member.get("instrument_id"),
                "symbol": ticker,
                "ibkr_symbol": ibkr,
                "exchange": exchange,
            }
        )
    return specs


def listed_from_for_symbol(
    symbol: str,
    *,
    as_of: date | datetime | str | None = None,
    data_dir: Path | None = None,
) -> str | None:
    member = member_for_symbol(symbol, as_of=as_of, data_dir=data_dir)
    if member is None:
        return None
    listed = member.get("listed_from")
    return str(listed) if listed else None


def selection_symbols(sleeve_id: str = "us_equity") -> tuple[str, ...]:
    """关注名单戳记。美股策略实际挑选见 local_picking_names。"""

    return tuple(WATCHLISTS.get(sleeve_id) or ())


def mining_universe_as_of(
    sleeve_id: str,
    as_of: date | datetime | str | None = None,
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    day = parse_as_of(as_of)
    members = tradable_as_of(day, sleeve_id=sleeve_id, data_dir=data_dir)
    stats = membership_stats(data_dir) if sleeve_id == "us_equity" else {}
    return {
        "kind": "factor_mining",
        "sleeve_id": sleeve_id,
        "as_of": day.isoformat(),
        "n": len(members),
        "members": members,
        "selection": list(selection_symbols(sleeve_id)),
        "selection_n": len(selection_symbols(sleeve_id)),
        "source": "members_from_source" if sleeve_id == "us_equity" else "not_us_equity_mining",
        "membership": stats,
    }


def record_tws_gap(
    data_dir: Path | None,
    *,
    instrument_id: str,
    symbol: str,
    reason: str,
    as_of: date | datetime | str | None = None,
    detail: str | None = None,
) -> dict[str, Any]:
    """Keep the name. Write the missing TWS history. Do not invent bars."""

    root = _archive_root(data_dir)
    gap = {
        "instrument_id": instrument_id,
        "symbol": symbol,
        "reason": reason,
        "detail": (detail or "")[:240],
        "as_of": parse_as_of(as_of).isoformat(),
    }
    if root is None:
        return gap
    status = str(TWS_ABANDONED.get(instrument_id, {}).get("tws_history") or "")
    if reason in {
        "tws_qualify_abandoned",
        "tws_history_unavailable",
        "tws_wrong_contract",
    }:
        status = reason
    elif not status:
        status = "gap"
    root.mkdir(parents=True, exist_ok=True)
    path = root / GAPS_NAME
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(gap, ensure_ascii=False) + "\n")
    overlay = _load_overlay(data_dir)
    members = list(overlay.get("members") or [])
    found = False
    for row in members:
        if str(row.get("instrument_id")) == instrument_id:
            row["tws_history"] = status
            found = True
            break
    if not found:
        members.append({"instrument_id": instrument_id, "tws_history": status})
    overlay["members"] = members
    overlay.pop("gaps", None)
    _write_overlay(data_dir, overlay)
    return gap


def record_listing_event(
    data_dir: Path | None,
    event: dict[str, Any],
) -> dict[str, Any]:
    """Append a listing, delisting, or ticker-change event. First-class archive."""

    payload = dict(event)
    payload.setdefault("recorded", datetime.now(timezone.utc).date().isoformat())
    root = _archive_root(data_dir)
    if root is None:
        return payload
    root.mkdir(parents=True, exist_ok=True)
    with (root / EVENTS_NAME).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    overlay = _load_overlay(data_dir)
    overlay.setdefault("events", []).append(payload)
    member = payload.get("member")
    if isinstance(member, dict) and member.get("instrument_id"):
        members = list(overlay.get("members") or [])
        iid = str(member["instrument_id"])
        by_id = {str(row.get("instrument_id")): row for row in members if isinstance(row, dict)}
        by_id[iid] = {**by_id.get(iid, {}), **member}
        overlay["members"] = list(by_id.values())
    _write_overlay(data_dir, overlay)
    return payload


def settle_overlay_status(data_dir: Path | None = None) -> dict[str, Any]:
    """去掉 overlay 里抄来的整份缺口日志。成员状态留下。不改 gaps.jsonl。"""

    root = _archive_root(data_dir)
    if root is None:
        return {"ok": False, "dropped": 0, "rewritten": False}
    path = root / OVERLAY_NAME
    if not path.is_file():
        return {"ok": True, "dropped": 0, "rewritten": False}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"ok": False, "dropped": 0, "rewritten": False}
    if not isinstance(payload, dict) or "gaps" not in payload:
        return {"ok": True, "dropped": 0, "rewritten": False}
    dropped = len(payload.get("gaps") or []) if isinstance(payload.get("gaps"), list) else 0
    _write_overlay(data_dir, payload)
    return {"ok": True, "dropped": dropped, "rewritten": True}


def load_gaps(data_dir: Path | None = None) -> list[dict[str, Any]]:
    """只读追加日志。overlay 里的旧缺口副本不算第二份日志。"""

    root = _archive_root(data_dir)
    rows: list[dict[str, Any]] = []
    if root is not None:
        path = root / GAPS_NAME
        if path.is_file():
            try:
                for line in path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    payload = json.loads(line)
                    if isinstance(payload, dict):
                        rows.append(payload)
            except (OSError, json.JSONDecodeError):
                pass
    cleaned: list[dict[str, Any]] = []
    have: set[tuple[str, str]] = set()
    for row in rows:
        iid = str(row.get("instrument_id") or "")
        reason = str(row.get("reason") or "")
        abandoned = TWS_ABANDONED.get(iid)
        if abandoned and reason not in {abandoned["reason"], abandoned["tws_history"]}:
            continue
        key = (iid, reason)
        if key in have:
            continue
        have.add(key)
        cleaned.append(row)
    for iid, status in TWS_ABANDONED.items():
        key = (iid, status["reason"])
        if key in have:
            continue
        cleaned.append(
            {
                "instrument_id": iid,
                "symbol": status["symbol"],
                "reason": status["reason"],
                "detail": status["detail"],
                "as_of": "2026-11-14",
            }
        )
        have.add(key)
    return cleaned
