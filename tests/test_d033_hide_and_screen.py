from datetime import datetime, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.research.failures import record_failure
from pulsar.research.rsi.miner import candidate_universe, spec_by_id
from pulsar.research.second_sandbox import dump_spec
from pulsar.runtime import build_runtime
from pulsar.sleeves import screen_for


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_fx_usd_cny=7.25,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_rejected_asteroid_leaves_the_board(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    aid = "ast_rsi14_slope_crypto_spot"
    rt.db.set_promotion("rsi14_slope", "crypto_spot", "rejected", "did_not_beat_incumbent")
    ov = rt.overview()
    assert aid not in {row["id"] for row in ov["asteroids"]}
    assert ov["asteroids_hidden_n"] >= 1
    assert "收起" in ov["asteroids_hidden_note"]
    hidden = next(row for row in rt.list_asteroids(include_hidden=True) if row["id"] == aid)
    assert hidden["hidden"] is True
    assert hidden["state"] == "rejected"


def test_pinned_rejected_asteroid_stays_on_the_board(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    rt.patch_asteroid(aid, {"pinned": True})
    rt.db.set_promotion("rsi14_slope", "crypto_spot", "rejected", "did_not_beat_incumbent")
    ov = rt.overview()
    row = next(item for item in ov["asteroids"] if item["id"] == aid)
    assert row["pinned"] is True
    assert row["hidden"] is False
    assert row["state"] == "rejected"


def test_failure_memory_keeps_kind_params_and_why(tmp_path: Path):
    rt = _runtime(tmp_path)
    spec = spec_by_id("rsi7_mr")
    assert spec is not None
    record_failure(rt.db, spec, "crypto_spot", "turnover_too_high")
    row = rt.db.recent_memories("crypto_spot", 5)[0]
    assert row["kind"] == "rsi_mean_reversion"
    assert row["family"] == "rsi"
    assert "period" in (row["params"] or "")
    assert "相对强弱回归" in (row["why"] or "")
    assert "换手过高" in (row["why"] or "")
    found = rt.search_archive(factor_id="rsi7_mr", sleeve_id="crypto_spot")
    card = found["failures"][0]
    assert card["kind"] == "rsi_mean_reversion"
    assert "同类不要再试" in (card["why"] or "")


def test_season_skips_near_kin_but_not_the_champion(tmp_path: Path):
    rt = _runtime(tmp_path)
    spec = spec_by_id("rsi7_mr")
    assert spec is not None
    record_failure(rt.db, spec, "crypto_spot", "did_not_beat_incumbent")
    rows = rt.run_family_season(sleeve_ids=("crypto_spot",), place_fills=False, max_matches=16)
    matches = rows[0]["detail"]["matches"]
    kin = {row["challenger"] for row in matches if row.get("reason") == "kin_of_failed_horse"}
    assert "rsi2_mr" in kin
    assert "rsi21_mr" in kin
    assert "rsi14_mr" not in kin
    slope = next(row for row in matches if row["challenger"] == "rsi14_slope")
    assert slope["reason"] != "kin_of_failed_horse"


def test_us_screen_is_a_long_stock_list():
    us = screen_for("us_equity")
    assert "SPY" in us
    assert "IWM" in us
    assert "V" in us
    assert "UNH" in us
    assert "NFLX" in us
    assert len(us) >= 24


def test_paper_fill_can_use_a_picked_name(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "passed_sleeve_gates")
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    monkeypatch.setattr(rt, "_paper_symbols", lambda sleeve_id, legs: ["ETHUSDT"])
    ast = next(row for row in rt.db.list_asteroids() if row["id"] == "ast_rsi14_mr_crypto_spot")
    row = rt._fill_one_asteroid(
        ast,
        {spec.id: spec for spec in candidate_universe()},
        {("rsi14_mr", "crypto_spot"): "paper"},
    )
    fills = row.get("fills") or []
    assert fills
    assert all(item["symbol"] == "ETHUSDT" for item in fills)
    assert {item["symbol"] for item in rt.db.fetchall("SELECT symbol FROM orders")} == {"ETHUSDT"}


def test_backtest_universe_is_not_only_the_primary(tmp_path: Path):
    rt = _runtime(tmp_path)
    names = rt._backtest_universe("us_equity", ["rsi14_mr"])
    assert "SPY" in names
    assert any(name != "SPY" for name in names)
    assert len(names) >= 2
    assert len(names) <= 12
