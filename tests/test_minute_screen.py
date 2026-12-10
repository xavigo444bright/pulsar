import inspect
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pulsar.markets.minute_screen import (
    _names,
    last_closed_minute,
    last_closed_session_minute,
    load_minute_screen,
    pull_closed_minute_bars,
    record_minute_screen,
)
from pulsar.markets.qualify import read_research_archive
from pulsar.markets.quote_stream import connect_ibkr_stream, subscription_targets
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.equity_daily_extend import is_us_equity_holiday, us_equity_holidays
from pulsar.markets.remote import (
    clip_ibkr_history_bars,
    ibkr_gap_duration,
    ibkr_history_request,
    ibkr_minute_end_datetime,
)
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.picking import bars_for_picking
from pulsar.research.picks import TOP_N, pick_rows
from pulsar.research.rsi.miner import spec_by_id
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe, stream_timeframe, watchlist_for


def _daily(start: date, n: int, close: float = 100.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = close + (i % 7)
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1.0))
    return bars


def _hourly(start: datetime, n: int) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = start + timedelta(hours=i)
        px = 100.0 + i
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1.0))
    return bars


def _px(ts: datetime, close: float = 10.0) -> Bar:
    return Bar(ts=ts, open=close, high=close + 1, low=close - 1, close=close, volume=1)


def _minute(hour: int, minute: int, close: float = 10.0) -> Bar:
    return Bar(
        ts=datetime(2026, 12, 1, hour, minute, tzinfo=timezone.utc),
        open=close,
        high=close + 0.4,
        low=close - 0.4,
        close=close,
        volume=2.0,
    )


def _picked(factor_id: str, sleeve_id: str, data_dir) -> list[str]:
    sleeve = SLEEVE_BY_ID[sleeve_id]
    spec = spec_by_id(factor_id)
    assert spec is not None
    timeframe = quote_timeframe(sleeve.id)
    if sleeve.id == "us_equity":
        bars_map = bars_for_picking(sleeve.id, data_dir, primary=sleeve.symbol)
        tapes = {}
        for symbol in bars_map:
            archive = read_research_archive(data_dir, sleeve.market_id, symbol, timeframe) or {}
            tapes[symbol] = str(archive.get("tape") or "")
    else:
        archive = read_research_archive(data_dir, sleeve.market_id, sleeve.symbol, timeframe)
        primary = list(archive.get("bars") or []) if archive.get("state") == "ok" else None
        bars_map = bars_for_picking(
            sleeve.id,
            data_dir,
            primary=sleeve.symbol,
            primary_bars=primary,
        )
        tapes = {sleeve.symbol: str(archive.get("tape") or "")}
    quotes = []
    usable: dict[str, list[Bar]] = {}
    for symbol, bars in bars_map.items():
        if not bars:
            continue
        usable[symbol] = list(bars)
        quotes.append(
            {
                "symbol": symbol,
                "last": float(bars[-1].close),
                "tape": tapes.get(symbol) or "",
                "change_pct": 0.0,
            }
        )
    picked = pick_rows(spec, quotes, usable, top_n=TOP_N)
    return [str(row["symbol"]) for row in picked if row.get("symbol")]


def test_screen_comes_from_factor_picks_not_the_watchlist(tmp_path):
    equity = TapeStore(tmp_path, "ibkr_equity")
    names = ["SPY", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "III"]
    for name in names:
        equity.save(name, "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    crypto = TapeStore(tmp_path, "binance_spot")
    crypto.save(
        "BTCUSDT",
        "1h",
        _hourly(datetime(2024, 1, 1, tzinfo=timezone.utc), 30),
        tape="binance_public",
    )

    saved = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    other = record_minute_screen("rsi21_mr", "us_equity", tmp_path)
    btc = record_minute_screen("rsi14_mr", "crypto_spot", tmp_path)

    assert saved["ok"] is True
    assert saved["symbols"] == _picked("rsi14_mr", "us_equity", tmp_path)
    assert saved["symbols"] != list(watchlist_for("us_equity"))
    assert "AAA" in saved["symbols"]
    assert "AAA" not in watchlist_for("us_equity")
    assert "QQQ" not in saved["symbols"]
    assert "MSFT" not in saved["symbols"]
    disk = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert disk is not None
    assert disk["symbols"] == saved["symbols"]
    assert disk["factor_id"] == "rsi14_mr"
    assert disk["sleeve_id"] == "us_equity"

    assert other["factor_id"] == "rsi21_mr"
    assert other["symbols"] == _picked("rsi21_mr", "us_equity", tmp_path)
    again = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert again is not None
    assert again["symbols"] == saved["symbols"]

    assert btc["sleeve_id"] == "crypto_spot"
    assert btc["symbols"] == ["BTCUSDT"]
    assert btc["symbols"] == _picked("rsi14_mr", "crypto_spot", tmp_path)
    assert "ETHUSDT" not in btc["symbols"]
    assert "ETHUSDT" in watchlist_for("crypto_spot")

    seen: list[tuple[str, str]] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append((symbol, timeframe))
        # 美股按日要约：无缓存时 since 为该日会话起点。
        assert since == datetime(2026, 12, 1, 9, 30, tzinfo=ZoneInfo("America/New_York"))
        assert end == last_closed_minute(datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc))
        return []

    pulled = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc),
        fetch=fetch,
    )
    assert seen == [(name, "1m") for name in saved["symbols"]]
    assert "QQQ" not in {name for name, _tf in seen}
    assert pulled["orders"] is False
    assert pulled["wrote_research"] is False
    assert RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1m") is None
    assert RealtimeCache(tmp_path).load("ibkr_equity", "SPY", "1h") is None


def test_only_closed_minutes_are_cached_and_a_hole_is_a_gap(tmp_path):
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    recorded = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert recorded["symbols"] == ["AAA"]
    now = datetime(2026, 12, 1, 15, 5, 30, tzinfo=timezone.utc)
    calls: list[dict] = []

    def fetch(symbol, *, timeframe, since, end):
        calls.append({"symbol": symbol, "timeframe": timeframe, "since": since, "end": end})
        return [_minute(15, 1), _minute(15, 2), _minute(15, 4), _minute(15, 5, close=99)]

    out = pull_closed_minute_bars("rsi14_mr", "us_equity", tmp_path, now=now, fetch=fetch)
    assert len(calls) == 1
    assert calls[0]["symbol"] == "AAA"
    assert calls[0]["timeframe"] == "1m"
    assert calls[0]["end"] == datetime(2026, 12, 1, 15, 4, tzinfo=timezone.utc)
    # 无缓存时按日要约：since 用该日会话起点，不用短缓存 tip。
    assert calls[0]["since"] == datetime(2026, 12, 1, 9, 30, tzinfo=ZoneInfo("America/New_York"))
    assert out["orders"] is False
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1m")
    assert packed is not None
    assert [bar.ts.minute for bar in packed["bars"]] == [1, 2, 4]
    assert all(bar.close != 99 for bar in packed["bars"])
    assert all(bar.ts.minute != 3 for bar in packed["bars"])
    missing = datetime(2026, 12, 1, 15, 3, tzinfo=timezone.utc).isoformat()
    open_minute = datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc).isoformat()
    assert any(row["symbol"] == "AAA" and row["ts"] == missing for row in out["gaps"])
    assert all(row["ts"] != open_minute for row in out["gaps"])
    disk = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert disk is not None
    assert any(row["ts"] == missing for row in disk["gaps"])
    assert not (tmp_path / "tapes" / "ibkr_equity" / "AAA_1m.json").exists()
    assert RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1h") is None


def test_channel_failure_records_the_name_and_adds_no_bar(tmp_path):
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    seed = _minute(14, 0, close=8)
    RealtimeCache(tmp_path).append("ibkr_equity", "AAA", "1m", [seed], "ibkr")
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)

    def fetch(symbol, *, timeframe, since, end):
        raise ConnectionError("down")

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc),
        fetch=fetch,
    )
    assert out["ok"] is False
    assert out["failed"]
    assert all(row.get("symbol") == "AAA" for row in out["failed"])
    assert all("down" in str(row.get("reason") or "") for row in out["failed"])
    assert all(row.get("day") for row in out["failed"])
    assert out["appended"] == {}
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1m")
    assert packed is not None
    assert packed["n"] == 1
    assert packed["bars"][0].ts == seed.ts
    assert packed["bars"][0].close == 8
    disk = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert disk is not None
    assert disk["failed"] == out["failed"]


def test_long_hole_is_recorded_once_and_not_filled(tmp_path):
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    seed = Bar(
        ts=datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc),
        open=8,
        high=9,
        low=7,
        close=8,
        volume=1,
    )
    RealtimeCache(tmp_path).append("ibkr_equity", "AAA", "1m", [seed], "ibkr")
    fresh = _minute(15, 4)

    def fetch(symbol, *, timeframe, since, end):
        return [fresh]

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc),
        fetch=fetch,
    )
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1m")
    assert packed is not None
    assert [bar.ts for bar in packed["bars"]] == [seed.ts, fresh.ts]
    assert any(row["symbol"] == "AAA" and int(row.get("n") or 0) > 24 * 60 for row in out["gaps"])
    # 中间交易日要约裁空会另记带日 failed/gap，不能再静默吞掉。
    assert out["failed"]


def test_hyphen_share_class_keeps_listing_form_for_cache_and_fetch(tmp_path, monkeypatch):
    TapeStore(tmp_path, "ibkr_equity").save("BRK-B", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    assert _names(["BRK-A", "BRK-B", "BRKB", "BRKA", "AAA"]) == ["BRK-A", "BRK-B", "AAA"]

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "BRK-B"}, {"symbol": "AAA"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    saved = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert saved["symbols"] == ["BRK-B", "AAA"]
    seen: list[str] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 0, close=12)]

    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc),
        fetch=fetch,
    )
    assert seen == ["BRK-B", "AAA"]
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "BRK-B", "1m")
    assert packed is not None
    # 名单写法与压缩写法读到同一份分钟
    compact = RealtimeCache(tmp_path).load("ibkr_equity", "BRKB", "1m")
    assert compact is not None
    assert [bar.ts for bar in compact["bars"]] == [bar.ts for bar in packed["bars"]]
    path = RealtimeCache(tmp_path).path_for("ibkr_equity", "BRK-B", "1m")
    assert path is not None
    assert "BRK-B_1m" in path.name
    assert RealtimeCache(tmp_path).path_for("ibkr_equity", "BRKB", "1m") == path


def test_hyphen_cache_reads_legacy_compact_file_and_migrates_on_append(tmp_path):
    """现场旧文件是 BRKB_1m.json：读 BRK-B 也能拿到；写入迁到名单写法。"""

    import json

    from pulsar.markets.realtime_cache import REALTIME_CACHE_KIND

    legacy = tmp_path / "realtime" / "ibkr_equity" / "BRKB_1m.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    seed_ts = datetime(2026, 12, 4, 15, 0, tzinfo=ZoneInfo("America/New_York"))
    legacy.write_text(
        json.dumps(
            {
                "kind": REALTIME_CACHE_KIND,
                "tape": "ibkr",
                "symbol": "BRKB",
                "timeframe": "1m",
                "as_of": seed_ts.isoformat(),
                "first_ts": seed_ts.isoformat(),
                "n": 1,
                "bars": [_px(seed_ts, close=300).model_dump(mode="json")],
            }
        ),
        encoding="utf-8",
    )
    cache = RealtimeCache(tmp_path)
    packed = cache.load("ibkr_equity", "BRK-B", "1m")
    assert packed is not None
    assert len(packed["bars"]) == 1
    assert cache.last_ts("ibkr_equity", "BRK-B", "1m") == seed_ts
    assert cache.load("ibkr_equity", "BRKB", "1m") is not None

    newer = _px(datetime(2026, 12, 4, 15, 1, tzinfo=ZoneInfo("America/New_York")), close=301)
    written = cache.append("ibkr_equity", "BRK-B", "1m", [newer], "ibkr")
    assert written is not None
    listing = cache.path_for("ibkr_equity", "BRK-B", "1m")
    assert listing is not None and listing.is_file()
    assert "BRK-B_1m" in listing.name
    assert not legacy.is_file()
    again = cache.load("ibkr_equity", "BRKB", "1m")
    assert again is not None
    assert len(again["bars"]) == 2


def test_empty_weekday_pull_records_failed_with_day(tmp_path, monkeypatch):
    """工作日要约返回空列表：failed 带日，不静默 continue。"""

    _equity_names(tmp_path, ["CLX"])

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)

    def fetch(symbol, *, timeframe, since, end):
        return []

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 11, 24, 12, 0, tzinfo=ZoneInfo("America/New_York")),
        since=datetime(2026, 11, 24, 9, 30, tzinfo=ZoneInfo("America/New_York")),
        fetch=fetch,
    )
    assert out["failed"]
    assert all(row.get("symbol") == "CLX" for row in out["failed"])
    assert any(row.get("day") == "2026-11-24" for row in out["failed"])
    assert any("空历史" in str(row.get("reason") or "") for row in out["failed"])
    assert any(row.get("symbol") == "CLX" for row in out["gaps"])
    assert RealtimeCache(tmp_path).load("ibkr_equity", "CLX", "1m") is None


def test_default_pull_asks_for_one_minute_without_opening_a_channel(tmp_path, monkeypatch):
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hourly(datetime(2024, 1, 1, tzinfo=timezone.utc), 30),
        tape="binance_public",
    )
    TapeStore(tmp_path, "ibkr_futures").save("MES", "1d", _daily(date(2024, 1, 1), 30), tape="ibkr")
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    record_minute_screen("rsi14_mr", "crypto_spot", tmp_path)
    record_minute_screen("rsi14_mr", "us_future", tmp_path)
    seen: list[tuple[str, str, str]] = []

    def fake_ibkr(symbol, asset, host, port, client_id, timeframe="1h", **kwargs):
        seen.append((asset, symbol, timeframe))
        return []

    def fake_binance(symbol, timeframe="1h", **kwargs):
        seen.append(("binance", symbol, timeframe))
        return []

    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", fake_ibkr)
    monkeypatch.setattr("pulsar.markets.remote.fetch_binance_klines", fake_binance)
    now = datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc)
    pull_closed_minute_bars("rsi14_mr", "us_equity", tmp_path, now=now)
    pull_closed_minute_bars("rsi14_mr", "crypto_spot", tmp_path, now=now)
    pull_closed_minute_bars("rsi14_mr", "us_future", tmp_path, now=now)
    assert seen == [
        ("us_equity", "AAA", "1m"),
        ("binance", "BTCUSDT", "1m"),
        ("us_future", "MES", "1m"),
    ]
    assert RealtimeCache(tmp_path).load("ibkr_equity", "AAA", "1m") is None
    assert RealtimeCache(tmp_path).load("binance_spot", "BTCUSDT", "1m") is None
    assert RealtimeCache(tmp_path).load("ibkr_futures", "MES", "1m") is None


def test_watchlist_hour_fetch_stays_hourly():
    assert stream_timeframe("crypto_spot") == "1h"
    assert stream_timeframe("us_equity") == "1h"
    assert stream_timeframe("us_future") == "1h"
    targets = subscription_targets()
    assert targets
    assert {item.timeframe for item in targets} == {"1h"}
    symbols = {item.symbol for item in targets}
    assert "ETHUSDT" in symbols
    assert "AAA" not in symbols
    expected: set[str] = set()
    for sid in ("crypto_spot", "us_equity", "us_future"):
        for name in watchlist_for(sid):
            if sid == "us_future" and name != "MES":
                continue
            expected.add(name)
    assert symbols == expected
    source = inspect.getsource(connect_ibkr_stream)
    assert 'barSizeSetting="1 hour"' in source
    assert "1 min" not in source

    hourly = ibkr_history_request("1h", 100)
    assert hourly["barSizeSetting"] == "1 hour"
    assert hourly["durationStr"] == "5 D"
    assert hourly["useRTH"] is False
    assert hourly["endDateTime"] == ""
    assert ibkr_history_request("1h", 120)["durationStr"] == "2 M"
    assert ibkr_history_request("1h", 400)["durationStr"] == "6 M"
    assert ibkr_history_request("1h", 900)["durationStr"] == "1 Y"
    assert ibkr_history_request("1h", 5000)["barSizeSetting"] == "1 hour"

    daily = ibkr_history_request("1d", 2000)
    assert daily["barSizeSetting"] == "1 day"
    assert daily["durationStr"] == "10 Y"
    assert daily["useRTH"] is True
    gap = ibkr_history_request("1d", 50, since=date(2026, 11, 1), end=date(2026, 11, 13))
    assert gap["barSizeSetting"] == "1 day"
    assert gap["durationStr"] == ibkr_gap_duration(date(2026, 11, 1), date(2026, 11, 13))
    assert gap["endDateTime"] == "20261113 16:00:00"

    minute = ibkr_history_request("1m", 5000)
    assert minute["barSizeSetting"] == "1 min"
    assert minute["durationStr"] == "1 D"
    assert minute["endDateTime"] == ""
    minute_day = ibkr_history_request("1m", 5000, end=date(2026, 11, 20))
    assert minute_day["barSizeSetting"] == "1 min"
    assert minute_day["durationStr"] == "1 D"
    assert minute_day["endDateTime"] == "20261120 16:00:00 US/Eastern"
    minute_ts = ibkr_history_request(
        "1m",
        5000,
        end=datetime(2026, 12, 1, 15, 4, tzinfo=timezone.utc),
    )
    assert minute_ts["durationStr"] == "1 D"
    assert minute_ts["endDateTime"] == "20261201 10:04:00 US/Eastern"
    assert ibkr_history_request("15m", 10)["barSizeSetting"] == "1 day"


def test_minute_clip_does_not_change_daily_or_hourly_days():
    start = datetime(2026, 12, 1, 15, 1, tzinfo=timezone.utc)
    minutes = [
        Bar(ts=start, open=10, high=11, low=9, close=10, volume=1),
        Bar(ts=start + timedelta(minutes=1), open=10, high=11, low=9, close=10, volume=1),
        Bar(ts=start + timedelta(minutes=2), open=10, high=11, low=9, close=10, volume=1),
    ]
    kept = clip_ibkr_history_bars(minutes, "1m", start, None, 500)
    assert [bar.ts.minute for bar in kept] == [2, 3]

    since = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)
    hourly = [
        _px(datetime(2026, 12, 1, 16, tzinfo=timezone.utc)),
        _px(datetime(2026, 12, 2, 15, tzinfo=timezone.utc)),
    ]
    kept_hour = clip_ibkr_history_bars(hourly, "1h", since, None, 500)
    assert [bar.ts.day for bar in kept_hour] == [2]

    daily = [
        _px(datetime(2026, 12, 1, tzinfo=timezone.utc)),
        _px(datetime(2026, 12, 2, tzinfo=timezone.utc)),
    ]
    kept_day = clip_ibkr_history_bars(daily, "1d", date(2026, 12, 1), None, 500)
    assert [bar.ts.day for bar in kept_day] == [2]


def _equity_names(tmp_path: Path, symbols: list[str]) -> None:
    store = TapeStore(tmp_path, "ibkr_equity")
    for name in symbols:
        store.save(name, "1d", _daily(date(2018, 1, 1), 210), tape="ibkr")


def _order(
    symbol: str,
    side: str,
    qty: float,
    *,
    factor: str = "rsi14_mr",
    sleeve: str = "us_equity",
) -> dict:
    return {
        "factor_id": factor,
        "sleeve_id": sleeve,
        "symbol": symbol,
        "side": side,
        "quantity": qty,
    }


def test_dropped_name_keeps_old_minutes_and_gets_no_new_ones(tmp_path: Path):
    _equity_names(tmp_path, ["AAA", "BBB"])
    first = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert "BBB" in first["symbols"]
    old = _minute(10, 0, close=10)
    RealtimeCache(tmp_path).append("ibkr_equity", "BBB", "1m", [old], "ibkr")
    (tmp_path / "tapes" / "ibkr_equity" / "BBB_1d.json").unlink()
    second = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert "BBB" not in second["symbols"]
    seen: list[str] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 5, close=12)]

    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc),
        fetch=fetch,
    )
    assert "BBB" not in seen
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "BBB", "1m")
    assert packed is not None
    assert [bar.ts.minute for bar in packed["bars"]] == [0]
    assert packed["bars"][0].close == 10


def test_open_position_is_pulled_until_it_is_flat(tmp_path: Path):
    _equity_names(tmp_path, ["AAA"])
    saved = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert "BBB" not in saved["symbols"]
    RealtimeCache(tmp_path).append("ibkr_equity", "BBB", "1m", [_minute(10, 0, close=10)], "ibkr")
    seen: list[str] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 5, close=12)]

    now = datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc)
    holding = [
        _order("BBB", "buy", 1),
        _order("BBB", "buy", 3, factor="rsi21_mr"),
        _order("CCC", "buy", 1, sleeve="crypto_spot"),
    ]
    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=now,
        orders=holding,
        fetch=fetch,
    )
    assert "BBB" in seen
    assert "CCC" not in seen
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "BBB", "1m")
    assert packed is not None
    assert [bar.ts.minute for bar in packed["bars"]] == [0, 5]
    seen.clear()

    def fetch_later(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 6, close=13)]

    flat = holding + [_order("BBB", "sell", 1)]
    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 12, tzinfo=timezone.utc),
        orders=flat,
        fetch=fetch_later,
    )
    assert "BBB" not in seen
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "BBB", "1m")
    assert packed is not None
    assert [bar.ts.minute for bar in packed["bars"]] == [0, 5]


def test_empty_pick_list_does_not_keep_a_held_name(tmp_path: Path):
    saved = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert saved["symbols"] == []
    seen: list[str] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 5, close=12)]

    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc),
        orders=[_order("BBB", "buy", 1)],
        fetch=fetch,
    )
    assert seen == ["BBB"]
    disk = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert disk is not None
    assert disk["symbols"] == []
    seen.clear()

    def fetch_later(symbol, *, timeframe, since, end):
        seen.append(symbol)
        return [_minute(10, 6, close=13)]

    pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 1, 15, 12, tzinfo=timezone.utc),
        orders=[_order("BBB", "buy", 1), _order("BBB", "sell", 1)],
        fetch=fetch_later,
    )
    assert seen == []
    disk = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert disk is not None
    assert disk["symbols"] == []


def test_ibkr_minute_pull_loops_gap_days_and_skips_cached(tmp_path: Path, monkeypatch):
    _equity_names(tmp_path, ["CLX", "ZZZ"])
    calls: list[dict] = []
    notes: list[str] = []

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    saved = record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    assert saved["symbols"] == ["CLX"]
    seeded = [
        Bar(
            ts=datetime(2026, 11, 20, 15, 0, tzinfo=ZoneInfo("America/New_York")),
            open=10,
            high=11,
            low=9,
            close=10,
            volume=1,
        )
    ]
    RealtimeCache(tmp_path).append("ibkr_equity", "CLX", "1m", seeded, "ibkr")

    def fetch(symbol, *, timeframe, since, end):
        calls.append({"symbol": symbol, "timeframe": timeframe, "since": since, "end": end})
        assert symbol == "CLX"
        assert timeframe == "1m"
        day = end.astimezone(ZoneInfo("America/New_York")).date()
        if day == date(2026, 11, 23):
            raise ConnectionError("down")
        ts = datetime(day.year, day.month, day.day, 10, 0, tzinfo=ZoneInfo("America/New_York"))
        return [_px(ts, close=12)]

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 11, 24, 12, 0, tzinfo=ZoneInfo("America/New_York")),
        since=datetime(2026, 11, 20, 9, 30, tzinfo=ZoneInfo("America/New_York")),
        fetch=fetch,
        on_progress=notes.append,
    )

    ends = [row["end"].astimezone(ZoneInfo("America/New_York")).date() for row in calls]
    assert "ZZZ" not in {row["symbol"] for row in calls}
    assert date(2026, 11, 20) not in ends
    assert ends == [date(2026, 11, 23), date(2026, 11, 24)]
    assert notes == ["CLX 补 11-23", "CLX 补 11-24"]
    assert any(
        row.get("symbol") == "CLX" and row.get("day") == "2026-11-23" and "down" in str(row.get("reason") or "")
        for row in out["failed"]
    )
    assert any(row["symbol"] == "CLX" for row in out["gaps"])
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "CLX", "1m")
    assert packed is not None
    days = {bar.ts.astimezone(ZoneInfo("America/New_York")).date() for bar in packed["bars"]}
    assert date(2026, 11, 20) in days
    assert date(2026, 11, 23) not in days
    assert date(2026, 11, 24) in days


def test_historical_gap_day_since_ignores_newer_cache_tip(tmp_path: Path, monkeypatch):
    """短缓存已有较新日时，补历史缺口日的 since/end 不能用 tip，否则 since>end 裁空。"""

    _equity_names(tmp_path, ["CLX"])
    calls: list[dict] = []

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    tip = Bar(
        ts=datetime(2026, 12, 4, 15, 30, tzinfo=ZoneInfo("America/New_York")),
        open=10,
        high=11,
        low=9,
        close=10,
        volume=1,
    )
    RealtimeCache(tmp_path).append("ibkr_equity", "CLX", "1m", [tip], "ibkr")

    def fetch(symbol, *, timeframe, since, end):
        calls.append({"symbol": symbol, "since": since, "end": end})
        day = end.astimezone(ZoneInfo("America/New_York")).date()
        assert since is not None
        assert since.astimezone(ZoneInfo("America/New_York")).date() <= day
        assert since <= end
        assert since.astimezone(timezone.utc) < tip.ts.astimezone(timezone.utc) or day == date(2026, 12, 4)
        ts = datetime(day.year, day.month, day.day, 10, 0, tzinfo=ZoneInfo("America/New_York"))
        return [_px(ts, close=12)]

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 12, 4, 16, 5, tzinfo=ZoneInfo("America/New_York")),
        since=datetime(2026, 11, 20, 9, 30, tzinfo=ZoneInfo("America/New_York")),
        fetch=fetch,
    )
    ends = [row["end"].astimezone(ZoneInfo("America/New_York")).date() for row in calls]
    assert date(2026, 11, 20) in ends
    assert date(2026, 11, 23) in ends
    hist = [row for row in calls if row["end"].astimezone(ZoneInfo("America/New_York")).date() == date(2026, 11, 20)]
    assert hist
    since20 = hist[0]["since"].astimezone(ZoneInfo("America/New_York"))
    assert since20.date() == date(2026, 11, 20)
    assert since20.hour == 9 and since20.minute == 30
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "CLX", "1m")
    assert packed is not None
    days = {bar.ts.astimezone(ZoneInfo("America/New_York")).date() for bar in packed["bars"]}
    assert date(2026, 11, 20) in days
    assert date(2026, 12, 4) in days
    assert out["ok"] is True


def test_public_fill_reads_signal_ts_only_when_it_was_stored(tmp_path: Path):
    from pulsar.config import Settings
    from pulsar.research.second_sandbox import dump_spec
    from pulsar.runtime import build_runtime

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_remote_tape=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_us_equity",
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        "2026-12-01T00:00:00+00:00",
    )
    common = {
        "market_id": "ibkr_equity",
        "symbol": "SPY",
        "side": "buy",
        "quantity": 1,
        "price": 100.0,
        "fee": 0.0,
        "mode": "sim",
        "factor_id": "rsi14_mr",
        "sleeve_id": "us_equity",
        "asteroid_id": "ast_rsi14_mr_us_equity",
        "tape": "ibkr_stored",
        "sandbox": "second",
    }
    rt.db.add_order(
        {
            **common,
            "id": "with-signal",
            "ts": "2026-12-01T10:31:00+00:00",
            "signal_ts": "2026-12-01T10:30:00+00:00",
        }
    )
    rt.db.add_order({**common, "id": "no-signal", "ts": "2026-12-01T10:32:00+00:00"})
    row = next(
        item
        for item in rt.sandbox_public()["freezes"]
        if item["asteroid_id"] == "ast_rsi14_mr_us_equity"
    )
    by_id = {item["id"]: item for item in row["fills"]}
    assert by_id["with-signal"]["signal_ts"] == "2026-12-01T10:30:00+00:00"
    assert by_id["with-signal"]["ts"] == "2026-12-01T10:31:00+00:00"
    assert "signal_ts" not in by_id["no-signal"]
    assert by_id["no-signal"]["ts"] == "2026-12-01T10:32:00+00:00"


def test_ibkr_minute_end_datetime_includes_us_eastern():
    """分钟要约 endDateTime 必须带 US/Eastern，避免按登录地时区解读。"""

    assert ibkr_minute_end_datetime(date(2026, 11, 24)) == "20261124 16:00:00 US/Eastern"
    et = ZoneInfo("America/New_York")
    stamped = ibkr_minute_end_datetime(datetime(2026, 11, 24, 12, 0, tzinfo=et))
    assert stamped == "20261124 12:00:00 US/Eastern"
    assert stamped.endswith("US/Eastern")


def test_thanksgiving_is_skipped_without_failed(tmp_path, monkeypatch):
    """感恩节等已知休市日跳过要约，不记失败。"""

    assert date(2026, 11, 26) in us_equity_holidays(2026)
    assert is_us_equity_holiday(date(2026, 11, 26))
    _equity_names(tmp_path, ["CLX"])

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    seen: list[date] = []

    def fetch(symbol, *, timeframe, since, end):
        day = end.astimezone(ZoneInfo("America/New_York")).date() if hasattr(end, "astimezone") else end
        seen.append(day)
        raise AssertionError("holiday must not be fetched")

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 11, 26, 12, 0, tzinfo=ZoneInfo("America/New_York")),
        since=datetime(2026, 11, 26, 9, 30, tzinfo=ZoneInfo("America/New_York")),
        fetch=fetch,
    )
    assert seen == []
    assert out["failed"] == []
    assert out["ok"] is True


def test_monday_before_open_stop_skips_today_without_failed(tmp_path, monkeypatch):
    """周一开盘前：截止收到上周五收盘附近，不要约今天，不记 failed。"""

    et = ZoneInfo("America/New_York")
    now = datetime(2026, 12, 7, 8, 0, tzinfo=et)
    assert now.weekday() == 0
    closed = last_closed_session_minute("us_equity", now)
    assert closed.astimezone(et).date() == date(2026, 12, 4)
    assert closed.astimezone(et).hour == 15 and closed.astimezone(et).minute == 59
    assert last_closed_minute(now).astimezone(et).date() == date(2026, 12, 7)

    _equity_names(tmp_path, ["CLX"])

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    seen: list[date] = []

    def fetch(symbol, *, timeframe, since, end):
        day = end.astimezone(et).date()
        seen.append(day)
        raise AssertionError(f"must not fetch unopened day {day}")

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=now,
        since=datetime(2026, 12, 7, 9, 30, tzinfo=et),
        fetch=fetch,
    )
    assert date(2026, 12, 7) not in seen
    assert seen == []
    assert out["failed"] == []
    assert out["ok"] is True


def test_wrong_day_bars_record_failed_not_silent(tmp_path, monkeypatch):
    """要约有返回但裁完不是目标日：记 failed+日，不当假期静默跳过。"""

    _equity_names(tmp_path, ["CLX"])

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "CLX"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    record_minute_screen("rsi14_mr", "us_equity", tmp_path)
    other = datetime(2026, 12, 4, 10, 0, tzinfo=ZoneInfo("America/New_York"))

    def fetch(symbol, *, timeframe, since, end):
        return [_px(other, close=50.0)]

    out = pull_closed_minute_bars(
        "rsi14_mr",
        "us_equity",
        tmp_path,
        now=datetime(2026, 11, 24, 12, 0, tzinfo=ZoneInfo("America/New_York")),
        since=datetime(2026, 11, 24, 9, 30, tzinfo=ZoneInfo("America/New_York")),
        fetch=fetch,
    )
    assert out["failed"]
    assert any(row.get("day") == "2026-11-24" for row in out["failed"])
    assert RealtimeCache(tmp_path).load("ibkr_equity", "CLX", "1m") is None


def test_remote_minute_fetch_pauses_between_real_ibkr_calls(tmp_path, monkeypatch):
    """默认远程路径：复用连接失败时回退单次拉取，按日之间仍短暂停。"""

    from pulsar.markets.minute_screen import _remote_fetch
    from pulsar.sleeves import SLEEVE_BY_ID

    sleeps: list[float] = []
    monkeypatch.setattr("pulsar.markets.minute_screen.time.sleep", sleeps.append)
    calls: list[str] = []

    def fetch_ibkr_bars(symbol, asset, host, port, client_id, timeframe="1h", **kwargs):
        calls.append(symbol)
        return [_px(datetime(2026, 11, 24, 10, 0, tzinfo=ZoneInfo("America/New_York")), close=12)]

    class BoomClient:
        def __init__(self, *args, **kwargs):
            raise ConnectionError("no tws in test")

        def __enter__(self):
            return self

    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", fetch_ibkr_bars)
    monkeypatch.setattr("pulsar.markets.remote.IbkrHistoryClient", BoomClient)
    caller, closer = _remote_fetch(SLEEVE_BY_ID["us_equity"], tmp_path, "127.0.0.1", 7497, 1)
    try:
        et = ZoneInfo("America/New_York")
        caller(
            "CLX",
            timeframe="1m",
            since=datetime(2026, 11, 24, 9, 30, tzinfo=et),
            end=datetime(2026, 11, 24, 16, 0, tzinfo=et),
        )
        caller(
            "CLX",
            timeframe="1m",
            since=datetime(2026, 11, 25, 9, 30, tzinfo=et),
            end=datetime(2026, 11, 25, 16, 0, tzinfo=et),
        )
    finally:
        closer()
    assert calls == ["CLX", "CLX"]
    assert sleeps
    assert all(pause >= 0.4 for pause in sleeps)
