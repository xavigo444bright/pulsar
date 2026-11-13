from datetime import timezone
from pathlib import Path

import httpx
import pytest

from pulsar.config import Settings
from pulsar.markets.sandbox import FirstSandboxReadOnly
from pulsar.markets.remote import fetch_binance_testnet_account, parse_binance_klines, sign_binance_query
from pulsar.db import Database
from pulsar.decision.rules import RuleDecisionPort
from pulsar.markets.registry import MarketRegistry
from pulsar.ports.market import Order
from pulsar.agents.risk_officer import RiskOfficer
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import BookLimits


def test_parse_binance_klines_to_bars():
    rows = [[
        1_600_000_000_000,
        "40000.0",
        "41000.0",
        "39000.0",
        "40500.5",
        "12.5",
        1_600_003_600_000,
        "0",
        0,
        "0",
        "0",
        "0",
    ]]
    bars = parse_binance_klines(rows)
    assert len(bars) == 1
    assert bars[0].close == 40500.5
    assert bars[0].ts.tzinfo is timezone.utc


def test_sign_binance_query_matches_docs():
    secret = "NhqPtmdSJYdKjVHjA7PZj4Mge3R5YNiP1e3UZjInClVN65XAbvqqM6A7H5fATj0j"
    params = {
        "symbol": "LTCBTC",
        "side": "BUY",
        "type": "LIMIT",
        "timeInForce": "GTC",
        "quantity": 1,
        "price": 0.1,
        "recvWindow": 5000,
        "timestamp": 1499827319559,
    }
    assert sign_binance_query(secret, params) == "c8db56825ae71d6d79447849e617115f4a920fa2acdcab2b053c4b2838bd6b71"


def test_fetch_binance_testnet_account_mocked(monkeypatch):
    monkeypatch.setattr("pulsar.markets.remote.shutil.which", lambda _name: None)

    class Resp:
        status_code = 200

        def json(self):
            return {"canTrade": True, "balances": [{"asset": "USDT", "free": "321.5", "locked": "0"}]}

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            assert "testnet.binance.vision" in url
            assert "api.binance.com" not in url
            assert "signature=" in url
            assert headers["X-MBX-APIKEY"] == "test-key"
            return Resp()

    monkeypatch.setattr(httpx, "Client", Client)
    out = fetch_binance_testnet_account("test-key", "test-secret")
    assert out["ok"] is True
    assert out["usdt_free"] == 321.5


def test_binance_keys_reach_adapter(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "pulsar.markets.binance_spot.fetch_binance_testnet_account",
        lambda *args, **kwargs: {"ok": True, "usdt_free": 10.0, "can_trade": True},
    )
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=False,
        binance_testnet=True,
        binance_api_key="test-key",
        binance_api_secret="test-secret",
    )
    markets = MarketRegistry(settings)
    spot = markets.get("binance_spot")
    assert spot.api_key == "test-key"
    assert spot.mode == "testnet"
    status = spot.venue_status()
    assert status["has_keys"] is True
    assert status["broker_ok"] is True
    assert status["testnet_usdt"] == 10.0
    assert status["tape"] == "synthetic"
    assert "api_secret" not in status
    with pytest.raises(FirstSandboxReadOnly):
        spot.place_order(Order(symbol="BTCUSDT", side="buy", quantity=0.01))
    assert spot.mode == "testnet"


def test_remote_tape_off_keeps_synthetic(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=False,
    )
    markets = MarketRegistry(settings)
    first = markets.get("binance_spot").candles("BTCUSDT", limit=8)
    second = markets.get("binance_spot").candles("BTCUSDT", limit=8)
    assert [b.close for b in first] == [b.close for b in second]


def test_binance_and_ibkr_paper_isolated(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "t.db", pulsar_data_dir=tmp_path)
    markets = MarketRegistry(settings)
    btc = markets.get("binance_spot").candles("BTCUSDT", limit=10)
    spy = markets.get("ibkr_equity").candles("SPY", limit=10)
    mes = markets.get("ibkr_futures").candles("MES", limit=10)
    assert btc and spy and mes
    assert btc[-1].close != spy[-1].close
    with pytest.raises(FirstSandboxReadOnly):
        markets.get("binance_spot").place_order(Order(symbol="BTCUSDT", side="buy", quantity=0.01))
    markets.spot_book.fill(Order(symbol="BTCUSDT", side="buy", quantity=0.01), btc[-1].close, "crypto_spot")
    assert markets.spot_book.equity() != markets.equity_book.equity() or markets.spot_book.cash != settings.starting_cash
    assert not markets.get("ibkr_equity").positions()
    assert not markets.get("ibkr_futures").supports_live()
    assert markets.get("ibkr_equity").supports_live() is False


def test_kill_switch_blocks_orders(tmp_path: Path):
    db = Database(tmp_path / "t.db")
    settings = Settings(pulsar_db_path=tmp_path / "t.db", pulsar_data_dir=tmp_path)
    markets = MarketRegistry(settings)
    kill = KillSwitch()
    risk = RiskOfficer(
        db,
        RuleDecisionPort(),
        kill,
        {
            "spot": BookLimits("spot", 0.05, 0.02, 0.08),
            "equity": BookLimits("equity", 0.05, 0.02, 0.08),
            "futures": BookLimits("futures", 0.02, 0.01, 0.05),
        },
    )
    book = markets.spot_book
    book.peak_equity = 100_000
    book.cash = 90_000
    # 10% drawdown is recorded for RSI. It does not trip the kill switch.
    risk.review_book("binance_spot", book, live=False)
    assert not kill.tripped
    ok, reason = risk.allow_order(
        "binance_spot",
        Order(symbol="BTCUSDT", side="buy", quantity=0.001),
        book,
        price=40_000,
        live_enabled=False,
        promoted=True,
        grokbot_scope="local",
    )
    assert ok and reason == "ok"
    kill.trip("manual", "spot")
    ok, reason = risk.allow_order(
        "binance_spot",
        Order(symbol="BTCUSDT", side="buy", quantity=0.001),
        book,
        price=40_000,
        live_enabled=False,
        promoted=True,
        grokbot_scope="local",
    )
    assert not ok and "kill" in reason
