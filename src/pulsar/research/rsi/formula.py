"""Reconstructable RSI-family formula + Python. Display only; signals still run from family.py."""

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
    hist = attribute_history(security, 200, '1d', ['close', 'volume'], skip_paused=True)
    close = [float(x) for x in hist['close']]
    volume = [float(x) for x in hist['volume']]
    if len(close) < 30:
        return
    last = compute_signal(close, volume)[-1]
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
    close = [float(x) for x in close_df['close']]
    volume = [float(x) for x in vol_df['volume']]
    if len(close) < 30:
        return
    last = compute_signal(close, volume)[-1]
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
    close = [float(x) for x in close_map.get(security, [])]
    volume = [float(x) for x in vol_map.get(security, [])]
    if len(close) < 30:
        return
    last = compute_signal(close, volume)[-1]
    account = ''
    if last > 0:
        passorder(23, 1101, account, security, 5, -1, 100, 'rsi', 1, '', ContextInfo)
    elif last < 0:
        passorder(24, 1101, account, security, 5, -1, 100, 'rsi', 1, '', ContextInfo)
"""


def spec_by_id(factor_id: str) -> FactorSpec | None:
    return CATALOG.get(str(factor_id or ""))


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
    if spec.kind == "noise":
        return ""
    parts = [_RSI]
    if spec.kind == "rsi_slope":
        parts.append(_RSI_SLOPE)
    if spec.kind == "stoch_rsi":
        parts.append(_STOCH_RSI)
    if spec.kind == "rsi_volume":
        parts.append(_MA_TRAIL)
    parts.append(_HOLD)
    return "\n\n".join(parts) + "\n\n"


def _core_python(spec: FactorSpec) -> str:
    helpers = _helpers_for(spec)
    body = _indent(_compute_body(spec).rstrip(), "    ")
    return f"{helpers}def compute_signal(close, volume=None):\n{body}\n"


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
