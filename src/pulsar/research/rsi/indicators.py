from __future__ import annotations

import numpy as np


def rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    delta = np.diff(close, prepend=close[0])
    gain = np.where(delta > 0, delta, 0.0)
    loss = np.where(delta < 0, -delta, 0.0)
    avg_gain = np.zeros_like(close)
    avg_loss = np.zeros_like(close)
    if len(close) <= period:
        return np.full_like(close, 50.0)
    avg_gain[period] = gain[1 : period + 1].mean()
    avg_loss[period] = loss[1 : period + 1].mean()
    for i in range(period + 1, len(close)):
        avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gain[i]) / period
        avg_loss[i] = (avg_loss[i - 1] * (period - 1) + loss[i]) / period
    rs = np.divide(avg_gain, np.where(avg_loss == 0, np.nan, avg_loss))
    out = 100.0 - (100.0 / (1.0 + rs))
    out[:period] = 50.0
    return np.nan_to_num(out, nan=50.0)


def rsi_slope(close: np.ndarray, period: int = 14, lookback: int = 5) -> np.ndarray:
    values = rsi(close, period)
    slope = np.zeros_like(values)
    slope[lookback:] = values[lookback:] - values[:-lookback]
    return slope


def stoch_rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    values = rsi(close, period)
    out = np.full_like(values, 50.0)
    for i in range(period, len(values)):
        window = values[i - period + 1 : i + 1]
        lo, hi = window.min(), window.max()
        out[i] = 50.0 if hi == lo else 100.0 * (values[i] - lo) / (hi - lo)
    return out


def rolling_mean(x: np.ndarray, window: int) -> np.ndarray:
    if window <= 1:
        return x.copy()
    c = np.cumsum(x)
    out = np.empty_like(x)
    out[: window - 1] = x[: window - 1]
    out[window - 1 :] = (c[window - 1 :] - np.concatenate(([0], c[:-window]))) / window
    return out


def tsmom_values(close: np.ndarray, lookback: int = 480, skip: int = 24) -> np.ndarray:
    """Trailing percentage return (%) over lookback bars, skipping the most recent skip bars."""
    close = np.asarray(close, dtype=float)
    out = np.zeros_like(close)
    lb = int(lookback)
    sk = int(skip)
    need = lb + sk
    if need <= 0 or sk < 0 or len(close) <= need:
        return out
    for i in range(need, len(close)):
        older = close[i - need]
        if older != 0:
            out[i] = (close[i - sk] / older - 1.0) * 100.0
    return out


def tsmom_signal(close: np.ndarray, lookback: int = 480, skip: int = 24) -> np.ndarray:
    """Sign of own trailing return. Moskowitz-Ooi-Pedersen form; lookback is in bars."""
    vals = tsmom_values(close, lookback, skip)
    out = np.zeros_like(vals)
    out[vals > 0] = 1.0
    out[vals < 0] = -1.0
    return out


def ma_cross_signal(close: np.ndarray, fast: int = 20, slow: int = 50) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    fast_ma = rolling_mean(close, max(2, int(fast)))
    slow_ma = rolling_mean(close, max(int(fast) + 1, int(slow)))
    out = np.zeros_like(close)
    out[fast_ma > slow_ma] = 1.0
    out[fast_ma < slow_ma] = -1.0
    out[: max(2, int(slow)) - 1] = 0.0
    return out


def hold_until_flip(raw: np.ndarray) -> np.ndarray:
    out = np.zeros_like(raw)
    last = 0.0
    for i, v in enumerate(raw):
        if v != 0:
            last = float(v)
        out[i] = last
    return out


def ema(values: np.ndarray, period: int) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    n = len(values)
    out = np.zeros(n)
    if n == 0:
        return out
    p = max(1, int(period))
    k = 2.0 / (p + 1.0)
    out[0] = values[0]
    for i in range(1, n):
        out[i] = values[i] * k + out[i - 1] * (1.0 - k)
    return out


def rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    n = len(values)
    out = np.zeros(n)
    w = max(2, int(window))
    for i in range(w - 1, n):
        chunk = values[i - w + 1 : i + 1]
        mean = float(chunk.mean())
        var = float(np.mean((chunk - mean) ** 2))
        out[i] = var ** 0.5
    return out


def true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    n = len(close)
    tr = np.zeros(n)
    if n == 0:
        return tr
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = max(hl, hc, lc)
    return tr


def wilder_smooth(values: np.ndarray, period: int) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    n = len(values)
    p = max(1, int(period))
    out = np.zeros(n)
    if n < p:
        return out
    out[p - 1] = float(values[:p].mean())
    for i in range(p, n):
        out[i] = (out[i - 1] * (p - 1) + values[i]) / p
    return out


def macd_hist_signal(
    close: np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> np.ndarray:
    fast_p = max(1, int(fast))
    slow_p = max(fast_p + 1, int(slow))
    sig_p = max(1, int(signal))
    _, _, hist = macd_values(close, fast_p, slow_p, sig_p)
    out = np.zeros_like(hist)
    warm = slow_p + sig_p - 1
    out[hist > 0] = 1.0
    out[hist < 0] = -1.0
    out[:warm] = 0.0
    return out


def bollinger_mr_signal(close: np.ndarray, period: int = 20, nstd: float = 2.0) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    p = max(2, int(period))
    width = float(nstd)
    mid = rolling_mean(close, p)
    std = rolling_std(close, p)
    raw = np.zeros_like(close)
    raw[close < mid - width * std] = 1.0
    raw[close > mid + width * std] = -1.0
    raw[: p - 1] = 0.0
    return hold_until_flip(raw)


def stoch_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
    smooth: int = 3,
    oversold: float = 20.0,
    overbought: float = 80.0,
) -> np.ndarray:
    p = max(2, int(period))
    _, d = stoch_values(high, low, close, p, smooth)
    raw = np.zeros(len(d))
    raw[d < float(oversold)] = 1.0
    raw[d > float(overbought)] = -1.0
    raw[: p - 1] = 0.0
    return hold_until_flip(raw)


def cci_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 20,
    oversold: float = -100.0,
    overbought: float = 100.0,
) -> np.ndarray:
    p = max(2, int(period))
    cci = cci_values(high, low, close, p)
    raw = np.zeros(len(cci))
    raw[cci < float(oversold)] = 1.0
    raw[cci > float(overbought)] = -1.0
    raw[: p - 1] = 0.0
    return hold_until_flip(raw)


def willr_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
    oversold: float = -80.0,
    overbought: float = -20.0,
) -> np.ndarray:
    p = max(2, int(period))
    wr = willr_values(high, low, close, p)
    raw = np.zeros(len(wr))
    raw[wr < float(oversold)] = 1.0
    raw[wr > float(overbought)] = -1.0
    raw[: p - 1] = 0.0
    return hold_until_flip(raw)


def donchian_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 20,
) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    p = max(2, int(period))
    upper, lower = donchian_bands(high, low, p)
    raw = np.zeros(len(close))
    raw[close > upper] = 1.0
    raw[close < lower] = -1.0
    raw[:p] = 0.0
    return hold_until_flip(raw)


def roc_signal(close: np.ndarray, period: int = 12) -> np.ndarray:
    vals = roc_values(close, period)
    out = np.zeros(len(vals))
    out[vals > 0] = 1.0
    out[vals < 0] = -1.0
    return out


def ema_cross_signal(close: np.ndarray, fast: int = 12, slow: int = 26) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    fast_p = max(1, int(fast))
    slow_p = max(fast_p + 1, int(slow))
    fast_ema = ema(close, fast_p)
    slow_ema = ema(close, slow_p)
    out = np.zeros_like(close)
    out[fast_ema > slow_ema] = 1.0
    out[fast_ema < slow_ema] = -1.0
    out[: slow_p - 1] = 0.0
    return out


def keltner_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 20,
    natr: float = 2.0,
) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    p = max(2, int(period))
    mid = ema(close, p)
    atr = wilder_smooth(true_range(high, low, close), p)
    width = float(natr)
    raw = np.zeros_like(close)
    raw[close > mid + width * atr] = 1.0
    raw[close < mid - width * atr] = -1.0
    raw[: p - 1] = 0.0
    return hold_until_flip(raw)


def mfi_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
    period: int = 14,
    oversold: float = 20.0,
    overbought: float = 80.0,
) -> np.ndarray:
    p = max(2, int(period))
    vals = mfi_values(high, low, close, volume, p)
    raw = np.zeros(len(vals))
    raw[vals < float(oversold)] = 1.0
    raw[vals > float(overbought)] = -1.0
    raw[:p] = 0.0
    return hold_until_flip(raw)


def adx_signal(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
    threshold: float = 25.0,
) -> np.ndarray:
    p = max(2, int(period))
    adx, plus_di, minus_di = adx_values(high, low, close, p)
    adx_at = (p - 1) + p - 1
    out = np.zeros(len(adx))
    thresh = float(threshold)
    out[(adx > thresh) & (plus_di > minus_di)] = 1.0
    out[(adx > thresh) & (minus_di > plus_di)] = -1.0
    out[:adx_at] = 0.0
    return out


def obv_ma_signal(close: np.ndarray, volume: np.ndarray, period: int = 20) -> np.ndarray:
    p = max(2, int(period))
    obv, ma = obv_values(close, volume, p)
    out = np.zeros(len(obv))
    out[obv > ma] = 1.0
    out[obv < ma] = -1.0
    out[: p - 1] = 0.0
    return out


def macd_values(
    close: np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    close = np.asarray(close, dtype=float)
    fast_p = max(1, int(fast))
    slow_p = max(fast_p + 1, int(slow))
    sig_p = max(1, int(signal))
    line = ema(close, fast_p) - ema(close, slow_p)
    sig = ema(line, sig_p)
    hist = line - sig
    return line, sig, hist


def stoch_values(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
    smooth: int = 3,
) -> tuple[np.ndarray, np.ndarray]:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    n = len(close)
    p = max(2, int(period))
    k = np.full(n, 50.0)
    for i in range(p - 1, n):
        hh = float(high[i - p + 1 : i + 1].max())
        ll = float(low[i - p + 1 : i + 1].min())
        k[i] = 50.0 if hh == ll else 100.0 * (close[i] - ll) / (hh - ll)
    d = rolling_mean(k, max(1, int(smooth)))
    return k, d


def cci_values(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 20,
) -> np.ndarray:
    tp = (np.asarray(high, dtype=float) + np.asarray(low, dtype=float) + np.asarray(close, dtype=float)) / 3.0
    n = len(tp)
    p = max(2, int(period))
    out = np.zeros(n)
    for i in range(p - 1, n):
        chunk = tp[i - p + 1 : i + 1]
        mean = float(chunk.mean())
        md = float(np.mean(np.abs(chunk - mean)))
        out[i] = 0.0 if md == 0.0 else (tp[i] - mean) / (0.015 * md)
    return out


def willr_values(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
) -> np.ndarray:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    n = len(close)
    p = max(2, int(period))
    out = np.full(n, -50.0)
    for i in range(p - 1, n):
        hh = float(high[i - p + 1 : i + 1].max())
        ll = float(low[i - p + 1 : i + 1].min())
        out[i] = -50.0 if hh == ll else -100.0 * (hh - close[i]) / (hh - ll)
    return out


def donchian_bands(
    high: np.ndarray,
    low: np.ndarray,
    period: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    n = len(high)
    p = max(2, int(period))
    upper = np.copy(high)
    lower = np.copy(low)
    for i in range(p, n):
        upper[i] = float(high[i - p : i].max())
        lower[i] = float(low[i - p : i].min())
    return upper, lower


def roc_values(close: np.ndarray, period: int = 12) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    n = len(close)
    p = max(1, int(period))
    out = np.zeros(n)
    for i in range(p, n):
        older = close[i - p]
        if older != 0:
            out[i] = (close[i] / older - 1.0) * 100.0
    return out


def mfi_values(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
    period: int = 14,
) -> np.ndarray:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    volume = np.asarray(volume, dtype=float)
    tp = (high + low + close) / 3.0
    n = len(close)
    pos = np.zeros(n)
    neg = np.zeros(n)
    for i in range(1, n):
        flow = tp[i] * volume[i]
        if tp[i] > tp[i - 1]:
            pos[i] = flow
        elif tp[i] < tp[i - 1]:
            neg[i] = flow
    p = max(2, int(period))
    out = np.full(n, 50.0)
    for i in range(p, n):
        ps = float(pos[i - p + 1 : i + 1].sum())
        ns = float(neg[i - p + 1 : i + 1].sum())
        if ns == 0.0:
            out[i] = 50.0 if ps == 0.0 else 100.0
        else:
            out[i] = 100.0 - 100.0 / (1.0 + ps / ns)
    return out


def adx_values(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    n = len(close)
    p = max(2, int(period))
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    for i in range(1, n):
        up = high[i] - high[i - 1]
        down = low[i - 1] - low[i]
        if up > down and up > 0:
            plus_dm[i] = up
        if down > up and down > 0:
            minus_dm[i] = down
    atr = wilder_smooth(true_range(high, low, close), p)
    sm_plus = wilder_smooth(plus_dm, p)
    sm_minus = wilder_smooth(minus_dm, p)
    plus_di = np.zeros(n)
    minus_di = np.zeros(n)
    dx = np.zeros(n)
    for i in range(p - 1, n):
        if atr[i] == 0:
            continue
        plus_di[i] = 100.0 * sm_plus[i] / atr[i]
        minus_di[i] = 100.0 * sm_minus[i] / atr[i]
        denom = plus_di[i] + minus_di[i]
        if denom != 0:
            dx[i] = 100.0 * abs(plus_di[i] - minus_di[i]) / denom
    adx = np.zeros(n)
    first = p - 1
    adx_at = first + p - 1
    if n > adx_at:
        adx[adx_at] = float(dx[first : first + p].mean())
        for i in range(adx_at + 1, n):
            adx[i] = (adx[i - 1] * (p - 1) + dx[i]) / p
    return adx, plus_di, minus_di


def obv_values(close: np.ndarray, volume: np.ndarray, period: int = 20) -> tuple[np.ndarray, np.ndarray]:
    close = np.asarray(close, dtype=float)
    volume = np.asarray(volume, dtype=float)
    n = len(close)
    obv = np.zeros(n)
    for i in range(1, n):
        if close[i] > close[i - 1]:
            obv[i] = obv[i - 1] + volume[i]
        elif close[i] < close[i - 1]:
            obv[i] = obv[i - 1] - volume[i]
        else:
            obv[i] = obv[i - 1]
    ma = rolling_mean(obv, max(2, int(period)))
    return obv, ma
