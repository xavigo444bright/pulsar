import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.markets.equity_daily_extend import (
    extend_us_equity_daily,
    last_completed_us_equity_session,
)
from pulsar.markets.remote import (
    _parse_nasdaq_daily_table,
    _run_ibkr,
    fetch_public_equity_daily,
    ibkr_equity_qualify_plan,
    ibkr_gap_duration,
    ibkr_primary_exchange,
    nasdaq_public_symbol,
    parse_bar_day,
)
from pulsar.markets.research_snapshot import freeze_research_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import CHANNEL_FIVE_YEAR, CHANNEL_SHORT_PAPER, classify_history
from pulsar.research.mining_eval import research_mining_names
from pulsar.research.universe.store import member_for_symbol
from pulsar.runtime import build_runtime


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close + (i % 5) * 0.01, volume=1.0))
    return bars


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _seed_stale(tmp_path: Path) -> list[Bar]:
    store = TapeStore(tmp_path, "ibkr_equity")
    end = date(2026, 11, 13)
    long_bars = _daily(date(2013, 1, 1), (end - date(2013, 1, 1)).days + 1, close=430.0)
    store.save("SPY", "1d", long_bars, tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    store.save("CTRA", "1d", long_bars, tape="ibkr")
    store.save("WBD", "1d", long_bars, tape="ibkr")
    return long_bars


def _extra_bar(day: date, close: float = 440.0) -> Bar:
    return Bar(
        ts=datetime(day.year, day.month, day.day, tzinfo=timezone.utc),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


def test_last_completed_session_is_not_intraday_now():
    now = datetime(2026, 11, 17, 10, 0, tzinfo=timezone.utc)
    day = last_completed_us_equity_session(now)
    assert day <= date(2026, 11, 16)
    assert day.weekday() < 5


def test_ibkr_gap_duration_stays_short_for_a_few_weeks():
    assert ibkr_gap_duration(date(2026, 11, 1), date(2026, 11, 13)) == "1 M"
    assert ibkr_gap_duration(date(2026, 10, 14), date(2026, 11, 13)) == "3 M"


def test_ibkr_timeout_does_not_wait_for_hung_worker():
    def hang():
        time.sleep(20)

    start = time.monotonic()
    with pytest.raises(TimeoutError):
        _run_ibkr(hang, timeout=0.2)
    assert time.monotonic() - start < 6


def test_parse_bar_day_is_shared():
    assert parse_bar_day(date(2026, 11, 13)) == date(2026, 11, 13)
    assert parse_bar_day(datetime(2026, 11, 13, 16, 0)) == date(2026, 11, 13)
    assert parse_bar_day("2026-11-13") == date(2026, 11, 13)
    assert parse_bar_day("2026-11-13T16:00:00") == date(2026, 11, 13)
    assert parse_bar_day(None) is None
    assert parse_bar_day("") is None


def test_pulse_and_runtime_can_call_extend(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)
    fetched: list[str] = []

    def fake_ping(*_args, **_kwargs):
        return {"ok": True, "host": "127.0.0.1"}

    def fake_fetch(symbol, *_args, **kwargs):
        fetched.append(str(symbol).upper())
        assert kwargs.get("since") == date(2026, 11, 13)
        assert kwargs.get("end") == date(2026, 11, 14)
        return [_extra_bar(date(2026, 11, 14))]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    rt = _runtime(tmp_path)
    out = rt.pulse_dispatch(
        "extend_us_equity_daily",
        {"as_of": "2026-11-13", "end": "2026-11-14", "limit": 8, "freeze": True},
        "续上美股日线",
        None,
    )
    assert out["ok"] is True
    assert out["extended_n"] >= 1
    assert out["promoted"] is False
    assert out["paper_fills"] == []
    assert "SPY" in fetched
    loaded = TapeStore(tmp_path, "ibkr_equity").load("SPY", "1d")
    assert loaded is not None
    assert loaded["n"] == len(long_bars) + 1
    assert loaded["bars"][0].close == long_bars[0].close
    assert loaded["bars"][-1].ts.date().isoformat() == "2026-11-14"


def test_estimate_proposal_and_promotion_do_not_extend(tmp_path: Path, monkeypatch):
    _seed_stale(tmp_path)

    def boom(*_args, **_kwargs):
        raise AssertionError("估计、报备、晋级不得自己触发加载")

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.extend_us_equity_daily", boom)
    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", boom)
    rt = _runtime(tmp_path)
    rows = rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    assert rows[0]["ok"] is True
    reports = (rows[0].get("detail") or {}).get("reports") or []
    assert reports
    assert reports[0]["proposal"]["status"] == "proposed"


def test_append_keeps_old_bars_and_mints_new_snapshot(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)
    old = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=long_bars,
        tape="ibkr_stored",
        conclusion_id="old_walk",
    )
    old_id = old["snapshot_id"]
    path = tmp_path / "research_snapshots" / f"{old_id}.json"
    before = path.read_bytes()

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **_kwargs):
        return [_extra_bar(date(2026, 11, 14), close=441.0)]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=4,
        freeze=True,
    )
    assert out["ok"] is True
    assert path.read_bytes() == before
    assert out["snapshot_id"]
    assert out["snapshot_id"] != old_id
    assert out["mining_snapshot_id"]
    spy = TapeStore(tmp_path, "ibkr_equity").load("SPY", "1d")
    assert spy["n"] == len(long_bars) + 1
    assert spy["bars"][0].ts.date() == long_bars[0].ts.date()


def test_stale_last_bar_is_not_a_delist(tmp_path: Path, monkeypatch):
    _seed_stale(tmp_path)
    before = member_for_symbol("AAPL", as_of="2026-11-13")
    names_before = {row["symbol"] for row in research_mining_names("us_equity", "2026-11-13")}
    assert "AAPL" in names_before
    last_bar = before.get("last_bar_date") if before else None

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **_kwargs):
        return [_extra_bar(date(2026, 11, 14))]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=8,
        freeze=False,
    )
    after = member_for_symbol("AAPL", as_of="2026-11-13")
    names_after = {row["symbol"] for row in research_mining_names("us_equity", "2026-11-13")}
    assert "AAPL" in names_after
    assert (after or {}).get("last_bar_date") == last_bar
    assert (after or {}).get("delisted_at") in (None, "")


def test_abandoned_names_are_not_qualified(tmp_path: Path, monkeypatch):
    _seed_stale(tmp_path)
    fetched: list[str] = []

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **_kwargs):
        name = str(symbol).upper()
        fetched.append(name)
        if name in {"CTRA", "WBD", "SHLD", "SBNY"}:
            raise AssertionError("不要再资格检查已废弃的名字")
        return [_extra_bar(date(2026, 11, 14))]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        freeze=False,
    )
    reasons = out.get("skipped_by_reason") or {}
    assert int(reasons.get("tws_qualify_abandoned") or 0) >= 2
    assert "CTRA" not in fetched
    assert "WBD" not in fetched
    assert "SHLD" not in fetched
    assert "SBNY" not in fetched


def test_short_pull_or_failure_keeps_long_history_out_of_short_paper(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)
    listed = member_for_symbol("SPY", as_of="2026-11-13")
    listed_from = (listed or {}).get("listed_from")

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **_kwargs):
        if str(symbol).upper() == "AAPL":
            raise TimeoutError("tws drop")
        return [_extra_bar(date(2026, 11, 14))]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=8,
        freeze=False,
        fetch_public_bars=None,
    )
    store = TapeStore(tmp_path, "ibkr_equity")
    spy = store.load("SPY", "1d")
    aapl = store.load("AAPL", "1d")
    spy_hist = classify_history(
        "us_equity",
        "SPY",
        list(spy["bars"]),
        tape="ibkr_stored",
        listed_from=listed_from,
        as_of=date(2026, 11, 14),
    )
    aapl_hist = classify_history(
        "us_equity",
        "AAPL",
        list(aapl["bars"]),
        tape="ibkr_stored",
        listed_from=(member_for_symbol("AAPL", as_of="2026-11-13") or {}).get("listed_from"),
        as_of=date(2026, 11, 13),
    )
    assert spy_hist.channel == CHANNEL_FIVE_YEAR
    assert aapl_hist.channel == CHANNEL_FIVE_YEAR
    assert aapl_hist.channel != CHANNEL_SHORT_PAPER
    assert aapl["n"] == len(long_bars)
    assert any(row.get("symbol") == "AAPL" for row in out["failed"])


def test_as_of_is_last_bar_not_load_finish_time(tmp_path: Path, monkeypatch):
    _seed_stale(tmp_path)
    wall = datetime(2026, 11, 17, 16, 40, tzinfo=timezone.utc)

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(*_args, **_kwargs):
        return [_extra_bar(date(2026, 11, 14))]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=4,
        freeze=True,
        now=wall,
    )
    assert out["as_of"] == "2026-11-14"
    assert out["roster_as_of"] == "2026-11-13"
    assert out["as_of"] != wall.date().isoformat()
    assert out["needed_through"] == "2026-11-14"


def test_rule_chat_calls_extend_not_overview(tmp_path: Path, monkeypatch):
    _seed_stale(tmp_path)
    called = {"n": 0}

    def fake_extend(**_kwargs):
        called["n"] += 1
        return {
            "ok": True,
            "as_of": "2026-11-14",
            "extended_n": 2,
            "skipped_n": 10,
            "promoted": False,
        }

    rt = _runtime(tmp_path)
    monkeypatch.setattr(rt, "extend_us_equity_daily", fake_extend)
    events = list(rt._rule_chat_events("请续上美股日线"))
    tools = [event.get("name") for event in events if event.get("type") == "tool"]
    assert "extend_us_equity_daily" in tools
    assert "overview" not in tools
    done = next(event for event in events if event.get("type") == "done")
    result = done.get("result") or {}
    assert result.get("tool") == "extend_us_equity_daily"
    assert "总览" not in str(result.get("reply") or "")
    assert "续上 2 只" in str(result.get("reply") or "")
    assert called["n"] == 1


def test_extend_us_equity_skips_unqualified_not_as_missing(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save(
        "AAPL",
        "1d",
        [
            Bar(
                ts=datetime(2026, 11, 13, tzinfo=timezone.utc),
                open=100.0,
                high=1.0,
                low=3.0,
                close=100.0,
                volume=1.0,
            )
        ],
        tape="ibkr",
    )
    path = tmp_path / "tapes" / "ibkr_equity" / "AAPL_1d.json"
    before = path.read_bytes()

    def _names(*_args, **_kwargs):
        return [{"symbol": "AAPL", "listed_from": "1980-12-12"}]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.research_mining_names", _names)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        ping={"ok": False},
        fetch_public_bars=None,
    )
    assert out["skipped_by_reason"].get("unqualified") == 1
    assert "no_local_tape" not in out["skipped_by_reason"]
    assert out["extended_n"] == 0
    assert path.read_bytes() == before


def test_tws_drop_midway_records_not_reached(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    end = date(2026, 11, 13)
    long_bars = _daily(date(2013, 1, 1), (end - date(2013, 1, 1)).days + 1, close=430.0)
    for name in ("SPY", "AAPL", "MSFT"):
        store.save(name, "1d", long_bars, tape="ibkr")
    fetched: list[str] = []
    pings = {"n": 0}

    def fake_ping(*_args, **_kwargs):
        pings["n"] += 1
        if pings["n"] == 1:
            return {"ok": True}
        return {"ok": False, "error": "not connected"}

    def fake_fetch(symbol, *_args, **_kwargs):
        name = str(symbol).upper()
        fetched.append(name)
        if len(fetched) == 1:
            return [_extra_bar(date(2026, 11, 14))]
        raise ConnectionError("not connected")

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        freeze=False,
        fetch_public_bars=None,
    )
    assert out["ok"] is False
    assert out["reason"] == "tws_interrupted"
    assert out["extended_n"] == 1
    assert out["failed_n"] == 1
    assert len(out.get("not_reached") or []) >= 1
    first = fetched[0]
    failed_name = (out["failed"][0] or {}).get("symbol")
    assert failed_name in fetched
    assert failed_name != first
    for name in out["not_reached"]:
        assert name not in fetched
    extended_tape = TapeStore(tmp_path, "ibkr_equity").load(first, "1d")
    assert extended_tape["n"] == len(long_bars) + 1
    failed_tape = TapeStore(tmp_path, "ibkr_equity").load(str(failed_name), "1d")
    assert failed_tape["n"] == len(long_bars)


def test_tws_down_does_not_pretend_to_extend(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)

    def fake_ping(*_args, **_kwargs):
        return {"ok": False, "error": "not connected"}

    def boom(*_args, **_kwargs):
        raise AssertionError("TWS 未开不得假装续上日线")

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", boom)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        freeze=True,
        now=datetime(2026, 11, 17, 8, tzinfo=timezone.utc),
        fetch_public_bars=None,
    )
    assert out["ok"] is False
    assert out["reason"] == "tws_unavailable"
    assert out["extended_n"] == 0
    assert out["stale_n"] >= 1
    spy = TapeStore(tmp_path, "ibkr_equity").load("SPY", "1d")
    assert spy["n"] == len(long_bars)
    assert out.get("snapshot_id") in (None, "")


def test_ibkr_primary_exchange_maps_nyse_arca():
    assert ibkr_primary_exchange("NYSE Arca") == "ARCA"
    assert ibkr_primary_exchange("NYSE ARCA") == "ARCA"
    assert ibkr_primary_exchange("NASDAQ") == "NASDAQ"
    assert ibkr_primary_exchange("") is None
    plan = ibkr_equity_qualify_plan("SPY", as_of="2026-11-13")
    assert plan[0] == ("SPY", "ARCA")
    assert ("SPY", "NYSE ARCA") not in plan


def test_nasdaq_public_parser_reads_ohlc():
    assert nasdaq_public_symbol("BRK-B") == "BRK.B"
    bars = _parse_nasdaq_daily_table(
        {
            "data": {
                "tradesTable": {
                    "rows": [
                        {
                            "date": "11/16/2026",
                            "close": "$352.78",
                            "volume": "50,292,160",
                            "open": "$357.125",
                            "high": "$357.125",
                            "low": "$351.31",
                        },
                        {
                            "date": "11/13/2026",
                            "close": "356.27",
                            "volume": "40,027,470",
                            "open": "357.96",
                            "high": "360.83",
                            "low": "355.75",
                        },
                    ]
                }
            }
        }
    )
    assert [row.ts.date() for row in bars] == [date(2026, 11, 13), date(2026, 11, 16)]
    assert bars[-1].close == 352.78
    assert bars[-1].volume == 50292160.0
    assert _parse_nasdaq_daily_table({"data": None}) == []


def test_tws_timeout_falls_back_to_public_web(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)
    tws_calls = {"n": 0}

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(*_args, **_kwargs):
        tws_calls["n"] += 1
        raise TimeoutError("ibkr worker timed out")

    def fake_public(symbol, **_kwargs):
        return [_extra_bar(date(2026, 11, 14), close=441.0)]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=4,
        freeze=False,
        pause_s=0,
        fetch_public_bars=fake_public,
    )
    assert out["ok"] is True
    assert out["extended_n"] >= 1
    assert out["web_used_n"] >= 1
    assert out["reason"] != "tws_interrupted"
    assert tws_calls["n"] == 1
    spy = TapeStore(tmp_path, "ibkr_equity").load("SPY", "1d")
    assert spy["n"] == len(long_bars) + 1
    assert spy["bars"][-1].close == 441.0
    assert spy["bars"][0].close == long_bars[0].close


def test_tws_down_uses_public_web(tmp_path: Path, monkeypatch):
    long_bars = _seed_stale(tmp_path)

    def fake_ping(*_args, **_kwargs):
        return {"ok": False, "error": "not connected"}

    def boom(*_args, **_kwargs):
        raise AssertionError("TWS 没开时不要再去拉历史")

    def fake_public(symbol, **_kwargs):
        return [_extra_bar(date(2026, 11, 14), close=442.0)]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", boom)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        limit=4,
        freeze=False,
        pause_s=0,
        fetch_public_bars=fake_public,
    )
    assert out["ok"] is True
    assert out["web_used_n"] >= 1
    spy = TapeStore(tmp_path, "ibkr_equity").load("SPY", "1d")
    assert spy["n"] == len(long_bars) + 1
    assert spy["bars"][-1].close == 442.0


def test_public_web_fills_recent_hole_without_rewriting(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    hole = date(2026, 11, 11)
    last = date(2026, 11, 13)
    bars = [bar for bar in _daily(date(2013, 1, 1), (last - date(2013, 1, 1)).days + 1, close=430.0) if bar.ts.date() != hole]
    store.save("SPY", "1d", bars, tape="ibkr")
    before_close = bars[0].close

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(*_args, **_kwargs):
        return []

    def fake_public(symbol, **_kwargs):
        return [_extra_bar(hole, close=431.0), _extra_bar(date(2026, 11, 14), close=440.0)]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        freeze=False,
        pause_s=0,
        fetch_public_bars=fake_public,
    )
    loaded = store.load("SPY", "1d")
    days = [bar.ts.date() for bar in loaded["bars"]]
    assert hole in days
    assert date(2026, 11, 14) in days
    assert loaded["bars"][0].close == before_close
    assert out["web_used_n"] == 1
    hole_bar = next(bar for bar in loaded["bars"] if bar.ts.date() == hole)
    assert hole_bar.close == 431.0


def test_public_web_tries_former_ticker(monkeypatch):
    calls: list[str] = []

    def fake_json(url, headers=None, timeout=6.0):
        calls.append(str(url))
        if "/FISV/" in str(url) or "quote/FISV/" in str(url):
            return 200, {
                "data": {
                    "tradesTable": {
                        "rows": [
                            {
                                "date": "11/16/2026",
                                "close": "63.32",
                                "volume": "1,000",
                                "open": "63.00",
                                "high": "64.00",
                                "low": "62.00",
                            }
                        ]
                    }
                }
            }
        return 200, {"data": {"tradesTable": {"rows": []}}}

    monkeypatch.setattr("pulsar.markets.remote.remote_get_json", fake_json)
    bars = fetch_public_equity_daily("FI", since=date(2026, 11, 13), end=date(2026, 11, 16))
    assert [row.ts.date() for row in bars] == [date(2026, 11, 16)]
    assert bars[-1].close == 63.32
    assert any("FISV" in url for url in calls)


def test_spy_already_current_still_probes_tws_once(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    last = date(2026, 11, 13)
    needed = date(2026, 11, 14)
    long_bars = _daily(date(2013, 1, 1), (last - date(2013, 1, 1)).days + 1, close=430.0)
    store.save("SPY", "1d", long_bars + [_extra_bar(needed, close=440.0)], tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    tws_calls = {"n": 0, "symbols": []}

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **_kwargs):
        tws_calls["n"] += 1
        tws_calls["symbols"].append(str(symbol).upper())
        raise TimeoutError("ibkr worker timed out")

    def fake_public(symbol, **_kwargs):
        assert str(symbol).upper() == "AAPL"
        return [_extra_bar(needed, close=441.0)]

    monkeypatch.setattr("pulsar.markets.equity_daily_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_us_equity_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=1,
        as_of="2026-11-13",
        end="2026-11-14",
        freeze=False,
        pause_s=0,
        fetch_public_bars=fake_public,
    )
    assert tws_calls["n"] == 1
    assert tws_calls["symbols"] == ["SPY"]
    assert out["web_used_n"] >= 1
    spy = store.load("SPY", "1d")
    aapl = store.load("AAPL", "1d")
    assert spy["bars"][-1].ts.date() == needed
    assert spy["bars"][-1].close == 440.0
    assert aapl["bars"][-1].ts.date() == needed
    assert aapl["bars"][-1].close == 441.0
