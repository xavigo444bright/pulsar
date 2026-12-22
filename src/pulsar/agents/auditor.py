"""上下文隔离的独立审计验证官（M8a）。

硬性隔离原则：
- audit_experiment 函数签名严禁接收任何 hypothesis / rationale / novelty_note 等研究员自由文本；
- 只审客观 AST 静态元数据、统计验证指标、组合经理相关性报告与诚实清单，输出不可篡改的 AuditVerdict。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pulsar.research.validation import classify_critique

BRANCH_PROMOTE_GATE = "promote_gate"
BRANCH_SMOOTH_OR_SLOW = "smooth_or_slow"
BRANCH_ORTHOGONALIZE = "orthogonalize"
BRANCH_REGIME_FILTER = "regime_filter"
BRANCH_SIMPLIFY_EXPR = "simplify_expr"
BRANCH_RESAMPLE_OR_TUNE = "resample_or_tune"
BRANCH_ABANDON = "abandon_hypothesis"

_BRANCH_BY_CRITIQUE: dict[str, str] = {
    "passed": BRANCH_PROMOTE_GATE,
    "cost_killed": BRANCH_SMOOTH_OR_SLOW,
    "turnover_too_high": BRANCH_SMOOTH_OR_SLOW,
    "high_corr": BRANCH_ORTHOGONALIZE,
    "regime_narrow": BRANCH_REGIME_FILTER,
    "overfit_dsr": BRANCH_SIMPLIFY_EXPR,
    "too_complex": BRANCH_SIMPLIFY_EXPR,
    "did_not_beat_incumbent": BRANCH_RESAMPLE_OR_TUNE,
    "holdout_failed": BRANCH_RESAMPLE_OR_TUNE,
    "walk_forward_majority_failed": BRANCH_RESAMPLE_OR_TUNE,
    "drawdown_too_high": BRANCH_RESAMPLE_OR_TUNE,
    "no_ic": BRANCH_ABANDON,
    "insufficient_bars": BRANCH_ABANDON,
    "honesty_audit_failed": BRANCH_ABANDON,
}


@dataclass(frozen=True)
class AuditVerdict:
    passed: bool
    critique_code: str
    critique_zh: str
    recommended_branch: str
    metrics_snapshot: dict[str, Any]
    ast_hash: str


def audit_experiment(
    *,
    canonical_expr: str,
    ast_meta: dict[str, Any],
    eval_metrics: dict[str, Any],
    corr_report: dict[str, Any] | None = None,
    honesty: dict[str, Any] | None = None,
    strict_dsr: bool = True,
    dsr_min: float = 0.95,
) -> AuditVerdict:
    """只依据客观统计指标与诚实清单裁决实验，不读取任何提案假设文本。"""
    meta = dict(ast_meta or {})
    m = dict(eval_metrics or {})
    val = dict(m.get("validation") or {}) if isinstance(m.get("validation"), dict) else {}

    ast_hash = str(meta.get("ast_hash") or m.get("ast_hash") or "")
    bars = int(m.get("bar_count") or m.get("bars") or 0)
    dsr = float(m.get("dsr") if m.get("dsr") is not None else val.get("dsr", 0.0))
    rank_ic_oos = float(
        m.get("rank_ic_oos") if m.get("rank_ic_oos") is not None else val.get("rank_ic_oos", 0.0)
    )
    oos_bars = int(val.get("oos_bars") or m.get("oos_bars") or 0)
    stress_passed = bool(
        m.get("stress_passed") if m.get("stress_passed") is not None else val.get("stress_passed", False)
    )
    regime_narrow = bool(
        m.get("regime_narrow") if m.get("regime_narrow") is not None else val.get("regime_narrow", False)
    )
    turnover = float(m.get("turnover") or 0.0)
    max_drawdown = float(m.get("max_drawdown") or 0.0)
    excess_sharpe = float(m.get("excess_sharpe") or 0.0)
    test_sharpe = float(m.get("test_sharpe") or 0.0)
    bench_test = float(
        m.get("benchmark_test_sharpe")
        if m.get("benchmark_test_sharpe") is not None
        else (m.get("baseline_test_sharpe") or 0.0)
    )
    holdout_beat = test_sharpe > bench_test

    snapshot = {
        "canonical_expr": canonical_expr,
        "ast_hash": ast_hash,
        "complexity": int(meta.get("complexity") or m.get("complexity") or 1),
        "bars": bars,
        "sharpe": float(m.get("sharpe") or 0.0),
        "excess_sharpe": excess_sharpe,
        "dsr": dsr,
        "rank_ic_oos": rank_ic_oos,
        "stress_passed": stress_passed,
        "regime_narrow": regime_narrow,
        "turnover": turnover,
        "max_drawdown": max_drawdown,
        "max_abs_corr": float((corr_report or {}).get("max_abs_corr") or 0.0),
    }

    # 优先级 1：诚实清单硬性一票否决
    if honesty is not None and not honesty.get("ok"):
        gaps = [str(g) for g in (honesty.get("gaps") or []) if g]
        zh = f"诚实审计未通过：{'；'.join(gaps)}" if gaps else "诚实审计未通过，不得作为有效研究结果。"
        return AuditVerdict(
            passed=False,
            critique_code="honesty_audit_failed",
            critique_zh=zh,
            recommended_branch=BRANCH_ABANDON,
            metrics_snapshot=snapshot,
            ast_hash=ast_hash,
        )

    # 优先级 2：组合经理相关性冗余硬拦截（|r| > 0.70）
    if corr_report is not None and corr_report.get("high_corr"):
        peer = str(corr_report.get("most_correlated_id") or "已有策略")
        corr_v = float(corr_report.get("max_abs_corr") or 0.0)
        return AuditVerdict(
            passed=False,
            critique_code="high_corr",
            critique_zh=f"与同线在跑策略 {peer} 相关度达 {corr_v:.2f}，属冗余信号，建议正交化或换源。",
            recommended_branch=BRANCH_ORTHOGONALIZE,
            metrics_snapshot=snapshot,
            ast_hash=ast_hash,
        )

    # 优先级 3：独立重算客观统计门控，不轻信上游 passed 布尔值
    complexity = int(meta.get("complexity") or m.get("complexity") or 1)
    folds = int(m.get("folds") or 0)
    fold_wins = int(m.get("fold_wins") or 0)
    min_bars = 60 if str(m.get("eval_mode") or "") == "cross_sectional" else 200
    reasons: list[str] = []
    if bars < min_bars:
        reasons.append("insufficient_bars")
    if excess_sharpe <= 0.0:
        reasons.append("did_not_beat_incumbent")
    if not holdout_beat:
        reasons.append("holdout_did_not_beat_incumbent")
    if folds > 0 and fold_wins * 2 < folds:
        reasons.append("walk_forward_majority_failed")
    if turnover > 0.6:
        reasons.append("turnover_too_high")
    if max_drawdown > 0.45:
        reasons.append("drawdown_too_high")
    if complexity > 6:
        reasons.append("too_complex")
    if strict_dsr:
        if dsr < float(dsr_min):
            reasons.append("overfit_dsr")
        if not stress_passed:
            reasons.append("cost_killed")
        if rank_ic_oos <= 0.0:
            reasons.append("no_ic")
        if regime_narrow:
            reasons.append("regime_narrow")

    passed = len(reasons) == 0
    crit = classify_critique(
        passed=passed,
        reasons=reasons,
        bars=bars,
        min_bars=min_bars,
        dsr=dsr,
        dsr_min=dsr_min,
        rank_ic_oos=rank_ic_oos,
        oos_bars=oos_bars,
        stress_passed=stress_passed,
        regime_narrow=regime_narrow,
        turnover=turnover,
        max_drawdown=max_drawdown,
        excess_sharpe=excess_sharpe,
        holdout_beat=holdout_beat,
        strict_dsr=strict_dsr,
    )
    code = crit["critique_code"]
    critique_zh = crit["critique_zh"]
    if not passed:
        if (
            "walk_forward_majority_failed" in reasons
            and code == "holdout_failed"
            and holdout_beat
        ):
            code = "walk_forward_majority_failed"
            critique_zh = f"滚动切片仅赢下 {fold_wins}/{folds} 折（未过半），跨时段稳定性不足，建议调整节奏或重新采样。"
        elif (
            "too_complex" in reasons
            and code == "did_not_beat_incumbent"
            and excess_sharpe > 0.0
        ):
            code = "too_complex"
            critique_zh = f"表达式复杂度为 {complexity}（上限 6），过拟合风险偏高，建议精简公式结构。"
    branch = _BRANCH_BY_CRITIQUE.get(code, BRANCH_ABANDON)
    return AuditVerdict(
        passed=passed,
        critique_code=code,
        critique_zh=critique_zh,
        recommended_branch=branch,
        metrics_snapshot=snapshot,
        ast_hash=ast_hash,
    )
