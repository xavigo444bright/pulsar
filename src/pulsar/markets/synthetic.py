"""Deterministic OHLCV so clone-and-run needs no exchange keys."""

from __future__ import annotations

import zlib
from datetime import datetime, timedelta, timezone

import numpy as np

from pulsar.ports.market import Bar

SPECS = {
    "BTCUSDT": {"start": 40_000.0, "vol": 0.012, "mr": 0.08, "seed": 7},
    "ETHUSDT": {"start": 2_400.0, "vol": 0.014, "mr": 0.07, "seed": 23},
    "SOLUSDT": {"start": 140.0, "vol": 0.018, "mr": 0.06, "seed": 29},
    "BNBUSDT": {"start": 580.0, "vol": 0.013, "mr": 0.07, "seed": 31},
    "SPY": {"start": 430.0, "vol": 0.007, "mr": 0.12, "seed": 11},
    "QQQ": {"start": 380.0, "vol": 0.009, "mr": 0.10, "seed": 13},
    "AAPL": {"start": 180.0, "vol": 0.011, "mr": 0.09, "seed": 37},
    "NVDA": {"start": 120.0, "vol": 0.016, "mr": 0.07, "seed": 41},
    "MSFT": {"start": 410.0, "vol": 0.010, "mr": 0.10, "seed": 43},
    "TSLA": {"start": 250.0, "vol": 0.019, "mr": 0.06, "seed": 47},
    "AMZN": {"start": 180.0, "vol": 0.012, "mr": 0.09, "seed": 53},
    "GOOGL": {"start": 160.0, "vol": 0.011, "mr": 0.10, "seed": 59},
    "META": {"start": 500.0, "vol": 0.014, "mr": 0.08, "seed": 61},
    "AMD": {"start": 140.0, "vol": 0.017, "mr": 0.07, "seed": 67},
    "AVGO": {"start": 300.0, "vol": 0.015, "mr": 0.08, "seed": 71},
    "JPM": {"start": 280.0, "vol": 0.010, "mr": 0.11, "seed": 73},
    "XRPUSDT": {"start": 2.2, "vol": 0.020, "mr": 0.06, "seed": 79},
    "DOGEUSDT": {"start": 0.15, "vol": 0.024, "mr": 0.05, "seed": 83},
    "ADAUSDT": {"start": 0.55, "vol": 0.019, "mr": 0.06, "seed": 89},
    "AVAXUSDT": {"start": 18.0, "vol": 0.021, "mr": 0.06, "seed": 97},
    "LINKUSDT": {"start": 14.0, "vol": 0.018, "mr": 0.07, "seed": 101},
    "SUIUSDT": {"start": 1.8, "vol": 0.022, "mr": 0.05, "seed": 103},
    "DOTUSDT": {"start": 4.2, "vol": 0.017, "mr": 0.07, "seed": 107},
    "NEARUSDT": {"start": 2.4, "vol": 0.020, "mr": 0.06, "seed": 109},
    "MES": {"start": 5200.0, "vol": 0.008, "mr": 0.11, "seed": 17},
    "MNQ": {"start": 18000.0, "vol": 0.010, "mr": 0.10, "seed": 113},
    "ES": {"start": 5200.0, "vol": 0.008, "mr": 0.11, "seed": 19},
}


def _spec_for(symbol: str) -> dict[str, float | int]:
    name = symbol.upper()
    known = SPECS.get(name)
    if known:
        return dict(known)
    digest = zlib.crc32(name.encode("ascii", "ignore")) & 0xFFFFFFFF
    return {
        "start": 15.0 + (digest % 985),
        "vol": 0.005 + ((digest >> 3) % 20) * 0.0006,
        "mr": 0.04 + ((digest >> 7) % 14) * 0.006,
        "seed": (digest % 2_147_483_646) + 1,
    }


def generate_bars(symbol: str, n: int = 800, timeframe: str = "1h") -> list[Bar]:
    spec = _spec_for(symbol)
    rng = np.random.default_rng(int(spec["seed"]))
    dt = _delta(timeframe)
    start = datetime(2022, 1, 3, tzinfo=timezone.utc)
    price = float(spec["start"])
    mean = price
    bars: list[Bar] = []
    for i in range(n):
        shock = rng.normal(0, spec["vol"])
        price = price + spec["mr"] * (mean - price) + price * shock
        price = max(price, 0.01)
        intra = abs(rng.normal(0, spec["vol"] * 0.4))
        high = price * (1 + intra)
        low = price * (1 - intra)
        open_px = price * (1 + rng.normal(0, spec["vol"] * 0.15))
        volume = float(abs(rng.normal(1_000, 200)))
        ts = start + dt * i
        bars.append(
            Bar(
                ts=ts,
                open=float(open_px),
                high=float(max(high, open_px, price)),
                low=float(min(low, open_px, price)),
                close=float(price),
                volume=volume,
            )
        )
    return bars


def bars_to_arrays(bars: list[Bar]) -> dict[str, np.ndarray]:
    return {
        "open": np.array([b.open for b in bars], dtype=float),
        "high": np.array([b.high for b in bars], dtype=float),
        "low": np.array([b.low for b in bars], dtype=float),
        "close": np.array([b.close for b in bars], dtype=float),
        "volume": np.array([b.volume for b in bars], dtype=float),
    }


def _delta(timeframe: str) -> timedelta:
    if timeframe.endswith("h"):
        return timedelta(hours=int(timeframe[:-1] or 1))
    if timeframe.endswith("d"):
        return timedelta(days=int(timeframe[:-1] or 1))
    if timeframe.endswith("m"):
        return timedelta(minutes=int(timeframe[:-1] or 1))
    return timedelta(hours=1)
