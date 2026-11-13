from datetime import datetime, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.research.fills import plan_fill, tradable_sign
from pulsar.research.second_sandbox import dump_spec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.runtime import build_runtime


def test_spot_does_not_open_a_short_and_flat_is_a_noop():
    assert tradable_sign(-1, "crypto_spot") == 0
    assert tradable_sign(-1, "us_equity") == 0
    assert tradable_sign(-1, "us_future") == -1
    assert tradable_sign(1, "crypto_spot") == 1
    assert plan_fill(0, 0, 0.01) is None
    assert plan_fill(1, 0.01, 0.01) is None
    assert plan_fill(1, 0, 0.01) == ("buy", 0.01)
    assert plan_fill(0, 0.01, 0.01) == ("sell", 0.01)
    assert plan_fill(-1, 0, 0.01) == ("sell", 0.01)


def test_research_freeze_does_not_fill_the_first_sample(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25, ibkr_enabled=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    first = rt.research(sleeve_ids=("crypto_spot",), factor_ids=("rsi14_mr",))
    fills = first[0]["detail"]["fills"]
    assert all(row.get("sandbox") == "second" for row in fills)
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    if freeze:
        assert freeze["cutoff_ts"]
        assert freeze["last_replay_ts"]


def test_second_sandbox_follows_signal_and_does_not_restack(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25, ibkr_enabled=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.overview()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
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
    first = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")["fills"]
    assert first
    for row in first:
        assert row["side"] == "buy"
        assert row["signal"] == 1
        assert row["sandbox"] == "second"
    second = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")["fills"]
    assert second == []
