from __future__ import annotations

from pulsar.config import Settings
from pulsar.markets.binance_spot import BinanceSpotAdapter
from pulsar.markets.ibkr_equity import IBKREquityAdapter
from pulsar.markets.ibkr_futures import IBKRFuturesAdapter
from pulsar.markets.paper import PaperBook
from pulsar.ports.market import MarketPort


class MarketRegistry:
    def __init__(self, settings: Settings) -> None:
        cash = settings.starting_cash
        live = settings.live_enabled()
        tape = settings.pulsar_remote_tape
        data_dir = settings.pulsar_data_dir
        self.data_dir = data_dir
        spot_mode = "live" if live and not settings.binance_testnet else ("testnet" if settings.binance_testnet else "sim")
        self.spot_book = PaperBook("binance_spot", cash, fee_bps=5.0, mode=spot_mode)
        self.equity_book = PaperBook("ibkr_equity", cash, fee_bps=1.0, mode="paper")
        self.equity_short_book = PaperBook("ibkr_equity_short", cash, fee_bps=1.0, mode="paper")
        self.futures_book = PaperBook("ibkr_futures", cash, fee_bps=2.0, mode="paper")
        self._markets: dict[str, MarketPort] = {
            "binance_spot": BinanceSpotAdapter(
                self.spot_book,
                testnet=settings.binance_testnet,
                live_enabled=live,
                remote_tape=tape,
                api_key=settings.binance_api_key,
                api_secret=settings.binance_api_secret,
                data_dir=data_dir,
            ),
            "ibkr_equity": IBKREquityAdapter(
                self.equity_book,
                connected=settings.ibkr_enabled,
                host=settings.ibkr_host,
                port=settings.ibkr_port,
                client_id=settings.ibkr_client_id,
                data_dir=data_dir,
            ),
            "ibkr_futures": IBKRFuturesAdapter(
                self.futures_book,
                connected=settings.ibkr_enabled,
                host=settings.ibkr_host,
                port=settings.ibkr_port,
                client_id=settings.ibkr_client_id + 1,
                data_dir=data_dir,
            ),
        }

    def get(self, market_id: str) -> MarketPort:
        return self._markets[market_id]

    def all(self) -> list[MarketPort]:
        return list(self._markets.values())

    def book_for(self, market_id: str, *, history_channel: str | None = None) -> PaperBook:
        if history_channel == "short_paper" or market_id == "ibkr_equity_short":
            return self.equity_short_book
        if market_id == "ibkr_equity":
            return self.equity_book
        if market_id == "ibkr_futures":
            return self.futures_book
        return self.spot_book
