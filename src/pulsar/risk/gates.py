"""Three risk gates. They run on sandbox, paper, and live.

Hard blocking is live-only:

1. Position cap blocks the live order.
2. Daily-loss fuse trips the kill switch only on live.
3. Single-name exposure warns and waits for a person.

Drawdown is not a gate here. Recursive Self-Improvement reads it and
files a proposal. A backtest or sandbox walk is not halted because of it.
"""

from __future__ import annotations

from dataclasses import dataclass

from pulsar.markets.paper import PaperBook
from pulsar.ports.market import Order
from pulsar.risk.limits import BookLimits


@dataclass(frozen=True)
class GateFinding:
    gate: str
    breached: bool
    hard_block: bool
    needs_human: bool
    detail: str


def evaluate_gates(
    *,
    book: PaperBook,
    order: Order,
    price: float,
    limits: BookLimits,
    live: bool,
) -> list[GateFinding]:
    equity = max(book.equity(), 1.0)
    order_notional = float(order.quantity) * float(price)
    position_breached = order_notional / equity > limits.max_notional_pct
    daily = book.daily_loss_pct()
    daily_breached = daily >= limits.max_daily_loss_pct
    exposure = _resulting_exposure_pct(book, order, price, equity)
    exposure_breached = exposure > limits.symbol_exposure_cap()
    return [
        GateFinding(
            gate="position_cap",
            breached=position_breached,
            hard_block=bool(live and position_breached),
            needs_human=False,
            detail=(
                f"order notional {order_notional / equity:.2%} vs cap {limits.max_notional_pct:.2%}"
            ),
        ),
        GateFinding(
            gate="daily_loss",
            breached=daily_breached,
            hard_block=bool(live and daily_breached),
            needs_human=False,
            detail=f"daily loss {daily:.2%} vs cap {limits.max_daily_loss_pct:.2%}",
        ),
        GateFinding(
            gate="symbol_exposure",
            breached=exposure_breached,
            hard_block=False,
            needs_human=exposure_breached,
            detail=f"symbol exposure {exposure:.2%} vs cap {limits.symbol_exposure_cap():.2%}",
        ),
    ]


def _resulting_exposure_pct(book: PaperBook, order: Order, price: float, equity: float) -> float:
    signed = 0.0
    for pos in book.positions():
        if pos.symbol == order.symbol:
            signed = float(pos.quantity)
            break
    delta = float(order.quantity) if order.side == "buy" else -float(order.quantity)
    resulting = abs(signed + delta) * float(price)
    return resulting / equity
