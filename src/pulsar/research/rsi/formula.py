"""Reconstructable catalog formula + Python. Display only; signals still run from family.py."""

from __future__ import annotations

from pulsar.research.rsi.family import FactorSpec
from pulsar.research.rsi.miner import candidate_universe

# Shown Python: JoinQuant / Ptrade / QMT strategy entry points, stdlib signal core.
# Live signals still use family.py + NumPy.
_RSI = """def rsi(close, period=14):
    close = [float(x) for x in close]
    n = len(close)
    if n <= period:
        return [50.0] * n
    delta = [0.0] + [close[i] - close[i - 1] for i in range(1, n)]
    gain = [d if d > 0 else 0.0 for d in delta]
    loss = [-d if d < 0 else 0.0 for d in delta]
    avg_gain = [0.0] * n
    avg_loss = [0.0] * n
    avg_gain[period] = sum(gain[1:period + 1]) / period
    avg_loss[period] = sum(loss[1:period + 1]) / period
    for i in range(period + 1, n):
        avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gain[i]) / period
        avg_loss[i] = (avg_loss[i - 1] * (period - 1) + loss[i]) / period
    out = [50.0] * n
    for i in range(period, n):
        if avg_loss[i] == 0.0:
            out[i] = 50.0
        else:
            rs = avg_gain[i] / avg_loss[i]
            out[i] = 100.0 - (100.0 / (1.0 + rs))
    return out"""
_RSI_SLOPE = """def rsi_slope(close, period=14, lookback=5):
    values = rsi(close, period)
    slope = [0.0] * len(values)
    for i in range(lookback, len(values)):
        slope[i] = values[i] - values[i - lookback]
    return slope"""
_STOCH_RSI = """def stoch_rsi(close, period=14):
    values = rsi(close, period)
    out = [50.0] * len(values)
    for i in range(period, len(values)):
        window = values[i - period + 1:i + 1]
        lo, hi = min(window), max(window)
        out[i] = 50.0 if hi == lo else 100.0 * (values[i] - lo) / (hi - lo)
    return out"""
_MA_TRAIL = """def moving_average(values, window=20):
    values = [float(x) for x in values]
    n = len(values)
    if window <= 1:
        return list(values)
    out = [0.0] * n
    acc = 0.0
    for i, x in enumerate(values):
        acc += x
        if i >= window:
            acc -= values[i - window]
        if i + 1 < window:
            out[i] = x
        else:
            out[i] = acc / window
    return out"""
_HOLD = """def hold_until_flip(raw):
    out = [0.0] * len(raw)
    last = 0.0
    for i, v in enumerate(raw):
        if v != 0:
            last = float(v)
        out[i] = last
    return out"""
_OHLC = """def ohlc_series(close, high, low):
    close = [float(x) for x in close]
    n = len(close)
    if high is None:
        high = list(close)
    else:
        high = [float(x) for x in high]
    if low is None:
        low = list(close)
    else:
        low = [float(x) for x in low]
    if len(high) != n:
        high = list(close)
    if len(low) != n:
        low = list(close)
    return close, high, low"""
_EMA = """def ema(values, period):
    values = [float(x) for x in values]
    n = len(values)
    out = [0.0] * n
    if n == 0:
        return out
    k = 2.0 / (period + 1.0)
    out[0] = values[0]
    i = 1
    while i < n:
        out[i] = values[i] * k + out[i - 1] * (1.0 - k)
        i += 1
    return out"""
_ROLLING_STD = """def rolling_std(values, window):
    n = len(values)
    out = [0.0] * n
    i = window - 1
    while i < n:
        chunk = values[i - window + 1:i + 1]
        mean = sum(chunk) / window
        var = sum((x - mean) ** 2 for x in chunk) / window
        out[i] = var ** 0.5
        i += 1
    return out"""
_TR = """def true_range(high, low, close):
    n = len(close)
    tr = [0.0] * n
    if n == 0:
        return tr
    tr[0] = high[0] - low[0]
    i = 1
    while i < n:
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        big = hl
        if hc > big:
            big = hc
        if lc > big:
            big = lc
        tr[i] = big
        i += 1
    return tr"""
_WILDER = """def wilder_smooth(values, period):
    n = len(values)
    out = [0.0] * n
    if n < period:
        return out
    out[period - 1] = sum(values[:period]) / period
    i = period
    while i < n:
        out[i] = (out[i - 1] * (period - 1) + values[i]) / period
        i += 1
    return out"""
_JQ_HEAD = """# JoinQuant strategy. Entries: initialize / handle_data
# Paste into 聚宽, then change SECURITY to that platform's code (e.g. 000001.XSHE).
SECURITY = '000001.XSHE'

"""
_JQ_TAIL = """
def initialize(context):
    g.security = SECURITY
    set_benchmark('000300.XSHG')
    set_option('use_real_price', True)

def handle_data(context, data):
    security = g.security
    hist = attribute_history(security, 200, '1d', ['close', 'volume', 'high', 'low'], skip_paused=True)
    close = [float(x) for x in hist['close']]
    volume = [float(x) for x in hist['volume']]
    high = [float(x) for x in hist['high']]
    low = [float(x) for x in hist['low']]
    if len(close) < 30:
        return
    last = compute_signal(close, volume, high, low)[-1]
    pos = context.portfolio.positions[security].total_amount
    if last > 0 and pos <= 0:
        order_target_percent(security, 1)
    elif last < 0 and pos > 0:
        order_target(security, 0)
"""
_PTRADE_HEAD = """# Ptrade strategy. Entries: initialize / handle_data
# Paste into Ptrade, then change SECURITY to that platform's code (e.g. 600570.SS).
SECURITY = '600570.SS'

"""
_PTRADE_TAIL = """
def initialize(context):
    g.security = SECURITY
    set_universe(g.security)

def handle_data(context, data):
    security = g.security
    close_df = get_history(200, '1d', 'close', security, fq=None, include=False)
    vol_df = get_history(200, '1d', 'volume', security, fq=None, include=False)
    high_df = get_history(200, '1d', 'high', security, fq=None, include=False)
    low_df = get_history(200, '1d', 'low', security, fq=None, include=False)
    close = [float(x) for x in close_df['close']]
    volume = [float(x) for x in vol_df['volume']]
    high = [float(x) for x in high_df['high']]
    low = [float(x) for x in low_df['low']]
    if len(close) < 30:
        return
    last = compute_signal(close, volume, high, low)[-1]
    amount = get_position(security).amount
    if last > 0 and amount <= 0:
        order_value(security, context.portfolio.cash)
    elif last < 0 and amount > 0:
        order_target(security, 0)
"""
_QMT_HEAD = """#coding:gbk
# QMT model. Entries: init / handlebar
# Paste into 迅投 QMT, then change SECURITY and set_account.
SECURITY = '000001.SZ'

"""
_QMT_TAIL = """
def init(ContextInfo):
    ContextInfo.security = SECURITY
    ContextInfo.set_universe([SECURITY])

def handlebar(ContextInfo):
    security = ContextInfo.security
    close_map = ContextInfo.get_history_data(200, '1d', 'close')
    vol_map = ContextInfo.get_history_data(200, '1d', 'volume')
    high_map = ContextInfo.get_history_data(200, '1d', 'high')
    low_map = ContextInfo.get_history_data(200, '1d', 'low')
    close = [float(x) for x in close_map.get(security, [])]
    volume = [float(x) for x in vol_map.get(security, [])]
    high = [float(x) for x in high_map.get(security, [])]
    low = [float(x) for x in low_map.get(security, [])]
    if len(close) < 30:
        return
    last = compute_signal(close, volume, high, low)[-1]
    account = ''
    if last > 0:
        passorder(23, 1101, account, security, 5, -1, 100, 'rsi', 1, '', ContextInfo)
    elif last < 0:
        passorder(24, 1101, account, security, 5, -1, 100, 'rsi', 1, '', ContextInfo)
"""


def spec_by_id(factor_id: str) -> FactorSpec | None:
    from pulsar.research.rsi.miner import spec_by_id as live

    return live(factor_id)


def factor_catalog(*, include_noise: bool = False) -> list[dict]:
    return [
        public_factor(spec)
        for spec in candidate_universe()
        if include_noise or spec.kind != "noise"
    ]


def public_factor(spec: FactorSpec) -> dict:
    params = dict(spec.params)
    return {
        "id": spec.id,
        "name": spec.name,
        "family": spec.family,
        "kind": spec.kind,
        "params": params,
        "description": spec.description,
        "complexity": spec.complexity,
        "source": spec.source,
        "formula": formula_text(spec),
        "rule": rule_text(spec),
        "python": python_text(spec, "joinquant"),
        "python_ptrade": python_text(spec, "ptrade"),
        "python_qmt": python_text(spec, "qmt"),
    }


def rule_text(spec: FactorSpec) -> str:
    p = spec.params
    period = int(p.get("period", 14))
    os_ = p.get("oversold")
    ob = p.get("overbought")
    look = int(p.get("lookback", 5))
    if spec.kind == "rsi_mean_reversion":
        return f"RSI({period}) < {os_} → 多；RSI({period}) > {ob} → 空；持有至反向"
    if spec.kind == "rsi_slope":
        return (
            f"RSI({period}) < {os_} 且 ΔRSI({look}) > 0 → 多；"
            f"RSI({period}) > {ob} 且 ΔRSI({look}) < 0 → 空；持有至反向"
        )
    if spec.kind == "stoch_rsi":
        return f"StochRSI({period}) < {os_} → 多；StochRSI({period}) > {ob} → 空；持有至反向"
    if spec.kind == "rsi_divergence":
        return (
            f"{look} 根内价新低且 RSI 未新低 → 多；"
            f"价新高且 RSI 未新高 → 空；持有至反向"
        )
    if spec.kind == "rsi_volume":
        return (
            f"RSI({period}) < {os_} 且量 > 过去 20 根均量 → 多；"
            f"RSI({period}) > {ob} 且量 > 过去 20 根均量 → 空；持有至反向"
        )
    if spec.kind == "rsi_trend":
        thresh = p.get("threshold", 50)
        return f"RSI({period}) > {thresh} → 多；RSI({period}) < {thresh} → 空；持有至反向"
    if spec.kind == "tsmom":
        lookback = int(p.get("lookback", 480))
        skip = int(p.get("skip", 24))
        return f"收盘相对 {lookback}+{skip} 根前的收益为正 → 多；为负 → 空"
    if spec.kind == "ma_cross":
        fast = int(p.get("fast", 20))
        slow = int(p.get("slow", 50))
        return f"SMA({fast}) > SMA({slow}) → 多；SMA({fast}) < SMA({slow}) → 空"
    if spec.kind == "macd":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        signal = int(p.get("signal", 9))
        return f"MACD({fast},{slow}) 柱 > 0 → 多；柱 < 0 → 空。信号 EMA({signal})"
    if spec.kind == "bollinger":
        nstd = p.get("nstd", 2.0)
        return f"收盘 < 布林下轨 SMA({period})-{nstd}σ → 多；> 上轨 → 空；持有至反向"
    if spec.kind == "stoch":
        smooth = int(p.get("smooth", 3))
        return f"%D({period},{smooth}) < {os_} → 多；> {ob} → 空；持有至反向"
    if spec.kind == "cci":
        return f"CCI({period}) < {os_} → 多；> {ob} → 空；持有至反向"
    if spec.kind == "willr":
        return f"Williams %R({period}) < {os_} → 多；> {ob} → 空；持有至反向"
    if spec.kind == "donchian":
        return f"收盘突破前 {period} 根最高 → 多；跌破前 {period} 根最低 → 空；持有至反向"
    if spec.kind == "roc":
        return f"ROC({period}) > 0 → 多；< 0 → 空"
    if spec.kind == "ema_cross":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        return f"EMA({fast}) > EMA({slow}) → 多；EMA({fast}) < EMA({slow}) → 空"
    if spec.kind == "keltner":
        natr = p.get("natr", 2.0)
        return f"收盘 > EMA({period})+{natr} ATR → 多；< EMA({period})-{natr} ATR → 空；持有至反向"
    if spec.kind == "mfi":
        return f"MFI({period}) < {os_} → 多；> {ob} → 空；持有至反向"
    if spec.kind == "adx":
        thresh = p.get("threshold", 25)
        return f"ADX({period}) > {thresh} 且 +DI > −DI → 多；−DI > +DI → 空；弱趋势空仓"
    if spec.kind == "obv_ma":
        return f"OBV > SMA(OBV,{period}) → 多；< SMA → 空"
    if spec.kind == "noise":
        return f"随机 ∈ {{-1, 0, 1}}，种子 {p.get('seed', 99)}。负对照，永不晋升"
    return spec.description


def formula_text(spec: FactorSpec) -> str:
    p = spec.params
    period = int(p.get("period", 14))
    os_ = p.get("oversold")
    ob = p.get("overbought")
    look = int(p.get("lookback", 5))
    seed = p.get("seed", 99)
    rsi = (
        f"delta[t] = close[t] - close[t-1]\n"
        f"AG[t], AL[t] = Wilder({period}) of max(delta, 0), max(-delta, 0)\n"
        f"RSI[t] = 100 - 100 / (1 + AG[t] / AL[t])    (AL[t] = 0 → 50)"
    )
    hold = "position = hold_until_flip(signal)"
    if spec.kind == "rsi_mean_reversion":
        return (
            f"{rsi}\n"
            f"signal[t] = +1 if RSI[t] < {os_} else -1 if RSI[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "rsi_slope":
        return (
            f"{rsi}\n"
            f"slope[t] = RSI[t] - RSI[t-{look}]\n"
            f"signal[t] = +1 if RSI[t] < {os_} and slope[t] > 0 else -1 if RSI[t] > {ob} and slope[t] < 0 else 0\n"
            f"{hold}"
        )
    if spec.kind == "stoch_rsi":
        return (
            f"{rsi}\n"
            f"StochRSI[t] = 100 * (RSI[t] - min(RSI[t-{period}+1..t])) / (max - min)    (range 0 → 50)\n"
            f"signal[t] = +1 if StochRSI[t] < {os_} else -1 if StochRSI[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "rsi_divergence":
        return (
            f"{rsi}\n"
            f"window = {look}\n"
            f"signal[t] = +1 if close[t] <= min(close[t-window:t]) and RSI[t] > min(RSI[t-window:t])\n"
            f"          | -1 if close[t] >= max(close[t-window:t]) and RSI[t] < max(RSI[t-window:t])\n"
            f"          | 0 otherwise\n"
            f"{hold}"
        )
    if spec.kind == "rsi_volume":
        return (
            f"{rsi}\n"
            f"vol_ma[t] = SMA(volume[t-19..t], 20)    (t < 20 → volume[t])\n"
            f"signal[t] = +1 if RSI[t] < {os_} and volume[t] > vol_ma[t] else -1 if RSI[t] > {ob} and volume[t] > vol_ma[t] else 0\n"
            f"{hold}"
        )
    if spec.kind == "rsi_trend":
        thresh = p.get("threshold", 50)
        return (
            f"{rsi}\n"
            f"signal[t] = +1 if RSI[t] > {thresh} else -1 if RSI[t] < {thresh} else 0\n"
            f"{hold}"
        )
    if spec.kind == "tsmom":
        lookback = int(p.get("lookback", 480))
        skip = int(p.get("skip", 24))
        need = lookback + skip
        return (
            f"{spec.id}: time-series momentum on close\n"
            f"ret[t] = close[t-{skip}] / close[t-{need}] - 1\n"
            f"signal[t] = +1 if ret[t] > 0 else -1 if ret[t] < 0 else 0    (t < {need} → 0)"
        )
    if spec.kind == "ma_cross":
        fast = int(p.get("fast", 20))
        slow = int(p.get("slow", 50))
        return (
            f"{spec.id}: SMA cross on close\n"
            f"fast[t] = SMA(close, {fast}); slow[t] = SMA(close, {slow})\n"
            f"signal[t] = +1 if fast[t] > slow[t] else -1 if fast[t] < slow[t] else 0"
        )
    if spec.kind == "macd":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        signal = int(p.get("signal", 9))
        warm = slow + signal - 1
        return (
            f"{spec.id}: Appel MACD histogram on close\n"
            f"macd[t] = EMA(close, {fast}) - EMA(close, {slow})\n"
            f"sig[t] = EMA(macd, {signal})\n"
            f"hist[t] = macd[t] - sig[t]\n"
            f"signal[t] = +1 if hist[t] > 0 else -1 if hist[t] < 0 else 0    (t < {warm} → 0)"
        )
    if spec.kind == "bollinger":
        nstd = p.get("nstd", 2.0)
        return (
            f"{spec.id}: Bollinger mean reversion on close\n"
            f"mid[t] = SMA(close, {period}); sd[t] = population stdev(close, {period})\n"
            f"signal[t] = +1 if close[t] < mid[t] - {nstd}*sd[t] else -1 if close[t] > mid[t] + {nstd}*sd[t] else 0\n"
            f"{hold}"
        )
    if spec.kind == "stoch":
        smooth = int(p.get("smooth", 3))
        return (
            f"{spec.id}: Lane stochastic %D on high/low/close\n"
            f"%K[t] = 100 * (close[t] - min(low[t-{period}+1..t])) / (max(high) - min(low))\n"
            f"%D[t] = SMA(%K, {smooth})\n"
            f"signal[t] = +1 if %D[t] < {os_} else -1 if %D[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "cci":
        return (
            f"{spec.id}: Lambert CCI on typical price\n"
            f"tp[t] = (high[t] + low[t] + close[t]) / 3\n"
            f"cci[t] = (tp[t] - SMA(tp, {period})) / (0.015 * mean_dev(tp, {period}))\n"
            f"signal[t] = +1 if cci[t] < {os_} else -1 if cci[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "willr":
        return (
            f"{spec.id}: Williams %R on high/low/close\n"
            f"%R[t] = -100 * (max(high[t-{period}+1..t]) - close[t]) / (max(high) - min(low))\n"
            f"signal[t] = +1 if %R[t] < {os_} else -1 if %R[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "donchian":
        return (
            f"{spec.id}: Donchian breakout, prior window exclusive of t\n"
            f"signal[t] = +1 if close[t] > max(high[t-{period}:t]) else -1 if close[t] < min(low[t-{period}:t]) else 0\n"
            f"{hold}"
        )
    if spec.kind == "roc":
        return (
            f"{spec.id}: rate of change on close\n"
            f"roc[t] = close[t] / close[t-{period}] - 1\n"
            f"signal[t] = +1 if roc[t] > 0 else -1 if roc[t] < 0 else 0"
        )
    if spec.kind == "ema_cross":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        return (
            f"{spec.id}: EMA cross on close\n"
            f"fast[t] = EMA(close, {fast}); slow[t] = EMA(close, {slow})\n"
            f"signal[t] = +1 if fast[t] > slow[t] else -1 if fast[t] < slow[t] else 0"
        )
    if spec.kind == "keltner":
        natr = p.get("natr", 2.0)
        return (
            f"{spec.id}: Keltner ATR envelope on high/low/close\n"
            f"mid[t] = EMA(close, {period}); atr[t] = Wilder({period}) of true range\n"
            f"signal[t] = +1 if close[t] > mid[t] + {natr}*atr[t] else -1 if close[t] < mid[t] - {natr}*atr[t] else 0\n"
            f"{hold}"
        )
    if spec.kind == "mfi":
        return (
            f"{spec.id}: Money Flow Index on typical price * volume\n"
            f"tp[t] = (high+low+close)/3; mf[t] = tp[t]*volume[t]\n"
            f"MFI[t] = 100 - 100 / (1 + pos_mf / neg_mf) over {period}\n"
            f"signal[t] = +1 if MFI[t] < {os_} else -1 if MFI[t] > {ob} else 0\n"
            f"{hold}"
        )
    if spec.kind == "adx":
        thresh = p.get("threshold", 25)
        return (
            f"{spec.id}: Wilder DMI / ADX on high/low/close\n"
            f"+DI, -DI, ADX = Wilder({period}) of directional movement\n"
            f"signal[t] = +1 if ADX[t] > {thresh} and +DI > -DI else -1 if ADX[t] > {thresh} and -DI > +DI else 0"
        )
    if spec.kind == "obv_ma":
        return (
            f"{spec.id}: On-balance volume vs SMA\n"
            f"obv[t] = obv[t-1] + sign(close[t]-close[t-1]) * volume[t]\n"
            f"signal[t] = +1 if obv[t] > SMA(obv, {period}) else -1 if obv[t] < SMA(obv, {period}) else 0"
        )
    if spec.kind == "noise":
        return (
            f"signal[t] ~ Uniform{{-1, 0, +1}}    seed {seed}\n"
            "随机负对照，永不晋升"
        )
    return spec.description


def python_text(spec: FactorSpec, platform: str = "joinquant") -> str:
    core = _core_python(spec)
    if platform == "ptrade":
        return _PTRADE_HEAD + core + _PTRADE_TAIL
    if platform == "qmt":
        return _QMT_HEAD + core + _QMT_TAIL
    return _JQ_HEAD + core + _JQ_TAIL


def _indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line if line else line for line in text.splitlines())


def _helpers_for(spec: FactorSpec) -> str:
    kind = spec.kind
    if kind == "noise":
        return ""
    if kind == "tsmom":
        return ""
    if kind == "ma_cross":
        return _MA_TRAIL + "\n\n"
    if kind == "roc":
        return ""
    parts: list[str] = []
    if kind.startswith("rsi") or kind == "stoch_rsi":
        parts.append(_RSI)
        if kind == "rsi_slope":
            parts.append(_RSI_SLOPE)
        if kind == "stoch_rsi":
            parts.append(_STOCH_RSI)
        if kind == "rsi_volume":
            parts.append(_MA_TRAIL)
        parts.append(_HOLD)
        return "\n\n".join(parts) + "\n\n"
    if kind in {"stoch", "cci", "willr", "donchian", "keltner", "mfi", "adx"}:
        parts.append(_OHLC)
    if kind in {"macd", "ema_cross", "keltner"}:
        parts.append(_EMA)
    if kind == "bollinger":
        parts.extend([_MA_TRAIL, _ROLLING_STD, _HOLD])
    if kind == "stoch":
        parts.extend([_MA_TRAIL, _HOLD])
    if kind in {"cci", "willr", "donchian", "mfi"}:
        parts.append(_HOLD)
    if kind in {"keltner", "adx"}:
        parts.extend([_TR, _WILDER])
        if kind == "keltner":
            parts.append(_HOLD)
    if kind == "obv_ma":
        parts.append(_MA_TRAIL)
    return ("\n\n".join(parts) + "\n\n") if parts else ""


def _core_python(spec: FactorSpec) -> str:
    helpers = _helpers_for(spec)
    body = _indent(_compute_body(spec).rstrip(), "    ")
    return f"{helpers}def compute_signal(close, volume=None, high=None, low=None):\n{body}\n"


def _compute_body(spec: FactorSpec) -> str:
    p = spec.params
    period = int(p.get("period", 14))
    os_ = p.get("oversold")
    ob = p.get("overbought")
    look = int(p.get("lookback", 5))
    seed = int(p.get("seed", 99))
    if spec.kind == "rsi_mean_reversion":
        return f"""values = rsi(close, {period})
raw = [0.0] * len(values)
for i, v in enumerate(values):
    if v < {os_}:
        raw[i] = 1.0
    elif v > {ob}:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "rsi_slope":
        return f"""values = rsi(close, {period})
slope = rsi_slope(close, {period}, {look})
raw = [0.0] * len(values)
for i, v in enumerate(values):
    if v < {os_} and slope[i] > 0:
        raw[i] = 1.0
    elif v > {ob} and slope[i] < 0:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "stoch_rsi":
        return f"""values = stoch_rsi(close, {period})
raw = [0.0] * len(values)
for i, v in enumerate(values):
    if v < {os_}:
        raw[i] = 1.0
    elif v > {ob}:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "rsi_divergence":
        return f"""close = [float(x) for x in close]
values = rsi(close, {period})
look = {look}
raw = [0.0] * len(close)
for i in range(look, len(close)):
    price_window = close[i - look:i]
    rsi_window = values[i - look:i]
    price_ll = close[i] <= min(price_window)
    rsi_hl = values[i] > min(rsi_window)
    price_hh = close[i] >= max(price_window)
    rsi_lh = values[i] < max(rsi_window)
    if price_ll and rsi_hl:
        raw[i] = 1.0
    elif price_hh and rsi_lh:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "rsi_volume":
        return f"""values = rsi(close, {period})
if volume is None:
    vol = [1.0] * len(values)
else:
    vol = [float(x) for x in volume]
vol_ma = moving_average(vol, 20)
raw = [0.0] * len(values)
for i, v in enumerate(values):
    if v < {os_} and vol[i] > vol_ma[i]:
        raw[i] = 1.0
    elif v > {ob} and vol[i] > vol_ma[i]:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "rsi_trend":
        thresh = float(p.get("threshold", 50))
        return f"""values = rsi(close, {period})
raw = [0.0] * len(values)
for i, v in enumerate(values):
    if v > {thresh}:
        raw[i] = 1.0
    elif v < {thresh}:
        raw[i] = -1.0
return hold_until_flip(raw)
"""
    if spec.kind == "tsmom":
        lookback = int(p.get("lookback", 480))
        skip = int(p.get("skip", 24))
        need = lookback + skip
        return f"""close = [float(x) for x in close]
n = len(close)
out = [0.0] * n
need = {need}
skip = {skip}
for i in range(need, n):
    older = close[i - need]
    if older == 0:
        continue
    ret = close[i - skip] / older - 1.0
    if ret > 0:
        out[i] = 1.0
    elif ret < 0:
        out[i] = -1.0
return out
"""
    if spec.kind == "ma_cross":
        fast = int(p.get("fast", 20))
        slow = int(p.get("slow", 50))
        return f"""close = [float(x) for x in close]
fast = moving_average(close, {fast})
slow = moving_average(close, {slow})
out = [0.0] * len(close)
warm = {slow} - 1
i = 0
while i < len(close):
    if i >= warm:
        a = fast[i]
        b = slow[i]
        if a > b:
            out[i] = 1.0
        elif a < b:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "macd":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        signal = int(p.get("signal", 9))
        warm = slow + signal - 1
        return f"""close = [float(x) for x in close]
line = ema(close, {fast})
slow_ema = ema(close, {slow})
macd = [line[i] - slow_ema[i] for i in range(len(close))]
sig = ema(macd, {signal})
out = [0.0] * len(close)
warm = {warm}
i = 0
while i < len(close):
    if i >= warm:
        hist = macd[i] - sig[i]
        if hist > 0:
            out[i] = 1.0
        elif hist < 0:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "bollinger":
        nstd = float(p.get("nstd", 2.0))
        return f"""close = [float(x) for x in close]
period = {period}
mid = moving_average(close, period)
sd = rolling_std(close, period)
raw = [0.0] * len(close)
i = period - 1
while i < len(close):
    if close[i] < mid[i] - {nstd} * sd[i]:
        raw[i] = 1.0
    elif close[i] > mid[i] + {nstd} * sd[i]:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "stoch":
        smooth = int(p.get("smooth", 3))
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
n = len(close)
k = [50.0] * n
i = period - 1
while i < n:
    hh = max(high[i - period + 1:i + 1])
    ll = min(low[i - period + 1:i + 1])
    k[i] = 50.0 if hh == ll else 100.0 * (close[i] - ll) / (hh - ll)
    i += 1
d = moving_average(k, {smooth})
raw = [0.0] * n
i = period - 1
while i < n:
    if d[i] < {os_}:
        raw[i] = 1.0
    elif d[i] > {ob}:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "cci":
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
n = len(close)
tp = [(high[i] + low[i] + close[i]) / 3.0 for i in range(n)]
raw = [0.0] * n
i = period - 1
while i < n:
    chunk = tp[i - period + 1:i + 1]
    mean = sum(chunk) / period
    md = sum(abs(x - mean) for x in chunk) / period
    cci = 0.0 if md == 0.0 else (tp[i] - mean) / (0.015 * md)
    if cci < {os_}:
        raw[i] = 1.0
    elif cci > {ob}:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "willr":
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
n = len(close)
raw = [0.0] * n
i = period - 1
while i < n:
    hh = max(high[i - period + 1:i + 1])
    ll = min(low[i - period + 1:i + 1])
    wr = -50.0 if hh == ll else -100.0 * (hh - close[i]) / (hh - ll)
    if wr < {os_}:
        raw[i] = 1.0
    elif wr > {ob}:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "donchian":
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
n = len(close)
raw = [0.0] * n
i = period
while i < n:
    hh = max(high[i - period:i])
    ll = min(low[i - period:i])
    if close[i] > hh:
        raw[i] = 1.0
    elif close[i] < ll:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "roc":
        return f"""close = [float(x) for x in close]
period = {period}
n = len(close)
out = [0.0] * n
i = period
while i < n:
    older = close[i - period]
    if older != 0:
        ret = close[i] / older - 1.0
        if ret > 0:
            out[i] = 1.0
        elif ret < 0:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "ema_cross":
        fast = int(p.get("fast", 12))
        slow = int(p.get("slow", 26))
        return f"""close = [float(x) for x in close]
fast = ema(close, {fast})
slow = ema(close, {slow})
out = [0.0] * len(close)
warm = {slow} - 1
i = 0
while i < len(close):
    if i >= warm:
        if fast[i] > slow[i]:
            out[i] = 1.0
        elif fast[i] < slow[i]:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "keltner":
        natr = float(p.get("natr", 2.0))
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
mid = ema(close, period)
atr = wilder_smooth(true_range(high, low, close), period)
raw = [0.0] * len(close)
i = period - 1
while i < len(close):
    if close[i] > mid[i] + {natr} * atr[i]:
        raw[i] = 1.0
    elif close[i] < mid[i] - {natr} * atr[i]:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "mfi":
        return f"""close, high, low = ohlc_series(close, high, low)
if volume is None:
    volume = [1.0] * len(close)
else:
    volume = [float(x) for x in volume]
period = {period}
n = len(close)
tp = [(high[i] + low[i] + close[i]) / 3.0 for i in range(n)]
pos = [0.0] * n
neg = [0.0] * n
i = 1
while i < n:
    flow = tp[i] * volume[i]
    if tp[i] > tp[i - 1]:
        pos[i] = flow
    elif tp[i] < tp[i - 1]:
        neg[i] = flow
    i += 1
raw = [0.0] * n
i = period
while i < n:
    ps = sum(pos[i - period + 1:i + 1])
    ns = sum(neg[i - period + 1:i + 1])
    if ns == 0.0:
        mfi = 50.0 if ps == 0.0 else 100.0
    else:
        mfi = 100.0 - 100.0 / (1.0 + ps / ns)
    if mfi < {os_}:
        raw[i] = 1.0
    elif mfi > {ob}:
        raw[i] = -1.0
    i += 1
return hold_until_flip(raw)
"""
    if spec.kind == "adx":
        thresh = float(p.get("threshold", 25))
        return f"""close, high, low = ohlc_series(close, high, low)
period = {period}
n = len(close)
plus_dm = [0.0] * n
minus_dm = [0.0] * n
i = 1
while i < n:
    up = high[i] - high[i - 1]
    down = low[i - 1] - low[i]
    if up > down and up > 0:
        plus_dm[i] = up
    if down > up and down > 0:
        minus_dm[i] = down
    i += 1
atr = wilder_smooth(true_range(high, low, close), period)
sm_plus = wilder_smooth(plus_dm, period)
sm_minus = wilder_smooth(minus_dm, period)
plus_di = [0.0] * n
minus_di = [0.0] * n
dx = [0.0] * n
i = period - 1
while i < n:
    if atr[i] != 0:
        plus_di[i] = 100.0 * sm_plus[i] / atr[i]
        minus_di[i] = 100.0 * sm_minus[i] / atr[i]
        denom = plus_di[i] + minus_di[i]
        if denom != 0:
            dx[i] = 100.0 * abs(plus_di[i] - minus_di[i]) / denom
    i += 1
adx = [0.0] * n
first = period - 1
adx_at = first + period - 1
if n > adx_at:
    adx[adx_at] = sum(dx[first:first + period]) / period
    i = adx_at + 1
    while i < n:
        adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period
        i += 1
out = [0.0] * n
i = adx_at
while i < n:
    if adx[i] > {thresh}:
        if plus_di[i] > minus_di[i]:
            out[i] = 1.0
        elif minus_di[i] > plus_di[i]:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "obv_ma":
        return f"""close = [float(x) for x in close]
if volume is None:
    volume = [1.0] * len(close)
else:
    volume = [float(x) for x in volume]
n = len(close)
obv = [0.0] * n
i = 1
while i < n:
    if close[i] > close[i - 1]:
        obv[i] = obv[i - 1] + volume[i]
    elif close[i] < close[i - 1]:
        obv[i] = obv[i - 1] - volume[i]
    else:
        obv[i] = obv[i - 1]
    i += 1
period = {period}
ma = moving_average(obv, period)
out = [0.0] * n
warm = period - 1
i = 0
while i < n:
    if i >= warm:
        if obv[i] > ma[i]:
            out[i] = 1.0
        elif obv[i] < ma[i]:
            out[i] = -1.0
    i += 1
return out
"""
    if spec.kind == "noise":
        return f"""out = []
state = {seed}
for _ in close:
    state = (1103515245 * state + 12345) % 2147483648
    out.append([-1.0, 0.0, 1.0][state % 3])
return out
"""
    return """return [0.0] * len(close)
"""


CATALOG: dict[str, FactorSpec] = {spec.id: spec for spec in candidate_universe()}
