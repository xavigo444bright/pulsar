"""会话目标：立项 → 准许 → 运行 → 超预算暂停 → 继续；重放须 running。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.agents.pulse import PulseAgent, _goal_prompt
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.db import Database
from pulsar.llm import LlmEndpoint
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    fields = {
        "pulsar_db_path": tmp_path / "p.db",
        "pulsar_data_dir": tmp_path,
        "pulsar_chat_backend": "rules",
        "pulsar_sentiment": False,
        "pulsar_remote_tape": False,
        "ibkr_enabled": False,
        "pulsar_fx_usd_cny": 7.25,
    }
    fields.update(extra)
    settings = Settings(**fields)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_old_chat_sessions_gain_goal_column(tmp_path: Path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        """CREATE TABLE chat_sessions (
          id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          model TEXT,
          created TEXT NOT NULL,
          updated TEXT NOT NULL
        )"""
    )
    conn.commit()
    conn.close()
    db = Database(path)
    try:
        assert "goal" in db._columns("chat_sessions")
    finally:
        db.close()


def test_ungranted_replay_is_blocked(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    denied = rt.pulse_dispatch("replay_frozen_execution", {}, "从冻结时点重跑", None)
    assert denied["ok"] is False
    assert denied["reason"] == "goal_not_running"
    assert "立项" in denied["reply"] or "准许" in denied["reply"]

    proposed = rt.propose_goal("从冻结时点重放分钟", session_id=sid)
    assert proposed["ok"] is True
    assert proposed["goal"]["status"] == "proposed"
    still = rt.pulse_dispatch("replay_frozen_execution", {}, "重放", None)
    assert still["ok"] is False
    assert still["reason"] == "goal_not_running"
    assert "准许" in still["reply"]

    bare = rt.pulse_dispatch("grant_goal", {}, "先看看", None)
    assert bare["ok"] is False
    assert bare["reason"] == "grant_requires_explicit_user_request"
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"


def test_idle_goal_blocks_non_replay_heavy_tools(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.propose_goal("长重放", session_id=sid)
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"
    proposed_block = rt.pulse_dispatch("run_family_season", {}, "开赛", None)
    assert proposed_block["ok"] is False
    assert proposed_block["reason"] == "goal_not_running"

    rt.grant_goal(session_id=sid, replay_from="freeze")
    rt.pause_goal(session_id=sid, reason="user_pause")
    assert rt.db.get_chat_goal(sid)["status"] == "paused"
    paused_block = rt.pulse_dispatch("run_family_season", {}, "开赛", None)
    assert paused_block["ok"] is False
    assert paused_block["reason"] == "goal_not_running"
    assert "继续" in paused_block["reply"]


def test_grant_then_replay_allowed(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.propose_goal("从冻结时点重放", session_id=sid)
    # 对话准许未带起点：拒 need_start，禁止默认 freeze。
    bare = rt.pulse_dispatch("grant_goal", {}, "准许", None)
    assert bare["ok"] is False
    assert bare["reason"] == "need_start"
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"

    granted = rt.pulse_dispatch(
        "grant_goal",
        {"replay_from": "freeze"},
        "准许",
        None,
    )
    assert granted["ok"] is True
    assert granted["goal"]["status"] == "running"
    assert granted["goal"]["resources"]["replay_from"] == "freeze"
    assert "不开主网" in granted["reply"]

    called: list[str] = []

    def stub(**_kwargs):
        called.append("replay")
        return {"ok": True, "reply": "重放完成", "fills": []}

    monkeypatch.setattr(rt, "replay_frozen_execution", stub)
    out = rt.pulse_dispatch("replay_frozen_execution", {}, "从冻结时点重跑", None)
    assert out["ok"] is True
    assert called == ["replay"]


def test_budget_stall_pauses_running_goal(tmp_path: Path, monkeypatch):
    rt = _runtime(
        tmp_path,
        pulsar_chat_backend="llm",
        pulsar_llm_provider="grok",
        pulsar_llm_api_key="test-key",
        pulsar_llm_base_url="https://relay.example/v1",
        pulsar_llm_model="grok-4",
    )
    sid = rt.create_session(model="grok-4")["session"]["id"]
    rt.propose_goal("长重放", session_id=sid)
    rt.grant_goal(session_id=sid, replay_from="freeze")
    assert rt.db.get_chat_goal(sid)["status"] == "running"

    def boom(_self, *_args, **_kwargs):
        raise RuntimeError("tool_loop_exceeded")

    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)
    monkeypatch.setattr("pulsar.runtime.chat_ready", lambda *_a, **_k: True)

    text = "继续长重放"
    chat = rt.handle_chat(text, session_id=sid, model="grok-4")
    assert "目标已暂停，点继续或说继续" in chat["reply"]
    assert "本地规则" not in chat["reply"]
    goal = rt.db.get_chat_goal(sid)
    assert goal["status"] == "paused"
    assert goal["checkpoint"]["progress"] == "轮次或时间用尽"
    assert rt.db.get_chat_session(sid)["pending"] == text


def test_resume_restores_running_and_injects_checkpoint(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.propose_goal("从冻结时点重放", session_id=sid)
    rt.grant_goal(session_id=sid, replay_from="freeze")
    rt.pause_goal(
        session_id=sid,
        checkpoint={"tool": "replay_frozen_execution", "progress": "已走到中段"},
        reason="tool_loop_exceeded",
    )
    resumed = rt.pulse_dispatch("resume_goal", {}, "继续", None)
    assert resumed["ok"] is True
    assert resumed["goal"]["status"] == "running"
    assert resumed["checkpoint"]["tool"] == "replay_frozen_execution"
    assert "检查点" in resumed["reply"]
    assert "replay_frozen_execution" in resumed["reply"]

    prompt = _goal_prompt(rt.db.get_chat_goal(sid))
    assert "运行中" in prompt
    assert "检查点" in prompt
    assert "已走到中段" in prompt

    events = list(rt._rule_chat_events("继续"))
    # already running — 「继续」 alone should not re-propose; status check uses paused only
    tools = [event.get("name") for event in events if event.get("type") == "tool"]
    assert "resume_goal" not in tools


def test_pause_checkpoint_writes_freeze_last_replay(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.ensure_seed_asteroids()
    aid = "ast_rsi14_mr_us_equity"
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi14_mr",
        "us_equity",
        {"legs": [], "style": "conservative"},
        "2026-11-19T00:00:00+00:00",
    )
    rt.db.update_sandbox_replay(aid, "2026-12-01T15:31:00+00:00", {})
    rt.propose_goal("从冻结时点重放", session_id=sid)
    rt.grant_goal(session_id=sid, replay_from="freeze")
    paused = rt.pause_goal(
        session_id=sid,
        checkpoint={"tool": "replay_frozen_execution", "progress": "轮次或时间用尽"},
        reason="tool_loop_exceeded",
    )
    assert paused["ok"] is True
    checkpoint = paused["goal"]["checkpoint"]
    assert checkpoint["tool"] == "replay_frozen_execution"
    assert isinstance(checkpoint.get("last_replay"), list)
    assert any(
        row.get("asteroid_id") == aid and "2026-12-01" in str(row.get("last_replay") or "")
        for row in checkpoint["last_replay"]
    )
    assert "上次重放点" in checkpoint["progress"]


def test_rule_path_grant_and_resume_words(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid

    proposed = list(rt._rule_chat_events("从冻结时点重跑"))
    done = next(event for event in proposed if event.get("type") == "done")
    assert done["result"]["tool"] == "propose_goal"
    goal_row = rt.db.get_chat_goal(sid)
    assert goal_row["status"] == "proposed"
    assert goal_row["resources"].get("tool") == "replay_frozen_execution"
    assert "replay_from" not in (goal_row.get("resources") or {})
    assert "start_ts" not in (goal_row.get("resources") or {})
    assert "先选重放起点" in str(done["result"].get("reply") or "")

    called: list[str] = []

    def stub(**_kwargs):
        called.append("replay")
        return {"ok": True, "reply": "ok", "fills": []}

    monkeypatch.setattr(rt, "replay_frozen_execution", stub)

    # 口头「准许」不带起点 → need_start，不开跑。
    denied = list(rt._rule_chat_events("准许"))
    dtools = [event.get("name") for event in denied if event.get("type") == "tool"]
    assert "grant_goal" in dtools
    assert "replay_frozen_execution" not in dtools
    ddone = next(event for event in denied if event.get("type") == "done")
    assert ddone["result"]["tool"] == "grant_goal"
    assert "冻结点" in str(ddone["result"].get("reply") or "") or "起点" in str(
        ddone["result"].get("reply") or ""
    )
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"
    assert called == []

    granted = rt.grant_goal(session_id=sid, replay_from="freeze")
    assert granted["ok"] is True
    assert granted["goal"]["resources"]["replay_from"] == "freeze"
    kickoff = granted["kickoff"]
    started = list(rt._rule_chat_events(kickoff))
    assert "replay_frozen_execution" in [
        event.get("name") for event in started if event.get("type") == "tool"
    ]
    assert rt.db.get_chat_goal(sid)["status"] == "running"
    assert called == ["replay"]

    called.clear()
    replayed = list(rt._rule_chat_events("从冻结时点重跑"))
    rdone = next(event for event in replayed if event.get("type") == "done")
    assert rdone["result"]["tool"] == "replay_frozen_execution"
    assert called == ["replay"]

    rt.pause_goal(session_id=sid, checkpoint={"tool": "replay_frozen_execution", "progress": "暂停点"})
    called.clear()
    continued = list(rt._rule_chat_events("继续"))
    ctools = [event.get("name") for event in continued if event.get("type") == "tool"]
    assert "resume_goal" in ctools
    assert "replay_frozen_execution" in ctools
    cdone = next(event for event in continued if event.get("type") == "done")
    assert cdone["result"]["tool"] == "replay_frozen_execution"
    assert rt.db.get_chat_goal(sid)["status"] == "running"
    assert called == ["replay"]


def test_grant_goal_does_not_enable_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt.propose_goal("长重放", session_id=sid)
    live_before = rt.settings.live_enabled()
    kill_before = rt._kill_public()
    out = rt.grant_goal(session_id=sid, replay_from="freeze")
    assert out["ok"] is True
    assert rt.settings.live_enabled() is live_before is False
    assert rt._kill_public()["tripped"] == kill_before["tripped"]


def test_pulse_system_includes_goal(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.propose_goal("从冻结时点重放", session_id=sid)
    endpoint = LlmEndpoint(provider="grok", base_url="https://x.ai", api_key="k", model="g", label="g")
    agent = PulseAgent(rt, endpoint)
    text = agent._system(None, goal=rt.db.get_chat_goal(sid))
    assert "待准许" in text
    assert "从冻结时点重放" in text
    assert "propose_goal" in text
    assert "还没选起点" in text or "need_start" in text
    assert "不要默认 freeze" in text or "不要 grant_goal" in text


def test_overview_without_goal_stays_one_shot(tmp_path: Path):
    rt = _runtime(tmp_path)
    events = list(rt._rule_chat_events("看总览"))
    tools = [event.get("name") for event in events if event.get("type") == "tool"]
    assert tools == ["overview"]
    assert rt.db.get_chat_goal(rt._chat_sid()) is None


def test_goal_public_and_overview_snapshot(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    assert rt.overview(session_id=sid)["session_goal"] is None
    proposed = rt.propose_goal("从冻结时点重放分钟", session_id=sid)
    assert proposed["goal"]["resources"].get("tool") == "replay_frozen_execution"
    assert "replay_from" not in (proposed["goal"].get("resources") or {})
    assert "先选重放起点" in proposed["reply"]
    snap = rt.goal_public(sid)
    assert snap["id"] == sid
    assert snap["status"] == "need_start"
    assert snap["kind"] == "blind_replay"
    assert snap["title"] == "从冻结时点重放分钟"
    assert snap["goal"] == snap["title"]
    assert snap["summary"] == "先选重放起点，再准许"
    assert "live" not in snap
    ov = rt.overview(session_id=sid)
    assert ov["session_goal"]["status"] == "need_start"
    assert ov["live_enabled"] is False
    session = rt.get_session(sid)
    assert session["session_goal"]["status"] == "need_start"

    denied = rt.grant_goal(session_id=sid)
    assert denied["ok"] is False
    assert denied["reason"] == "need_start"
    assert "冻结点" in denied["reply"] or "自选日" in denied["reply"]

    ready = rt.grant_goal(session_id=sid, replay_from="freeze")
    assert ready["ok"] is True
    assert ready["goal"]["resources"]["replay_from"] == "freeze"
    rt.pause_goal(
        session_id=sid,
        checkpoint={"tool": "replay_frozen_execution", "progress": "已走到中段"},
    )
    paused = rt.goal_public(sid)
    assert paused["status"] == "paused"
    assert "replay_frozen_execution" in paused["summary"]
    assert "已走到中段" in paused["summary"]


def test_chat_sse_emits_goal_event(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    events = list(rt.handle_chat_events("从冻结时点重跑", session_id=sid, model="rules"))
    goals = [ev for ev in events if ev.get("type") == "goal"]
    assert goals
    assert goals[0]["status"] == "need_start"
    assert goals[0]["kind"] == "blind_replay"
    assert goals[0]["id"] == sid
    done = next(ev for ev in events if ev.get("type") == "done")
    assert done["result"]["goal"]["status"] == "need_start"
    assert done["result"]["session_goal"]["title"]


def test_api_goal_actions_refresh_from_server(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    sid = client.post("/v1/sessions", json={}).json()["session"]["id"]
    rt.propose_goal("从冻结时点重放", session_id=sid)

    denied_live = client.post(f"/v1/sessions/{sid}/goal/grant", json={"live": True})
    assert denied_live.status_code == 400
    assert denied_live.json()["detail"] == "live_forbidden"
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"
    assert rt.settings.live_enabled() is False

    blocked = client.post(f"/v1/sessions/{sid}/goal/grant", json={"live": False})
    assert blocked.status_code == 400
    assert blocked.json()["detail"] == "need_start"
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"

    snap = client.get(f"/v1/sessions/{sid}/goal").json()
    assert snap["session_goal"]["status"] == "need_start"
    freeze_ts = snap["session_goal"].get("freeze_ts") or snap["session_goal"].get("cutoff_ts") or "2026-11-13"

    granted = client.post(
        f"/v1/sessions/{sid}/goal/grant",
        json={"live": False, "replay_from": "freeze", "start_ts": freeze_ts},
    )
    assert granted.status_code == 200
    body = granted.json()
    assert body["ok"] is True
    assert body["live"] is False
    assert body["goal"]["status"] == "running"
    assert body["session_goal"]["status"] == "running"
    assert body["start_work"] is True
    assert body["kickoff"].startswith("开始跑目标")
    assert "从冻结时点重放" in body["kickoff"]
    assert rt.settings.live_enabled() is False
    assert rt.db.get_chat_goal(sid)["resources"]["replay_from"] == "freeze"

    rt._chat_session_id = sid
    allowed = rt.pulse_dispatch("replay_frozen_execution", {}, "重放", None)
    assert allowed.get("reason") != "goal_not_running"

    paused = client.post(f"/v1/sessions/{sid}/goal/pause", json={"live": False})
    pause_body = paused.json()
    assert pause_body["goal"]["status"] == "paused"
    assert pause_body.get("start_work") is False
    resumed = client.post(f"/v1/sessions/{sid}/goal/resume", json={"live": False})
    resume_body = resumed.json()
    assert resume_body["goal"]["status"] == "running"
    assert resume_body["start_work"] is True
    assert resume_body["kickoff"].startswith("开始跑目标")
    cleared = client.post(f"/v1/sessions/{sid}/goal/clear", json={"live": False})
    clear_body = cleared.json()
    assert clear_body["goal"]["status"] == "cleared"
    assert clear_body.get("start_work") is False
    assert rt.db.get_chat_goal(sid) is None

    ov = client.get(f"/v1/overview?session_id={sid}").json()
    assert ov["session_goal"] is None
    got = client.get(f"/v1/sessions/{sid}/goal").json()
    assert got["session_goal"] is None
    assert got["live"] is False


def test_html_has_pulse_goal_hooks(tmp_path: Path):
    rt = _runtime(tmp_path)
    html = TestClient(create_app(rt)).get("/").text
    assert 'id="pulse-goal"' in html
    assert 'id="pulse-goal-replay"' in html
    assert 'id="pulse-replay-freeze"' in html
    assert 'id="pulse-replay-custom"' in html
    assert "applyReplayStart" in html
    assert "pulsar:replay-start" in html
    assert "setPulseGoal" in html
    assert "/goal/" in html
    assert 'live: false' in html or '"live": false' in html or "live:false" in html
    assert "准许" in html
    assert "自 " in html and "蒙眼重放到现在" in html
    assert "未记起点" in html
    assert "resolveGrantStartTs" in html
    assert "isBlindReplayGoal" in html
    assert "return !!(goal.replay_from || goal.start_ts);" in html
    assert 'html[data-mode="spinning"] #pulse-goal' in html
    assert "data.start_work" in html
    assert "postChat(kickoff)" in html or "postChat(data.kickoff" in html


def test_grant_and_kickoff_dispatch_replay(tmp_path: Path, monkeypatch):
    """准许 / 继续返回 start_work；kickoff 进聊天流会真正调重放，不是只改 status。"""

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.propose_goal(
        "从冻结时点重放",
        session_id=sid,
        resources={"tool": "replay_frozen_execution", "needs_minutes": True},
    )

    called: list[str] = []

    def stub(**_kwargs):
        called.append("replay")
        return {"ok": True, "reply": "重放完成", "fills": []}

    monkeypatch.setattr(rt, "replay_frozen_execution", stub)

    bare = rt.apply_goal_action("grant", sid, live=False)
    assert bare["ok"] is False
    assert bare["reason"] == "need_start"

    granted = rt.apply_goal_action(
        "grant",
        sid,
        live=False,
        replay_from="freeze",
        start_ts="2026-11-13",
    )
    assert granted["ok"] is True
    assert granted["start_work"] is True
    assert granted["goal"]["status"] == "running"
    kickoff = granted["kickoff"]
    assert kickoff.startswith("开始跑目标")

    events = list(rt.handle_chat_events(kickoff, session_id=sid, model="rules"))
    tools = [ev.get("name") for ev in events if ev.get("type") == "tool"]
    assert "replay_frozen_execution" in tools
    assert called == ["replay"]
    done = next(ev for ev in events if ev.get("type") == "done")
    assert done["result"]["tool"] == "replay_frozen_execution"

    rt.pause_goal(session_id=sid, checkpoint={"tool": "replay_frozen_execution", "progress": "暂停点"})
    called.clear()
    resumed = rt.apply_goal_action("resume", sid, live=False)
    assert resumed["start_work"] is True
    resume_events = list(rt.handle_chat_events(resumed["kickoff"], session_id=sid, model="rules"))
    assert "replay_frozen_execution" in [
        ev.get("name") for ev in resume_events if ev.get("type") == "tool"
    ]
    assert called == ["replay"]

    paused = rt.apply_goal_action("pause", sid, live=False)
    assert paused.get("start_work") is False


def test_kickoff_bypasses_llm_and_dispatches_replay(tmp_path: Path, monkeypatch):
    """准许后 kickoff 在默认 LLM 路由下仍真调重放；普通人说重跑仍进核对环。"""

    rt = _runtime(
        tmp_path,
        pulsar_chat_backend="llm",
        pulsar_llm_provider="grok",
        pulsar_llm_api_key="test-key",
        pulsar_llm_base_url="https://relay.example/v1",
        pulsar_llm_model="grok-4",
    )
    sid = rt.create_session(model="grok-4")["session"]["id"]
    rt._chat_session_id = sid
    start_ts = "2026-11-24T05:00:00+00:00"
    rt.propose_goal(
        "从冻结时点重放",
        session_id=sid,
        resources={"tool": "replay_frozen_execution", "needs_minutes": True},
    )
    granted = rt.apply_goal_action(
        "grant",
        sid,
        live=False,
        replay_from="custom",
        start_ts=start_ts,
    )
    assert granted["ok"] is True
    assert granted["goal"]["status"] == "running"
    kickoff = granted["kickoff"]
    assert kickoff.startswith("开始跑目标")
    assert "2026-11-24" in kickoff

    called: list[dict] = []
    llm_hits = {"n": 0}

    def stub(**kwargs):
        called.append(
            {
                "replay_from_arg": kwargs.get("replay_from"),
                "from_goal": rt._goal_replay_from(),
            }
        )
        return {"ok": True, "reply": "重放完成", "fills": []}

    def boom(_self, *_args, **_kwargs):
        llm_hits["n"] += 1
        yield {
            "type": "done",
            "result": {"tool": "", "reply": "llm", "data": None, "model": "grok-4", "trace": []},
        }

    monkeypatch.setattr(rt, "replay_frozen_execution", stub)
    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)
    monkeypatch.setattr("pulsar.runtime.chat_ready", lambda *_a, **_k: True)

    events = list(rt.handle_chat_events(kickoff, session_id=sid, model="grok-4"))
    tools = [ev.get("name") for ev in events if ev.get("type") == "tool"]
    assert "replay_frozen_execution" in tools
    assert llm_hits["n"] == 0
    assert len(called) == 1
    assert called[0]["from_goal"] == start_ts
    resources = rt.db.get_chat_goal(sid)["resources"]
    assert resources.get("replay_from") == "custom"
    assert resources.get("start_ts") == start_ts
    done = next(ev for ev in events if ev.get("type") == "done")
    assert done["result"]["tool"] == "replay_frozen_execution"

    # 普通人随口说重跑：仍进 LLM，不因目标 running 被强制规则旁路。
    called.clear()
    llm_hits["n"] = 0
    casual = list(rt.handle_chat_events("从冻结时点重跑", session_id=sid, model="grok-4"))
    assert llm_hits["n"] == 1
    assert called == []
    assert "replay_frozen_execution" not in [
        ev.get("name") for ev in casual if ev.get("type") == "tool"
    ]


def test_goal_public_custom_without_start_stays_need_start(tmp_path: Path):
    """仅有 replay_from=custom、尚无 start_ts → need_start，与 grant 拒口一致。"""

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt.propose_goal(
        "从冻结时点重放",
        session_id=sid,
        resources={"tool": "replay_frozen_execution", "replay_from": "custom"},
    )
    snap = rt.goal_public(sid)
    assert snap["status"] == "need_start"
    assert snap["summary"] == "先选重放起点，再准许"
    assert snap.get("replay_from") == "custom"
    assert not snap.get("start_ts")

    denied = rt.grant_goal(session_id=sid)
    assert denied["ok"] is False
    assert denied["reason"] == "need_start"

    freeze_ready = rt.goal_public(
        sid,
        goal={
            **rt.db.get_chat_goal(sid),
            "resources": {"tool": "replay_frozen_execution", "replay_from": "freeze"},
        },
    )
    assert freeze_ready["status"] == "start_ready"
    assert freeze_ready.get("replay_from") == "freeze"

    custom_ready = rt.goal_public(
        sid,
        goal={
            **rt.db.get_chat_goal(sid),
            "resources": {
                "tool": "replay_frozen_execution",
                "replay_from": "custom",
                "start_ts": "2026-11-24",
            },
        },
    )
    assert custom_ready["status"] == "start_ready"
    assert custom_ready.get("replay_from") == "custom"
    assert "2026-11-24" in str(custom_ready.get("start_ts"))


def test_propose_and_grant_store_replay_from(tmp_path: Path):
    from datetime import datetime, timezone

    from pulsar.runtime import _resolve_replay_start

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    cutoff = datetime(2026, 11, 13, 5, 0, tzinfo=timezone.utc)
    proposed = rt.propose_goal(
        "从冻结时点重放",
        session_id=sid,
        resources={"tool": "replay_frozen_execution"},
        replay_from="2026-11-23",
    )
    assert proposed["ok"] is True
    resources = proposed["goal"]["resources"]
    assert resources.get("start_ts")
    assert "2026-11-23" in str(resources.get("start_ts"))
    ready = rt.goal_public(sid)
    assert ready["status"] == "start_ready"
    assert ready["kind"] == "blind_replay"
    assert "蒙眼重放到现在" in ready["summary"]
    start = _resolve_replay_start(cutoff, resources.get("start_ts"), now=datetime(2026, 12, 5, 12, tzinfo=timezone.utc))
    assert start is not None
    assert start.date().isoformat() == "2026-11-23"

    early = _resolve_replay_start(
        cutoff,
        "2026-11-01",
        now=datetime(2026, 12, 5, 12, tzinfo=timezone.utc),
    )
    assert early == cutoff.astimezone(timezone.utc).replace(second=0, microsecond=0)

    granted = rt.grant_goal(session_id=sid, replay_from="custom", start_ts="2026-11-24")
    assert granted["ok"] is True
    assert granted["goal"]["resources"]["replay_from"] == "custom"
    assert "2026-11-24" in str(granted["goal"]["resources"]["start_ts"])
    assert "自 " in granted["kickoff"] or "11-24" in granted["kickoff"] or "2026-11-24" in granted["kickoff"]
    snap = rt.goal_public(sid)
    assert snap is not None
    assert snap.get("kind") == "blind_replay"
    assert snap.get("replay_from") == "custom"
    assert snap.get("start_ts")


def test_dialog_and_tool_grant_need_explicit_start(tmp_path: Path):
    """对话 / 规则 / 工具 grant 无起点 → need_start；显式 freeze 或 custom+日才过。"""

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    proposed = rt.propose_goal("蒙眼重放这一段", session_id=sid, checklist=[{"text": "重放分钟", "done": False}])
    assert proposed["ok"] is True
    assert proposed["goal"]["resources"].get("tool") == "replay_frozen_execution"
    assert rt.goal_public(sid)["status"] == "need_start"

    assert rt.grant_goal(session_id=sid)["reason"] == "need_start"
    assert rt.pulse_dispatch("grant_goal", {}, "准许", None)["reason"] == "need_start"
    denied_events = list(rt._rule_chat_events("准许"))
    ddone = next(ev for ev in denied_events if ev.get("type") == "done")
    assert ddone["result"]["tool"] == "grant_goal"
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"

    freeze = rt.grant_goal(session_id=sid, replay_from="freeze")
    assert freeze["ok"] is True
    assert freeze["goal"]["resources"]["replay_from"] == "freeze"
    assert freeze["goal"]["resources"].get("start_ts") or freeze["goal"]["resources"].get("replay_from") == "freeze"

    rt.clear_goal(session_id=sid)
    rt.propose_goal("从冻结时点重跑", session_id=sid)
    custom = rt.grant_goal(session_id=sid, replay_from="custom", start_ts="2026-11-20")
    assert custom["ok"] is True
    assert custom["goal"]["resources"]["replay_from"] == "custom"
    assert "2026-11-20" in str(custom["goal"]["resources"]["start_ts"])


def test_running_blind_without_start_marks_summary(tmp_path: Path):
    """历史 running 缺 start_ts 时摘要写出未记起点，避免看起来像没这回事。"""

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt.db.set_chat_goal(
        sid,
        {
            "text": "从冻结时点重放",
            "status": "running",
            "checklist": [],
            "checkpoint": None,
            "resources": {"tool": "replay_frozen_execution"},
            "updated": "",
        },
    )
    snap = rt.goal_public(sid)
    assert snap["status"] == "running"
    assert snap["kind"] == "blind_replay"
    assert "未记起点" in snap["summary"]
    assert not snap.get("start_ts") or snap.get("replay_from") not in {"freeze", "custom"}


def test_goal_public_non_blind_ignores_existing_freeze(tmp_path: Path):
    """库里已有冻结 + 非蒙眼立项 → 不挂 blind_replay / freeze_ts，status 仍 proposed 可准许。"""

    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt.ensure_seed_asteroids()
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_us_equity",
        "rsi14_mr",
        "us_equity",
        {"legs": [], "style": "conservative"},
        "2026-11-19T00:00:00+00:00",
    )
    assert rt._earliest_freeze_cutoff() is not None

    proposed = rt.propose_goal("开赛季优胜劣汰", session_id=sid)
    assert proposed["ok"] is True
    assert proposed["goal"]["status"] == "proposed"
    snap = rt.goal_public(sid)
    assert snap["status"] == "proposed"
    assert snap.get("kind") != "blind_replay"
    assert "freeze_ts" not in snap
    assert "cutoff_ts" not in snap
    assert "replay_from" not in snap
    assert "start_ts" not in snap
    assert snap["summary"] == "准许后才会接着跑"

    granted = rt.grant_goal(session_id=sid)
    assert granted["ok"] is True
    assert granted["goal"]["status"] == "running"
