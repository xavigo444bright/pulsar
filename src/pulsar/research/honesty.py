"""Code-owned honesty checklist. Gaps stay gaps. Does not invent bars."""

from __future__ import annotations

from typing import Any

from pulsar.backtest.engine import sleeve_allows_short
from pulsar.markets.tapes import RESEARCH_TAPES, STORED_TAPES, is_research_tape
from pulsar.sleeves import SLEEVE_BY_ID, symbol_fits_sleeve

REAL_TAPES = RESEARCH_TAPES


def audit_metrics(
    metrics: dict[str, Any] | None,
    *,
    sleeve_id: str | None = None,
    symbol: str | None = None,
    sentiment_used: bool | None = None,
) -> dict[str, Any]:
    data = metrics if isinstance(metrics, dict) else {}
    clock = data.get("execution_clock") if isinstance(data.get("execution_clock"), dict) else {}
    tape = str(data.get("tape") or "")
    checks = [
        _check(
            "fees",
            "费用拖累",
            data.get("cost_drag") is not None and "total_return_gross" in data,
            "回测要同时给出毛收益、净收益和费用拖累。",
        ),
        _check(
            "next_bar",
            "回测成交钟",
            clock.get("backtest") == "next_bar_close",
            "回测成交必须是信号后下一根收盘，避免未来函数。",
        ),
        _check(
            "look_ahead",
            "无未来函数",
            data.get("look_ahead") is False,
            "look_ahead 必须为 false。",
        ),
        _check(
            "warmup",
            "折初预热",
            int(data.get("purge_bars") or 0) > 0,
            "走步要剔除折初预热。",
        ),
        _check(
            "embargo",
            "折间隔离",
            int(data.get("embargo_bars") or 0) >= 1,
            "折间至少隔离 1 根。",
        ),
        _check(
            "tape",
            "盘口来源",
            bool(tape),
            "要标明盘口来源。合成盘口不能当成真 K 线。",
        ),
        _check(
            "sentiment",
            "舆情不晋升",
            sentiment_used is not True and data.get("sentiment_used") is not True,
            "舆情只进笔记，不能当晋升证据。",
        ),
    ]
    sid = sleeve_id or str(data.get("sleeve_id") or "")
    sym = symbol or str(data.get("symbol") or "")
    if sid and sid in SLEEVE_BY_ID and sym:
        checks.append(
            _check(
                "sleeve",
                "资产线不混",
                symbol_fits_sleeve(sid, sym),
                f"{sym} 不属于 {sid}，不能和本线主标的放进同一轮。",
            )
        )
    if sid and sid in SLEEVE_BY_ID and "allow_short" in data:
        checks.append(
            _check(
                "short_parity",
                "做空口径一致",
                bool(data.get("allow_short")) == sleeve_allows_short(sid),
                "现货与美股回测不得做空，须与第二沙箱一致。",
            )
        )
    failed = [row for row in checks if not row["ok"]]
    gaps = [row["gap"] for row in failed]
    if tape in STORED_TAPES:
        gaps.append(f"{sid or '本线'} 用的是本地已存真K线，不是此刻通道。没有编K线。")
    elif tape and not is_research_tape(tape):
        gaps.append(f"{sid or '本线'} 走 {tape}，不是真 K 线。")
    return {
        "ok": not failed,
        "checks": checks,
        "gaps": gaps,
        "tape": tape or None,
        "synthetic": bool(tape) and not is_research_tape(tape),
        "stored": tape in STORED_TAPES,
    }


def audit_season(detail: dict[str, Any] | None) -> dict[str, Any]:
    data = detail if isinstance(detail, dict) else {}
    gaps = []
    for note in data.get("source_gaps") or []:
        if note:
            gaps.append(str(note))
    tape_gaps = data.get("data_gaps") or []
    if isinstance(tape_gaps, list):
        for row in tape_gaps:
            if not isinstance(row, dict):
                continue
            note = str(row.get("note") or "")
            if note:
                gaps.append(note)
            elif str(row.get("tape") or "") in STORED_TAPES:
                gaps.append(f"{row.get('sleeve_id') or '本线'} 用的是本地已存真K线，不是此刻通道。")
            elif str(row.get("tape") or "") and str(row.get("tape")) not in RESEARCH_TAPES:
                gaps.append(f"{row.get('sleeve_id') or '本线'} 走合成盘口，本季不把对照结果当实盘证据。")
    sentiment = data.get("sentiment_used")
    checks = [
        _check("season", "赛季由代码排程", True, ""),
        _check(
            "sentiment",
            "舆情不晋升",
            sentiment is not True,
            "舆情不能写成赛季对照证据。",
        ),
    ]
    return {"ok": not gaps, "checks": checks, "gaps": gaps}


def _check(id_: str, label: str, ok: bool, gap: str) -> dict[str, Any]:
    return {"id": id_, "label": label, "ok": bool(ok), "gap": "" if ok else gap}
