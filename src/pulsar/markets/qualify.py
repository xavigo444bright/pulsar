"""Qualify a research archive before anyone upstairs may use it.

The file on disk is not rewritten. A failed check returns reasons and no bars.
This is not the realtime short cache.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar

DAILY_GAP_DAYS = 5
REASON_NOTE = {
    "empty": "没有 K 线",
    "duplicate_ts": "有重复时间",
    "out_of_order": "时间倒序",
    "inverted_ohlc": "高低价写反",
    "non_positive": "价格不是正数",
    "missing_timezone": "没有时区",
    "missing_session": "中间缺了行情",
}


def reason_notes(reasons: list[dict[str, Any]] | None, *, limit: int = 4) -> str:
    """Human notes for unqualified archives. Never emits protocol keys."""

    bits: list[str] = []
    for item in reasons or []:
        if not isinstance(item, dict):
            continue
        note = str(item.get("note") or REASON_NOTE.get(str(item.get("code") or ""), "")).strip()
        if not note:
            continue
        count = item.get("count")
        if isinstance(count, int) and count > 1:
            note = f"{note}（约 {count} 处）"
        bits.append(note)
        if len(bits) >= limit:
            break
    return "；".join(bits)


def qualify_research_bars(bars: list[Bar], *, timeframe: str) -> dict[str, Any]:
    """Return the same bars when they pass. Never drop a bad bar and keep the rest."""

    if not bars:
        return {"ok": False, "reasons": [_reason("empty", REASON_NOTE["empty"], 1)]}
    totals: dict[str, int] = {}
    examples: dict[str, list[str]] = {}

    def hit(code: str, example: str = "") -> None:
        totals[code] = totals.get(code, 0) + 1
        if not example:
            return
        bucket = examples.setdefault(code, [])
        if len(bucket) < 3:
            bucket.append(example)

    hourly = timeframe in {"1h", "60m"}
    daily = timeframe in {"1d", "1D"}
    prev: Bar | None = None
    for bar in bars:
        ts = bar.ts
        if ts.tzinfo is None:
            hit("missing_timezone", "")
        elif prev is not None and prev.ts.tzinfo is not None:
            label = ts.isoformat()
            if ts == prev.ts:
                hit("duplicate_ts", label)
            elif ts < prev.ts:
                hit("out_of_order", label)
            elif daily and (ts.date() - prev.ts.date()).days > DAILY_GAP_DAYS:
                hit("missing_session", label)
            elif hourly and (ts - prev.ts).total_seconds() != 3600:
                hit("missing_session", label)
        if not _prices_ok(bar):
            hit("non_positive", "")
        if bar.high < bar.low:
            hit("inverted_ohlc", "")
        if ts.tzinfo is not None:
            prev = bar
    if not totals:
        return {"ok": True, "reasons": []}
    reasons = [
        _reason(code, REASON_NOTE.get(code, code), count, examples.get(code) or [])
        for code, count in totals.items()
    ]
    return {"ok": False, "reasons": reasons}


def read_research_archive(
    data_dir: Path | None,
    venue: str,
    symbol: str,
    timeframe: str,
) -> dict[str, Any]:
    """Load one research tape and qualify it. Missing is not the same as unqualified."""

    packed = TapeStore(data_dir, venue).load(symbol, timeframe) if data_dir is not None else None
    if not packed or not packed.get("bars"):
        return {"state": "missing", "bars": [], "reasons": [], "tape": None}
    verdict = qualify_research_bars(list(packed["bars"]), timeframe=timeframe)
    tape = packed.get("tape")
    if not verdict["ok"]:
        return {
            "state": "unqualified",
            "bars": [],
            "reasons": verdict["reasons"],
            "tape": tape,
            "n": len(packed["bars"]),
        }
    return {
        "state": "ok",
        "bars": list(packed["bars"]),
        "reasons": [],
        "tape": tape,
        "as_of": packed.get("as_of"),
        "n": packed.get("n"),
    }


def _prices_ok(bar: Bar) -> bool:
    for value in (bar.open, bar.high, bar.low, bar.close):
        if not (math.isfinite(value) and value > 0):
            return False
    return True


def _reason(code: str, note: str, count: int, examples: list[str] | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"code": code, "note": note, "count": count}
    if examples:
        row["examples"] = examples
    return row
