"""独立对账守护与实测滑点漂移诊断：绝不自动凑平账目，严守停机开关与只读对账边界。"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from pulsar.execution.oms import _resolve_sleeve_or_raise, expected_model_cost_bps
from pulsar.markets.sandbox import costs_for
from pulsar.research.fills import net_qty_by_symbol
from pulsar.research.ledger import cash_from_orders
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import book_for_market


def aggregate_oms_positions(runtime_or_db: Any, sleeve_id: str) -> dict[str, Any]:
    """严格从数据库 oms_fills 独立重算某资产线净持仓与现金变动，不依赖内存缓存。"""
    db = getattr(runtime_or_db, "db", runtime_or_db)
    sleeve = _resolve_sleeve_or_raise(sleeve_id)
    fills = db.list_oms_fills(sleeve.id, limit=100_000, ascending=True)
    raw_positions = net_qty_by_symbol(fills)
    positions = {
        str(sym).strip().upper(): float(qty)
        for sym, qty in sorted(raw_positions.items())
        if abs(float(qty)) > 1e-12
    }
    cash_delta = cash_from_orders(fills, 0.0)
    total_fees = sum(float(row.get("fee") or 0.0) for row in fills)
    return {
        "sleeve_id": sleeve.id,
        "positions": positions,
        "cash_delta": float(cash_delta),
        "total_fees": float(total_fees),
        "fills_n": len(fills),
        "last_fill_ts": fills[-1].get("fill_ts") if fills else None,
    }


def reconcile_sleeve(
    runtime_or_db: Any,
    sleeve_id: str,
    *,
    reference_positions: Mapping[str, float] | None = None,
    reference_cash: float | None = None,
    initial_cash: float | None = None,
    qty_tol: float = 1e-6,
    cash_tol_pct: float = 0.001,
    critical_cash_pct: float = 0.01,
    trip_kill_on_critical: bool = False,
    kill_switch: KillSwitch | None = None,
) -> dict[str, Any]:
    """逐标的核对 OMS 成交聚合持仓/现金与外部或账本快照，超差落盘不可变对账事件。"""
    db = getattr(runtime_or_db, "db", runtime_or_db)
    sleeve = _resolve_sleeve_or_raise(sleeve_id)
    if kill_switch is None:
        kill_switch = getattr(runtime_or_db, "kill", None)
    settings = getattr(runtime_or_db, "settings", None)
    open_cash = (
        float(initial_cash)
        if initial_cash is not None
        else float(getattr(settings, "starting_cash", 100_000.0))
    )

    agg = aggregate_oms_positions(db, sleeve.id)
    local_positions: dict[str, float] = agg["positions"]
    local_cash = open_cash + float(agg["cash_delta"])

    if reference_positions is not None:
        ref_positions = {
            str(k).strip().upper(): float(v)
            for k, v in reference_positions.items()
            if abs(float(v)) > 1e-12
        }
        ref_cash = float(reference_cash) if reference_cash is not None else local_cash
        ref_source = "external_snapshot"
    else:
        book = (
            runtime_or_db.markets.book_for(sleeve.market_id)
            if hasattr(runtime_or_db, "markets")
            else None
        )
        orders_rows = db.fetchall(
            "SELECT symbol, side, quantity, price, fee FROM orders WHERE sleeve_id = ? ORDER BY ts ASC",
            (sleeve.id,),
        )
        if (
            book is not None
            and agg["fills_n"] > 0
            and (book.positions() or abs(float(book.cash) - open_cash) > 1e-6)
        ):
            ref_positions = {
                str(pos.symbol).strip().upper(): float(pos.quantity)
                for pos in book.positions()
                if abs(float(pos.quantity)) > 1e-12
            }
            ref_cash = float(reference_cash) if reference_cash is not None else float(book.cash)
            ref_source = "paper_book"
        elif orders_rows and agg["fills_n"] > 0:
            raw_ref = net_qty_by_symbol(orders_rows)
            ref_positions = {
                str(sym).strip().upper(): float(qty)
                for sym, qty in raw_ref.items()
                if abs(float(qty)) > 1e-12
            }
            ref_cash = (
                float(reference_cash)
                if reference_cash is not None
                else float(cash_from_orders(orders_rows, open_cash))
            )
            ref_source = "orders_ledger"
        else:
            ref_positions = dict(local_positions)
            ref_cash = float(reference_cash) if reference_cash is not None else local_cash
            ref_source = "oms_self_check"

    discrepancies: list[dict[str, Any]] = []
    max_qty_diff = 0.0
    all_symbols = sorted(set(local_positions.keys()) | set(ref_positions.keys()))
    for sym in all_symbols:
        local_qty = float(local_positions.get(sym, 0.0))
        ref_qty = float(ref_positions.get(sym, 0.0))
        qty_diff = abs(local_qty - ref_qty)
        max_qty_diff = max(max_qty_diff, qty_diff)

        direction_flip = (local_qty > qty_tol and ref_qty < -qty_tol) or (
            local_qty < -qty_tol and ref_qty > qty_tol
        )
        missing_or_extra = (abs(local_qty) > qty_tol) != (abs(ref_qty) > qty_tol)
        severe_qty = qty_diff > max(qty_tol, 0.10 * max(abs(local_qty), abs(ref_qty)))

        if direction_flip:
            severity, kind = "critical", "direction_mismatch"
        elif missing_or_extra:
            severity, kind = "critical", "missing_or_extra_position"
        elif severe_qty:
            severity, kind = "critical", "qty_drift_critical"
        elif qty_diff > qty_tol:
            severity, kind = "warning", "qty_drift_warning"
        else:
            continue

        discrepancies.append(
            {
                "kind": kind,
                "severity": severity,
                "symbol": sym,
                "local_qty": local_qty,
                "ref_qty": ref_qty,
                "qty_diff": qty_diff,
            }
        )

    cash_denom = max(abs(ref_cash), abs(local_cash), 1.0)
    cash_diff_pct = abs(local_cash - ref_cash) / cash_denom
    if cash_diff_pct > float(critical_cash_pct):
        discrepancies.append(
            {
                "kind": "cash_drift_critical",
                "severity": "critical",
                "local_cash": local_cash,
                "ref_cash": ref_cash,
                "cash_diff_pct": cash_diff_pct,
            }
        )
    elif cash_diff_pct > float(cash_tol_pct):
        discrepancies.append(
            {
                "kind": "cash_drift_warning",
                "severity": "warning",
                "local_cash": local_cash,
                "ref_cash": ref_cash,
                "cash_diff_pct": cash_diff_pct,
            }
        )

    severities = {item.get("severity") for item in discrepancies}
    if "critical" in severities:
        status = "drift_critical"
    elif "warning" in severities:
        status = "drift_warning"
    else:
        status = "ok"

    kill_tripped = False
    if status == "drift_critical" and trip_kill_on_critical and kill_switch is not None:
        kill_switch.trip("reconcile_drift_critical", sleeve.id)
        kill_tripped = True
        db.add_risk_event(
            book_for_market(sleeve.market_id),
            "kill",
            {"reason": "reconcile_drift_critical", "sleeve_id": sleeve.id},
        )

    event_id = f"rec_{uuid.uuid4().hex[:16]}"
    event = db.add_reconciliation_event(
        event_id=event_id,
        sleeve_id=sleeve.id,
        status=status,
        local_cash=local_cash,
        ref_cash=ref_cash,
        cash_diff_pct=cash_diff_pct,
        max_qty_diff=max_qty_diff,
        discrepancies=discrepancies,
        kill_tripped=kill_tripped,
    )
    if status != "ok":
        db.audit(
            "execution",
            "reconcile_drift",
            {
                "event_id": event_id,
                "sleeve_id": sleeve.id,
                "status": status,
                "cash_diff_pct": cash_diff_pct,
                "max_qty_diff": max_qty_diff,
                "kill_tripped": kill_tripped,
            },
        )

    if status == "ok":
        summary_zh = f"{sleeve.label_zh} 独立对账一致（偏差在容差内，现金差 {cash_diff_pct:.3%}）。"
    elif status == "drift_warning":
        summary_zh = (
            f"{sleeve.label_zh} 发现轻度对账偏差（{len(discrepancies)} 项，现金差 {cash_diff_pct:.3%}），已记不可变事件。"
        )
    else:
        summary_zh = (
            f"{sleeve.label_zh} 出现严重对账漂移（{len(discrepancies)} 项，现金差 {cash_diff_pct:.3%}）"
            + ("，已触发停机开关。" if kill_tripped else "，已记告警等待人工处理（未私改账本）。")
        )

    return {
        "ok": True,
        "event_id": event_id,
        "sleeve_id": sleeve.id,
        "sleeve_label_zh": sleeve.label_zh,
        "status": status,
        "ref_source": ref_source,
        "local_positions": local_positions,
        "ref_positions": ref_positions,
        "local_cash": local_cash,
        "ref_cash": ref_cash,
        "cash_diff_pct": cash_diff_pct,
        "max_qty_diff": max_qty_diff,
        "discrepancies": discrepancies,
        "kill_tripped": kill_tripped,
        "ledger_modified": False,
        "venue_touched": False,
        "summary_zh": summary_zh,
        "event": event,
    }


def slippage_drift_report(
    runtime_or_db: Any,
    sleeve_id: str,
    *,
    window_fills: int = 50,
    alert_ratio: float = 1.5,
    min_samples: int = 10,
) -> dict[str, Any]:
    """对比近期 OMS 成交实测磨损与 sandbox.costs_for 预期成本，识别模型漂移。"""
    db = getattr(runtime_or_db, "db", runtime_or_db)
    sleeve = _resolve_sleeve_or_raise(sleeve_id)
    cap = max(1, int(window_fills or 50))
    fills = db.list_oms_fills(sleeve.id, limit=cap, ascending=False)
    orders = db.list_oms_orders(sleeve.id, limit=max(100, cap * 2))
    order_by_cid = {str(o.get("client_order_id") or ""): o for o in orders}

    costs = costs_for(sleeve)
    baseline_expected_bps = expected_model_cost_bps(costs, 0.0, 0.0)

    realized_list: list[float] = []
    expected_list: list[float] = []
    maker_n = 0
    for row in fills:
        qty = float(row.get("quantity") or 0.0)
        px = float(row.get("price") or 0.0)
        fee = float(row.get("fee") or 0.0)
        notional = qty * px
        fee_bps = (fee / notional * 10_000.0) if notional > 0.0 else 0.0
        slip_bps = max(0.0, float(row.get("slippage_bps") or 0.0))
        realized_bps = slip_bps + fee_bps

        cid = str(row.get("client_order_id") or "")
        ord_row = order_by_cid.get(cid)
        if ord_row and ord_row.get("expected_cost_bps") is not None:
            exp_bps = float(ord_row["expected_cost_bps"])
        else:
            exp_bps = baseline_expected_bps

        realized_list.append(realized_bps)
        expected_list.append(exp_bps)
        if str(row.get("liquidity_role") or "").lower() == "maker":
            maker_n += 1

    samples_n = len(fills)
    orders_n = len(orders)
    partial_n = sum(
        1
        for o in orders
        if str(o.get("status") or "").lower() == "partial_filled"
        or str(o.get("reason") or "") == "timeout_partial_cancel"
    )
    cancel_n = sum(
        1 for o in orders if str(o.get("status") or "").lower() == "cancelled"
    )

    avg_realized_bps = (sum(realized_list) / samples_n) if samples_n else 0.0
    avg_expected_bps = (sum(expected_list) / samples_n) if samples_n else baseline_expected_bps
    drift_ratio = (avg_realized_bps / avg_expected_bps) if avg_expected_bps > 0 else 0.0
    sufficient_samples = samples_n >= int(min_samples)
    cost_model_alert = bool(sufficient_samples and drift_ratio > float(alert_ratio))

    maker_ratio = (maker_n / samples_n) if samples_n else 0.0
    partial_ratio = (partial_n / orders_n) if orders_n else 0.0
    cancel_ratio = (cancel_n / orders_n) if orders_n else 0.0

    if not sufficient_samples:
        status = "insufficient_samples"
        advice_zh = (
            f"{sleeve.label_zh} 成交样本仅 {samples_n} 笔（不足 {min_samples} 笔），暂不触发成本漂移告警。"
        )
    elif cost_model_alert:
        status = "drift_alert"
        advice_zh = (
            f"{sleeve.label_zh} 实测成本 {avg_realized_bps:.2f} bps 达预期 {avg_expected_bps:.2f} bps 的 "
            f"{drift_ratio:.2f}×（超过 {alert_ratio:.1f}× 阈值），建议人审上调滑点/冲击成本假设并收紧换手。"
        )
    else:
        status = "ok"
        advice_zh = (
            f"{sleeve.label_zh} 实测成本 {avg_realized_bps:.2f} bps，相对预期 {avg_expected_bps:.2f} bps "
            f"漂移比 {drift_ratio:.2f}×，滑点模型处于稳态区间。"
        )

    return {
        "ok": True,
        "sleeve_id": sleeve.id,
        "sleeve_label_zh": sleeve.label_zh,
        "status": status,
        "samples_n": samples_n,
        "min_samples": int(min_samples),
        "sufficient_samples": sufficient_samples,
        "avg_realized_bps": float(avg_realized_bps),
        "avg_expected_bps": float(avg_expected_bps),
        "drift_ratio": float(drift_ratio),
        "alert_ratio": float(alert_ratio),
        "cost_model_alert": cost_model_alert,
        "maker_ratio": float(maker_ratio),
        "partial_ratio": float(partial_ratio),
        "cancel_ratio": float(cancel_ratio),
        "advice_zh": advice_zh,
    }
