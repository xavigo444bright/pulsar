"""Published horses the season may race. LLM does not invent kinds.

OHLCV-only. Goldman Sachs value/quality/growth stay as gaps: no fundamentals tape.
"""

from __future__ import annotations

from pulsar.research.rsi.family import FactorSpec

SEED_CHAMPION_ID = "rsi14_mr"

VALIDATED_SPECS: list[FactorSpec] = [
    FactorSpec(
        id="rsi_gs_2080",
        name="RSI(14) 20/80",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 20, "overbought": 80},
        description="Wilder RSI with 20/80 bands as in the Goldman Sachs technical analysis guide.",
        complexity=1,
        source="Goldman Sachs Technical Analysis Guide Book; Wilder 1978",
    ),
    FactorSpec(
        id="rsi_trend50",
        name="RSI(14) trend >50",
        family="rsi",
        kind="rsi_trend",
        params={"period": 14, "threshold": 50},
        description="RSI as a trend filter: long above 50, short below 50. Relative strength of own closes.",
        complexity=1,
        source="Goldman Sachs Technical Analysis Guide Book (RSI as momentum, not only 20/80 reversal)",
    ),
    FactorSpec(
        id="tsmom_480",
        name="Time-series momentum 480 bars",
        family="momentum",
        kind="tsmom",
        params={"lookback": 480, "skip": 24},
        description=(
            "Sign of own trailing return, skip the most recent day of hourly bars. "
            "Moskowitz, Ooi, Pedersen 2012 form. Lookback is scaled to the 800-bar tape, not 12 months."
        ),
        complexity=2,
        source="Moskowitz, Ooi, Pedersen 2012 (AQR), Time Series Momentum",
    ),
    FactorSpec(
        id="sma_20_50",
        name="SMA 20/50 cross",
        family="trend",
        kind="ma_cross",
        params={"fast": 20, "slow": 50},
        description="Fast SMA above slow SMA goes long, below goes short. Own-price trend.",
        complexity=1,
        source="Brock, Lakonishok, LeBaron 1992; moving averages also listed in the Goldman Sachs TA guide",
    ),
    FactorSpec(
        id="macd_12269",
        name="MACD 12/26/9",
        family="momentum",
        kind="macd",
        params={"fast": 12, "slow": 26, "signal": 9},
        description="Appel MACD histogram: long when MACD is above its signal EMA, short below. Own closes only.",
        complexity=2,
        source="Gerald Appel 1979, The Moving Average Convergence-Divergence Trading Method",
    ),
    FactorSpec(
        id="bb_20_2",
        name="Bollinger 20/2 mean reversion",
        family="volatility",
        kind="bollinger",
        params={"period": 20, "nstd": 2.0},
        description="Close below lower band goes long, above upper band goes short, hold until flip.",
        complexity=2,
        source="John Bollinger 1983/1992, Bollinger on Bollinger Bands",
    ),
    FactorSpec(
        id="stoch_14_3",
        name="Lane Stochastic 14/3",
        family="oscillator",
        kind="stoch",
        params={"period": 14, "smooth": 3, "oversold": 20, "overbought": 80},
        description="%D below 20 long, above 80 short. High/low/close stochastic, not StochRSI.",
        complexity=2,
        source="George Lane, Stochastic Oscillator (1950s); standard 14/3 reading",
    ),
    FactorSpec(
        id="cci_20",
        name="CCI(20)",
        family="oscillator",
        kind="cci",
        params={"period": 20, "oversold": -100, "overbought": 100},
        description="Lambert CCI: typical price versus its mean deviation. Below -100 long, above +100 short.",
        complexity=2,
        source="Donald Lambert 1980, Commodity Channel Index, Commodities Magazine",
    ),
    FactorSpec(
        id="willr_14",
        name="Williams %R(14)",
        family="oscillator",
        kind="willr",
        params={"period": 14, "oversold": -80, "overbought": -20},
        description="Williams %R below -80 long, above -20 short. Own high/low/close window.",
        complexity=1,
        source="Larry Williams 1973, How I Made One Million Dollars Last Year Trading Commodities",
    ),
    FactorSpec(
        id="donchian_20",
        name="Donchian 20 breakout",
        family="trend",
        kind="donchian",
        params={"period": 20},
        description="Close breaks the prior 20-bar high goes long, prior 20-bar low goes short. Turtle channel form.",
        complexity=1,
        source="Richard Donchian; later Turtle trading channel breakout",
    ),
    FactorSpec(
        id="roc_12",
        name="ROC(12) sign",
        family="momentum",
        kind="roc",
        params={"period": 12},
        description="Sign of 12-bar rate of change on close. Own-price momentum, not a cross-section rank.",
        complexity=1,
        source="Rate of change as in standard technical analysis manuals (Pring; Goldman Sachs TA guide)",
    ),
    FactorSpec(
        id="ema_12_26",
        name="EMA 12/26 cross",
        family="trend",
        kind="ema_cross",
        params={"fast": 12, "slow": 26},
        description="Fast EMA above slow EMA goes long, below goes short. Appel-period pair without the MACD histogram.",
        complexity=1,
        source="Exponential moving average cross; 12/26 pair from Appel MACD components",
    ),
    FactorSpec(
        id="keltner_20_2",
        name="Keltner 20/2 ATR breakout",
        family="volatility",
        kind="keltner",
        params={"period": 20, "natr": 2.0},
        description="Close above EMA plus 2 ATR goes long, below EMA minus 2 ATR goes short.",
        complexity=2,
        source="Chester Keltner 1960, How to Make Money in Commodities; ATR envelope later form",
    ),
    FactorSpec(
        id="mfi_14",
        name="MFI(14)",
        family="volume",
        kind="mfi",
        params={"period": 14, "oversold": 20, "overbought": 80},
        description="Money Flow Index below 20 long, above 80 short. Typical price times volume.",
        complexity=2,
        source="Gene Quong and Avrum Soudack, Money Flow Index (typical 14-period reading)",
    ),
    FactorSpec(
        id="adx_14",
        name="ADX(14) directional",
        family="trend",
        kind="adx",
        params={"period": 14, "threshold": 25},
        description="Wilder ADX above 25 with +DI above -DI goes long; reverse goes short; weak trend flats.",
        complexity=3,
        source="J. Welles Wilder Jr. 1978, New Concepts in Technical Trading Systems (ADX / DMI)",
    ),
    FactorSpec(
        id="obv_20",
        name="OBV vs SMA(20)",
        family="volume",
        kind="obv_ma",
        params={"period": 20},
        description="On-balance volume above its 20-bar SMA goes long, below goes short.",
        complexity=1,
        source="Joseph Granville 1963, Granville's New Key to Stock Market Profits (On-Balance Volume)",
    ),
]

SOURCE_GAPS: list[dict[str, str]] = [
    {
        "kind": "fundamentals",
        "note": "高盛价值 / 质量 / 成长因子没有基本面数据，没有编造财报。本赛季不上这些马。",
    },
    {
        "kind": "horizon",
        "note": "12 个月时间序列动量需要日线年样本。当前约 800 根小时线，只用同形式的 480 根回看，不当成 12 个月证据。",
    },
    {
        "kind": "cross_section",
        "note": "截面动量需要一篮子互相排名。本阶段只有单标的 K 线，没有编造横截面。",
    },
]


def source_gap_notes() -> list[str]:
    return [row["note"] for row in SOURCE_GAPS]
