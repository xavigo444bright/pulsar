from __future__ import annotations

from pathlib import Path

from pulsar.markets.candles import cached_bars, commit_tape
from pulsar.markets.paper import PaperBook
from pulsar.markets.sandbox import FirstSandboxReadOnly
from pulsar.markets.remote import fetch_binance_klines, fetch_binance_testnet_account
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Account, Bar, Fill, Order, Position


class BinanceSpotAdapter:
    market_id = "binance_spot"
    venue = "binance"
    asset_class = "crypto_spot"  # type: ignore[assignment]

    def __init__(
        self,
        book: PaperBook,
        testnet: bool = True,
        live_enabled: bool = False,
        remote_tape: bool = False,
        api_key: str = "",
        api_secret: str = "",
        data_dir: Path | None = None,
    ) -> None:
        self.book = book
        self.testnet = testnet
        self._live_enabled = live_enabled
        self.remote_tape = remote_tape
        self.api_key = api_key
        self.api_secret = api_secret
        self.mode = "live" if live_enabled and not testnet else ("testnet" if testnet else "sim")
        self._cache: dict[str, list[Bar]] = {}
        self._store = TapeStore(data_dir, self.market_id)
        self.tape_source = "synthetic"
        self._tape_error: str | None = None
        self._probe: dict | None = None

    def candles(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 500,
        allow_synthetic: bool = True,
    ) -> list[Bar]:
        bars, tape, err = cached_bars(
            self._cache,
            symbol=symbol,
            timeframe=timeframe,
            limit=limit,
            remote=self.remote_tape,
            remote_name="binance_public",
            current_tape=self.tape_source,
            load_remote=lambda sym, tf, n: fetch_binance_klines(sym, timeframe=tf, limit=max(n, 200)),
            load_synth=lambda sym, tf, n: generate_bars(sym, n=max(n, 200), timeframe=tf),
            load_store=self._store.load,
            save_store=self._store.save,
            allow_synthetic=allow_synthetic,
        )
        commit_tape(self, tape, err)
        if bars:
            self.book.mark(symbol, bars[-1].close)
        return bars

    def account(self) -> Account:
        acct = self.book.account()
        acct.mode = self.mode  # type: ignore[assignment]
        acct.tape = self.tape_source
        acct.broker_ok = bool((self._probe or {}).get("ok"))
        return acct

    def positions(self) -> list[Position]:
        return self.book.positions()

    def place_order(self, order: Order) -> Fill:
        raise FirstSandboxReadOnly("第一沙箱只拉行情，成交走第二沙箱")

    def supports_live(self) -> bool:
        return True

    def venue_status(self) -> dict:
        if self.remote_tape and self.tape_source == "synthetic":
            try:
                self.candles("BTCUSDT", limit=2)
            except Exception:
                pass
        probe = self._ensure_probe()
        return {
            "market_id": self.market_id,
            "venue": self.venue,
            "mode": self.mode,
            "tape": self.tape_source,
            "has_keys": bool(self.api_key and self.api_secret),
            "broker_ok": bool(probe.get("ok")),
            "testnet_usdt": probe.get("usdt_free"),
            "error": probe.get("error") or self._tape_error,
        }

    def _ensure_probe(self) -> dict:
        if self._probe is not None:
            return self._probe
        if not (self.testnet and self.api_key and self.api_secret and not self._live_enabled):
            self._probe = {"ok": False, "error": None}
            return self._probe
        try:
            data = fetch_binance_testnet_account(self.api_key, self.api_secret)
            self._probe = {**data, "error": None}
        except Exception as exc:
            self._probe = {"ok": False, "error": str(exc)[:180]}
        return self._probe
