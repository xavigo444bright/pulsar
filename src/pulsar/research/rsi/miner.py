from __future__ import annotations

from pulsar.research.rsi.family import SEEDS, FactorSpec
from pulsar.research.sources import VALIDATED_SPECS

_USER_SPECS: list[FactorSpec] = []

EXTRA_SPECS: list[FactorSpec] = [
    FactorSpec(
        id="rsi21_mr",
        name="RSI(21) mean reversion",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 21, "oversold": 30, "overbought": 70},
        description="Slower RSI mean reversion.",
        complexity=1,
        source="Wilder 1978",
    ),
    FactorSpec(
        id="rsi2_mr",
        name="RSI(2) mean reversion",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 2, "oversold": 10, "overbought": 90},
        description="Connors-style RSI(2).",
        complexity=1,
        source="Connors, Short Term Trading Strategies That Work",
    ),
    FactorSpec(
        id="noise_control",
        name="Random noise control",
        family="rsi",
        kind="noise",
        params={"seed": 99},
        description="Negative control. Must never promote.",
        complexity=9,
        source="internal control",
    ),
]


def bind_user_horses(specs: list[FactorSpec] | None) -> None:
    global _USER_SPECS
    _USER_SPECS = list(specs or [])


def candidate_universe() -> list[FactorSpec]:
    """Closed catalog: seeds, extras, published horses, user-granted horses."""
    seen: set[str] = set()
    out: list[FactorSpec] = []
    for spec in [*SEEDS, *EXTRA_SPECS, *VALIDATED_SPECS, *_USER_SPECS]:
        if spec.id in seen:
            continue
        seen.add(spec.id)
        out.append(spec)
    return out


def spec_by_id(factor_id: str) -> FactorSpec | None:
    wanted = str(factor_id or "")
    for spec in candidate_universe():
        if spec.id == wanted:
            return spec
    return None


def describe_for_llm(specs: list[FactorSpec]) -> str:
    lines = [
        "Pick only registered catalog horses: relative strength, MACD, Bollinger, stochastic, CCI,",
        "Williams %R, Donchian, ROC, EMA/SMA cross, Keltner, MFI, ADX, OBV, time-series momentum.",
        "Do not invent a new operator. User-granted published K-line horses are already in this list.",
        "A new horse must beat the sleeve champion on the same cost model. RSI(14) is the seed champion.",
    ]
    for spec in specs:
        lines.append(f"- {spec.id}: {spec.name} :: {spec.description} params={spec.params}")
    return "\n".join(lines)
