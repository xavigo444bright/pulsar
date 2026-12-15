from datetime import datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.markets.candles import cached_bars
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.recursive_self_improvement.evolve import diagnose
from pulsar.research.gaps import data_gaps
from pulsar.research.honesty import audit_metrics


def _bar(close: float, i: int = 0) -> Bar:
    return Bar(
        ts=datetime(2026, 10, 22, tzinfo=timezone.utc) + timedelta(hours=i),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


def test_store_roundtrip_and_rejects_synthetic(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    live = [_bar(100 + i, i) for i in range(40)]
    store.save("SPY", "1h", live, "ibkr")
    loaded = store.load("SPY", "1h")
    assert loaded is not None
    assert loaded["tape"] == "ibkr_stored"
    assert loaded["bars"][-1].close == live[-1].close
    store.save("SPY", "1h", generate_bars("SPY", n=40), "synthetic")
    again = store.load("SPY", "1h")
    assert again["bars"][-1].close == live[-1].close


def test_ibkr_reuses_saved_bars_when_tws_down(tmp_path: Path, monkeypatch):
    live = [_bar(757.12, i) for i in range(80)]
    monkeypatch.setattr("pulsar.markets.ibkr_equity.fetch_ibkr_bars", lambda *args, **kwargs: live)
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=True,
    )
    first = MarketRegistry(settings).get("ibkr_equity")
    bars = first.candles("SPY", limit=80)
    assert first.tape_source == "ibkr"
    assert bars[-1].close == 757.12

    def boom(*args, **kwargs):
        raise TimeoutError("no tws")

    monkeypatch.setattr("pulsar.markets.ibkr_equity.fetch_ibkr_bars", boom)
    second = MarketRegistry(settings).get("ibkr_equity")
    stored = second.candles("SPY", limit=80)
    assert second.tape_source == "ibkr_stored"
    assert stored[-1].close == 757.12


def test_offline_candles_use_local_store_without_tws(tmp_path: Path):
    live = [_bar(751.57, i) for i in range(80)]
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", live, "ibkr")
    settings = Settings(
        pulsar_db_path=tmp_path / "t.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=False,
    )
    equity = MarketRegistry(settings).get("ibkr_equity")
    bars = equity.candles("SPY", timeframe="1d", limit=80)
    assert equity.tape_source == "ibkr_stored"
    assert bars[-1].close == 751.57
    assert bars[-1].ts.date().isoformat() == live[-1].ts.date().isoformat()


def test_live_fail_keeps_memory_bars_and_does_not_write_synth():
    live = [_bar(757.12, i) for i in range(20)]
    cache = {"SPY:1h": list(live)}
    called = {"synth": 0}

    def boom(_s, _t, n):
        raise TimeoutError("no tws")

    def synth(_s, _t, n):
        called["synth"] += 1
        return generate_bars("SPY", n=n)

    bars, tape, err = cached_bars(
        cache,
        symbol="SPY",
        timeframe="1h",
        limit=80,
        remote=True,
        remote_name="ibkr",
        current_tape="ibkr",
        load_remote=boom,
        load_synth=synth,
    )
    assert err
    assert tape == "ibkr_stored"
    assert bars[-1].close == 757.12
    assert cache["SPY:1h"][-1].close == 757.12
    assert called["synth"] == 0


def test_stored_tape_is_research_not_synthetic():
    gaps = data_gaps(
        {"crypto_spot": "binance_public", "us_equity": "ibkr_stored", "us_future": "ibkr"},
        sentiment_ready=True,
    )
    notes = [row["note"] for row in gaps]
    assert any("美股" in note and "已存真K线" in note for note in notes)
    assert not any("美股走合成盘口" in note for note in notes)
    honesty = audit_metrics({"tape": "ibkr_stored"}, sleeve_id="us_equity", symbol="SPY")
    assert honesty["stored"] is True
    assert honesty["synthetic"] is False
    assert any("已存真K线" in gap for gap in honesty["gaps"])


def test_offline_us_sleeve_stays_in_focus_on_stored_bars():
    out = diagnose(
        sleeves=("crypto_spot", "us_equity"),
        sleeve_tapes={"crypto_spot": "binance_public", "us_equity": "ibkr_stored"},
        kill=False,
        live_enabled=False,
        lessons=[],
        pulse_memories=[],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={},
        watch_rows=[],
        rejected_factors=[],
    )
    assert "us_equity" in out["focus_sleeves"]
    assert any("已存真K线" in note for note in out["next_human"])
    assert any("已存真K线" in gap for gap in out["gaps"])


def test_short_pull_does_not_replace_longer_archive(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    long = [_bar(100 + i, i) for i in range(40)]
    store.save("SPY", "1d", long, "ibkr")
    short = [_bar(200 + i, 30 + i) for i in range(5)]
    store.save("SPY", "1d", short, "ibkr")
    loaded = store.load("SPY", "1d")
    assert loaded is not None
    assert loaded["n"] == 40
    assert loaded["bars"][0].close == 100
    assert loaded["bars"][-1].close == 139


def test_cached_bars_disallow_synthetic_returns_unavailable(tmp_path: Path):
    synth_calls = {"n": 0}

    def synth(_s, _t, n):
        synth_calls["n"] += 1
        return generate_bars("SPCX", n=n)

    # remote=False 且无本机已存真 K 线：返回 unavailable，绝不调 load_synth
    cache: dict[str, list[Bar]] = {"SPCX:1d": generate_bars("SPCX", n=40, timeframe="1d")}
    bars, tape, err = cached_bars(
        cache,
        symbol="SPCX",
        timeframe="1d",
        limit=40,
        remote=False,
        remote_name="ibkr",
        current_tape="synthetic",
        load_remote=lambda _s, _t, _n: [],
        load_synth=synth,
        load_store=TapeStore(tmp_path, "ibkr_equity").load,
        allow_synthetic=False,
    )
    assert bars == []
    assert tape == "unavailable"
    assert err is None
    assert synth_calls["n"] == 0

    # remote=True 失败且无内存真 K 线、无本机已存真 K 线：返回 unavailable，绝不调 load_synth
    bars, tape, err = cached_bars(
        {},
        symbol="SPCX",
        timeframe="1d",
        limit=40,
        remote=True,
        remote_name="ibkr",
        current_tape="synthetic",
        load_remote=lambda _s, _t, _n: (_ for _ in ()).throw(TimeoutError("tws down")),
        load_synth=synth,
        load_store=TapeStore(tmp_path, "ibkr_equity").load,
        allow_synthetic=False,
    )
    assert bars == []
    assert tape == "unavailable"
    assert err and "tws down" in err
    assert synth_calls["n"] == 0

    # 三条资产线适配器无真 K 线时 allow_synthetic=False 均不调用 book.mark()，也不写脏已有的研究盘状态
    settings = Settings(
        pulsar_db_path=tmp_path / "m.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        ibkr_enabled=False,
    )
    reg = MarketRegistry(settings)
    for market_id, sym, tf, prior_tape in (
        ("ibkr_equity", "SPCX", "1d", "ibkr"),
        ("ibkr_futures", "MES", "1d", "ibkr"),
        ("binance_spot", "BTCUSDT", "1h", "binance_public"),
    ):
        adapter = reg.get(market_id)
        adapter.tape_source = prior_tape
        marked: list[tuple[str, float]] = []
        adapter.book.mark = lambda s, px, m=marked: m.append((s, px))  # type: ignore[method-assign]
        out = adapter.candles(sym, timeframe=tf, limit=40, allow_synthetic=False)
        assert out == []
        assert marked == []
        assert adapter._last_tape == "unavailable"
        assert adapter.tape_source == prior_tape
