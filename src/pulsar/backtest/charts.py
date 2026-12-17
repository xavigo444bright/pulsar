"""回测与复盘专业图表数据：完整窗口 OHLCV、主图均线/通道叠加、副图指标序列。"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from pulsar.markets.candles import is_research_tape
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.rsi.indicators import (
    adx_values,
    cci_values,
    donchian_bands,
    ema,
    macd_values,
    mfi_values,
    obv_values,
    roc_values,
    rolling_mean,
    rolling_std,
    rsi,
    stoch_rsi,
    stoch_values,
    true_range,
    tsmom_values,
    wilder_smooth,
    willr_values,
)


def _iso(ts: Any) -> str | None:
    if ts is None:
        return None
    fn = getattr(ts, "isoformat", None)
    return fn() if callable(fn) else str(ts)


def _points(ts_w: list[str | None], values: np.ndarray, i0: int, i1: int) -> list[dict[str, Any]]:
    sliced = values[i0:i1]
    out: list[dict[str, Any]] = []
    for ts, raw in zip(ts_w, sliced, strict=False):
        val = float(raw)
        if math.isfinite(val):
            out.append({"ts": ts, "value": val})
    return out


def serialize_bars(bars_w: Sequence[Any], *, tape: str = "") -> list[dict[str, Any]]:
    """保留真实研究盘源窗口 OHLCV；非研究盘源或无棒时返回空列表。"""

    if not is_research_tape(tape) or not bars_w:
        return []
    return [
        {
            "ts": _iso(getattr(bar, "ts", None)),
            "open": float(bar.open),
            "high": float(bar.high),
            "low": float(bar.low),
            "close": float(bar.close),
            "volume": float(bar.volume),
        }
        for bar in bars_w
    ]


def compute_overlays_and_indicators(
    specs: Sequence[FactorSpec],
    arrays: dict[str, np.ndarray],
    stamps_w: Sequence[Any],
    i0: int,
    i1: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """根据策略因子规格计算主图叠加与副图指标（复用 indicators.py 算子）。"""

    if not stamps_w or i1 <= i0:
        return [], []
    ts_w = [_iso(ts) for ts in stamps_w]
    close = arrays["close"]
    high = arrays["high"]
    low = arrays["low"]
    volume = arrays["volume"]

    overlays: list[dict[str, Any]] = []
    indicators: list[dict[str, Any]] = []
    seen_overlays: set[str] = set()
    seen_indicators: set[str] = set()

    def add_overlay(name: str, arr: np.ndarray) -> None:
        if name in seen_overlays:
            return
        seen_overlays.add(name)
        overlays.append({"name": name, "values": _points(ts_w, arr, i0, i1)})

    def add_indicator(
        name: str,
        kind: str,
        thresholds: list[float],
        arr: np.ndarray,
        series: list[dict[str, Any]] | None = None,
    ) -> None:
        if name in seen_indicators:
            return
        seen_indicators.add(name)
        item: dict[str, Any] = {
            "name": name,
            "kind": kind,
            "thresholds": list(thresholds),
            "values": _points(ts_w, arr, i0, i1),
        }
        if series is not None:
            item["series"] = series
        indicators.append(item)

    for spec in specs:
        kind = spec.kind
        p = spec.params or {}
        if kind in {"rsi_mean_reversion", "rsi_slope", "rsi_divergence", "rsi_volume", "rsi_trend"}:
            period = max(2, int(p.get("period", 14) or 14))
            vals = rsi(close, period)
            if kind == "rsi_trend":
                thresh = [float(p.get("threshold", 50))]
            elif kind == "rsi_divergence":
                thresh = [30.0, 70.0]
            else:
                thresh = [float(p.get("oversold", 30)), float(p.get("overbought", 70))]
            add_indicator(f"RSI({period})", kind, thresh, vals)
        elif kind == "stoch_rsi":
            period = max(2, int(p.get("period", 14) or 14))
            vals = stoch_rsi(close, period)
            thresh = [float(p.get("oversold", 20)), float(p.get("overbought", 80))]
            add_indicator(f"StochRSI({period})", kind, thresh, vals)
        elif kind == "ma_cross":
            fast = max(2, int(p.get("fast", 20) or 20))
            slow = max(fast + 1, int(p.get("slow", 50) or 50))
            add_overlay(f"SMA({fast})", rolling_mean(close, fast))
            add_overlay(f"SMA({slow})", rolling_mean(close, slow))
        elif kind == "ema_cross":
            fast = max(1, int(p.get("fast", 12) or 12))
            slow = max(fast + 1, int(p.get("slow", 26) or 26))
            add_overlay(f"EMA({fast})", ema(close, fast))
            add_overlay(f"EMA({slow})", ema(close, slow))
        elif kind == "bollinger":
            period = max(2, int(p.get("period", 20) or 20))
            nstd = float(p.get("nstd", 2.0) or 2.0)
            mid = rolling_mean(close, period)
            std = rolling_std(close, period)
            add_overlay(f"BOLL 中轨({period})", mid)
            add_overlay(f"BOLL 上轨({period})", mid + nstd * std)
            add_overlay(f"BOLL 下轨({period})", mid - nstd * std)
        elif kind == "keltner":
            period = max(2, int(p.get("period", 20) or 20))
            natr = float(p.get("natr", 2.0) or 2.0)
            mid = ema(close, period)
            atr = wilder_smooth(true_range(high, low, close), period)
            add_overlay(f"Keltner 中轨({period})", mid)
            add_overlay(f"Keltner 上轨({period})", mid + natr * atr)
            add_overlay(f"Keltner 下轨({period})", mid - natr * atr)
        elif kind == "donchian":
            period = max(2, int(p.get("period", 20) or 20))
            upper, lower = donchian_bands(high, low, period)
            add_overlay(f"Donchian 上轨({period})", upper)
            add_overlay(f"Donchian 下轨({period})", lower)
        elif kind == "macd":
            fast = max(1, int(p.get("fast", 12) or 12))
            slow = max(fast + 1, int(p.get("slow", 26) or 26))
            sig_p = max(1, int(p.get("signal", 9) or 9))
            line, sig, hist = macd_values(close, fast, slow, sig_p)
            add_indicator(
                f"MACD({fast},{slow},{sig_p})",
                kind,
                [0.0],
                hist,
                series=[
                    {"name": "MACD", "values": _points(ts_w, line, i0, i1)},
                    {"name": "Signal", "values": _points(ts_w, sig, i0, i1)},
                    {"name": "Hist", "values": _points(ts_w, hist, i0, i1)},
                ],
            )
        elif kind == "stoch":
            period = max(2, int(p.get("period", 14) or 14))
            smooth = max(1, int(p.get("smooth", 3) or 3))
            k, d = stoch_values(high, low, close, period, smooth)
            thresh = [float(p.get("oversold", 20)), float(p.get("overbought", 80))]
            add_indicator(
                f"Stoch({period},{smooth})",
                kind,
                thresh,
                d,
                series=[
                    {"name": "%K", "values": _points(ts_w, k, i0, i1)},
                    {"name": "%D", "values": _points(ts_w, d, i0, i1)},
                ],
            )
        elif kind == "cci":
            period = max(2, int(p.get("period", 20) or 20))
            vals = cci_values(high, low, close, period)
            thresh = [float(p.get("oversold", -100)), float(p.get("overbought", 100))]
            add_indicator(f"CCI({period})", kind, thresh, vals)
        elif kind == "willr":
            period = max(2, int(p.get("period", 14) or 14))
            vals = willr_values(high, low, close, period)
            thresh = [float(p.get("oversold", -80)), float(p.get("overbought", -20))]
            add_indicator(f"Williams %R({period})", kind, thresh, vals)
        elif kind == "roc":
            period = max(1, int(p.get("period", 12) or 12))
            vals = roc_values(close, period)
            add_indicator(f"ROC({period})", kind, [0.0], vals)
        elif kind == "mfi":
            period = max(2, int(p.get("period", 14) or 14))
            vals = mfi_values(high, low, close, volume, period)
            thresh = [float(p.get("oversold", 20)), float(p.get("overbought", 80))]
            add_indicator(f"MFI({period})", kind, thresh, vals)
        elif kind == "adx":
            period = max(2, int(p.get("period", 14) or 14))
            adx, plus_di, minus_di = adx_values(high, low, close, period)
            thresh = [float(p.get("threshold", 25))]
            add_indicator(
                f"ADX({period})",
                kind,
                thresh,
                adx,
                series=[
                    {"name": "ADX", "values": _points(ts_w, adx, i0, i1)},
                    {"name": "+DI", "values": _points(ts_w, plus_di, i0, i1)},
                    {"name": "-DI", "values": _points(ts_w, minus_di, i0, i1)},
                ],
            )
        elif kind == "obv_ma":
            period = max(2, int(p.get("period", 20) or 20))
            obv, obv_ma = obv_values(close, volume, period)
            add_indicator(
                f"OBV({period})",
                kind,
                [],
                obv,
                series=[
                    {"name": "OBV", "values": _points(ts_w, obv, i0, i1)},
                    {"name": f"OBV MA({period})", "values": _points(ts_w, obv_ma, i0, i1)},
                ],
            )
        elif kind == "tsmom":
            lookback = max(2, int(p.get("lookback", 480) or 480))
            skip = max(0, int(p.get("skip", 24) or 0))
            vals = tsmom_values(close, lookback, skip)
            add_indicator(f"TSMOM({lookback},{skip})", kind, [0.0], vals)

    return overlays, indicators
