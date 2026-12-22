"""Per-asteroid walk-forward. Does not place fills or change promotions."""

from __future__ import annotations

import numpy as np

from pulsar.asteroids import benchmark_label
from pulsar.backtest.charts import compute_overlays_and_indicators, serialize_bars
from pulsar.backtest.engine import (
    downsample_aligned,
    drawdown_series,
    extract_trades,
    monthly_returns,
    periods_for_sleeve,
    run_signal,
    sleeve_allows_short,
    slice_result,
    walk_forward,
)
from pulsar.backtest.window import window_indices
from pulsar.backtest.gates import GateReport
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.honesty import audit_metrics
from pulsar.research.planet import ALLOWED_FACTORS, normalize_style, resolve_stops, size_mult
from pulsar.research.rsi.family import BASELINE_ID, SEEDS, FactorSpec, signal_from_spec, warmup_bars
from pulsar.research.rsi.formula import public_factor
from pulsar.research.rsi.indicators import rsi as rsi_indicator
from pulsar.research.validation import apply_validation_metrics, validate_strategy


def mix_signal(series: list[np.ndarray], style: str) -> np.ndarray:
    stacked = np.vstack(series) if series else np.zeros((1, 0))
    if stacked.size == 0:
        return np.zeros(0)
    if normalize_style(style) == "aggressive":
        total = stacked.sum(axis=0)
        out = np.zeros_like(total, dtype=float)
        out[total > 0] = 1.0
        out[total < 0] = -1.0
        return out
    zeros = (stacked == 0).any(axis=0)
    all_pos = (stacked > 0).all(axis=0)
    all_neg = (stacked < 0).all(axis=0)
    out = np.zeros(stacked.shape[1], dtype=float)
    out[all_pos] = 1.0
    out[all_neg] = -1.0
    out[zeros] = 0.0
    return out


def evaluate_planet(
    factor_ids: list[str],
    bars: list[Bar],
    fee_bps: float,
    style: str = "conservative",
    *,
    symbol: str = "",
    sleeve_id: str = "",
    timeframe: str = "1h",
    tape: str = "synthetic",
    primary: bool = True,
    stop_loss_pct: float | None = None,
    take_profit_pct: float | None = None,
    include_legs: bool | None = None,
    benchmark_spec: FactorSpec | None = None,
    window_start: object | None = None,
    window_end: object | None = None,
) -> GateReport:
    specs = [ALLOWED_FACTORS[fid] for fid in factor_ids if fid in ALLOWED_FACTORS]
    arrays = bars_to_arrays(bars)
    close = arrays["close"]
    chosen = normalize_style(style)
    size = size_mult(chosen)
    sl, tp = resolve_stops(chosen, stop_loss_pct, take_profit_pct)
    stamps = [bar.ts for bar in bars]
    i0, i1 = window_indices(stamps, window_start, window_end)
    body_n = max(0, i1 - i0)
    reasons: list[str] = []
    context = {
        "symbol": symbol,
        "sleeve_id": sleeve_id,
        "timeframe": timeframe,
        "tape": tape,
        "fee_bps": float(fee_bps),
        "bar_count": int(body_n),
        "placed_fills": False,
        "primary": primary,
        "style": chosen,
        "size": size,
        "stop_loss_pct": sl,
        "take_profit_pct": tp,
    }
    if not specs:
        return GateReport(False, ["no_legs"], context)
    need = 80 if str(timeframe).startswith("1d") else 200
    if body_n < need:
        return GateReport(False, ["insufficient_bars"], context)
    series = [signal_from_spec(spec)(arrays) for spec in specs]
    signal = mix_signal(series, chosen) if len(specs) > 1 else series[0]
    baseline_spec = benchmark_spec or next(seed for seed in SEEDS if seed.id == BASELINE_ID)
    bench_label = benchmark_label(baseline_spec)
    base_signal = signal_from_spec(baseline_spec)(arrays)
    allow_short = sleeve_allows_short(sleeve_id or None)
    periods = periods_for_sleeve(sleeve_id or None, timeframe)
    result = slice_result(
        run_signal(
            close,
            signal,
            fee_bps,
            periods_per_year=periods,
            size=size,
            stop_loss_pct=sl,
            take_profit_pct=tp,
            allow_short=allow_short,
        ),
        i0,
        i1,
        periods,
    )
    baseline = slice_result(
        run_signal(
            close,
            base_signal,
            fee_bps,
            periods_per_year=periods,
            size=size,
            stop_loss_pct=sl,
            take_profit_pct=tp,
            allow_short=allow_short,
        ),
        i0,
        i1,
        periods,
    )
    buy_hold = slice_result(
        run_signal(
            close,
            np.ones(len(close), dtype=float),
            fee_bps,
            periods_per_year=periods,
            allow_short=allow_short,
        ),
        i0,
        i1,
        periods,
    )
    close_w = close[i0:i1]
    signal_w = signal[i0:i1]
    base_w = base_signal[i0:i1]
    stamps_w = stamps[i0:i1]
    bars_w = bars[i0:i1]
    warm = max([warmup_bars(spec) for spec in specs] + [warmup_bars(baseline_spec)])
    embargo = 1
    folds = walk_forward(
        close_w,
        signal_w,
        fee_bps,
        folds=3,
        periods_per_year=periods,
        size=size,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        warmup_bars=warm,
        embargo_bars=embargo,
        allow_short=allow_short,
    )
    base_folds = walk_forward(
        close_w,
        base_w,
        fee_bps,
        folds=3,
        periods_per_year=periods,
        size=size,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        warmup_bars=warm,
        embargo_bars=embargo,
        allow_short=allow_short,
    )
    fold_wins = 0
    fold_rows: list[dict] = []
    for i, ((cand, start, end), (base, _, _)) in enumerate(zip(folds, base_folds, strict=False), start=1):
        if cand.sharpe > base.sharpe:
            fold_wins += 1
        fold_rows.append(
            {
                "fold": i,
                "kind": "slice",
                "first_ts": _iso(stamps_w[start]) if start < len(stamps_w) else None,
                "last_ts": _iso(stamps_w[end - 1]) if 0 < end <= len(stamps_w) else None,
                "bars": cand.bars,
                "sharpe": cand.sharpe,
                "baseline_sharpe": base.sharpe,
                "total_return": float(cand.equity[-1] - 1.0) if len(cand.equity) else 0.0,
                "total_return_gross": float(cand.equity_gross[-1] - 1.0) if len(cand.equity_gross) else 0.0,
                "cost_drag": cand.cost_drag,
                "max_drawdown": cand.max_drawdown,
                "beat_rsi14": cand.sharpe > base.sharpe,
                "beat_incumbent": cand.sharpe > base.sharpe,
            }
        )
    test_len = max(80, len(close_w) // 5)
    oos_start = len(close_w) - test_len
    test = run_signal(
        close_w[-test_len:],
        signal_w[-test_len:],
        fee_bps,
        periods_per_year=periods,
        size=size,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        allow_short=allow_short,
    )
    base_test = run_signal(
        close_w[-test_len:],
        base_w[-test_len:],
        fee_bps,
        periods_per_year=periods,
        size=size,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        allow_short=allow_short,
    )
    excess = result.sharpe - baseline.sharpe
    rsi_series = rsi_indicator(close, 14)
    trade_list, trades_omitted = extract_trades(
        close_w,
        result.pos,
        stamps_w,
        symbol=symbol,
        fee_bps=fee_bps,
        stop_reasons=result.stop_reasons,
    )
    closed = [row for row in trade_list if not row.get("open")]
    wins = [row for row in closed if float(row["pnl_pct"]) > 0]
    losses = [row for row in closed if float(row["pnl_pct"]) < 0]
    win_sum = float(sum(row["pnl_pct"] for row in wins))
    loss_sum = float(abs(sum(row["pnl_pct"] for row in losses)))
    first_ts = bars_w[0].ts
    last_ts = bars_w[-1].ts
    span_sec = max(0.0, (last_ts - first_ts).total_seconds())
    basis = "1d · √252" if periods == 252 else "1h · √(24×365)"
    oos_first_ts = _iso(stamps_w[oos_start]) if 0 <= oos_start < len(stamps_w) else None
    oos_last_ts = _iso(stamps_w[-1]) if stamps_w else None
    oos_bars = int(test_len)
    oos_window = None
    if oos_first_ts or oos_last_ts:
        oos_window = f"{_day(oos_first_ts)} → {_day(oos_last_ts)} · {oos_bars} 根"
    holdout_window = oos_window
    start = float(close_w[0]) if float(close_w[0]) else 1.0
    price = close_w / start
    cash = np.ones(len(close_w), dtype=float)
    curves = downsample_aligned(
        {
            "equity_curve": result.equity,
            "equity_gross_curve": result.equity_gross,
            "baseline_equity_curve": baseline.equity,
            "buy_hold_curve": buy_hold.equity,
            "cash_curve": cash,
            "price_curve": price,
            "drawdown_curve": drawdown_series(result.equity),
        },
        points=96,
    )
    total_return = float(result.equity[-1] - 1.0) if len(result.equity) else 0.0
    total_return_gross = float(result.equity_gross[-1] - 1.0) if len(result.equity_gross) else 0.0
    buy_hold_return = float(buy_hold.equity[-1] - 1.0) if len(buy_hold.equity) else 0.0
    months = monthly_returns(stamps_w, result.returns) if primary else []
    chart_bars = serialize_bars(bars_w, tape=tape) if primary else []
    if primary and chart_bars:
        chart_overlays, chart_indicators = compute_overlays_and_indicators(
            specs, arrays, stamps_w, i0, i1
        )
    else:
        chart_overlays, chart_indicators = [], []
    metrics = {
        **context,
        "sharpe": result.sharpe,
        "baseline_sharpe": baseline.sharpe,
        "buy_hold_sharpe": buy_hold.sharpe,
        "excess_sharpe": excess,
        "excess_return_vs_buy_hold": total_return - buy_hold_return,
        "turnover": result.turnover,
        "total_return_gross": total_return_gross,
        "sharpe_gross": result.sharpe_gross,
        "cost_drag": result.cost_drag,
        "fee_paid": result.fee_paid,
        "max_drawdown": result.max_drawdown,
        "max_drawdown_gross": result.max_drawdown_gross,
        "buy_hold_drawdown": buy_hold.max_drawdown,
        "trades": result.trades,
        "closed_trades": len(closed),
        "open_trades": int(sum(1 for row in trade_list if row.get("open"))),
        "win_rate": (len(wins) / len(closed)) if closed else None,
        "avg_win": (win_sum / len(wins)) if wins else None,
        "avg_loss": ((-loss_sum) / len(losses)) if losses else None,
        "profit_factor": (win_sum / loss_sum) if loss_sum else None,
        "exposure": float(np.mean(np.abs(result.pos))) if len(result.pos) else 0.0,
        "total_return": total_return,
        "buy_hold_return": buy_hold_return,
        "fold_wins": fold_wins,
        "folds": len(folds),
        "fold_sharpes": [float(item[0].sharpe) for item in folds],
        "fold_rows": fold_rows,
        "test_sharpe": test.sharpe,
        "baseline_test_sharpe": base_test.sharpe,
        "oos_first_ts": oos_first_ts,
        "oos_last_ts": oos_last_ts,
        "oos_bars": oos_bars,
        "oos_window": oos_window,
        "holdout_start_ts": oos_first_ts,
        "holdout_first_ts": oos_first_ts,
        "holdout_last_ts": oos_last_ts,
        "holdout_bars": oos_bars,
        "holdout_window": holdout_window,
        "holdout_kind": "later_period",
        "holdout_label": "时段留出",
        "wf_kind": "slice_diagnostics",
        "wf_label": "全样本切片诊断",
        "wf_note": "同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。",
        "purge_bars": int(warm),
        "embargo_bars": int(embargo),
        "fold_position": "reset_flat",
        "signal_causal": True,
        "look_ahead": False,
        "next_bar": True,
        "execution": "next_bar_close",
        "execution_clock": {
            "backtest": "next_bar_close",
            "backtest_label": "信号后下一根收盘",
            "paper": "next_bar_open_plus_costs",
            "paper_label": "第二沙箱：信号后下一根开盘，含滑点与佣金",
            "look_ahead": False,
            "signal_causal": True,
            "next_bar": True,
        },
        "fill_clock": {
            "backtest": "next_bar_close",
            "paper": "next_bar_open_plus_costs",
        },
        "monthly_returns": months,
        "monthly_net": [
            {
                "year": int(str(row["month"]).split("-")[0]),
                "month": int(str(row["month"]).split("-")[1]),
                "net_return": row["total_return"],
            }
            for row in months
            if row.get("month") and "-" in str(row["month"])
        ],
        "gross_return": total_return_gross,
        "net_return": total_return,
        "fee_drag": result.cost_drag,
        "fold_kind": "slice_diagnostics",
        "fold_warmup_purged": True,
        "fold_embargo_bars": int(embargo),
        "factor_ids": [spec.id for spec in specs],
        "style": chosen,
        "size": size,
        "stop_loss_pct": sl,
        "take_profit_pct": tp,
        "mix": len(specs) > 1,
        "is_baseline": len(specs) == 1 and specs[0].id == baseline_spec.id,
        "incumbent_id": baseline_spec.id,
        "incumbent_label": bench_label,
        "rsi_last": float(rsi_series[i1 - 1]) if 0 < i1 <= len(rsi_series) else None,
        "rsi_period": 14,
        "first_close": float(close_w[0]),
        "last_close": float(close_w[-1]),
        "first_ts": first_ts.isoformat(),
        "last_ts": last_ts.isoformat(),
        "calendar_days": span_sec / 86400.0,
        "hours": span_sec / 3600.0,
        "initial_nav": 1.0,
        "timezone": _tzname(last_ts),
        "sharpe_basis": basis,
        "annualization": f"Sharpe {basis}",
        "periods_per_year": periods,
        "allow_short": allow_short,
        "trade_list": trade_list if primary else [],
        "trades_omitted": trades_omitted if primary else 0,
        "bars": chart_bars,
        "overlays": chart_overlays,
        "indicators": chart_indicators,
        **curves,
        "benchmarks": {
            "self": {
                "label": "这颗",
                "sharpe": result.sharpe,
                "total_return": total_return,
                "total_return_gross": total_return_gross,
                "cost_drag": result.cost_drag,
                "max_drawdown": result.max_drawdown,
                "trades": result.trades,
            },
            "incumbent": {
                "id": baseline_spec.id,
                "label": bench_label,
                "sharpe": baseline.sharpe,
                "total_return": float(baseline.equity[-1] - 1.0),
                "max_drawdown": baseline.max_drawdown,
                "trades": baseline.trades,
            },
            "rsi14": {
                "id": baseline_spec.id,
                "label": bench_label,
                "sharpe": baseline.sharpe,
                "total_return": float(baseline.equity[-1] - 1.0),
                "max_drawdown": baseline.max_drawdown,
                "trades": baseline.trades,
            },
            "buy_hold": {"label": "买入持有", "sharpe": buy_hold.sharpe, "total_return": buy_hold_return, "max_drawdown": buy_hold.max_drawdown, "trades": buy_hold.trades},
            "cash": {"label": "现金", "sharpe": 0.0, "total_return": 0.0, "max_drawdown": 0.0, "trades": 0},
        },
    }
    if not primary:
        metrics.pop("equity_curve", None)
        metrics.pop("equity_gross_curve", None)
        metrics.pop("baseline_equity_curve", None)
        metrics.pop("buy_hold_curve", None)
        metrics.pop("cash_curve", None)
        metrics.pop("price_curve", None)
        metrics.pop("drawdown_curve", None)
        metrics.pop("benchmarks", None)
        metrics.pop("monthly_returns", None)
        metrics.pop("monthly_net", None)
    seed_yardstick = baseline_spec.id == BASELINE_ID
    if metrics["is_baseline"]:
        reasons = ["baseline_reference" if seed_yardstick else "champion_reference"]
        passed = True
    else:
        if excess <= 0:
            reasons.append("did_not_beat_rsi14_baseline" if seed_yardstick else "did_not_beat_incumbent")
        if test.sharpe <= base_test.sharpe:
            reasons.append(
                "holdout_did_not_beat_baseline" if seed_yardstick else "holdout_did_not_beat_incumbent"
            )
        if fold_wins * 2 < len(folds):
            reasons.append("walk_forward_majority_failed")
        if result.turnover > 0.6:
            reasons.append("turnover_too_high")
        if result.max_drawdown > 0.45:
            reasons.append("drawdown_too_high")
        passed = len(reasons) == 0
    validation = validate_strategy(
        close_w,
        signal_w,
        result.returns,
        fee_bps=fee_bps,
        sleeve_id=sleeve_id or None,
        periods_per_year=periods,
        allow_short=allow_short,
        warmup=warm,
        size=size,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        min_bars=need,
        passed=passed,
        reasons=reasons,
        turnover=result.turnover,
        max_drawdown=result.max_drawdown,
        excess_sharpe=excess,
        holdout_beat=test.sharpe > base_test.sharpe,
        strict_dsr=False,
    )
    apply_validation_metrics(metrics, validation)
    metrics["factors"] = [public_factor(spec) for spec in specs]
    if include_legs is None:
        include_legs = primary
    if include_legs:
        if len(specs) == 1:
            metrics["factor_legs"] = [_factor_leg_row(specs[0], GateReport(passed, reasons, metrics), sl, tp, chosen)]
        else:
            metrics["factor_legs"] = [
                _factor_leg_row(
                    spec,
                    evaluate_planet(
                        [spec.id],
                        bars,
                        fee_bps,
                        chosen,
                        symbol=symbol,
                        sleeve_id=sleeve_id,
                        timeframe=timeframe,
                        tape=tape,
                        primary=False,
                        stop_loss_pct=sl,
                        take_profit_pct=tp,
                        include_legs=False,
                        benchmark_spec=baseline_spec,
                        window_start=window_start,
                        window_end=window_end,
                    ),
                    sl,
                    tp,
                    chosen,
                )
                for spec in specs
            ]
    else:
        metrics["factor_legs"] = []
    honesty = audit_metrics(metrics, sleeve_id=sleeve_id, symbol=symbol)
    metrics["honesty"] = {
        key: honesty[key] for key in ("ok", "gaps", "synthetic", "tape") if key in honesty
    }
    report = GateReport(passed=passed, reasons=reasons, metrics=metrics)
    if primary:
        attach_packet(report)
    return report


def _factor_leg_row(spec, report: GateReport, sl: float, tp: float, style: str) -> dict:
    pub = public_factor(spec)
    m = report.metrics or {}
    return {
        "factor_id": spec.id,
        "name": spec.name,
        "kind": spec.kind,
        "params": dict(spec.params),
        "formula": pub["formula"],
        "rule": pub["rule"],
        "python": pub["python"],
        "python_ptrade": pub["python_ptrade"],
        "python_qmt": pub["python_qmt"],
        "sharpe": m.get("sharpe"),
        "baseline_sharpe": m.get("baseline_sharpe"),
        "total_return": m.get("total_return"),
        "total_return_gross": m.get("total_return_gross"),
        "cost_drag": m.get("cost_drag"),
        "max_drawdown": m.get("max_drawdown"),
        "trades": m.get("trades"),
        "exposure": m.get("exposure"),
        "style": m.get("style") or style,
        "size": m.get("size"),
        "stop_loss_pct": m.get("stop_loss_pct", sl),
        "take_profit_pct": m.get("take_profit_pct", tp),
        "bar_count": m.get("bar_count"),
        "first_ts": m.get("first_ts"),
        "last_ts": m.get("last_ts"),
        "passed": report.passed,
        "reasons": list(report.reasons),
    }


def _iso(ts: object) -> str | None:
    if ts is None:
        return None
    fn = getattr(ts, "isoformat", None)
    return fn() if callable(fn) else str(ts)


def _day(iso: str | None) -> str:
    if not iso:
        return "—"
    return str(iso)[:10]


def _tzname(ts: object) -> str:
    tz = getattr(ts, "tzinfo", None)
    if tz is None:
        return "UTC"
    name = getattr(tz, "key", None) or getattr(tz, "zone", None) or str(tz)
    return str(name) if name else "UTC"


def attach_packet(report: GateReport) -> GateReport:
    metrics = report.metrics or {}
    metrics["packet"] = public_packet(metrics, passed=report.passed, reasons=report.reasons)
    return report


def public_packet(metrics: dict, *, passed: bool, reasons: list[str]) -> dict:
    clock = metrics.get("execution_clock") or {}
    legs = []
    for leg in metrics.get("factor_legs") or []:
        if not isinstance(leg, dict):
            continue
        legs.append(
            {
                "factor_id": leg.get("factor_id"),
                "name": leg.get("name"),
                "rule": leg.get("rule"),
                "formula": leg.get("formula"),
                "sharpe": leg.get("sharpe"),
                "total_return": leg.get("total_return"),
                "total_return_gross": leg.get("total_return_gross"),
                "cost_drag": leg.get("cost_drag"),
                "max_drawdown": leg.get("max_drawdown"),
                "passed": leg.get("passed"),
                "reasons": leg.get("reasons"),
            }
        )
    return {
        "schema": "pulsar.backtest.v1",
        "placed_fills": False,
        "live": False,
        "passed": passed,
        "reasons": list(reasons),
        "asteroid_id": metrics.get("asteroid_id"),
        "symbol": metrics.get("symbol"),
        "sleeve_id": metrics.get("sleeve_id"),
        "factor_ids": list(metrics.get("factor_ids") or []),
        "style": metrics.get("style"),
        "size": metrics.get("size"),
        "stop_loss_pct": metrics.get("stop_loss_pct"),
        "take_profit_pct": metrics.get("take_profit_pct"),
        "timeframe": metrics.get("timeframe"),
        "tape": metrics.get("tape"),
        "fee_bps": metrics.get("fee_bps"),
        "window_id": metrics.get("window_id"),
        "window_label": metrics.get("window_label"),
        "start": metrics.get("start"),
        "end": metrics.get("end"),
        "actual_start": metrics.get("actual_start"),
        "actual_end": metrics.get("actual_end"),
        "window_truncated": metrics.get("window_truncated"),
        "first_ts": metrics.get("first_ts"),
        "last_ts": metrics.get("last_ts"),
        "bar_count": metrics.get("bar_count"),
        "calendar_days": metrics.get("calendar_days"),
        "history_channel": metrics.get("history_channel"),
        "five_year_backtest": bool(metrics.get("five_year_backtest")),
        "mes_three_year": bool(metrics.get("mes_three_year")),
        "coverage_complete": metrics.get("coverage_complete"),
        "history_reason": metrics.get("history_reason"),
        "mining_universe_as_of": metrics.get("mining_universe_as_of"),
        "mining_universe_n": metrics.get("mining_universe_n"),
        "mining_source": metrics.get("mining_source"),
        "mining_capped": bool(metrics.get("mining_capped")),
        "mining_estimate": metrics.get("mining_estimate") or {},
        "selection_universe": metrics.get("selection_universe") or [],
        "selection_universe_n": metrics.get("selection_universe_n"),
        "sharpe_basis": metrics.get("sharpe_basis"),
        "execution_clock": clock,
        "fill_clock": metrics.get("fill_clock") or {
            "backtest": "next_bar_close",
            "paper": "next_bar_open_plus_costs",
        },
        "wf_kind": metrics.get("wf_kind"),
        "wf_label": metrics.get("wf_label"),
        "wf_note": metrics.get("wf_note"),
        "purge_bars": metrics.get("purge_bars"),
        "embargo_bars": metrics.get("embargo_bars"),
        "fold_position": metrics.get("fold_position"),
        "holdout_kind": metrics.get("holdout_kind"),
        "holdout_label": metrics.get("holdout_label"),
        "holdout_start_ts": metrics.get("holdout_start_ts") or metrics.get("oos_first_ts"),
        "holdout_window": metrics.get("holdout_window") or metrics.get("oos_window"),
        "signal_causal": metrics.get("signal_causal"),
        "look_ahead": metrics.get("look_ahead"),
        "next_bar": metrics.get("next_bar"),
        "sharpe": metrics.get("sharpe"),
        "sharpe_gross": metrics.get("sharpe_gross"),
        "total_return": metrics.get("total_return"),
        "total_return_gross": metrics.get("total_return_gross"),
        "cost_drag": metrics.get("cost_drag"),
        "fee_paid": metrics.get("fee_paid"),
        "turnover": metrics.get("turnover"),
        "max_drawdown": metrics.get("max_drawdown"),
        "exposure": metrics.get("exposure"),
        "trades": metrics.get("trades"),
        "closed_trades": metrics.get("closed_trades"),
        "win_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "fold_wins": metrics.get("fold_wins"),
        "folds": metrics.get("folds"),
        "fold_rows": metrics.get("fold_rows") or [],
        "test_sharpe": metrics.get("test_sharpe"),
        "baseline_test_sharpe": metrics.get("baseline_test_sharpe"),
        "baseline_sharpe": metrics.get("baseline_sharpe"),
        "buy_hold_return": metrics.get("buy_hold_return"),
        "monthly_returns": metrics.get("monthly_returns") or [],
        "monthly_net": metrics.get("monthly_net") or [],
        "gross_return": metrics.get("gross_return"),
        "net_return": metrics.get("net_return"),
        "fee_drag": metrics.get("fee_drag"),
        "fold_kind": metrics.get("fold_kind"),
        "fold_warmup_purged": metrics.get("fold_warmup_purged"),
        "fold_embargo_bars": metrics.get("fold_embargo_bars"),
        "factor_legs": legs,
        "universe": metrics.get("universe") or [],
        "benchmarks": metrics.get("benchmarks"),
        "curves": {
            "equity": metrics.get("equity_curve"),
            "equity_gross": metrics.get("equity_gross_curve"),
            "rsi14": metrics.get("baseline_equity_curve"),
            "buy_hold": metrics.get("buy_hold_curve"),
            "cash": metrics.get("cash_curve"),
            "drawdown": metrics.get("drawdown_curve"),
        },
        "trades_list": metrics.get("trade_list") or [],
        "trades_omitted": metrics.get("trades_omitted") or 0,
    }


def universe_row(report: GateReport) -> dict:
    m = report.metrics or {}
    return {
        "symbol": m.get("symbol"),
        "sleeve_id": m.get("sleeve_id"),
        "tape": m.get("tape"),
        "sharpe": m.get("sharpe"),
        "total_return": m.get("total_return"),
        "total_return_gross": m.get("total_return_gross"),
        "cost_drag": m.get("cost_drag"),
        "buy_hold_return": m.get("buy_hold_return"),
        "max_drawdown": m.get("max_drawdown"),
        "trades": m.get("trades"),
        "bar_count": m.get("bar_count"),
        "first_ts": m.get("first_ts"),
        "last_ts": m.get("last_ts"),
        "timeframe": m.get("timeframe"),
        "primary": bool(m.get("primary")),
        "history_channel": m.get("history_channel"),
        "five_year_backtest": bool(m.get("five_year_backtest")),
        "mes_three_year": bool(m.get("mes_three_year")),
        "history_reason": m.get("history_reason"),
    }
