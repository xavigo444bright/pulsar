"""组合级第二沙箱再平衡器：多标的权重差额、纯多头约束、美股整股、TWAP 拆单。"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping
from typing import Any

from pulsar.backtest.engine import sleeve_allows_short
from pulsar.execution.oms import (
    PaperFirstOMS,
    _resolve_sleeve_or_raise,
    deterministic_client_order_id,
)
from pulsar.markets.paper import PaperBook
from pulsar.markets.sandbox import bar_px
from pulsar.research.fills import lot_qty


class PortfolioRebalancer:
    """将目标组合权重转化为幂等子单并交由 PaperFirstOMS 在第二沙箱撮合。"""

    def __init__(self, oms: PaperFirstOMS) -> None:
        self.oms = oms

    def plan_target_orders(
        self,
        *,
        sleeve_id: str,
        asteroid_id: str,
        target_weights: Mapping[str, float],
        current_positions: Mapping[str, float],
        prices: Mapping[str, float],
        portfolio_equity: float,
        signal_ts: str,
        min_rebalance_weight: float = 0.01,
        max_slice_notional: float | None = None,
        order_type: str = "limit_maker",
        parent_batch_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sleeve = _resolve_sleeve_or_raise(sleeve_id)
        equity = float(portfolio_equity or 0.0)
        if equity <= 0.0:
            return []

        allow_short = sleeve_allows_short(sleeve.id)
        batch_id = parent_batch_id or _deterministic_batch_id(
            sleeve.id, asteroid_id, signal_ts
        )
        all_symbols = sorted(
            {
                str(sym).strip().upper()
                for sym in (*target_weights.keys(), *current_positions.keys())
                if str(sym).strip()
            }
        )
        norm_targets = {
            str(k).strip().upper(): float(v) for k, v in target_weights.items()
        }
        norm_pos = {
            str(k).strip().upper(): float(v) for k, v in current_positions.items()
        }
        norm_prices = {
            str(k).strip().upper(): float(v) for k, v in prices.items()
        }

        planned: list[dict[str, Any]] = []
        for sym in all_symbols:
            px = float(norm_prices.get(sym, 0.0))
            if px <= 0.0:
                continue

            w_tgt = float(norm_targets.get(sym, 0.0))
            if not allow_short and w_tgt < 0.0:
                w_tgt = 0.0

            cur_qty = float(norm_pos.get(sym, 0.0))
            w_cur = (cur_qty * px) / equity
            if abs(w_tgt) > 1e-12 and abs(w_tgt - w_cur) < float(min_rebalance_weight):
                continue

            raw_target_qty = (w_tgt * equity) / px
            if sleeve.id == "us_equity":
                if raw_target_qty >= 1.0:
                    target_qty = lot_qty("us_equity", math.floor(raw_target_qty + 1e-12))
                else:
                    target_qty = 0.0
                delta_qty = target_qty - cur_qty
                if abs(delta_qty) < 1.0:
                    continue
                trade_qty = lot_qty("us_equity", math.floor(abs(delta_qty) + 1e-12))
            else:
                delta_qty = raw_target_qty - cur_qty
                if abs(delta_qty) < float(sleeve.min_qty):
                    continue
                trade_qty = abs(delta_qty)

            if trade_qty <= 0.0:
                continue
            side = "buy" if delta_qty > 0 else "sell"
            if side == "sell" and not allow_short:
                trade_qty = min(trade_qty, max(0.0, cur_qty))
                if sleeve.id == "us_equity":
                    trade_qty = float(int(math.floor(trade_qty + 1e-12)))
                    if trade_qty < 1.0:
                        continue
                elif trade_qty < float(sleeve.min_qty):
                    continue

            slices = _slice_quantity(
                trade_qty=trade_qty,
                price=px,
                sleeve_id=sleeve.id,
                min_qty=float(sleeve.min_qty),
                max_slice_notional=max_slice_notional,
            )
            for idx, sqty in enumerate(slices):
                cid = deterministic_client_order_id(
                    sleeve_id=sleeve.id,
                    asteroid_id=asteroid_id,
                    signal_ts=signal_ts,
                    symbol=sym,
                    side=side,
                    slice_index=idx,
                )
                planned.append(
                    {
                        "client_order_id": cid,
                        "sleeve_id": sleeve.id,
                        "asteroid_id": asteroid_id,
                        "symbol": sym,
                        "side": side,
                        "order_type": order_type,
                        "qty_target": sqty,
                        "target_weight": w_tgt,
                        "current_weight": w_cur,
                        "ref_price": px,
                        "signal_ts": signal_ts,
                        "parent_batch_id": batch_id,
                        "slice_index": idx,
                    }
                )
        return planned

    def rebalance_on_bar(
        self,
        *,
        sleeve_id: str,
        asteroid_id: str,
        target_weights: Mapping[str, float],
        current_positions: Mapping[str, float],
        bars_by_symbol: Mapping[str, Any],
        portfolio_equity: float,
        signal_ts: str,
        min_rebalance_weight: float = 0.01,
        max_slice_notional: float | None = None,
        order_type: str = "limit_maker",
        book: PaperBook | None = None,
        venue_mode: str = "second",
        apply_to_book: bool = True,
        enforce_breach_guard: bool = False,
        cancel_unfilled: bool = True,
        fallback_to_taker: bool = False,
        expire_on_miss: bool = True,
        max_bar_participation: float = 0.05,
        maker_offset_bps: float = 2.0,
    ) -> dict[str, Any]:
        sleeve = _resolve_sleeve_or_raise(sleeve_id)
        self.oms.assert_venue_allowed(venue_mode, sleeve_id=sleeve.id)

        norm_bars = {
            str(k).strip().upper(): v for k, v in bars_by_symbol.items() if v is not None
        }
        prices: dict[str, float] = {}
        for sym, bar in norm_bars.items():
            try:
                prices[sym] = bar_px(bar, prefer_open=True)
            except ValueError:
                continue

        planned = self.plan_target_orders(
            sleeve_id=sleeve.id,
            asteroid_id=asteroid_id,
            target_weights=target_weights,
            current_positions=current_positions,
            prices=prices,
            portfolio_equity=portfolio_equity,
            signal_ts=signal_ts,
            min_rebalance_weight=min_rebalance_weight,
            max_slice_notional=max_slice_notional,
            order_type=order_type,
        )

        orders: list[dict[str, Any]] = []
        fills: list[dict[str, Any]] = []
        counts = {
            "submitted_n": 0,
            "deduped_n": 0,
            "filled_n": 0,
            "partial_n": 0,
            "cancelled_n": 0,
            "expired_n": 0,
            "rejected_n": 0,
        }

        for item in planned:
            sym = item["symbol"]
            res = self.oms.submit_intent(
                sleeve_id=item["sleeve_id"],
                symbol=sym,
                side=item["side"],
                qty_target=float(item["qty_target"]),
                fill_bar=norm_bars.get(sym),
                signal_ts=signal_ts,
                asteroid_id=asteroid_id,
                order_type=item["order_type"],
                client_order_id=item["client_order_id"],
                parent_batch_id=item["parent_batch_id"],
                slice_index=int(item["slice_index"]),
                venue_mode=venue_mode,
                book=book,
                apply_to_book=apply_to_book,
                enforce_breach_guard=enforce_breach_guard,
                maker_offset_bps=maker_offset_bps,
                max_bar_participation=max_bar_participation,
                cancel_unfilled=cancel_unfilled,
                fallback_to_taker=fallback_to_taker,
                expire_on_miss=expire_on_miss,
                meta={
                    "target_weight": item["target_weight"],
                    "current_weight": item["current_weight"],
                    "ref_price": item["ref_price"],
                },
            )
            order_row = res.get("order")
            if isinstance(order_row, dict):
                orders.append(order_row)
                st = str(order_row.get("status") or "").lower()
                if st == "filled":
                    counts["filled_n"] += 1
                elif st == "partial_filled":
                    counts["partial_n"] += 1
                elif st == "cancelled":
                    counts["cancelled_n"] += 1
                elif st == "expired":
                    counts["expired_n"] += 1
                elif st == "rejected":
                    counts["rejected_n"] += 1
                elif st == "submitted":
                    counts["submitted_n"] += 1
            if res.get("deduped"):
                counts["deduped_n"] += 1
            fills.extend(res.get("fills") or [])

        kill_tripped = bool(
            self.oms.kill_switch is not None
            and getattr(self.oms.kill_switch, "tripped", False)
        )
        return {
            "ok": not kill_tripped,
            "reason": "kill_switch_tripped" if kill_tripped else "ok",
            "sleeve_id": sleeve.id,
            "asteroid_id": asteroid_id,
            "planned_n": len(planned),
            **counts,
            "orders": orders,
            "fills": fills,
            "venue_touched": False,
            "mainnet_opened": False,
        }


def _deterministic_batch_id(sleeve_id: str, asteroid_id: str, signal_ts: str) -> str:
    raw = f"{sleeve_id}|{asteroid_id}|{signal_ts}"
    return "batch_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _slice_quantity(
    *,
    trade_qty: float,
    price: float,
    sleeve_id: str,
    min_qty: float,
    max_slice_notional: float | None,
) -> list[float]:
    if max_slice_notional is None or float(max_slice_notional) <= 0.0:
        return [float(trade_qty)]
    raw_cap = float(max_slice_notional) / float(price)
    slices: list[float] = []
    if sleeve_id == "us_equity":
        step_cap = int(max(1, math.floor(raw_cap + 1e-12)))
        rem = int(round(trade_qty))
        while rem > 0:
            step = min(step_cap, rem)
            slices.append(float(step))
            rem -= step
        return slices

    step_cap = max(raw_cap, float(min_qty))
    rem = float(trade_qty)
    while rem > 1e-12:
        if rem <= step_cap + 1e-12:
            slices.append(rem)
            break
        slices.append(step_cap)
        rem -= step_cap
    return slices
