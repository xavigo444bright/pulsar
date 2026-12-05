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

    rt.grant_goal(session_id=sid)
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
    granted = rt.pulse_dispatch("grant_goal", {}, "准许", None)
    assert granted["ok"] is True
    assert granted["goal"]["status"] == "running"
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
    rt.grant_goal(session_id=sid)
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
    rt.grant_goal(session_id=sid)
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
    rt.grant_goal(session_id=sid)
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
    assert rt.db.get_chat_goal(sid)["status"] == "proposed"

    granted = list(rt._rule_chat_events("准许"))
    gdone = next(event for event in granted if event.get("type") == "done")
    assert gdone["result"]["tool"] == "grant_goal"
    assert rt.db.get_chat_goal(sid)["status"] == "running"

    called: list[str] = []

    def stub(**_kwargs):
        called.append("replay")
        return {"ok": True, "reply": "ok", "fills": []}

    monkeypatch.setattr(rt, "replay_frozen_execution", stub)
    replayed = list(rt._rule_chat_events("从冻结时点重跑"))
    rdone = next(event for event in replayed if event.get("type") == "done")
    assert rdone["result"]["tool"] == "replay_frozen_execution"
    assert called == ["replay"]

    rt.pause_goal(session_id=sid, checkpoint={"tool": "replay_frozen_execution", "progress": "暂停点"})
    continued = list(rt._rule_chat_events("继续"))
    cdone = next(event for event in continued if event.get("type") == "done")
    assert cdone["result"]["tool"] == "resume_goal"
    assert rt.db.get_chat_goal(sid)["status"] == "running"


def test_grant_goal_does_not_enable_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    rt.propose_goal("长重放", session_id=sid)
    live_before = rt.settings.live_enabled()
    kill_before = rt._kill_public()
    out = rt.grant_goal(session_id=sid)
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
    rt.propose_goal("从冻结时点重放分钟", session_id=sid)
    snap = rt.goal_public(sid)
    assert snap["id"] == sid
    assert snap["status"] == "proposed"
    assert snap["title"] == "从冻结时点重放分钟"
    assert snap["goal"] == snap["title"]
    assert snap["summary"] == "准许后才会接着跑"
    assert "live" not in snap
    ov = rt.overview(session_id=sid)
    assert ov["session_goal"]["status"] == "proposed"
    assert ov["live_enabled"] is False
    session = rt.get_session(sid)
    assert session["session_goal"]["status"] == "proposed"

    rt.grant_goal(session_id=sid)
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
    assert goals[0]["status"] == "proposed"
    assert goals[0]["id"] == sid
    done = next(ev for ev in events if ev.get("type") == "done")
    assert done["result"]["goal"]["status"] == "proposed"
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

    granted = client.post(f"/v1/sessions/{sid}/goal/grant", json={"live": False})
    assert granted.status_code == 200
    body = granted.json()
    assert body["ok"] is True
    assert body["live"] is False
    assert body["goal"]["status"] == "running"
    assert body["session_goal"]["status"] == "running"
    assert rt.settings.live_enabled() is False

    rt._chat_session_id = sid
    allowed = rt.pulse_dispatch("replay_frozen_execution", {}, "重放", None)
    assert allowed.get("reason") != "goal_not_running"

    paused = client.post(f"/v1/sessions/{sid}/goal/pause", json={"live": False})
    assert paused.json()["goal"]["status"] == "paused"
    resumed = client.post(f"/v1/sessions/{sid}/goal/resume", json={"live": False})
    assert resumed.json()["goal"]["status"] == "running"
    cleared = client.post(f"/v1/sessions/{sid}/goal/clear", json={"live": False})
    assert cleared.json()["goal"]["status"] == "cleared"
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
    assert "setPulseGoal" in html
    assert "/goal/" in html
    assert 'live: false' in html or '"live": false' in html or "live:false" in html
    assert "准许" in html
    assert 'html[data-mode="spinning"] #pulse-goal' in html
