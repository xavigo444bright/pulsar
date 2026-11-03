"""Candle cache: prefer a live paper tape, and do not keep serving a stale synthetic series."""

from __future__ import annotations

from collections.abc import Callable

from pulsar.ports.market import Bar

LoadFn = Callable[[str, str, int], list[Bar]]
REAL_TAPES = {"binance_public", "ibkr"}


def commit_tape(adapter: object, tape: str, err: str | None) -> None:
    setattr(adapter, "_last_tape", tape)
    current = str(getattr(adapter, "tape_source", "") or "")
    if tape in REAL_TAPES:
        adapter.tape_source = tape  # type: ignore[attr-defined]
        adapter._tape_error = None  # type: ignore[attr-defined]
        if tape == "ibkr":
            adapter._broker_ok = True  # type: ignore[attr-defined]
        return
    if current in REAL_TAPES:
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
) -> tuple[list[Bar], str, str | None]:
    key = f"{symbol}:{timeframe}"
    have = cache.get(key) or []
    want = max(int(limit), 1)
    tape_ok = (not remote) or current_tape == remote_name
    if len(have) >= want and tape_ok:
        return have[-limit:], current_tape, None
    if remote and not probe_remote:
        if have:
            return have[-limit:], current_tape, None
        bars = load_synth(symbol, timeframe, max(want, 200))
        cache[key] = bars
        return bars[-limit:], "synthetic", None
    pull = max(want, 800 if remote and want >= 200 else max(want, 40))
    err: str | None = None
    if remote:
        try:
            bars = load_remote(symbol, timeframe, pull)
            if bars:
                cache[key] = bars
                return bars[-limit:], remote_name, None
        except Exception as exc:  # noqa: BLE001
            err = str(exc)[:180]
            if have and current_tape == remote_name:
                return have[-limit:], current_tape, err
    bars = load_synth(symbol, timeframe, pull)
    cache[key] = bars
    return bars[-limit:], "synthetic", err
