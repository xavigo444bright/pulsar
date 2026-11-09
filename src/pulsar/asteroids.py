"""Named strategy packs. UI copy: 小行星. One pack = one (factor, sleeve)."""

from __future__ import annotations

from pulsar.research.rsi.family import FactorSpec
from pulsar.sleeves import SLEEVE_BY_ID

KIND_HYPOTHESIS_ZH = {
    "rsi_mean_reversion": "价格离开中枢过远会往回靠。RSI 过冷偏买、过热偏卖，只在本资产线的流动标的上成立。",
    "rsi_slope": "不能只看 RSI 极值，还要等它拐头。拐头确认后的均值回归，应比裸 RSI(14) 更稳。",
    "stoch_rsi": "StochRSI 把相对强弱再标准化，极端区比原始 RSI 更敏感，也更容易假信号，必须仍赢过现任冠军。",
    "rsi_divergence": "价格新低而 RSI 未新低（或相反）是动能衰竭。这是更慢的假设，换手不该爆。",
    "rsi_volume": "RSI 极端只有放量才算数。无量的超买超卖当作噪声。",
    "rsi_trend": "相对强弱当趋势滤镜：站上 50 偏多，跌破 50 偏空。这不是超买超卖。",
    "tsmom": "过去一段时间自己的收益符号会延续。这是时间序列动量，不是截面排名。",
    "ma_cross": "快均线在慢均线之上是趋势多头，之下是空头。滞后，但方向清楚。",
    "macd": "MACD 柱在零轴上是多头动能，之下是空头。会在震荡里反复翻脸，必须仍赢过现任冠军。",
    "bollinger": "价格打出布林带会往中轨靠。宽带行情里假突破多，必须用费用和留出检验。",
    "stoch": "随机指标进超卖偏买、超买偏卖。这是 Lane 的高低收盘随机，不是 StochRSI。",
    "cci": "典型价格偏离均线过远会回归。CCI 对趋势市会长时间钝在极端区。",
    "willr": "威廉指标看收盘在高低区间的位置。超卖偏买，但单边市会钝。",
    "donchian": "收盘突破前 N 根最高/最低是通道突破。震荡市会连续止损。",
    "roc": "近端收益率的符号就是仓位。短窗口噪声大，必须过费用门。",
    "ema_cross": "指数均线交叉比简单均线更贴价格，同样会在震荡里来回打脸。",
    "keltner": "收盘打出 ATR 通道是波动突破。和布林不同，宽度跟真实波幅走。",
    "mfi": "价量齐到极端才算超买超卖。无量的价格波动不当信号。",
    "adx": "只有 ADX 够强才跟方向。弱趋势空仓，避免把震荡当成趋势。",
    "obv_ma": "能量潮在均线之上是资金流入。量价背离时这个假设先死。",
    "noise": "随机对照，不是策略。必须永远拒绝。",
}

KIND_NAME_ZH = {
    "rsi_mean_reversion": "RSI均值回归",
    "rsi_slope": "RSI拐头",
    "stoch_rsi": "StochRSI",
    "rsi_divergence": "RSI背离",
    "rsi_volume": "RSI放量",
    "rsi_trend": "RSI趋势",
    "tsmom": "时间序列动量",
    "ma_cross": "均线交叉",
    "macd": "MACD",
    "bollinger": "布林带",
    "stoch": "随机指标",
    "cci": "CCI",
    "willr": "威廉指标",
    "donchian": "唐奇安",
    "roc": "变动率",
    "ema_cross": "指数均线",
    "keltner": "凯尔特纳",
    "mfi": "资金流量",
    "adx": "ADX",
    "obv_ma": "能量潮",
    "noise": "噪声对照",
}


def asteroid_id(factor_id: str, sleeve_id: str) -> str:
    return f"ast_{factor_id}_{sleeve_id}"


def factor_short(spec: FactorSpec) -> str:
    if spec.id == "rsi2_mr":
        return "RSI(2)"
    if spec.id == "rsi7_mr":
        return "RSI(7)"
    if spec.id == "rsi21_mr":
        return "RSI(21)"
    if spec.id == "rsi14_mr":
        return "RSI(14)基线"
    return KIND_NAME_ZH.get(spec.kind, spec.name)


def benchmark_label(spec: FactorSpec) -> str:
    if spec.id == "rsi14_mr":
        return "RSI(14)"
    return factor_short(spec)


def seed_name(spec: FactorSpec, sleeve_id: str) -> str:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    label = sleeve.label_zh if sleeve else sleeve_id
    return f"{factor_short(spec)} · {label}"


def seed_hypothesis(spec: FactorSpec) -> str:
    return KIND_HYPOTHESIS_ZH.get(spec.kind, spec.description)
