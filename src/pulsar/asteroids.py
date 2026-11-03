"""Named strategy packs. UI copy: 小行星. One pack = one (factor, sleeve)."""

from __future__ import annotations

from pulsar.research.rsi.family import FactorSpec
from pulsar.sleeves import SLEEVE_BY_ID

KIND_HYPOTHESIS_ZH = {
    "rsi_mean_reversion": "价格离开中枢过远会往回靠。RSI 过冷偏买、过热偏卖，只在本资产线的流动标的上成立。",
    "rsi_slope": "不能只看 RSI 极值，还要等它拐头。拐头确认后的均值回归，应比裸 RSI(14) 更稳。",
    "stoch_rsi": "StochRSI 把相对强弱再标准化，极端区比原始 RSI 更敏感，也更容易假信号，必须仍赢过 RSI(14)。",
    "rsi_divergence": "价格新低而 RSI 未新低（或相反）是动能衰竭。这是更慢的假设，换手不该爆。",
    "rsi_volume": "RSI 极端只有放量才算数。无量的超买超卖当作噪声。",
    "noise": "随机对照，不是策略。必须永远拒绝。",
}

KIND_NAME_ZH = {
    "rsi_mean_reversion": "RSI均值回归",
    "rsi_slope": "RSI拐头",
    "stoch_rsi": "StochRSI",
    "rsi_divergence": "RSI背离",
    "rsi_volume": "RSI放量",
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


def seed_name(spec: FactorSpec, sleeve_id: str) -> str:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    label = sleeve.label_zh if sleeve else sleeve_id
    return f"{factor_short(spec)} · {label}"


def seed_hypothesis(spec: FactorSpec) -> str:
    return KIND_HYPOTHESIS_ZH.get(spec.kind, spec.description)
