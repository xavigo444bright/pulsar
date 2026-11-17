from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.backtest.window import fetch_limit, resolve_window, slice_bars
from pulsar.config import Settings
from pulsar.markets.synthetic import generate_bars
from pulsar.research.picks import pick_rows, screening_specs
from pulsar.runtime import build_runtime
from pulsar.sleeves import screen_for


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_screen_is_larger_than_seed_watch():
    crypto = screen_for("crypto_spot")
    us = screen_for("us_equity")
    assert "LINKUSDT" in crypto
    assert "AMZN" in us
    assert "IWM" in us
    assert "V" in us
    assert "NFLX" in us
    assert "COST" in us
    assert len(crypto) >= 14
    assert len(us) >= 24


def test_rsi2_and_rsi21_rank_names_differently():
    quotes = []
    bars_map = {}
    for symbol in screen_for("us_equity"):
        bars = generate_bars(symbol, n=80, timeframe="1d")
        bars_map[symbol] = bars
        quotes.append({"symbol": symbol, "last": bars[-1].close, "tape": "synthetic", "change_pct": 0.0})
    specs = {spec.id: spec for spec in screening_specs()}
    a = {row["symbol"]: row["score"] for row in pick_rows(specs["rsi2_mr"], quotes, bars_map, top_n=8)}
    b = {row["symbol"]: row["score"] for row in pick_rows(specs["rsi21_mr"], quotes, bars_map, top_n=8)}
    assert a != b
    top_a = [row["symbol"] for row in pick_rows(specs["rsi2_mr"], quotes, bars_map)]
    top_b = [row["symbol"] for row in pick_rows(specs["rsi21_mr"], quotes, bars_map)]
    assert top_a
    assert top_b


def test_slice_window_keeps_requested_year():
    bars = generate_bars("SPY", n=400, timeframe="1d")
    window = resolve_window(timeframe="1d", bars=bars, window="1y")
    sliced = slice_bars(bars, window["start"], window["end"])
    assert sliced
    assert sliced[0].ts.date() >= window["start"].date()
    assert sliced[-1].ts.date() <= window["end"].date()
    assert len(sliced) < len(bars)


def test_tape_board_exposes_per_factor_picks(tmp_path: Path):
    rt = _runtime(tmp_path)
    tape = rt.tape_board()
    assert tape["picks"]
    crypto = [row for row in tape["picks"] if row["sleeve_id"] == "crypto_spot"]
    names = {row["factor_id"] for row in crypto}
    assert "rsi2_mr" in names
    assert "rsi21_mr" in names
    assert all(row["items"] for row in crypto)


def test_backtest_api_accepts_window(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    aid = "ast_rsi14_mr_crypto_spot"
    bt = client.post(f"/v1/asteroids/{aid}/backtest", json={"window": "1m"})
    assert bt.status_code == 200
    metrics = bt.json()["backtest"]["metrics"]
    assert metrics["window_id"] == "1m"
    assert metrics["window_label"]
    detail = client.get(f"/v1/asteroids/{aid}")
    assert detail.json()["backtest_windows"]
    assert any(row["id"] == "1m" for row in detail.json()["backtest_windows"])


def test_hourly_three_month_fetch_covers_window():
    bars = generate_bars("BTCUSDT", n=50, timeframe="1h")
    window = resolve_window(timeframe="1h", bars=bars, window="3m")
    assert fetch_limit("1h", window) >= 90 * 24


def test_custom_span_fetch_not_capped_at_1000():
    window = resolve_window(
        timeframe="1h",
        bars=[],
        window="custom",
        start="2026-09-03",
        end="2026-11-03",
    )
    assert window["id"] == "custom"
    assert fetch_limit("1h", window) > 1000


def test_backtest_custom_window_slices_and_keeps_style(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    aid = "ast_rsi14_mr_crypto_spot"
    bt = client.post(
        f"/v1/asteroids/{aid}/backtest",
        json={
            "window": "custom",
            "start": "2022-01-10",
            "end": "2022-01-20",
            "style": "aggressive",
        },
    )
    assert bt.status_code == 200
    metrics = bt.json()["backtest"]["metrics"]
    assert metrics["window_id"] == "custom"
    assert metrics["start"] == "2022-01-10"
    assert metrics["end"] == "2022-01-20"
    assert metrics["style"] == "aggressive"
    assert metrics["actual_start"] >= "2022-01-10"
    assert metrics["actual_end"] <= "2022-01-20"
    assert metrics["bar_count"] < 400
    for leg in metrics.get("factor_legs") or []:
        assert leg["style"] == "aggressive"
        assert leg["window_id"] == "custom"


def test_binance_klines_paginates_past_1000(monkeypatch):
    from pulsar.markets import remote

    calls: list[str] = []

    def fake_get(url: str, headers=None, timeout: float = 10.0):
        calls.append(url)
        page = 1000 if "endTime" not in url else 250
        origin = 1_700_000_000_000 if "endTime" not in url else 1_696_400_000_000
        rows = []
        for i in range(page):
            ts = origin + i * 3_600_000
            rows.append([ts, "1", "1", "1", "1", "1"])
        return 200, rows

    monkeypatch.setattr(remote, "binance_get_json", fake_get)
    bars = remote.fetch_binance_klines("BTCUSDT", "1h", limit=1200)
    assert len(bars) == 1200
    assert len(calls) >= 2
    assert any("endTime=" in url for url in calls[1:])


def test_binance_klines_forward_from_since(monkeypatch):
    from datetime import datetime, timezone

    from pulsar.markets import remote

    calls: list[str] = []
    since = datetime(2026, 11, 14, 9, tzinfo=timezone.utc)
    end = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)

    def fake_get(url: str, headers=None, timeout: float = 10.0):
        calls.append(url)
        rows = []
        origin = int(since.timestamp() * 1000)
        for i in range(5):
            ts = origin + i * 3_600_000
            rows.append([ts, "1", "1", "1", "1", "1"])
        return 200, rows

    monkeypatch.setattr(remote, "binance_get_json", fake_get)
    bars = remote.fetch_binance_klines("BTCUSDT", "1h", since=since, end=end)
    assert calls
    assert any("startTime=" in url for url in calls)
    assert all("interval=1h" in url for url in calls)
    assert all(bar.ts > since for bar in bars)
    assert all(bar.ts <= end for bar in bars)
    assert bars
    assert bars[0].ts == datetime(2026, 11, 14, 10, tzinfo=timezone.utc)
