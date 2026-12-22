"""回测统计验证包：纯 math + numpy，零 scipy 依赖。

覆盖压缩夏普比率（DSR）、严格因果样本外信息系数（IC/RankIC/ICIR）、
双倍实盘摩擦压力测试、严格因果市场环境归因与结构化诊断码。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from pulsar.backtest.engine import _sharpe, run_signal
from pulsar.markets.sandbox import costs_for
from pulsar.sleeves import SLEEVE_BY_ID

EULER_MASCHERONI = 0.5772156649015329

_CRITIQUE_ZH: dict[str, str] = {
    "passed": "回测与统计体检通过，样本外表现、成本承压与环境分布均达标。",
    "insufficient_bars": "样本 K 线数量不足，暂不足以支撑统计检验。",
    "no_ic": "样本外预测排序相关性未为正，信号缺乏稳定预测力。",
    "cost_killed": "在双倍真实滑点与佣金压力下净表现转弱，收益不足以覆盖交易摩擦。",
    "overfit_dsr": "扣除多次试错与非正态分布后压缩夏普概率偏低，存在拟合样本风险。",
    "regime_narrow": "盈利高度集中于单一市场环境且在另一主要环境下大幅亏损，适应面偏窄。",
    "turnover_too_high": "换手率过高，交易摩擦负担偏重。",
    "drawdown_too_high": "最大回撤超过上限，回撤承受压力过大。",
    "did_not_beat_incumbent": "全样本净夏普未超过现任冠军基准。",
    "holdout_failed": "留出段或走步切片未稳定胜过现任冠军基准。",
}


def _norm_cdf(z: float) -> float:
    """标准正态累积分布函数 Φ(z)。"""
    val = float(z)
    if math.isnan(val):
        return 0.5
    if math.isinf(val):
        return 1.0 if val > 0.0 else 0.0
    return 0.5 * (1.0 + math.erf(val / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """标准正态分位函数 Φ⁻¹(p)，采用 Peter Acklam 有理逼近。"""
    prob = float(p)
    if math.isnan(prob):
        return 0.0
    if prob <= 1e-15:
        prob = 1e-15
    elif prob >= 1.0 - 1e-15:
        prob = 1.0 - 1e-15

    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )

    p_low = 0.02425
    p_high = 1.0 - p_low

    if prob < p_low:
        q = math.sqrt(-2.0 * math.log(prob))
        num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        return num / den
    if prob <= p_high:
        q = prob - 0.5
        r = q * q
        num = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        den = (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - prob))
    num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
    den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    return -num / den


def deflated_sharpe_ratio(
    returns: Sequence[float] | np.ndarray,
    *,
    n_trials: int = 1,
    periods_per_year: float = 252.0,
) -> dict[str, Any]:
    """按 Bailey & López de Prado (2014) 计算压缩夏普比率（DSR）。"""
    arr = np.asarray(returns, dtype=float).ravel()
    arr = arr[np.isfinite(arr)]
    bars = int(len(arr))
    trials = max(1, int(n_trials or 1))
    ppy = max(1.0, float(periods_per_year or 252.0))

    empty = {
        "dsr": 0.0,
        "sr_per_period": 0.0,
        "annualized_sharpe": 0.0,
        "skew": 0.0,
        "excess_kurtosis": 0.0,
        "bars": bars,
        "n_trials": trials,
        "sr_threshold": 0.0,
        "sr_std": 0.0,
    }
    if bars < 10:
        return empty

    mu = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1))
    if not math.isfinite(sd) or sd < 1e-12:
        return empty

    sr_per_period = mu / sd
    z = (arr - mu) / sd
    skew = float(np.mean(z**3))
    kurtosis = float(np.mean(z**4))
    excess_kurtosis = kurtosis - 3.0

    var_num = 1.0 - skew * sr_per_period + ((kurtosis - 1.0) / 4.0) * (sr_per_period**2)
    var_num = max(1e-12, var_num)
    sr_std = math.sqrt(var_num / max(1, bars - 1))

    if trials <= 1:
        sr_threshold = 0.0
    else:
        z1 = _norm_ppf(1.0 - 1.0 / trials)
        z2 = _norm_ppf(1.0 - 1.0 / (trials * math.e))
        expected_max = (1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2
        sr_threshold = expected_max / math.sqrt(max(1, bars - 1))

    z_stat = (sr_per_period - sr_threshold) / max(sr_std, 1e-12)
    dsr = float(min(1.0, max(0.0, _norm_cdf(z_stat))))

    return {
        "dsr": dsr,
        "sr_per_period": float(sr_per_period),
        "annualized_sharpe": float(sr_per_period * math.sqrt(ppy)),
        "skew": float(skew),
        "excess_kurtosis": float(excess_kurtosis),
        "bars": bars,
        "n_trials": trials,
        "sr_threshold": float(sr_threshold),
        "sr_std": float(sr_std),
    }


def _pearson(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 2 or len(x) != len(y):
        return 0.0
    dx = x - float(np.mean(x))
    dy = y - float(np.mean(y))
    nx = float(np.sqrt(np.dot(dx, dx)))
    ny = float(np.sqrt(np.dot(dy, dy)))
    if not math.isfinite(nx) or not math.isfinite(ny) or nx < 1e-12 or ny < 1e-12:
        return 0.0
    corr = float(np.dot(dx, dy) / (nx * ny))
    if not math.isfinite(corr):
        return 0.0
    return float(min(1.0, max(-1.0, corr)))


def _average_ranks(x: np.ndarray) -> np.ndarray:
    """纯 NumPy 计算平均秩，正确处理并列值。"""
    n = len(x)
    if n == 0:
        return np.zeros(0, dtype=float)
    order = np.argsort(x, kind="mergesort")
    sorted_x = x[order]
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_x[j] == sorted_x[i]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks


def _spearman(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 2 or len(x) != len(y):
        return 0.0
    return _pearson(_average_ranks(x), _average_ranks(y))


def oos_information_coefficient(
    score: Sequence[float] | np.ndarray,
    close: Sequence[float] | np.ndarray,
    *,
    warmup: int = 0,
    holdout_frac: float = 0.2,
    folds: int = 3,
) -> dict[str, Any]:
    """严格因果样本外 IC / RankIC / ICIR：score[t] 对齐 (close[t+1] - close[t]) / close[t]。"""
    s_arr = np.asarray(score, dtype=float).ravel()
    c_arr = np.asarray(close, dtype=float).ravel()
    n = min(len(s_arr), len(c_arr))
    if n < 3:
        return {"ic_oos": 0.0, "rank_ic_oos": 0.0, "icir_oos": 0.0, "oos_bars": 0}

    denom = c_arr[: n - 1]
    safe_denom = np.where(denom == 0.0, np.nan, denom)
    fwd = (c_arr[1:n] - denom) / safe_denom
    sig = s_arr[: n - 1]

    warm = max(0, int(warmup or 0))
    sig = sig[warm:]
    fwd = fwd[warm:]

    mask = np.isfinite(sig) & np.isfinite(fwd)
    sig = sig[mask]
    fwd = fwd[mask]
    if len(sig) < 3:
        return {"ic_oos": 0.0, "rank_ic_oos": 0.0, "icir_oos": 0.0, "oos_bars": int(len(sig))}

    frac = min(1.0, max(0.05, float(holdout_frac or 0.2)))
    oos_n = min(len(sig), max(20, int(round(len(sig) * frac))))
    oos_sig = sig[-oos_n:]
    oos_fwd = fwd[-oos_n:]

    ic_oos = _pearson(oos_sig, oos_fwd)
    rank_ic_oos = _spearman(oos_sig, oos_fwd)

    k = max(1, int(folds or 3))
    icir_oos = 0.0
    if k >= 2 and len(oos_sig) >= k * 3:
        chunk_size = len(oos_sig) // k
        sub_ics: list[float] = []
        for idx in range(k):
            start = idx * chunk_size
            end = len(oos_sig) if idx == k - 1 else (idx + 1) * chunk_size
            sub_ics.append(_spearman(oos_sig[start:end], oos_fwd[start:end]))
        sub_arr = np.asarray(sub_ics, dtype=float)
        sub_sd = float(np.std(sub_arr, ddof=1))
        if math.isfinite(sub_sd) and sub_sd > 1e-12:
            icir_oos = float(np.mean(sub_arr) / sub_sd)

    return {
        "ic_oos": float(ic_oos),
        "rank_ic_oos": float(rank_ic_oos),
        "icir_oos": float(icir_oos),
        "oos_bars": int(len(oos_sig)),
    }


def stress_fee_bps_for(fee_bps: float, sleeve_id: str | None = None) -> float:
    """计算双倍真实摩擦压力测试单边费率（基点）。"""
    sid = str(sleeve_id or "").strip()
    if sid and sid in SLEEVE_BY_ID:
        costs = costs_for(SLEEVE_BY_ID[sid])
        return float(2.0 * (float(fee_bps) + float(costs.spread_bps) / 2.0 + float(costs.slippage_bps)))
    return float(2.0 * float(fee_bps) + 5.0)


def cost_stress_2x(
    close: Sequence[float] | np.ndarray,
    signal: Sequence[float] | np.ndarray,
    *,
    fee_bps: float,
    sleeve_id: str | None = None,
    periods_per_year: float = 252.0,
    allow_short: bool = True,
    size: float = 1.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
) -> dict[str, Any]:
    """在双倍手续费+半价差+滑点压力下复跑净值，检验策略是否被摩擦吞噬。"""
    stress_fee = stress_fee_bps_for(fee_bps, sleeve_id)
    res = run_signal(
        np.asarray(close, dtype=float),
        np.asarray(signal, dtype=float),
        stress_fee,
        periods_per_year=periods_per_year,
        size=size,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        allow_short=allow_short,
    )
    stress_ret = float(res.equity[-1] - 1.0) if len(res.equity) else 0.0
    stress_passed = bool(res.sharpe > 0.0 and stress_ret > -0.05)
    return {
        "stress_fee_bps": float(stress_fee),
        "stress_2x_sharpe": float(res.sharpe),
        "stress_2x_return": stress_ret,
        "stress_2x_max_drawdown": float(res.max_drawdown),
        "stress_passed": stress_passed,
    }


def causal_regime_labels(
    close: Sequence[float] | np.ndarray,
    *,
    lookback: int = 60,
) -> list[str]:
    """严格因果划分每根 K 线的市场环境（bull / bear / chop），仅用 close[:t+1]。"""
    c = np.asarray(close, dtype=float).ravel()
    n = len(c)
    if n == 0:
        return []
    lb = max(5, int(lookback or 60))

    px_ret = np.zeros(n, dtype=float)
    if n > 1:
        prev = c[:-1]
        safe_prev = np.where(prev == 0.0, 1.0, prev)
        px_ret[1:] = np.where(prev == 0.0, 0.0, (c[1:] - prev) / safe_prev)

    labels: list[str] = ["chop"] * n
    head_end = min(n, lb)
    for t in range(2, head_end):
        base_px = c[0]
        if not math.isfinite(base_px) or base_px <= 0.0 or not math.isfinite(c[t]):
            continue
        cum_ret = (c[t] - base_px) / base_px
        window = px_ret[1 : t + 1]
        vol = float(np.std(window, ddof=0)) * math.sqrt(len(window))
        labels[t] = _label_from_ret_vol(cum_ret, vol)

    if n > lb:
        windows = np.lib.stride_tricks.sliding_window_view(px_ret[1:], lb)
        vols = np.std(windows, axis=1, ddof=0) * math.sqrt(float(lb))
        base_slice = c[: n - lb]
        curr_slice = c[lb:n]
        for j in range(n - lb):
            base_px = float(base_slice[j])
            curr_px = float(curr_slice[j])
            if not math.isfinite(base_px) or base_px <= 0.0 or not math.isfinite(curr_px):
                continue
            cum_ret = (curr_px - base_px) / base_px
            labels[lb + j] = _label_from_ret_vol(cum_ret, float(vols[j]))
    return labels


def _label_from_ret_vol(cum_ret: float, vol: float) -> str:
    if not math.isfinite(vol) or vol <= 1e-12:
        if cum_ret > 1e-6:
            return "bull"
        if cum_ret < -1e-6:
            return "bear"
        return "chop"
    if cum_ret > 0.5 * vol:
        return "bull"
    if cum_ret < -0.5 * vol:
        return "bear"
    return "chop"


def causal_regime_attribution(
    close: Sequence[float] | np.ndarray,
    returns: Sequence[float] | np.ndarray,
    *,
    lookback: int = 60,
    periods_per_year: float = 252.0,
) -> dict[str, Any]:
    """严格因果环境归因，检查收益是否过度依赖单一市场状态。"""
    c = np.asarray(close, dtype=float).ravel()
    r = np.asarray(returns, dtype=float).ravel()
    n = min(len(c), len(r))
    if n == 0:
        empty_bucket = {"bars": 0, "total_return": 0.0, "sharpe": 0.0}
        return {
            "bull": dict(empty_bucket),
            "bear": dict(empty_bucket),
            "chop": dict(empty_bucket),
            "regime_narrow": False,
        }

    labels = np.asarray(causal_regime_labels(c[:n], lookback=lookback))
    r_slice = np.where(np.isfinite(r[:n]), r[:n], 0.0)
    ppy = max(1.0, float(periods_per_year or 252.0))

    buckets: dict[str, dict[str, Any]] = {}
    for name in ("bull", "bear", "chop"):
        seg = r_slice[labels == name]
        bars_n = int(len(seg))
        tot_ret = float(np.prod(1.0 + seg) - 1.0) if bars_n else 0.0
        sh = float(_sharpe(seg, ppy)) if bars_n >= 2 else 0.0
        buckets[name] = {
            "bars": bars_n,
            "total_return": tot_ret,
            "sharpe": sh,
        }

    total_net = float(np.prod(1.0 + r_slice) - 1.0)
    pos_sum = sum(max(0.0, float(info["total_return"])) for info in buckets.values())
    dominant = any(
        float(info["total_return"]) > 0.0 and pos_sum > 0.0 and (float(info["total_return"]) / pos_sum) > 0.85
        for info in buckets.values()
    )
    bad_major = any(int(info["bars"]) >= 20 and float(info["sharpe"]) < -0.5 for info in buckets.values())
    regime_narrow = bool(total_net > 0.0 and dominant and bad_major)

    return {
        "bull": buckets["bull"],
        "bear": buckets["bear"],
        "chop": buckets["chop"],
        "regime_narrow": regime_narrow,
    }


def classify_critique(
    *,
    passed: bool | None = None,
    reasons: Sequence[str] = (),
    bars: int = 0,
    min_bars: int = 200,
    dsr: float = 1.0,
    dsr_min: float = 0.95,
    rank_ic_oos: float | None = None,
    oos_bars: int = 0,
    stress_passed: bool = True,
    regime_narrow: bool = False,
    turnover: float = 0.0,
    max_drawdown: float = 0.0,
    excess_sharpe: float = 0.0,
    holdout_beat: bool = True,
    strict_dsr: bool = False,
) -> dict[str, str]:
    """按确定性优先级输出 critique_code 与朴实简体中文说明。"""
    reason_set = {str(item) for item in (reasons or ()) if item}

    if "insufficient_bars" in reason_set or (bars > 0 and bars < int(min_bars)):
        code = "insufficient_bars"
    elif "no_ic" in reason_set or (
        (strict_dsr or passed is None) and oos_bars >= 20 and rank_ic_oos is not None and rank_ic_oos <= 0.0
    ):
        code = "no_ic"
    elif "cost_killed" in reason_set or ((strict_dsr or passed is None) and not stress_passed):
        code = "cost_killed"
    elif "overfit_dsr" in reason_set or ((strict_dsr or passed is None) and dsr < dsr_min):
        code = "overfit_dsr"
    elif "regime_narrow" in reason_set or ((strict_dsr or passed is None) and regime_narrow):
        code = "regime_narrow"
    elif "turnover_too_high" in reason_set or (passed is not True and turnover > 0.6):
        code = "turnover_too_high"
    elif "drawdown_too_high" in reason_set or (passed is not True and max_drawdown > 0.45):
        code = "drawdown_too_high"
    elif (
        "did_not_beat_incumbent" in reason_set
        or "did_not_beat_rsi14_baseline" in reason_set
        or (passed is False and excess_sharpe <= 0.0)
    ):
        code = "did_not_beat_incumbent"
    elif (
        "holdout_did_not_beat_incumbent" in reason_set
        or "holdout_did_not_beat_baseline" in reason_set
        or "walk_forward_majority_failed" in reason_set
        or (passed is False and not holdout_beat)
    ):
        code = "holdout_failed"
    elif passed is False:
        # 兜底：存在未归类的失败原因时，仍优先检查统计短板
        if oos_bars >= 20 and rank_ic_oos is not None and rank_ic_oos <= 0.0:
            code = "no_ic"
        elif not stress_passed:
            code = "cost_killed"
        elif dsr < dsr_min:
            code = "overfit_dsr"
        elif regime_narrow:
            code = "regime_narrow"
        else:
            code = "did_not_beat_incumbent"
    else:
        code = "passed"

    return {
        "critique_code": code,
        "critique_zh": _CRITIQUE_ZH[code],
    }


def validate_strategy(
    close: Sequence[float] | np.ndarray,
    signal: Sequence[float] | np.ndarray,
    returns: Sequence[float] | np.ndarray,
    *,
    fee_bps: float,
    sleeve_id: str | None = None,
    periods_per_year: float = 252.0,
    allow_short: bool = True,
    n_trials: int = 1,
    score: Sequence[float] | np.ndarray | None = None,
    warmup: int = 0,
    size: float = 1.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
    min_bars: int = 200,
    dsr_min: float = 0.95,
    passed: bool | None = None,
    reasons: Sequence[str] = (),
    turnover: float = 0.0,
    max_drawdown: float = 0.0,
    excess_sharpe: float = 0.0,
    holdout_beat: bool = True,
    strict_dsr: bool = False,
) -> dict[str, Any]:
    """汇总全部防过拟合统计验证指标与结构化诊断。"""
    c = np.asarray(close, dtype=float).ravel()
    sig = np.asarray(signal, dtype=float).ravel()
    ret = np.asarray(returns, dtype=float).ravel()
    sc = sig if score is None else np.asarray(score, dtype=float).ravel()

    dsr_info = deflated_sharpe_ratio(ret, n_trials=n_trials, periods_per_year=periods_per_year)
    ic_info = oos_information_coefficient(sc, c, warmup=warmup)
    stress_info = cost_stress_2x(
        c,
        sig,
        fee_bps=fee_bps,
        sleeve_id=sleeve_id,
        periods_per_year=periods_per_year,
        allow_short=allow_short,
        size=size,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
    )
    regime_info = causal_regime_attribution(c, ret, periods_per_year=periods_per_year)
    critique = classify_critique(
        passed=passed,
        reasons=reasons,
        bars=len(c),
        min_bars=min_bars,
        dsr=dsr_info["dsr"],
        dsr_min=dsr_min,
        rank_ic_oos=ic_info["rank_ic_oos"],
        oos_bars=ic_info["oos_bars"],
        stress_passed=stress_info["stress_passed"],
        regime_narrow=regime_info["regime_narrow"],
        turnover=turnover,
        max_drawdown=max_drawdown,
        excess_sharpe=excess_sharpe,
        holdout_beat=holdout_beat,
        strict_dsr=strict_dsr,
    )

    return {
        "dsr": dsr_info["dsr"],
        "dsr_detail": dsr_info,
        "ic_oos": ic_info["ic_oos"],
        "rank_ic_oos": ic_info["rank_ic_oos"],
        "icir_oos": ic_info["icir_oos"],
        "oos_bars": ic_info["oos_bars"],
        "stress_fee_bps": stress_info["stress_fee_bps"],
        "stress_2x_sharpe": stress_info["stress_2x_sharpe"],
        "stress_2x_return": stress_info["stress_2x_return"],
        "stress_2x_max_drawdown": stress_info["stress_2x_max_drawdown"],
        "stress_passed": stress_info["stress_passed"],
        "regime_breakdown": {
            "bull": regime_info["bull"],
            "bear": regime_info["bear"],
            "chop": regime_info["chop"],
        },
        "regime_narrow": regime_info["regime_narrow"],
        "critique_code": critique["critique_code"],
        "critique_zh": critique["critique_zh"],
    }


def apply_validation_metrics(metrics: dict[str, Any], validation: dict[str, Any]) -> None:
    """将统计验证摘要字段统一写入回测指标字典，避免各回测入口重复拼装。"""
    metrics["validation"] = validation
    metrics["dsr"] = validation["dsr"]
    metrics["ic_oos"] = validation["ic_oos"]
    metrics["rank_ic_oos"] = validation["rank_ic_oos"]
    metrics["icir_oos"] = validation["icir_oos"]
    metrics["stress_2x_sharpe"] = validation["stress_2x_sharpe"]
    metrics["stress_2x_return"] = validation["stress_2x_return"]
    metrics["stress_passed"] = validation["stress_passed"]
    metrics["regime_breakdown"] = validation["regime_breakdown"]
    metrics["regime_narrow"] = validation["regime_narrow"]
    metrics["critique_code"] = validation["critique_code"]
    metrics["critique_zh"] = validation["critique_zh"]
