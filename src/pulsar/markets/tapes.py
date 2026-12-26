"""Tape kinds and on-disk published bars.

Live fetch is the default. When the venue is down, research may reuse
bars that were saved from a previous live fetch. Those are still real
OHLCV, labeled stale. Last-screen quotes are not a tape. Synthetic is
never saved, never relabeled as real.

Research and incremental-load archives live under ``tapes/``. Saves
merge by timestamp and only append. A short pull must not replace a
longer archive, and it must not replace a research snapshot.

Realtime quote-stream bars live under ``realtime/``, not here.
Frozen research snapshots live under ``research_snapshots/`` and are
addressed by snapshot id.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pulsar.markets.synthetic import positive_finite_float
from pulsar.ports.market import Bar

LIVE_TAPES = frozenset({"binance_public", "ibkr"})
STORED_TAPES = frozenset({"binance_stored", "ibkr_stored"})
RESEARCH_TAPES = LIVE_TAPES | STORED_TAPES
REAL_TAPES = RESEARCH_TAPES

STORED_FOR = {
    "binance_public": "binance_stored",
    "binance_stored": "binance_stored",
    "ibkr": "ibkr_stored",
    "ibkr_stored": "ibkr_stored",
}

SHORT_CACHE_KIND = "short_cache"
RESEARCH_SNAPSHOT_KIND = "research_snapshot"

TAPE_ZH = {
    "binance_public": "真K线",
    "ibkr": "TWS",
    "binance_stored": "已存真K线",
    "ibkr_stored": "已存真K线",
    "unavailable": "无真K线",
    "synthetic": "合成",
}


def is_research_tape(tape: str | None) -> bool:
    return str(tape or "") in RESEARCH_TAPES


def is_live_tape(tape: str | None) -> bool:
    return str(tape or "") in LIVE_TAPES


def is_stored_tape(tape: str | None) -> bool:
    return str(tape or "") in STORED_TAPES


def stored_label(tape: str | None) -> str:
    name = str(tape or "")
    return STORED_FOR.get(name, name)


def tape_label_zh(tape: str | None) -> str:
    name = str(tape or "synthetic")
    return TAPE_ZH.get(name, name)


class TapeStore:
    def __init__(self, root: Path | None, venue: str) -> None:
        self.root = (Path(root) / "tapes" / venue) if root else None
        self.venue = venue

    def save(self, symbol: str, timeframe: str, bars: list[Bar], tape: str) -> list[Bar] | None:
        if self.root is None or not bars or not is_live_tape(tape):
            return None
        legacy = self._path(symbol, timeframe)
        path = self._historical_write_path(symbol, timeframe, legacy)
        if path is None:
            return None
        if _is_research_snapshot(path) or _is_research_snapshot(legacy):
            return None
        existing: list[Bar] = []
        loaded = self.load(symbol, timeframe)
        if loaded:
            existing = list(loaded.get("bars") or [])
        merged = merge_bars(existing, bars)
        if not merged:
            return None
        payload = {
            "kind": SHORT_CACHE_KIND,
            "tape": tape,
            "stored_tape": stored_label(tape),
            "symbol": symbol,
            "timeframe": timeframe,
            "as_of": _iso(merged[-1].ts),
            "first_ts": _iso(merged[0].ts),
            "n": len(merged),
            "bars": [row.model_dump(mode="json", exclude_none=True) for row in merged],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return merged

    def load(self, symbol: str, timeframe: str) -> dict[str, Any] | None:
        if self.root is None:
            return None
        legacy = self._path(symbol, timeframe)
        for path in self._historical_read_paths(symbol, timeframe, legacy):
            packed = self._read_file(path)
            if packed is not None:
                return packed
        return None

    def _historical_write_path(self, symbol: str, timeframe: str, legacy: Path) -> Path | None:
        from pulsar.datawarehouse.side import historical_write_path

        assert self.root is not None
        return historical_write_path(self.root.parent.parent, self.venue, symbol, timeframe, legacy)

    def _historical_read_paths(self, symbol: str, timeframe: str, legacy: Path) -> list[Path]:
        from pulsar.datawarehouse.side import historical_read_paths

        assert self.root is not None
        return historical_read_paths(self.root.parent.parent, self.venue, symbol, timeframe, legacy)

    def _read_file(self, path: Path) -> dict[str, Any] | None:
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        raw = payload.get("bars") or []
        bars = [Bar.model_validate(row) for row in raw if isinstance(row, dict)]
        if not bars:
            return None
        origin = str(payload.get("tape") or "")
        if origin not in LIVE_TAPES and str(payload.get("stored_tape") or "") not in STORED_TAPES:
            return None
        return {
            "bars": bars,
            "tape": stored_label(origin or str(payload.get("stored_tape") or "")),
            "as_of": str(payload.get("as_of") or _iso(bars[-1].ts)),
            "n": len(bars),
        }

    def _path(self, symbol: str, timeframe: str) -> Path:
        assert self.root is not None
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in f"{symbol}_{timeframe}")
        return self.root / f"{safe}.json"


def merge_bars(existing: list[Bar], incoming: list[Bar]) -> list[Bar]:
    """保留更长档案。同时间戳保留盘上已有 OHLCV，只补齐缺失的原生 vwap 与成交额。"""

    by_ts: dict[str, Bar] = {}
    for bar in existing or []:
        by_ts[_iso(bar.ts)] = bar
    for bar in incoming or []:
        key = _iso(bar.ts)
        if key not in by_ts:
            by_ts[key] = bar
            continue
        cur = by_ts[key]
        updates: dict[str, float] = {}
        if positive_finite_float(cur.vwap) is None:
            inc_vwap = positive_finite_float(bar.vwap)
            if inc_vwap is not None:
                updates["vwap"] = inc_vwap
        if positive_finite_float(cur.turnover) is None:
            inc_turnover = positive_finite_float(bar.turnover)
            if inc_turnover is not None:
                updates["turnover"] = inc_turnover
        if updates:
            by_ts[key] = cur.model_copy(update=updates)
    return [by_ts[key] for key in sorted(by_ts)]


def _iso(value: object) -> str:
    text = getattr(value, "isoformat", lambda: str(value))()
    return str(text)


def _is_research_snapshot(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    return payload.get("kind") == RESEARCH_SNAPSHOT_KIND or bool(payload.get("frozen"))
