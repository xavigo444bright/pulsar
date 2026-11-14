"""Read-only TWS qualify / history check for verified identity maps.

Does not place orders. Does not write overlay.json, gaps.jsonl, or
backfill_progress.json. Does not copy offline adjusted prices into TWS
tapes. Existing TWS daily bars keep their timestamps.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pulsar.markets.offline_daily import EQUITY_VENUE, _pull_one
from pulsar.markets.remote import ping_ibkr, qualify_ibkr_equity
from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.markets.tapes import SHORT_CACHE_KIND, TapeStore
from pulsar.research.universe.store import (
    equity_quote_specs,
    known_members,
    listed_from_for_symbol,
    resolve_data_dir,
)
from pulsar.research.universe.tws_status import tws_qualify_blocked

AUDIT_NAME = "tws_identity_audit.json"

# Mapped names: qualify and, if still listed, merge TWS daily into the local tape.
# CTRA / WBD stay in this list so as_of maps remain visible; they are not re-qualified.
HISTORY_SYMBOLS = ("FI", "XYZ", "CTRA", "WBD", "BRK-A", "BRK-B")
HISTORY_KEEP = ("FI", "XYZ", "BRK-A", "BRK-B")
# Verified delistings: qualify only. Keep them in the archive either way.
QUALIFY_ONLY_SYMBOLS = ("SBNY", "SHLD", "JCP")
SHORT_CACHE_STARTS = frozenset({"2018-11-28", "2018-11-29"})


def _stamp_short_cache(history: dict[str, Any] | None) -> dict[str, Any] | None:
    """2000-bar TWS cache is short_cache, not a five-year channel stamp."""

    if not history:
        return history
    out = dict(history)
    try:
        n = int(out.get("n") or 0)
    except (TypeError, ValueError):
        n = 0
    first = str(out.get("first") or "")[:10]
    if n == 2000 or first in SHORT_CACHE_STARTS:
        out["tape_kind"] = SHORT_CACHE_KIND
        out["history_channel"] = SHORT_CACHE_KIND
        out["note"] = "2000 根短缓存，不是五年通道。listed_from 不是 2018-11-29。"
    return out


def audit_path(data_dir: Path) -> Path:
    return Path(data_dir) / "universe" / "us_equity" / AUDIT_NAME


def load_identity_tws_audit(data_dir: Path | None) -> dict[str, Any]:
    root = resolve_data_dir(data_dir)
    if root is None:
        return {}
    path = audit_path(root)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _archive_row(symbol: str, data_dir: Path) -> dict[str, Any] | None:
    name = str(symbol or "").strip().upper()
    for member in known_members(data_dir=data_dir):
        tickers = {
            str(item.get("symbol") or "").upper()
            for item in (member.get("tickers") or [])
        }
        if name in tickers or str(member.get("instrument_id") or "") == f"us.{name.lower()}":
            return member
    return None


def run_identity_tws_audit(
    data_dir: Path,
    *,
    host: str,
    port: int,
    client_id: int,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Qualify mapped names. Pull daily only for still-listed mapped names."""

    day = as_of or datetime.now(timezone.utc).date().isoformat()
    ping = ping_ibkr(host, port, client_id, timeout=6.0)
    rows: list[dict[str, Any]] = []
    store = TapeStore(data_dir, EQUITY_VENUE)
    limit = research_bar_limit("us_equity")
    for symbol in (*HISTORY_SYMBOLS, *QUALIFY_ONLY_SYMBOLS):
        qualify_only = symbol in QUALIFY_ONLY_SYMBOLS
        member = _archive_row(symbol, data_dir)
        specs = equity_quote_specs(symbol, as_of=day, data_dir=data_dir)
        listed_from = listed_from_for_symbol(symbol, as_of=day, data_dir=data_dir)
        if listed_from == "2018-11-29":
            listed_from = member.get("listed_from") if member else listed_from
        blocked = tws_qualify_blocked((member or {}).get("instrument_id"), symbol)
        row: dict[str, Any] = {
            "symbol": symbol,
            "instrument_id": (member or {}).get("instrument_id"),
            "qualify_only": qualify_only,
            "kept_in_archive": member is not None,
            "listed_from": listed_from or (member or {}).get("listed_from"),
            "delisted_at": (member or {}).get("delisted_at"),
            "ibkr_plan": [
                {"ibkr_symbol": spec.get("ibkr_symbol"), "exchange": spec.get("exchange")}
                for spec in specs
            ],
            "cache_start_used_as_listed_from": False,
        }
        if blocked:
            row.update(
                {
                    "qualified": False,
                    "tws_qualify_blocked": True,
                    "used_for_backfill": False,
                    "history_complete": False,
                    "history": None,
                    "qualify": {
                        "ok": False,
                        "ibkr_symbol": None,
                        "exchange": None,
                        "con_id": None,
                        "tried": [],
                        "reason": blocked["reason"],
                    },
                    "gap": {
                        "reason": blocked["reason"],
                        "detail": blocked["detail"],
                    },
                }
            )
            if symbol == "SHLD":
                row["refused_con_id"] = 653579427
                row["qualify"]["ibkr_symbol"] = "SHLD"
                row["qualify"]["exchange"] = "ARCA"
                row["qualify"]["con_id"] = 653579427
            if symbol == "SBNY":
                row["pink_treated_as_nasdaq_history"] = False
                row["qualify"]["ibkr_symbol"] = "SBNY"
                row["qualify"]["exchange"] = "PINK"
                row["qualify"]["con_id"] = 28488706
            rows.append(row)
            continue
        if not ping.get("ok"):
            row.update({"qualified": False, "reason": "tws_unavailable", "history": None})
            rows.append(row)
            continue
        qualified = qualify_ibkr_equity(
            symbol,
            host,
            port,
            client_id,
            qualify_specs=specs,
            data_dir=data_dir,
            as_of=day,
        )
        row["qualified"] = bool(qualified.get("ok"))
        row["qualify"] = {
            "ok": bool(qualified.get("ok")),
            "ibkr_symbol": qualified.get("ibkr_symbol"),
            "exchange": qualified.get("primary_exchange") or qualified.get("exchange"),
            "con_id": qualified.get("con_id"),
            "tried": qualified.get("tried") or [],
            "reason": qualified.get("reason"),
            "error": qualified.get("error"),
        }
        if qualify_only:
            row["history"] = None
            if not qualified.get("ok"):
                row["gap"] = {
                    "reason": qualified.get("reason") or "cannot_qualify",
                    "detail": "TWS 拉不到这只已核对退市股票的合约。成员档案仍保留，不编价格。",
                }
            rows.append(row)
            continue
        if not qualified.get("ok"):
            row["history"] = None
            row["gap"] = {
                "reason": qualified.get("reason") or "cannot_qualify",
                "detail": "TWS 无法识别该合约。名单仍保留。不确定的映射不编造。",
            }
            rows.append(row)
            continue
        pulled, err = _pull_one(
            store,
            symbol,
            sleeve_id="us_equity",
            asset="us_equity",
            host=host,
            port=port,
            client_id=client_id,
            limit=limit,
            qualify_specs=specs,
            data_dir=data_dir,
            as_of=day,
        )
        if err:
            row["history"] = None
            row["gap"] = {
                "reason": err.get("reason") or "backfill_failed",
                "detail": str(err.get("error") or "")[:180],
            }
        else:
            row["history"] = _stamp_short_cache(
                {
                    "n": (pulled or {}).get("n"),
                    "first": (pulled or {}).get("first"),
                    "last": (pulled or {}).get("last"),
                    "history_channel": (pulled or {}).get("history_channel"),
                    "listed_from": row["listed_from"],
                }
            )
            if (pulled or {}).get("first") == "2018-11-29" and row["listed_from"] == "2018-11-29":
                row["cache_start_used_as_listed_from"] = True
        rows.append(row)

    payload = {
        "kind": "identity_tws_audit",
        "as_of": day,
        "ping": ping,
        "wrote_overlay": False,
        "wrote_gaps_jsonl": False,
        "wrote_backfill_progress": False,
        "wrote_offline_prices_into_tws": False,
        "rows": rows,
        "updated": datetime.now(timezone.utc).isoformat(),
    }
    path = audit_path(Path(data_dir))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    payload["path"] = str(path)
    return payload
