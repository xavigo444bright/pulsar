"""纸面优先工业级 OMS：幂等防重单、Maker 优先限价/部分成交/超时撤单撮合、主网硬锁。"""

from __future__ import annotations

import hashlib
import math
from typing import Any

from pulsar.config import Settings, get_settings
from pulsar.db import Database, utcnow
from pulsar.markets.paper import PaperBook
from pulsar.markets.sandbox import (
    FirstSandboxReadOnly,
    SandboxCosts,
    bar_px,
    costs_for,
    quote_fill,
)
from pulsar.ports.market import Order
from pulsar.research.second_sandbox import bar_ts
from pulsar.risk.gates import GateFinding, evaluate_gates
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import book_for_market, limits_from_settings
from pulsar.sleeves import SLEEVE_BY_ID, resolve_sleeve


class MainnetLockedError(PermissionError):
    """主网开关未由人线下显式开启前，任何非第二沙箱下单请求一律拦截。"""


def deterministic_client_order_id(
    *,
    sleeve_id: str,
    asteroid_id: str | None,
    signal_ts: str,
    symbol: str,
    side: str,
    slice_index: int = 0,
) -> str:
    """基于策略意图要素生成 SHA-256 幂等委托键（cid_ 前缀）。"""
    raw = (
        f"{str(sleeve_id or '').strip()}|"
        f"{str(asteroid_id or '').strip()}|"
        f"{str(signal_ts or '').strip()}|"
        f"{str(symbol or '').strip().upper()}|"
        f"{str(side or '').strip().lower()}|"
        f"{int(slice_index)}"
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"cid_{digest[:24]}"


def _resolve_sleeve_or_raise(sleeve_id: str):
    sid = str(sleeve_id or "").strip()
    sleeve = SLEEVE_BY_ID.get(sid) or resolve_sleeve(sid)
    if sleeve is None:
        raise ValueError(f"unknown_sleeve:{sleeve_id}")
    return sleeve


def expected_model_cost_bps(
    costs: SandboxCosts,
    qty: float,
    volume: float = 0.0,
) -> float:
    """基于 sandbox.costs_for 计算预期全流程交易成本（点差半边 + 滑点 + 冲击 + 佣金，bps）。"""
    impact = (
        min(20.0, float(costs.impact_coeff) * max(float(qty), 0.0) / float(volume))
        if volume > 0
        else 0.0
    )
    return (
        float(costs.spread_bps) / 2.0
        + float(costs.slippage_bps)
        + impact
        + float(costs.commission_bps)
    )


def _adverse_slippage_bps(side: str, fill_price: float, mid: float) -> float:
    if mid <= 0:
        return 0.0
    if side == "buy":
        raw = (float(fill_price) - float(mid)) / float(mid) * 10_000.0
    else:
        raw = (float(mid) - float(fill_price)) / float(mid) * 10_000.0
    return max(0.0, raw)


def match_on_bar(
    *,
    side: str,
    order_type: str,
    qty_target: float,
    fill_bar: Any,
    costs: SandboxCosts,
    sleeve_id: str,
    limit_price: float | None = None,
    signal_ts: str = "",
    maker_offset_bps: float = 2.0,
    max_bar_participation: float = 0.05,
    cancel_unfilled: bool = True,
    fallback_to_taker: bool = False,
    expire_on_miss: bool = True,
) -> dict[str, Any]:
    """在信号后下一根真实 OHLCV K 线上模拟 Maker 优先限价/部分成交/超时撤单或市价撮合。"""
    norm_side = str(side).strip().lower()
    norm_type = str(order_type).strip().lower()
    qty = float(qty_target)
    mid = bar_px(fill_bar, prefer_open=True)
    open_raw = getattr(fill_bar, "open", None)
    open_px = float(open_raw) if open_raw is not None and float(open_raw) > 0 else mid
    high_raw = getattr(fill_bar, "high", None)
    low_raw = getattr(fill_bar, "low", None)
    high_px = float(high_raw) if high_raw is not None and float(high_raw) > 0 else max(open_px, mid)
    low_px = float(low_raw) if low_raw is not None and float(low_raw) > 0 else min(open_px, mid)
    volume = max(0.0, float(getattr(fill_bar, "volume", 0.0) or 0.0))
    fill_ts_iso = bar_ts(fill_bar).isoformat()
    exp_cost_bps = expected_model_cost_bps(costs, qty, volume)

    if norm_type == "market":
        q = quote_fill(
            norm_side,
            fill_bar,
            qty,
            costs,
            signal_ts=signal_ts or None,
            urgent=False,
        )
        fee_bps = float(costs.commission_bps)
        fee = qty * q.price * fee_bps / 10_000.0
        slip_bps = _adverse_slippage_bps(norm_side, q.price, mid)
        realized_bps = slip_bps + fee_bps
        return {
            "status": "filled",
            "reason": "market_filled",
            "lifecycle": ["created", "submitted", "filled"],
            "limit_price": None,
            "expected_mid": mid,
            "expected_cost_bps": exp_cost_bps,
            "realized_cost_bps": realized_bps,
            "qty_filled": qty,
            "avg_fill_price": q.price,
            "fills": [
                {
                    "quantity": qty,
                    "price": q.price,
                    "fee": fee,
                    "liquidity_role": "taker",
                    "slippage_bps": slip_bps,
                    "realized_cost_bps": realized_bps,
                    "fill_ts": fill_ts_iso,
                }
            ],
        }

    # limit_maker 或普通 limit
    if limit_price is not None and float(limit_price) > 0:
        lpx = float(limit_price)
    elif norm_type == "limit_maker":
        offset = float(maker_offset_bps) / 10_000.0
        lpx = mid * (1.0 - offset) if norm_side == "buy" else mid * (1.0 + offset)
    else:
        lpx = mid

    touched = (low_px <= lpx) if norm_side == "buy" else (high_px >= lpx)
    if not touched:
        miss_status = "expired" if expire_on_miss else "submitted"
        miss_reason = "limit_not_touched" if expire_on_miss else "waiting_limit_fill"
        lifecycle = ["created", "submitted", miss_status] if expire_on_miss else ["created", "submitted"]
        return {
            "status": miss_status,
            "reason": miss_reason,
            "lifecycle": lifecycle,
            "limit_price": lpx,
            "expected_mid": mid,
            "expected_cost_bps": exp_cost_bps,
            "realized_cost_bps": 0.0,
            "qty_filled": 0.0,
            "avg_fill_price": None,
            "fills": [],
        }

    max_qty = max(0.0, volume * max(0.0, float(max_bar_participation)))
    if sleeve_id == "us_equity":
        max_qty = float(int(math.floor(max_qty + 1e-12)))

    if max_qty <= 0.0 and not (fallback_to_taker and volume > 0):
        zero_status = "expired" if expire_on_miss else "cancelled"
        zero_reason = "zero_bar_volume" if volume <= 0 else "participation_cap_zero"
        return {
            "status": zero_status,
            "reason": zero_reason,
            "lifecycle": ["created", "submitted", zero_status],
            "limit_price": lpx,
            "expected_mid": mid,
            "expected_cost_bps": exp_cost_bps,
            "realized_cost_bps": 0.0,
            "qty_filled": 0.0,
            "avg_fill_price": None,
            "fills": [],
        }

    crossing_open = (norm_side == "buy" and lpx >= open_px) or (norm_side == "sell" and lpx <= open_px)
    if norm_type == "limit" and crossing_open:
        first_qty = min(qty, max_qty) if max_qty > 0 else qty
        q = quote_fill(
            norm_side,
            fill_bar,
            first_qty,
            costs,
            signal_ts=signal_ts or None,
            urgent=False,
        )
        fill_px = min(q.price, lpx) if norm_side == "buy" else max(q.price, lpx)
        primary_role = "taker"
        primary_fee_bps = float(costs.commission_bps)
    else:
        first_qty = min(qty, max_qty) if max_qty > 0 else 0.0
        fill_px = min(lpx, open_px) if norm_side == "buy" else max(lpx, open_px)
        primary_role = "maker"
        primary_fee_bps = float(costs.commission_bps) * 0.4

    fills: list[dict[str, Any]] = []
    if first_qty > 0:
        first_fee = first_qty * fill_px * primary_fee_bps / 10_000.0
        first_slip = _adverse_slippage_bps(norm_side, fill_px, mid)
        fills.append(
            {
                "quantity": first_qty,
                "price": fill_px,
                "fee": first_fee,
                "liquidity_role": primary_role,
                "slippage_bps": first_slip,
                "realized_cost_bps": first_slip + primary_fee_bps,
                "fill_ts": fill_ts_iso,
            }
        )

    remaining = max(0.0, qty - first_qty)
    lifecycle = ["created", "submitted"]
    if remaining <= 1e-12:
        status = "filled"
        reason = "maker_filled" if primary_role == "maker" else "limit_filled"
        lifecycle.append("filled")
    else:
        if first_qty > 0:
            lifecycle.append("partial_filled")
        if fallback_to_taker and volume > 0:
            q_rem = quote_fill(
                norm_side,
                fill_bar,
                remaining,
                costs,
                signal_ts=signal_ts or None,
                urgent=False,
            )
            taker_fee_bps = float(costs.commission_bps)
            rem_fee = remaining * q_rem.price * taker_fee_bps / 10_000.0
            rem_slip = _adverse_slippage_bps(norm_side, q_rem.price, mid)
            fills.append(
                {
                    "quantity": remaining,
                    "price": q_rem.price,
                    "fee": rem_fee,
                    "liquidity_role": "taker",
                    "slippage_bps": rem_slip,
                    "realized_cost_bps": rem_slip + taker_fee_bps,
                    "fill_ts": fill_ts_iso,
                }
            )
            status = "filled"
            reason = "partial_maker_taker_fallback"
            lifecycle.append("filled")
        elif cancel_unfilled:
            status = "cancelled"
            reason = "timeout_partial_cancel"
            lifecycle.append("cancelled")
        else:
            status = "partial_filled"
            reason = "partial_volume_cap"

    total_qty = sum(float(item["quantity"]) for item in fills)
    if total_qty > 0:
        avg_px = sum(float(item["quantity"]) * float(item["price"]) for item in fills) / total_qty
        realized_bps = (
            sum(float(item["quantity"]) * float(item["realized_cost_bps"]) for item in fills)
            / total_qty
        )
    else:
        avg_px = None
        realized_bps = 0.0

    return {
        "status": status,
        "reason": reason,
        "lifecycle": lifecycle,
        "limit_price": lpx,
        "expected_mid": mid,
        "expected_cost_bps": exp_cost_bps,
        "realized_cost_bps": realized_bps,
        "qty_filled": total_qty,
        "avg_fill_price": avg_px,
        "fills": fills,
    }


class PaperFirstOMS:
    """纸面优先委托管理系统：默认且强制第二沙箱撮合，主网未开严禁触碰外部通道。"""

    def __init__(
        self,
        db: Database,
        *,
        settings: Settings | None = None,
        kill_switch: KillSwitch | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.kill_switch = kill_switch

    def _live_enabled(self) -> bool:
        return bool(self.settings is not None and self.settings.live_enabled())

    def assert_venue_allowed(
        self,
        venue_mode: str,
        *,
        sleeve_id: str = "",
        symbol: str = "",
        client_order_id: str = "",
    ) -> str:
        """校验下单通道：未线下开启主网前拒绝一切非 second 通道并记录不可变审计日志。"""
        mode = str(venue_mode or "second").strip().lower()
        if mode != "second":
            if not self._live_enabled():
                self.db.audit(
                    "execution",
                    "mainnet_blocked",
                    {
                        "venue_mode": mode,
                        "sleeve_id": sleeve_id,
                        "symbol": symbol,
                        "client_order_id": client_order_id,
                        "reason": "mainnet_locked",
                    },
                )
                raise MainnetLockedError(
                    f"主网与外部通道已锁定（请求通道 {mode!r}，当前 live_enabled=False），禁止越过第二沙箱下单"
                )
            if mode in {"first", "first_sandbox"}:
                raise FirstSandboxReadOnly("第一沙箱仅只读拉行情，禁止下单")
        return mode

    def submit_intent(
        self,
        *,
        sleeve_id: str,
        symbol: str,
        side: str,
        qty_target: float,
        fill_bar: Any | None = None,
        signal_ts: str = "",
        asteroid_id: str | None = None,
        order_type: str = "limit_maker",
        limit_price: float | None = None,
        client_order_id: str | None = None,
        parent_batch_id: str | None = None,
        slice_index: int = 0,
        venue_mode: str = "second",
        book: PaperBook | None = None,
        apply_to_book: bool = True,
        enforce_breach_guard: bool = False,
        maker_offset_bps: float = 2.0,
        max_bar_participation: float = 0.05,
        cancel_unfilled: bool = True,
        fallback_to_taker: bool = False,
        expire_on_miss: bool = True,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sleeve = _resolve_sleeve_or_raise(sleeve_id)
        sym = str(symbol or "").strip().upper()
        norm_side = str(side or "").strip().lower()
        norm_type = str(order_type or "limit_maker").strip().lower()
        if norm_side not in {"buy", "sell"}:
            raise ValueError(f"invalid_side:{side}")
        if norm_type not in {"limit_maker", "limit", "market"}:
            raise ValueError(f"invalid_order_type:{order_type}")
        qty = float(qty_target)
        cid = client_order_id or deterministic_client_order_id(
            sleeve_id=sleeve.id,
            asteroid_id=asteroid_id,
            signal_ts=signal_ts,
            symbol=sym,
            side=norm_side,
            slice_index=slice_index,
        )

        # 1) 主网硬锁：非 second 通道且未线下开启双开关，立即阻断并写审计日志
        mode = self.assert_venue_allowed(
            venue_mode,
            sleeve_id=sleeve.id,
            symbol=sym,
            client_order_id=cid,
        )
        live_ok = self._live_enabled()

        # 2) 幂等去重：同 client_order_id 原样返回；仅当原单处于 submitted 且本次传入 fill_bar 时推进撮合
        existing = self.db.get_oms_order(cid)
        advancing_submitted = (
            existing is not None
            and str(existing.get("status") or "").lower() == "submitted"
            and fill_bar is not None
        )
        if existing is not None and not advancing_submitted:
            existing_fills = self.db.list_oms_fills(client_order_id=cid, ascending=True)
            return {
                "ok": True,
                "deduped": True,
                "order": existing,
                "fills": existing_fills,
            }

        if advancing_submitted and existing is not None:
            existing_qty = float(existing.get("qty_target") or 0.0)
            if existing_qty > 0:
                qty = existing_qty
            if limit_price is None and existing.get("limit_price") is not None:
                limit_price = float(existing["limit_price"])
            if existing.get("order_type"):
                norm_type = str(existing["order_type"]).strip().lower()
            if existing.get("side"):
                norm_side = str(existing["side"]).strip().lower()
            if existing.get("symbol"):
                sym = str(existing["symbol"]).strip().upper()
            asteroid_id = asteroid_id or existing.get("asteroid_id")
            parent_batch_id = parent_batch_id or existing.get("parent_batch_id")

        costs = costs_for(sleeve)
        volume = max(0.0, float(getattr(fill_bar, "volume", 0.0) or 0.0)) if fill_bar is not None else 0.0
        exp_cost_bps = expected_model_cost_bps(costs, max(qty, 0.0), volume)
        base_meta = (
            dict(existing.get("meta") or {})
            if advancing_submitted and existing is not None and isinstance(existing.get("meta"), dict)
            else {}
        )
        meta_payload = {**base_meta, **dict(meta or {})}
        meta_payload["venue_touched"] = False
        meta_payload["mainnet_opened"] = False
        if signal_ts:
            meta_payload.setdefault("signal_ts", signal_ts)
        rejected_lifecycle = (
            ["created", "submitted", "rejected"] if advancing_submitted else ["created", "rejected"]
        )

        # 3) 停机开关与只读限额硬闸校验
        if self.kill_switch is not None and getattr(self.kill_switch, "tripped", False):
            meta_payload["lifecycle"] = list(rejected_lifecycle)
            order_row = self.db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id=sleeve.id,
                asteroid_id=asteroid_id,
                symbol=sym,
                side=norm_side,
                order_type=norm_type,
                qty_target=qty,
                qty_filled=0.0,
                limit_price=limit_price,
                expected_cost_bps=exp_cost_bps,
                realized_cost_bps=0.0,
                status="rejected",
                parent_batch_id=parent_batch_id,
                slice_index=slice_index,
                sandbox=mode,
                reason="kill_switch_tripped",
                meta=meta_payload,
            )
            self.db.audit(
                "execution",
                "order_rejected",
                {
                    "client_order_id": cid,
                    "sleeve_id": sleeve.id,
                    "symbol": sym,
                    "reason": "kill_switch_tripped",
                },
            )
            return {
                "ok": False,
                "deduped": False,
                "reason": "kill_switch_tripped",
                "order": order_row,
                "fills": [],
            }

        if qty <= 0:
            meta_payload["lifecycle"] = list(rejected_lifecycle)
            order_row = self.db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id=sleeve.id,
                asteroid_id=asteroid_id,
                symbol=sym,
                side=norm_side,
                order_type=norm_type,
                qty_target=qty,
                qty_filled=0.0,
                limit_price=limit_price,
                expected_cost_bps=exp_cost_bps,
                realized_cost_bps=0.0,
                status="rejected",
                parent_batch_id=parent_batch_id,
                slice_index=slice_index,
                sandbox=mode,
                reason="non_positive_qty",
                meta=meta_payload,
            )
            return {
                "ok": False,
                "deduped": False,
                "reason": "non_positive_qty",
                "order": order_row,
                "fills": [],
            }

        if book is not None:
            ref_px = (
                bar_px(fill_bar, prefer_open=True)
                if fill_bar is not None
                else float(limit_price or 0.0)
            )
            if ref_px > 0:
                cfg = self.settings or get_settings()
                book_limits = limits_from_settings(cfg)[book_for_market(sleeve.market_id)]
                port_order = Order(
                    symbol=sym,
                    side=norm_side,  # type: ignore[arg-type]
                    quantity=qty,
                    type="market" if norm_type == "market" else "limit",
                    limit_price=limit_price,
                    client_id=cid,
                    asteroid_id=asteroid_id,
                )
                findings = evaluate_gates(
                    book=book,
                    order=port_order,
                    price=ref_px,
                    limits=book_limits,
                    live=bool(mode != "second" and live_ok),
                )
                gate_reject = _check_gate_findings(
                    findings,
                    live_mode=bool(mode != "second" and live_ok),
                    enforce_breach_guard=enforce_breach_guard,
                )
                warnings = [f.gate for f in findings if f.breached]
                if warnings:
                    meta_payload["gate_warnings"] = warnings
                if gate_reject is not None:
                    meta_payload["lifecycle"] = list(rejected_lifecycle)
                    order_row = self.db.upsert_oms_order(
                        client_order_id=cid,
                        sleeve_id=sleeve.id,
                        asteroid_id=asteroid_id,
                        symbol=sym,
                        side=norm_side,
                        order_type=norm_type,
                        qty_target=qty,
                        qty_filled=0.0,
                        limit_price=limit_price,
                        expected_mid=ref_px,
                        expected_cost_bps=exp_cost_bps,
                        realized_cost_bps=0.0,
                        status="rejected",
                        parent_batch_id=parent_batch_id,
                        slice_index=slice_index,
                        sandbox=mode,
                        reason=gate_reject,
                        meta=meta_payload,
                    )
                    self.db.add_risk_event(
                        book_for_market(sleeve.market_id),
                        "oms_gate_rejected",
                        {
                            "client_order_id": cid,
                            "sleeve_id": sleeve.id,
                            "symbol": sym,
                            "reason": gate_reject,
                        },
                    )
                    return {
                        "ok": False,
                        "deduped": False,
                        "reason": gate_reject,
                        "order": order_row,
                        "fills": [],
                    }

        # 4) 未传 K 线时先落盘为 submitted 等待下一根
        if fill_bar is None:
            meta_payload["lifecycle"] = ["created", "submitted"]
            order_row = self.db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id=sleeve.id,
                asteroid_id=asteroid_id,
                symbol=sym,
                side=norm_side,
                order_type=norm_type,
                qty_target=qty,
                qty_filled=0.0,
                limit_price=limit_price,
                expected_mid=limit_price,
                expected_cost_bps=exp_cost_bps,
                realized_cost_bps=0.0,
                status="submitted",
                parent_batch_id=parent_batch_id,
                slice_index=slice_index,
                sandbox=mode,
                reason="awaiting_bar",
                meta=meta_payload,
            )
            return {
                "ok": True,
                "deduped": False,
                "order": order_row,
                "fills": [],
                "venue_touched": False,
                "mainnet_opened": False,
            }

        # 5) 第二沙箱真实 K 线撮合与落盘
        matched = match_on_bar(
            side=norm_side,
            order_type=norm_type,
            qty_target=qty,
            fill_bar=fill_bar,
            costs=costs,
            sleeve_id=sleeve.id,
            limit_price=limit_price,
            signal_ts=signal_ts,
            maker_offset_bps=maker_offset_bps,
            max_bar_participation=max_bar_participation,
            cancel_unfilled=cancel_unfilled,
            fallback_to_taker=fallback_to_taker,
            expire_on_miss=expire_on_miss,
        )
        meta_payload["lifecycle"] = matched["lifecycle"]
        saved_fills: list[dict[str, Any]] = []
        created_ts = utcnow()
        for idx, item in enumerate(matched["fills"]):
            fill_id = _deterministic_fill_id(cid, idx)
            fill_row = self.db.add_oms_fill(
                fill_id=fill_id,
                client_order_id=cid,
                sleeve_id=sleeve.id,
                symbol=sym,
                side=norm_side,
                quantity=float(item["quantity"]),
                price=float(item["price"]),
                fee=float(item["fee"]),
                liquidity_role=str(item["liquidity_role"]),
                slippage_bps=float(item["slippage_bps"]),
                fill_ts=str(item["fill_ts"]),
                created_at=created_ts,
            )
            saved_fills.append(fill_row)
            if book is not None and apply_to_book:
                book.apply_recorded(
                    symbol=sym,
                    side=norm_side,
                    quantity=float(item["quantity"]),
                    price=float(item["price"]),
                    fee=float(item["fee"]),
                    asset_class=sleeve.asset_class,
                )

        order_row = self.db.upsert_oms_order(
            client_order_id=cid,
            sleeve_id=sleeve.id,
            asteroid_id=asteroid_id,
            symbol=sym,
            side=norm_side,
            order_type=norm_type,
            qty_target=qty,
            qty_filled=float(matched["qty_filled"]),
            limit_price=matched["limit_price"],
            avg_fill_price=matched["avg_fill_price"],
            expected_mid=matched["expected_mid"],
            expected_cost_bps=matched["expected_cost_bps"],
            realized_cost_bps=matched["realized_cost_bps"],
            status=str(matched["status"]),
            parent_batch_id=parent_batch_id,
            slice_index=slice_index,
            sandbox=mode,
            reason=str(matched["reason"]),
            meta=meta_payload,
        )
        return {
            "ok": True,
            "deduped": False,
            "order": order_row,
            "fills": saved_fills,
            "venue_touched": False,
            "mainnet_opened": False,
        }

    def status_summary(self, sleeve_id: str, *, limit: int = 40) -> dict[str, Any]:
        """汇总某资产线近期 OMS 委托状态计数、Maker 成交比、成交量加权实测与预期成本。"""
        sleeve = _resolve_sleeve_or_raise(sleeve_id)
        orders = self.db.list_oms_orders(sleeve.id, limit=max(1, int(limit or 40)))
        order_ids = {cid for row in orders if (cid := str(row.get("client_order_id") or ""))}
        if order_ids:
            recent_fills = self.db.list_oms_fills(sleeve.id, limit=max(200, int(limit or 40) * 5))
            fills = [f for f in recent_fills if str(f.get("client_order_id") or "") in order_ids]
        else:
            fills = []

        status_counts: dict[str, int] = {
            "created": 0,
            "submitted": 0,
            "partial_filled": 0,
            "filled": 0,
            "cancelled": 0,
            "expired": 0,
            "rejected": 0,
        }
        filled_weight = 0.0
        realized_num = 0.0
        expected_num = 0.0
        for row in orders:
            st = str(row.get("status") or "").lower()
            status_counts[st] = status_counts.get(st, 0) + 1
            qf = float(row.get("qty_filled") or 0.0)
            if qf > 0:
                filled_weight += qf
                realized_num += qf * float(row.get("realized_cost_bps") or 0.0)
                expected_num += qf * float(row.get("expected_cost_bps") or 0.0)

        total_fill_qty = 0.0
        maker_fill_qty = 0.0
        maker_fills_n = 0
        for row in fills:
            q = float(row.get("quantity") or 0.0)
            total_fill_qty += q
            if str(row.get("liquidity_role") or "").lower() == "maker":
                maker_fill_qty += q
                maker_fills_n += 1

        maker_fill_ratio = (maker_fill_qty / total_fill_qty) if total_fill_qty > 0 else None
        avg_realized_cost_bps = (realized_num / filled_weight) if filled_weight > 0 else 0.0
        avg_expected_cost_bps = (expected_num / filled_weight) if filled_weight > 0 else 0.0
        maker_ratio_zh = f"{maker_fill_ratio:.1%}" if maker_fill_ratio is not None else "—"

        summary_zh = (
            f"{sleeve.label_zh} 近期共 {len(orders)} 笔委托："
            f"全成 {status_counts['filled']} · 部分成交 {status_counts['partial_filled']} · "
            f"撤单 {status_counts['cancelled']} · 过期 {status_counts['expired']} · "
            f"拒单 {status_counts['rejected']}；"
            f"Maker 成交占比 {maker_ratio_zh}，"
            f"成交量加权实测成本 {avg_realized_cost_bps:.2f} bps（预期 {avg_expected_cost_bps:.2f} bps）。"
        )
        return {
            "ok": True,
            "sleeve_id": sleeve.id,
            "sleeve_label_zh": sleeve.label_zh,
            "orders_n": len(orders),
            "fills_n": len(fills),
            "maker_fills_n": maker_fills_n,
            "status_counts": status_counts,
            "maker_fill_ratio": maker_fill_ratio,
            "avg_realized_cost_bps": avg_realized_cost_bps,
            "avg_expected_cost_bps": avg_expected_cost_bps,
            "orders": orders,
            "summary_zh": summary_zh,
            "venue_touched": False,
            "mainnet_opened": False,
        }


def _deterministic_fill_id(client_order_id: str, index: int) -> str:
    raw = f"{client_order_id}|{int(index)}"
    return "fill_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _check_gate_findings(
    findings: list[GateFinding],
    *,
    live_mode: bool,
    enforce_breach_guard: bool,
) -> str | None:
    for item in findings:
        if item.hard_block:
            return f"gate_hard_block:{item.gate}"
        if live_mode and item.needs_human:
            return f"gate_needs_human:{item.gate}"
        if enforce_breach_guard and item.breached:
            return f"gate_breached:{item.gate}"
    return None
