from pathlib import Path

import numpy as np

from pulsar.config import Settings
from pulsar.markets.synthetic import bars_to_arrays, generate_bars
from pulsar.research.harness import HarnessSpec
from pulsar.research.picks import screening_specs
from pulsar.research.rsi.family import RACE_FAMILIES, signal_from_spec
from pulsar.research.rsi.miner import candidate_universe
from pulsar.research.user_horses import COMPUTABLE_KINDS
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("pulsar_chat_backend", "rules")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_catalog_registers_published_operators():
    specs = {spec.id: spec for spec in candidate_universe()}
    for horse_id in (
        "macd_12269",
        "bb_20_2",
        "stoch_14_3",
        "cci_20",
        "willr_14",
        "donchian_20",
        "roc_12",
        "ema_12_26",
        "keltner_20_2",
        "mfi_14",
        "adx_14",
        "obv_20",
    ):
        assert horse_id in specs, horse_id
        assert specs[horse_id].family in RACE_FAMILIES
        assert specs[horse_id].kind in COMPUTABLE_KINDS
        assert specs[horse_id].source


def test_default_harness_races_new_families():
    ids = {item.id for item in HarnessSpec(sleeve_id="crypto_spot").universe()}
    assert "rsi14_mr" in ids
    assert "macd_12269" in ids
    assert "bb_20_2" in ids
    assert "adx_14" in ids
    assert "obv_20" in ids
    screen = {spec.id for spec in screening_specs()}
    assert "macd_12269" in screen
    assert "stoch_14_3" in screen
    assert "noise_control" not in screen


def test_published_operators_fire_on_synthetic_tape():
    bars = generate_bars("DOGEUSDT", n=500)
    arrays = bars_to_arrays(bars)
    must_fire = {
        "macd_12269",
        "bb_20_2",
        "stoch_14_3",
        "cci_20",
        "willr_14",
        "donchian_20",
        "roc_12",
        "ema_12_26",
        "keltner_20_2",
        "mfi_14",
        "obv_20",
    }
    for spec in candidate_universe():
        signal = signal_from_spec(spec)(arrays)
        assert len(signal) == len(arrays["close"]), spec.id
        assert np.isfinite(signal).all(), spec.id
        if spec.id in must_fire:
            assert float(np.abs(signal).sum()) > 0, spec.id


def test_propose_macd_kind_is_computable(tmp_path: Path):
    rt = _runtime(tmp_path)
    got = rt.propose_horse(
        "MACD 8/17/9",
        "macd",
        {"fast": 8, "slow": 17, "signal": 9},
        "Gerald Appel 1979",
    )
    assert got["ok"] is True
    assert got["horse"]["kind"] == "macd"
    assert got["horse"]["family"] == "momentum"
    pending = rt.propose_horse("高盛质量", "quality", {}, "Goldman Sachs")
    assert pending["ok"] is True
    assert pending["gap"] is True
    assert pending["horse"]["computable"] is False
