"""One Pulsar protocol, three independently promoted sleeves."""

from __future__ import annotations

from dataclasses import dataclass

from pulsar.ports.market import AssetClass


@dataclass(frozen=True)
class Sleeve:
    id: str
    market_id: str
    symbol: str
    fee_bps: float
    asset_class: AssetClass
    label_zh: str
    min_qty: float


SLEEVES: tuple[Sleeve, ...] = (
    Sleeve("crypto_spot", "binance_spot", "BTCUSDT", 5.0, "crypto_spot", "BTC 现货", 0.001),
    Sleeve("us_equity", "ibkr_equity", "SPY", 1.0, "us_equity", "美股", 0.01),
    Sleeve("us_future", "ibkr_futures", "MES", 2.0, "us_future", "美股期货", 0.01),
)

SLEEVE_BY_ID = {s.id: s for s in SLEEVES}
SLEEVE_BY_MARKET = {s.market_id: s for s in SLEEVES}


def sleeve_ids() -> tuple[str, ...]:
    return tuple(s.id for s in SLEEVES)


WATCHLISTS: dict[str, tuple[str, ...]] = {
    "crypto_spot": ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"),
    "us_equity": ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA"),
    "us_future": ("MES",),
}

SCREEN: dict[str, tuple[str, ...]] = {
    "crypto_spot": (
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
        "BNBUSDT",
        "XRPUSDT",
        "DOGEUSDT",
        "ADAUSDT",
        "AVAXUSDT",
        "LINKUSDT",
        "SUIUSDT",
        "DOTUSDT",
        "NEARUSDT",
    ),
    "us_equity": (
        "SPY",
        "QQQ",
        "AAPL",
        "NVDA",
        "MSFT",
        "TSLA",
        "AMZN",
        "GOOGL",
        "META",
        "AMD",
        "AVGO",
        "JPM",
    ),
    "us_future": ("MES", "MNQ"),
}

MARKETS_STRIP: tuple[tuple[str, str], ...] = (
    ("crypto_spot", "BTCUSDT"),
    ("us_equity", "SPY"),
    ("us_equity", "QQQ"),
    ("us_future", "MES"),
)


def quote_timeframe(sleeve_id: str) -> str:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if sleeve and sleeve.asset_class in {"us_equity", "us_future"}:
        return "1d"
    return "1h"


def watchlist_for(sleeve_id: str, extras: tuple[str, ...] | list[str] = ()) -> tuple[str, ...]:
    return _dedupe_symbols(WATCHLISTS.get(sleeve_id), sleeve_id, extras)


def screen_for(sleeve_id: str, extras: tuple[str, ...] | list[str] = ()) -> tuple[str, ...]:
    listed = SCREEN.get(sleeve_id) or WATCHLISTS.get(sleeve_id)
    return _dedupe_symbols(listed, sleeve_id, extras)


def _dedupe_symbols(
    listed: tuple[str, ...] | None,
    sleeve_id: str,
    extras: tuple[str, ...] | list[str] = (),
) -> tuple[str, ...]:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    base = listed or ((sleeve.symbol,) if sleeve else ())
    out: list[str] = []
    for symbol in (*base, *extras):
        name = str(symbol or "").strip().upper()
        if name and name not in out:
            out.append(name)
    return tuple(out)
