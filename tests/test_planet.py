from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.markets.candles import cached_bars
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.sandbox import FirstSandboxReadOnly
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar, Order
from pulsar.research.planet import (
    book_is_synthetic,
    combine_raw,
    hit_stop,
    mix_asteroid_id,
    mix_board_state,
    normalize_style,
    sanitize_legs,
)
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _bar(close: float) -> Bar:
    return Bar(
        ts=datetime(2026, 10, 22, tzinfo=timezone.utc),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


def test_combine_and_stops_and_legs():
    assert sanitize_legs(["rsi2_mr", "noise_control", "rsi14_slope", "rsi2_mr"]) == ["rsi2_mr", "rsi14_slope"]
    assert normalize_style("疯狂") == "aggressive"
    assert normalize_style("激进") == "aggressive"
    assert normalize_style("保守") == "conservative"
    assert combine_raw([1, 1], "conservative") == 1.0
    assert combine_raw([1, -1], "conservative") == 0.0
    assert combine_raw([1, 0], "conservative") == 0.0
    assert combine_raw([1, 1, -1], "aggressive") == 1.0
    assert combine_raw([1, -1], "aggressive") == 0.0
    assert combine_raw([-1, -1, 1], "aggressive") == -1.0
    assert hit_stop(100, 96, 1, 0.03, 0.06) == "stop_loss"
    assert hit_stop(100, 107, 1, 0.03, 0.06) == "take_profit"
    assert hit_stop(100, 104, 1, 0.03, 0.06) is None
    assert hit_stop(100, 93, -1, 0.03, 0.06) == "take_profit"
    assert hit_stop(100, 104, -1, 0.03, 0.06) == "stop_loss"
    assert book_is_synthetic([{"tape": "synthetic"}])
    assert book_is_synthetic([{"tape": "binance_public"}, {"tape": None}])
    assert not book_is_synthetic([{"tape": "binance_public"}])
    assert not book_is_synthetic([{"tape": "ibkr_stored"}])
    assert mix_asteroid_id("crypto_spot", ["rsi14_slope", "rsi2_mr"]) == "ast_mix_crypto_spot_rsi14_slope_rsi2_mr"
    board = {("rsi2_mr", "crypto_spot"): "paper", ("rsi14_slope", "crypto_spot"): "rejected"}
    assert mix_board_state(["rsi2_mr", "rsi14_slope"], "crypto_spot", board) == "candidate"
    assert mix_board_state(["rsi2_mr", "rsi14_slope"], "crypto_spot", {k: "paper" for k in board}) == "paper"


def test_ibkr_ui_candles_skip_remote_probe():
    cache = {"SPY:1h": generate_bars("SPY", n=80)}
    called = {"n": 0}

    def boom(_s, _t, n):
        called["n"] += 1
        raise TimeoutError("ibkr hang")

    bars, tape, err = cached_bars(
        cache,
        symbol="SPY",
        timeframe="1h",
        limit=80,
        remote=True,
        remote_name="ibkr",
        current_tape="synthetic",
        load_remote=boom,
        load_synth=lambda _s, _t, n: generate_bars("SPY", n=n),
        probe_remote=False,
    )
    assert called["n"] == 0
    assert err is None
    assert tape == "synthetic"
    assert bars[-1].close == cache["SPY:1h"][-1].close


def test_ibkr_daily_date_parses():
    from pulsar.markets.remote import _parse_ibkr_ts

    ts = _parse_ibkr_ts("20261012", SimpleNamespace(parseIBDatetime=lambda _s: (_ for _ in ()).throw(ValueError("bad"))))
    assert ts.year == 2026 and ts.month == 10 and ts.day == 12


def test_ibkr_adapter_quote_uses_remote_when_connected(tmp_path: Path, monkeypatch):
    remote = [_bar(757.12) for _ in range(40)]

    monkeypatch.setattr("pulsar.markets.ibkr_equity.fetch_ibkr_bars", lambda *args, **kwargs: remote)
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=True,
    )
    equity = MarketRegistry(settings).get("ibkr_equity")
    bars = equity.candles("SPY", timeframe="1d", limit=40)
    assert equity.tape_source == "ibkr"
    assert bars[-1].close == 757.12


def test_ibkr_adapter_quote_falls_back_when_tws_down(tmp_path: Path, monkeypatch):
    def boom(*args, **kwargs):
        raise TimeoutError("no tws")

    monkeypatch.setattr("pulsar.markets.ibkr_equity.fetch_ibkr_bars", boom)
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=True,
    )
    equity = MarketRegistry(settings).get("ibkr_equity")
    bars = equity.candles("SPY", limit=80)
    assert bars
    assert equity.tape_source == "synthetic"


def test_remote_cache_drops_stale_synthetic():
    cache = {"BTCUSDT:1h": generate_bars("BTCUSDT", n=500)}
    remote = [_bar(81340.7) for _ in range(800)]
    bars, tape, err = cached_bars(
        cache,
        symbol="BTCUSDT",
        timeframe="1h",
        limit=50,
        remote=True,
        remote_name="binance_public",
        current_tape="synthetic",
        load_remote=lambda _s, _t, n: remote[:n],
        load_synth=lambda _s, _t, n: generate_bars("BTCUSDT", n=n),
    )
    assert err is None
    assert tape == "binance_public"
    assert bars[-1].close == 81340.7
    assert cache["BTCUSDT:1h"][-1].close == 81340.7


def test_binance_adapter_refetches_when_remote_tape_on(tmp_path: Path, monkeypatch):
    remote = [_bar(81340.7) for _ in range(800)]
    monkeypatch.setattr("pulsar.markets.binance_spot.fetch_binance_klines", lambda *args, **kwargs: remote)
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=True,
        ibkr_enabled=False,
    )
    spot = MarketRegistry(settings).get("binance_spot")
    spot._cache["BTCUSDT:1h"] = generate_bars("BTCUSDT", n=500)
    spot.tape_source = "synthetic"
    bars = spot.candles("BTCUSDT", limit=50)
    assert spot.tape_source == "binance_public"
    assert bars[-1].close == 81340.7
    with pytest.raises(FirstSandboxReadOnly):
        spot.place_order(Order(symbol="BTCUSDT", side="buy", quantity=0.01))
    assert spot.tape_source == "binance_public"


def test_compose_mix_planet_and_seed_legs_stay_locked(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    got = rt.compose_asteroid(
        "crypto_spot",
        ["rsi2_mr", "rsi14_slope", "noise_control"],
        style="激进",
        stop_loss_pct=5,
        take_profit_pct=12,
    )
    assert got["ok"] is True
    ast = got["asteroid"]
    assert ast["mix"] is True
    assert ast["style"] == "aggressive"
    assert ast["factor_ids"] == ["rsi2_mr", "rsi14_slope"]
    assert abs(ast["stop_loss_pct"] - 0.05) < 1e-9
    assert abs(ast["take_profit_pct"] - 0.12) < 1e-9
    listed = {row["id"] for row in rt.list_asteroids()}
    assert ast["id"] in listed
    locked = rt.patch_asteroid("ast_rsi2_mr_crypto_spot", {"factor_ids": ["rsi2_mr", "rsi14_slope"]})
    assert locked["ok"] is False
    assert locked["reason"] == "seed_legs_locked"
    one = rt.compose_asteroid("crypto_spot", ["rsi2_mr"])
    assert one["reason"] == "need_two_factors"
    patched = rt.patch_asteroid(ast["id"], {"factor_ids": ["rsi2_mr", "rsi14_slope", "rsi7_mr"], "style": "conservative"})
    assert patched["ok"] is True
    assert patched["asteroid"]["factor_ids"] == ["rsi2_mr", "rsi14_slope", "rsi7_mr"]
    assert patched["asteroid"]["style"] == "conservative"


def test_compose_api(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert 'id="sec-strategy"' in home.text
    assert 'id="asteroid-style"' in home.text
    body = client.post(
        "/v1/asteroids",
        json={"sleeve_id": "crypto_spot", "factor_ids": ["rsi7_mr", "rsi21_mr"], "style": "conservative"},
    )
    assert body.status_code == 200
    ast = body.json()["asteroid"]
    assert ast["mix"] is True
    assert ast["factor_ids"] == ["rsi7_mr", "rsi21_mr"]
    denied = client.patch("/v1/asteroids/ast_rsi7_mr_crypto_spot", json={"factor_ids": ["rsi7_mr", "rsi21_mr"]})
    assert denied.status_code == 400
    assert denied.json()["detail"] == "seed_legs_locked"


def test_stops_skip_synthetic_and_flatten_real_tape(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    syn_id = "ast_rsi14_mr_crypto_spot"
    rt.patch_asteroid(syn_id, {"stop_loss_pct": 0.03, "take_profit_pct": 0.06})
    rt.db.add_order(
        {
            "id": "syn-1",
            "market_id": "binance_spot",
            "symbol": "BTCUSDT",
            "side": "buy",
            "quantity": 0.01,
            "price": 40432.44,
            "fee": 0.1,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "asteroid_id": syn_id,
            "tape": "synthetic",
            "ts": "2026-10-21T00:00:00+00:00",
        }
    )
    spot = rt.markets.get("binance_spot")
    spot.tape_source = "binance_public"
    spot.candles = lambda symbol, timeframe="1h", limit=500: [SimpleNamespace(close=76000.0)]
    assert rt._apply_stops({"crypto_spot"}) == []
    detail = rt.get_asteroid(syn_id)
    assert detail["ledger"]["tape_synthetic"] is True
    assert detail["ledger"]["quantity"] == 0.01

    live_id = "ast_rsi7_mr_crypto_spot"
    rt.patch_asteroid(live_id, {"stop_loss_pct": 0.03, "take_profit_pct": 0.06})
    rt.db._conn.execute(
        "INSERT OR REPLACE INTO promotions (factor_id, sleeve_id, state, reason, updated) VALUES (?, ?, ?, ?, ?)",
        ("rsi7_mr", "crypto_spot", "paper", "test", "2026-10-24T00:00:00+00:00"),
    )
    rt.db._conn.commit()
    spot.candles = lambda symbol, timeframe="1h", limit=500: [
        SimpleNamespace(ts=datetime(2026, 10, 22, tzinfo=timezone.utc), open=80000.0, high=80000.0, low=80000.0, close=80000.0, volume=1000.0),
        SimpleNamespace(ts=datetime(2026, 10, 22, 1, tzinfo=timezone.utc), open=80000.0, high=80000.0, low=80000.0, close=80000.0, volume=1000.0),
    ]
    placed = rt.operator.place(
        "binance_spot",
        Order(
            symbol="BTCUSDT",
            side="buy",
            quantity=0.01,
            factor_id="rsi7_mr",
            asteroid_id=live_id,
        ),
        live_enabled=False,
    )
    assert placed["ok"] is True
    assert placed["fill"]["tape"] == "binance_public"
    assert placed["fill"]["price"] > 80000.0
    assert placed["sandbox"] == "second"
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        [
            Bar(
                ts=datetime(2026, 10, 22, 2, tzinfo=timezone.utc),
                open=76000.0,
                high=76000.0,
                low=76000.0,
                close=76000.0,
                volume=1000.0,
            ),
            Bar(
                ts=datetime(2026, 10, 22, 3, tzinfo=timezone.utc),
                open=76000.0,
                high=76000.0,
                low=76000.0,
                close=76000.0,
                volume=1000.0,
            ),
        ],
        tape="binance_public",
    )
    fills = rt._apply_stops({"crypto_spot"})
    assert fills
    assert fills[0]["asteroid_id"] == live_id
    assert fills[0]["reason"] == "stop"
    assert fills[0]["side"] == "sell"
    live = rt.get_asteroid(live_id)
    assert live["ledger"]["tape_synthetic"] is False
    assert abs(live["ledger"]["quantity"]) < 1e-9


def test_operator_stamps_remote_tape_on_fill(tmp_path: Path, monkeypatch):
    remote = [_bar(81340.7) for _ in range(800)]
    monkeypatch.setattr("pulsar.markets.binance_spot.fetch_binance_klines", lambda *args, **kwargs: remote)
    rt = _runtime(tmp_path, pulsar_remote_tape=True)
    rt.overview()
    rt.db._conn.execute(
        "INSERT OR REPLACE INTO promotions (factor_id, sleeve_id, state, reason, updated) VALUES (?, ?, ?, ?, ?)",
        ("rsi14_mr", "crypto_spot", "paper", "test", "2026-10-24T00:00:00+00:00"),
    )
    rt.db._conn.commit()
    spot = rt.markets.get("binance_spot")
    spot._cache["BTCUSDT:1h"] = generate_bars("BTCUSDT", n=500)
    spot.tape_source = "synthetic"
    placed = rt.operator.place(
        "binance_spot",
        Order(symbol="BTCUSDT", side="buy", quantity=0.01, factor_id="rsi14_mr", asteroid_id="ast_rsi14_mr_crypto_spot"),
        live_enabled=False,
    )
    assert placed["ok"] is True
    assert placed["fill"]["price"] > 81340.7
    assert placed["fill"]["tape"] == "binance_public"
    assert placed["sandbox"] == "second"
    assert placed["venue_touched"] is False
    row = rt.db.fetchone("SELECT tape, price, sandbox, venue_touched FROM orders WHERE id = ?", (placed["fill"]["order_id"],))
    assert row["tape"] == "binance_public"
    assert row["price"] > 81340.7
    assert row["sandbox"] == "second"
    assert int(row["venue_touched"] or 0) == 0
