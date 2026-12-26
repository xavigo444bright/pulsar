"""双线统一横截面面板与排序组合回测引擎（M5）。

严守口径：
- 严格 PIT 成员掩码（tradable_mask）：未上市/已退市日强制不可交易；
- 严格次根收盘（next_bar）：t 时刻决策的目标权重从 t -> t+1 区间生效，零未来泄露；
- 真实漂移后换手计费：按 |w_target - w_drifted| 计单/双边成本；
- 换手缓冲带（Buffer Zone）：前 hold_q 续持、前 top_q 补位，抑制无效高频换手；
- 方向一致：crypto_spot 与 us_equity 严格纯多头（allow_short=False），仅 us_future 开放多空。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from pulsar.backtest.engine import (
    _max_drawdown,
    _sharpe,
    downsample_equity,
    periods_for_sleeve,
    sleeve_allows_short,
)
from pulsar.datawarehouse.features import build_pit_membership_map
from pulsar.markets.synthetic import positive_finite_float, vwap_source_for_counts
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import CompiledAlpha, compile_alpha_dsl
from pulsar.research.second_sandbox import as_of_upper_bound, bar_ts
from pulsar.research.validation import (
    _pearson,
    _spearman,
    apply_validation_metrics,
    causal_regime_attribution,
    classify_critique,
    deflated_sharpe_ratio,
    stress_fee_bps_for,
)
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe


@dataclass(frozen=True)
class MarketPanel:
    timestamps: tuple[datetime, ...]
    symbols: tuple[str, ...]
    arrays: dict[str, np.ndarray]
    tradable_mask: np.ndarray
    sleeve_id: str
    timeframe: str
    periods_per_year: float
    as_of: str | None = None
    vwap_native_ratio: float = 0.0
    vwap_source: str = "typical_price_fallback"


@dataclass
class CrossSectionalReport:
    passed: bool
    critique_code: str
    critique_zh: str
    metrics: dict[str, Any] = field(default_factory=dict)
    equity_curve: list[float] = field(default_factory=list)
    returns: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=float))
    daily_positions_n: list[int] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    target_weights: np.ndarray | None = None


def build_panel(
    bars_by_symbol: Mapping[str, Sequence[Bar]],
    *,
    sleeve_id: str,
    timeframe: str | None = None,
    as_of: str | None = None,
    tradable_symbols_by_ts: Mapping[str, Sequence[str] | set[str] | frozenset[str]] | None = None,
    feature_arrays: Mapping[str, np.ndarray] | None = None,
    data_dir: Path | str | None = None,
) -> MarketPanel:
    """将多标的 K 线与 PIT 成员掩码/特征矩阵严格对齐为 (T, N) MarketPanel。"""
    sid = str(sleeve_id or "").strip()
    tf = str(timeframe or quote_timeframe(sid) or "1d").strip()
    ppy = periods_for_sleeve(sid, tf)
    edge = as_of_upper_bound(as_of)

    filtered: dict[str, list[Bar]] = {}
    ts_set: set[datetime] = set()
    for raw_sym, raw_bars in (bars_by_symbol or {}).items():
        sym = str(raw_sym or "").strip().upper()
        if not sym or not raw_bars:
            continue
        kept = [b for b in raw_bars if edge is None or bar_ts(b) <= edge]
        kept.sort(key=bar_ts)
        if not kept:
            continue
        filtered[sym] = kept
        for b in kept:
            ts_set.add(bar_ts(b))

    symbols = tuple(sorted(filtered.keys()))
    timestamps = tuple(sorted(ts_set))
    t_len = len(timestamps)
    n_sym = len(symbols)

    open_m = np.full((t_len, n_sym), np.nan, dtype=float)
    high_m = np.full((t_len, n_sym), np.nan, dtype=float)
    low_m = np.full((t_len, n_sym), np.nan, dtype=float)
    close_m = np.full((t_len, n_sym), np.nan, dtype=float)
    vol_m = np.full((t_len, n_sym), np.nan, dtype=float)
    vwap_m = np.full((t_len, n_sym), np.nan, dtype=float)
    native_vwap_mask = np.zeros((t_len, n_sym), dtype=bool)

    ts_idx = {dt: i for i, dt in enumerate(timestamps)}
    for j, sym in enumerate(symbols):
        for b in filtered[sym]:
            i = ts_idx[bar_ts(b)]
            open_m[i, j] = float(b.open)
            high_m[i, j] = float(b.high)
            low_m[i, j] = float(b.low)
            close_m[i, j] = float(b.close)
            vol_m[i, j] = float(b.volume)
            native_vwap = positive_finite_float(getattr(b, "vwap", None))
            if native_vwap is not None:
                vwap_m[i, j] = native_vwap
                native_vwap_mask[i, j] = True
            else:
                vwap_m[i, j] = (float(b.high) + float(b.low) + float(b.close)) / 3.0
                native_vwap_mask[i, j] = False

    tradable_mask = np.isfinite(close_m) & (close_m > 0.0)

    if tradable_symbols_by_ts is not None:
        norm_map: dict[str, set[str]] = {
            str(k): {str(s).strip().upper() for s in v if str(s).strip()}
            for k, v in tradable_symbols_by_ts.items()
        }
        for i, dt in enumerate(timestamps):
            allowed = norm_map.get(dt.isoformat())
            if allowed is None:
                allowed = norm_map.get(dt.date().isoformat())
            if allowed is not None:
                for j, sym in enumerate(symbols):
                    if sym not in allowed:
                        tradable_mask[i, j] = False
    elif sid == "us_equity" and data_dir is not None and t_len > 0:
        days = [dt.date().isoformat() for dt in timestamps]
        pit_map = build_pit_membership_map("us_equity", symbols, days, data_dir=data_dir)
        if pit_map:
            for i, day_key in enumerate(days):
                allowed = pit_map.get(day_key)
                if allowed is not None:
                    for j, sym in enumerate(symbols):
                        if sym not in allowed:
                            tradable_mask[i, j] = False

    arrays: dict[str, np.ndarray] = {
        "open": open_m,
        "high": high_m,
        "low": low_m,
        "close": close_m,
        "volume": vol_m,
        "vwap": vwap_m,
    }
    if feature_arrays:
        for fname, raw_arr in feature_arrays.items():
            if raw_arr is None:
                continue
            arr = np.asarray(raw_arr, dtype=float)
            if arr.shape == (t_len, n_sym) and np.any(np.isfinite(arr)):
                arrays[str(fname)] = arr

    valid_mask = tradable_mask & np.isfinite(close_m) & (close_m > 0.0)
    total_valid = int(np.sum(valid_mask))
    native_valid = int(np.sum(valid_mask & native_vwap_mask))
    vwap_native_ratio, vwap_source = vwap_source_for_counts(total_valid, native_valid)

    return MarketPanel(
        timestamps=timestamps,
        symbols=symbols,
        arrays=arrays,
        tradable_mask=tradable_mask,
        sleeve_id=sid,
        timeframe=tf,
        periods_per_year=ppy,
        as_of=str(as_of) if as_of else None,
        vwap_native_ratio=vwap_native_ratio,
        vwap_source=vwap_source,
    )


def _causal_vol20(asset_ret: np.ndarray, window: int = 20) -> np.ndarray:
    t_len, n_sym = asset_ret.shape
    out = np.full((t_len, n_sym), np.nan, dtype=float)
    w = max(2, int(window))
    if t_len > w:
        views = np.lib.stride_tricks.sliding_window_view(asset_ret[1:], w, axis=0)
        out[w:] = np.std(views, axis=-1, ddof=1)
    return out


def _assign_leg_weights(
    indices: list[int],
    *,
    weight_mode: str,
    vol_row: np.ndarray,
    total_weight: float,
) -> dict[int, float]:
    if not indices or total_weight == 0.0:
        return {}
    if weight_mode == "inv_vol":
        inv_vals: list[float] = []
        for idx in indices:
            v = float(vol_row[idx])
            inv_vals.append(1.0 / max(v, 1e-4) if math.isfinite(v) and v > 0.0 else 1.0)
        s = sum(inv_vals)
        if s > 0.0:
            return {idx: total_weight * (w / s) for idx, w in zip(indices, inv_vals, strict=True)}
    per = total_weight / float(len(indices))
    return {idx: per for idx in indices}


def _simulate_cross_sectional(
    *,
    asset_ret: np.ndarray,
    score_mat: np.ndarray,
    tradable_mask: np.ndarray,
    vol20: np.ndarray,
    warm: int,
    rebalance_every: int,
    top_q: float,
    hold_q: float,
    min_names: int,
    max_names: int,
    allow_short: bool,
    weight_mode: str,
    fee_bps: float,
) -> dict[str, Any]:
    t_len, n_sym = asset_ret.shape
    gross_rets = np.zeros(t_len, dtype=float)
    net_rets = np.zeros(t_len, dtype=float)
    turnovers = np.zeros(t_len, dtype=float)
    pos_counts: list[int] = [0] * t_len
    target_weights = np.zeros((t_len, n_sym), dtype=float)

    prev_w = np.zeros(n_sym, dtype=float)
    q_top = min(0.5, max(0.01, float(top_q)))
    q_hold = min(0.8, max(q_top, float(hold_q)))
    floor_n = max(1, int(min_names))
    cap_n = max(floor_n, int(max_names))
    step = max(1, int(rebalance_every))
    fee_rate = max(0.0, float(fee_bps)) / 10_000.0

    for t in range(t_len):
        # 1) t 期收益仅由 t-1 期收盘决定的权重 prev_w 产生（严格次根收盘）
        if t == 0:
            gross_t = 0.0
            drifted_w = np.zeros(n_sym, dtype=float)
        else:
            r_t = asset_ret[t]
            gross_t = float(np.dot(prev_w, r_t))
            denom = 1.0 + gross_t
            if denom > 1e-9:
                drifted_w = prev_w * (1.0 + r_t) / denom
            else:
                drifted_w = np.zeros(n_sym, dtype=float)

        # 2) t 期收盘决定目标权重 target_w（将在 t+1 期生效）
        held_mask = np.abs(prev_w) > 1e-9
        held_untradable = bool(np.any(held_mask & (~tradable_mask[t])))
        is_rebal = t >= warm and (((t - warm) % step == 0) or held_untradable)

        if t < warm:
            target_w = np.zeros(n_sym, dtype=float)
        elif is_rebal:
            elig_idx = np.flatnonzero(tradable_mask[t] & np.isfinite(score_mat[t]))
            k_total = len(elig_idx)
            if k_total < floor_n:
                target_w = np.zeros(n_sym, dtype=float)
            else:
                order = elig_idx[np.argsort(-score_mat[t, elig_idx], kind="mergesort")]
                n_top = min(k_total, cap_n, max(floor_n, int(math.ceil(k_total * q_top))))
                n_hold = min(k_total, max(n_top, int(math.ceil(k_total * q_hold))))

                prev_long = {int(j) for j in np.flatnonzero(prev_w > 1e-9)}
                kept_long = [int(j) for j in order[:n_hold] if int(j) in prev_long][:n_top]
                kept_long_set = set(kept_long)
                selected_long = list(kept_long)
                for j in order[:n_top]:
                    if len(selected_long) >= n_top:
                        break
                    jj = int(j)
                    if jj not in kept_long_set:
                        selected_long.append(jj)
                        kept_long_set.add(jj)

                target_w = np.zeros(n_sym, dtype=float)
                if allow_short and k_total >= 2 * floor_n:
                    rev_order = order[::-1]
                    prev_short = {int(j) for j in np.flatnonzero(prev_w < -1e-9)}
                    kept_short = [
                        int(j)
                        for j in rev_order[:n_hold]
                        if int(j) in prev_short and int(j) not in kept_long_set
                    ][:n_top]
                    kept_short_set = set(kept_short)
                    selected_short = list(kept_short)
                    for j in rev_order[:n_top]:
                        if len(selected_short) >= n_top:
                            break
                        jj = int(j)
                        if jj not in kept_long_set and jj not in kept_short_set:
                            selected_short.append(jj)
                            kept_short_set.add(jj)

                    if len(selected_short) >= floor_n:
                        for idx, wv in _assign_leg_weights(
                            selected_long, weight_mode=weight_mode, vol_row=vol20[t], total_weight=0.5
                        ).items():
                            target_w[idx] = wv
                        for idx, wv in _assign_leg_weights(
                            selected_short, weight_mode=weight_mode, vol_row=vol20[t], total_weight=-0.5
                        ).items():
                            target_w[idx] = wv
                    else:
                        for idx, wv in _assign_leg_weights(
                            selected_long, weight_mode=weight_mode, vol_row=vol20[t], total_weight=1.0
                        ).items():
                            target_w[idx] = wv
                else:
                    for idx, wv in _assign_leg_weights(
                        selected_long, weight_mode=weight_mode, vol_row=vol20[t], total_weight=1.0
                    ).items():
                        target_w[idx] = wv
        else:
            target_w = drifted_w.copy()

        # 3) 按漂移后真实调仓差额计费
        turn_t = float(np.sum(np.abs(target_w - drifted_w)))
        cost_t = turn_t * fee_rate
        net_t = gross_t - cost_t

        gross_rets[t] = gross_t
        net_rets[t] = net_t
        turnovers[t] = turn_t
        pos_counts[t] = int(np.sum(np.abs(target_w) > 1e-9))
        target_weights[t] = target_w
        prev_w = target_w

    equity = np.cumprod(1.0 + net_rets) if t_len else np.zeros(0, dtype=float)
    equity_gross = np.cumprod(1.0 + gross_rets) if t_len else np.zeros(0, dtype=float)
    return {
        "gross_rets": gross_rets,
        "net_rets": net_rets,
        "turnovers": turnovers,
        "pos_counts": pos_counts,
        "target_weights": target_weights,
        "equity": equity,
        "equity_gross": equity_gross,
    }


def _cross_sectional_ic(
    score_mat: np.ndarray,
    asset_ret: np.ndarray,
    tradable_mask: np.ndarray,
    *,
    warm: int,
    min_names: int,
) -> dict[str, Any]:
    t_len = score_mat.shape[0]
    ics: list[float] = []
    rics: list[float] = []
    floor_n = max(2, int(min_names))
    for t in range(max(0, warm), max(0, t_len - 1)):
        m = (
            tradable_mask[t]
            & tradable_mask[t + 1]
            & np.isfinite(score_mat[t])
            & np.isfinite(asset_ret[t + 1])
        )
        if int(np.sum(m)) < floor_n:
            continue
        sc = score_mat[t, m]
        fw = asset_ret[t + 1, m]
        ics.append(_pearson(sc, fw))
        rics.append(_spearman(sc, fw))

    if not rics:
        return {"ic_oos": 0.0, "rank_ic_oos": 0.0, "icir_oos": 0.0, "oos_bars": 0}

    oos_n = min(len(rics), max(20, int(round(len(rics) * 0.2))))
    oos_rics = np.asarray(rics[-oos_n:], dtype=float)
    ic_oos = float(np.mean(ics[-oos_n:]))
    rank_ic_oos = float(np.mean(oos_rics))
    icir_oos = 0.0
    if len(oos_rics) >= 3:
        sd = float(np.std(oos_rics, ddof=1))
        if math.isfinite(sd) and sd > 1e-12:
            icir_oos = float(np.mean(oos_rics) / sd)
    return {
        "ic_oos": ic_oos,
        "rank_ic_oos": rank_ic_oos,
        "icir_oos": icir_oos,
        "oos_bars": int(oos_n),
    }


def run_cross_sectional(
    panel: MarketPanel,
    *,
    expr: str | None = None,
    compiled: CompiledAlpha | None = None,
    score: np.ndarray | None = None,
    warmup: int | None = None,
    rebalance_every: int | None = None,
    top_q: float = 0.20,
    hold_q: float = 0.35,
    min_names: int = 2,
    max_names: int = 30,
    weight_mode: str = "equal",
    fee_bps: float | None = None,
    n_trials: int = 1,
    strict_dsr: bool = True,
    dsr_min: float = 0.95,
    min_bars: int = 60,
) -> CrossSectionalReport:
    """在 2D MarketPanel 上运行带换手缓冲带与完整统计审计的横截面排序组合回测。"""
    t_len = len(panel.timestamps)
    n_sym = len(panel.symbols)
    if t_len < max(20, int(min_bars)) or n_sym < max(2, int(min_names)):
        crit = classify_critique(passed=False, reasons=["insufficient_bars"], bars=t_len, min_bars=min_bars)
        return CrossSectionalReport(
            passed=False,
            critique_code=crit["critique_code"],
            critique_zh=crit["critique_zh"],
            reasons=["insufficient_bars"],
            metrics={"bars": t_len, "symbols_n": n_sym, "eval_mode": "cross_sectional"},
        )

    dsl_meta: dict[str, Any] = {}
    if expr is not None:
        compiled = compile_alpha_dsl(expr)
    if compiled is not None:
        if score is not None:
            score_mat = np.asarray(score, dtype=float)
            if score_mat.shape != (t_len, n_sym):
                raise ValueError(f"score shape {score_mat.shape} != panel shape {(t_len, n_sym)}")
        else:
            score_mat = compiled.evaluate(panel.arrays)
        warm = (
            max(compiled.warmup_bars, max(0, int(warmup)))
            if warmup is not None
            else compiled.warmup_bars
        )
        dsl_meta = {
            "expr": compiled.expr,
            "canonical_expr": compiled.canonical_expr,
            "ast_hash": compiled.ast_hash,
            "complexity": compiled.complexity,
            "uses_cross_section": compiled.uses_cross_section,
        }
    elif score is not None:
        score_mat = np.asarray(score, dtype=float)
        if score_mat.shape != (t_len, n_sym):
            raise ValueError(f"score shape {score_mat.shape} != panel shape {(t_len, n_sym)}")
        warm = max(0, int(warmup)) if warmup is not None else 0
    else:
        raise ValueError("必须提供 expr、compiled 或 score 之一。")

    allow_short = sleeve_allows_short(panel.sleeve_id)
    rebal = (
        max(1, int(rebalance_every))
        if rebalance_every is not None
        else (24 if panel.timeframe.startswith("1h") else 5)
    )
    sleeve = SLEEVE_BY_ID.get(panel.sleeve_id)
    eff_fee = float(fee_bps) if fee_bps is not None else (float(sleeve.fee_bps) if sleeve else 5.0)
    ppy = float(panel.periods_per_year)

    close_m = panel.arrays["close"]
    asset_ret = np.zeros((t_len, n_sym), dtype=float)
    if t_len > 1:
        prev_c = close_m[:-1]
        curr_c = close_m[1:]
        valid = np.isfinite(prev_c) & np.isfinite(curr_c) & (prev_c > 0.0) & (curr_c > 0.0)
        safe_prev = np.where(valid, prev_c, 1.0)
        asset_ret[1:] = np.where(valid, (curr_c - prev_c) / safe_prev, 0.0)

    vol20 = _causal_vol20(asset_ret, window=20)

    sim = _simulate_cross_sectional(
        asset_ret=asset_ret,
        score_mat=score_mat,
        tradable_mask=panel.tradable_mask,
        vol20=vol20,
        warm=warm,
        rebalance_every=rebal,
        top_q=top_q,
        hold_q=hold_q,
        min_names=min_names,
        max_names=max_names,
        allow_short=allow_short,
        weight_mode=weight_mode,
        fee_bps=eff_fee,
    )

    # 同池等权基准（严格因果：t 期收益取 t-1 期可交易标的平均）
    bench_rets = np.zeros(t_len, dtype=float)
    for t in range(1, t_len):
        m = panel.tradable_mask[t - 1] & panel.tradable_mask[t]
        if np.any(m):
            bench_rets[t] = float(np.mean(asset_ret[t, m]))
    bench_equity = np.cumprod(1.0 + bench_rets)

    net_rets = sim["net_rets"]
    gross_rets = sim["gross_rets"]
    equity = sim["equity"]
    equity_gross = sim["equity_gross"]
    turnovers = sim["turnovers"]
    pos_counts = sim["pos_counts"]

    sharpe = float(_sharpe(net_rets, ppy))
    sharpe_gross = float(_sharpe(gross_rets, ppy))
    bench_sharpe = float(_sharpe(bench_rets, ppy))
    excess_sharpe = sharpe - bench_sharpe
    total_return = float(equity[-1] - 1.0) if len(equity) else 0.0
    total_return_gross = float(equity_gross[-1] - 1.0) if len(equity_gross) else 0.0
    bench_return = float(bench_equity[-1] - 1.0) if len(bench_equity) else 0.0
    cost_drag = float(total_return_gross - total_return)
    turnover_mean = float(np.mean(turnovers)) if len(turnovers) else 0.0
    max_dd = float(_max_drawdown(equity))

    test_len = min(t_len, max(40, t_len // 5))
    test_sharpe = float(_sharpe(net_rets[-test_len:], ppy))
    bench_test_sharpe = float(_sharpe(bench_rets[-test_len:], ppy))
    holdout_beat = test_sharpe > bench_test_sharpe

    # 2x 摩擦压力测试
    stress_fee = stress_fee_bps_for(eff_fee, panel.sleeve_id)
    sim_stress = _simulate_cross_sectional(
        asset_ret=asset_ret,
        score_mat=score_mat,
        tradable_mask=panel.tradable_mask,
        vol20=vol20,
        warm=warm,
        rebalance_every=rebal,
        top_q=top_q,
        hold_q=hold_q,
        min_names=min_names,
        max_names=max_names,
        allow_short=allow_short,
        weight_mode=weight_mode,
        fee_bps=stress_fee,
    )
    stress_sharpe = float(_sharpe(sim_stress["net_rets"], ppy))
    stress_return = float(sim_stress["equity"][-1] - 1.0) if len(sim_stress["equity"]) else 0.0
    stress_dd = float(_max_drawdown(sim_stress["equity"]))
    stress_passed = bool(stress_sharpe > 0.0 and stress_return > -0.05)

    # DSR + 横截面 RankIC/ICIR + 严格因果分环境归因
    dsr_info = deflated_sharpe_ratio(net_rets, n_trials=n_trials, periods_per_year=ppy)
    ic_info = _cross_sectional_ic(score_mat, asset_ret, panel.tradable_mask, warm=warm, min_names=min_names)
    regime_info = causal_regime_attribution(bench_equity, net_rets, periods_per_year=ppy)

    reasons: list[str] = []
    if excess_sharpe <= 0.0:
        reasons.append("did_not_beat_incumbent")
    if not holdout_beat:
        reasons.append("holdout_did_not_beat_incumbent")
    if turnover_mean > 0.6:
        reasons.append("turnover_too_high")
    if max_dd > 0.45:
        reasons.append("drawdown_too_high")
    if strict_dsr:
        if dsr_info["dsr"] < float(dsr_min):
            reasons.append("overfit_dsr")
        if not stress_passed:
            reasons.append("cost_killed")
        if ic_info["rank_ic_oos"] <= 0.0:
            reasons.append("no_ic")
        if regime_info["regime_narrow"]:
            reasons.append("regime_narrow")

    passed = len(reasons) == 0
    critique = classify_critique(
        passed=passed,
        reasons=reasons,
        bars=t_len,
        min_bars=min_bars,
        dsr=dsr_info["dsr"],
        dsr_min=dsr_min,
        rank_ic_oos=ic_info["rank_ic_oos"],
        oos_bars=ic_info["oos_bars"],
        stress_passed=stress_passed,
        regime_narrow=regime_info["regime_narrow"],
        turnover=turnover_mean,
        max_drawdown=max_dd,
        excess_sharpe=excess_sharpe,
        holdout_beat=holdout_beat,
        strict_dsr=strict_dsr,
    )

    validation = {
        "dsr": dsr_info["dsr"],
        "dsr_detail": dsr_info,
        "ic_oos": ic_info["ic_oos"],
        "rank_ic_oos": ic_info["rank_ic_oos"],
        "icir_oos": ic_info["icir_oos"],
        "oos_bars": ic_info["oos_bars"],
        "stress_fee_bps": float(stress_fee),
        "stress_2x_sharpe": stress_sharpe,
        "stress_2x_return": stress_return,
        "stress_2x_max_drawdown": stress_dd,
        "stress_passed": stress_passed,
        "regime_breakdown": {
            "bull": regime_info["bull"],
            "bear": regime_info["bear"],
            "chop": regime_info["chop"],
        },
        "regime_narrow": regime_info["regime_narrow"],
        "critique_code": critique["critique_code"],
        "critique_zh": critique["critique_zh"],
    }

    eq_curve = downsample_equity(equity)
    metrics: dict[str, Any] = {
        **dsl_meta,
        "eval_mode": "cross_sectional",
        "sleeve_id": panel.sleeve_id,
        "timeframe": panel.timeframe,
        "symbols_n": n_sym,
        "bar_count": t_len,
        "as_of": panel.as_of,
        "allow_short": allow_short,
        "periods_per_year": ppy,
        "vwap_native_ratio": float(panel.vwap_native_ratio),
        "vwap_source": str(panel.vwap_source),
        "rebalance_every": rebal,
        "top_q": float(top_q),
        "hold_q": float(hold_q),
        "weight_mode": weight_mode,
        "fee_bps": eff_fee,
        "sharpe": sharpe,
        "sharpe_gross": sharpe_gross,
        "benchmark_sharpe": bench_sharpe,
        "excess_sharpe": excess_sharpe,
        "total_return": total_return,
        "total_return_gross": total_return_gross,
        "benchmark_return": bench_return,
        "cost_drag": cost_drag,
        "turnover": turnover_mean,
        "max_drawdown": max_dd,
        "test_sharpe": test_sharpe,
        "benchmark_test_sharpe": bench_test_sharpe,
        "avg_positions": float(np.mean(pos_counts)) if pos_counts else 0.0,
        "purge_bars": max(1, int(warm)),
        "embargo_bars": 1,
        "execution": "next_bar_close",
        "look_ahead": False,
        "sentiment_used": False,
        "execution_clock": {
            "backtest": "next_bar_close",
            "paper": "next_bar_open_plus_costs",
        },
        "equity_curve": eq_curve,
        "benchmark_equity_curve": downsample_equity(bench_equity),
    }
    apply_validation_metrics(metrics, validation)

    return CrossSectionalReport(
        passed=passed,
        critique_code=critique["critique_code"],
        critique_zh=critique["critique_zh"],
        metrics=metrics,
        equity_curve=eq_curve,
        returns=net_rets,
        daily_positions_n=pos_counts,
        reasons=reasons,
        target_weights=sim["target_weights"],
    )
