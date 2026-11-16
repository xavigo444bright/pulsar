from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.markets.research_snapshot import SnapshotFrozenError, freeze_mining_inputs
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.history_gate import CHANNEL_FIVE_YEAR, CHANNEL_SHORT_PAPER
from pulsar.research.mining_eval import collect_mining_tape_digests
from pulsar.asteroids import asteroid_id
from pulsar.research.report import ReportStore, ResearcherReadOnly, ResearcherReadOnlyError
from pulsar.research.universe.store import selection_symbols
from pulsar.runtime import build_runtime
from pulsar.sleeves import WATCHLISTS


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


def _seed_tapes(tmp_path: Path) -> list[Bar]:
    store = TapeStore(tmp_path, "ibkr_equity")
    end = date(2026, 11, 13)
    long_bars = _daily(date(2013, 1, 1), (end - date(2013, 1, 1)).days + 1, close=430.0)
    store.save("SPY", "1d", long_bars, tape="ibkr")
    store.save("AAPL", "1d", long_bars, tape="ibkr")
    store.save("ARM", "1d", _daily(date(2023, 9, 14), (end - date(2023, 9, 14)).days + 1, close=50.0), tape="ibkr")
    store.save("CTRA", "1d", long_bars, tape="ibkr")
    store.save("WBD", "1d", long_bars, tape="ibkr")
    return long_bars


def test_frozen_walk_uses_local_daily_not_synthetic(tmp_path: Path, monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("不得连 TWS，也不得用合成 K 线填空")

    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", boom)
    monkeypatch.setattr("pulsar.markets.synthetic.generate_bars", boom)
    empty = _runtime(tmp_path)
    missing = empty.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert missing["ok"] is False
    assert missing["reason"] == "spy_local_daily_missing"
    assert missing["live_pull"] is False
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert out["ok"] is True
    assert out["live_pull"] is False
    assert "synthetic" not in str(out.get("channels") or {})


def test_frozen_walk_as_of_is_last_bar_not_wall_clock(tmp_path: Path):
    bars = _seed_tapes(tmp_path)
    last = bars[-1].ts.date().isoformat()
    assert last != date.today().isoformat()
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert out["as_of"] == last
    assert out["snapshot_id"]
    assert out["mining_snapshot_id"]


def test_frozen_walk_replay_same_snapshot_and_new_input_makes_new_id(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    first = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert first["ok"] is True
    mining_id = first["mining_snapshot_id"]
    path = tmp_path / "research_snapshots" / f"{mining_id}.json"
    before = path.read_bytes()
    replay = rt.run_frozen_local_mining_research(
        factor_ids=("rsi14_mr",),
        mining_snapshot_id=mining_id,
    )
    assert replay["ok"] is True
    assert replay["as_of"] == first["as_of"]
    assert replay["fetched_n"] == first["fetched_n"]
    assert replay["estimated_n"] == first["estimated_n"]
    assert replay["skipped_n"] == first["skipped_n"]
    assert replay["return"] == first["return"]
    assert replay["mining_snapshot_id"] == mining_id
    assert path.read_bytes() == before
    TapeStore(tmp_path, "ibkr_equity").save(
        "AAPL",
        "1d",
        _daily(date(2026, 11, 14), 5, close=99.0),
        tape="ibkr",
    )
    changed = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert changed["ok"] is True
    assert changed["mining_snapshot_id"] != mining_id
    assert path.read_bytes() == before
    drifted = rt.run_frozen_local_mining_research(
        factor_ids=("rsi14_mr",),
        mining_snapshot_id=mining_id,
    )
    assert drifted["ok"] is False
    assert "本机日线已经变了" in drifted["reason"]


def test_frozen_walk_replay_keeps_snapshot_factor_ids(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    first = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    mining_id = first["mining_snapshot_id"]
    replay = rt.run_frozen_local_mining_research(mining_snapshot_id=mining_id)
    assert replay["ok"] is True
    assert replay["factor_ids"] == ["rsi14_mr"]
    assert replay["factor_n"] == 1
    assert replay["mining_snapshot_id"] == mining_id
    same = rt.run_frozen_local_mining_research(
        mining_snapshot_id=mining_id,
        factor_ids=("rsi14_mr",),
    )
    assert same["ok"] is True
    drifted = rt.run_frozen_local_mining_research(
        mining_snapshot_id=mining_id,
        factor_ids=("rsi21_mr",),
    )
    assert drifted["ok"] is False
    assert "马名单" in drifted["reason"]


def test_frozen_walk_does_not_rewrite_existing_mining_snapshot(tmp_path: Path):
    _seed_tapes(tmp_path)
    as_of = "2021-11-01"
    digests = collect_mining_tape_digests(tmp_path, as_of)
    first = freeze_mining_inputs(
        tmp_path,
        as_of=as_of,
        primary_snapshot_id="snap_primary",
        tape_digests=digests,
        factor_ids=["rsi14_mr"],
    )
    path = tmp_path / "research_snapshots" / f"{first['snapshot_id']}.json"
    path.write_bytes(b'{"kind":"mining_input_snapshot","frozen":true}')
    with pytest.raises(SnapshotFrozenError):
        freeze_mining_inputs(
            tmp_path,
            as_of=as_of,
            primary_snapshot_id="snap_primary",
            tape_digests=digests,
            factor_ids=["rsi14_mr"],
        )


def test_frozen_walk_does_not_auto_promote_or_fill(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr", "rsi21_mr"))
    assert out["factor_ids"] == ["rsi14_mr", "rsi21_mr"]
    assert out["factor_n"] == 2
    assert out["promoted"] is False
    assert out["paper_fills"] == []
    assert out["proposal"]["status"] == "proposed"
    assert out["proposal"]["requires_human"] is True
    assert not out["proposal"]["granted_scopes"]
    stage = rt.db.get_self_improve_stage(out["proposal"]["stage_id"])
    assert stage["status"] == "proposed"
    assert not stage.get("granted_scopes")
    rows = rt.db.fetchall("SELECT state FROM promotions")
    assert all(row["state"] != "paper" for row in rows)
    names = rt._backtest_universe("us_equity", ["rsi14_mr"])
    assert len(names) <= 12
    assert set(names) <= set(WATCHLISTS["us_equity"])
    assert selection_symbols("us_equity") == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert int(out["n"] or 0) > 12


def test_frozen_walk_keeps_five_year_and_short_paper_apart(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    channels = out.get("by_channel") or {}
    assert channels[CHANNEL_FIVE_YEAR]["five_year_backtest"] is True
    assert channels[CHANNEL_SHORT_PAPER]["five_year_backtest"] is False
    assert CHANNEL_SHORT_PAPER in (out.get("channels") or {})
    text = str(out.get("text") or "")
    assert "收益" in text and "回撤" in text and "胜率" in text
    assert "通过五年回测" not in text
    five = channels[CHANNEL_FIVE_YEAR]
    assert out["return"] == five.get("mean_total_return")
    assert out["drawdown"] == five.get("mean_drawdown")
    assert out["win_rate"] is None
    assert "胜率未计算" in text
    assert "胜率 0.00%" not in text
    assert "五年通道" in text
    assert "分开签署" in text


def test_frozen_walk_skips_ctra_wbd_without_requalify(tmp_path: Path, monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("不要再资格检查")

    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", boom)
    monkeypatch.setattr("pulsar.markets.ibkr_equity.fetch_ibkr_bars", boom)
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    reasons = out.get("skipped_by_reason") or {}
    assert int(reasons.get("tws_qualify_abandoned") or 0) >= 2
    sidecar = ReportStore(tmp_path).read_mining_detail(out["reports"][0]["report_id"])
    skipped = {row["symbol"]: row for row in (sidecar.get("skipped") or [])}
    assert skipped["CTRA"]["reason"] == "tws_qualify_abandoned"
    assert skipped["WBD"]["reason"] == "tws_qualify_abandoned"
    assert skipped["CTRA"]["kept_in_archive"] is True


def test_frozen_walk_readonly_contract_and_fetched_n(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    out = rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    assert int(out["fetched_n"] or 0) >= 3
    assert int(out["fetched_n"] or 0) == len(collect_mining_tape_digests(tmp_path, out["as_of"]))
    assert int(out["fetched_n"] or 0) != int(out["n"] or 0)
    report_id = out["reports"][0]["report_id"]
    store = ReportStore(tmp_path)
    loaded = store.read(report_id)
    assert "estimated" not in (loaded.get("summary") or {}).get("mining", {})
    assert "skipped" not in (loaded.get("summary") or {}).get("mining", {})
    assert loaded["agent"]["equity_curve"]
    assert "factor_attribution" in loaded["agent"]
    assert "market_state" in loaded["agent"]
    assert "failure_codes" in loaded["agent"]
    reader = ResearcherReadOnly(store)
    done = reader.read_at("experiment_complete", report_id)
    assert done["ok"] is True
    assert done["writable"] is False
    assert "estimated" not in (done.get("mining") or {})
    assert "skipped" not in (done.get("mining") or {})
    assert done["next_hypothesis"]
    assert "人准许" in done["next_hypothesis"]
    briefing = reader.read_at("outer_loop_briefing", report_id)
    assert briefing["ok"] is True
    compact = Path(out["record_path"]).read_text(encoding="utf-8")
    assert "\"estimated\": [" not in compact
    with pytest.raises(ResearcherReadOnlyError):
        reader.grant("sis_x")


def test_default_research_does_not_claim_walk_no_promote(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    rows = rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    report_id = rows[0]["detail"]["reports"][0]["report_id"]
    loaded = ReportStore(tmp_path).read(report_id)
    assert "宽样本赢家不自动晋级" not in str(loaded.get("next_hypothesis") or "")
    assert loaded["summary"]["mining"]["source"] == "mining_universe_as_of"


def test_frozen_walk_does_not_rewrite_asteroid_board(tmp_path: Path):
    _seed_tapes(tmp_path)
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    aid = asteroid_id("rsi14_mr", "us_equity")
    rt.db.set_promotion("rsi14_mr", "us_equity", "rejected", "gates_failed")
    before = rt.db.get_asteroid(aid)
    rt.run_frozen_local_mining_research(factor_ids=("rsi14_mr",))
    after = rt.db.get_asteroid(aid)
    promo = rt.db.fetchone(
        "SELECT state, reason FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
        ("rsi14_mr", "us_equity"),
    )
    assert promo["state"] == "rejected"
    assert promo["reason"] == "gates_failed"
    assert (after or {}).get("evidence") == (before or {}).get("evidence")
