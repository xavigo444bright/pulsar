from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.markets.research_snapshot import ResearchSnapshotStore, freeze_mining_inputs, freeze_research_bars
from pulsar.markets.sandbox import FirstSandboxReadOnly
from pulsar.markets.sleeve_tape_extend import extend_btcusdt_hourly
from pulsar.markets.tape_extend_log import first_extend_previous, record_tape_extend
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar, Order
from pulsar.research.report import ReportStore, ResearcherReadOnly, file_mining_walk_proposal
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.second_sandbox import dump_spec, parse_ts, research_freeze_cutoff, second_sample
from pulsar.runtime import build_runtime


def _hours(start: datetime, n: int, close: float = 90_000.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = start + timedelta(hours=i)
        bars.append(
            Bar(
                ts=ts,
                open=close + i,
                high=close + i + 1,
                low=close + i - 1,
                close=close + i,
                volume=10_000.0,
            )
        )
    return bars


def _daily(start: date, n: int, close: float = 5000.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(
            Bar(ts=ts, open=close, high=close + 1, low=close - 1, close=close + (i % 3), volume=1.0)
        )
    return bars


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _spec() -> FactorSpec:
    return FactorSpec(
        id="rsi14_mr",
        name="RS Index(14)",
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )


def _paper_crypto(rt, monkeypatch, cutoff: str | None = None) -> None:
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    if cutoff is not None:
        rt.db.upsert_sandbox_freeze(
            "ast_rsi14_mr_crypto_spot",
            "rsi14_mr",
            "crypto_spot",
            {"legs": [dump_spec(_spec())]},
            cutoff,
        )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)


def test_research_freeze_cutoff_uses_snapshot_not_wall_clock():
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 8)
    today = datetime.now(timezone.utc).isoformat()
    cutoff = research_freeze_cutoff(
        bars,
        snapshot_as_ofs=[bars[2].ts.isoformat(), today],
    )
    assert parse_ts(cutoff) == bars[2].ts
    assert parse_ts(cutoff).date() != date.today() or bars[2].ts.date() != date.today()
    assert cutoff != today


def test_research_freeze_cutoff_falls_back_to_tape_last():
    bars = _hours(datetime(2026, 1, 2, 9, tzinfo=timezone.utc), 5)
    cutoff = research_freeze_cutoff(bars, snapshot_as_ofs=[bars[-1].ts.isoformat()])
    assert parse_ts(cutoff) == bars[-1].ts
    assert second_sample(bars, cutoff) == []


def test_pulse_dispatch_advances_second_sandbox(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hours(datetime(2026, 1, 2, 9, tzinfo=timezone.utc), 12),
        tape="binance_public",
    )
    _paper_crypto(rt, monkeypatch, datetime(2026, 1, 2, 9, tzinfo=timezone.utc).isoformat())
    out = rt.pulse_dispatch("advance_second_sandbox", {}, "对照推进", None)
    assert out["ok"] is True
    assert out["sandbox"] == "second"
    assert out["venue_touched"] is False
    assert out["hard_stop"] is False
    assert out["fills"]
    followed = rt.follow_second_sandbox(extend=False)
    assert followed["followed"] is True
    assert followed["venue_touched"] is False


def test_estimate_proposal_and_promotion_do_not_fill(tmp_path: Path):
    rt = _runtime(tmp_path)
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    research = rt.pulse_dispatch("start_research", {}, "开始研究", None)
    assert research.get("fills") in ([], None) or research["fills"] == []
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    stage = file_mining_walk_proposal(
        rt.db,
        sleeve_id="us_equity",
        drawdown=0.04,
        verdict="observe",
        hypothesis="宽样本只报备，不成交。",
        report_id=None,
    )
    assert stage["status"] == "proposed"
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    extend = rt.extend_btcusdt_hourly()
    assert extend.get("paper_fills") in ([], None)
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    assert rt.db.get_self_improve_stage(stage["id"])["status"] == "proposed"


def test_freeze_then_new_bars_fill_next_open_with_costs(tmp_path: Path, monkeypatch):
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 10)
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", bars, tape="binance_public")
    freeze_research_bars(
        tmp_path,
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=bars[:4],
        tape="binance_public",
        conclusion_id="research_window",
    )
    rt = _runtime(tmp_path)
    _paper_crypto(rt, monkeypatch)
    venue_orders: list[Order] = []

    def boom(order: Order) -> None:
        venue_orders.append(order)
        raise FirstSandboxReadOnly("第一沙箱只拉行情，成交走第二沙箱")

    for market_id in ("binance_spot", "ibkr_equity", "ibkr_futures"):
        monkeypatch.setattr(rt.markets.get(market_id), "place_order", boom)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    assert freeze is not None
    assert parse_ts(freeze["cutoff_ts"]) == bars[3].ts
    assert parse_ts(freeze["cutoff_ts"]).date() != date.today()
    assert out["fills"]
    fill = out["fills"][0]
    assert fill["sandbox"] == "second"
    assert fill["delay_bars"] == 1
    assert fill["price"] > fill["mid_price"]
    assert venue_orders == []
    assert out["venue_touched"] is False
    row = rt.db.fetchone(
        "SELECT sandbox, venue_touched, delay_bars FROM orders WHERE asteroid_id = ?",
        ("ast_rsi14_mr_crypto_spot",),
    )
    assert row["sandbox"] == "second"
    assert int(row["venue_touched"] or 0) == 0
    assert int(row["delay_bars"] or 0) == 1
    card = out["reports"][0]
    loaded = ReportStore(tmp_path).read(card["report_id"])
    assert loaded["proposal"]["status"] == "proposed"
    assert loaded["proposal"]["requires_human"] is True
    seen = ResearcherReadOnly(ReportStore(tmp_path)).read_at(
        "experiment_complete", card["report_id"]
    )
    assert seen["ok"] is True
    assert seen["writable"] is False
    assert seen["proposal"]["status"] == "proposed"
    review = ReportStore(tmp_path).search(strategy_id="rsi14_mr")
    assert any(row["id"] == card["report_id"] for row in review["rows"])


def test_ungranted_walk_proposal_is_not_filled_or_granted(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hours(datetime(2026, 1, 2, 9, tzinfo=timezone.utc), 8),
        tape="binance_public",
    )
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "candidate", "walk")
    stage = file_mining_walk_proposal(
        rt.db,
        sleeve_id="us_equity",
        drawdown=0.12,
        verdict="observe",
        hypothesis="未准许的走步报备不能拿来成交。",
        report_id=None,
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["fills"] == []
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    assert rt.db.get_self_improve_stage(stage["id"])["status"] == "proposed"
    assert not rt.db.get_self_improve_stage(stage["id"]).get("granted_scopes")
    skipped = out.get("skipped") or []
    assert any(row.get("reason") == "not_paper" for row in skipped)


def test_sleeve_without_new_bars_does_not_invent_fills(tmp_path: Path, monkeypatch):
    bars = _daily(date(2026, 1, 2), 6)
    TapeStore(tmp_path, "ibkr_futures").save("MES", "1d", bars, tape="ibkr")
    freeze_research_bars(
        tmp_path,
        symbol="MES",
        timeframe="1d",
        venue="ibkr_futures",
        bars=bars,
        tape="ibkr",
        conclusion_id="research_window_mes",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_slope", "us_future", "paper", "test")
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    out = rt.advance_second_sandbox(sleeve_ids=("us_future",))
    assert out["fills"] == []
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    skipped = [row for row in (out.get("skipped") or []) if row.get("reason") == "no_new_bars"]
    assert skipped
    assert all(row.get("second_sample_n") == 0 for row in skipped)
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_slope_us_future")
    assert freeze is not None
    assert parse_ts(freeze["cutoff_ts"]) == bars[-1].ts
    assert out["reports"]
    card = out["reports"][0]
    loaded = ReportStore(tmp_path).read(card["report_id"])
    assert loaded["proposal"]["status"] == "proposed"
    public = rt.sandbox_public()
    assert public["first"].startswith("行情通道")
    assert any(row["asteroid_id"] == "ast_rsi14_slope_us_future" for row in public["freezes"])


def test_extend_log_sets_cutoff_before_new_tail(tmp_path: Path):
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 6)
    record_tape_extend(
        tmp_path,
        venue="binance_spot",
        symbol="BTCUSDT",
        timeframe="1h",
        previous_as_of=bars[2].ts,
        new_as_of=bars[-1].ts,
        appended=3,
    )
    cutoff = research_freeze_cutoff(
        bars,
        snapshot_as_ofs=[bars[-1].ts.isoformat()],
        extend_previous_as_of=first_extend_previous(
            tmp_path, venue="binance_spot", symbol="BTCUSDT", timeframe="1h"
        ),
    )
    assert parse_ts(cutoff) == bars[2].ts
    assert [bar.ts for bar in second_sample(bars, cutoff)] == [bars[3].ts, bars[4].ts, bars[5].ts]


def test_research_snapshot_beats_later_extend_logs():
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 10)
    cutoff = research_freeze_cutoff(
        bars,
        snapshot_as_ofs=[bars[2].ts.isoformat()],
        extend_previous_as_of=bars[6].ts.isoformat(),
    )
    assert parse_ts(cutoff) == bars[2].ts


def test_two_extend_logs_keep_the_first_previous(tmp_path: Path):
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 10)
    record_tape_extend(
        tmp_path,
        venue="binance_spot",
        symbol="BTCUSDT",
        timeframe="1h",
        previous_as_of=bars[2].ts,
        new_as_of=bars[5].ts,
        appended=3,
    )
    record_tape_extend(
        tmp_path,
        venue="binance_spot",
        symbol="BTCUSDT",
        timeframe="1h",
        previous_as_of=bars[5].ts,
        new_as_of=bars[-1].ts,
        appended=4,
    )
    prev = first_extend_previous(
        tmp_path, venue="binance_spot", symbol="BTCUSDT", timeframe="1h"
    )
    assert parse_ts(prev) == bars[2].ts
    cutoff = research_freeze_cutoff(bars, snapshot_as_ofs=[], extend_previous_as_of=prev)
    assert parse_ts(cutoff) == bars[2].ts


def test_as_ofs_for_skips_mining_and_extend_snapshots(tmp_path: Path):
    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 6)
    freeze_research_bars(
        tmp_path,
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=bars[:3],
        tape="binance_public",
        conclusion_id="research_window",
    )
    freeze_research_bars(
        tmp_path,
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=bars,
        tape="binance_public",
        conclusion_id="extend_btc_test",
    )
    freeze_mining_inputs(
        tmp_path,
        as_of="2026-01-03",
        primary_snapshot_id="unused",
        tape_digests={},
        factor_ids=["rsi14_mr"],
    )
    store = ResearchSnapshotStore(tmp_path)
    as_ofs = store.as_ofs_for(symbol="BTCUSDT", timeframe="1h", venue="binance_spot")
    assert any(parse_ts(item) == bars[2].ts for item in as_ofs)
    assert all(parse_ts(item) != bars[-1].ts for item in as_ofs)
    spy_as_ofs = store.as_ofs_for(symbol="SPY", timeframe="1d", venue="ibkr_equity")
    assert "2026-01-03" not in spy_as_ofs


def test_hourly_extend_writes_previous_last_bar(tmp_path: Path):
    start = datetime(2026, 11, 2, 9, tzinfo=timezone.utc)
    bars = _hours(start, 8)
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", bars[:5], tape="binance_public")
    extra = bars[5:]
    out = extend_btcusdt_hourly(
        tmp_path,
        ping={"ok": True},
        fetch_bars=lambda *_args, **_kwargs: extra,
        end=bars[-1].ts,
        freeze=False,
    )
    assert out.get("ok") is True
    prev = first_extend_previous(
        tmp_path, venue="binance_spot", symbol="BTCUSDT", timeframe="1h"
    )
    assert parse_ts(prev) == bars[4].ts


def test_advance_uses_local_tape_not_live_or_synthetic(tmp_path: Path, monkeypatch):
    start = datetime(2026, 11, 10, tzinfo=timezone.utc)
    bars = _hours(start, 8)  # last 2026-11-10 16:00
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", bars, tape="binance_public")
    record_tape_extend(
        tmp_path,
        venue="binance_spot",
        symbol="BTCUSDT",
        timeframe="1h",
        previous_as_of=bars[4].ts,
        new_as_of=bars[-1].ts,
        appended=3,
    )
    live = _hours(datetime(2026, 11, 19, tzinfo=timezone.utc), 4)
    rt = _runtime(tmp_path)
    _paper_crypto(rt, monkeypatch)

    def fake_live(symbol, timeframe="1h", limit=500):
        return live

    monkeypatch.setattr(rt.markets.get("binance_spot"), "candles", fake_live)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    assert parse_ts(freeze["cutoff_ts"]) == bars[4].ts
    assert parse_ts(freeze["last_replay_ts"]) == bars[-1].ts
    assert parse_ts(freeze["cutoff_ts"]).date() != date(2026, 11, 19)
    assert parse_ts(freeze["last_replay_ts"]).date() != date(2026, 11, 19)
    assert out["fills"]
    assert out["venue_touched"] is False
    tapes = {str(row.get("tape") or "") for row in out["fills"]}
    assert tapes
    assert "synthetic" not in tapes
    assert tapes <= {"binance_stored", "binance_public"}


def test_first_sandbox_still_refuses_orders(tmp_path: Path):
    rt = _runtime(tmp_path)
    for market_id in ("binance_spot", "ibkr_equity", "ibkr_futures"):
        with pytest.raises(FirstSandboxReadOnly):
            rt.markets.get(market_id).place_order(Order(symbol="BTCUSDT", side="buy", quantity=0.001))
