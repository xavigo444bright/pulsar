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
SHORT_EQUITY_SLEEVE_ID = "us_equity_short"


def sleeve_ids() -> tuple[str, ...]:
    return tuple(s.id for s in SLEEVES)


def resolve_sleeve(sleeve_id: str) -> Sleeve | None:
    """Map an isolated short-equity book back to the US equity sleeve."""

    if sleeve_id == SHORT_EQUITY_SLEEVE_ID:
        return SLEEVE_BY_ID.get("us_equity")
    return SLEEVE_BY_ID.get(sleeve_id)


CRYPTO_QUOTES = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD")
FUTURE_ROOTS = frozenset({"MES", "MNQ", "ES", "NQ", "MES1", "MNQ1"})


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
        "LTCUSDT",
        "BCHUSDT",
        "UNIUSDT",
        "APTUSDT",
        "ATOMUSDT",
    ),
    "us_equity": (
        "SPY",
        "QQQ",
        "IWM",
        "DIA",
        "AAPL",
        "MSFT",
        "NVDA",
        "AMZN",
        "GOOGL",
        "META",
        "TSLA",
        "AMD",
        "AVGO",
        "JPM",
        "V",
        "MA",
        "UNH",
        "JNJ",
        "WMT",
        "HD",
        "PG",
        "XOM",
        "CVX",
        "COST",
        "NFLX",
        "ORCL",
        "KO",
        "PEP",
        "INTC",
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
    """Research archive timeframe. US equity and MES are daily; crypto spot is hourly."""

    if sleeve_id == SHORT_EQUITY_SLEEVE_ID:
        return "1d"
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if sleeve and sleeve.asset_class in {"us_equity", "us_future"}:
        return "1d"
    return "1h"


def stream_timeframe(sleeve_id: str) -> str:
    """Short-period quote-stream bars. Research archives stay on quote_timeframe."""

    _ = sleeve_id
    return "1h"


def infer_sleeve(symbol: str) -> str | None:
    """Map a ticker to one sleeve. Cross-sleeve names must not share a book."""
    name = "".join(ch for ch in str(symbol or "").upper() if ch.isalnum())
    if not name:
        return None
    for sleeve in SLEEVES:
        if name == sleeve.symbol:
            return sleeve.id
    for sid, names in WATCHLISTS.items():
        if name in names:
            return sid
    for sid, names in SCREEN.items():
        if name in names:
            return sid
    if any(name.endswith(quote) for quote in CRYPTO_QUOTES):
        return "crypto_spot"
    if name in FUTURE_ROOTS:
        return "us_future"
    if name.isalpha() and 1 <= len(name) <= 5:
        return "us_equity"
    return None


def symbol_fits_sleeve(sleeve_id: str, symbol: str) -> bool:
    if sleeve_id not in SLEEVE_BY_ID:
        return False
    return infer_sleeve(symbol) == sleeve_id


def watchlist_for(sleeve_id: str, extras: tuple[str, ...] | list[str] = ()) -> tuple[str, ...]:
    return _dedupe_symbols(WATCHLISTS.get(sleeve_id), sleeve_id, extras)


def selection_universe(sleeve_id: str, extras: tuple[str, ...] | list[str] = ()) -> tuple[str, ...]:
    """关注名单。实时订阅用这份。美股策略买卖不锁在这里，见本机研究日线。"""

    return watchlist_for(sleeve_id, extras)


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
    seeds = {str(item or "").strip().upper() for item in base if item}
    out: list[str] = []
    for symbol in (*base, *extras):
        name = str(symbol or "").strip().upper()
        if not name or name in out:
            continue
        if name not in seeds and not symbol_fits_sleeve(sleeve_id, name):
            continue
        out.append(name)
    return tuple(out)
