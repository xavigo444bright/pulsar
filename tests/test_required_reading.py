from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.research.required_reading import (
    LAYER4_MARK,
    LAYER5_MARK,
    RequiredReadingError,
    assert_prompt_read,
    assert_required_reading,
    load_required_reading,
)
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_research_prompt_must_include_layer4_and_layer5(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.add_self_improve_lesson(
        "sis_test",
        "crypto_spot",
        "LESSON:did:memory_failures 下一轮先读失败再开赛",
        {"ok": True},
    )
    rt.db.remember_failure(
        "RSI拐头 / crypto_spot",
        "holdout_did_not_beat_baseline",
        "rsi14_slope",
        "crypto_spot",
    )
    result = rt.research(
        sleeve_ids=("crypto_spot",),
        factor_ids=("rsi14_mr",),
        place_fills=False,
    )
    prompt = result[0]["detail"]["prompt"]
    assert LAYER5_MARK in prompt
    assert LAYER4_MARK in prompt
    assert "LESSON:did:memory_failures" in prompt
    assert_prompt_read(prompt)


def test_missing_layers_raise(tmp_path: Path):
    with pytest.raises(RequiredReadingError):
        assert_required_reading(None)
    with pytest.raises(RequiredReadingError):
        assert_prompt_read("只有目录，没有两层记忆")
    rt = _runtime(tmp_path)
    with pytest.raises(RequiredReadingError, match="第五层教训"):
        rt.validator.run_gauntlet(rt.markets, sleeve_ids=("crypto_spot",))
    with pytest.raises(RequiredReadingError, match="第四层"):
        rt.researcher.prompt_block(rt.get_harness("crypto_spot"), memories=None, lessons=[], require_layers=True)


def test_load_required_reading_counts_empty_tables_as_read(tmp_path: Path):
    rt = _runtime(tmp_path)
    reading = load_required_reading(rt.db, ["crypto_spot"], {"crypto_spot": rt.get_harness("crypto_spot")})
    packed = assert_required_reading(reading)
    assert packed.lessons == []
    assert packed.for_sleeve("crypto_spot") == []
    prompt = rt.researcher.prompt_block(
        rt.get_harness("crypto_spot"),
        packed.for_sleeve("crypto_spot"),
        packed.lessons_for_researcher(),
        require_layers=True,
    )
    assert_prompt_read(prompt)
    assert "仍须过这一层再开跑" in prompt
