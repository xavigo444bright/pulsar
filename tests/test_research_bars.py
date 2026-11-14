from datetime import datetime, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.markets.research_snapshot import (
    SnapshotMismatchError,
    freeze_research_bars,
    load_research_bars,
    load_snapshot_bars,
    pull_and_freeze_bars,
    research_bar_limit,
    snapshot_feed_key,
)
from pulsar.markets.synthetic import generate_bars
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime


class _Market:
    market_id = "binance_spot"
    tape_source = "binance_public"

    def __init__(self, bars: list[Bar]) -> None:
        self._bars = bars
        self.calls: list[tuple[str, str, int]] = []

    def candles(self, symbol: str, timeframe: str = "1h", limit: int = 500) -> list[Bar]:
        self.calls.append((symbol, timeframe, limit))
        return list(self._bars)


def _bar(close: float, hour: int) -> Bar:
    return Bar(
        ts=datetime(2026, 1, 2, hour, tzinfo=timezone.utc),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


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


def test_pull_and_freeze_replays_id_and_ignores_later_pull(tmp_path: Path):
    first = [_bar(10 + i, i) for i in range(8)]
    market = _Market(first)
    packed = pull_and_freeze_bars(
        tmp_path,
        market,
        "BTCUSDT",
        timeframe="1h",
        limit=8,
        conclusion_id="run_test",
    )
    sid = packed["snapshot_id"]
    assert str(sid).startswith("snap_")
    assert [bar.close for bar in packed["bars"]] == [10 + i for i in range(8)]
    assert len(market.calls) == 1
    key = snapshot_feed_key("binance_spot", "BTCUSDT", "1h")
    assert key == "binance_spot:BTCUSDT:1h"

    market._bars = [_bar(1, i) for i in range(8)]
    again = pull_and_freeze_bars(
        tmp_path,
        market,
        "BTCUSDT",
        timeframe="1h",
        snapshot_id=sid,
    )
    assert again["snapshot_id"] == sid
    assert [bar.close for bar in again["bars"]] == [10 + i for i in range(8)]
    assert len(market.calls) == 1
    assert [bar.close for bar in load_snapshot_bars(tmp_path, sid)] == [10 + i for i in range(8)]


def test_research_and_backtest_keep_snapshot_after_candles_change(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    market = rt.markets.get("binance_spot")
    calls = {"n": 0}
    original = market.candles

    def counting(symbol, timeframe="1h", limit=500):
        calls["n"] += 1
        return original(symbol, timeframe=timeframe, limit=limit)

    monkeypatch.setattr(market, "candles", counting)
    first = rt.research(
        sleeve_ids=("crypto_spot",),
        factor_ids=("rsi14_mr",),
        place_fills=False,
    )
    feed = first[0]["detail"]["snapshot_ids"]
    assert feed
    primary = feed[snapshot_feed_key("binance_spot", "BTCUSDT", "1h")]
    frozen = load_snapshot_bars(tmp_path, primary)
    assert frozen
    original_close = frozen[-1].close
    n_first = calls["n"]
    assert n_first >= 1

    rt.ensure_seed_asteroids()
    bt = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")
    snap = bt["backtest"]["metrics"]["snapshot_id"]
    assert str(snap).startswith("snap_")
    first_return = bt["backtest"]["metrics"]["total_return"]

    junk = generate_bars("BTCUSDT", n=400)
    for bar in junk:
        bar.close = 1.0
        bar.open = 1.0
        bar.high = 1.0
        bar.low = 1.0

    def poisoned(symbol, timeframe="1h", limit=500):
        calls["n"] += 1
        return list(junk)

    monkeypatch.setattr(market, "candles", poisoned)
    calls["n"] = 0
    second = rt.research(
        sleeve_ids=("crypto_spot",),
        factor_ids=("rsi14_mr",),
        place_fills=False,
        snapshot_ids=dict(feed),
        snapshot_conclusion_id="run_replay",
    )
    assert calls["n"] == 0
    assert second[0]["detail"]["snapshot_ids"][snapshot_feed_key("binance_spot", "BTCUSDT", "1h")] == primary
    assert load_snapshot_bars(tmp_path, primary)[-1].close == original_close

    replay = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot", snapshot_id=snap)
    assert calls["n"] == 0
    assert replay["backtest"]["metrics"]["snapshot_id"] == snap
    assert replay["backtest"]["metrics"]["total_return"] == first_return


def test_freeze_helper_does_not_read_short_tape_on_replay(tmp_path: Path):
    bars = [_bar(20 + i, i) for i in range(4)]
    packed = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=bars,
        tape="ibkr",
    )
    sid = packed["snapshot_id"]
    poisoned = [_bar(99 + i, i) for i in range(4)]
    replay = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=poisoned,
        tape="ibkr",
        snapshot_id=sid,
    )
    assert [bar.close for bar in replay["bars"]] == [20, 21, 22, 23]


def _poison_bars(symbol: str, timeframe: str, n: int = 400) -> list[Bar]:
    junk = generate_bars(symbol, n=n, timeframe=timeframe)
    for bar in junk:
        bar.close = 1.0
        bar.open = 1.0
        bar.high = 1.0
        bar.low = 1.0
    return junk


def test_research_bar_limit_is_the_shared_full_window():
    assert research_bar_limit("crypto_spot") == 800
    assert research_bar_limit("us_equity") == 2000
    assert research_bar_limit("us_future") == 1200


def test_load_research_bars_uses_daily_for_us_and_hourly_for_crypto(tmp_path: Path):
    spy_market = _Market(generate_bars("SPY", n=80, timeframe="1d"))
    spy_market.market_id = "ibkr_equity"
    spy = load_research_bars(tmp_path, spy_market, "SPY", sleeve_id="us_equity")
    assert spy["timeframe"] == "1d"
    assert spy_market.calls == [("SPY", "1d", 2000)]

    mes_market = _Market(generate_bars("MES", n=80, timeframe="1d"))
    mes_market.market_id = "ibkr_futures"
    mes = load_research_bars(tmp_path, mes_market, "MES", sleeve_id="us_future")
    assert mes["timeframe"] == "1d"
    assert mes_market.calls == [("MES", "1d", 1200)]

    es_market = _Market(generate_bars("ES", n=80, timeframe="1d"))
    es_market.market_id = "ibkr_futures"
    es = load_research_bars(tmp_path, es_market, "ES", sleeve_id="us_future")
    assert es["timeframe"] == "1d"
    assert es_market.calls == [("ES", "1d", 1200)]

    crypto_market = _Market(generate_bars("BTCUSDT", n=80, timeframe="1h"))
    crypto = load_research_bars(tmp_path, crypto_market, "BTCUSDT", sleeve_id="crypto_spot")
    assert crypto["timeframe"] == "1h"
    assert crypto_market.calls == [("BTCUSDT", "1h", 800)]


def test_replay_rejects_symbol_or_timeframe_mismatch(tmp_path: Path):
    daily = generate_bars("SPY", n=40, timeframe="1d")
    packed = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=daily,
        tape="synthetic",
    )
    sid = packed["snapshot_id"]
    with pytest.raises(SnapshotMismatchError, match="品种"):
        freeze_research_bars(
            tmp_path,
            symbol="MES",
            timeframe="1d",
            venue="ibkr_futures",
            bars=[],
            tape="synthetic",
            snapshot_id=sid,
        )
    with pytest.raises(SnapshotMismatchError, match="周期"):
        freeze_research_bars(
            tmp_path,
            symbol="SPY",
            timeframe="1h",
            venue="ibkr_equity",
            bars=[],
            tape="synthetic",
            snapshot_id=sid,
        )

    rt = _runtime(tmp_path)
    equity = rt.markets.get("ibkr_equity")
    matched = load_research_bars(tmp_path, equity, "SPY", sleeve_id="us_equity", snapshot_id=sid)
    assert matched["snapshot_id"] == sid
    assert matched["timeframe"] == "1d"

    hourly = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1h",
        venue="ibkr_equity",
        bars=generate_bars("SPY", n=40, timeframe="1h"),
        tape="synthetic",
    )
    with pytest.raises(SnapshotMismatchError, match="周期"):
        load_research_bars(
            tmp_path,
            equity,
            "SPY",
            sleeve_id="us_equity",
            snapshot_id=hourly["snapshot_id"],
        )
    with pytest.raises(SnapshotMismatchError, match="品种"):
        load_research_bars(
            tmp_path,
            rt.markets.get("ibkr_futures"),
            "MES",
            sleeve_id="us_future",
            snapshot_id=sid,
        )
    rt.ensure_seed_asteroids()
    with pytest.raises(SnapshotMismatchError, match="品种"):
        rt.backtest_asteroid("ast_rsi14_mr_us_future", snapshot_id=sid)


def test_us_equity_season_and_backtest_share_daily_freeze(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    market = rt.markets.get("ibkr_equity")
    calls: list[tuple[str, str, int]] = []
    original = market.candles

    def counting(symbol, timeframe="1h", limit=500):
        calls.append((symbol, timeframe, limit))
        return original(symbol, timeframe=timeframe, limit=limit)

    monkeypatch.setattr(market, "candles", counting)
    season = rt.run_family_season(sleeve_ids=("us_equity",), place_fills=False, max_matches=2)
    feed = season[0]["detail"]["snapshot_ids"]
    spy_key = snapshot_feed_key("ibkr_equity", "SPY", "1d")
    assert spy_key in feed
    assert all(str(key).endswith(":1d") for key in feed)
    assert all(timeframe == "1d" for _, timeframe, _ in calls)
    assert any(symbol == "SPY" and timeframe == "1d" for symbol, timeframe, _ in calls)

    spy_id = feed[spy_key]
    rt.ensure_seed_asteroids()
    first = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert first["backtest"]["metrics"]["snapshot_id"] == spy_id
    assert first["backtest"]["metrics"]["snapshot_ids"][spy_key] == spy_id
    first_return = first["backtest"]["metrics"]["total_return"]

    junk = _poison_bars("SPY", "1d")
    calls.clear()

    def poisoned(symbol, timeframe="1h", limit=500):
        calls.append((symbol, timeframe, limit))
        return list(junk)

    monkeypatch.setattr(market, "candles", poisoned)
    replay = rt.backtest_asteroid("ast_rsi14_mr_us_equity", snapshot_ids=dict(feed))
    assert calls == []
    assert replay["backtest"]["metrics"]["snapshot_id"] == spy_id
    assert replay["backtest"]["metrics"]["total_return"] == first_return

    research_replay = rt.research(
        sleeve_ids=("us_equity",),
        factor_ids=("rsi14_mr",),
        place_fills=False,
        snapshot_ids=dict(feed),
    )
    assert calls == []
    assert research_replay[0]["detail"]["snapshot_ids"][spy_key] == spy_id


def test_us_future_season_and_backtest_share_daily_freeze_with_es(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    added = rt.add_watch("us_future", "ES")
    assert added["ok"] is True
    market = rt.markets.get("ibkr_futures")
    calls: list[tuple[str, str, int]] = []
    original = market.candles

    def counting(symbol, timeframe="1h", limit=500):
        calls.append((symbol, timeframe, limit))
        return original(symbol, timeframe=timeframe, limit=limit)

    monkeypatch.setattr(market, "candles", counting)
    season = rt.run_family_season(sleeve_ids=("us_future",), place_fills=False, max_matches=2)
    feed = season[0]["detail"]["snapshot_ids"]
    mes_key = snapshot_feed_key("ibkr_futures", "MES", "1d")
    es_key = snapshot_feed_key("ibkr_futures", "ES", "1d")
    assert mes_key in feed
    assert es_key in feed
    assert all(str(key).endswith(":1d") for key in feed)
    assert all(timeframe == "1d" for _, timeframe, _ in calls)
    assert any(symbol == "MES" and timeframe == "1d" for symbol, timeframe, _ in calls)
    assert any(symbol == "ES" and timeframe == "1d" for symbol, timeframe, _ in calls)

    mes_id = feed[mes_key]
    es_id = feed[es_key]
    rt.ensure_seed_asteroids()
    first = rt.backtest_asteroid("ast_rsi14_mr_us_future")
    assert first["backtest"]["metrics"]["snapshot_id"] == mes_id
    assert first["backtest"]["metrics"]["snapshot_ids"][mes_key] == mes_id
    assert first["backtest"]["metrics"]["snapshot_ids"][es_key] == es_id
    first_return = first["backtest"]["metrics"]["total_return"]
    es_row = next(row for row in first["backtest"]["metrics"]["universe"] if row.get("symbol") == "ES")
    assert es_row["snapshot_id"] == es_id
    assert es_row.get("timeframe") == "1d"
    es_return = es_row["total_return"]

    junk = _poison_bars("MES", "1d")
    calls.clear()

    def poisoned(symbol, timeframe="1h", limit=500):
        calls.append((symbol, timeframe, limit))
        return list(junk)

    monkeypatch.setattr(market, "candles", poisoned)
    replay = rt.backtest_asteroid("ast_rsi14_mr_us_future", snapshot_ids=dict(feed))
    assert calls == []
    assert replay["backtest"]["metrics"]["snapshot_id"] == mes_id
    assert replay["backtest"]["metrics"]["total_return"] == first_return
    es_again = next(row for row in replay["backtest"]["metrics"]["universe"] if row.get("symbol") == "ES")
    assert es_again["snapshot_id"] == es_id
    assert es_again["total_return"] == es_return
