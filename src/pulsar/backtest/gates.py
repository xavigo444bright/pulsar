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
    run_signal,
    walk_forward,
)
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec, is_catalog_horse, signal_from_spec, warmup_bars
from pulsar.research.rsi.indicators import rsi as rsi_indicator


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
) -> GateReport:
    arrays = bars_to_arrays(bars)
    close = arrays["close"]
    reasons: list[str] = []
    if len(close) < 200:
        return GateReport(False, ["insufficient_bars"], {"bars": len(close)})
    if not is_catalog_horse(spec) and spec.kind != "noise":
        reasons.append("not_catalog_horse")

    signal = signal_from_spec(spec)(arrays)
    base_signal = signal_from_spec(baseline_spec)(arrays)
    result = run_signal(close, signal, fee_bps)
    baseline = run_signal(close, base_signal, fee_bps)
    warm = max(warmup_bars(spec), warmup_bars(baseline_spec))
    folds = walk_forward(close, signal, fee_bps, folds=3, warmup_bars=warm, embargo_bars=1)
    base_folds = walk_forward(close, base_signal, fee_bps, folds=3, warmup_bars=warm, embargo_bars=1)
    fold_wins = 0
    for (cand, _, _), (base, _, _) in zip(folds, base_folds, strict=False):
        if cand.sharpe > base.sharpe:
            fold_wins += 1
    test_len = max(80, len(close) // 5)
    test = run_signal(close[-test_len:], signal[-test_len:], fee_bps)
    base_test = run_signal(close[-test_len:], base_signal[-test_len:], fee_bps)

    excess = result.sharpe - baseline.sharpe
    try:
        rsi_period = max(2, int(spec.params.get("period", 14)))
    except (TypeError, ValueError):
        rsi_period = 14
    rsi_series = rsi_indicator(close, rsi_period)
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
        return GateReport(True, [reason], metrics)

    if spec.kind == "noise" or reasons:
        reasons.append("rejected_family_or_noise")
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
    return GateReport(passed=len(reasons) == 0, reasons=reasons, metrics=metrics)


def evaluate_factor_on_names(
    spec: FactorSpec,
    bars_by_symbol: dict[str, list[Bar]],
    fee_bps: float,
    baseline_spec: FactorSpec,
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
        report = evaluate_factor(spec, bars, fee_bps, baseline_spec)
        report.metrics["selection_symbols"] = [symbol]
        report.metrics["selection_n"] = 1
        return report

    cand_by_day: dict[date, list[float]] = {}
    base_by_day: dict[date, list[float]] = {}
    turn_by_day: dict[date, list[float]] = {}
    per_name: list[dict[str, Any]] = []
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
        result = run_signal(close, signal, fee_bps)
        baseline = run_signal(close, base_signal, fee_bps)
        turnover = np.abs(np.diff(result.pos, prepend=0.0))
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
            base_by_day.setdefault(day, []).append(float(baseline.returns[i]))
            turn_by_day.setdefault(day, []).append(float(turnover[i] if i < len(turnover) else 0.0))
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
    base = np.array([float(np.mean(base_by_day[day])) for day in days], dtype=float)
    turn = np.array([float(np.mean(turn_by_day[day])) for day in days], dtype=float)
    equity = np.cumprod(1.0 + cand)
    equity_base = np.cumprod(1.0 + base)
    sharpe = float(_sharpe(cand))
    baseline_sharpe = float(_sharpe(base))
    excess = sharpe - baseline_sharpe
    test_len = max(80, len(cand) // 5)
    test_sharpe = float(_sharpe(cand[-test_len:]))
    base_test_sharpe = float(_sharpe(base[-test_len:]))
    fold_wins = 0
    cand_folds = _split_returns(cand)
    base_folds = _split_returns(base)
    for left, right in zip(cand_folds, base_folds, strict=False):
        if float(_sharpe(left)) > float(_sharpe(right)):
            fold_wins += 1
    reasons: list[str] = []
    if not is_catalog_horse(spec) and spec.kind != "noise":
        reasons.append("not_catalog_horse")
    metrics = {
        "sharpe": sharpe,
        "baseline_sharpe": baseline_sharpe,
        "excess_sharpe": excess,
        "turnover": float(turn.mean()) if len(turn) else 0.0,
        "max_drawdown": float(_max_drawdown(equity)),
        "trades": int(np.sum(turn > 1e-12)),
        "fold_wins": fold_wins,
        "folds": len(cand_folds),
        "fold_sharpes": [float(_sharpe(item)) for item in cand_folds],
        "test_sharpe": test_sharpe,
        "baseline_test_sharpe": base_test_sharpe,
        "total_return": float(equity[-1] - 1.0) if len(equity) else 0.0,
        "total_return_gross": float(np.cumprod(1.0 + cand)[-1] - 1.0) if len(cand) else 0.0,
        "sharpe_gross": sharpe,
        "cost_drag": 0.0,
        "wf_kind": "slice_diagnostics",
        "holdout_kind": "later_period",
        "purge_bars": max(warmup_bars(spec), warmup_bars(baseline_spec)),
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
        return GateReport(True, [reason], metrics)
    if spec.kind == "noise" or reasons:
        reasons.append("rejected_family_or_noise")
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
    if float(metrics["turnover"]) > 0.6:
        reasons.append("turnover_too_high")
    if float(metrics["max_drawdown"]) > 0.45:
        reasons.append("drawdown_too_high")
    if spec.complexity > 6:
        reasons.append("too_complex")
    return GateReport(passed=len(reasons) == 0, reasons=reasons, metrics=metrics)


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
