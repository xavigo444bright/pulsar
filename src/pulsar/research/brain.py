"""Mining brain: thesis → evidence chain → narrative. Does not place orders or invent factors."""

from __future__ import annotations

from typing import Any

from pulsar.asteroids import asteroid_id, seed_hypothesis
from pulsar.promotion.machine import PromotionRecord
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.markets.tapes import TAPE_ZH
from pulsar.sleeves import SLEEVE_BY_ID

NEXT_ZH = {
    "keep": "继续观察这颗小行星",
    "revise": "改假设再验，不扩因子族",
    "retire": "退役这颗小行星",
}


def coerce_next_action(picked: str, rec: PromotionRecord) -> str:
    spec = rec.factor
    if spec.kind == "noise":
        return "retire"
    if spec.id == BASELINE_ID or rec.reason in {"baseline_reference", "champion_reference"}:
        return "keep"
    if rec.state == "paper" and picked == "retire":
        return "keep"
    if rec.state == "rejected" and picked == "keep":
        return "revise"
    if picked in NEXT_ZH:
        return picked
    if rec.state == "paper":
        return "keep"
    if rec.state == "candidate":
        return "keep"
    return "revise"


def evidence_chain(rec: PromotionRecord) -> list[dict[str, Any]]:
    metrics = rec.report.metrics if rec.report else {}
    chain: list[dict[str, Any]] = [
        {"kind": "tape", "value": metrics.get("tape") or "synthetic"},
        {"kind": "bars", "value": metrics.get("bar_count")},
        {
            "kind": "vs_rsi14",
            "excess_sharpe": metrics.get("excess_sharpe"),
            "passed": bool(rec.report.passed) if rec.report else False,
        },
        {
            "kind": "folds",
            "fold_wins": metrics.get("fold_wins"),
            "folds": metrics.get("folds"),
            "fold_sharpes": metrics.get("fold_sharpes"),
        },
        {"kind": "turnover", "value": metrics.get("turnover")},
        {"kind": "disposition", "state": rec.state, "reason": rec.reason},
    ]
    return chain


def narrative(rec: PromotionRecord, thesis: str, next_action: str) -> str:
    spec = rec.factor
    sleeve = SLEEVE_BY_ID.get(rec.sleeve_id)
    label = sleeve.label_zh if sleeve else rec.sleeve_id
    metrics = rec.report.metrics if rec.report else {}
    tape = TAPE_ZH.get(str(metrics.get("tape") or "synthetic"), str(metrics.get("tape") or "合成"))
    next_line = NEXT_ZH.get(next_action, next_action)
    if spec.kind == "noise":
        return f"噪声对照，不是策略。挖掘大脑要求永远拒绝。盘口 {tape}。"
    if spec.id == BASELINE_ID:
        return (
            f"这是 RSI(14) 标尺，不是发现。本轮在 {label}、盘口 {tape}。"
            f"其他小行星必须赢过它。下一步：{next_line}。"
        )
    excess = metrics.get("excess_sharpe")
    excess_txt = f"{float(excess):.3f}" if isinstance(excess, (int, float)) else "—"
    folds = metrics.get("folds")
    wins = metrics.get("fold_wins")
    fold_txt = f"{wins}/{folds} 折打赢基线" if wins is not None and folds else "折分未齐"
    claim = thesis.strip() or seed_hypothesis(spec)
    if rec.state == "paper" or (rec.report and rec.report.passed and spec.id != BASELINE_ID):
        return (
            f"假设：{claim}\n"
            f"证据：{label} · {tape}。相对 RSI(14) 超额 Sharpe {excess_txt}，{fold_txt}。"
            f"门控过，记为模拟实盘。\n"
            f"下一步：{next_line}。"
        )
    reasons = rec.reason or "gates_failed"
    return (
        f"假设：{claim}\n"
        f"证据：没赢过现在最好的（{reasons}）。相对 RSI(14) 超额 Sharpe {excess_txt}，{fold_txt}。"
        f"盘口 {tape}。\n"
        f"下一步：{next_line}。不扩因子族。"
    )


def journal_for(
    rec: PromotionRecord,
    thesis: str,
    next_action: str,
    claim_holds: float | None = None,
) -> dict[str, Any]:
    metrics = rec.report.metrics if rec.report else {}
    return {
        "asteroid_id": asteroid_id(rec.factor.id, rec.sleeve_id),
        "thesis": thesis.strip() or seed_hypothesis(rec.factor),
        "next_action": next_action,
        "claim_holds": claim_holds,
        "narrative": narrative(rec, thesis, next_action),
        "chain": evidence_chain(rec),
        "run_id": metrics.get("run_id"),
        "tape": metrics.get("tape"),
        "excess_sharpe": metrics.get("excess_sharpe"),
    }
