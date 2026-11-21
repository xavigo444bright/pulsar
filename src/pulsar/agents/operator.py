from __future__ import annotations

from datetime import datetime, timezone

from pulsar.db import Database
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.sandbox import SandboxQuote, costs_for, quote_from_bars
from pulsar.agents.risk_officer import RiskOfficer
from pulsar.ports.market import Order
from pulsar.research.fills import net_qty
from pulsar.markets.tapes import stored_label
from pulsar.research.second_sandbox import parse_ts
from pulsar.sleeves import SHORT_EQUITY_SLEEVE_ID, SLEEVE_BY_MARKET, quote_timeframe


class Operator:
    """Places second-sandbox fills for promoted factors. Never sends the first sandbox (venue) an order."""

    name = "operator"
    tools = ("place_paper_order",)

    def __init__(self, db: Database, markets: MarketRegistry, risk: RiskOfficer) -> None:
        self.db = db
        self.markets = markets
        self.risk = risk

    def place(
        self,
        market_id: str,
        order: Order,
        live_enabled: bool,
        grokbot_scope: str = "local",
        quote: SandboxQuote | None = None,
        urgent: bool = False,
        history_channel: str | None = None,
    ) -> dict:
        _ = live_enabled
        market = self.markets.get(market_id)
        book = self.markets.book_for(market_id, history_channel=history_channel)
        sleeve = SLEEVE_BY_MARKET.get(market_id)
        costs = costs_for(sleeve) if sleeve else None
        promo_sleeve_id = SHORT_EQUITY_SLEEVE_ID if history_channel == "short_paper" else (sleeve.id if sleeve else None)
        try:
            if quote is not None:
                used = quote
            elif costs is not None:
                tf = quote_timeframe(sleeve.id) if sleeve else "1h"
                bars = market.candles(order.symbol, timeframe=tf, limit=800)
                used = quote_from_bars(order.side, bars, order.quantity, costs, urgent=urgent)
            else:
                used = None
        except ValueError as exc:
            return {"ok": False, "reason": str(exc), "sandbox": "second"}
        if used is None:
            return {"ok": False, "reason": "no_sandbox_quote", "sandbox": "second"}
        price = used.price
        promoted = False
        if order.factor_id:
            if sleeve is None or not promo_sleeve_id:
                return {"ok": False, "reason": "unknown_sleeve"}
            row = self.db.fetchone(
                "SELECT state FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
                (order.factor_id, promo_sleeve_id),
            )
            promoted = bool(row and row["state"] in {"paper", "live"})
            reducing = order.reduce_only and self._reduces_book(order, promo_sleeve_id)
            if not promoted and not reducing:
                return {"ok": False, "reason": "not_promoted_on_sleeve"}
        allowed, reason = self.risk.allow_order(
            market_id, order, book, price, False, promoted or bool(order.reduce_only), grokbot_scope
        )
        if not allowed:
            self.db.audit(self.name, "order_denied", {"reason": reason, "order": order.model_dump()})
            return {"ok": False, "reason": reason, "sandbox": "second"}
        fill_ts = parse_ts(used.fill_ts) or datetime.now(timezone.utc)
        fill = book.fill(order, price, getattr(market, "asset_class", "crypto_spot"), ts=fill_ts)
        fill.mode = "sim"  # type: ignore[assignment]
        quoted_tape = str(getattr(used, "tape", "") or "").strip()
        tape = stored_label(quoted_tape) if quoted_tape else (getattr(market, "tape_source", None) or fill.tape)
        dumped = fill.model_dump()
        dumped["asteroid_id"] = order.asteroid_id
        dumped.update(used.as_order_fields())
        dumped["tape"] = tape
        self.db.add_order(
            {
                "id": fill.order_id,
                "market_id": fill.market_id,
                "symbol": fill.symbol,
                "side": fill.side,
                "quantity": fill.quantity,
                "price": fill.price,
                "fee": fill.fee,
                "mode": "sim",
                "factor_id": order.factor_id,
                "sleeve_id": promo_sleeve_id,
                "asteroid_id": order.asteroid_id,
                "tape": tape,
                "ts": fill.ts.isoformat(),
                **used.as_order_fields(),
            }
        )
        self.db.audit(self.name, "order_filled", dumped)
        self.risk.review_book(market_id, book)
        return {"ok": True, "fill": dumped, "sandbox": "second", "venue_touched": False}

    def _reduces_book(self, order: Order, sleeve_id: str | None) -> bool:
        if sleeve_id is None:
            return False
        if order.asteroid_id:
            rows = self.db.fetchall(
                "SELECT side, quantity FROM orders WHERE asteroid_id = ?",
                (order.asteroid_id,),
            )
        else:
            rows = self.db.fetchall(
                "SELECT side, quantity FROM orders WHERE factor_id = ? AND sleeve_id = ?",
                (order.factor_id, sleeve_id),
            )
        current = net_qty(rows)
        if current > 0 and order.side == "sell":
            return True
        if current < 0 and order.side == "buy":
            return True
        return False
