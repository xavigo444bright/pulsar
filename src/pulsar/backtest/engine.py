from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class BacktestResult:
    equity: np.ndarray
    equity_gross: np.ndarray
    returns: np.ndarray
    returns_gross: np.ndarray
    sharpe: float
    sharpe_gross: float
    turnover: float
    max_drawdown: float
    max_drawdown_gross: float
    trades: int
    bars: int
    pos: np.ndarray
    fee_paid: float
    cost_drag: float
    stop_reasons: tuple[str | None, ...] = ()


def sleeve_allows_short(sleeve_id: str | None) -> bool:
    """现货与美股禁止做空，与第二沙箱一致；期货或未指定资产线允许做空。"""
    sid = str(sleeve_id or "").strip()
    if sid in {"crypto_spot", "us_equity"}:
        return False
    return True


def periods_for_sleeve(sleeve_id: str | None, timeframe: str | None = None) -> float:
    """按时间周期与资产线返回年化夏普使用的每年度柱数。"""
    tf = str(timeframe or "").strip().lower()
    if tf.startswith("1d"):
        return 252.0
    if tf.startswith("1h"):
        return 8760.0
    sid = str(sleeve_id or "").strip()
    if sid in {"us_equity", "us_future"}:
        return 252.0
    return 8760.0


def run_signal(
    close: np.ndarray,
    signal: np.ndarray,
    fee_bps: float,
    next_bar: bool = True,
    periods_per_year: float = 24 * 365,
    size: float = 1.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
    allow_short: bool = True,
) -> BacktestResult:
    close = np.asarray(close, dtype=float)
    signal = np.asarray(signal, dtype=float)
    scale = abs(float(size)) if size else 1.0
    if allow_short:
        sized = np.where(signal > 0, scale, np.where(signal < 0, -scale, 0.0))
    else:
        sized = np.where(signal > 0, scale, 0.0)
    if next_bar:
        pos = np.roll(sized, 1)
        pos[0] = 0.0
    else:
        pos = sized.copy()
    pos, stop_reasons = _clip_stops_with_reasons(
        close, pos, float(stop_loss_pct or 0.0), float(take_profit_pct or 0.0)
    )
    ret = np.diff(close, prepend=close[0]) / np.where(close == 0, 1, close)
    ret[0] = 0.0
    turnover = np.abs(np.diff(pos, prepend=0.0))
    cost = turnover * (fee_bps / 10_000)
    gross = pos * ret
    strat = gross - cost
    equity_gross = np.cumprod(1.0 + gross)
    equity = np.cumprod(1.0 + strat)
    total_gross = float(equity_gross[-1] - 1.0) if len(equity_gross) else 0.0
    total_net = float(equity[-1] - 1.0) if len(equity) else 0.0
    return BacktestResult(
        equity=equity,
        equity_gross=equity_gross,
        returns=strat,
        returns_gross=gross,
        sharpe=float(_sharpe(strat, periods_per_year)),
        sharpe_gross=float(_sharpe(gross, periods_per_year)),
        turnover=float(turnover.mean()) if len(turnover) else 0.0,
        max_drawdown=float(_max_drawdown(equity)),
        max_drawdown_gross=float(_max_drawdown(equity_gross)),
        trades=int(np.sum(turnover > 0)),
        bars=len(close),
        pos=pos,
        fee_paid=float(cost.sum()) if len(cost) else 0.0,
        cost_drag=float(total_gross - total_net),
        stop_reasons=tuple(stop_reasons),
    )


def slice_result(
    result: BacktestResult,
    start: int,
    end: int,
    periods_per_year: float,
) -> BacktestResult:
    """Report one calendar window of a walk that already used earlier bars."""

    n = len(result.equity)
    i0 = max(0, int(start))
    i1 = min(n, int(end))
    if i0 <= 0 and i1 >= n:
        return result
    if i1 <= i0:
        empty = np.zeros(0, dtype=float)
        return BacktestResult(
            equity=empty,
            equity_gross=empty,
            returns=empty,
            returns_gross=empty,
            sharpe=0.0,
            sharpe_gross=0.0,
            turnover=0.0,
            max_drawdown=0.0,
            max_drawdown_gross=0.0,
            trades=0,
            bars=0,
            pos=empty,
            fee_paid=0.0,
            cost_drag=0.0,
        )
    equity = np.asarray(result.equity[i0:i1], dtype=float)
    equity_gross = np.asarray(result.equity_gross[i0:i1], dtype=float)
    origin = float(equity[0]) if len(equity) and equity[0] else 1.0
    gorigin = float(equity_gross[0]) if len(equity_gross) and equity_gross[0] else 1.0
    equity = equity / origin
    equity_gross = equity_gross / gorigin
    returns = np.asarray(result.returns[i0:i1], dtype=float)
    returns_gross = np.asarray(result.returns_gross[i0:i1], dtype=float)
    pos = np.asarray(result.pos[i0:i1], dtype=float)
    turnover = np.abs(np.diff(pos, prepend=0.0))
    total_gross = float(equity_gross[-1] - 1.0) if len(equity_gross) else 0.0
    total_net = float(equity[-1] - 1.0) if len(equity) else 0.0
    sliced_reasons = tuple(result.stop_reasons[i0:i1]) if result.stop_reasons else ()
    return BacktestResult(
        equity=equity,
        equity_gross=equity_gross,
        returns=returns,
        returns_gross=returns_gross,
        sharpe=float(_sharpe(returns, periods_per_year)),
        sharpe_gross=float(_sharpe(returns_gross, periods_per_year)),
        turnover=float(turnover.mean()) if len(turnover) else 0.0,
        max_drawdown=float(_max_drawdown(equity)),
        max_drawdown_gross=float(_max_drawdown(equity_gross)),
        trades=int(np.sum(turnover > 0)),
        bars=len(equity),
        pos=pos,
        fee_paid=float(np.sum(np.abs(returns_gross - returns))) if len(returns) else 0.0,
        cost_drag=float(total_gross - total_net),
        stop_reasons=sliced_reasons,
    )


def walk_forward(
    close: np.ndarray,
    signal: np.ndarray,
    fee_bps: float,
    folds: int = 3,
    periods_per_year: float = 24 * 365,
    size: float = 1.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
    warmup_bars: int = 0,
    embargo_bars: int = 1,
    min_bars: int = 50,
    allow_short: bool = True,
) -> list[tuple[BacktestResult, int, int]]:
    n = len(close)
    fold = n // folds
    warm = max(0, int(warmup_bars or 0))
    gap = max(0, int(embargo_bars or 0))
    floor = max(1, int(min_bars or 1))
    results: list[tuple[BacktestResult, int, int]] = []
    for i in range(folds):
        start = i * fold
        end = n if i == folds - 1 else (i + 1) * fold
        head = warm if i == 0 else gap
        tail = 0 if i == folds - 1 else gap
        score_start = start + head
        score_end = end - tail
        if score_end - score_start < floor:
            continue
        results.append(
            (
                run_signal(
                    close[score_start:score_end],
                    signal[score_start:score_end],
                    fee_bps,
                    periods_per_year=periods_per_year,
                    size=size,
                    stop_loss_pct=stop_loss_pct,
                    take_profit_pct=take_profit_pct,
                    allow_short=allow_short,
                ),
                score_start,
                score_end,
            )
        )
    return results


def monthly_returns(
    stamps: list[Any] | tuple[Any, ...] | np.ndarray,
    returns: np.ndarray,
) -> list[dict[str, Any]]:
    series = np.asarray(returns, dtype=float)
    grouped: dict[str, list[float]] = {}
    n = min(len(stamps), len(series))
    for i in range(n):
        key = _month_key(stamps[i])
        if not key:
            continue
        grouped.setdefault(key, []).append(float(series[i]))
    rows: list[dict[str, Any]] = []
    for month, vals in grouped.items():
        arr = np.asarray(vals, dtype=float)
        total = float(np.prod(1.0 + arr) - 1.0) if len(arr) else 0.0
        rows.append({"month": month, "total_return": total, "bars": len(vals)})
    return rows


def downsample_equity(equity: np.ndarray, points: int = 48) -> list[float]:
    series = np.asarray(equity, dtype=float)
    if len(series) == 0:
        return []
    idx = _sample_idx(len(series), points)
    return [float(series[i]) for i in idx]


def downsample_aligned(series: dict[str, np.ndarray], points: int = 96) -> dict[str, list[float]]:
    length = 0
    arrays: dict[str, np.ndarray] = {}
    for key, raw in series.items():
        arrays[key] = np.asarray(raw, dtype=float)
        length = max(length, len(arrays[key]))
    if length == 0:
        return {key: [] for key in series}
    idx = _sample_idx(length, points)
    out: dict[str, list[float]] = {}
    for key, arr in arrays.items():
        if len(arr) == 0:
            out[key] = []
            continue
        out[key] = [float(arr[i]) if i < len(arr) else float(arr[-1]) for i in idx]
    return out


def extract_trades(
    close: np.ndarray,
    pos: np.ndarray,
    stamps: list[Any] | tuple[Any, ...] | np.ndarray,
    *,
    symbol: str,
    limit: int = 80,
    fee_bps: float = 0.0,
    stop_reasons: Sequence[str | None] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    close = np.asarray(close, dtype=float)
    pos = np.asarray(pos, dtype=float)
    n = min(len(close), len(pos), len(stamps))
    trades: list[dict[str, Any]] = []
    entry_i: int | None = None
    entry_side = 0.0
    for i in range(n):
        side = float(pos[i])
        prev = float(pos[i - 1]) if i else 0.0
        if side == prev:
            continue
        if prev != 0 and entry_i is not None:
            reason = None
            if stop_reasons is not None and 0 <= i < len(stop_reasons):
                reason = stop_reasons[i]
            trades.append(
                _trade_row(
                    symbol,
                    stamps,
                    close,
                    prev,
                    entry_i,
                    i,
                    open_trade=False,
                    exit_reason=reason or "signal",
                    fee_bps=fee_bps,
                )
            )
            entry_i = None
            entry_side = 0.0
        if side != 0:
            entry_i = i
            entry_side = side
    if entry_i is not None and entry_side != 0 and n:
        trades.append(
            _trade_row(
                symbol,
                stamps,
                close,
                entry_side,
                entry_i,
                n - 1,
                open_trade=True,
                exit_reason="end_of_window",
                fee_bps=fee_bps,
            )
        )
    omitted = max(0, len(trades) - limit)
    return trades[-limit:], omitted


def drawdown_series(equity: np.ndarray) -> np.ndarray:
    series = np.asarray(equity, dtype=float)
    if len(series) == 0:
        return series
    peak = np.maximum.accumulate(series)
    return (peak - series) / np.where(peak == 0, 1, peak)


def _month_key(ts: Any) -> str:
    if ts is None:
        return ""
    fmt = getattr(ts, "strftime", None)
    if callable(fmt):
        return str(fmt("%Y-%m"))
    text = str(ts)
    return text[:7] if len(text) >= 7 else ""


def _sample_idx(length: int, points: int) -> np.ndarray:
    if length <= max(int(points), 1):
        return np.arange(length)
    return np.linspace(0, length - 1, int(points)).round().astype(int)


def _stamp(stamps: list[Any] | tuple[Any, ...] | np.ndarray, index: int) -> str | None:
    if index < 0 or index >= len(stamps):
        return None
    item = stamps[index]
    iso = getattr(item, "isoformat", None)
    return iso() if callable(iso) else str(item)


def _trade_row(
    symbol: str,
    stamps: list[Any] | tuple[Any, ...] | np.ndarray,
    close: np.ndarray,
    side: float,
    entry_i: int,
    exit_i: int,
    *,
    open_trade: bool,
    exit_reason: str = "signal",
    fee_bps: float = 0.0,
) -> dict[str, Any]:
    px_in = float(close[entry_i])
    px_out = float(close[exit_i])
    qty = abs(float(side))
    pnl_pct = float(side * (px_out - px_in) / px_in) if px_in else 0.0
    legs = 1.0 if open_trade else 2.0
    fee_paid = float(qty * (float(fee_bps or 0.0) / 10_000.0) * legs)
    return {
        "symbol": symbol,
        "side": "long" if side > 0 else "short",
        "qty": qty,
        "entry_i": int(entry_i),
        "exit_i": int(exit_i),
        "entry_ts": _stamp(stamps, entry_i),
        "exit_ts": None if open_trade else _stamp(stamps, exit_i),
        "entry": px_in,
        "exit": px_out,
        "entry_price": px_in,
        "exit_price": px_out,
        "exit_reason": exit_reason,
        "pnl_pct": pnl_pct,
        "fee_paid": fee_paid,
        "bars_held": int(max(0, exit_i - entry_i)),
        "open": bool(open_trade),
    }


def _clip_stops_with_reasons(
    close: np.ndarray, pos: np.ndarray, sl: float, tp: float
) -> tuple[np.ndarray, list[str | None]]:
    out = np.asarray(pos, dtype=float).copy()
    n = len(out)
    reasons: list[str | None] = [None] * n
    if sl <= 0 and tp <= 0:
        return out, reasons
    i = 0
    while i < n:
        qty = float(out[i])
        if abs(qty) < 1e-12:
            i += 1
            continue
        entry = float(close[i])
        side = 1.0 if qty > 0 else -1.0
        j = i + 1
        flattened = False
        while j < n:
            qty_j = float(out[j])
            side_j = 1.0 if qty_j > 0 else (-1.0 if qty_j < 0 else 0.0)
            if side_j != side:
                break
            hit = _stop_kind(entry, float(close[j]), qty, sl, tp)
            if hit is not None:
                reasons[j] = hit
                k = j
                while k < n:
                    qty_k = float(out[k])
                    side_k = 1.0 if qty_k > 0 else (-1.0 if qty_k < 0 else 0.0)
                    if side_k != side:
                        break
                    out[k] = 0.0
                    k += 1
                i = k
                flattened = True
                break
            j += 1
        if not flattened:
            i = j
    return out, reasons


def _clip_stops(close: np.ndarray, pos: np.ndarray, sl: float, tp: float) -> np.ndarray:
    return _clip_stops_with_reasons(close, pos, sl, tp)[0]


def _stop_kind(entry: float, mark: float, qty: float, sl: float, tp: float) -> str | None:
    if entry <= 0 or abs(qty) < 1e-12:
        return None
    move = (mark - entry) / entry
    if qty < 0:
        move = -move
    if sl > 0 and move <= -sl:
        return "stop_loss"
    if tp > 0 and move >= tp:
        return "take_profit"
    return None


def _hit_stop(entry: float, mark: float, qty: float, sl: float, tp: float) -> bool:
    return _stop_kind(entry, mark, qty, sl, tp) is not None


def _sharpe(returns: np.ndarray, periods_per_year: float = 24 * 365) -> float:
    if returns.std() == 0:
        return 0.0
    scale = max(float(periods_per_year), 1.0)
    return float(np.sqrt(scale) * returns.mean() / returns.std())


def _max_drawdown(equity: np.ndarray) -> float:
    peak = np.maximum.accumulate(equity)
    dd = (peak - equity) / np.where(peak == 0, 1, peak)
    return float(dd.max()) if len(dd) else 0.0
