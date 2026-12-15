from __future__ import annotations

from pathlib import Path

from pulsar.markets.candles import cached_bars, commit_tape
from pulsar.markets.paper import PaperBook
from pulsar.markets.sandbox import FirstSandboxReadOnly
from pulsar.markets.remote import fetch_ibkr_bars, ibkr_pull_timeout, ping_ibkr
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import STORED_TAPES, TapeStore
from pulsar.ports.market import Account, Bar, Fill, Order, Position


class IBKREquityAdapter:
    market_id = "ibkr_equity"
    venue = "ibkr"
    asset_class = "us_equity"  # type: ignore[assignment]
    mode = "paper"

    def __init__(
        self,
        book: PaperBook,
        connected: bool = False,
        host: str = "127.0.0.1",
        port: int = 7497,
        client_id: int = 1,
        data_dir: Path | None = None,
    ) -> None:
        self.book = book
        self.connected = connected
        self.host = host
        self.port = port
        self.client_id = client_id
        self._cache: dict[str, list[Bar]] = {}
        self._store = TapeStore(data_dir, self.market_id)
        self._data_dir = data_dir
        self.tape_source = "synthetic"
        self._tape_error: str | None = None
        self._broker_ok = False
        self._ibkr_accounts: list[str] = []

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
            remote=self.connected,
            remote_name="ibkr",
            current_tape=self.tape_source,
            probe_remote=self.connected,
            load_remote=lambda sym, tf, n: fetch_ibkr_bars(
                sym,
                "us_equity",
                self.host,
                self.port,
                self.client_id,
                timeframe=tf,
                limit=n,
                timeout=ibkr_pull_timeout(n),
                data_dir=self._data_dir,
            ),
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
        acct.tape = self.tape_source
        acct.broker_ok = self._broker_ok
        return acct

    def positions(self) -> list[Position]:
        return self.book.positions()

    def place_order(self, order: Order) -> Fill:
        raise FirstSandboxReadOnly("第一沙箱只拉行情，成交走第二沙箱")

    def supports_live(self) -> bool:
        return False

    def venue_status(self) -> dict:
        if self.connected and self.tape_source != "ibkr":
            try:
                ping = ping_ibkr(self.host, self.port, self.client_id, timeout=3.0)
                self._broker_ok = bool(ping.get("ok"))
                self._ibkr_accounts = list(ping.get("accounts") or [])
                used = ping.get("host")
                if used:
                    self.host = str(used)
                if self._broker_ok and self.tape_source in STORED_TAPES:
                    self._cache.clear()
                    self.tape_source = "ibkr"
            except Exception as exc:
                self._broker_ok = False
                if not self._tape_error:
                    self._tape_error = str(exc)[:180]
        elif self.tape_source == "ibkr":
            self._broker_ok = True
        return {
            "market_id": self.market_id,
            "venue": self.venue,
            "mode": self.mode,
            "tape": self.tape_source,
            "has_keys": False,
            "broker_ok": self._broker_ok,
            "ibkr_accounts": self._ibkr_accounts,
            "error": self._tape_error,
        }
