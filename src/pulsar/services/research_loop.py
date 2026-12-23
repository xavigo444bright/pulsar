"""六态强制科研自进化状态机（M8b）：
HYPOTHESIZE -> IMPLEMENT -> EVALUATE -> CRITIQUE -> BRANCH -> PROMOTE_GATE

严守边界：
- 底层复用 Phase 1 DurableRun 步骤级断点续跑，断网可从任意一代恢复且已完成代 0 重复计算；
- 独立审计官上下文隔离，绝不向 auditor 传入假设/说辞文本；
- 全程离线零钥匙可跑通；通过实验仅产出待人审提案（status="proposed"），绝不自动进第二沙箱、绝不下单、绝不开主网。
"""

from __future__ import annotations

import math
import re
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from pulsar.agents.auditor import (
    BRANCH_ABANDON,
    BRANCH_ORTHOGONALIZE,
    BRANCH_PROMOTE_GATE,
    BRANCH_REGIME_FILTER,
    BRANCH_RESAMPLE_OR_TUNE,
    BRANCH_SIMPLIFY_EXPR,
    BRANCH_SMOOTH_OR_SLOW,
    audit_experiment,
)
from pulsar.agents.preferences import UserResearchProfile, extract_user_research_profile
from pulsar.backtest.cross_sectional import MarketPanel
from pulsar.backtest.engine import periods_for_sleeve
from pulsar.portfolio.manager import (
    check_correlation_budget,
    evaluate_marginal_contribution,
    volatility_target_weights,
)
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.research.hybrid_memory import clamp_as_of
from pulsar.runtime_runs import DurableRun, RunInterrupted
from pulsar.services.dsl_explore import (
    explore_alpha_dsl,
    explore_cross_sectional_dsl,
    load_sleeve_panel,
    propose_dsl_freeze,
)
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe

DEFAULT_HYPOTHESES_CS: dict[str, list[dict[str, str]]] = {
    "us_equity": [
        {
            "rationale": "中期价格动量叠加低波动筛选，捕捉盈利趋势延续并回避高波噪声股。",
            "holding_horizon": "5d",
            "failure_condition": "市场发生剧烈风格反转或动量崩溃时失效。",
            "expr": "cs_rank(ts_pct_change(close, 20) / (ts_std(returns, 20) + 1e-6))",
        },
        {
            "rationale": "相对大盘超额强弱结合线性衰减平滑，跟踪持续领跑标的并压低换手。",
            "holding_horizon": "5d",
            "failure_condition": "窄幅震荡市缺乏行业分化时超额收敛。",
            "expr": "cs_rank(decay_linear(ts_pct_change(close, 15), 10))",
        },
        {
            "rationale": "放量突破与价量正相关性筛选资金持续流入标的。",
            "holding_horizon": "5d",
            "failure_condition": "情绪见顶放量滞涨时易出现反转回撤。",
            "expr": "cs_rank(ts_pct_change(close, 10)) + 0.5 * cs_rank(ts_corr(close, volume, 15))",
        },
        {
            "rationale": "短期超跌回归结合中期趋势过滤，在多头结构中低吸回踩标的。",
            "holding_horizon": "5d",
            "failure_condition": "单边熊市持续下跌时接飞刀失效。",
            "expr": "cs_rank(ts_ema(close, 10) / ts_mean(close, 30) - 1.0)",
        },
    ],
    "crypto_spot": [
        {
            "rationale": "多币种中期风险调整动量排序，在纯多头现货中聚焦领涨主流币。",
            "holding_horizon": "24h",
            "failure_condition": "全市场系统性暴跌或插针反转时收益回撤。",
            "expr": "cs_rank(ts_pct_change(close, 24) / (ts_std(returns, 24) + 1e-6))",
        },
        {
            "rationale": "结合小时线线性衰减动量，过滤高频毛刺并降低现货手续费拖累。",
            "holding_horizon": "24h",
            "failure_condition": "无趋势横盘震荡期间反复磨损。",
            "expr": "cs_rank(decay_linear(ts_pct_change(close, 12), 12))",
        },
        {
            "rationale": "量价同步扩张捕捉资金轮动主线币种。",
            "holding_horizon": "24h",
            "failure_condition": "虚假放量拉高出货时信号反转。",
            "expr": "cs_rank(ts_pct_change(close, 16)) + 0.3 * cs_rank(ts_zscore(volume, 24))",
        },
    ],
    "us_future": [
        {
            "rationale": "期货跨品种中期动量多空排序，顺应宏观与期限结构趋势。",
            "holding_horizon": "5d",
            "failure_condition": "宏观事件引发跨资产突发反转时受损。",
            "expr": "cs_rank(ts_pct_change(close, 20) / (atr(14) + 1e-6))",
        },
    ],
}

DEFAULT_HYPOTHESES_SINGLE: dict[str, list[dict[str, str]]] = {
    "crypto_spot": [
        {
            "rationale": "风险调整后的短中期动量平滑信号，顺应加密趋势并控制换手。",
            "holding_horizon": "24h",
            "failure_condition": "剧烈震荡洗盘阶段反复止损。",
            "expr": "decay_linear(ts_delta(close, 12) / (atr(14) + 1e-6), 8)",
        },
        {
            "rationale": "快慢指数均线差值标准化，捕捉趋势切换。",
            "holding_horizon": "24h",
            "failure_condition": "无方向窄幅横盘期间持续磨损。",
            "expr": "ts_zscore(ts_ema(close, 12) - ts_ema(close, 36), 24)",
        },
    ],
    "us_equity": [
        {
            "rationale": "指数均线趋势与波动率归一结合，在美股日线纯多头中跟随主升段。",
            "holding_horizon": "5d",
            "failure_condition": "快速筑顶反转期滞后回撤。",
            "expr": "decay_linear((ts_ema(close, 10) - ts_ema(close, 30)) / (atr(14) + 1e-6), 5)",
        },
    ],
    "us_future": [
        {
            "rationale": "双边趋势延续动量，利用期货可多空特性顺势跟踪主波段。",
            "holding_horizon": "5d",
            "failure_condition": "高频双向锯齿震荡期失效。",
            "expr": "decay_linear(ts_pct_change(close, 5), 5)",
        },
    ],
}


def validate_hypothesis_schema(item: Mapping[str, Any] | None) -> tuple[bool, str]:
    """状态 1 强 Schema 校验：必须具经济直觉、持仓周期、失效条件与合法表达式。"""
    if not isinstance(item, Mapping):
        return False, "invalid_hypothesis_schema: 假设必须为字典结构"
    rationale = " ".join(str(item.get("rationale") or "").split())
    horizon = " ".join(str(item.get("holding_horizon") or "").split())
    failure_cond = " ".join(str(item.get("failure_condition") or "").split())
    expr = str(item.get("expr") or "").strip()
    if len(rationale) < 6:
        return False, "invalid_hypothesis_schema: 缺少经济机制说明（rationale 至少 6 字）"
    if not horizon:
        return False, "invalid_hypothesis_schema: 缺少持仓周期（holding_horizon）"
    if len(failure_cond) < 4:
        return False, "invalid_hypothesis_schema: 缺少明确失效条件（failure_condition）"
    if not expr:
        return False, "invalid_hypothesis_schema: 缺少 Alpha DSL 表达式（expr）"
    try:
        compile_alpha_dsl(expr)
    except AlphaDslError as exc:
        return False, f"invalid_hypothesis_expr: {exc.code} ({exc.message})"
    return True, ""


def _deterministic_mutate(
    expr: str,
    branch: str,
    *,
    eval_mode: str,
    available_features: set[str],
    rebalance_every: int,
    hold_q: float,
    top_q: float,
) -> tuple[str, dict[str, Any]]:
    """按独立审计官推荐分支执行确定性定向变异，保证产出始终通过 AST 编译。"""
    is_cs = eval_mode == "cross_sectional"
    params_patch: dict[str, Any] = {
        "rebalance_every": rebalance_every,
        "hold_q": hold_q,
        "top_q": top_q,
    }
    candidates: list[str] = []

    if branch == BRANCH_SMOOTH_OR_SLOW:
        params_patch["rebalance_every"] = min(48 if is_cs else 20, max(rebalance_every * 2, rebalance_every + 3))
        params_patch["hold_q"] = min(0.60, max(hold_q, top_q + 0.15) + 0.10)
        if is_cs:
            candidates = [
                f"cs_rank(decay_linear({expr}, 10))",
                f"decay_linear({expr}, 10)",
                "cs_rank(decay_linear(ts_pct_change(close, 20), 10))",
            ]
        else:
            candidates = [
                f"decay_linear({expr}, 10)",
                f"ts_ema({expr}, 10)",
                "decay_linear(ts_pct_change(close, 10), 10)",
            ]
    elif branch == BRANCH_REGIME_FILTER:
        if "market_breadth" in available_features:
            candidates = [
                f"where(market_breadth > 0.45, {expr}, 0.0)",
                "where(market_breadth > 0.45, cs_rank(ts_pct_change(close, 15)), 0.0)"
                if is_cs
                else "where(market_breadth > 0.45, ts_pct_change(close, 10), 0.0)",
            ]
        else:
            candidates = [
                f"where(ts_mean(close, 20) > ts_mean(close, 60), {expr}, 0.0)",
                "where(ts_mean(close, 20) > ts_mean(close, 60), ts_pct_change(close, 10), 0.0)",
            ]
    elif branch == BRANCH_ORTHOGONALIZE:
        if "rel_strength" in available_features:
            orth = "cs_zscore(rel_strength)" if is_cs else "ts_zscore(rel_strength, 20)"
            candidates = [f"({expr}) - 0.5 * {orth}", orth]
        elif "funding_rate" in available_features:
            orth = "cs_zscore(-funding_rate)" if is_cs else "ts_zscore(-funding_rate, 20)"
            candidates = [f"({expr}) + 0.5 * {orth}", orth]
        else:
            base_m = "cs_zscore(ts_pct_change(close, 20))" if is_cs else "ts_zscore(ts_pct_change(close, 20), 20)"
            candidates = [
                f"({expr}) - 0.5 * {base_m}",
                "cs_rank(ts_std(returns, 20) * -1.0)" if is_cs else "ts_zscore(-ts_std(returns, 20), 20)",
            ]
    elif branch == BRANCH_SIMPLIFY_EXPR:
        candidates = [
            "cs_rank(ts_pct_change(close, 20))" if is_cs else "ts_pct_change(close, 10)",
            "cs_rank(ts_delta(close, 10) / (atr(14) + 1e-6))" if is_cs else "ts_delta(close, 10) / (atr(14) + 1e-6)",
        ]
    else:  # BRANCH_RESAMPLE_OR_TUNE
        params_patch["rebalance_every"] = max(2, rebalance_every + 2)
        candidates = [
            f"ts_ema({expr}, 8)",
            "cs_rank(ts_pct_change(close, 15))" if is_cs else "ts_ema(ts_pct_change(close, 8), 6)",
        ]

    for cand in candidates:
        try:
            compiled = compile_alpha_dsl(cand)
            if not is_cs and compiled.uses_cross_section:
                continue
            return compiled.canonical_expr, params_patch
        except AlphaDslError:
            continue
    fallback = "cs_rank(ts_pct_change(close, 20))" if is_cs else "ts_pct_change(close, 10)"
    return fallback, params_patch


def _extract_returns_from_result(eval_res: Mapping[str, Any]) -> list[float]:
    raw_rets = eval_res.get("returns")
    if isinstance(raw_rets, list) and len(raw_rets) >= 5:
        return [float(x) for x in raw_rets if math.isfinite(float(x))]
    metrics = eval_res.get("metrics") if isinstance(eval_res.get("metrics"), Mapping) else {}
    tail = metrics.get("returns_tail")
    if isinstance(tail, list) and len(tail) >= 5:
        return [float(x) for x in tail if math.isfinite(float(x))]
    eq = metrics.get("equity_curve")
    if isinstance(eq, list) and len(eq) >= 6:
        arr = np.asarray(eq, dtype=float)
        prev = arr[:-1]
        valid = np.isfinite(prev) & np.isfinite(arr[1:]) & (prev > 0.0)
        safe = np.where(valid, prev, 1.0)
        rets = np.where(valid, (arr[1:] - prev) / safe, 0.0)
        return [float(x) for x in rets]
    return []


def _collect_active_returns(
    runtime: Any,
    sleeve_id: str,
    *,
    exclude_run_id: str | None = None,
) -> dict[str, list[float]]:
    """收集同资产线已过审实验与当前模拟盘因子的收益序列用于 PM 相关性与定仓测算。"""
    active: dict[str, list[float]] = {}
    excluded_ids: set[str] = set()
    try:
        all_lineage = runtime.db.list_experiment_lineage(sleeve_id=sleeve_id, limit=200)
        for row in all_lineage:
            eid = str(row.get("experiment_id") or "")
            row_rid = str(row.get("run_id") or "")
            if exclude_run_id and row_rid == exclude_run_id:
                excluded_ids.add(eid)
                continue
            if not row.get("passed"):
                excluded_ids.add(eid)
        for row in all_lineage:
            eid = str(row.get("experiment_id") or "")
            if not eid or eid in excluded_ids or not row.get("passed"):
                continue
            m = row.get("metrics") or {}
            rets = _extract_returns_from_result({"metrics": m})
            if len(rets) >= 10:
                active[eid] = rets
                if len(active) >= 12:
                    break
    except Exception:  # noqa: BLE001
        pass
    if not active:
        try:
            for row in runtime.db.list_experiment_cache(sleeve_id=sleeve_id, passed_only=True, limit=12):
                eid = str(row.get("experiment_id") or "")
                if not eid or eid in excluded_ids:
                    continue
                m = row.get("metrics") or {}
                rets = _extract_returns_from_result({"metrics": m})
                if len(rets) >= 10:
                    active[eid] = rets
                    if len(active) >= 8:
                        break
        except Exception:  # noqa: BLE001
            pass
    return active


def portfolio_risk_summary(
    runtime: Any,
    sleeve_id: str,
    *,
    style: str = "conservative",
    returns_by_id: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """只读组合经理体检：输出同资产线在跑/过审策略的 Vol Targeting 定仓与相关性概览。"""
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sid}"}
    tf = quote_timeframe(sid)
    ppy = periods_for_sleeve(sid, tf)
    series_map = dict(returns_by_id) if returns_by_id is not None else _collect_active_returns(runtime, sid)
    alloc = volatility_target_weights(
        series_map,
        sleeve_id=sid,
        periods_per_year=ppy,
        style=style,
    )
    corr_pairs: dict[str, float] = {}
    keys = sorted(series_map.keys())
    for i, left in enumerate(keys):
        for right in keys[i + 1 :]:
            c = check_correlation_budget(series_map[left], {right: series_map[right]})
            corr_pairs[f"{left}|{right}"] = c["max_abs_corr"]
    return {
        "ok": True,
        "sleeve_id": sid,
        "timeframe": tf,
        "periods_per_year": ppy,
        "strategies_n": len(series_map),
        "allocation": alloc,
        "pairwise_corr": corr_pairs,
        "live_enabled": bool(runtime.settings.live_enabled()),
    }


_SHORT_EXPR_WINDOW_RE = re.compile(r"ts_(?:pct_change|delta|zscore)\([^,]+,\s*([1-9])\b")


def _classify_hypothesis(item: Mapping[str, Any]) -> tuple[set[str], bool, bool, bool]:
    """提取候选假设的算子族、是否短反转、是否高频短周期以及是否平滑慢速（仅用于 HYPOTHESIZE 排序过滤）。"""
    rationale = str(item.get("rationale") or "")
    expr = str(item.get("expr") or "")
    horizon = str(item.get("holding_horizon") or "").strip().lower()
    blob = f"{rationale} {expr}".lower()

    families: set[str] = set()
    if any(k in blob for k in ("动量", "momentum", "领涨", "ts_pct_change", "ts_delta", "tsmom")):
        families.add("momentum")
    if any(k in blob for k in ("超跌", "回归", "反转", "reversion", "rsi_expr", "-ts_zscore")):
        families.add("mean_reversion")
    if any(k in blob for k in ("波动", "atr(", "ts_std", "volatility")):
        families.add("volatility")
    if any(k in blob for k in ("放量", "量价", "volume", "成交量", "资金")):
        families.add("volume")
    if "funding_rate" in blob or "资金费率" in blob:
        families.add("funding")
    if any(k in blob for k in ("均线", "趋势", "ts_ema", "ts_mean")):
        families.add("trend")

    has_smooth = ("decay_linear(" in expr) or ("ts_ema(" in expr)
    win_nums = [int(m.group(1)) for m in _SHORT_EXPR_WINDOW_RE.finditer(expr)]
    min_win = min(win_nums) if win_nums else 20

    is_short_reversal = (
        "mean_reversion" in families
        and any(k in blob for k in ("短期", "超跌", "反转", "short", "rsi_expr", "-ts_zscore"))
    )
    is_high_turnover_short = (
        (not has_smooth and min_win <= 6)
        or (horizon in {"1h", "2h", "4h", "1d", "2d"} and (not has_smooth or min_win <= 6))
    )
    return families, is_short_reversal, is_high_turnover_short, has_smooth


def _default_hypotheses(
    sleeve_id: str,
    eval_mode: str,
    *,
    available_features: set[str],
    seen_hashes: set[str],
    profile: UserResearchProfile | None = None,
) -> list[dict[str, str]]:
    pool = list(
        (DEFAULT_HYPOTHESES_CS if eval_mode == "cross_sectional" else DEFAULT_HYPOTHESES_SINGLE).get(
            sleeve_id, []
        )
    )
    # 若库内已有真实衍生品/宽度特征，优先补充对应高信噪比特征假设
    if eval_mode == "cross_sectional":
        if "funding_rate" in available_features:
            pool.insert(
                0,
                {
                    "rationale": "永续资金费率拥挤度反向指标结合动量，回避多头过度拥挤币种。",
                    "holding_horizon": "24h",
                    "failure_condition": "极端单边轧空行情下高费率持续走强。",
                    "expr": "cs_rank(-funding_rate) + 0.5 * cs_rank(ts_pct_change(close, 12))",
                },
            )
        if "rel_strength" in available_features:
            pool.insert(
                0,
                {
                    "rationale": "基于本地数仓相对基准超额强弱排序，聚焦持续强于大盘的领涨标的。",
                    "holding_horizon": "5d",
                    "failure_condition": "大小盘风格突然切换时相对强弱回撤。",
                    "expr": "cs_rank(rel_strength)",
                },
            )

    if profile is not None:
        avoided = set(profile.avoided_families)
        if profile.preferred_horizon == "short" and "high_turnover_short" not in avoided:
            pool.append(
                {
                    "rationale": "短周期价格动量排序，贴合短线偏好捕捉领涨加速标的。",
                    "holding_horizon": "4h" if sleeve_id == "crypto_spot" else "2d",
                    "failure_condition": "高频震荡反转或换手摩擦过大时失效。",
                    "expr": (
                        "cs_rank(ts_pct_change(close, 6))"
                        if eval_mode == "cross_sectional"
                        else "ts_pct_change(close, 6)"
                    ),
                }
            )
        if profile.rebalance_pace_hint == "slow" or profile.preferred_style == "conservative":
            pool.append(
                {
                    "rationale": "低频慢速线性衰减动量，显著压低换手并控制回撤。",
                    "holding_horizon": "48h" if sleeve_id == "crypto_spot" else "10d",
                    "failure_condition": "市场风格急转导致慢速趋势滞后时回撤。",
                    "expr": (
                        "cs_rank(decay_linear(ts_pct_change(close, 20), 15))"
                        if eval_mode == "cross_sectional"
                        else "decay_linear(ts_pct_change(close, 20), 12)"
                    ),
                }
            )

    compiled_pool: list[tuple[int, int, dict[str, str]]] = []
    for idx, item in enumerate(pool):
        try:
            compiled = compile_alpha_dsl(item["expr"])
        except AlphaDslError:
            continue
        if compiled.ast_hash in seen_hashes:
            continue
        if profile is None:
            compiled_pool.append((0, idx, dict(item)))
            continue

        families, is_short_rev, is_high_short, has_smooth = _classify_hypothesis(item)
        avoided = set(profile.avoided_families)
        if families & avoided:
            continue
        if is_short_rev and ("short_reversal" in avoided or "mean_reversion" in avoided):
            continue
        if is_high_short and "high_turnover_short" in avoided:
            continue

        score = 0
        preferred = set(profile.preferred_families)
        score += 3 * len(families & preferred)
        if profile.preferred_style == "conservative" or profile.rebalance_pace_hint == "slow":
            if has_smooth:
                score += 3
            if "volatility" in families or "trend" in families:
                score += 2
            if "换手" in str(item.get("rationale") or "") or "低频" in str(item.get("rationale") or "") or "decay_linear(" in item["expr"]:
                score += 2
            if is_short_rev:
                score -= 2
            if is_high_short:
                score -= 3
        elif profile.preferred_style == "aggressive" or profile.preferred_horizon == "short":
            if "momentum" in families:
                score += 2
            if is_high_short:
                score += 3
            elif not has_smooth:
                score += 1
        compiled_pool.append((-score, idx, dict(item)))

    if profile is not None:
        compiled_pool.sort(key=lambda row: (row[0], row[1]))

    return [row[2] for row in compiled_pool]


def run_research_loop(
    runtime: Any,
    *,
    sleeve_id: str,
    eval_mode: str = "auto",
    max_experiments: int = 8,
    max_generations: int = 3,
    max_consecutive_no_ic: int = 4,
    max_seconds: float = 120.0,
    as_of: str | None = None,
    dsr_min: float = 0.95,
    run_id: str | None = None,
    resume: bool = False,
    retry_backoff_base: float = 1.0,
    proposer_fn: Callable[[dict[str, Any]], list[dict[str, Any]]] | None = None,
    mutator_fn: Callable[[dict[str, Any]], tuple[str, dict[str, Any]] | str] | None = None,
    panel: MarketPanel | None = None,
    bars: list[Bar] | None = None,
    active_returns_by_id: Mapping[str, Any] | None = None,
    rebalance_every: int | None = None,
    top_q: float = 0.20,
    hold_q: float = 0.35,
    entry: float = 0.5,
    exit_thr: float = 0.0,
    zscore_window: int = 60,
    on_progress: Callable[[str], None] | None = None,
    use_user_preferences: bool = False,
    style: str | None = None,
) -> dict[str, Any]:
    """执行六态强约束自主科研循环，支持 DurableRun 断点续跑与独立审计官隔离评审。"""
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sid}"}

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)

    profile: UserResearchProfile | None = None
    if use_user_preferences:
        profile = extract_user_research_profile(
            runtime.db,
            memory_index=getattr(runtime, "memory_index", None),
            sleeve_id=sid,
            as_of=eff_as_of,
        )
    if style is not None and str(style).strip():
        eff_style = "aggressive" if str(style).strip().lower() == "aggressive" else "conservative"
    elif profile is not None:
        eff_style = profile.preferred_style
    else:
        eff_style = "conservative"

    # 解析评估模式（优先匹配选项 C：具备 >=2 标的本地数据时走 cross_sectional）
    mode_req = str(eval_mode or "auto").strip().lower()
    active_panel: MarketPanel | None = panel
    if mode_req == "auto":
        if active_panel is not None:
            resolved_mode = "cross_sectional"
        elif bars is not None:
            resolved_mode = "single"
        else:
            loaded_panel, _tape = load_sleeve_panel(runtime, sid, as_of=eff_as_of)
            if loaded_panel is not None and len(loaded_panel.timestamps) >= 60 and len(loaded_panel.symbols) >= 2:
                active_panel = loaded_panel
                resolved_mode = "cross_sectional"
            else:
                resolved_mode = "single"
    elif mode_req in {"single", "cross_sectional"}:
        resolved_mode = mode_req
    else:
        return {"ok": False, "reason": "invalid_eval_mode", "detail": f"不支持的 eval_mode：{eval_mode}"}

    rid = str(run_id or "").strip() or f"rl_{sid}_{uuid.uuid4().hex[:10]}"
    started_mono = time.monotonic()
    durable = DurableRun(
        runtime.db,
        rid,
        kind="research_loop",
        ref_id=sid,
        budget={
            "sleeve_id": sid,
            "eval_mode": resolved_mode,
            "max_experiments": int(max_experiments),
            "max_generations": int(max_generations),
            "max_seconds": float(max_seconds),
        },
        backoff_base=retry_backoff_base,
        on_progress=on_progress,
    )
    durable.start_or_resume()

    cov_rows = runtime.db.feature_coverage(sid)
    available_features = {str(r["feature_name"]) for r in cov_rows if int(r.get("rows_n") or 0) > 0}
    if active_panel is not None:
        for k in active_panel.arrays:
            if k not in {"open", "high", "low", "close", "volume", "vwap", "returns"}:
                available_features.add(k)

    prior_lineage = runtime.db.list_experiment_lineage(sleeve_id=sid, limit=60)
    seen_hashes = {
        str(row.get("ast_hash") or "")
        for row in prior_lineage
        if str(row.get("ast_hash") or "") and str(row.get("run_id") or "") != rid
    }
    active_map = (
        dict(active_returns_by_id)
        if active_returns_by_id is not None
        else _collect_active_returns(runtime, sid, exclude_run_id=rid)
    )

    # 状态 1：HYPOTHESIZE（提案 + Schema 强校验）
    if callable(proposer_fn):
        raw_proposals = list(
            proposer_fn(
                {
                    "sleeve_id": sid,
                    "eval_mode": resolved_mode,
                    "available_features": sorted(available_features),
                    "prior_lineage": prior_lineage[:15],
                    "as_of": eff_as_of,
                }
            )
            or []
        )
    else:
        raw_proposals = _default_hypotheses(
            sid,
            resolved_mode,
            available_features=available_features,
            seen_hashes=seen_hashes,
            profile=profile,
        )

    valid_hypotheses: list[dict[str, Any]] = []
    rejected_hypotheses: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_proposals):
        ok_schema, err_msg = validate_hypothesis_schema(item)
        if not ok_schema:
            rejected_hypotheses.append({"index": idx, "item": dict(item) if isinstance(item, Mapping) else item, "reason": err_msg})
            continue
        hyp_id = str(item.get("hypothesis_id") or "").strip() or f"hyp_{rid[-6:]}_{idx}"
        runtime.db.upsert_research_hypothesis(
            hypothesis_id=hyp_id,
            run_id=rid,
            sleeve_id=sid,
            eval_mode=resolved_mode,
            rationale=" ".join(str(item["rationale"]).split()),
            holding_horizon=" ".join(str(item["holding_horizon"]).split()),
            failure_condition=" ".join(str(item["failure_condition"]).split()),
            novelty_note=str(item.get("novelty_note") or "") or None,
            status="active",
        )
        valid_hypotheses.append({**dict(item), "hypothesis_id": hyp_id})

    experiments_log: list[dict[str, Any]] = []
    passed_candidates: list[dict[str, Any]] = []
    proposals: list[dict[str, Any]] = []
    experiments_run = 0
    consecutive_no_ic = 0
    stop_reason = "completed"
    tf = quote_timeframe(sid)
    ppy = periods_for_sleeve(sid, tf)
    if rebalance_every is not None:
        base_rebal = int(rebalance_every)
    elif profile is not None:
        if tf.startswith("1h"):
            if profile.rebalance_pace_hint == "fast" or profile.preferred_horizon == "short":
                base_rebal = 12
            elif profile.rebalance_pace_hint == "slow" or profile.preferred_horizon == "long":
                base_rebal = 48
            else:
                base_rebal = 24
        else:
            if profile.rebalance_pace_hint == "fast" or profile.preferred_horizon == "short":
                base_rebal = 3
            elif profile.rebalance_pace_hint == "slow" or profile.preferred_horizon == "long":
                base_rebal = 10
            else:
                base_rebal = 5
    else:
        base_rebal = 24 if tf.startswith("1h") else 5

    try:
        for h_idx, hyp in enumerate(valid_hypotheses):
            if experiments_run >= int(max_experiments):
                stop_reason = "budget_experiments_reached"
                break
            if (time.monotonic() - started_mono) >= float(max_seconds):
                stop_reason = "budget_seconds_reached"
                break
            if consecutive_no_ic >= int(max_consecutive_no_ic):
                stop_reason = "consecutive_no_ic_stop"
                break

            hyp_id = hyp["hypothesis_id"]
            cur_expr = str(hyp["expr"]).strip()
            cur_rebal = int(hyp.get("rebalance_every") or base_rebal)
            cur_top_q = float(hyp.get("top_q") if hyp.get("top_q") is not None else top_q)
            cur_hold_q = float(hyp.get("hold_q") if hyp.get("hold_q") is not None else hold_q)
            cur_entry = float(hyp.get("entry") if hyp.get("entry") is not None else entry)
            cur_exit = float(hyp.get("exit") if hyp.get("exit") is not None else exit_thr)
            cur_zw = int(hyp.get("zscore_window") if hyp.get("zscore_window") is not None else zscore_window)
            parent_exp_id: str | None = None
            mutation_kind = "seed"
            hyp_seen_hashes: set[str] = set()

            for gen in range(max(1, int(max_generations))):
                if experiments_run >= int(max_experiments):
                    stop_reason = "budget_experiments_reached"
                    break
                if (time.monotonic() - started_mono) >= float(max_seconds):
                    stop_reason = "budget_seconds_reached"
                    break

                # 状态 2：IMPLEMENT（安全编译 + 最多 2 次自动修正）
                compiled = None
                impl_err: str | None = None
                for _fix_try in range(3):
                    try:
                        cand_compiled = compile_alpha_dsl(cur_expr)
                        if resolved_mode == "single" and cand_compiled.uses_cross_section:
                            raise AlphaDslError("cs_requires_panel", "单标的模式不支持横截面算子 cs_*")
                        compiled = cand_compiled
                        break
                    except AlphaDslError as exc:
                        impl_err = f"{exc.code}: {exc.message}"
                        # 尝试一次确定性降级修正
                        cur_expr, _ = _deterministic_mutate(
                            cur_expr,
                            BRANCH_SIMPLIFY_EXPR,
                            eval_mode=resolved_mode,
                            available_features=available_features,
                            rebalance_every=cur_rebal,
                            hold_q=cur_hold_q,
                            top_q=cur_top_q,
                        )
                if compiled is None:
                    experiments_log.append(
                        {
                            "hypothesis_id": hyp_id,
                            "generation": gen,
                            "mutation_kind": mutation_kind,
                            "ok": False,
                            "critique_code": "implement_failed",
                            "detail": impl_err,
                        }
                    )
                    break

                # 防原地打转/自环：若变异后的 AST 已在本假设链试过（或派生代命中历史已试 AST），立刻干净停枝
                if compiled.ast_hash in hyp_seen_hashes or (gen > 0 and compiled.ast_hash in seen_hashes):
                    break
                hyp_seen_hashes.add(compiled.ast_hash)

                # 状态 3：EVALUATE（DurableRun 步骤级断点续跑 + as_of 硬锁 + experiment_cache）
                step_key = f"h{h_idx}_g{gen}_{compiled.ast_hash[:8]}"
                step_label = f"科研评估 第{h_idx + 1}假设·第{gen}代"
                step_input = {
                    "sleeve_id": sid,
                    "eval_mode": resolved_mode,
                    "ast_hash": compiled.ast_hash,
                    "as_of": eff_as_of,
                    "rebalance_every": cur_rebal,
                    "top_q": cur_top_q,
                    "hold_q": cur_hold_q,
                    "entry": cur_entry,
                    "exit": cur_exit,
                    "zscore_window": cur_zw,
                    "dsr_min": float(dsr_min),
                }

                def _run_eval() -> dict[str, Any]:
                    if resolved_mode == "cross_sectional":
                        return explore_cross_sectional_dsl(
                            runtime,
                            sleeve_id=sid,
                            expr=compiled.canonical_expr,
                            hypothesis=hyp["rationale"],
                            as_of=eff_as_of,
                            rebalance_every=cur_rebal,
                            top_q=cur_top_q,
                            hold_q=cur_hold_q,
                            dsr_min=dsr_min,
                            panel=active_panel,
                        )
                    return explore_alpha_dsl(
                        runtime,
                        sleeve_id=sid,
                        expr=compiled.canonical_expr,
                        hypothesis=hyp["rationale"],
                        entry=cur_entry,
                        exit=cur_exit,
                        zscore_window=cur_zw,
                        as_of=eff_as_of,
                        dsr_min=dsr_min,
                        bars=bars,
                    )

                eval_res = durable.run_step(step_key, step_label, _run_eval, input_data=step_input)
                experiments_run += 1

                if not eval_res.get("ok"):
                    experiments_log.append(
                        {
                            "hypothesis_id": hyp_id,
                            "generation": gen,
                            "mutation_kind": mutation_kind,
                            "ok": False,
                            "critique_code": str(eval_res.get("reason") or "eval_failed"),
                            "detail": str(eval_res.get("detail") or ""),
                        }
                    )
                    break

                exp_id = str(eval_res["experiment_id"])
                if parent_exp_id is not None and exp_id == parent_exp_id:
                    break
                cand_rets = _extract_returns_from_result(eval_res)
                peer_map = {k: v for k, v in active_map.items() if k != exp_id}
                corr_report = check_correlation_budget(cand_rets, peer_map)

                # 状态 4：CRITIQUE（独立审计官：绝不传入假设/说辞文本！）
                verdict = audit_experiment(
                    canonical_expr=compiled.canonical_expr,
                    ast_meta={
                        "ast_hash": compiled.ast_hash,
                        "complexity": compiled.complexity,
                        "warmup_bars": compiled.warmup_bars,
                        "uses_cross_section": compiled.uses_cross_section,
                    },
                    eval_metrics=dict(eval_res.get("metrics") or {}),
                    corr_report=corr_report,
                    honesty=eval_res.get("honesty"),
                    strict_dsr=True,
                    dsr_min=dsr_min,
                )

                runtime.db.add_experiment_lineage(
                    experiment_id=exp_id,
                    parent_experiment_id=parent_exp_id,
                    run_id=rid,
                    hypothesis_id=hyp_id,
                    sleeve_id=sid,
                    eval_mode=resolved_mode,
                    expr_text=cur_expr,
                    canonical_expr=compiled.canonical_expr,
                    ast_hash=compiled.ast_hash,
                    mutation_kind=mutation_kind,
                    generation=gen,
                    metrics=dict(eval_res.get("metrics") or {}),
                    validation=dict(eval_res.get("validation") or {}),
                    critique_code=verdict.critique_code,
                    critique_zh=verdict.critique_zh,
                    max_corr=corr_report["max_abs_corr"],
                    passed=verdict.passed,
                )

                rec = {
                    "experiment_id": exp_id,
                    "parent_experiment_id": parent_exp_id,
                    "hypothesis_id": hyp_id,
                    "generation": gen,
                    "mutation_kind": mutation_kind,
                    "expr": compiled.canonical_expr,
                    "ast_hash": compiled.ast_hash,
                    "passed": verdict.passed,
                    "critique_code": verdict.critique_code,
                    "critique_zh": verdict.critique_zh,
                    "recommended_branch": verdict.recommended_branch,
                    "max_abs_corr": corr_report["max_abs_corr"],
                    "rebalance_every": cur_rebal,
                    "cache_hit": bool(eval_res.get("cache_hit")),
                }
                experiments_log.append(rec)

                if verdict.passed:
                    consecutive_no_ic = 0
                    # 立刻并入同轮在跑参考池，防止后续高相关假设绕过相关性拦截
                    if len(cand_rets) >= 15:
                        active_map[exp_id] = cand_rets
                    passed_candidates.append(
                        {
                            **rec,
                            "returns": cand_rets,
                            "hypothesis": hyp["rationale"],
                            "eval_metrics": dict(eval_res.get("metrics") or {}),
                        }
                    )
                    runtime.db.upsert_research_hypothesis(
                        hypothesis_id=hyp_id,
                        run_id=rid,
                        sleeve_id=sid,
                        eval_mode=resolved_mode,
                        rationale=hyp["rationale"],
                        holding_horizon=hyp["holding_horizon"],
                        failure_condition=hyp["failure_condition"],
                        status="passed",
                    )
                    break

                # 状态 5：BRANCH（按独立审计官推荐分支决定终止或定向变异）
                if verdict.recommended_branch == BRANCH_ABANDON:
                    if verdict.critique_code == "no_ic":
                        consecutive_no_ic += 1
                    runtime.db.upsert_research_hypothesis(
                        hypothesis_id=hyp_id,
                        run_id=rid,
                        sleeve_id=sid,
                        eval_mode=resolved_mode,
                        rationale=hyp["rationale"],
                        holding_horizon=hyp["holding_horizon"],
                        failure_condition=hyp["failure_condition"],
                        status="abandoned",
                    )
                    break

                if gen + 1 >= int(max_generations):
                    break

                # 派生下一代定向变异实验
                parent_exp_id = exp_id
                mutation_kind = verdict.recommended_branch
                if callable(mutator_fn):
                    mut_out = mutator_fn(
                        {
                            "expr": compiled.canonical_expr,
                            "branch": verdict.recommended_branch,
                            "critique_code": verdict.critique_code,
                            "eval_mode": resolved_mode,
                            "available_features": sorted(available_features),
                            "generation": gen + 1,
                            "rebalance_every": cur_rebal,
                            "top_q": cur_top_q,
                            "hold_q": cur_hold_q,
                        }
                    )
                    if isinstance(mut_out, tuple):
                        cur_expr, patch = mut_out
                        if isinstance(patch, Mapping):
                            if "rebalance_every" in patch:
                                cur_rebal = int(patch["rebalance_every"])
                            if "hold_q" in patch:
                                cur_hold_q = float(patch["hold_q"])
                            if "top_q" in patch:
                                cur_top_q = float(patch["top_q"])
                            if "entry" in patch:
                                cur_entry = float(patch["entry"])
                            if "exit" in patch:
                                cur_exit = float(patch["exit"])
                            if "zscore_window" in patch:
                                cur_zw = int(patch["zscore_window"])
                    else:
                        cur_expr = str(mut_out)
                else:
                    cur_expr, patch = _deterministic_mutate(
                        compiled.canonical_expr,
                        verdict.recommended_branch,
                        eval_mode=resolved_mode,
                        available_features=available_features,
                        rebalance_every=cur_rebal,
                        hold_q=cur_hold_q,
                        top_q=cur_top_q,
                    )
                    cur_rebal = int(patch.get("rebalance_every", cur_rebal))
                    cur_hold_q = float(patch.get("hold_q", cur_hold_q))
                    cur_top_q = float(patch.get("top_q", cur_top_q))

        # 状态 6：PROMOTE_GATE（PM 边际贡献测算 + 人审冻结提案，绝不自动进第二沙箱/下单/开主网）
        for cand in passed_candidates:
            exp_id = cand["experiment_id"]
            peer_map = {k: v for k, v in active_map.items() if k != exp_id}
            marginal = evaluate_marginal_contribution(
                exp_id,
                cand["returns"],
                peer_map,
                sleeve_id=sid,
                periods_per_year=ppy,
                style=eff_style,
            )
            prop = propose_dsl_freeze(
                runtime,
                experiment_id=exp_id,
                name=f"科研 {sid} {exp_id[-6:]}",
                hypothesis=f"{cand['hypothesis']} · {marginal['recommendation_zh']}",
            )
            proposals.append(
                {
                    "experiment_id": exp_id,
                    "marginal_contribution": marginal,
                    "proposal": prop,
                    "awaiting_human_grant": True,
                }
            )
            # 把已过审候选加入后续测算的在跑参考池，防止同轮内产出两个高度冗余提案
            if len(cand["returns"]) >= 15:
                active_map[exp_id] = cand["returns"]

        durable.finish(
            status="done",
            checkpoint={
                "experiments_run": experiments_run,
                "passed_n": len(passed_candidates),
                "proposals_n": len(proposals),
                "stop_reason": stop_reason,
            },
        )
        return {
            "ok": True,
            "run_id": rid,
            "sleeve_id": sid,
            "eval_mode": resolved_mode,
            "as_of": eff_as_of,
            "style": eff_style,
            "base_rebalance_every": base_rebal,
            "user_profile": profile.to_dict() if profile is not None else None,
            "stop_reason": stop_reason,
            "experiments_run": experiments_run,
            "rejected_hypotheses_n": len(rejected_hypotheses),
            "rejected_hypotheses": rejected_hypotheses,
            "experiments": experiments_log,
            "passed_n": len(passed_candidates),
            "proposals": proposals,
            "placed_fills": False,
            "live_opened_by_loop": False,
        }
    except RunInterrupted as exc:
        return {
            "ok": False,
            "interrupted": True,
            "run_id": rid,
            "sleeve_id": sid,
            "eval_mode": resolved_mode,
            "as_of": eff_as_of,
            "style": eff_style,
            "base_rebalance_every": base_rebal,
            "user_profile": profile.to_dict() if profile is not None else None,
            "reason": exc.error_code,
            "detail": exc.detail,
            "experiments_run": experiments_run,
            "experiments": experiments_log,
            "passed_n": len(passed_candidates),
            "placed_fills": False,
            "live_opened_by_loop": False,
        }
