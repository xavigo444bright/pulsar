from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pulsar.config import Settings
from pulsar.markets.minute_screen import record_minute_screen
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.sandbox import costs_for
from pulsar.markets.sandbox import quote_fill as real_quote_fill
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.sleeves import SLEEVE_BY_ID
from pulsar.research.execution_clock import in_execution_session
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import dump_spec, parse_ts
from pulsar.runtime import build_runtime

ET = ZoneInfo("America/New_York")


def _daily(start: date, n: int, close: float = 650.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = close + (i % 7)
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1_000.0))
    return bars


def _hourly(start: datetime, n: int, close: float = 5_000.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = start + timedelta(hours=i)
        px = close + i
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1_000.0))
    return bars


def _minute(ts: datetime, open_px: float) -> Bar:
    return Bar(
        ts=ts,
        open=open_px,
        high=open_px + 0.5,
        low=open_px - 0.5,
        close=open_px,
        volume=1_000.0,
    )


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.ensure_seed_asteroids()
    return rt


def _freeze(rt, sleeve_id: str, monkeypatch) -> None:
    rt.db.set_promotion("rsi14_mr", sleeve_id, "paper", "test")
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    aid = f"ast_rsi14_mr_{sleeve_id}"
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi14_mr",
        sleeve_id,
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)


def test_regular_session_is_weekday_cash_hours_only():
    tuesday = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    assert in_execution_session("us_equity", tuesday) is True
    assert in_execution_session("us_equity", tuesday.replace(hour=8)) is False
    assert in_execution_session("us_equity", tuesday.replace(hour=16)) is False
    saturday = datetime(2026, 12, 5, 10, 30, tzinfo=ET)
    assert in_execution_session("us_equity", saturday) is False
    assert in_execution_session("crypto_spot", saturday) is True
    assert in_execution_session("us_future", datetime(2026, 12, 1, 3, 0, tzinfo=ET)) is True


def test_signal_uses_previous_minute_and_fill_uses_next_open(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hourly(datetime(2024, 1, 1, tzinfo=timezone.utc), 30),
        tape="binance_public",
    )
    record_minute_screen("rsi14_mr", "crypto_spot", tmp_path)
    start = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    bars = [
        _minute(start, 5_020.0),
        _minute(start + timedelta(minutes=1), 5_029.0),
        _minute(start + timedelta(minutes=2), 5_035.0),
    ]
    RealtimeCache(tmp_path).append("binance_spot", "BTCUSDT", "1m", bars, "binance_public")
    RealtimeCache(tmp_path).append(
        "binance_spot",
        "BTCUSDT",
        "1h",
        [_minute(datetime(2026, 12, 1, 17, tzinfo=timezone.utc), 8_888.0)],
        "binance_public",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "crypto_spot", monkeypatch)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_crypto_spot",
        now=datetime(2026, 12, 1, 12, 10, tzinfo=timezone.utc),
        execution_minute=start + timedelta(minutes=2),
    )
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert fills
    first = fills[0]
    assert parse_ts(first["signal_ts"]) == start
    assert parse_ts(first["ts"]) == start + timedelta(minutes=1)
    assert parse_ts(first["ts"]) > parse_ts(first["signal_ts"])
    assert first["mid_price"] == 5_029.0
    assert all(float(row["mid_price"]) in {5_029.0, 5_035.0} for row in fills)
    assert all(float(row["mid_price"]) != 8_888.0 for row in fills)
    assert all(row.get("reason") != "stop" for row in out["fills"])


def test_minute_past_the_clock_does_not_decide(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hourly(datetime(2024, 1, 1, tzinfo=timezone.utc), 30),
        tape="binance_public",
    )
    record_minute_screen("rsi14_mr", "crypto_spot", tmp_path)
    start = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    clock = start + timedelta(minutes=1)
    later = start + timedelta(minutes=2)
    RealtimeCache(tmp_path).append(
        "binance_spot",
        "BTCUSDT",
        "1m",
        [_minute(start, 5_020.0), _minute(clock, 5_029.0), _minute(later, 99.0)],
        "binance_public",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "crypto_spot", monkeypatch)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_crypto_spot",
        now=datetime(2026, 12, 1, 12, 10, tzinfo=timezone.utc),
        execution_minute=clock,
    )
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert len(fills) == 1
    fill = fills[0]
    assert parse_ts(fill["ts"]) == clock
    assert fill["mid_price"] == 5_029.0
    assert float(fill["price"]) != 99.0
    replay = parse_ts(rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")["last_replay_ts"])
    assert replay == clock
    stored = rt.db.fetchall("SELECT ts FROM orders")
    assert stored
    assert all(parse_ts(row["ts"]) != later for row in stored)


def test_missing_minute_does_not_fill_at_the_daily_open(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY",
        "1d",
        _daily(date(2021, 11, 16), 1827, close=650.0),
        tape="ibkr",
    )
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    clock = datetime(2026, 12, 1, 10, 31, tzinfo=ET)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1m",
        [
            _minute(datetime(2026, 12, 1, 10, 30, tzinfo=ET), 11.0),
            _minute(datetime(2026, 12, 1, 10, 32, tzinfo=ET), 99.0),
        ],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
        execution_minute=clock,
    )
    assert out["fills"] == []
    orders = rt.db.fetchall("SELECT ts, price FROM orders")
    assert orders == []


def test_minute_book_is_not_stopped_out_at_the_daily_close(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    last = daily[-1]
    daily[-1] = Bar(ts=last.ts, open=106.0, high=107.0, low=105.0, close=106.0, volume=1_000.0)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    signal_bar = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill_bar = signal_bar + timedelta(minutes=1)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1m",
        [_minute(signal_bar, 110.0), _minute(fill_bar, 110.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
        execution_minute=fill_bar,
    )
    signals = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert signals
    assert signals[0]["side"] == "buy"
    assert signals[0]["mid_price"] == 110.0
    assert not any(row.get("reason") == "stop" for row in out["fills"])
    assert all(abs(float(row["price"]) - 106.0) > 1 for row in out["fills"])


def test_weekend_gap_does_not_sell_a_flat_book(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY",
        "1d",
        _daily(date(2021, 11, 16), 1827, close=650.0),
        tape="ibkr",
    )
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    friday = datetime(2026, 12, 4, 15, 59, tzinfo=ET)
    monday_open = datetime(2026, 12, 7, 9, 30, tzinfo=ET)
    monday_next = monday_open + timedelta(minutes=1)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1m",
        [_minute(friday, 200.0), _minute(monday_open, 201.0), _minute(monday_next, 202.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)

    def _only_friday(spec, bars, _friday=friday):
        if not bars:
            return 0.0
        return 1.0 if parse_ts(bars[-1].ts) == _friday else 0.0

    def _as_sign(signs, style):
        _ = style
        if not signs:
            return 0.0
        return float(signs[0])

    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", _only_friday)
    monkeypatch.setattr("pulsar.runtime.combine_raw", _as_sign)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 7, 10, 0, tzinfo=ET),
        execution_minute=monday_next,
    )
    assert all(row.get("side") != "sell" for row in out["fills"])
    stored = rt.db.fetchall("SELECT side, ts FROM orders")
    assert all(row["side"] != "sell" for row in stored)
    assert all(parse_ts(row["ts"]) != monday_open for row in stored)


def test_equity_minutes_outside_the_regular_session_do_not_fill(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY",
        "1d",
        _daily(date(2021, 11, 16), 1827, close=650.0),
        tape="ibkr",
    )
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    early = datetime(2026, 12, 1, 8, 0, tzinfo=ET)
    regular = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1m",
        [
            _minute(early, 17.0),
            _minute(early + timedelta(minutes=1), 18.0),
            _minute(regular, 640.0),
            _minute(regular + timedelta(minutes=1), 656.0),
        ],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
        execution_minute=regular + timedelta(minutes=1),
    )
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert len(fills) == 1
    fill = fills[0]
    assert parse_ts(fill["ts"]) == regular + timedelta(minutes=1)
    assert fill["mid_price"] == 656.0
    assert all(parse_ts(row["ts"]) != early + timedelta(minutes=1) for row in fills)
    assert all(row.get("reason") != "stop" for row in out["fills"])


def _spy_minutes(tmp_path, monkeypatch, minutes):
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY",
        "1d",
        _daily(date(2021, 11, 16), 1827, close=100.0),
        tape="ibkr",
    )
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    RealtimeCache(tmp_path).append("ibkr_equity", "SPY", "1m", minutes, "ibkr")
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)
    return rt


def _walk_spy(rt, clock):
    return rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
        execution_minute=clock,
    )


def _two_minutes(fill_open: float):
    signal = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill = signal + timedelta(minutes=1)
    bars = [_minute(signal, 108.0), _minute(fill, fill_open)]
    return signal, fill, bars


def test_off_screen_holding_is_flattened_and_not_reopened(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAA", "1d", daily, tape="ibkr")
    store.save("WIDE", "1d", daily, tape="ibkr")
    store.save("SPY", "1d", daily, tape="ibkr")

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "AAA"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    signal = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill = signal + timedelta(minutes=1)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "AAA",
        "1m",
        [_minute(signal, 108.0), _minute(fill, 110.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    _freeze(rt, "us_equity", monkeypatch)
    rt.db.add_order(
        {
            "id": "wide-carry",
            "market_id": "ibkr_equity",
            "symbol": "WIDE",
            "side": "buy",
            "quantity": 3,
            "price": 50.0,
            "fee": 0.0,
            "mode": "sim",
            "ts": "2026-11-18T00:00:00+00:00",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": "ast_rsi14_mr_us_equity",
            "tape": "ibkr",
            "sandbox": "second",
        }
    )
    out = rt.advance_second_sandbox(
        asteroid_id="ast_rsi14_mr_us_equity",
        now=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
        execution_minute=fill,
    )
    flat = [row for row in out["fills"] if row.get("reason") == "not_in_picks"]
    assert flat
    assert all(row.get("symbol") == "WIDE" for row in flat)
    assert all(row.get("side") == "sell" for row in flat)
    assert sum(float(row.get("quantity") or 0) for row in flat) == 3.0
    assert not any(row.get("symbol") == "WIDE" and row.get("side") == "buy" for row in out["fills"])
    opens = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert opens
    assert all(row.get("symbol") == "AAA" for row in opens)


def test_odd_lot_is_not_booked(tmp_path: Path, monkeypatch):
    _signal, fill, bars = _two_minutes(110.0)
    rt = _spy_minutes(tmp_path, monkeypatch, bars)
    monkeypatch.setattr("pulsar.runtime.affordable_lot_qty", lambda *_a, **_k: 0.4)
    out = _walk_spy(rt, fill)
    assert out["fills"] == []
    assert rt.db.fetchall("SELECT quantity FROM orders") == []


def test_fill_not_after_signal_is_not_booked(tmp_path: Path, monkeypatch):
    _signal, fill, bars = _two_minutes(110.0)
    rt = _spy_minutes(tmp_path, monkeypatch, bars)

    def _same_time(side, bar, quantity, costs, signal_ts=None, urgent=False, tape=None):
        quote = real_quote_fill(
            side, bar, quantity, costs, signal_ts=signal_ts, urgent=urgent, tape=tape
        )
        return replace(quote, fill_ts=quote.signal_ts)

    monkeypatch.setattr("pulsar.research.second_sandbox.quote_fill", _same_time)
    out = _walk_spy(rt, fill)
    assert out["fills"] == []
    stored = rt.db.fetchall("SELECT ts, signal_ts FROM orders")
    assert stored == []


def test_price_not_from_this_minute_open_is_not_booked(tmp_path: Path, monkeypatch):
    _signal, fill, bars = _two_minutes(110.0)
    rt = _spy_minutes(tmp_path, monkeypatch, bars)

    def _other_price(side, bar, quantity, costs, signal_ts=None, urgent=False, tape=None):
        quote = real_quote_fill(
            side, bar, quantity, costs, signal_ts=signal_ts, urgent=urgent, tape=tape
        )
        return replace(quote, price=quote.price + 10)

    monkeypatch.setattr("pulsar.research.second_sandbox.quote_fill", _other_price)
    out = _walk_spy(rt, fill)
    assert out["fills"] == []
    assert rt.db.fetchall("SELECT price FROM orders") == []


def test_whole_share_from_this_minute_is_booked(tmp_path: Path, monkeypatch):
    signal, fill, bars = _two_minutes(110.0)
    rt = _spy_minutes(tmp_path, monkeypatch, bars)
    out = _walk_spy(rt, fill)
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert len(fills) == 1
    booked = fills[0]
    assert booked["quantity"] == int(booked["quantity"])
    assert booked["quantity"] >= 1
    assert parse_ts(booked["signal_ts"]) == signal
    assert parse_ts(booked["ts"]) == fill
    assert parse_ts(booked["ts"]) > parse_ts(booked["signal_ts"])
    expected = real_quote_fill(
        "buy",
        bars[1],
        booked["quantity"],
        costs_for(SLEEVE_BY_ID["us_equity"]),
        signal_ts=booked["signal_ts"],
    )
    assert booked["mid_price"] == 110.0
    assert abs(float(booked["price"]) - expected.price) <= 1e-9


def test_unbooked_odd_lot_buy_does_not_sell_a_whole_share(tmp_path: Path, monkeypatch):
    first = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    second = first + timedelta(minutes=1)
    third = second + timedelta(minutes=1)
    bars = [_minute(first, 100.0), _minute(second, 100.0), _minute(third, 100.0)]
    rt = _spy_minutes(tmp_path, monkeypatch, bars)
    rt.db.add_order(
        {
            "id": "old-odd",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 0.4,
            "price": 100.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": "ast_rsi14_mr_us_equity",
            "tape": "ibkr_stored",
            "ts": "2026-11-01T15:00:00+00:00",
            "sandbox": "second",
        }
    )
    monkeypatch.setattr("pulsar.runtime.lot_qty", lambda sleeve_id, qty: 1.0)

    def _buy_then_flat(spec, rows, _first=first):
        if not rows:
            return 0.0
        return 1.0 if parse_ts(rows[-1].ts) == _first else 0.0

    def _as_sign(signs, style):
        _ = style
        if not signs:
            return 0.0
        return float(signs[0])

    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", _buy_then_flat)
    monkeypatch.setattr("pulsar.runtime.combine_raw", _as_sign)
    out = _walk_spy(rt, third)
    assert all(
        not (row.get("side") == "sell" and float(row.get("quantity") or 0) >= 1)
        for row in out["fills"]
    )
    stored = rt.db.fetchall("SELECT id, side, quantity FROM orders")
    old = next(row for row in stored if row["id"] == "old-odd")
    assert abs(float(old["quantity"]) - 0.4) < 1e-9
    fresh = [row for row in stored if row["id"] != "old-odd"]
    assert all(not (row["side"] == "sell" and float(row["quantity"]) >= 1) for row in fresh)
