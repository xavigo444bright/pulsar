"""Paper fills that follow the latest catalog signal. Local book only."""

from __future__ import annotations

from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.rsi.family import FactorSpec, signal_from_spec

SLICE_PCT = 0.01


def tradable_sign(raw: float, asset_class: str) -> int:
    """Futures may short. Spot and equity only flatten when the signal is negative."""
    if raw > 0:
        return 1
    if raw < 0 and asset_class == "us_future":
        return -1
    return 0


def latest_raw_signal(spec: FactorSpec, bars: list[Bar]) -> float:
    if len(bars) < 2:
        return 0.0
    signal = signal_from_spec(spec)(bars_to_arrays(bars))
    if len(signal) == 0:
        return 0.0
    return float(signal[-1])


def plan_fill(target_sign: int, current_qty: float, unit: float) -> tuple[str, float] | None:
    """Move the factor sleeve toward target_sign * unit. Unchanged size returns nothing."""
    if unit <= 0:
        return None
    desired = float(target_sign) * unit
    delta = desired - current_qty
    if abs(delta) < unit * 0.25:
        return None
    side = "buy" if delta > 0 else "sell"
    return side, abs(delta)


def order_slices(qty: float, unit: float, limit: int = 4) -> list[float]:
    """Split a flip into unit-sized clips so one ticket stays inside the book limit."""
    left = qty
    slices: list[float] = []
    while left > unit * 0.25 and len(slices) < limit:
        step = min(unit, left)
        if step <= 0:
            break
        slices.append(step)
        left -= step
    return slices


def net_qty(rows: list[dict]) -> float:
    total = 0.0
    for row in rows:
        qty = float(row.get("quantity") or 0)
        total += qty if row.get("side") == "buy" else -qty
    return total


def net_qty_by_symbol(rows: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if not symbol:
            continue
        qty = float(row.get("quantity") or 0)
        delta = qty if row.get("side") == "buy" else -qty
        out[symbol] = out.get(symbol, 0.0) + delta
    return out
