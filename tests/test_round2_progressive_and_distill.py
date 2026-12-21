from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pulsar.agents.distill import format_recalled_memories, recall_cross_session
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    select_active_groups,
)
from pulsar.agents.pulse import TOOLS, PulseAgent
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _bars(start: datetime, closes: list[float]) -> list[Bar]:
    return [
        Bar(
            ts=start + timedelta(days=idx),
            open=c,
            high=c * 1.01,
            low=c * 0.99,
            close=c,
            volume=100_000.0,
        )
        for idx, c in enumerate(closes)
    ]


# ---------------------------------------------------------------------------
# 1. P3 提示词与工具按需展开
# ---------------------------------------------------------------------------


def test_progressive_tool_partition_complete_and_disjoint():
    all_tool_names = {item["function"]["name"] for item in TOOLS}
    buckets = [CORE_TOOLS, *(GROUP_TOOLS[g] for g in ALL_GROUPS)]
    seen: set[str] = set()
    for bucket in buckets:
        assert not (seen & bucket), f"存在重复归属工具: {seen & bucket}"
        seen |= bucket
    assert seen == all_tool_names


def test_progressive_prompt_and_tools_shrink_on_core_and_expand_on_demand(tmp_path: Path):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)

    # active_groups=None 保持 100% 全量兼容
    full_prompt = agent._system(None, [], None, [])
    full_tools = {t["function"]["name"] for t in agent._active_tools()}
    assert len(full_tools) == len(TOOLS)
    assert "propose_horse" in full_prompt and "propose_self_improve" in full_prompt and "propose_external" in full_prompt

    # 普通看账/问总览 -> 仅激活 Core（active_groups 为空集）
    core_groups = select_active_groups(text="看看三条资产线总览，模拟盘净盈亏多少")
    assert core_groups == set()
    core_prompt = agent._system(None, [], None, [], active_groups=core_groups)
    core_tools = {t["function"]["name"] for t in agent._active_tools(core_groups)}

    # 系统提示明显缩短，且不含无关重工具
    assert len(core_prompt) < len(full_prompt) * 0.72
    assert len(core_tools) < len(full_tools) * 0.45
    assert "overview" in core_tools and "search_archive" in core_tools and "sputnik_context" in core_tools
    for absent in ("write_repo", "compose_dust", "grant_self_improve", "start_quote_stream", "run_family_season"):
        assert absent not in core_tools

    # 冻结安全红线在纯 Core 模式下始终常驻
    assert "不许打开主网" in core_prompt
    assert "不许改停机与限额" in core_prompt
    assert "不许替用户下真单" in core_prompt
    assert "不许偷偷把发明目录外公式写进引擎" in core_prompt

    # 四个按需分组精准展开
    g_factor = select_active_groups(text="开赛马看看尘埃云草稿")
    assert "factor_season" in g_factor
    assert "compose_dust" in {t["function"]["name"] for t in agent._active_tools(g_factor)}
    assert "run_family_season" in {t["function"]["name"] for t in agent._active_tools(g_factor)}

    g_sputnik = select_active_groups(text="查斯普特尼克历史成员和实时行情订阅")
    assert "sputnik_data" in g_sputnik
    assert "membership_as_of" in {t["function"]["name"] for t in agent._active_tools(g_sputnik)}
    assert "start_quote_stream" in {t["function"]["name"] for t in agent._active_tools(g_sputnik)}

    g_si = select_active_groups(text="唤醒递归自我改进，蒙眼重放一下")
    assert "self_improve" in g_si
    assert "propose_self_improve" in {t["function"]["name"] for t in agent._active_tools(g_si)}
    assert "replay_frozen_execution" in {t["function"]["name"] for t in agent._active_tools(g_si)}

    g_ws = select_active_groups(text="帮我改仓库并接入 MCP 插件")
    assert "workspace_external" in g_ws
    assert "write_repo" in {t["function"]["name"] for t in agent._active_tools(g_ws)}
    assert "propose_external" in {t["function"]["name"] for t in agent._active_tools(g_ws)}

    # 已调工具保活：多轮对话中已调某组工具后不掉工具
    g_keep = select_active_groups(text="继续", called_tools={"propose_self_improve"})
    assert "self_improve" in g_keep


# ---------------------------------------------------------------------------
# 2. Python 执行层自动 as_of 防前视硬锁
# ---------------------------------------------------------------------------


def test_execution_layer_auto_clamps_as_of_under_locked_goal(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid

    # 锁定会话目标的防前视截止日为 2025-06-01
    goal = {
        "text": "从 2025-06-01 蒙眼重放美股策略",
        "status": "running",
        "checklist": [],
        "checkpoint": None,
        "resources": {
            "tool": "replay_frozen_execution",
            "cutoff_ts": "2025-06-01",
        },
        "updated": "2025-06-01T00:00:00+00:00",
    }
    rt.db.set_chat_goal(sid, goal)

    # 写入历史可见与未来不可见的情报与失败记忆
    past = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="research_report",
        title="2025年5月美股波动研报",
        body="历史可见：2025年5月标普波动平稳。",
        source="公开研报",
        published_at="2025-05-20",
    )
    future = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="research_report",
        title="2025年7月美股波动研报",
        body="未来泄露：2025年7月标普剧烈波动。",
        source="公开研报",
        published_at="2025-07-10",
    )
    rt.memory_index.index_sputnik_intel(past)
    rt.memory_index.index_sputnik_intel(future)

    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)

    # 模拟 LLM：一次调用 search_archive 忘记传 as_of，一次调用 sputnik_context 故意传未来 2025-12-01
    captured_tool_outputs: dict[str, dict] = {}
    orig_dispatch = rt.pulse_dispatch

    def spy_dispatch(name, args, user_text, asteroid_id, on_progress=None):
        out = orig_dispatch(name, args, user_text, asteroid_id, on_progress=on_progress)
        if name in {"search_archive", "sputnik_context"}:
            captured_tool_outputs[name] = {"args": dict(args), "out": out}
        return out

    monkeypatch.setattr(rt, "pulse_dispatch", spy_dispatch)

    scripted = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "search_archive",
                        "arguments": json.dumps({"sleeve_id": "us_equity", "symbol": "SPY", "q": "波动"}, ensure_ascii=False),
                    },
                },
                {
                    "id": "c2",
                    "type": "function",
                    "function": {
                        "name": "sputnik_context",
                        "arguments": json.dumps({"sleeve_id": "us_equity", "symbol": "SPY", "as_of": "2025-12-01"}, ensure_ascii=False),
                    },
                },
            ],
        },
        {"role": "assistant", "content": "已按锁定截止日核对历史资料，未读入任何未来情报。"},
    ]
    pos = {"i": 0}

    def fake_stream(messages):
        msg = scripted[pos["i"]]
        pos["i"] += 1
        yield {"type": "message", "message": msg}

    monkeypatch.setattr(agent, "_complete_stream", fake_stream)
    events = list(agent.converse_events("查一下美股波动资料", session_id=sid, goal=goal, summarizer=lambda p, o: None))
    assert events[-1]["type"] == "done"

    # 两次调用的 as_of 均被执行层强制夹紧到 2025-06-01
    arch_call = captured_tool_outputs["search_archive"]
    assert arch_call["args"]["as_of"].startswith("2025-06-01")
    arch_titles = [row["title"] for row in arch_call["out"]["hybrid"]]
    assert "2025年5月美股波动研报" in arch_titles
    assert "2025年7月美股波动研报" not in arch_titles

    sp_call = captured_tool_outputs["sputnik_context"]
    assert sp_call["args"]["as_of"].startswith("2025-06-01")
    sp_titles = [row["title"] for row in sp_call["out"]["intel"]]
    assert "2025年5月美股波动研报" in sp_titles
    assert "2025年7月美股波动研报" not in sp_titles


# ---------------------------------------------------------------------------
# 3. P4 跨会话自动沉淀与新会话自动召回（含隔离与漂移提醒）
# ---------------------------------------------------------------------------


def test_cross_session_auto_distill_and_recall_with_isolation_and_drift(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)

    # 1) 会话 A：围绕 BTCUSDT 的多轮真实策略研究
    sid_a = rt.create_session(title="BTC 换手与布林研究")["session"]["id"]
    rt.db.add_chat_message(sid_a, "user", "帮我排查 ast_macd_hist_crypto_spot 在 BTCUSDT 上的走步表现")
    rt.db.add_chat_message(
        sid_a,
        "assistant",
        "ast_macd_hist_crypto_spot 在 BTCUSDT 时段留出未击败 RSI(14)，核心原因是换手过高 turnover_too_high。",
        tool="backtest_asteroid",
    )
    rt.db.add_chat_message(sid_a, "user", "以后加密货币高波期回测必须先看换手率和滑点。")
    rt.db.add_chat_message(
        sid_a,
        "assistant",
        "已记下：BTCUSDT 后续优先测试低频趋势策略，避开高频换手陷阱。",
        tool="search_archive",
    )

    # 先造一条纯闲聊/纯问句会话 C，确保不会被错误沉淀进索引
    sid_c = rt.db.create_chat_session("ses_chatter", "随便聊聊", "rules")["id"]
    rt.db.add_chat_message(sid_c, "user", "今天午饭吃什么？")
    rt.db.add_chat_message(sid_c, "assistant", "随便吃点面条吧。")
    rt.db.add_chat_message(sid_c, "user", "为什么外面下雨了？")
    rt.db.add_chat_message(sid_c, "assistant", "天气变化挺快。")
    chatter_res = rt.distill_session(sid_c)
    assert chatter_res["distilled"] is False
    assert chatter_res["reason"] == "no_research_signal"

    # 让会话 A 成为最新活跃会话，然后调用 create_session() 自动触发沉淀会话 A
    rt.db.patch_chat_session(sid_a, title="BTC 换手与布林研究")
    sid_b = rt.create_session(title="新研究会话")["session"]["id"]

    doc_a = rt.db.fetchone("SELECT * FROM memory_docs WHERE doc_id = ?", (f"session_notes:{sid_a}",))
    assert doc_a is not None
    assert doc_a["kind"] == "session_note"
    assert doc_a["sleeve_id"] == "crypto_spot"
    assert doc_a["symbol"] == "BTCUSDT"
    assert "turnover_too_high" in doc_a["body"] or "换手" in doc_a["body"]

    # 幂等：无新消息时再次沉淀不会重复重写
    again = rt.distill_session(sid_a)
    assert again["distilled"] is False
    assert again["reason"] == "up_to_date"

    # 2) 模拟形成时环境与原对照冠军，随后发生换冠 + 环境切换
    rt.db._conn.execute(
        "UPDATE memory_docs SET regime_tag = ?, champion_id = ? WHERE doc_id = ?",
        ("偏多/低波", "rsi14_mr", f"session_notes:{sid_a}"),
    )
    rt.db._conn.commit()
    rt.db.set_champion("crypto_spot", "rsi7_mr", holdout=1.85, season_id="season_test")
    # 写入下跌高波 BTCUSDT 真 K 线，使当前环境切为偏空
    down_btc = [95_000.0 - i * 800.0 + ((-1) ** i) * (i * 180.0) for i in range(40)]
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _bars(datetime(2026, 12, 1, tzinfo=timezone.utc), down_btc),
        "binance_public",
    )

    # 3) 在会话 B 首轮问 BTCUSDT 策略 -> 自动召回会话 A 并注入系统提示，带环境切换 + 换冠漂移提醒
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)
    seen_systems: list[str] = []

    def capture_stream(messages):
        seen_systems.append(messages[0]["content"])
        yield {"type": "message", "message": {"role": "assistant", "content": "已结合历史研究记忆给出建议。"}}

    monkeypatch.setattr(agent, "_complete_stream", capture_stream)
    events = list(
        agent.converse_events(
            "继续看看 BTCUSDT 换手过高的策略怎么改",
            session_id=sid_b,
            summarizer=lambda p, o: None,
        )
    )
    done = events[-1]["result"]
    assert done["recalled_n"] >= 1
    assert done["context"]["recalled_n"] >= 1
    assert seen_systems
    sys_prompt = seen_systems[0]
    assert "跨会话相关研究记忆（自动召回 · 仅作研究参考，不进晋升）" in sys_prompt
    assert "BTC 换手与布林研究" in sys_prompt
    assert "历史环境已切换" in sys_prompt
    assert "相对现任冠军已过时" in sys_prompt

    # 4) 在会话 B 问美股 SPY 策略 -> 绝不把 BTC 会话 A 混召回进来
    eq_recalled = recall_cross_session(
        rt.memory_index,
        query="美股 SPY 换手过高的策略怎么改",
        current_session_id=sid_b,
    )
    assert all(card.get("sleeve_id") != "crypto_spot" for card in eq_recalled)
    assert all(card.get("doc_id") != f"session_notes:{sid_a}" for card in eq_recalled)
    assert format_recalled_memories([]) == ""


# ---------------------------------------------------------------------------
# 4. 补测：search_archive 全字段防前视（sessions / coaching / notes）与 membership_as_of 硬锁
# ---------------------------------------------------------------------------


def test_search_archive_as_of_blocks_future_sessions_coaching_and_notes(tmp_path: Path):
    rt = _runtime(tmp_path)
    keyword = "星云周期"

    # 1) sessions：一条历史会话、一条未来会话、一条创建早但被未来更新 summary 的会话
    s_past = rt.db.create_chat_session("ses_past", f"{keyword}五月讨论", "rules")["id"]
    rt.db._conn.execute(
        "UPDATE chat_sessions SET summary = ?, created = ?, updated = ? WHERE id = ?",
        (f"{keyword} 历史结论", "2025-05-15T10:00:00+00:00", "2025-05-15T12:00:00+00:00", s_past),
    )
    s_future = rt.db.create_chat_session("ses_future", f"{keyword}八月讨论", "rules")["id"]
    rt.db._conn.execute(
        "UPDATE chat_sessions SET summary = ?, created = ?, updated = ? WHERE id = ?",
        (f"{keyword} 未来结论", "2025-08-15T10:00:00+00:00", "2025-08-15T12:00:00+00:00", s_future),
    )
    s_mutated = rt.db.create_chat_session("ses_mutated", f"{keyword}老会话被未来改写", "rules")["id"]
    rt.db._conn.execute(
        "UPDATE chat_sessions SET summary = ?, created = ?, updated = ? WHERE id = ?",
        (f"{keyword} 八月追加的未来摘要", "2025-05-10T10:00:00+00:00", "2025-08-20T12:00:00+00:00", s_mutated),
    )

    # 2) coaching：一条历史调教、一条未来调教
    c_past = rt.db.add_coaching("process", f"每次验证{keyword}都必须先核对佣金", status="pinned")
    rt.db._conn.execute(
        "UPDATE coaching SET created = ?, updated = ? WHERE id = ?",
        ("2025-05-12T00:00:00+00:00", "2025-05-12T00:00:00+00:00", c_past["id"]),
    )
    c_future = rt.db.add_coaching("process", f"八月新增{keyword}未来调教", status="pinned")
    rt.db._conn.execute(
        "UPDATE coaching SET created = ?, updated = ? WHERE id = ?",
        ("2025-08-12T00:00:00+00:00", "2025-08-12T00:00:00+00:00", c_future["id"]),
    )

    # 3) notes（小行星假设/挖掘笔记）：一颗历史小行星、一颗未来小行星
    rt.db.upsert_asteroid(
        "ast_past_nebula_us_equity",
        "历史星云策略",
        "us_equity",
        "rsi14_mr",
        f"历史假设：{keyword} 在低波有效",
        {"mining": {"narrative": f"{keyword} 五月观察", "as_of": "2025-05-18"}},
    )
    rt.db._conn.execute(
        "UPDATE asteroids SET created = ?, updated = ? WHERE id = ?",
        ("2025-05-18T00:00:00+00:00", "2025-05-18T00:00:00+00:00", "ast_past_nebula_us_equity"),
    )
    rt.db.upsert_asteroid(
        "ast_future_nebula_us_equity",
        "未来星云策略",
        "us_equity",
        "rsi14_slope",
        f"未来假设：{keyword} 八月反转",
        {"mining": {"narrative": f"{keyword} 八月未来观察", "as_of": "2025-08-18"}},
    )
    rt.db._conn.execute(
        "UPDATE asteroids SET created = ?, updated = ? WHERE id = ?",
        ("2025-08-18T00:00:00+00:00", "2025-08-18T00:00:00+00:00", "ast_future_nebula_us_equity"),
    )
    rt.db._conn.commit()

    found = rt.search_archive(q=keyword, sleeve_id="us_equity", as_of="2025-06-01")
    assert found["ok"] is True

    # sessions 只返回五月历史会话，屏蔽八月会话及被八月改写摘要的老会话
    assert [row["id"] for row in found["sessions"]] == [s_past]
    # coaching 只返回五月调教，屏蔽八月调教
    assert [row["id"] for row in found["coaching"]] == [c_past["id"]]
    # notes 只返回五月小行星，屏蔽八月小行星
    assert [row["asteroid_id"] for row in found["notes"]] == ["ast_past_nebula_us_equity"]

    # 直接指定未来小行星 asteroid_id + as_of 时，notes 也不泄露未来假设
    pinned_future = rt.search_archive(asteroid_id="ast_future_nebula_us_equity", as_of="2025-06-01")
    assert pinned_future["notes"] == []


def test_membership_as_of_clamped_under_locked_goal(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    goal = {
        "text": "锁定 2025-06-01 蒙眼重放",
        "status": "running",
        "checklist": [],
        "checkpoint": None,
        "resources": {"tool": "replay_frozen_execution", "cutoff_ts": "2025-06-01"},
        "updated": "2025-06-01T00:00:00+00:00",
    }
    rt.db.set_chat_goal(sid, goal)

    recorded_as_of: list[str | None] = []

    def spy_membership(sleeve_id: str, as_of: str | None = None):
        recorded_as_of.append(as_of)
        return {"ok": True, "sleeve_id": sleeve_id, "as_of": str(as_of or "")[:10], "count": 0}

    monkeypatch.setattr(rt, "membership_as_of", spy_membership)

    # 1) 直接经 pulse_dispatch 调用：不传 as_of 和传未来日期 2025-12-01 都强制夹紧到 2025-06-01
    out_missing = rt.pulse_dispatch("membership_as_of", {"sleeve_id": "us_equity"}, "查历史成员", None)
    out_future = rt.pulse_dispatch(
        "membership_as_of",
        {"sleeve_id": "us_equity", "as_of": "2025-12-01"},
        "查历史成员",
        None,
    )
    out_earlier = rt.pulse_dispatch(
        "membership_as_of",
        {"sleeve_id": "us_equity", "as_of": "2025-03-01"},
        "查历史成员",
        None,
    )
    assert out_missing["as_of"] == "2025-06-01"
    assert out_future["as_of"] == "2025-06-01"
    assert out_earlier["as_of"] == "2025-03-01"
    assert recorded_as_of[0].startswith("2025-06-01")
    assert recorded_as_of[1].startswith("2025-06-01")
    assert recorded_as_of[2].startswith("2025-03-01")

    # 2) 经 PulseAgent 调用同样强制夹紧
    recorded_as_of.clear()
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)
    scripted = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "m1",
                    "type": "function",
                    "function": {
                        "name": "membership_as_of",
                        "arguments": json.dumps({"sleeve_id": "us_equity"}, ensure_ascii=False),
                    },
                },
                {
                    "id": "m2",
                    "type": "function",
                    "function": {
                        "name": "membership_as_of",
                        "arguments": json.dumps({"sleeve_id": "us_equity", "as_of": "2025-12-31"}, ensure_ascii=False),
                    },
                },
            ],
        },
        {"role": "assistant", "content": "已按锁定截止日核对成员表。"},
    ]
    pos = {"i": 0}

    def fake_stream(messages):
        msg = scripted[pos["i"]]
        pos["i"] += 1
        yield {"type": "message", "message": msg}

    monkeypatch.setattr(agent, "_complete_stream", fake_stream)
    events = list(agent.converse_events("查美股历史成员", session_id=sid, goal=goal, summarizer=lambda p, o: None))
    assert events[-1]["type"] == "done"
    assert len(recorded_as_of) == 2
    assert all(val and val.startswith("2025-06-01") for val in recorded_as_of)

