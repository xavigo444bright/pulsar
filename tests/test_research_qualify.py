from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.agents.chat import format_backtest, format_second_sandbox
from pulsar.config import Settings
from pulsar.markets.qualify import qualify_research_bars, read_research_archive
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.research_snapshot import freeze_research_bars, load_research_bars, research_bar_limit
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.mining_eval import collect_mining_tape_digests, estimate_factor_on_mining
from pulsar.research.picking import local_picking_names
from pulsar.runtime import build_runtime


def _bar(ts: datetime, close: float = 100.0, *, high: float | None = None, low: float | None = None) -> Bar:
    return Bar(
        ts=ts,
        open=close,
        high=close + 1 if high is None else high,
        low=close - 1 if low is None else low,
        close=close,
        volume=10.0,
    )


def _daily(start: date, n: int) -> list[Bar]:
    bars = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(_bar(ts, 100.0 + i))
    return bars


def _hours(start: datetime, n: int) -> list[Bar]:
    return [_bar(start + timedelta(hours=i), 90_000.0 + i) for i in range(n)]


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_structural_defects_fail_and_do_not_drop_bars():
    ts = datetime(2026, 11, 20, tzinfo=timezone.utc)
    duplicate = qualify_research_bars([_bar(ts), _bar(ts, 101.0)], timeframe="1d")
    inverted = qualify_research_bars([_bar(ts, high=1.0, low=2.0)], timeframe="1d")
    cheap = qualify_research_bars([_bar(ts, close=0.0, high=1.0, low=0.5)], timeframe="1d")
    naive = qualify_research_bars([_bar(datetime(2026, 11, 20))], timeframe="1d")
    backwards = qualify_research_bars([_bar(ts), _bar(ts - timedelta(days=1))], timeframe="1d")
    assert duplicate["ok"] is False
    assert inverted["ok"] is False
    assert cheap["ok"] is False
    assert naive["ok"] is False
    assert backwards["ok"] is False
    codes = {
        item["code"]
        for item in (
            duplicate["reasons"]
            + inverted["reasons"]
            + cheap["reasons"]
            + naive["reasons"]
            + backwards["reasons"]
        )
    }
    assert {"duplicate_ts", "out_of_order", "inverted_ohlc", "non_positive", "missing_timezone"} <= codes


def test_daily_weekend_passes_and_a_long_hole_fails():
    friday = datetime(2026, 11, 13, tzinfo=timezone.utc)
    monday = datetime(2026, 11, 16, tzinfo=timezone.utc)
    assert qualify_research_bars([_bar(friday), _bar(monday)], timeframe="1d")["ok"] is True
    later = friday + timedelta(days=10)
    hole = qualify_research_bars([_bar(friday), _bar(later)], timeframe="1d")
    assert hole["ok"] is False
    assert any(item["code"] == "missing_session" for item in hole["reasons"])


def test_hourly_gap_fails_and_consecutive_hours_pass():
    start = datetime(2026, 11, 20, 10, tzinfo=timezone.utc)
    assert qualify_research_bars(_hours(start, 4), timeframe="1h")["ok"] is True
    skipped = [_bar(start), _bar(start + timedelta(hours=2))]
    verdict = qualify_research_bars(skipped, timeframe="1h")
    assert verdict["ok"] is False
    assert any(item["code"] == "missing_session" for item in verdict["reasons"])


def test_unqualified_archive_is_not_served_or_rewritten(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("SPY", "1d", [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc), high=1.0, low=3.0)], tape="ibkr")
    path = tmp_path / "tapes" / "ibkr_equity" / "SPY_1d.json"
    before = path.read_bytes()
    rt = _runtime(tmp_path)
    packed = load_research_bars(tmp_path, rt.markets.get("ibkr_equity"), "SPY", sleeve_id="us_equity")
    assert packed["qualified"] is False
    assert packed["bars"] == []
    assert packed["wrote_tape"] is False
    assert path.read_bytes() == before
    assert list((tmp_path / "research_snapshots").glob("**/*")) == []
    backtest = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert backtest["ok"] is False
    assert backtest["reason"] == "unqualified"
    assert backtest["placed_fills"] is False


def test_snapshot_replay_is_not_requalified(tmp_path: Path):
    bad = [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc), high=1.0, low=4.0)]
    frozen = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=bad,
        tape="ibkr",
    )
    frozen_path = tmp_path / "research_snapshots" / f"{frozen['snapshot_id']}.json"
    before = frozen_path.read_bytes()
    rt = _runtime(tmp_path)
    packed = load_research_bars(
        tmp_path,
        rt.markets.get("ibkr_equity"),
        "SPY",
        sleeve_id="us_equity",
        snapshot_id=frozen["snapshot_id"],
    )
    assert packed.get("qualified") is not False
    assert len(packed["bars"]) == 1
    assert packed["bars"][0].high < packed["bars"][0].low
    assert frozen_path.read_bytes() == before


def test_picking_omits_unqualified_name(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("IWM", "1d", _daily(date(2018, 1, 1), 30), tape="ibkr")
    store.save(
        "SPY",
        "1d",
        [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc), high=1.0, low=2.0)],
        tape="ibkr",
    )
    names = local_picking_names("us_equity", tmp_path, primary="SPY")
    assert "IWM" in names
    assert "SPY" not in names


def test_second_sandbox_does_not_trade_unqualified_archive(tmp_path: Path):
    start = datetime(2026, 11, 20, 10, tzinfo=timezone.utc)
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        [_bar(start, 90_000.0), _bar(start + timedelta(hours=3), 90_100.0)],
        tape="binance_public",
    )
    RealtimeCache(tmp_path).append(
        "binance_spot",
        "BTCUSDT",
        "1h",
        [_bar(start + timedelta(hours=1), 12_345.0)],
        "binance_public",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["fills"] == []
    assert out["skipped"][0]["reason"] == "unqualified"
    assert out["reports"] == []
    assert rt.db.fetchall("SELECT id FROM orders") == []
    assert rt.db.fetchall("SELECT id FROM self_improve_stages") == []
    archive = read_research_archive(tmp_path, "binance_spot", "BTCUSDT", "1h")
    assert archive["state"] == "unqualified"
    assert RealtimeCache(tmp_path).load("binance_spot", "BTCUSDT", "1h") is not None
    text = format_second_sandbox(out)
    assert "研究档案不合格，没有拿去对照：BTCUSDT。没有改这份已存的K线，也没有补造K线。" in text


def test_qualified_archive_keeps_the_tail_limit(tmp_path: Path):
    limit = research_bar_limit("us_equity")
    bars = _daily(date(2016, 1, 1), limit + 5)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", bars, tape="ibkr")
    path = tmp_path / "tapes" / "ibkr_equity" / "SPY_1d.json"
    before = path.read_bytes()

    class _Market:
        market_id = "ibkr_equity"
        calls: list[tuple[str, str, int]] = []

        def candles(self, symbol: str, timeframe: str = "1h", limit: int = 500) -> list[Bar]:
            self.calls.append((symbol, timeframe, limit))
            return []

    market = _Market()
    packed = load_research_bars(tmp_path, market, "SPY", sleeve_id="us_equity")
    assert market.calls == []
    assert packed.get("qualified") is not False
    assert len(packed["bars"]) == limit
    assert packed["bars"][0].ts == bars[5].ts
    assert packed["bars"][-1].ts == bars[-1].ts
    assert path.read_bytes() == before


def test_user_copy_says_the_archive_was_left_alone():
    backtest = format_backtest(
        {
            "ok": False,
            "reason": "unqualified",
            "reasons": [{"code": "missing_session", "note": "缺了行情", "count": 1}],
        }
    )
    sandbox = format_second_sandbox(
        {
            "fills": [],
            "skipped": [{"reason": "unqualified", "sleeve_id": "crypto_spot", "symbol": "BTCUSDT"}],
        }
    )
    assert backtest == "回测没有跑成：缺了行情。没有改这份已存的K线，也没有补造K线。"
    assert "研究档案不合格，没有拿去对照：BTCUSDT。没有改这份已存的K线，也没有补造K线。" in sandbox
    assert "原始磁带" not in backtest
    assert "原始磁带" not in sandbox


def test_bad_archive_is_not_a_missing_local_daily(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save(
        "AAPL",
        "1d",
        [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc), high=1.0, low=2.0)],
        tape="ibkr",
    )
    path = tmp_path / "tapes" / "ibkr_equity" / "AAPL_1d.json"
    before = path.read_bytes()

    def _names(*_args, **_kwargs):
        return [{"symbol": "AAPL", "listed_from": "1980-12-12"}]

    def _no_estimate(*_args, **_kwargs):
        raise AssertionError("不合格的 K 线不能拿去估计")

    monkeypatch.setattr("pulsar.research.mining_eval.research_mining_names", _names)
    monkeypatch.setattr("pulsar.research.mining_eval.evaluate_planet", _no_estimate)
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-11-20",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=True,
    )
    skipped = {row["symbol"]: row for row in out["skipped"]}
    assert skipped["AAPL"]["reason"] == "高低价写反"
    assert skipped["AAPL"]["kept_in_archive"] is True
    assert "AAPL" not in out["fetched"]
    assert out["estimated"] == []
    assert "no_local_tape" not in out["channels"]
    assert "local_tape_missing" not in out["skipped_by_reason"]
    assert out["channels"]["高低价写反"] == 1
    assert path.read_bytes() == before


def test_bad_archive_stays_out_of_mining_tape_digests(tmp_path: Path, monkeypatch):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save(
        "AAPL",
        "1d",
        [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc), high=1.0, low=2.0)],
        tape="ibkr",
    )
    store.save("IWM", "1d", [_bar(datetime(2026, 11, 20, tzinfo=timezone.utc))], tape="ibkr")
    path = tmp_path / "tapes" / "ibkr_equity" / "AAPL_1d.json"
    before = path.read_bytes()

    def _names(*_args, **_kwargs):
        return [
            {"symbol": "AAPL", "listed_from": "1980-12-12"},
            {"symbol": "IWM", "listed_from": "2000-05-22"},
        ]

    monkeypatch.setattr("pulsar.research.mining_eval.research_mining_names", _names)
    digests = collect_mining_tape_digests(tmp_path, "2026-11-20")
    out = estimate_factor_on_mining(
        ["rsi14_mr"],
        sleeve_id="us_equity",
        as_of="2026-11-20",
        data_dir=tmp_path,
        fee_bps=1.0,
        evaluate=False,
    )
    assert "AAPL" not in digests
    assert "IWM" in digests
    assert "AAPL" not in out["fetched"]
    assert out["fetched_n"] == len(digests)
    assert path.read_bytes() == before
