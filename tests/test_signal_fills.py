from pathlib import Path

from pulsar.config import Settings
from pulsar.research.fills import plan_fill, tradable_sign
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


def test_research_fill_follows_signal_and_does_not_restack(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    first = rt.research()[0]["detail"]["fills"]
    done = set()
    for row in first:
        assert row["side"] in {"buy", "sell"}
        assert row["signal"] in {-1, 1}
        if row["sleeve_id"] != "us_future":
            assert row["signal"] == 1
            assert row["side"] == "buy"
        if row["signal"] < 0:
            assert row["sleeve_id"] == "us_future"
            assert row["side"] == "sell"
        done.add((row["factor_id"], row["sleeve_id"]))
    second = rt.research()[0]["detail"]["fills"]
    assert not any((row["factor_id"], row["sleeve_id"]) in done for row in second)
