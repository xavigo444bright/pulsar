from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import numpy as np

from pulsar.backtest.engine import (
    BacktestResult,
    _max_drawdown,
    _sharpe,
    downsample_equity,
    periods_for_sleeve,
    run_signal,
    sleeve_allows_short,
    walk_forward,
)
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec, is_catalog_horse, signal_from_spec, warmup_bars
from pulsar.research.rsi.indicators import rsi as rsi_indicator
from pulsar.research.validation import (
    apply_validation_metrics,
    causal_regime_attribution,
    classify_critique,
    deflated_sharpe_ratio,
    oos_information_coefficient,
    stress_fee_bps_for,
    validate_strategy,
)


@dataclass
class GateReport:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def evaluate_factor(
    spec: FactorSpec,
    bars: list[Bar],
    fee_bps: float,
    baseline_spec: FactorSpec,
    *,
    sleeve_id: str | None = None,
    periods_per_year: float | None = None,
    allow_short: bool | None = None,
    n_trials: int = 1,
    score: np.ndarray | None = None,
    signal_override: np.ndarray | None = None,
    warmup_override: int | None = None,
    strict_dsr: bool = False,
    dsr_min: float = 0.95,
) -> GateReport:
    arrays = bars_to_arrays(bars)
    close = arrays["close"]
    reasons: list[str] = []
    if len(close) < 200:
        return GateReport(False, ["insufficient_bars"], {"bars": len(close)})
    override_sig: np.ndarray | None = None
    if signal_override is not None:
        override_sig = np.asarray(signal_override, dtype=float).ravel()
        if len(override_sig) != len(close):
            raise ValueError(f"signal_override 长度 {len(override_sig)} 与 K 线长度 {len(close)} 不一致。")
    ml_override_allowed = (
        override_sig is not None
        and bool(np.all(np.isfinite(override_sig)))
        and (spec.kind == "ml_rolling" or spec.family == "dsl")
    )
    if not is_catalog_horse(spec) and spec.kind != "noise" and not ml_override_allowed:
        reasons.append("not_catalog_horse")

    resolved_allow_short = sleeve_allows_short(sleeve_id) if allow_short is None else bool(allow_short)
    resolved_periods = (
        float(periods_per_year) if periods_per_year is not None else periods_for_sleeve(sleeve_id)
    )

    if override_sig is not None:
        signal = np.where(np.isfinite(override_sig), override_sig, 0.0)
    elif spec.kind == "ml_rolling":
        return GateReport(False, ["not_catalog_horse"], {"bars": len(close), "factor_id": spec.id})
    else:
        signal = signal_from_spec(spec)(arrays)
    base_signal = signal_from_spec(baseline_spec)(arrays)
    result = run_signal(
        close,
        signal,
        fee_bps,
        periods_per_year=resolved_periods,
        allow_short=resolved_allow_short,
    )
    baseline = run_signal(
        close,
        base_signal,
        fee_bps,
        periods_per_year=resolved_periods,
        allow_short=resolved_allow_short,
    )
    warm = max(warmup_bars(spec), warmup_bars(baseline_spec))
    if warmup_override is not None:
        warm = max(warm, max(0, int(warmup_override)))
    folds = walk_forward(
        close,
        signal,
        fee_bps,
        folds=3,
        periods_per_year=resolved_periods,
        warmup_bars=warm,
        embargo_bars=1,
        allow_short=resolved_allow_short,
    )
    base_folds = walk_forward(
        close,
        base_signal,
        fee_bps,
        folds=3,
        periods_per_year=resolved_periods,
        warmup_bars=warm,
        embargo_bars=1,
        allow_short=resolved_allow_short,
    )
    fold_wins = 0
    for (cand, _, _), (base, _, _) in zip(folds, base_folds, strict=False):
        if cand.sharpe > base.sharpe:
            fold_wins += 1
    test_len = max(80, len(close) // 5)
    test = run_signal(
        close[-test_len:],
        signal[-test_len:],
        fee_bps,
        periods_per_year=resolved_periods,
        allow_short=resolved_allow_short,
    )
    base_test = run_signal(
        close[-test_len:],
        base_signal[-test_len:],
        fee_bps,
        periods_per_year=resolved_periods,
        allow_short=resolved_allow_short,
    )

    excess = result.sharpe - baseline.sharpe
    try:
        rsi_period = max(2, int(spec.params.get("period", 14)))
    except (TypeError, ValueError):
        rsi_period = 14
    rsi_series = rsi_indicator(close, rsi_period)
    validation = validate_strategy(
        close,
        signal,
        result.returns,
        fee_bps=fee_bps,
        sleeve_id=sleeve_id,
        periods_per_year=resolved_periods,
        allow_short=resolved_allow_short,
        n_trials=n_trials,
        score=score,
        warmup=warm,
        dsr_min=dsr_min,
        turnover=result.turnover,
        max_drawdown=result.max_drawdown,
        excess_sharpe=excess,
        holdout_beat=test.sharpe > base_test.sharpe,
        strict_dsr=strict_dsr,
    )
    metrics = {
        "sharpe": result.sharpe,
        "baseline_sharpe": baseline.sharpe,
        "excess_sharpe": excess,
        "turnover": result.turnover,
        "max_drawdown": result.max_drawdown,
        "trades": result.trades,
        "fold_wins": fold_wins,
        "folds": len(folds),
        "fold_sharpes": [float(item[0].sharpe) for item in folds],
        "test_sharpe": test.sharpe,
        "baseline_test_sharpe": base_test.sharpe,
        "total_return": float(result.equity[-1] - 1.0) if len(result.equity) else 0.0,
        "total_return_gross": float(result.equity_gross[-1] - 1.0) if len(result.equity_gross) else 0.0,
        "sharpe_gross": result.sharpe_gross,
        "cost_drag": result.cost_drag,
        "allow_short": resolved_allow_short,
        "periods_per_year": resolved_periods,
        "wf_kind": "slice_diagnostics",
        "holdout_kind": "later_period",
        "purge_bars": warm,
        "embargo_bars": 1,
        "execution": "next_bar_close",
        "complexity": spec.complexity,
        "factor_id": spec.id,
        "is_baseline": spec.id == baseline_spec.id,
        "incumbent_id": baseline_spec.id,
        "rsi_last": float(rsi_series[-1]) if len(rsi_series) else None,
        "rsi_period": rsi_period,
        "oversold": spec.params.get("oversold"),
        "overbought": spec.params.get("overbought"),
        "bar_count": int(len(close)),
        "first_close": float(close[0]),
        "last_close": float(close[-1]),
        "first_ts": bars[0].ts.isoformat() if bars else None,
        "last_ts": bars[-1].ts.isoformat() if bars else None,
        "equity_curve": downsample_equity(result.equity),
        "baseline_equity_curve": downsample_equity(baseline.equity),
    }

    if spec.id == baseline_spec.id:
        reason = "baseline_reference" if baseline_spec.id == BASELINE_ID else "champion_reference"
        critique = classify_critique(
            passed=True,
            reasons=[reason],
            bars=len(close),
            dsr=validation["dsr"],
            dsr_min=dsr_min,
            rank_ic_oos=validation["rank_ic_oos"],
            oos_bars=validation["oos_bars"],
            stress_passed=validation["stress_passed"],
            regime_narrow=validation["regime_narrow"],
            turnover=result.turnover,
            max_drawdown=result.max_drawdown,
            excess_sharpe=excess,
            holdout_beat=True,
            strict_dsr=False,
        )
        validation["critique_code"] = critique["critique_code"]
        validation["critique_zh"] = critique["critique_zh"]
        apply_validation_metrics(metrics, validation)
        return GateReport(True, [reason], metrics)

    if spec.kind == "noise" or reasons:
        reasons.append("rejected_family_or_noise")
        critique = classify_critique(
            passed=False,
            reasons=reasons,
            bars=len(close),
            dsr=validation["dsr"],
            dsr_min=dsr_min,
            rank_ic_oos=validation["rank_ic_oos"],
            oos_bars=validation["oos_bars"],
            stress_passed=validation["stress_passed"],
            regime_narrow=validation["regime_narrow"],
            turnover=result.turnover,
            max_drawdown=result.max_drawdown,
            excess_sharpe=excess,
            holdout_beat=test.sharpe > base_test.sharpe,
            strict_dsr=strict_dsr,
        )
        validation["critique_code"] = critique["critique_code"]
        validation["critique_zh"] = critique["critique_zh"]
        apply_validation_metrics(metrics, validation)
        return GateReport(False, reasons, metrics)

    if excess <= 0:
        reasons.append(
            "did_not_beat_rsi14_baseline" if baseline_spec.id == BASELINE_ID else "did_not_beat_incumbent"
        )
    if test.sharpe <= base_test.sharpe:
        reasons.append(
            "holdout_did_not_beat_baseline"
            if baseline_spec.id == BASELINE_ID
            else "holdout_did_not_beat_incumbent"
        )
    if fold_wins < max(1, len(folds) // 2 + (1 if len(folds) else 0) - 1):
        # majority of folds must beat baseline
        if fold_wins * 2 < len(folds):
            reasons.append("walk_forward_majority_failed")
    if result.turnover > 0.6:
        reasons.append("turnover_too_high")
    if result.max_drawdown > 0.45:
        reasons.append("drawdown_too_high")
    if spec.complexity > 6:
        reasons.append("too_complex")
    if strict_dsr:
        if validation["dsr"] < dsr_min:
            reasons.append("overfit_dsr")
        if not validation["stress_passed"]:
            reasons.append("cost_killed")
        if validation["rank_ic_oos"] <= 0.0:
            reasons.append("no_ic")
        if validation["regime_narrow"]:
            reasons.append("regime_narrow")

    passed = len(reasons) == 0
    critique = classify_critique(
        passed=passed,
        reasons=reasons,
        bars=len(close),
        dsr=validation["dsr"],
        dsr_min=dsr_min,
        rank_ic_oos=validation["rank_ic_oos"],
        oos_bars=validation["oos_bars"],
        stress_passed=validation["stress_passed"],
        regime_narrow=validation["regime_narrow"],
        turnover=result.turnover,
        max_drawdown=result.max_drawdown,
        excess_sharpe=excess,
        holdout_beat=test.sharpe > base_test.sharpe,
        strict_dsr=strict_dsr,
    )
    validation["critique_code"] = critique["critique_code"]
    validation["critique_zh"] = critique["critique_zh"]
    apply_validation_metrics(metrics, validation)
    return GateReport(passed=passed, reasons=reasons, metrics=metrics)


def evaluate_factor_on_names(
    spec: FactorSpec,
    bars_by_symbol: dict[str, list[Bar]],
    fee_bps: float,
    baseline_spec: FactorSpec,
    *,
    sleeve_id: str | None = None,
    periods_per_year: float | None = None,
    allow_short: bool | None = None,
    n_trials: int = 1,
    strict_dsr: bool = False,
    dsr_min: float = 0.95,
) -> GateReport:
    """Judge one factor on a basket of names. One name falls through to evaluate_factor."""

    packed = {
        str(symbol): list(bars)
        for symbol, bars in (bars_by_symbol or {}).items()
        if str(symbol) and bars and len(bars) >= 200
    }
    if not packed:
        n = sum(len(bars or []) for bars in (bars_by_symbol or {}).values())
        return GateReport(False, ["insufficient_bars"], {"bars": n, "selection_n": 0})
    if len(packed) == 1:
        symbol, bars = next(iter(packed.items()))
        report = evaluate_factor(
            spec,
            bars,
            fee_bps,
            baseline_spec,
            sleeve_id=sleeve_id,
            periods_per_year=periods_per_year,
            allow_short=allow_short,
            n_trials=n_trials,
            strict_dsr=strict_dsr,
            dsr_min=dsr_min,
        )
        report.metrics["selection_symbols"] = [symbol]
        report.metrics["selection_n"] = 1
        return report

    resolved_allow_short = sleeve_allows_short(sleeve_id) if allow_short is None else bool(allow_short)
    resolved_periods = (
        float(periods_per_year)
        if periods_per_year is not None
        else periods_for_sleeve(sleeve_id, "1d")
    )
    stress_fee = stress_fee_bps_for(fee_bps, sleeve_id)
    warm = max(warmup_bars(spec), warmup_bars(baseline_spec))

    cand_by_day: dict[date, list[float]] = {}
    cand_gross_by_day: dict[date, list[float]] = {}
    stress_by_day: dict[date, list[float]] = {}
    base_by_day: dict[date, list[float]] = {}
    turn_by_day: dict[date, list[float]] = {}
    mkt_by_day: dict[date, list[float]] = {}
    per_name: list[dict[str, Any]] = []
    ic_rows: list[dict[str, Any]] = []
    first_ts = None
    last_ts = None
    rsi_last = None
    rsi_period = 14
    try:
        rsi_period = max(2, int(spec.params.get("period", 14)))
    except (TypeError, ValueError):
        rsi_period = 14
    for symbol, bars in packed.items():
        arrays = bars_to_arrays(bars)
        close = arrays["close"]
        signal = signal_from_spec(spec)(arrays)
        base_signal = signal_from_spec(baseline_spec)(arrays)
        result = run_signal(
            close,
            signal,
            fee_bps,
            periods_per_year=resolved_periods,
            allow_short=resolved_allow_short,
        )
        baseline = run_signal(
            close,
            base_signal,
            fee_bps,
            periods_per_year=resolved_periods,
            allow_short=resolved_allow_short,
        )
        stressed = run_signal(
            close,
            signal,
            stress_fee,
            periods_per_year=resolved_periods,
            allow_short=resolved_allow_short,
        )
        ic_rows.append(oos_information_coefficient(signal, close, warmup=warm))
        turnover = np.abs(np.diff(result.pos, prepend=0.0))
        px_ret = np.zeros(len(close), dtype=float)
        if len(close) > 1:
            prev_c = close[:-1]
            safe_prev = np.where(prev_c == 0.0, 1.0, prev_c)
            px_ret[1:] = np.where(prev_c == 0.0, 0.0, (close[1:] - prev_c) / safe_prev)
        per_name.append(
            {
                "symbol": symbol,
                "sharpe": float(result.sharpe),
                "baseline_sharpe": float(baseline.sharpe),
                "excess_sharpe": float(result.sharpe - baseline.sharpe),
                "bars": int(len(close)),
            }
        )
        if rsi_last is None:
            series = rsi_indicator(close, rsi_period)
            if len(series):
                rsi_last = float(series[-1])
        for i, bar in enumerate(bars):
            day = _bar_key(bar)
            if day is None:
                continue
            cand_by_day.setdefault(day, []).append(float(result.returns[i]))
            cand_gross_by_day.setdefault(day, []).append(float(result.returns_gross[i]))
            stress_by_day.setdefault(day, []).append(float(stressed.returns[i]))
            base_by_day.setdefault(day, []).append(float(baseline.returns[i]))
            turn_by_day.setdefault(day, []).append(float(turnover[i] if i < len(turnover) else 0.0))
            mkt_by_day.setdefault(day, []).append(float(px_ret[i]))
            ts = getattr(bar, "ts", None)
            if ts is not None:
                if first_ts is None or ts < first_ts:
                    first_ts = ts
                if last_ts is None or ts > last_ts:
                    last_ts = ts
    days = sorted(cand_by_day)
    if len(days) < 200:
        return GateReport(
            False,
            ["insufficient_bars"],
            {"bars": len(days), "selection_n": len(packed), "per_name": per_name},
        )
    cand = np.array([float(np.mean(cand_by_day[day])) for day in days], dtype=float)
    cand_gross = np.array([float(np.mean(cand_gross_by_day[day])) for day in days], dtype=float)
    cand_stress = np.array([float(np.mean(stress_by_day[day])) for day in days], dtype=float)
    base = np.array([float(np.mean(base_by_day[day])) for day in days], dtype=float)
    turn = np.array([float(np.mean(turn_by_day[day])) for day in days], dtype=float)
    mkt_ret = np.array([float(np.mean(mkt_by_day[day])) for day in days], dtype=float)

    equity = np.cumprod(1.0 + cand)
    equity_gross = np.cumprod(1.0 + cand_gross)
    equity_stress = np.cumprod(1.0 + cand_stress)
    equity_base = np.cumprod(1.0 + base)

    total_return = float(equity[-1] - 1.0) if len(equity) else 0.0
    total_return_gross = float(equity_gross[-1] - 1.0) if len(equity_gross) else 0.0
    sharpe = float(_sharpe(cand, resolved_periods))
    sharpe_gross = float(_sharpe(cand_gross, resolved_periods))
    cost_drag = float(total_return_gross - total_return)

    baseline_sharpe = float(_sharpe(base, resolved_periods))
    excess = sharpe - baseline_sharpe
    test_len = max(80, len(cand) // 5)
    test_sharpe = float(_sharpe(cand[-test_len:], resolved_periods))
    base_test_sharpe = float(_sharpe(base[-test_len:], resolved_periods))
    fold_wins = 0
    cand_folds = _split_returns(cand)
    base_folds = _split_returns(base)
    for left, right in zip(cand_folds, base_folds, strict=False):
        if float(_sharpe(left, resolved_periods)) > float(_sharpe(right, resolved_periods)):
            fold_wins += 1

    dsr_info = deflated_sharpe_ratio(cand, n_trials=n_trials, periods_per_year=resolved_periods)
    ic_oos = float(np.mean([row["ic_oos"] for row in ic_rows])) if ic_rows else 0.0
    rank_ic_oos = float(np.mean([row["rank_ic_oos"] for row in ic_rows])) if ic_rows else 0.0
    icir_oos = float(np.mean([row["icir_oos"] for row in ic_rows])) if ic_rows else 0.0
    oos_bars = int(round(float(np.mean([row["oos_bars"] for row in ic_rows])))) if ic_rows else 0
    stress_2x_sharpe = float(_sharpe(cand_stress, resolved_periods))
    stress_2x_return = float(equity_stress[-1] - 1.0) if len(equity_stress) else 0.0
    stress_2x_max_drawdown = float(_max_drawdown(equity_stress))
    stress_passed = bool(stress_2x_sharpe > 0.0 and stress_2x_return > -0.05)
    bench_close = np.cumprod(1.0 + mkt_ret)
    regime_info = causal_regime_attribution(bench_close, cand, periods_per_year=resolved_periods)
    validation = {
        "dsr": dsr_info["dsr"],
        "dsr_detail": dsr_info,
        "ic_oos": ic_oos,
        "rank_ic_oos": rank_ic_oos,
        "icir_oos": icir_oos,
        "oos_bars": oos_bars,
        "stress_fee_bps": float(stress_fee),
        "stress_2x_sharpe": stress_2x_sharpe,
        "stress_2x_return": stress_2x_return,
        "stress_2x_max_drawdown": stress_2x_max_drawdown,
        "stress_passed": stress_passed,
        "regime_breakdown": {
            "bull": regime_info["bull"],
            "bear": regime_info["bear"],
            "chop": regime_info["chop"],
        },
        "regime_narrow": regime_info["regime_narrow"],
        "critique_code": "passed",
        "critique_zh": "",
    }

    reasons: list[str] = []
    if not is_catalog_horse(spec) and spec.kind != "noise":
        reasons.append("not_catalog_horse")
    turnover_mean = float(turn.mean()) if len(turn) else 0.0
    max_dd = float(_max_drawdown(equity))
    metrics = {
        "sharpe": sharpe,
        "baseline_sharpe": baseline_sharpe,
        "excess_sharpe": excess,
        "turnover": turnover_mean,
        "max_drawdown": max_dd,
        "trades": int(np.sum(turn > 1e-12)),
        "fold_wins": fold_wins,
        "folds": len(cand_folds),
        "fold_sharpes": [float(_sharpe(item, resolved_periods)) for item in cand_folds],
        "test_sharpe": test_sharpe,
        "baseline_test_sharpe": base_test_sharpe,
        "total_return": total_return,
        "total_return_gross": total_return_gross,
        "sharpe_gross": sharpe_gross,
        "cost_drag": cost_drag,
        "allow_short": resolved_allow_short,
        "periods_per_year": resolved_periods,
        "wf_kind": "slice_diagnostics",
        "holdout_kind": "later_period",
        "purge_bars": warm,
        "embargo_bars": 1,
        "execution": "next_bar_close",
        "complexity": spec.complexity,
        "factor_id": spec.id,
        "is_baseline": spec.id == baseline_spec.id,
        "incumbent_id": baseline_spec.id,
        "rsi_last": rsi_last,
        "rsi_period": rsi_period,
        "oversold": spec.params.get("oversold"),
        "overbought": spec.params.get("overbought"),
        "bar_count": int(len(cand)),
        "first_close": None,
        "last_close": None,
        "first_ts": first_ts.isoformat() if hasattr(first_ts, "isoformat") else first_ts,
        "last_ts": last_ts.isoformat() if hasattr(last_ts, "isoformat") else last_ts,
        "equity_curve": downsample_equity(equity),
        "baseline_equity_curve": downsample_equity(equity_base),
        "selection_symbols": list(packed),
        "selection_n": len(packed),
        "per_name": per_name,
    }
    if spec.id == baseline_spec.id:
        reason = "baseline_reference" if baseline_spec.id == BASELINE_ID else "champion_reference"
        critique = classify_critique(
            passed=True,
            reasons=[reason],
            bars=len(cand),
            dsr=validation["dsr"],
            dsr_min=dsr_min,
            rank_ic_oos=validation["rank_ic_oos"],
            oos_bars=validation["oos_bars"],
            stress_passed=validation["stress_passed"],
            regime_narrow=validation["regime_narrow"],
            turnover=turnover_mean,
            max_drawdown=max_dd,
            excess_sharpe=excess,
            holdout_beat=True,
            strict_dsr=False,
        )
        validation["critique_code"] = critique["critique_code"]
        validation["critique_zh"] = critique["critique_zh"]
        apply_validation_metrics(metrics, validation)
        return GateReport(True, [reason], metrics)
    if spec.kind == "noise" or reasons:
        reasons.append("rejected_family_or_noise")
        critique = classify_critique(
            passed=False,
            reasons=reasons,
            bars=len(cand),
            dsr=validation["dsr"],
            dsr_min=dsr_min,
            rank_ic_oos=validation["rank_ic_oos"],
            oos_bars=validation["oos_bars"],
            stress_passed=validation["stress_passed"],
            regime_narrow=validation["regime_narrow"],
            turnover=turnover_mean,
            max_drawdown=max_dd,
            excess_sharpe=excess,
            holdout_beat=test_sharpe > base_test_sharpe,
            strict_dsr=strict_dsr,
        )
        validation["critique_code"] = critique["critique_code"]
        validation["critique_zh"] = critique["critique_zh"]
        apply_validation_metrics(metrics, validation)
        return GateReport(False, reasons, metrics)
    if excess <= 0:
        reasons.append(
            "did_not_beat_rsi14_baseline" if baseline_spec.id == BASELINE_ID else "did_not_beat_incumbent"
        )
    if test_sharpe <= base_test_sharpe:
        reasons.append(
            "holdout_did_not_beat_baseline"
            if baseline_spec.id == BASELINE_ID
            else "holdout_did_not_beat_incumbent"
        )
    if fold_wins * 2 < len(cand_folds):
        reasons.append("walk_forward_majority_failed")
    if turnover_mean > 0.6:
        reasons.append("turnover_too_high")
    if max_dd > 0.45:
        reasons.append("drawdown_too_high")
    if spec.complexity > 6:
        reasons.append("too_complex")
    if strict_dsr:
        if validation["dsr"] < dsr_min:
            reasons.append("overfit_dsr")
        if not validation["stress_passed"]:
            reasons.append("cost_killed")
        if validation["rank_ic_oos"] <= 0.0:
            reasons.append("no_ic")
        if validation["regime_narrow"]:
            reasons.append("regime_narrow")
    passed = len(reasons) == 0
    critique = classify_critique(
        passed=passed,
        reasons=reasons,
        bars=len(cand),
        dsr=validation["dsr"],
        dsr_min=dsr_min,
        rank_ic_oos=validation["rank_ic_oos"],
        oos_bars=validation["oos_bars"],
        stress_passed=validation["stress_passed"],
        regime_narrow=validation["regime_narrow"],
        turnover=turnover_mean,
        max_drawdown=max_dd,
        excess_sharpe=excess,
        holdout_beat=test_sharpe > base_test_sharpe,
        strict_dsr=strict_dsr,
    )
    validation["critique_code"] = critique["critique_code"]
    validation["critique_zh"] = critique["critique_zh"]
    apply_validation_metrics(metrics, validation)
    return GateReport(passed=passed, reasons=reasons, metrics=metrics)


def _bar_key(bar: Bar) -> date | None:
    ts = getattr(bar, "ts", None)
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts.date()
    if isinstance(ts, date):
        return ts
    if hasattr(ts, "date"):
        try:
            return ts.date()
        except Exception:  # noqa: BLE001
            return None
    return None


def _split_returns(returns: np.ndarray, folds: int = 3) -> list[np.ndarray]:
    n = len(returns)
    if n < folds * 20:
        return [returns]
    size = n // folds
    out: list[np.ndarray] = []
    start = 0
    for i in range(folds):
        end = n if i == folds - 1 else start + size
        out.append(returns[start:end])
        start = end
    return out


def fragility(
    primary: GateReport, secondary: GateReport, disaster_sharpe: float = -0.5
) -> GateReport:
    """Legacy two-market note. Do not use as a promotion blocker; see fragility_diagnostic."""
    note = fragility_diagnostic({"primary": primary, "secondary": secondary}, disaster_sharpe)
    merged = {**primary.metrics, "fragility": note}
    return GateReport(primary.passed, list(primary.reasons), merged)


def fragility_diagnostic(
    reports: dict[str, GateReport], disaster_sharpe: float = -0.5
) -> dict:
    """Cross-sleeve Sharpe comparison. Diagnostic only — never fails a promotion."""
    by_sleeve: dict[str, dict] = {}
    for sleeve_id, report in reports.items():
        sharpe = float(report.metrics.get("sharpe", 0.0))
        by_sleeve[sleeve_id] = {
            "sharpe": sharpe,
            "passed": report.passed,
            "disaster": sharpe < disaster_sharpe,
        }
    pairs: list[str] = []
    items = list(reports.items())
    for i, (left_id, left) in enumerate(items):
        for right_id, right in items[i + 1 :]:
            left_s = float(left.metrics.get("sharpe", 0.0))
            right_s = float(right.metrics.get("sharpe", 0.0))
            if (left_s >= 0 and right_s < disaster_sharpe) or (right_s >= 0 and left_s < disaster_sharpe):
                pairs.append(f"{left_id}|{right_id}")
    return {"fragile_pairs": pairs, "by_sleeve": by_sleeve}
