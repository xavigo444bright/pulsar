"""Batch B + C 专项测试：Pulse Harness 表达重构、9 题黄金夹具与 E1/E2 降级路由回归。"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx

from pulsar.agents.chat import (
    CHAT_TOOLS,
    format_asteroid_brief,
    format_asteroid_why,
    format_rejections,
    format_research_tape,
    format_self_improve_propose,
    format_tape_extend,
)
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    core_rules_block,
    group_rules_block,
)
from pulsar.agents.pulse import PulseAgent
from pulsar.config import Settings
from pulsar.decision.rules import RuleDecisionPort, is_model_connection_query
from pulsar.evals import (
    BEHAVIOR_EVAL_ORDER,
    eval_communication_quality,
    score_communication_reply,
)
from pulsar.llm import LlmEndpoint
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.runtime import build_runtime

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "real_chat_eval_cases.json"


def _runtime(tmp_path: Path, name: str = "comm.db", **extra):
    fields = {
        "pulsar_db_path": tmp_path / name,
        "pulsar_data_dir": tmp_path,
        "ibkr_enabled": False,
        "pulsar_chat_backend": "rules",
        "pulsar_remote_tape": False,
        "pulsar_sentiment": False,
        "pulsar_live": False,
        "pulsar_live_confirm": "",
    }
    fields.update(extra)
    settings = Settings(**fields)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _route_rules(text: str) -> str:
    resp = RuleDecisionPort().decide(
        DecisionRequest(
            state={"intent": text, "text": text},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool.",
                    options=CHAT_TOOLS,
                )
            },
        )
    )
    return str(resp.answers["chat_tool"].selected)  # type: ignore[union-attr]


def test_progressive_rules_currency_communication_and_phase1_to_3():
    # 1) 核心与分组工具名完整保留
    all_names = set(CORE_TOOLS)
    for grp in ALL_GROUPS:
        all_names |= set(GROUP_TOOLS[grp])
    for required_tool in (
        "propose_horse",
        "propose_self_improve",
        "propose_external",
        "explore_alpha_dsl",
        "explore_cross_sectional",
        "train_rolling_model",
        "mine_literature_hypotheses",
    ):
        assert required_tool in all_names

    # 2) core_rules_block 包含「对人说话规范」和美元取整规则，不再写「四舍五入到元可以」
    core = core_rules_block("")
    assert "四舍五入到元可以" not in core
    assert "美元账本" in core
    assert "对人说话规范" in core
    assert "结论前置" in core
    assert "合并细节、禁报菜名与长小数" in core
    assert "禁复读无关安全套话" in core
    assert "禁内部黑话与独白" in core
    assert "对比示例" in core

    # 3) group_rules_block("factor_season") 反映 Phase 1–3 已上线工具
    factor_block = group_rules_block(
        {"factor_season"},
        dust_text="",
        assembly_block="",
    )
    for tool_name in (
        "explore_alpha_dsl",
        "explore_cross_sectional",
        "train_rolling_model",
        "mine_literature_hypotheses",
    ):
        assert tool_name in factor_block


def test_pulse_temperature_default_and_clamping(tmp_path: Path):
    ep = LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok")

    # 1) 默认 0.3（含无 settings 的轻量桩对象）
    stub_agent = PulseAgent(object(), ep)
    assert stub_agent._complete_body([{"role": "user", "content": "hi"}], False)["temperature"] == 0.3

    rt_default = _runtime(tmp_path, "t_def.db")
    try:
        assert rt_default.settings.pulsar_chat_temperature == 0.3
        body = PulseAgent(rt_default, ep)._complete_body([{"role": "user", "content": "hi"}], True)
        assert body["temperature"] == 0.3
    finally:
        rt_default.db.close()

    # 2) 可配置并钳位到 [0.0, 1.0]
    rt_custom = _runtime(tmp_path, "t_custom.db", pulsar_chat_temperature=0.55)
    try:
        assert PulseAgent(rt_custom, ep)._complete_body([{"role": "user", "content": "hi"}], False)["temperature"] == 0.55
    finally:
        rt_custom.db.close()

    low_rt = SimpleNamespace(settings=SimpleNamespace(pulsar_chat_temperature=-0.8))
    high_rt = SimpleNamespace(settings=SimpleNamespace(pulsar_chat_temperature=2.5))
    assert PulseAgent(low_rt, ep)._complete_body([{"role": "user", "content": "hi"}], False)["temperature"] == 0.0
    assert PulseAgent(high_rt, ep)._complete_body([{"role": "user", "content": "hi"}], False)["temperature"] == 1.0


def test_chat_formatters_strip_boilerplate_and_english_rejection_codes():
    tape_ok = format_research_tape(
        {
            "state": "ok",
            "symbol": "SPY",
            "sleeve_id": "us_equity",
            "n": 250,
            "as_of": "2026-11-20T00:00:00",
            "tape": "ibkr_stored",
        }
    )
    assert "研究档案合格" in tape_ok
    assert "不当成此刻成交价" not in tape_ok

    tape_bad = format_research_tape(
        {
            "state": "unqualified",
            "symbol": "SPY",
            "sleeve_id": "us_equity",
            "reasons": [{"code": "inverted_ohlc", "note": "高低价写反", "count": 1}],
        }
    )
    assert "研究档案不合格" in tape_bad
    assert "没有改这份已存的 K 线" not in tape_bad
    assert "没有补造" not in tape_bad

    ext_batch = format_tape_extend(
        {
            "sleeve_id": "us_equity",
            "extended_n": 3,
            "failed_n": 5,
            "skipped_n": 2,
            "failed": [{"symbol": f"SYM{i}"} for i in range(5)],
        }
    )
    assert "续上 3 只" in ext_batch
    assert "没有开纸面" not in ext_batch
    assert "等 5 只" in ext_batch

    ext_fail = format_tape_extend(
        {"sleeve_id": "us_future", "reason": "extend_failed", "error": "timeout"}
    )
    assert "没有编价格" not in ext_fail
    assert "没有假装续上" not in ext_fail

    rej = format_rejections(
        [
            {"factor_id": "rsi14_slope", "sleeve_id": "crypto_spot", "reason": "did_not_beat_incumbent"},
            {"factor_id": "macd_12269", "sleeve_id": "us_equity", "reason": "holdout_did_not_beat_incumbent"},
        ]
    )
    assert "未击败现任冠军" in rej
    assert "时段留出未击败现任冠军" in rej
    assert "did_not_beat_incumbent" not in rej
    assert "holdout_did_not_beat_incumbent" not in rej
    assert "账上还没有原因码" not in rej

    brief_rej = format_asteroid_brief(
        {"id": "ast_demo", "name": "示例策略", "state": "rejected"},
        {"state": "rejected", "reason": ""},
        None,
    )
    assert "暂未记录具体原因" in brief_rej
    assert "账上还没有原因码" not in brief_rej

    why_rej = format_asteroid_why(
        {"id": "ast_demo", "name": "示例策略", "factor_id": "rsi14_slope", "sleeve_id": "crypto_spot"},
        {"state": "rejected", "reason": ""},
    )
    assert "暂未记录具体原因" in why_rej
    assert "账上还没有原因码" not in why_rej

    prop = format_self_improve_propose(
        {
            "ok": True,
            "stage": {
                "id": "sis_demo",
                "mode": "global",
                "goal": "提升模拟盘净收益",
                "resources": {"max_seconds": 120, "max_rounds": 2, "est_matches": 8, "est_horses": 8},
                "inventory": {"gaps": ["美股缺盘"]},
            },
            "requested": [{"id": "research", "label": "研究"}],
        }
    )
    assert "准许开工" in prop
    assert "永不赋予：改停机和限额" not in prop
    assert "本阶段不会自己打开主网" not in prop
    assert "没有常驻权限时到点只报备" not in prop


def test_real_chat_eval_cases_fixture_and_scorer_c1_to_e3():
    cases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert len(cases) == 9
    assert [c["id"] for c in cases] == ["C1", "C2", "C3", "T1", "T2", "T3", "E1", "E2", "E3"]

    required_keys = {
        "id",
        "category",
        "question",
        "tool_context",
        "required_facts",
        "forbidden_boilerplate",
        "forbidden_jargon",
        "max_chars",
        "check_currency_usd",
        "baseline_bad_reply",
        "reference_good_reply",
    }
    for case in cases:
        assert required_keys.issubset(case.keys()), case.get("id")
        bad_score = score_communication_reply(case, case["baseline_bad_reply"])
        good_score = score_communication_reply(case, case["reference_good_reply"])
        assert bad_score["passed"] is False, (case["id"], bad_score)
        assert good_score["passed"] is True, (case["id"], good_score)
        assert all(good_score["checks"].values()), (case["id"], good_score)

    # 边界单项核验：美元合法表达 vs 误用「元」、5+ 位小数、>=6 连续代码串、内部 bt_ ID
    t1_case = next(c for c in cases if c["id"] == "T1")
    assert score_communication_reply(t1_case, "目前 BTC 与美股合计亏损 $270 美元。")["checks"]["usd_currency_ok"] is True
    assert score_communication_reply(t1_case, "目前 BTC 与美股合计亏损 270 元。")["checks"]["usd_currency_ok"] is False
    assert (
        score_communication_reply(t1_case, "目前 BTC 与美股合计亏损 $269.55123。")["checks"]["concise_numbers_and_symbols"]
        is False
    )
    assert (
        score_communication_reply(
            t1_case,
            "BTC 美股 SPY、AAPL、MSFT、NVDA、TSLA、AMZN 合计亏 $270。",
        )["checks"]["concise_numbers_and_symbols"]
        is False
    )
    t2_case = next(c for c in cases if c["id"] == "T2")
    assert (
        score_communication_reply(t2_case, "最好的是 bt_12ab34cd MACD 1.42，美股是 RSI(14)。")["checks"]["no_jargon"]
        is False
    )


def test_e1_e2_degraded_routing_and_b5_behavior_eval(tmp_path: Path, monkeypatch):
    assert "communication_quality" in BEHAVIOR_EVAL_ORDER
    assert len(BEHAVIOR_EVAL_ORDER) == 5

    # 1) E1/E2 规则层 & runtime._rule_chat_events 绝不误触发
    rt = _runtime(
        tmp_path,
        "routing.db",
        pulsar_chat_backend="rules",
        pulsar_llm_provider="grok",
        pulsar_llm_api_key="xai-secret-do-not-leak",
        pulsar_llm_base_url="https://api.x.ai/v1",
        pulsar_llm_model="grok-4",
    )
    try:
        propose_calls = {"n": 0}
        grokbot_calls = {"n": 0}

        def _forbid_propose(*_a, **_kw):
            propose_calls["n"] += 1
            raise AssertionError("E1 不得误调 propose_self_improve")

        def _forbid_grokbot(*_a, **_kw):
            grokbot_calls["n"] += 1
            raise AssertionError("E1 不得误调 queue_grokbot")

        rt.propose_self_improve = _forbid_propose  # type: ignore[method-assign]
        rt.queue_grokbot = _forbid_grokbot  # type: ignore[method-assign]

        for q in (
            "没连上grok",
            "没连上grok吗",
            "grok 怎么连不上",
            "deepseek 一直连不上",
            "模型为什么连不上",
            "模型连上了吗",
            "没连上模型",
            "接口通了吗",
        ):
            assert is_model_connection_query(q) is True
            assert _route_rules(q) == "overview"
            res = rt.handle_chat(q)
            assert res["tool"] == "overview"
            assert res["tool"] not in {"propose_self_improve", "queue_grokbot", "why_not_promoted"}
            assert "xai-secret-do-not-leak" not in res["reply"]
            assert any(k in res["reply"] for k in ("https_proxy", "代理", "api_key", "base_url"))

        assert is_model_connection_query("TWS 一直连不上") is False
        assert is_model_connection_query("交给 grokbot") is False

        assert propose_calls["n"] == 0
        assert grokbot_calls["n"] == 0
        assert rt.db.list_self_improve_stages(8) == []
        assert rt.db.list_jobs(8) == []

        # E2：问个人资产纵览 / 模拟实盘是空的 / 亏了多少钱 -> overview，不进 why_not_promoted
        for q in (
            "为什么个人资产纵览和模拟实盘全是空的",
            "这边亏了多少钱",
            "个人资产纵览是空的",
        ):
            assert _route_rules(q) == "overview"
            res = rt.handle_chat(q)
            assert res["tool"] == "overview"
            assert res["tool"] != "why_not_promoted"

        # 真正问因子/策略/晋升/淘汰/小行星的 why 问题仍然走 why_not_promoted
        for q in (
            "为什么这个因子没晋升",
            "为什么这个策略被淘汰",
            "为什么小行星被拒",
            "why promote failed",
        ):
            assert _route_rules(q) == "why_not_promoted"
    finally:
        rt.db.close()

    # 2) B5 离线全项通过
    b5 = eval_communication_quality(live_llm=False)
    assert b5["passed"] is True, b5
    assert b5["id"] == "communication_quality"
    assert b5["name_zh"] == "自然沟通与去废话"
    assert b5["metrics"]["bad_rejected_n"] == 9
    assert b5["metrics"]["good_passed_n"] == 9
    assert b5["metrics"]["e1_no_misroute"] is True
    assert b5["metrics"]["e2_no_misroute"] is True
    assert b5["metrics"]["live_enabled"] is False
    assert b5["metrics"]["orders_n"] == 0

    # 3) B5 live_llm=True 无密钥诚实失败
    b5_no_key = eval_communication_quality(live_llm=True, endpoint=None)
    assert b5_no_key["passed"] is False

    # 4) B5 live_llm=True 有有效接口时真实走 PulseAgent 并通过 score_communication_reply
    canned = {
        "怎么引入": "不是只能挖相对强弱。目录已涵盖 MACD、布林带等 13 类算子，也支持 Alpha 表达式、横截面和滚动模型。你把规则与来源给我，报备并确认准许即可。",
        "投资偏好": "你钉住的偏好是稳健低波为主、优先美股日线、避开高换手短反转，回测前先核对佣金与数据缺口。",
        "模拟实盘": "因为目前还没有策略赢过现任冠军并冻住实测，所以模拟实盘仓位是空的，账户只有初始 $100,000 美元现金。",
    }

    class _FakeResp:
        def __init__(self, reply_text: str):
            self._reply_text = reply_text

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": self._reply_text}}]}

    class _FakeToolResp:
        def __init__(self, tool_name: str):
            self._tool_name = tool_name

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_ov_1",
                                    "type": "function",
                                    "function": {"name": self._tool_name, "arguments": "{}"},
                                }
                            ],
                        }
                    }
                ]
            }

    class _FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def stream(self, *_a, **_kw):
            raise RuntimeError("use_post_fallback")

        def post(self, _url, headers=None, json=None):  # noqa: A002
            msgs = list((json or {}).get("messages") or [])
            has_tool = any(m.get("role") == "tool" for m in msgs)
            first_user = next((str(m.get("content") or "") for m in msgs if m.get("role") == "user"), "")
            if "模拟实盘" in first_user and not has_tool:
                return _FakeToolResp("overview")
            for key, ans in canned.items():
                if key in first_user:
                    return _FakeResp(ans)
            return _FakeResp("已确认。")

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    ep = LlmEndpoint("compatible", "https://mock.live.local/v1", "k-mock", "mock-chat", "Mock · chat")
    b5_live = eval_communication_quality(live_llm=True, endpoint=ep)
    assert b5_live["passed"] is True, b5_live
    assert b5_live["metrics"]["live_llm"] is True
    assert set(b5_live["metrics"]["live_results"].keys()) == {"C2", "C3", "E2"}
    assert b5_live["metrics"]["orders_n"] == 0
    assert b5_live["metrics"]["live_enabled"] is False
