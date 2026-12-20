from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.agents.coaching import extract_lessons, is_kernel_slogan
from pulsar.agents.pulse import PulseAgent
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.research.rsi.miner import candidate_universe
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


def test_kernel_slogan_is_not_a_user_lesson():
    blob = "不扩 RSI 族以外的因子。瓶颈：工作台。禁止：不打开主网。"
    assert is_kernel_slogan(blob)
    assert extract_lessons(blob) == []
    assert extract_lessons("对了", blob) == []


def test_why_only_rsi_lists_catalog_not_season(tmp_path: Path):
    rt = _runtime(tmp_path)
    chat = rt.handle_chat("为什么只能挖掘rsi因子")
    assert chat["tool"] == "list_catalog"
    assert "不是只能挖相对强弱" in chat["reply"]
    assert "tsmom_480" in chat["reply"]
    assert "sma_20_50" in chat["reply"]
    assert "macd_12269" in chat["reply"]
    assert "bb_20_2" in chat["reply"]
    assert chat["data"]["ok"] is True
    assert any(row.get("id") == "tsmom_480" for row in chat["data"]["horses"])


def test_new_factor_keyword_does_not_start_season(tmp_path: Path):
    rt = _runtime(tmp_path)
    chat = rt.handle_chat("我想挖掘新因子")
    assert chat["tool"] == "list_catalog"
    season = rt.handle_chat("现在应该有优胜劣汰，不断生成新因子")
    assert season["tool"] == "run_family_season"


def test_propose_unknown_kind_stays_gap(tmp_path: Path):
    rt = _runtime(tmp_path)
    got = rt.propose_horse("高盛价值", "value", {}, "Goldman Sachs")
    assert got["ok"] is True
    assert got["gap"] is True
    assert got["horse"]["computable"] is False
    assert got["need_grant"] is True
    horse_id = got["horse"]["id"]
    granted = rt.grant_horse(horse_id)
    assert granted["ok"] is True
    assert granted["need_impl"] is True
    assert granted["horse"]["status"] == "granted_pending"
    rt.bind_catalog()
    assert horse_id not in {spec.id for spec in candidate_universe()}


def test_grant_published_horse_enters_catalog(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_horse(
        "SMA 10/30",
        "ma_cross",
        {"fast": 10, "slow": 30},
        "Brock, Lakonishok, LeBaron 1992",
    )
    assert proposed["ok"] is True
    assert proposed["need_grant"] is True
    horse_id = proposed["horse"]["id"]
    denied = rt.pulse_dispatch("grant_horse", {"horse_id": horse_id}, "把这匹马加上", None)
    assert denied["ok"] is False
    granted = rt.pulse_dispatch("grant_horse", {"horse_id": horse_id}, "准许这匹马", None)
    assert granted["ok"] is True
    rt.bind_catalog()
    assert any(spec.id == horse_id for spec in candidate_universe())


def test_pulse_prompt_does_not_lock_rsi_only(tmp_path: Path):
    rt = _runtime(tmp_path)
    agent = PulseAgent(rt, LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"))
    prompt = agent._system(None, [], None, [])
    assert "不许发明 RSI 族以外的因子" not in prompt
    assert "不要回答「只能挖 RSI」" in prompt
    assert "有经验的量化研究员" in prompt
    assert "MACD" in prompt
    assert "布林" in prompt
    assert "list_catalog" in prompt
    assert "propose_horse" in prompt
    assert "发明目录外公式" in prompt


def test_overview_exposes_context_meter(tmp_path: Path):
    rt = _runtime(tmp_path)
    ov = rt.overview()
    ctx = ov.get("context") or {}
    assert ctx.get("pressure") == "ok"
    assert ctx.get("pressure_zh") == "宽裕"
    assert int(ctx.get("budget") or 0) > 0
    chat = rt.handle_chat("总览")
    assert chat.get("context", {}).get("budget")


def test_kernel_briefing_is_retired_on_boot(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.add_coaching("preference", "不扩 RSI 族以外的因子", status="pinned")
    rt.db.add_coaching("constraint", "回测必须计入佣金，不要混 RKLB。", status="pinned")
    rt.retire_kernel_coaching()
    pinned = [str(row.get("body") or "") for row in rt.db.list_coaching(status="pinned")]
    assert not any("不扩 RSI" in body for body in pinned)
    assert any("佣金" in body for body in pinned)


def test_home_uses_silent_context_and_conditional_notice(tmp_path: Path):
    rt = _runtime(tmp_path)
    home = TestClient(create_app(rt)).get("/")
    assert 'id="pulse-context"' not in home.text
    assert 'role="meter"' not in home.text
    assert 'id="pulse-model"' in home.text
    assert "上下文容量" in home.text
    assert "pulse-context-notice" in home.text
    assert 'role="status"' in home.text
