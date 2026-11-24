"""假设组建上限与脉冲确认小行星：本轮契约。"""

from pathlib import Path

import pytest

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.assembly import DEFAULT_LIMITS, reply_confirm_ok, reply_limits_overview
from pulsar.agents.pulse import PulseAgent, TOOLS
from pulsar.agents.workers import WORKER_DENY
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.mcp_server import FORBIDDEN, mcp_call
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


def _mix(rt, sleeve: str, a: str, b: str, name: str | None = None):
    return rt.compose_asteroid(sleeve, [a, b], name=name)


def test_default_caps_and_overview_field(tmp_path: Path):
    rt = _runtime(tmp_path)
    status = rt.assembly_limits_status()
    assert status["ok"] is True
    for key, cap in DEFAULT_LIMITS.items():
        assert status["limits"][key]["cap"] == cap
        assert status["limits"][key]["label_zh"]
    assert "因子公式" in status["reply"]
    ov = rt.overview()
    assert ov["assembly_limits"]["backtests_per_round"]["cap"] == 4
    assert reply_limits_overview(DEFAULT_LIMITS) == status["reply"]


def test_new_asteroid_needs_confirm_before_backtest(tmp_path: Path):
    rt = _runtime(tmp_path)
    made = _mix(rt, "crypto_spot", "rsi2_mr", "rsi14_slope", name="待确认组合甲")
    assert made["ok"] is True
    aid = made["asteroid"]["id"]
    assert made["asteroid"]["confirmed"] is False
    pending = rt.list_pending_asteroids()
    assert pending["pending_n"] >= 1
    assert any(row["id"] == aid for row in pending["pending"])
    blocked = rt.backtest_asteroid(aid)
    assert blocked["ok"] is False
    assert blocked["reason"] == "asteroid_unconfirmed"
    assert "还没确认，不能进回测" in blocked["reply"]
    research = rt.research(asteroid_id=aid, place_fills=False)
    assert research[0]["ok"] is False
    assert research[0]["detail"]["reason"] == "asteroid_unconfirmed"
    confirmed = rt.confirm_asteroids([aid])
    assert confirmed["ok"] is True
    assert confirmed["pending_n"] == 0 or all(row["id"] != aid for row in rt.list_pending_asteroids()["pending"])
    assert "已确认" in confirmed["reply"]
    assert made["asteroid"]["name"] in confirmed["reply"] or "待确认组合甲" in confirmed["reply"]
    # 确认后种子回测名额仍可占用；这里只断言闸门已开（不再是未确认）。
    again = rt.backtest_asteroid(aid)
    assert again.get("reason") != "asteroid_unconfirmed"


def test_confirm_reply_templates(tmp_path: Path):
    rt = _runtime(tmp_path)
    one = _mix(rt, "crypto_spot", "rsi7_mr", "rsi21_mr", name="单张确认")
    two = _mix(rt, "crypto_spot", "rsi2_mr", "rsi7_mr", name="两张确认甲")
    three = _mix(rt, "us_equity", "rsi2_mr", "rsi14_slope", name="两张确认乙")
    miss = rt.confirm_asteroids(["没有这颗"])
    assert miss["ok"] is False
    assert "没对上" in miss["reply"]
    single = rt.confirm_asteroids([one["asteroid"]["id"]])
    assert "已确认「单张确认」" in single["reply"]
    multi = rt.confirm_asteroids([two["asteroid"]["id"], three["asteroid"]["id"]])
    assert "已确认：两张确认甲、两张确认乙" in multi["reply"] or "可以进回测" in multi["reply"]
    assert "本轮回测名额还剩" in multi["reply"]
    expected = reply_confirm_ok(
        ["两张确认甲", "两张确认乙"],
        backtest_slots_left=multi["backtest_slots_left"],
        pending_n=multi["pending_n"],
    )
    assert multi["reply"] == expected


def test_unconfirmed_and_new_asteroid_caps(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.begin_assembly_round("cap_new")
    rt._assembly_caps["unconfirmed_pending_max"] = 2
    rt._assembly_caps["new_asteroids_per_sleeve_round"] = 2
    a = _mix(rt, "crypto_spot", "rsi2_mr", "rsi14_slope", name="挂起一")
    b = _mix(rt, "crypto_spot", "rsi7_mr", "rsi21_mr", name="挂起二")
    assert a["ok"] and b["ok"]
    blocked_pending = _mix(rt, "crypto_spot", "rsi2_mr", "rsi7_mr", name="挂起三")
    assert blocked_pending["ok"] is False
    assert blocked_pending["reason"] == "assembly_cap_unconfirmed"
    assert "未确认已挂" in blocked_pending["reply"]
    rt.confirm_asteroids([a["asteroid"]["id"], b["asteroid"]["id"]])
    # 未确认腾出后，本轮新组仍满 2
    blocked_new = _mix(rt, "crypto_spot", "rsi2_mr", "rsi21_mr", name="新组三")
    assert blocked_new["ok"] is False
    assert blocked_new["reason"] == "assembly_cap_new_asteroids"
    assert "已新组" in blocked_new["reply"]


def test_backtest_round_cap(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.begin_assembly_round("cap_bt")
    rt._assembly_caps["backtests_per_round"] = 1
    seeds = [row for row in rt.list_asteroids() if row.get("confirmed") and not row.get("mix")]
    assert len(seeds) >= 2
    first = rt.backtest_asteroid(seeds[0]["id"])
    # 合成盘也可能因缺 K 线失败；只要不是未确认，就计入或继续用手动计数验证闸门。
    if first.get("ok"):
        assert first.get("backtest_slots_left") == 0
    else:
        rt._assembly_backtests = 1
    second = rt.backtest_asteroid(seeds[1]["id"])
    assert second["ok"] is False
    assert second["reason"] == "assembly_cap_backtests"
    assert "本轮回测名额已满" in second["reply"] or "本轮已回测" in second["reply"]


def test_formula_proposal_and_granted_caps(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt._assembly_caps["formula_proposals_open"] = 2
    rt._assembly_caps["formulas_per_factor"] = 2
    p1 = rt.propose_horse("SMA 5/20 A", "ma_cross", {"fast": 5, "slow": 20}, "Test Source A")
    p2 = rt.propose_horse("SMA 6/21 B", "ma_cross", {"fast": 6, "slow": 21}, "Test Source B")
    assert p1["ok"] and p2["ok"] and not p1.get("already") and not p2.get("already")
    blocked = rt.propose_horse("SMA 7/22 C", "ma_cross", {"fast": 7, "slow": 22}, "Test Source C")
    assert blocked["ok"] is False
    assert blocked["reason"] == "assembly_cap_formula_proposals"
    assert "待准许的新公式" in blocked["reply"]
    g1 = rt.pulse_dispatch("grant_horse", {"horse_id": p1["horse"]["id"]}, "准许这匹马", None)
    g2 = rt.pulse_dispatch("grant_horse", {"horse_id": p2["horse"]["id"]}, "准许这匹马", None)
    assert g1["ok"] and g2["ok"]
    # 准许后 open 降下来；同 kind 已准许满 2，再报备同 kind 应撞公式上限
    p3 = rt.propose_horse("SMA 8/23 D", "ma_cross", {"fast": 8, "slow": 23}, "Test Source D")
    assert p3["ok"] is False
    assert p3["reason"] == "assembly_cap_formulas"
    assert "已准许公式" in p3["reply"]


def test_raise_limit_needs_grant(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_assembly_limit("backtests_per_round", 8, reason="多回测几张")
    assert proposed["ok"] is True
    assert proposed["need_grant"] is True
    assert proposed["from"] == 4
    assert proposed["to"] == 8
    assert "说「准许」后生效" in proposed["reply"]
    assert "递归自我改进" in proposed["reply"]
    assert rt.assembly_caps()["backtests_per_round"] == 4
    denied = rt.pulse_dispatch(
        "grant_assembly_limit",
        {"limit_id": proposed["limit_id"]},
        "先看看再说",
        None,
    )
    assert denied["ok"] is False
    assert denied["reason"] == "grant_requires_explicit_user_request"
    assert rt.assembly_caps()["backtests_per_round"] == 4
    granted = rt.pulse_dispatch(
        "grant_assembly_limit",
        {"limit_id": proposed["limit_id"]},
        "准许",
        None,
    )
    assert granted["ok"] is True
    assert granted["to"] == 8
    assert rt.assembly_caps()["backtests_per_round"] == 8
    assert "现在是 8" in granted["reply"]


def test_reject_assembly_limit_blocks_later_grant(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_assembly_limit("unconfirmed_pending_max", 12, reason="多挂几张")
    assert proposed["ok"] is True
    assert rt.assembly_caps()["unconfirmed_pending_max"] == 8
    rejected = rt.pulse_dispatch(
        "reject_assembly_limit",
        {"limit_id": proposed["limit_id"]},
        "不要调高，维持现在的",
        None,
    )
    assert rejected["ok"] is True
    assert rejected["proposal"]["status"] == "rejected"
    assert "维持 8" in rejected["reply"]
    assert rt.assembly_caps()["unconfirmed_pending_max"] == 8
    # 拒绝后即使再说准许，也不能再抬这条已拒绝的报备
    later = rt.pulse_dispatch(
        "grant_assembly_limit",
        {"limit_id": proposed["limit_id"]},
        "准许",
        None,
    )
    assert later["ok"] is False
    assert later["reason"] == "not_proposed"
    assert rt.assembly_caps()["unconfirmed_pending_max"] == 8
    # 规则聊天：拒绝话术也会打成 rejected；之后空准许找不到 proposed
    again = rt.propose_assembly_limit("backtests_per_round", 9, reason="再试回测")
    assert again["ok"] is True
    chat = rt.handle_chat("不要调高，维持原上限")
    assert chat["tool"] == "reject_assembly_limit"
    assert chat["data"]["ok"] is True
    assert chat["data"]["proposal"]["status"] == "rejected"
    assert "维持 4" in chat["reply"]
    bare = rt.pulse_dispatch("grant_assembly_limit", {}, "准许", None)
    assert bare["ok"] is False
    assert bare["reason"] == "unknown_limit_proposal"
    assert rt.assembly_caps()["backtests_per_round"] == 4


def test_worker_and_mcp_cannot_grant_assembly_limit(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_assembly_limit("unconfirmed_pending_max", 12, reason="多挂几张")
    assert "grant_assembly_limit" in WORKER_DENY
    rt._in_worker = True
    blocked = rt.pulse_dispatch(
        "grant_assembly_limit",
        {"limit_id": proposed["limit_id"]},
        "准许",
        None,
    )
    rt._in_worker = False
    assert blocked["ok"] is False
    assert blocked["reason"] == "worker_forbidden"
    assert "grant_assembly_limit" in FORBIDDEN
    with pytest.raises(PermissionError):
        mcp_call(rt, "grant_assembly_limit", {"limit_id": proposed["limit_id"]})
    parsed, err = accept_agenda({"steps": [{"tool": "grant_assembly_limit"}]})
    assert parsed is None
    assert err == "agenda_tool_forbidden"
    ok_plan, err2 = accept_agenda(
        {
            "steps": [
                {"tool": "list_pending_asteroids"},
                {"tool": "confirm_asteroids"},
                {"tool": "propose_assembly_limit"},
            ]
        }
    )
    assert err2 is None
    assert ok_plan is not None


def test_pulse_prompt_mentions_assembly_gates(tmp_path: Path):
    rt = _runtime(tmp_path)
    agent = PulseAgent(rt, LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"))
    prompt = agent._system(None, [], None, [])
    assert "未确认最多挂" in prompt
    assert "propose_assembly_limit" in prompt
    assert "list_pending_asteroids" in prompt
    names = {(item.get("function") or {}).get("name") for item in TOOLS}
    assert "confirm_asteroids" in names
    assert "grant_assembly_limit" in names
    assert "reject_assembly_limit" in names
    assert "assembly_limits_status" in names
    assert "reject_assembly_limit" in prompt
