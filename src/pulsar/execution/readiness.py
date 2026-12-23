"""只读灰度准入体检卡：三条资产线 6 项硬门槛检验，绝不自动开启主网或催促放行。"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import numpy as np

from pulsar.backtest.engine import _max_drawdown, _sharpe, periods_for_sleeve
from pulsar.config import get_settings
from pulsar.execution.oms import _resolve_sleeve_or_raise
from pulsar.execution.reconciler import slippage_drift_report
from pulsar.research.second_sandbox import metrics_from_orders, parse_ts
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import BookLimits, book_for_market, limits_from_settings

CANARY_MIN_DAYS: dict[str, int] = {
    "crypto_spot": 30,
    "us_equity": 60,
    "us_future": 60,
}
CANARY_ALLOC_MIN = 0.01
CANARY_ALLOC_MAX = 0.05


def evaluate_canary_readiness(
    runtime_or_db: Any,
    sleeve_id: str,
    *,
    canary_alloc_pct: float = 0.02,
    now: datetime | None = None,
    limits: dict[str, BookLimits] | None = None,
    kill_switch: KillSwitch | None = None,
    live_enabled: bool = False,
) -> dict[str, Any]:
    """按 6 项硬门槛只读检验指定资产线是否满足极小额灰度准入（1%–5%），绝不开主网。"""
    _ = live_enabled  # 仅作只读上下文记录，体检卡绝不代开主网
    db = getattr(runtime_or_db, "db", runtime_or_db)
    sleeve = _resolve_sleeve_or_raise(sleeve_id)
    if kill_switch is None:
        kill_switch = getattr(runtime_or_db, "kill", None)
    settings = getattr(runtime_or_db, "settings", None) or get_settings()
    resolved_limits = limits if limits is not None else limits_from_settings(settings)
    limit_key = book_for_market(sleeve.market_id)
    book_limits = resolved_limits[limit_key]
    max_dd_limit = float(book_limits.max_drawdown_pct)
    starting_cash = float(getattr(settings, "starting_cash", 100_000.0))

    now_bound = (
        (now if now.tzinfo else now.replace(tzinfo=timezone.utc))
        if now is not None
        else None
    )

    freezes = [
        f
        for f in db.list_sandbox_freezes()
        if str(f.get("sleeve_id") or "") == sleeve.id
    ]
    cutoff_dts = [
        dt
        for f in freezes
        if (dt := parse_ts(f.get("cutoff_ts"))) is not None
    ]
    earliest_cutoff = min(cutoff_dts) if cutoff_dts else None

    oms_fills = db.list_oms_fills(sleeve.id, limit=100_000, ascending=True)
    orders_rows = db.fetchall(
        """SELECT id, symbol, side, quantity, price, fee, ts, COALESCE(sandbox, 'second') AS sandbox
           FROM orders
           WHERE sleeve_id = ? AND COALESCE(sandbox, 'second') = 'second'
           ORDER BY ts ASC, id ASC""",
        (sleeve.id,),
    )
    if earliest_cutoff is not None:
        post_orders = [
            r
            for r in orders_rows
            if (dt := parse_ts(r.get("ts"))) is not None and dt > earliest_cutoff
        ]
    else:
        post_orders = orders_rows

    if now_bound is not None:
        oms_fills = [
            r
            for r in oms_fills
            if (dt := parse_ts(r.get("fill_ts"))) is not None and dt <= now_bound
        ]
        post_orders = [
            r
            for r in post_orders
            if (dt := parse_ts(r.get("ts"))) is not None and dt <= now_bound
        ]

    # 1) 蒙眼实测天数（严格依据第二沙箱真实成交/重放时间戳，绝不拿回测天数顶替）
    all_dts = [
        dt
        for dt in (
            [parse_ts(r.get("fill_ts")) for r in oms_fills]
            + [parse_ts(r.get("ts")) for r in post_orders]
        )
        if dt is not None
    ]
    required_days = int(CANARY_MIN_DAYS.get(sleeve.id, 60))
    if all_dts:
        distinct_dates = len({dt.date() for dt in all_dts})
        if sleeve.id == "crypto_spot":
            anchor_start = min([earliest_cutoff, *all_dts]) if earliest_cutoff else min(all_dts)
            anchor_end = max(all_dts)
            for f in freezes:
                rep_dt = parse_ts(f.get("last_replay_ts"))
                if rep_dt is not None and (now_bound is None or rep_dt <= now_bound):
                    anchor_end = max(anchor_end, rep_dt)
            span_days = max(0, int(math.floor((anchor_end - anchor_start).total_seconds() / 86400.0)))
            forward_days = max(span_days, distinct_dates)
        else:
            forward_days = distinct_dates
    else:
        forward_days = 0
    days_ok = forward_days >= required_days

    # 2) & 3) 第二沙箱净表现与最大回撤
    perf_rows = oms_fills if oms_fills else post_orders
    perf = _second_sandbox_performance(
        perf_rows,
        sleeve_id=sleeve.id,
        starting_cash=starting_cash,
    )
    net_return = float(perf["net_return"])
    net_sharpe = float(perf["sharpe"])
    max_drawdown = float(perf["max_drawdown"])
    closed_trades = int(perf["closed_trades"])

    perf_ok = closed_trades >= 1 and net_return > 0.0 and net_sharpe > 0.0
    drawdown_ok = max_drawdown <= max_dd_limit

    # 4) 成本与滑点漂移受控
    slip = slippage_drift_report(db, sleeve.id)
    slip_ok = not bool(slip.get("cost_model_alert"))

    # 5) 对账零未解异常且停机开关未触发
    rec_events = db.list_reconciliation_events(sleeve.id, limit=1000)
    latest_rec_status = str(rec_events[0].get("status") or "none").lower() if rec_events else "none"
    unresolved_critical_n = 0
    for ev in rec_events:
        st = str(ev.get("status") or "").lower()
        if st == "ok":
            break
        if st == "drift_critical":
            unresolved_critical_n += 1
    kill_tripped = bool(kill_switch is not None and getattr(kill_switch, "tripped", False))
    reconcile_ok = (
        not kill_tripped
        and latest_rec_status != "drift_critical"
        and unresolved_critical_n == 0
    )

    # 6) 灰度资金帽边界（1%–5%）
    alloc_pct = float(canary_alloc_pct)
    cap_ok = CANARY_ALLOC_MIN - 1e-12 <= alloc_pct <= CANARY_ALLOC_MAX + 1e-12

    day_unit = "自然日" if sleeve.id == "crypto_spot" else "交易日"
    checks = [
        {
            "id": "forward_days",
            "name_zh": "第二沙箱盲测时长",
            "passed": bool(days_ok),
            "current_zh": f"{forward_days} {day_unit}",
            "required_zh": f">= {required_days} {day_unit}",
        },
        {
            "id": "net_performance",
            "name_zh": "扣费后净收益与净夏普",
            "passed": bool(perf_ok),
            "current_zh": f"净收益 {net_return:.2%} · 夏普 {net_sharpe:.2f} · 闭环 {closed_trades} 笔",
            "required_zh": "净收益 > 0 且夏普 > 0（>= 1 笔闭环）",
        },
        {
            "id": "drawdown_cap",
            "name_zh": "第二沙箱回撤守线",
            "passed": bool(drawdown_ok),
            "current_zh": f"{max_drawdown:.2%}",
            "required_zh": f"<= {max_dd_limit:.2%}",
        },
        {
            "id": "slippage_drift",
            "name_zh": "实测滑点漂移受控",
            "passed": bool(slip_ok),
            "current_zh": (
                f"{slip['drift_ratio']:.2f}×（样本 {slip['samples_n']} 笔）"
                if slip.get("samples_n")
                else "暂无 OMS 滑点超标记录"
            ),
            "required_zh": "<= 1.50× 或未触发漂移告警",
        },
        {
            "id": "reconciliation_clean",
            "name_zh": "独立对账零未解异常",
            "passed": bool(reconcile_ok),
            "current_zh": (
                f"状态 {latest_rec_status} · 未解严重漂移 {unresolved_critical_n}"
                + (" · 停机已触发" if kill_tripped else "")
            ),
            "required_zh": "非 drift_critical、未解严重漂移为 0 且停机未触发",
        },
        {
            "id": "canary_cap_bound",
            "name_zh": "灰度初始资金帽合规",
            "passed": bool(cap_ok),
            "current_zh": f"{alloc_pct:.2%}",
            "required_zh": "1.00% – 5.00%（且须人线下开双开关）",
        },
    ]

    passed_n = sum(1 for c in checks if c["passed"])
    ready = passed_n == len(checks)
    if ready:
        summary_zh = (
            f"{sleeve.label_zh} 6/6 项灰度准入体检全部达标（建议灰度比例 {alloc_pct:.1%}）。"
            "主网仍默认关闭，需由人线下确认双物理开关后方可切换。"
        )
    else:
        missing = [c["name_zh"] for c in checks if not c["passed"]]
        summary_zh = (
            f"{sleeve.label_zh} 灰度准入未达标（{passed_n}/6 通过），未过项：{'、'.join(missing)}。"
            "继续留在第二沙箱运行。"
        )

    return {
        "ok": True,
        "sleeve_id": sleeve.id,
        "sleeve_label_zh": sleeve.label_zh,
        "ready": ready,
        "passed_checks_n": passed_n,
        "total_checks_n": len(checks),
        "canary_alloc_pct": alloc_pct,
        "mainnet_auto_open": False,
        "requires_offline_human_dual_switch": True,
        "forward_days": forward_days,
        "required_days": required_days,
        "net_return": net_return,
        "net_sharpe": net_sharpe,
        "max_drawdown": max_drawdown,
        "max_drawdown_limit": max_dd_limit,
        "closed_trades": closed_trades,
        "slippage_drift": slip,
        "reconciliation_status": latest_rec_status,
        "unresolved_critical_n": unresolved_critical_n,
        "kill_tripped": kill_tripped,
        "checks": checks,
        "summary_zh": summary_zh,
        "checked_at": (now_bound or datetime.now(timezone.utc)).isoformat(),
    }


def _second_sandbox_performance(
    rows: list[dict[str, Any]],
    *,
    sleeve_id: str,
    starting_cash: float,
) -> dict[str, Any]:
    if not rows:
        return {
            "net_return": 0.0,
            "sharpe": 0.0,
            "max_drawdown": 0.0,
            "closed_trades": 0,
        }

    symbols = {
        str(r.get("symbol") or "").strip().upper()
        for r in rows
        if str(r.get("symbol") or "").strip()
    }
    ppy = periods_for_sleeve(sleeve_id)
    if len(symbols) <= 1:
        m = metrics_from_orders(rows, starting_cash=starting_cash)
        curve = np.asarray(m.get("equity_curve") or [1.0], dtype=float)
        rets = (
            np.diff(curve) / np.where(curve[:-1] == 0, 1.0, curve[:-1])
            if len(curve) >= 2
            else np.zeros(0, dtype=float)
        )
        return {
            "net_return": float(m.get("total_return") or 0.0),
            "sharpe": float(_sharpe(rets, ppy)) if len(rets) >= 2 else 0.0,
            "max_drawdown": float(m.get("max_drawdown") or 0.0),
            "closed_trades": int(m.get("closed_trades") or 0),
        }

    # 多标的组合成交逐笔按标的独立核算持仓，并按时间戳聚合净值曲线
    cash = float(starting_cash)
    start = cash if cash > 0 else 1.0
    pos: dict[str, tuple[float, float]] = {}
    last_px: dict[str, float] = {}
    closed = 0
    curve_by_ts: list[tuple[str, float]] = []

    for row in rows:
        sym = str(row.get("symbol") or "").strip().upper()
        side = str(row.get("side") or "").strip().lower()
        size = float(row.get("quantity") or 0.0)
        price = float(row.get("price") or 0.0)
        fee = float(row.get("fee") or 0.0)
        if not sym or size <= 0.0 or price <= 0.0:
            continue
        qty, avg = pos.get(sym, (0.0, 0.0))
        signed = size if side == "buy" else -size
        if qty == 0.0 or (qty > 0.0 and signed > 0.0) or (qty < 0.0 and signed < 0.0):
            new_qty = qty + signed
            if abs(new_qty) > 1e-12:
                avg = (avg * abs(qty) + price * abs(signed)) / abs(new_qty)
            qty = new_qty
        else:
            closed += 1
            qty += signed
            if abs(qty) < 1e-12:
                qty = 0.0
                avg = 0.0
        pos[sym] = (qty, avg)
        if side == "buy":
            cash -= size * price + fee
        else:
            cash += size * price - fee
        last_px[sym] = price
        equity = cash + sum(q * last_px.get(s, 0.0) for s, (q, _) in pos.items() if abs(q) > 1e-12)
        ts_key = str(row.get("fill_ts") or row.get("ts") or "")
        if curve_by_ts and ts_key and curve_by_ts[-1][0] == ts_key:
            curve_by_ts[-1] = (ts_key, equity / start)
        else:
            curve_by_ts.append((ts_key, equity / start))

    curve = np.asarray([1.0, *(val for _, val in curve_by_ts)], dtype=float)
    rets = (
        np.diff(curve) / np.where(curve[:-1] == 0, 1.0, curve[:-1])
        if len(curve) >= 2
        else np.zeros(0, dtype=float)
    )
    return {
        "net_return": float(curve[-1] - 1.0) if len(curve) else 0.0,
        "sharpe": float(_sharpe(rets, ppy)) if len(rets) >= 2 else 0.0,
        "max_drawdown": float(_max_drawdown(curve)) if len(curve) else 0.0,
        "closed_trades": closed,
    }
