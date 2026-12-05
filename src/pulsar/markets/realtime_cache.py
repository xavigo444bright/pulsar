"""Realtime short cache for an explicit quote stream.

This is not the research archive under ``tapes/``. Incremental load,
research experiments, and promotion must not read or write here.
The frozen comparison may read closed 1-minute bars for its own
screening list. It must not read watchlist hourly bars from here.
Saves merge by timestamp and only append. Same timestamp keeps the bar
already on disk. Frozen research snapshots are never rewritten.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from pulsar.markets.tapes import RESEARCH_SNAPSHOT_KIND, merge_bars
from pulsar.ports.market import Bar
from pulsar.research.second_sandbox import bar_ts

REALTIME_CACHE_KIND = "realtime_cache"


class RealtimeCache:
    def __init__(self, root: Path | None) -> None:
        self.root = (Path(root) / "realtime") if root else None
        self._lock = threading.Lock()

    def path_for(self, venue: str, symbol: str, timeframe: str) -> Path | None:
        if self.root is None:
            return None
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in f"{symbol}_{timeframe}")
        return self.root / venue / f"{safe}.json"

    def last_ts(self, venue: str, symbol: str, timeframe: str) -> datetime | None:
        packed = self.load(venue, symbol, timeframe)
        bars = list((packed or {}).get("bars") or [])
        if not bars:
            return None
        return bar_ts(bars[-1])

    def load(self, venue: str, symbol: str, timeframe: str) -> dict[str, Any] | None:
        path = self.path_for(venue, symbol, timeframe)
        if path is None or not path.is_file():
            return None
        with self._lock:
            return _read(path)

    def append(
        self,
        venue: str,
        symbol: str,
        timeframe: str,
        bars: list[Bar],
        tape: str,
    ) -> list[Bar] | None:
        if self.root is None or not bars:
            return None
        path = self.path_for(venue, symbol, timeframe)
        if path is None:
            return None
        with self._lock:
            if _is_frozen_snapshot(path):
                return None
            existing: list[Bar] = []
            loaded = _read(path)
            if loaded:
                existing = list(loaded.get("bars") or [])
            merged = merge_bars(existing, bars)
            if not merged:
                return None
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "kind": REALTIME_CACHE_KIND,
                "tape": tape,
                "symbol": symbol,
                "timeframe": timeframe,
                "as_of": _iso(merged[-1].ts),
                "first_ts": _iso(merged[0].ts),
                "n": len(merged),
                "bars": [row.model_dump(mode="json") for row in merged],
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
            return merged


def _read(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("kind") == RESEARCH_SNAPSHOT_KIND or payload.get("frozen"):
        return None
    if payload.get("kind") != REALTIME_CACHE_KIND:
        return None
    raw = payload.get("bars") or []
    bars = [Bar.model_validate(row) for row in raw if isinstance(row, dict)]
    if not bars:
        return None
    return {
        "bars": bars,
        "tape": str(payload.get("tape") or ""),
        "as_of": str(payload.get("as_of") or _iso(bars[-1].ts)),
        "n": len(bars),
        "kind": str(payload.get("kind") or REALTIME_CACHE_KIND),
    }


def _is_frozen_snapshot(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    return payload.get("kind") == RESEARCH_SNAPSHOT_KIND or bool(payload.get("frozen"))


def _iso(value: object) -> str:
    text = getattr(value, "isoformat", lambda: str(value))()
    return str(text)
