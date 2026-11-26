from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.markets.remote import ibkr_history_roots
from pulsar.markets.research_snapshot import freeze_research_bars
from pulsar.markets.sleeve_tape_extend import (
    extend_btcusdt_hourly,
    extend_mes_daily,
    last_completed_crypto_hour,
)
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import CHANNEL_MES, CHANNEL_SHORT_PAPER, classify_history
from pulsar.runtime import build_runtime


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


def _daily(start: date, n: int, close: float = 5000.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close + (i % 5) * 0.25, volume=1.0))
    return bars


def _hours(start: datetime, n: int, close: float = 90_000.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = start + timedelta(hours=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close + (i % 7) * 10, volume=1.0))
    return bars


def _seed_mes(tmp_path: Path) -> list[Bar]:
    store = TapeStore(tmp_path, "ibkr_futures")
    bars = _daily(date(2023, 1, 1), 1200, close=5100.0)
    store.save("MES", "1d", bars, tape="ibkr")
    store.save("MNQ", "1d", bars, tape="ibkr")
    return bars


def _seed_btc(tmp_path: Path) -> list[Bar]:
    store = TapeStore(tmp_path, "binance_spot")
    start = datetime(2026, 11, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 289, close=90_000.0)
    store.save("BTCUSDT", "1h", bars, tape="binance_public")
    return bars


def test_last_completed_crypto_hour_is_not_current_hour():
    now = datetime(2026, 11, 17, 16, 23, tzinfo=timezone.utc)
    hour = last_completed_crypto_hour(now)
    assert hour == datetime(2026, 11, 17, 15, tzinfo=timezone.utc)
    assert hour < now.replace(minute=0, second=0, microsecond=0) or now.minute > 0


def test_pulse_and_runtime_can_call_mes_and_btc(tmp_path: Path, monkeypatch):
    mes_bars = _seed_mes(tmp_path)
    btc_bars = _seed_btc(tmp_path)
    fetched: list[tuple[str, str]] = []

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_ibkr(symbol, asset, *_args, **kwargs):
        fetched.append((str(symbol).upper(), str(asset)))
        assert str(symbol).upper() == "MES"
        assert str(symbol).upper() != "ES"
        assert kwargs.get("since") == mes_last
        nxt = mes_last + timedelta(days=1)
        return [
            Bar(
                ts=datetime(nxt.year, nxt.month, nxt.day, tzinfo=timezone.utc),
                open=5200,
                high=5200,
                low=5200,
                close=5201,
                volume=1.0,
            )
        ]

    def fake_binance(symbol, *_args, **kwargs):
        fetched.append((str(symbol).upper(), str(kwargs.get("timeframe"))))
        assert str(symbol).upper() == "BTCUSDT"
        assert kwargs.get("timeframe") == "1h"
        last = btc_bars[-1].ts
        return [
            Bar(
                ts=last + timedelta(hours=1),
                open=91_000,
                high=91_000,
                low=91_000,
                close=91_100,
                volume=1.0,
            )
        ]

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_ibkr_bars", fake_ibkr)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_binance_klines", fake_binance)
    mes_last = mes_bars[-1].ts.date()
    rt = _runtime(tmp_path)
    mes = rt.pulse_dispatch(
        "extend_mes_daily",
        {"end": (mes_last + timedelta(days=1)).isoformat(), "freeze": True},
        "续上MES日线",
        None,
    )
    assert mes["ok"] is True
    assert mes["extended_n"] == 1
    assert mes["promoted"] is False
    assert ("MES", "us_future") in fetched
    assert all(item[0] == "MES" or item[0] == "BTCUSDT" for item in fetched)
    assert all(item[0] != "MNQ" for item in fetched)
    loaded_mes = TapeStore(tmp_path, "ibkr_futures").load("MES", "1d")
    assert loaded_mes["n"] == len(mes_bars) + 1
    assert loaded_mes["bars"][0].close == mes_bars[0].close

    btc_end = (btc_bars[-1].ts + timedelta(hours=1)).isoformat()
    btc = rt.pulse_dispatch(
        "extend_btcusdt_hourly",
        {"end": btc_end, "freeze": True},
        "续上比特币小时线",
        None,
    )
    assert btc["ok"] is True
    assert btc["extended_n"] == 1
    assert btc["timeframe"] == "1h"
    assert ("BTCUSDT", "1h") in fetched
    loaded_btc = TapeStore(tmp_path, "binance_spot").load("BTCUSDT", "1h")
    assert loaded_btc["n"] == len(btc_bars) + 1
    assert not (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1d.json").exists()
    assert not (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1m.json").exists()


def test_estimate_proposal_do_not_extend_mes_or_btc(tmp_path: Path, monkeypatch):
    _seed_mes(tmp_path)
    _seed_btc(tmp_path)

    def boom(*_args, **_kwargs):
        raise AssertionError("估计、报备、晋级不得自己触发加载")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_mes_daily", boom)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_btcusdt_hourly", boom)
    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", boom)
    monkeypatch.setattr("pulsar.markets.remote.fetch_binance_klines", boom)
    rt = _runtime(tmp_path)
    for sleeve in ("us_future", "crypto_spot"):
        rows = rt.research(sleeve_ids=(sleeve,), factor_ids=("rsi14_mr",), place_fills=False)
        assert rows[0]["ok"] is True
        reports = (rows[0].get("detail") or {}).get("reports") or []
        assert reports
        assert reports[0]["proposal"]["status"] == "proposed"


def test_mes_append_is_pure_mes_and_mints_new_snapshot(tmp_path: Path, monkeypatch):
    bars = _seed_mes(tmp_path)
    old = freeze_research_bars(
        tmp_path,
        symbol="MES",
        timeframe="1d",
        venue="ibkr_futures",
        bars=bars,
        tape="ibkr_stored",
        conclusion_id="old_mes",
    )
    path = tmp_path / "research_snapshots" / f"{old['snapshot_id']}.json"
    before = path.read_bytes()
    last = bars[-1].ts.date()

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, asset, *_args, **kwargs):
        assert str(symbol).upper() == "MES"
        assert asset == "us_future"
        assert ibkr_history_roots(symbol, asset) == ("MES",)
        assert "ES" not in ibkr_history_roots(symbol, asset)
        return [
            Bar(
                ts=datetime(last.year, last.month, last.day, tzinfo=timezone.utc) + timedelta(days=1),
                open=5200,
                high=5200,
                low=5200,
                close=5202,
                volume=1.0,
            )
        ]

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_mes_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=2,
        end=(last + timedelta(days=1)).isoformat(),
        freeze=True,
    )
    assert out["ok"] is True
    assert path.read_bytes() == before
    assert out["snapshot_id"]
    assert out["snapshot_id"] != old["snapshot_id"]
    assert out["history_channel"] == CHANNEL_MES
    assert out["history_channel"] != CHANNEL_SHORT_PAPER
    mnq = TapeStore(tmp_path, "ibkr_futures").load("MNQ", "1d")
    assert mnq["n"] == len(bars)


def test_mes_failure_records_gap_and_keeps_three_year_channel(tmp_path: Path, monkeypatch):
    bars = _seed_mes(tmp_path)
    last = bars[-1].ts.date()

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def boom(*_args, **_kwargs):
        raise TimeoutError("tws drop")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_ibkr_bars", boom)
    out = extend_mes_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=2,
        end=(last + timedelta(days=1)).isoformat(),
        freeze=False,
    )
    assert out["ok"] is False
    assert out["reason"] == "extend_failed"
    assert out["failed_n"] == 1
    loaded = TapeStore(tmp_path, "ibkr_futures").load("MES", "1d")
    assert loaded["n"] == len(bars)
    hist = classify_history("us_future", "MES", list(loaded["bars"]), tape="ibkr_stored", as_of=last)
    assert hist.channel == CHANNEL_MES
    assert hist.channel != CHANNEL_SHORT_PAPER
    gap = (tmp_path / "universe" / "us_future" / "extend_gaps.jsonl").read_text(encoding="utf-8")
    assert "extend_failed" in gap
    assert "MES" in gap


def test_mes_as_of_is_last_bar_not_load_finish(tmp_path: Path, monkeypatch):
    bars = _seed_mes(tmp_path)
    last = bars[-1].ts.date()
    wall = datetime(2026, 12, 1, 16, 40, tzinfo=timezone.utc)

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(*_args, **_kwargs):
        nxt = last + timedelta(days=1)
        return [
            Bar(
                ts=datetime(nxt.year, nxt.month, nxt.day, tzinfo=timezone.utc),
                open=1,
                high=1,
                low=1,
                close=1,
                volume=1.0,
            )
        ]

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_ibkr_bars", fake_fetch)
    out = extend_mes_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=2,
        end=(last + timedelta(days=1)).isoformat(),
        freeze=False,
        now=wall,
    )
    assert out["as_of"] == (last + timedelta(days=1)).isoformat()
    assert out["as_of"] != wall.date().isoformat()


def test_mes_tws_down_does_not_pretend(tmp_path: Path, monkeypatch):
    bars = _seed_mes(tmp_path)

    def fake_ping(*_args, **_kwargs):
        return {"ok": False, "error": "not connected"}

    def boom(*_args, **_kwargs):
        raise AssertionError("TWS 未开不得假装续上 MES")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_ibkr", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_ibkr_bars", boom)
    last = bars[-1].ts.date()
    out = extend_mes_daily(
        tmp_path,
        host="127.0.0.1",
        port=7497,
        client_id=2,
        end=(last + timedelta(days=1)).isoformat(),
        freeze=True,
    )
    assert out["ok"] is False
    assert out["reason"] == "tws_unavailable"
    assert out["extended_n"] == 0
    assert TapeStore(tmp_path, "ibkr_futures").load("MES", "1d")["n"] == len(bars)


def test_btc_append_hourly_from_binance(tmp_path: Path, monkeypatch):
    bars = _seed_btc(tmp_path)
    last = bars[-1].ts
    old = freeze_research_bars(
        tmp_path,
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=bars,
        tape="binance_stored",
        conclusion_id="old_btc",
    )
    path = tmp_path / "research_snapshots" / f"{old['snapshot_id']}.json"
    before = path.read_bytes()

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(symbol, *_args, **kwargs):
        assert str(symbol).upper() == "BTCUSDT"
        assert kwargs.get("timeframe") == "1h"
        assert kwargs.get("since") == last
        nxt = last + timedelta(hours=1)
        return [Bar(ts=nxt, open=1, high=1, low=1, close=1, volume=1.0)]

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_binance_klines", fake_fetch)
    out = extend_btcusdt_hourly(
        tmp_path,
        end=(last + timedelta(hours=1)).isoformat(),
        freeze=True,
    )
    assert out["ok"] is True
    assert out["timeframe"] == "1h"
    assert path.read_bytes() == before
    assert out["snapshot_id"] != old["snapshot_id"]
    loaded = TapeStore(tmp_path, "binance_spot").load("BTCUSDT", "1h")
    assert loaded["n"] == len(bars) + 1
    assert loaded["bars"][0].ts == bars[0].ts
    assert not (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1d.json").exists()
    assert not (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1m.json").exists()


def test_btc_failure_records_gap(tmp_path: Path, monkeypatch):
    bars = _seed_btc(tmp_path)

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def boom(*_args, **_kwargs):
        raise ValueError("binance klines 451")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_binance_klines", boom)
    out = extend_btcusdt_hourly(
        tmp_path,
        end=(bars[-1].ts + timedelta(hours=1)).isoformat(),
        freeze=False,
    )
    assert out["ok"] is False
    assert TapeStore(tmp_path, "binance_spot").load("BTCUSDT", "1h")["n"] == len(bars)
    gap = (tmp_path / "universe" / "crypto_spot" / "extend_gaps.jsonl").read_text(encoding="utf-8")
    assert "extend_failed" in gap


def test_btc_as_of_is_last_hour_not_wall_clock(tmp_path: Path, monkeypatch):
    bars = _seed_btc(tmp_path)
    last = bars[-1].ts
    wall = datetime(2026, 12, 1, 16, 40, tzinfo=timezone.utc)

    def fake_ping(*_args, **_kwargs):
        return {"ok": True}

    def fake_fetch(*_args, **_kwargs):
        nxt = last + timedelta(hours=1)
        return [Bar(ts=nxt, open=1, high=1, low=1, close=1, volume=1.0)]

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_binance_klines", fake_fetch)
    out = extend_btcusdt_hourly(
        tmp_path,
        end=(last + timedelta(hours=1)).isoformat(),
        freeze=False,
        now=wall,
    )
    assert out["as_of"].startswith((last + timedelta(hours=1)).isoformat()[:16])
    assert "2026-12-01" not in out["as_of"]


def test_btc_channel_down_does_not_pretend(tmp_path: Path, monkeypatch):
    bars = _seed_btc(tmp_path)

    def fake_ping(*_args, **_kwargs):
        return {"ok": False, "error": "451"}

    def boom(*_args, **_kwargs):
        raise AssertionError("通道不可用不得假装续上小时线")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", fake_ping)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.fetch_binance_klines", boom)
    out = extend_btcusdt_hourly(
        tmp_path,
        end=(bars[-1].ts + timedelta(hours=1)).isoformat(),
        freeze=True,
    )
    assert out["ok"] is False
    assert out["reason"] == "binance_unavailable"
    assert out["extended_n"] == 0


def test_rule_chat_mes_and_btc_not_overview(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    monkeypatch.setattr(
        rt,
        "extend_mes_daily",
        lambda **_k: {
            "ok": True,
            "as_of": "2026-11-14",
            "extended_n": 1,
            "extended": [{"symbol": "MES", "appended": 3}],
        },
    )
    monkeypatch.setattr(
        rt,
        "extend_btcusdt_hourly",
        lambda **_k: {
            "ok": True,
            "as_of": "2026-11-14T10:00:00+00:00",
            "extended_n": 1,
            "extended": [{"symbol": "BTCUSDT", "appended": 12}],
        },
    )
    mes_events = list(rt._rule_chat_events("请续上MES日线"))
    mes_done = next(event for event in mes_events if event.get("type") == "done")
    assert mes_done["result"]["tool"] == "extend_mes_daily"
    assert "总览" not in str(mes_done["result"].get("reply") or "")
    assert "续上了：追加 3 根" in str(mes_done["result"].get("reply") or "")
    assert "没有开主网" in str(mes_done["result"].get("reply") or "")
    btc_events = list(rt._rule_chat_events("请续上比特币小时线"))
    btc_done = next(event for event in btc_events if event.get("type") == "done")
    assert btc_done["result"]["tool"] == "extend_btcusdt_hourly"
    assert "续上了：追加 12 根" in str(btc_done["result"].get("reply") or "")
    assert "没有开主网" in str(btc_done["result"].get("reply") or "")
