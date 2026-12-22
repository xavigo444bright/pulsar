"""组合经理层（PM）：相关性去重、严格因果波动率目标定仓与组合边际贡献测算。

纯数学与 NumPy 实现，绝不触碰主网开关、停机开关或单笔限额核。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from pulsar.backtest.engine import _max_drawdown, _sharpe
from pulsar.research.validation import _pearson

DEFAULT_CORR_THRESHOLD = 0.70
MAX_STRATEGY_WEIGHT = 0.35
MAX_SYMBOL_WEIGHT = 0.25
SLEEVE_GROSS_CAP: dict[str, float] = {
    "crypto_spot": 1.0,
    "us_equity": 1.0,
    "us_future": 1.5,
}
STYLE_TARGET_VOL: dict[str, float] = {
    "conservative": 0.10,
    "aggressive": 0.18,
}
MIN_VOL_FLOOR = 0.05

ReturnSeries = Mapping[str, float] | Sequence[float] | np.ndarray


def _as_float_array(series: ReturnSeries) -> np.ndarray:
    if isinstance(series, Mapping):
        keys = sorted(series.keys())
        return np.asarray([float(series[k]) for k in keys], dtype=float)
    return np.asarray(series, dtype=float).ravel()


def _align_two_series(a: ReturnSeries, b: ReturnSeries) -> tuple[np.ndarray, np.ndarray]:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        common = sorted(set(a.keys()) & set(b.keys()))
        if not common:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        xa = np.asarray([float(a[k]) for k in common], dtype=float)
        xb = np.asarray([float(b[k]) for k in common], dtype=float)
    else:
        xa = _as_float_array(a)
        xb = _as_float_array(b)
        n = min(len(xa), len(xb))
        if n == 0:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        xa = xa[-n:]
        xb = xb[-n:]
    mask = np.isfinite(xa) & np.isfinite(xb)
    return xa[mask], xb[mask]


def _align_many_series(returns_by_id: Mapping[str, ReturnSeries]) -> tuple[list[str], np.ndarray]:
    ids = sorted(returns_by_id.keys())
    if not ids:
        return [], np.zeros((0, 0), dtype=float)
    all_maps = all(isinstance(returns_by_id[k], Mapping) for k in ids)
    if all_maps:
        common = sorted(set.intersection(*(set(returns_by_id[k].keys()) for k in ids)))  # type: ignore[union-attr]
        if not common:
            return ids, np.zeros((0, len(ids)), dtype=float)
        mat = np.column_stack(
            [np.asarray([float(returns_by_id[k][ts]) for ts in common], dtype=float) for k in ids]  # type: ignore[index]
        )
    else:
        arrays = [_as_float_array(returns_by_id[k]) for k in ids]
        n = min((len(arr) for arr in arrays), default=0)
        if n == 0:
            return ids, np.zeros((0, len(ids)), dtype=float)
        mat = np.column_stack([arr[-n:] for arr in arrays])
    valid_rows = np.all(np.isfinite(mat), axis=1)
    return ids, mat[valid_rows]


def check_correlation_budget(
    cand_returns: ReturnSeries,
    active_returns_by_id: Mapping[str, ReturnSeries] | None,
    *,
    threshold: float = DEFAULT_CORR_THRESHOLD,
) -> dict[str, Any]:
    """检测候选策略与同资产线在跑策略的两两相关度，防止假分散。"""
    thr = float(threshold)
    active = dict(active_returns_by_id or {})
    corr_by_id: dict[str, float] = {}
    max_abs = 0.0
    most_id: str | None = None

    for sid, other in active.items():
        xa, xb = _align_two_series(cand_returns, other)
        if len(xa) < 15:
            r = 0.0
        else:
            r = float(_pearson(xa, xb))
            if not math.isfinite(r):
                r = 0.0
        corr_by_id[str(sid)] = r
        if abs(r) > max_abs:
            max_abs = abs(r)
            most_id = str(sid)

    high_corr = bool(max_abs > thr)
    if not active:
        summary_zh = "本资产线暂无对照在跑策略，相关性预算通过。"
    elif high_corr and most_id is not None:
        summary_zh = f"与在跑策略 {most_id} 相关度达 {max_abs:.2f}（高于阈值 {thr:.2f}），属冗余信号。"
    else:
        summary_zh = f"与在跑策略最大相关度 {max_abs:.2f}（低于阈值 {thr:.2f}），具备分散价值。"

    return {
        "ok": True,
        "threshold": thr,
        "max_abs_corr": float(max_abs),
        "most_correlated_id": most_id,
        "corr_by_id": corr_by_id,
        "high_corr": high_corr,
        "summary_zh": summary_zh,
    }


def volatility_target_weights(
    returns_by_id: Mapping[str, ReturnSeries],
    *,
    sleeve_id: str,
    periods_per_year: float = 252.0,
    style: str = "conservative",
    target_vol: float | None = None,
    window: int = 20,
    symbol_exposures_by_id: Mapping[str, Mapping[str, float]] | None = None,
) -> dict[str, Any]:
    """严格因果波动率目标定仓（Vol Targeting），依次施加单策略/单标的/总敞口三道硬帽。"""
    sid = str(sleeve_id or "").strip()
    chosen_style = "aggressive" if str(style or "").strip().lower() == "aggressive" else "conservative"
    tv = float(target_vol) if target_vol is not None and float(target_vol) > 0 else STYLE_TARGET_VOL[chosen_style]
    ppy = max(1.0, float(periods_per_year or 252.0))
    sqrt_ppy = math.sqrt(ppy)
    win = max(5, int(window or 20))
    gross_cap = float(SLEEVE_GROSS_CAP.get(sid, 1.0))

    ids = sorted(returns_by_id.keys())
    if not ids:
        return {
            "sleeve_id": sid,
            "style": chosen_style,
            "target_vol": tv,
            "gross_cap": float(gross_cap),
            "weights": {},
            "strategy_vols": {},
            "gross_exposure": 0.0,
            "caps_applied": [],
            "symbol_exposures": {},
        }

    # 1) 严格因果末尾 window 实现年化波动率
    strategy_vols: dict[str, float] = {}
    for strat_id in ids:
        arr = _as_float_array(returns_by_id[strat_id])
        arr = arr[np.isfinite(arr)]
        tail = arr[-win:] if len(arr) >= win else arr
        if len(tail) >= 5:
            sd = float(np.std(tail, ddof=1)) * sqrt_ppy
            vol = max(MIN_VOL_FLOOR, sd) if math.isfinite(sd) else max(MIN_VOL_FLOOR, 0.20)
        else:
            vol = max(MIN_VOL_FLOOR, 0.20)
        strategy_vols[strat_id] = float(vol)

    # 2) 按逆波动率风险平价初始化，再用组合事前协方差标定至 target_vol
    inv_v = np.asarray([1.0 / strategy_vols[k] for k in ids], dtype=float)
    unit_w = inv_v / float(np.sum(inv_v))

    aligned_ids, aligned_mat = _align_many_series(returns_by_id)
    if len(aligned_ids) == len(ids) and aligned_mat.shape[0] >= 10:
        tail_mat = aligned_mat[-win:] if aligned_mat.shape[0] >= win else aligned_mat
        if tail_mat.shape[1] == 1:
            cov = np.array([[strategy_vols[ids[0]] ** 2]], dtype=float)
        else:
            raw_cov = np.cov(tail_mat, rowvar=False, ddof=1) * ppy
            raw_cov = np.asarray(raw_cov, dtype=float)
            # 对角线不低于 MIN_VOL_FLOOR^2
            diag_floor = np.asarray([strategy_vols[k] ** 2 for k in ids], dtype=float)
            for idx in range(len(ids)):
                if not math.isfinite(raw_cov[idx, idx]) or raw_cov[idx, idx] < diag_floor[idx]:
                    raw_cov[idx, idx] = diag_floor[idx]
            cov = np.where(np.isfinite(raw_cov), raw_cov, 0.0)
        port_var = float(unit_w @ cov @ unit_w)
        port_vol_unit = max(MIN_VOL_FLOOR, math.sqrt(max(0.0, port_var)))
    else:
        diag_var = float(np.sum((unit_w * np.asarray([strategy_vols[k] for k in ids])) ** 2))
        port_vol_unit = max(MIN_VOL_FLOOR, math.sqrt(max(0.0, diag_var)))

    scale = tv / port_vol_unit
    w_vec = unit_w * scale
    weights = {k: float(w_vec[idx]) for idx, k in enumerate(ids)}

    # 3) 依次收敛施加三道硬帽（单策略 <= 0.35、单标的 <= 0.25、资产线总敞口 <= gross_cap）
    caps_applied: list[str] = []
    sym_map = dict(symbol_exposures_by_id or {})

    for _ in range(8):
        changed = False
        # 帽 1：单策略权重上限
        for k in ids:
            if weights[k] > MAX_STRATEGY_WEIGHT + 1e-12:
                weights[k] = MAX_STRATEGY_WEIGHT
                if "max_strategy_weight" not in caps_applied:
                    caps_applied.append("max_strategy_weight")
                changed = True

        # 帽 2：单标的聚合敞口上限
        if sym_map:
            sym_totals: dict[str, float] = {}
            sym_contribs: dict[str, list[str]] = {}
            for k in ids:
                exps = sym_map.get(k) or {}
                for sym, coeff in exps.items():
                    c = abs(float(coeff))
                    if c <= 0.0:
                        continue
                    s_name = str(sym).strip().upper()
                    sym_totals[s_name] = sym_totals.get(s_name, 0.0) + weights[k] * c
                    sym_contribs.setdefault(s_name, []).append(k)
            for s_name, tot in sym_totals.items():
                if tot > MAX_SYMBOL_WEIGHT + 1e-12:
                    ratio = MAX_SYMBOL_WEIGHT / tot
                    for k in sym_contribs.get(s_name) or []:
                        weights[k] *= ratio
                    if "max_symbol_weight" not in caps_applied:
                        caps_applied.append("max_symbol_weight")
                    changed = True

        # 帽 3：资产线总敞口上限
        gross = float(sum(weights.values()))
        if gross > gross_cap + 1e-12:
            ratio = gross_cap / gross
            for k in ids:
                weights[k] *= ratio
            if "sleeve_gross_cap" not in caps_applied:
                caps_applied.append("sleeve_gross_cap")
            changed = True

        if not changed:
            break

    symbol_exposures: dict[str, float] = {}
    if sym_map:
        for k in ids:
            for sym, coeff in (sym_map.get(k) or {}).items():
                c = abs(float(coeff))
                if c <= 0.0:
                    continue
                s_name = str(sym).strip().upper()
                symbol_exposures[s_name] = symbol_exposures.get(s_name, 0.0) + weights[k] * c

    return {
        "sleeve_id": sid,
        "style": chosen_style,
        "target_vol": tv,
        "gross_cap": float(gross_cap),
        "weights": weights,
        "strategy_vols": strategy_vols,
        "gross_exposure": float(sum(weights.values())),
        "caps_applied": caps_applied,
        "symbol_exposures": symbol_exposures,
    }


def _weighted_portfolio_returns(
    weights: Mapping[str, float],
    returns_by_id: Mapping[str, ReturnSeries],
) -> np.ndarray:
    if not weights or not returns_by_id:
        return np.zeros(0, dtype=float)
    subset = {k: returns_by_id[k] for k in weights if k in returns_by_id}
    if not subset:
        return np.zeros(0, dtype=float)
    ids, mat = _align_many_series(subset)
    if mat.shape[0] == 0:
        return np.zeros(0, dtype=float)
    w = np.asarray([float(weights[k]) for k in ids], dtype=float)
    return mat @ w


def evaluate_marginal_contribution(
    candidate_id: str,
    candidate_returns: ReturnSeries,
    active_returns_by_id: Mapping[str, ReturnSeries] | None,
    *,
    sleeve_id: str,
    periods_per_year: float = 252.0,
    style: str = "conservative",
    threshold: float = DEFAULT_CORR_THRESHOLD,
    symbol_exposures_by_id: Mapping[str, Mapping[str, float]] | None = None,
) -> dict[str, Any]:
    """测算加入候选策略前后的组合夏普变化、最大回撤变化与建议定仓权重。"""
    cid = str(candidate_id)
    active = dict(active_returns_by_id or {})
    corr = check_correlation_budget(candidate_returns, active, threshold=threshold)

    if active:
        before_alloc = volatility_target_weights(
            active,
            sleeve_id=sleeve_id,
            periods_per_year=periods_per_year,
            style=style,
            symbol_exposures_by_id=symbol_exposures_by_id,
        )
        ret_before = _weighted_portfolio_returns(before_alloc["weights"], active)
        eq_before = np.cumprod(1.0 + ret_before) if len(ret_before) else np.ones(1, dtype=float)
        sharpe_before = float(_sharpe(ret_before, periods_per_year)) if len(ret_before) >= 2 else 0.0
        mdd_before = float(_max_drawdown(eq_before)) if len(eq_before) else 0.0
    else:
        before_alloc = {"weights": {}}
        sharpe_before = 0.0
        mdd_before = 0.0

    combined = {**active, cid: candidate_returns}
    after_alloc = volatility_target_weights(
        combined,
        sleeve_id=sleeve_id,
        periods_per_year=periods_per_year,
        style=style,
        symbol_exposures_by_id=symbol_exposures_by_id,
    )
    ret_after = _weighted_portfolio_returns(after_alloc["weights"], combined)
    eq_after = np.cumprod(1.0 + ret_after) if len(ret_after) else np.ones(1, dtype=float)
    sharpe_after = float(_sharpe(ret_after, periods_per_year)) if len(ret_after) >= 2 else 0.0
    mdd_after = float(_max_drawdown(eq_after)) if len(eq_after) else 0.0
    delta_sharpe = sharpe_after - sharpe_before
    mdd_delta = mdd_before - mdd_after  # 正数代表回撤收窄
    cand_weight = float(after_alloc["weights"].get(cid, 0.0))

    if corr["high_corr"]:
        rec_zh = (
            f"与在跑策略 {corr['most_correlated_id']} 相关度达 {corr['max_abs_corr']:.2f}，"
            "属冗余信号，建议正交化或替换弱腿。"
        )
    elif not active:
        rec_zh = (
            f"本资产线首只组合候选，建议定仓权重 {cand_weight * 100:.1f}%，"
            f"加入后组合夏普 {sharpe_after:.2f}、最大回撤 {mdd_after * 100:.1f}%，可报请人审冻结。"
        )
    elif delta_sharpe > 0.0:
        dd_note = (
            f"最大回撤收窄 {mdd_delta * 100:.1f}%"
            if mdd_delta >= 0.0
            else f"最大回撤扩大 {(-mdd_delta) * 100:.1f}%"
        )
        rec_zh = (
            f"与在跑策略最大相关度 {corr['max_abs_corr']:.2f}，加入后组合夏普提升 +{delta_sharpe:.2f}、"
            f"{dd_note}，建议权重 {cand_weight * 100:.1f}%，可报请人审冻结。"
        )
    else:
        rec_zh = (
            f"与在跑策略最大相关度 {corr['max_abs_corr']:.2f}，但加入后组合夏普变化 {delta_sharpe:+.2f}，"
            "边际贡献偏弱，建议继续优化或暂缓冻结。"
        )

    return {
        "candidate_id": cid,
        "sleeve_id": sleeve_id,
        "correlation": corr,
        "sharpe_before": sharpe_before,
        "sharpe_after": sharpe_after,
        "delta_sharpe": delta_sharpe,
        "max_drawdown_before": mdd_before,
        "max_drawdown_after": mdd_after,
        "weights_before": before_alloc["weights"],
        "weights_after": after_alloc["weights"],
        "candidate_weight": cand_weight,
        "gross_exposure_after": after_alloc["gross_exposure"],
        "caps_applied": after_alloc["caps_applied"],
        "recommendation_zh": rec_zh,
    }
