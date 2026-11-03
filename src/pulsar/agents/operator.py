from __future__ import annotations

from pulsar.db import Database
from pulsar.markets.paper import last_close
from pulsar.markets.registry import MarketRegistry
from pulsar.agents.risk_officer import RiskOfficer
from pulsar.ports.market import Order
from pulsar.research.fills import net_qty
from pulsar.sleeves import SLEEVE_BY_MARKET


class Operator:
    """Places paper/testnet orders for promoted factors. Cannot promote."""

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
    ) -> dict:
        market = self.markets.get(market_id)
        book = self.markets.book_for(market_id)
        bars = market.candles(order.symbol, limit=800)
        price = last_close(bars)
        promoted = False
        sleeve = SLEEVE_BY_MARKET.get(market_id)
        if order.factor_id:
            if sleeve is None:
                return {"ok": False, "reason": "unknown_sleeve"}
            row = self.db.fetchone(
                "SELECT state FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
                (order.factor_id, sleeve.id),
            )
            promoted = bool(row and row["state"] in {"paper", "live"})
            reducing = order.reduce_only and self._reduces_book(order, sleeve.id if sleeve else None)
            if not promoted and not reducing:
                return {"ok": False, "reason": "not_promoted_on_sleeve"}
        if live_enabled and market_id != "binance_spot":
            return {"ok": False, "reason": "ibkr_live_not_enabled"}
        allowed, reason = self.risk.allow_order(
            market_id, order, book, price, live_enabled, promoted or bool(order.reduce_only), grokbot_scope
        )
        if not allowed:
            self.db.audit(self.name, "order_denied", {"reason": reason, "order": order.model_dump()})
            return {"ok": False, "reason": reason}
        fill = market.place_order(order)
        tape = getattr(market, "tape_source", None) or fill.tape
        self.db.add_order(
            {
                "id": fill.order_id,
                "market_id": fill.market_id,
                "symbol": fill.symbol,
                "side": fill.side,
                "quantity": fill.quantity,
                "price": fill.price,
                "fee": fill.fee,
                "mode": fill.mode,
                "factor_id": order.factor_id,
                "sleeve_id": sleeve.id if sleeve else None,
                "asteroid_id": order.asteroid_id,
                "tape": tape,
                "ts": fill.ts.isoformat(),
            }
        )
        dumped = fill.model_dump()
        dumped["tape"] = tape
        dumped["asteroid_id"] = order.asteroid_id
        self.db.audit(self.name, "order_filled", dumped)
        self.risk.review_book(market_id, book)
        return {"ok": True, "fill": dumped}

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
