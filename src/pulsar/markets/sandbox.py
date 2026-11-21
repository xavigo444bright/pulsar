"""Second sandbox: live-like fills. First sandbox (Binance / IBKR) is data only."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from pulsar.ports.market import Bar
from pulsar.sleeves import Sleeve


class FirstSandboxReadOnly(RuntimeError):
    """Venue adapters must not take orders. Fills belong in the second sandbox."""


@dataclass(frozen=True)
class SandboxCosts:
    delay_bars: int
    commission_bps: float
    slippage_bps: float
    spread_bps: float
    impact_coeff: float


@dataclass(frozen=True)
class SandboxQuote:
    mid: float
    price: float
    delay_bars: int
    slippage_bps: float
    spread_bps: float
    impact_bps: float
    commission_bps: float
    signal_ts: str | None
    fill_ts: str
    sandbox: str = "second"
    venue_touched: bool = False
    urgent: bool = False
    tape: str = ""

    def as_order_fields(self) -> dict[str, Any]:
        return {
            "sandbox": self.sandbox,
            "delay_bars": self.delay_bars,
            "slippage_bps": self.slippage_bps,
            "spread_bps": self.spread_bps,
            "impact_bps": self.impact_bps,
            "commission_bps": self.commission_bps,
            "mid_price": self.mid,
            "signal_ts": self.signal_ts,
            "venue_touched": 1 if self.venue_touched else 0,
        }


def costs_for(sleeve: Sleeve) -> SandboxCosts:
    if sleeve.id == "crypto_spot":
        return SandboxCosts(1, sleeve.fee_bps, 4.0, 2.0, 8.0)
    if sleeve.id == "us_equity":
        return SandboxCosts(1, sleeve.fee_bps, 2.0, 1.0, 12.0)
    return SandboxCosts(1, sleeve.fee_bps, 3.0, 1.0, 6.0)


def bar_px(bar: Any, *, prefer_open: bool) -> float:
    if prefer_open:
        open_px = getattr(bar, "open", None)
        if open_px is not None and float(open_px) > 0:
            return float(open_px)
    close = getattr(bar, "close", None)
    if close is None or float(close) <= 0:
        raise ValueError("no_price_for_sandbox_fill")
    return float(close)


def quote_fill(
    side: str,
    fill_bar: Any,
    quantity: float,
    costs: SandboxCosts,
    *,
    signal_ts: str | None = None,
    urgent: bool = False,
    tape: str | None = None,
) -> SandboxQuote:
    mid = bar_px(fill_bar, prefer_open=not urgent)
    volume = max(float(getattr(fill_bar, "volume", 0) or 0), 1e-9)
    impact = min(20.0, float(costs.impact_coeff) * max(float(quantity), 0.0) / volume)
    half_spread = float(costs.spread_bps) / 2.0
    adverse = half_spread + float(costs.slippage_bps) + impact
    signed = 1.0 if side == "buy" else -1.0
    price = max(mid * (1.0 + signed * adverse / 10_000.0), 1e-9)
    return SandboxQuote(
        mid=mid,
        price=price,
        delay_bars=0 if urgent else int(costs.delay_bars),
        slippage_bps=float(costs.slippage_bps),
        spread_bps=float(costs.spread_bps),
        impact_bps=float(impact),
        commission_bps=float(costs.commission_bps),
        signal_ts=signal_ts,
        fill_ts=_iso(getattr(fill_bar, "ts", None)),
        urgent=urgent,
        tape=str(tape or ""),
    )


def quote_from_bars(
    side: str,
    bars: list[Bar],
    quantity: float,
    costs: SandboxCosts,
    *,
    urgent: bool = False,
) -> SandboxQuote:
    if not bars:
        raise ValueError("no_bars_for_sandbox_fill")
    if urgent:
        return quote_fill(side, bars[-1], quantity, costs, urgent=True)
    delay = max(1, int(costs.delay_bars))
    if len(bars) < delay + 1:
        raise ValueError("sandbox_waiting_next_bar")
    signal_bar = bars[-1 - delay]
    fill_bar = bars[-1]
    return quote_fill(
        side,
        fill_bar,
        quantity,
        costs,
        signal_ts=_iso(getattr(signal_bar, "ts", None)),
        urgent=False,
    )


def _iso(value: object) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)
