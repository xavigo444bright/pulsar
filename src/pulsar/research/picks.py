"""Per-factor stock picks from a sleeve universe. Published catalog horses."""

from __future__ import annotations

from typing import Any

from pulsar.asteroids import factor_short, seed_name
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.backtest.planet import mix_signal
from pulsar.research.rsi.family import FactorSpec, is_catalog_horse, signal_from_spec
from pulsar.research.rsi.indicators import rsi
from pulsar.markets.tapes import RESEARCH_TAPES
from pulsar.research.rsi.miner import candidate_universe

TOP_N = 8
REAL_TAPES = RESEARCH_TAPES


def screening_specs() -> list[FactorSpec]:
    return [spec for spec in candidate_universe() if is_catalog_horse(spec)]


def score_spec(spec: FactorSpec, bars: list[Bar]) -> dict[str, Any]:
    if len(bars) < 5:
        return {"sign": 0.0, "score": 0.0, "rsi": None, "triggered": False}
    arrays = bars_to_arrays(bars)
    close = arrays["close"]
    signal = signal_from_spec(spec)(arrays)
    last = float(signal[-1]) if len(signal) else 0.0
    rsi_last = float(rsi(close, 14)[-1]) if len(close) > 14 else None
    persistence = abs(float(signal[-5:].mean())) if len(signal) >= 5 else abs(last)
    extremity = 0.0
    distance = 0.0
    if spec.family == "rsi" and rsi_last is not None:
        oversold = float(spec.params.get("oversold", 30))
        overbought = float(spec.params.get("overbought", 70))
        extremity = max(0.0, oversold - rsi_last, rsi_last - overbought)
        distance = abs(rsi_last - 50.0)
    score = abs(last) * 1000.0 + persistence * 50.0 + extremity * 10.0 + distance
    return {
        "sign": last,
        "score": float(score),
        "rsi": rsi_last,
        "triggered": last != 0.0,
    }


def score_mix(specs: list[FactorSpec], bars: list[Bar], style: str) -> dict[str, Any]:
    if len(bars) < 5 or not specs:
        return {"sign": 0.0, "score": 0.0, "rsi": None, "triggered": False}
    arrays = bars_to_arrays(bars)
    series = [signal_from_spec(spec)(arrays) for spec in specs]
    mixed = mix_signal(series, style)
    last = float(mixed[-1]) if len(mixed) else 0.0
    close = arrays["close"]
    rsi_last = float(rsi(close, 14)[-1]) if len(close) > 14 else None
    distance = abs(rsi_last - 50.0) if rsi_last is not None else 0.0
    return {
        "sign": last,
        "score": abs(last) * 1000.0 + distance,
        "rsi": rsi_last,
        "triggered": last != 0.0,
    }


def usable_quotes(quotes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    real = [row for row in quotes if str(row.get("tape") or "") in REAL_TAPES]
    return real or list(quotes)


def pick_rows(
    spec: FactorSpec,
    quotes: list[dict[str, Any]],
    bars_by_symbol: dict[str, list[Bar]],
    *,
    top_n: int = TOP_N,
) -> list[dict[str, Any]]:
    return _rank(quotes, bars_by_symbol, lambda bars: score_spec(spec, bars), top_n)


def pick_mix_rows(
    specs: list[FactorSpec],
    quotes: list[dict[str, Any]],
    bars_by_symbol: dict[str, list[Bar]],
    style: str,
    *,
    top_n: int = TOP_N,
) -> list[dict[str, Any]]:
    return _rank(quotes, bars_by_symbol, lambda bars: score_mix(specs, bars, style), top_n)


def pick_symbols(
    spec: FactorSpec,
    quotes: list[dict[str, Any]],
    bars_by_symbol: dict[str, list[Bar]],
    *,
    top_n: int = TOP_N,
) -> list[str]:
    return [str(row["symbol"]) for row in pick_rows(spec, quotes, bars_by_symbol, top_n=top_n) if row.get("symbol")]


def sleeve_factor_picks(
    sleeve_id: str,
    quotes: list[dict[str, Any]],
    bars_by_symbol: dict[str, list[Bar]],
) -> list[dict[str, Any]]:
    from pulsar.asteroids import asteroid_id

    pool = usable_quotes(quotes)
    groups: list[dict[str, Any]] = []
    for spec in screening_specs():
        items = [_public_pick(row) for row in pick_rows(spec, pool, bars_by_symbol)]
        groups.append(
            {
                "sleeve_id": sleeve_id,
                "factor_id": spec.id,
                "factor_name": factor_short(spec),
                "asteroid_id": asteroid_id(spec.id, sleeve_id),
                "name": seed_name(spec, sleeve_id),
                "items": items,
            }
        )
    return groups


def _rank(
    quotes: list[dict[str, Any]],
    bars_by_symbol: dict[str, list[Bar]],
    scorer,
    top_n: int,
) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for row in usable_quotes(quotes):
        symbol = str(row.get("symbol") or "")
        bars = bars_by_symbol.get(symbol) or []
        if len(bars) < 5:
            continue
        meta = scorer(bars)
        scored.append({**row, **meta})
    scored.sort(key=lambda item: (1 if item.get("triggered") else 0, float(item.get("score") or 0)), reverse=True)
    return scored[: max(1, int(top_n))]


def _public_pick(row: dict[str, Any]) -> dict[str, Any]:
    sign = float(row.get("sign") or 0)
    if sign > 0:
        side = "long"
        side_zh = "多"
    elif sign < 0:
        side = "short"
        side_zh = "空"
    else:
        side = "flat"
        side_zh = "观望"
    return {
        "symbol": row.get("symbol"),
        "last": row.get("last"),
        "change_pct": row.get("change_pct"),
        "tape": row.get("tape"),
        "sparkline": row.get("sparkline"),
        "rsi": row.get("rsi"),
        "sign": sign,
        "side": side,
        "side_zh": side_zh,
        "triggered": bool(row.get("triggered")),
        "score": row.get("score"),
        "timeframe": row.get("timeframe"),
    }
