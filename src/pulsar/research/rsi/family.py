from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl, score_to_signal
from pulsar.research.rsi.indicators import (
    adx_signal,
    bollinger_mr_signal,
    cci_signal,
    donchian_signal,
    ema_cross_signal,
    keltner_signal,
    ma_cross_signal,
    macd_hist_signal,
    mfi_signal,
    obv_ma_signal,
    rolling_mean,
    roc_signal,
    rsi,
    rsi_slope,
    stoch_rsi,
    stoch_signal,
    tsmom_signal,
    willr_signal,
)

SignalFn = Callable[[dict[str, np.ndarray]], np.ndarray]
RACE_FAMILIES = {"rsi", "momentum", "trend", "volatility", "oscillator", "volume", "dsl"}


@dataclass(frozen=True)
class FactorSpec:
    id: str
    name: str
    family: str
    kind: str
    params: dict
    description: str
    complexity: int
    source: str = ""


def signal_from_spec(spec: FactorSpec) -> SignalFn:
    kind = spec.kind
    p = spec.params

    def _rsi_mr(arrays: dict[str, np.ndarray]) -> np.ndarray:
        values = rsi(arrays["close"], int(p.get("period", 14)))
        sig = np.zeros_like(values)
        sig[values < float(p.get("oversold", 30))] = 1.0
        sig[values > float(p.get("overbought", 70))] = -1.0
        return _hold(sig)

    def _rsi_slope_mr(arrays: dict[str, np.ndarray]) -> np.ndarray:
        values = rsi(arrays["close"], int(p.get("period", 14)))
        slope = rsi_slope(arrays["close"], int(p.get("period", 14)), int(p.get("lookback", 5)))
        sig = np.zeros_like(values)
        sig[(values < float(p.get("oversold", 35))) & (slope > 0)] = 1.0
        sig[(values > float(p.get("overbought", 65))) & (slope < 0)] = -1.0
        return _hold(sig)

    def _stoch_rsi_mr(arrays: dict[str, np.ndarray]) -> np.ndarray:
        values = stoch_rsi(arrays["close"], int(p.get("period", 14)))
        sig = np.zeros_like(values)
        sig[values < float(p.get("oversold", 20))] = 1.0
        sig[values > float(p.get("overbought", 80))] = -1.0
        return _hold(sig)

    def _rsi_div(arrays: dict[str, np.ndarray]) -> np.ndarray:
        close = arrays["close"]
        values = rsi(close, int(p.get("period", 14)))
        look = int(p.get("lookback", 20))
        sig = np.zeros_like(close)
        for i in range(look, len(close)):
            price_ll = close[i] <= close[i - look : i].min()
            rsi_hl = values[i] > values[i - look : i].min()
            price_hh = close[i] >= close[i - look : i].max()
            rsi_lh = values[i] < values[i - look : i].max()
            if price_ll and rsi_hl:
                sig[i] = 1.0
            elif price_hh and rsi_lh:
                sig[i] = -1.0
        return _hold(sig)

    def _rsi_volume(arrays: dict[str, np.ndarray]) -> np.ndarray:
        values = rsi(arrays["close"], int(p.get("period", 14)))
        vol = arrays["volume"]
        vol_ma = rolling_mean(vol, 20)
        boost = vol > vol_ma
        sig = np.zeros_like(values)
        sig[(values < float(p.get("oversold", 30))) & boost] = 1.0
        sig[(values > float(p.get("overbought", 70))) & boost] = -1.0
        return _hold(sig)

    def _noise(arrays: dict[str, np.ndarray]) -> np.ndarray:
        rng = np.random.default_rng(int(p.get("seed", 99)))
        return rng.choice([-1.0, 0.0, 1.0], size=len(arrays["close"]))

    def _rsi_trend(arrays: dict[str, np.ndarray]) -> np.ndarray:
        values = rsi(arrays["close"], int(p.get("period", 14)))
        thresh = float(p.get("threshold", 50))
        sig = np.zeros_like(values)
        sig[values > thresh] = 1.0
        sig[values < thresh] = -1.0
        return _hold(sig)

    def _tsmom(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return tsmom_signal(
            arrays["close"],
            int(p.get("lookback", 480)),
            int(p.get("skip", 24)),
        )

    def _ma_cross(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return ma_cross_signal(
            arrays["close"],
            int(p.get("fast", 20)),
            int(p.get("slow", 50)),
        )

    def _macd(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return macd_hist_signal(
            arrays["close"],
            int(p.get("fast", 12)),
            int(p.get("slow", 26)),
            int(p.get("signal", 9)),
        )

    def _bollinger(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return bollinger_mr_signal(
            arrays["close"],
            int(p.get("period", 20)),
            float(p.get("nstd", 2.0)),
        )

    def _stoch(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return stoch_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 14)),
            int(p.get("smooth", 3)),
            float(p.get("oversold", 20)),
            float(p.get("overbought", 80)),
        )

    def _cci(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return cci_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 20)),
            float(p.get("oversold", -100)),
            float(p.get("overbought", 100)),
        )

    def _willr(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return willr_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 14)),
            float(p.get("oversold", -80)),
            float(p.get("overbought", -20)),
        )

    def _donchian(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return donchian_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 20)),
        )

    def _roc(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return roc_signal(arrays["close"], int(p.get("period", 12)))

    def _ema_cross(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return ema_cross_signal(
            arrays["close"],
            int(p.get("fast", 12)),
            int(p.get("slow", 26)),
        )

    def _keltner(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return keltner_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 20)),
            float(p.get("natr", 2.0)),
        )

    def _mfi(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return mfi_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            arrays["volume"],
            int(p.get("period", 14)),
            float(p.get("oversold", 20)),
            float(p.get("overbought", 80)),
        )

    def _adx(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return adx_signal(
            arrays["high"],
            arrays["low"],
            arrays["close"],
            int(p.get("period", 14)),
            float(p.get("threshold", 25)),
        )

    def _obv_ma(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return obv_ma_signal(
            arrays["close"],
            arrays["volume"],
            int(p.get("period", 20)),
        )

    def _alpha_dsl(arrays: dict[str, np.ndarray]) -> np.ndarray:
        compiled = compile_alpha_dsl(str(p.get("expr") or ""))
        score = compiled.evaluate(arrays)
        return score_to_signal(
            score,
            entry=float(p.get("entry", 0.5)),
            exit=float(p.get("exit", 0.0)),
            zscore_window=int(p.get("zscore_window", 60)),
            hold=bool(p.get("hold", True)),
        )

    table = {
        "rsi_mean_reversion": _rsi_mr,
        "rsi_slope": _rsi_slope_mr,
        "stoch_rsi": _stoch_rsi_mr,
        "rsi_divergence": _rsi_div,
        "rsi_volume": _rsi_volume,
        "rsi_trend": _rsi_trend,
        "tsmom": _tsmom,
        "ma_cross": _ma_cross,
        "macd": _macd,
        "bollinger": _bollinger,
        "stoch": _stoch,
        "cci": _cci,
        "willr": _willr,
        "donchian": _donchian,
        "roc": _roc,
        "ema_cross": _ema_cross,
        "keltner": _keltner,
        "mfi": _mfi,
        "adx": _adx,
        "obv_ma": _obv_ma,
        "alpha_dsl": _alpha_dsl,
        "noise": _noise,
    }
    if kind not in table:
        raise ValueError(f"unknown factor kind {kind}")
    return table[kind]


def _hold(raw: np.ndarray) -> np.ndarray:
    """Keep the last non-zero signal until the opposite fire."""
    out = np.zeros_like(raw)
    last = 0.0
    for i, v in enumerate(raw):
        if v != 0:
            last = v
        out[i] = last
    return out


SEEDS: list[FactorSpec] = [
    FactorSpec(
        id="rsi14_mr",
        name="RSI(14) mean reversion",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="Baseline: buy RSI<30, sell RSI>70, hold through.",
        complexity=1,
        source="Wilder 1978",
    ),
    FactorSpec(
        id="rsi7_mr",
        name="RSI(7) mean reversion",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 7, "oversold": 25, "overbought": 75},
        description="Faster RSI mean reversion inside the family.",
        complexity=1,
        source="Wilder 1978",
    ),
    FactorSpec(
        id="rsi14_slope",
        name="RSI(14) with slope filter",
        family="rsi",
        kind="rsi_slope",
        params={"period": 14, "lookback": 5, "oversold": 35, "overbought": 65},
        description="Require RSI turning before entry.",
        complexity=2,
        source="Wilder 1978",
    ),
    FactorSpec(
        id="stochrsi14",
        name="StochRSI(14)",
        family="rsi",
        kind="stoch_rsi",
        params={"period": 14, "oversold": 20, "overbought": 80},
        description="Stochastic RSI mean reversion.",
        complexity=2,
        source="Chande / Kroll Stochastic RSI",
    ),
    FactorSpec(
        id="rsi_div20",
        name="RSI bull/bear divergence",
        family="rsi",
        kind="rsi_divergence",
        params={"period": 14, "lookback": 20},
        description="Price vs RSI divergence.",
        complexity=3,
        source="Wilder 1978 divergence reading",
    ),
    FactorSpec(
        id="rsi_vol",
        name="RSI x volume confirmation",
        family="rsi",
        kind="rsi_volume",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="RSI extremes confirmed by above-average volume.",
        complexity=2,
        source="Wilder 1978 with volume confirmation",
    ),
]
BASELINE_ID = "rsi14_mr"


def is_rsi_family(spec: FactorSpec) -> bool:
    return spec.family == "rsi" and spec.kind != "noise"


def is_catalog_horse(spec: FactorSpec) -> bool:
    return spec.family in RACE_FAMILIES and spec.kind != "noise"


def warmup_bars(spec: FactorSpec) -> int:
    try:
        period = max(2, int(spec.params.get("period", 14) or 14))
    except (TypeError, ValueError):
        period = 14
    try:
        look = max(0, int(spec.params.get("lookback", 0) or 0))
    except (TypeError, ValueError):
        look = 0
    kind = spec.kind
    if kind == "noise":
        return 0
    if kind == "stoch_rsi":
        return period + period
    if kind in {"rsi_slope", "rsi_divergence"}:
        return period + look
    if kind == "rsi_volume":
        return max(period, 20)
    if kind == "rsi_trend":
        return period
    if kind == "tsmom":
        lookback = max(2, int(spec.params.get("lookback", 480) or 480))
        skip = max(0, int(spec.params.get("skip", 24) or 0))
        return lookback + skip
    if kind == "ma_cross":
        return max(2, int(spec.params.get("slow", 50) or 50))
    if kind == "macd":
        slow = max(2, int(spec.params.get("slow", 26) or 26))
        signal = max(1, int(spec.params.get("signal", 9) or 9))
        return slow + signal
    if kind == "bollinger":
        return period
    if kind == "stoch":
        smooth = max(1, int(spec.params.get("smooth", 3) or 3))
        return period + smooth
    if kind in {"cci", "willr", "roc", "keltner", "mfi", "obv_ma"}:
        return period
    if kind == "donchian":
        return period
    if kind == "ema_cross":
        return max(2, int(spec.params.get("slow", 26) or 26))
    if kind == "adx":
        return 2 * period
    if kind == "alpha_dsl":
        try:
            zw = max(0, int(spec.params.get("zscore_window", 60) or 0))
        except (TypeError, ValueError):
            zw = 60
        try:
            compiled = compile_alpha_dsl(str(spec.params.get("expr") or ""))
            return min(600, compiled.warmup_bars + zw)
        except AlphaDslError:
            return max(2, zw or 60)
    return period
