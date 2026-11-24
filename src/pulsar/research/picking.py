"""Names a strategy may pick. Not the watchlist, not SCREEN, not a cage Ruiyi typed.

US equity: every name with a local research daily. The formula decides
which of those to hold. Names without a local daily cannot be priced, so
they cannot be picked. Crypto and futures stay on the sleeve primary.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pulsar.markets.qualify import read_research_archive
from pulsar.markets.tapes import TapeStore, is_research_tape
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe, resolve_sleeve


def local_picking_names(
    sleeve_id: str,
    data_dir: Path | str | None,
    *,
    primary: str | None = None,
) -> list[str]:
    """US equity: local research dailies. Other sleeves: the primary only."""

    sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
    if sleeve is None:
        return []
    head = str(primary or sleeve.symbol).strip().upper()
    if sleeve.id != "us_equity":
        return [head] if head else []
    names = list_local_research_symbols(data_dir, sleeve.market_id, quote_timeframe(sleeve.id))
    if head and head in names:
        names = [head] + [item for item in names if item != head]
    elif head:
        archive = read_research_archive(
            data_dir, sleeve.market_id, head, quote_timeframe(sleeve.id)
        )
        if archive["state"] != "unqualified":
            names = [head] + names
    return names


def list_local_research_symbols(
    data_dir: Path | str | None,
    venue: str,
    timeframe: str,
) -> list[str]:
    store = TapeStore(Path(data_dir) if data_dir is not None else None, venue)
    if store.root is None or not store.root.is_dir():
        return []
    suffix = f"_{timeframe}.json"
    found: list[str] = []
    seen: set[str] = set()
    for path in sorted(store.root.glob(f"*{suffix}")):
        stem = path.stem
        token = f"_{timeframe}"
        if not stem.endswith(token):
            continue
        symbol = stem[: -len(token)].strip().upper()
        if not symbol or symbol in seen:
            continue
        archive = read_research_archive(data_dir, venue, symbol, timeframe)
        if archive["state"] != "ok":
            continue
        if not is_research_tape(archive.get("tape")):
            continue
        seen.add(symbol)
        found.append(symbol)
    return found


def bars_for_picking(
    sleeve_id: str,
    data_dir: Path | str | None,
    *,
    primary: str,
    primary_bars: list[Any] | None = None,
    min_bars: int = 200,
    tape_cache: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, list[Any]]:
    """Load local research bars for picking. Missing tapes are omitted."""

    from pulsar.research.mining_eval import load_local_equity_daily

    sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
    out: dict[str, list[Any]] = {}
    if primary_bars:
        out[str(primary)] = list(primary_bars)
    if sleeve is None or sleeve.id != "us_equity":
        return out
    cache = tape_cache if tape_cache is not None else {}
    for symbol in local_picking_names(sleeve.id, data_dir, primary=primary):
        if symbol in out:
            continue
        packed = load_local_equity_daily(data_dir, symbol, cache=cache)
        bars = list((packed or {}).get("bars") or [])
        if len(bars) >= min_bars:
            out[symbol] = bars
    return {key: rows for key, rows in out.items() if rows}
