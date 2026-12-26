"""Paper fills that follow the latest catalog signal. Local book only."""

from __future__ import annotations

import math

from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.rsi.family import FactorSpec, signal_from_spec

SLICE_PCT = 0.01


def lot_qty(sleeve_id: str, qty: float) -> float:
    """US stocks are whole shares. A clip that wants a fill is at least one share."""

    raw = float(qty)
    if raw <= 0:
        return 0.0
    if sleeve_id == "us_equity":
        return float(max(1, int(raw + 0.5)))
    return raw


def affordable_lot_qty(
    sleeve_id: str,
    notional: float,
    price: float,
    *,
    available_cash: float | None = None,
    min_qty: float = 0.0,
    max_order_notional: float | None = None,
) -> float:
    """按有效预算与单价计算可买数量；美股向下取整股，限额与现金外绝不强凑。"""

    px = float(price or 0.0)
    budget = float(notional or 0.0)
    if px <= 0.0 or budget <= 0.0:
        return 0.0
    effective = budget
    if available_cash is not None:
        effective = min(effective, max(0.0, float(available_cash)))
    if effective <= 0.0:
        return 0.0
    if sleeve_id in {"us_equity", "us_equity_short"}:
        whole = math.floor(effective / px + 1e-12)
        if whole >= 1:
            return float(whole)
        if (
            max_order_notional is not None
            and px <= float(max_order_notional) + 1e-9
            and (available_cash is None or px <= max(0.0, float(available_cash)) + 1e-9)
        ):
            return 1.0
        return 0.0
    qty = effective / px
    floor_min = max(0.0, float(min_qty or 0.0))
    if floor_min > 0.0 and qty + 1e-12 < floor_min:
        return 0.0
    return float(qty) if qty > 0.0 else 0.0


def flatten_us_equity_odd_lot(current_qty: float) -> tuple[str, float] | None:
    """Dump a US leftover under one share. Does not change plan_fill's 0.25 band."""

    qty = float(current_qty)
    if abs(qty) < 1e-12 or abs(qty) >= 1.0:
        return None
    return ("sell" if qty > 0 else "buy"), abs(qty)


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
