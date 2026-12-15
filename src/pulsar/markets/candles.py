"""Candle cache: prefer a live paper tape. Do not serve last-screen quotes as OHLCV.

When the live venue fails, reuse on-disk bars from a previous live fetch and
label them stored. Never save synthetic. Never overwrite real bars with synth.
"""

from __future__ import annotations

from collections.abc import Callable

from pulsar.markets.tapes import (
    LIVE_TAPES,
    REAL_TAPES,
    RESEARCH_TAPES,
    STORED_TAPES,
    is_research_tape,
    stored_label,
)
from pulsar.ports.market import Bar

LoadFn = Callable[[str, str, int], list[Bar]]
LoadStoreFn = Callable[[str, str], dict | None]
SaveStoreFn = Callable[[str, str, list[Bar], str], list[Bar] | None]


def commit_tape(adapter: object, tape: str, err: str | None) -> None:
    setattr(adapter, "_last_tape", tape)
    current = str(getattr(adapter, "tape_source", "") or "")
    if tape in LIVE_TAPES:
        adapter.tape_source = tape  # type: ignore[attr-defined]
        adapter._tape_error = None  # type: ignore[attr-defined]
        if tape == "ibkr":
            adapter._broker_ok = True  # type: ignore[attr-defined]
        return
    if tape in STORED_TAPES:
        adapter.tape_source = tape  # type: ignore[attr-defined]
        adapter._broker_ok = False  # type: ignore[attr-defined]
        if err:
            adapter._tape_error = err  # type: ignore[attr-defined]
        return
    if tape == "unavailable":
        if err:
            adapter._tape_error = err  # type: ignore[attr-defined]
        return
    if current in RESEARCH_TAPES:
        if err:
            adapter._tape_error = err  # type: ignore[attr-defined]
        return
    adapter.tape_source = tape  # type: ignore[attr-defined]
    if err:
        adapter._tape_error = err  # type: ignore[attr-defined]


def cached_bars(
    cache: dict[str, list[Bar]],
    *,
    symbol: str,
    timeframe: str,
    limit: int,
    remote: bool,
    remote_name: str,
    current_tape: str,
    load_remote: LoadFn,
    load_synth: LoadFn,
    probe_remote: bool = True,
    load_store: LoadStoreFn | None = None,
    save_store: SaveStoreFn | None = None,
    allow_synthetic: bool = True,
) -> tuple[list[Bar], str, str | None]:
    key = f"{symbol}:{timeframe}"
    have = cache.get(key) or []
    want = max(int(limit), 1)
    if not remote and not allow_synthetic:
        stored = _from_store(load_store, symbol, timeframe, cache, key, want, current_tape=current_tape)
        if stored:
            return stored
        if load_store is None and len(have) >= want and is_research_tape(current_tape):
            return have[-limit:], current_tape, None
        return [], "unavailable", None
    if len(have) >= want:
        if not remote:
            return have[-limit:], current_tape, None
        if current_tape == remote_name or current_tape in STORED_TAPES:
            return have[-limit:], current_tape, None
    if remote and not probe_remote:
        if have and (allow_synthetic or is_research_tape(current_tape)):
            return have[-limit:], current_tape, None
        stored = _from_store(load_store, symbol, timeframe, cache, key, want, current_tape=current_tape)
        if stored:
            return stored
        if not allow_synthetic:
            return [], "unavailable", None
        bars = load_synth(symbol, timeframe, max(want, 200))
        if not is_research_tape(current_tape):
            cache[key] = bars
        return bars[-limit:], "synthetic", None
    if not remote:
        stored = _from_store(load_store, symbol, timeframe, cache, key, want, current_tape=current_tape)
        if stored:
            return stored
        bars = load_synth(symbol, timeframe, max(want, 200))
        if not is_research_tape(current_tape):
            cache[key] = bars
        return bars[-limit:], "synthetic", None
    pull = max(want, 800 if remote and want >= 200 else max(want, 40))
    err: str | None = None
    try:
        bars = load_remote(symbol, timeframe, pull)
        if bars:
            if not is_research_tape(current_tape):
                cache.clear()
            if save_store:
                written = save_store(symbol, timeframe, bars, remote_name)
                if written and len(written) > len(bars):
                    cache[key] = written
                    return written[-limit:], remote_name, None
            cache[key] = bars
            return bars[-limit:], remote_name, None
    except Exception as exc:  # noqa: BLE001
        err = str(exc)[:180]
    if have and is_research_tape(current_tape):
        return have[-limit:], stored_label(current_tape), err
    stored = _from_store(load_store, symbol, timeframe, cache, key, want, current_tape=current_tape)
    if stored:
        s_bars, s_tape, _ = stored
        return s_bars, s_tape, err
    if not allow_synthetic:
        return [], "unavailable", err
    bars = load_synth(symbol, timeframe, pull)
    if not is_research_tape(current_tape):
        cache[key] = bars
    return bars[-limit:], "synthetic", err


def _from_store(
    load_store: LoadStoreFn | None,
    symbol: str,
    timeframe: str,
    cache: dict[str, list[Bar]],
    key: str,
    want: int,
    *,
    current_tape: str = "",
) -> tuple[list[Bar], str, str | None] | None:
    if load_store is None:
        return None
    payload = load_store(symbol, timeframe)
    if not payload:
        return None
    bars = list(payload.get("bars") or [])
    tape = stored_label(str(payload.get("tape") or ""))
    if not bars or tape not in STORED_TAPES:
        return None
    if not is_research_tape(current_tape):
        cache.clear()
    cache[key] = bars
    return bars[-want:], tape, None


__all__ = [
    "LIVE_TAPES",
    "REAL_TAPES",
    "RESEARCH_TAPES",
    "STORED_TAPES",
    "cached_bars",
    "commit_tape",
]
