"""Drawdown is an input to RSI (Recursive Self-Improvement).

RSI decides whether the drawdown looks like parameter aging, factor
failure, or a stop, then files a proposal. A person still has to grant
it. This module does not trip a kill switch and does not run the stage.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

STOP_DRAWDOWN = 0.45

VERDICT_ZH = {
    "stop": "该停",
    "factor_failure": "因子失效",
    "parameter_aging": "参数老化",
    "observe": "继续观察",
}


def judge_drawdown(
    *,
    drawdown: float,
    limit: float,
    sharpe: float | None = None,
    excess_sharpe: float | None = None,
    win_rate: float | None = None,
) -> dict[str, Any]:
    level = max(0.0, float(drawdown))
    cap = max(0.0, float(limit))
    broken = _edge_broken(sharpe, excess_sharpe, win_rate)
    if level >= STOP_DRAWDOWN or (cap > 0 and level >= cap * 2 and broken):
        verdict = "stop"
    elif cap > 0 and level >= cap and broken:
        verdict = "factor_failure"
    elif cap > 0 and level >= cap * 0.75:
        verdict = "parameter_aging"
    else:
        verdict = "observe"
    return {
        "verdict": verdict,
        "label": VERDICT_ZH[verdict],
        "drawdown": level,
        "limit": cap,
        "hard_stop": False,
        "rsi": "Recursive Self-Improvement",
    }


def hypothesis_for(judgment: dict[str, Any], strategy_id: str) -> str:
    name = strategy_id or "该策略"
    verdict = str(judgment.get("verdict") or "observe")
    if verdict == "parameter_aging":
        return (
            f"{name} 的回撤更像参数老化。建议在同一份冻结快照上重估参数。"
            "先进入报备，等人准许后再跑。"
        )
    if verdict == "factor_failure":
        return (
            f"{name} 的回撤更像因子失效。建议换一条仍在目录里的规则，对照 RS Index(14)。"
            "先进入报备，等人准许后再跑。"
        )
    if verdict == "stop":
        return f"{name} 的回撤已到该停。本轮只报备，等人准许之前不继续跑。"
    return f"{name} 的回撤还在观察区。若要再跑一轮，先进入报备，等人准许。"


def file_rsi_proposal(
    db: Any,
    *,
    sleeve_id: str,
    verdict: str,
    drawdown: float,
    hypothesis: str,
    report_id: str | None = None,
    market_state: str | None = None,
    strategy_id: str | None = None,
) -> dict[str, Any]:
    """Insert a proposed stage. Does not grant it and does not open live."""

    stage_id = "sis_" + uuid4().hex[:12]
    inventory = {
        "kind": "rsi_drawdown" if report_id is None else "report_hypothesis",
        "report_id": report_id,
        "strategy_id": strategy_id,
        "verdict": verdict,
        "label": VERDICT_ZH.get(verdict, verdict),
        "drawdown": drawdown,
        "hypothesis": hypothesis,
        "market_state": market_state,
        "requires_human": True,
        "hard_stop": False,
        "auto_grant": False,
    }
    row = db.add_self_improve_stage(
        stage_id,
        mode="thrifty",
        goal="递归自我改进：下一轮假设进入报备，须人准许后才跑。",
        sleeves=[sleeve_id],
        inventory=inventory,
        resources={
            "origin": "rsi_drawdown" if report_id is None else "report",
            "live_opened_by_loop": False,
            "auto_grant": False,
        },
        requested_scopes=["research", "backtest", "briefing"],
    )
    return row


def _edge_broken(
    sharpe: float | None,
    excess_sharpe: float | None,
    win_rate: float | None,
) -> bool:
    if sharpe is not None and float(sharpe) < 0:
        return True
    if excess_sharpe is not None and float(excess_sharpe) < -0.15:
        return True
    if win_rate is not None and float(win_rate) < 0.35:
        return True
    return False
