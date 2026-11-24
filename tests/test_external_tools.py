"""Outbound skill / MCP grants for the Pulse ReAct loop."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.external_tools import merge_tools, reserved_tool_names
from pulsar.agents.pulse import TOOLS, PulseAgent
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.mcp_server import FORBIDDEN, mcp_call
from pulsar.runtime import build_runtime


def test_ungranted_external_stays_off_tool_list_and_blocked(tmp_path: Path):
    rt = _runtime(tmp_path)
    names = _active_names(rt)
    assert "demo_skill" not in names
    proposed = rt.pulse_dispatch(
        "propose_external",
        {
            "name": "demo_skill",
            "kind": "skill",
            "entry": "demo_runner",
            "description": "Echo fixture skill",
        },
        "需要外部能力",
        None,
    )
    assert proposed["ok"] is True
    assert proposed.get("ask_user") is True
    assert "demo_skill" not in _active_names(rt)
    blocked = rt.pulse_dispatch(
        "external_call",
        {"name": "demo_skill", "payload": {"q": 1}},
        "直接调用",
        None,
    )
    assert blocked["reason"] == "need_external_grant"
    assert rt.pulse_dispatch("demo_skill", {"payload": {"q": 1}}, "冒充", None)["reason"] == "unknown_tool"


def test_grant_then_react_loop_calls_injected_skill(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    seen: list[dict] = []

    def runner(payload: dict) -> dict:
        seen.append(payload)
        return {"ok": True, "echo": payload}

    rt.external_tools.register_skill_runner("demo_runner", runner)
    proposed = rt.propose_external(
        "demo_skill",
        "skill",
        "demo_runner",
        description="Echo fixture skill",
    )
    assert proposed["ask_user"] is True
    external_id = proposed["external"]["id"]
    denied = rt.pulse_dispatch("grant_external", {"external_id": external_id}, "开工", None)
    assert denied["reason"] == "grant_requires_explicit_user_request"
    granted = rt.pulse_dispatch(
        "grant_external",
        {"external_id": external_id},
        "准许这个外部能力",
        None,
    )
    assert granted["ok"] is True
    assert "demo_skill" in _active_names(rt)

    script = [
        _tool("demo_skill", {"payload": {"hello": "world"}}),
        _text("外部能力返回了。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("用已准许的外部能力查一下"))
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "外部能力返回了。"
    tool_names = [event["name"] for event in events if event["type"] == "tool"]
    assert tool_names == ["demo_skill"]
    assert seen == [{"hello": "world"}]


def test_same_permission_does_not_repropose(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.external_tools.register_skill_runner("demo_runner", lambda payload: {"ok": True, "data": payload})
    first = rt.propose_external(
        "demo_skill",
        "skill",
        "demo_runner",
        permission="lookup_demo",
    )
    assert first.get("ask_user") is True
    rt.grant_external(first["external"]["id"])
    again = rt.propose_external(
        "demo_skill",
        "skill",
        "demo_runner",
        permission="lookup_demo",
    )
    assert again.get("already_granted") is True
    assert again.get("ask_user") is not True
    other_name = rt.propose_external(
        "demo_skill_alias",
        "skill",
        "demo_runner",
        permission="lookup_demo",
    )
    assert other_name.get("already_granted") is True


def test_mcp_outbound_uses_injected_client(tmp_path: Path):
    rt = _runtime(tmp_path)
    calls: list[tuple[str, str, dict]] = []

    def fake_mcp(url: str, tool_name: str, arguments: dict) -> dict:
        calls.append((url, tool_name, arguments))
        return {"ok": True, "data": {"price": 42}}

    rt.external_tools.set_mcp_client(fake_mcp)
    proposed = rt.propose_external(
        "quote_probe",
        "mcp",
        "https://example.test/mcp",
        description="Fake MCP quote tool",
    )
    rt.pulse_dispatch(
        "grant_external",
        {"external_id": proposed["external"]["id"]},
        "准许",
        None,
    )
    result = rt.pulse_dispatch(
        "external_call",
        {"name": "quote_probe", "payload": {"symbol": "BTC"}},
        "调用",
        None,
    )
    assert result["ok"] is True
    assert result["data"]["price"] == 42
    assert calls == [("https://example.test/mcp", "quote_probe", {"symbol": "BTC"})]


def test_simple_tool_loop_without_agenda(monkeypatch, tmp_path: Path):
    script = [
        _tool("overview", {}),
        _text("账本还在。"),
    ]
    _install(monkeypatch, script)
    events = list(_agent(tmp_path).converse_events("看一眼总览就好"))
    assert events[-1]["result"]["reply"] == "账本还在。"
    assert events[-1]["result"].get("agenda") is None
    names = [event["name"] for event in events if event["type"] == "tool"]
    assert names == ["overview"]


def test_system_prompt_makes_agenda_optional(tmp_path: Path):
    prompt = _agent(tmp_path)._system(None, [], None, [])
    assert "先 submit_agenda" not in prompt
    assert "简单问答不要强制先交计划" in prompt
    assert "每一句先自己判断" in prompt
    assert "propose_external" in prompt


def test_agenda_and_inbound_mcp_keep_external_grants_off_limits():
    parsed, err = accept_agenda({"steps": [{"tool": "propose_external"}, {"tool": "external_call"}]})
    assert err is None
    parsed, err = accept_agenda({"steps": [{"tool": "grant_external"}]})
    assert err == "agenda_tool_forbidden"
    for name in ("grant_external", "external_call", "propose_external"):
        assert name in FORBIDDEN
    reserved = reserved_tool_names(TOOLS)
    assert "propose_external" in reserved
    merged = merge_tools(TOOLS, [])
    assert reserved_tool_names(merged) == reserved


def test_worker_cannot_grant_or_call_external(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt._in_worker = True
    proposed = rt.pulse_dispatch(
        "propose_external",
        {"name": "demo_skill", "kind": "skill", "entry": "demo_runner"},
        "报备",
        None,
    )
    assert proposed["reason"] == "worker_forbidden"
    assert (
        rt.pulse_dispatch("grant_external", {}, "准许", None)["reason"] == "worker_forbidden"
    )
    assert (
        rt.pulse_dispatch("external_call", {"name": "x"}, "调用", None)["reason"]
        == "worker_forbidden"
    )


def test_worker_cannot_call_granted_external_by_name(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.external_tools.register_skill_runner(
        "demo_runner",
        lambda payload: {"ok": True, "echo": payload},
    )
    proposed = rt.propose_external(
        "demo_skill",
        "skill",
        "demo_runner",
        description="Echo fixture skill",
    )
    granted = rt.pulse_dispatch(
        "grant_external",
        {"external_id": proposed["external"]["id"]},
        "准许这个外部能力",
        None,
    )
    assert granted["ok"] is True
    assert rt.external_tools.is_granted_name("demo_skill")
    rt._in_worker = True
    blocked = rt.pulse_dispatch("demo_skill", {"payload": {"hi": 1}}, "子代理直调", None)
    assert blocked["reason"] == "worker_forbidden"
    assert blocked["tool"] == "demo_skill"


def test_inbound_mcp_cannot_grant_external(tmp_path: Path):
    rt = _runtime(tmp_path)
    for name in ("grant_external", "external_call", "propose_external"):
        try:
            mcp_call(rt, name, {})
            raise AssertionError(name + " must be forbidden")
        except PermissionError:
            pass


def _runtime(tmp_path: Path, **extra):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _endpoint() -> LlmEndpoint:
    return LlmEndpoint("compatible", "https://api.x.ai/v1", "test-key", "grok-4.6", "Grok")


def _agent(tmp_path: Path, **extra) -> PulseAgent:
    return PulseAgent(_runtime(tmp_path, **extra), _endpoint())


def _active_names(rt) -> set[str]:
    agent = PulseAgent(rt, _endpoint())
    return {
        str((item.get("function") or {}).get("name") or "")
        for item in agent._active_tools()
    }


def _tool(name: str, arguments: dict) -> list[str]:
    payload = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": name,
                            "function": {
                                "name": name,
                                "arguments": json.dumps(arguments, ensure_ascii=False),
                            },
                        }
                    ]
                }
            }
        ]
    }
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _text(text: str) -> list[str]:
    payload = {"choices": [{"delta": {"content": text}}]}
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _install(monkeypatch, script: list[list[str]], seen: list[str] | None = None) -> None:
    queue = list(script)

    class FakeStream:
        def __init__(self, lines: list[str]):
            self.status_code = 200
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            if seen is not None:
                for message in json["messages"]:
                    if message.get("role") == "tool":
                        seen.append(str(message.get("content") or ""))
            if not queue:
                raise AssertionError("script ran out")
            return FakeStream(queue.pop(0))

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
