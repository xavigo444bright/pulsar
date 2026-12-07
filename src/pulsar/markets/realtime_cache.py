"""Realtime short cache for an explicit quote stream.

This is not the research archive under ``tapes/``. Incremental load,
research experiments, and promotion must not read or write here.
The frozen comparison may read closed 1-minute bars for its own
screening list. It must not read watchlist hourly bars from here.
Saves merge by timestamp and only append. Same timestamp keeps the bar
already on disk. Frozen research snapshots are never rewritten.

连字符类股短缓存：名单写法与压缩写法互通（BRK-B↔BRKB）。
读任一侧都能看到；写入统一落到名单写法文件名，必要时把旧压缩文件迁过去。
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
        """名单写法优先：BRKB 也落到 BRK-B_1m.json。"""

        if self.root is None:
            return None
        listing = _listing_form(symbol)
        return self._raw_path(venue, listing or symbol, timeframe)

    def last_ts(self, venue: str, symbol: str, timeframe: str) -> datetime | None:
        packed = self.load(venue, symbol, timeframe)
        bars = list((packed or {}).get("bars") or [])
        if not bars:
            return None
        return bar_ts(bars[-1])

    def load(self, venue: str, symbol: str, timeframe: str) -> dict[str, Any] | None:
        if self.root is None:
            return None
        with self._lock:
            for path in self._alias_paths(venue, symbol, timeframe):
                packed = _read(path)
                if packed is not None:
                    return packed
        return None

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
        listing = _listing_form(symbol) or str(symbol or "").strip().upper()
        path = self._raw_path(venue, listing, timeframe)
        if path is None:
            return None
        with self._lock:
            if _is_frozen_snapshot(path):
                return None
            existing: list[Bar] = []
            for alias in self._alias_paths(venue, symbol, timeframe):
                if _is_frozen_snapshot(alias):
                    return None
                loaded = _read(alias)
                if loaded:
                    existing = merge_bars(existing, list(loaded.get("bars") or [])) or existing
            merged = merge_bars(existing, bars)
            if not merged:
                return None
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "kind": REALTIME_CACHE_KIND,
                "tape": tape,
                "symbol": listing,
                "timeframe": timeframe,
                "as_of": _iso(merged[-1].ts),
                "first_ts": _iso(merged[0].ts),
                "n": len(merged),
                "bars": [row.model_dump(mode="json") for row in merged],
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
            for alias in self._alias_paths(venue, symbol, timeframe):
                if alias != path and alias.is_file():
                    try:
                        alias.unlink()
                    except OSError:
                        pass
            return merged

    def _raw_path(self, venue: str, symbol: str, timeframe: str) -> Path | None:
        if self.root is None:
            return None
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in f"{symbol}_{timeframe}")
        return self.root / venue / f"{safe}.json"

    def _alias_paths(self, venue: str, symbol: str, timeframe: str) -> list[Path]:
        """名单写法与压缩写法路径；名单写法排前，写入也落这里。"""

        forms = _symbol_forms(symbol)
        out: list[Path] = []
        seen: set[Path] = set()
        for form in forms:
            path = self._raw_path(venue, form, timeframe)
            if path is None or path in seen:
                continue
            seen.add(path)
            out.append(path)
        return out


def _listing_form(symbol: str) -> str:
    try:
        from pulsar.research.universe.membership import listing_symbol_for

        return listing_symbol_for(symbol)
    except Exception:  # noqa: BLE001
        return str(symbol or "").strip().upper()


def _symbol_forms(symbol: str) -> list[str]:
    """BRK-B 与 BRKB 互通；名单写法优先。"""

    raw = str(symbol or "").strip().upper()
    listing = _listing_form(raw)
    compact = "".join(ch for ch in (listing or raw) if ch.isalnum())
    forms: list[str] = []
    for name in (listing, raw, compact):
        text = str(name or "").strip().upper()
        if text and text not in forms:
            forms.append(text)
    return forms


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
