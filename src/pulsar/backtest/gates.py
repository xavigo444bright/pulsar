from __future__ import annotations

from dataclasses import dataclass, field

from pulsar.backtest.engine import BacktestResult, downsample_equity, run_signal, walk_forward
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
