"""User-registered catalog horses. Published K-line rules only.

The model cannot invent a new operator. Unknown kinds stay gaps.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pulsar.research.rsi.family import FactorSpec

COMPUTABLE_KINDS = (
    "rsi_mean_reversion",
    "rsi_slope",
    "stoch_rsi",
    "rsi_divergence",
    "rsi_volume",
    "rsi_trend",
    "tsmom",
    "ma_cross",
    "macd",
    "bollinger",
    "stoch",
    "cci",
    "willr",
    "donchian",
    "roc",
    "ema_cross",
    "keltner",
    "mfi",
    "adx",
    "obv_ma",
    "alpha_dsl",
)
FAMILY_BY_KIND = {
    "rsi_mean_reversion": "rsi",
    "rsi_slope": "rsi",
    "stoch_rsi": "rsi",
    "rsi_divergence": "rsi",
    "rsi_volume": "rsi",
    "rsi_trend": "rsi",
    "tsmom": "momentum",
    "ma_cross": "trend",
    "macd": "momentum",
    "bollinger": "volatility",
    "stoch": "oscillator",
    "cci": "oscillator",
    "willr": "oscillator",
    "donchian": "trend",
    "roc": "momentum",
    "ema_cross": "trend",
    "keltner": "volatility",
    "mfi": "volume",
    "adx": "trend",
    "obv_ma": "volume",
    "alpha_dsl": "dsl",
}
KIND_ZH = {
    "rsi_mean_reversion": "相对强弱回归",
    "rsi_slope": "相对强弱斜率",
    "stoch_rsi": "随机相对强弱",
    "rsi_divergence": "相对强弱背离",
    "rsi_volume": "相对强弱放量",
    "rsi_trend": "相对强弱趋势",
    "tsmom": "时间序列动量",
    "ma_cross": "均线交叉",
    "macd": "MACD",
    "bollinger": "布林带",
    "stoch": "随机指标",
    "cci": "顺势指标",
    "willr": "威廉指标",
    "donchian": "唐奇安通道",
    "roc": "变动率",
    "ema_cross": "指数均线交叉",
    "keltner": "凯尔特纳通道",
    "mfi": "资金流量",
    "adx": "平均趋向",
    "obv_ma": "能量潮均线",
    "alpha_dsl": "表达式因子",
}
DEFAULT_PARAMS = {
    "rsi_mean_reversion": {"period": 14, "oversold": 30, "overbought": 70},
    "rsi_slope": {"period": 14, "lookback": 5, "oversold": 35, "overbought": 65},
    "stoch_rsi": {"period": 14, "oversold": 20, "overbought": 80},
    "rsi_divergence": {"period": 14, "lookback": 20},
    "rsi_volume": {"period": 14, "oversold": 30, "overbought": 70},
    "rsi_trend": {"period": 14, "threshold": 50},
    "tsmom": {"lookback": 480, "skip": 24},
    "ma_cross": {"fast": 20, "slow": 50},
    "macd": {"fast": 12, "slow": 26, "signal": 9},
    "bollinger": {"period": 20, "nstd": 2.0},
    "stoch": {"period": 14, "smooth": 3, "oversold": 20, "overbought": 80},
    "cci": {"period": 20, "oversold": -100, "overbought": 100},
    "willr": {"period": 14, "oversold": -80, "overbought": -20},
    "donchian": {"period": 20},
    "roc": {"period": 12},
    "ema_cross": {"fast": 12, "slow": 26},
    "keltner": {"period": 20, "natr": 2.0},
    "mfi": {"period": 14, "oversold": 20, "overbought": 80},
    "adx": {"period": 14, "threshold": 25},
    "obv_ma": {"period": 20},
    "alpha_dsl": {"expr": "", "entry": 0.5, "exit": 0.0, "zscore_window": 60, "hold": True},
}
_SLUG = re.compile(r"[^a-z0-9]+")


def kind_family(kind: str) -> str:
    return FAMILY_BY_KIND.get(str(kind or ""), "")


def merge_params(kind: str, raw: Any) -> dict[str, Any]:
    out = dict(DEFAULT_PARAMS.get(str(kind or ""), {}) or {})
    if isinstance(raw, dict):
        for key, value in raw.items():
            if value is None or value == "":
                continue
            out[str(key)] = value
    return out


def kinds_public() -> list[dict[str, str]]:
    return [
        {"id": kind, "zh": KIND_ZH[kind], "family": FAMILY_BY_KIND[kind]}
        for kind in COMPUTABLE_KINDS
    ]


def slug_id(name: str) -> str:
    raw = _SLUG.sub("_", str(name or "").strip().lower()).strip("_")
    return ("usr_" + (raw or "horse"))[:40]


def spec_from_row(row: dict[str, Any] | None) -> FactorSpec | None:
    if not row:
        return None
    kind = str(row.get("kind") or "")
    if kind not in COMPUTABLE_KINDS:
        return None
    params = row.get("params") or {}
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except json.JSONDecodeError:
            params = {}
    if not isinstance(params, dict):
        params = {}
    family = str(row.get("family") or kind_family(kind) or "rsi")
    return FactorSpec(
        id=str(row.get("id") or ""),
        name=str(row.get("name") or row.get("id") or "未命名"),
        family=family,
        kind=kind,
        params=params,
        description=str(row.get("note") or row.get("description") or ""),
        complexity=2,
        source=str(row.get("source") or ""),
    )


def specs_from_rows(rows: list[dict[str, Any]] | None) -> list[FactorSpec]:
    out: list[FactorSpec] = []
    seen: set[str] = set()
    for row in rows or []:
        spec = spec_from_row(row)
        if spec is None or not spec.id or spec.id in seen:
            continue
        seen.add(spec.id)
        out.append(spec)
    return out


def public_horse(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    params = row.get("params") or {}
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except json.JSONDecodeError:
            params = {}
    kind = str(row.get("kind") or "")
    computable = row.get("computable")
    if computable is None:
        ready = kind in COMPUTABLE_KINDS
    else:
        ready = bool(int(computable))
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "family": row.get("family") or kind_family(kind) or "proposed",
        "kind": kind,
        "kind_zh": KIND_ZH.get(kind, kind),
        "params": params,
        "source": row.get("source"),
        "status": row.get("status"),
        "note": row.get("note"),
        "formula_text": row.get("formula_text"),
        "computable": ready,
        "created": row.get("created"),
        "updated": row.get("updated"),
    }
