"""工具环防空转：只催计划、同参重复 → 停住记 pending，不进本地规则。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pulsar.agents.pulse import IDLE_EMPTY_LIMIT, IDLE_REPEAT_LIMIT, PulseAgent
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.runtime import build_runtime


HOST = "https://relay.example/v1"


def test_idle_limits_are_small_and_fixed():
    assert IDLE_EMPTY_LIMIT == 3
    assert IDLE_REPEAT_LIMIT == 3


def test_agenda_nudge_idle_stops_after_limit(monkeypatch, tmp_path: Path):
    """连续只催计划不调工具，到阈值停住，文案走空转。"""

    script = [
        _tool("submit_agenda", {"steps": [{"tool": "overview", "detail": "看账"}]}),
        *[_text("先停一下") for _ in range(IDLE_EMPTY_LIMIT)],
    ]
    _install(monkeypatch, script)
    with pytest.raises(RuntimeError, match="empty_model_reply"):
        list(_agent(tmp_path).converse_events("看总览"))


def test_agenda_single_nudge_still_allowed(monkeypatch, tmp_path: Path):
    script = [
        _tool("submit_agenda", {"steps": [{"tool": "overview", "detail": "看账"}]}),
        _text("先停一下"),
        _tool("overview", {}),
        _text("看完了。"),
    ]
    _install(monkeypatch, script)
    events = list(_agent(tmp_path).converse_events("看总览"))
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "看完了。"


def test_repeated_same_tool_args_stops(monkeypatch, tmp_path: Path):
    """同工具同参连续无进展，到阈值停住。"""

    script = [_tool("overview", {}) for _ in range(IDLE_REPEAT_LIMIT)]
    _install(monkeypatch, script)
    with pytest.raises(RuntimeError, match="repeated_idle"):
        list(_agent(tmp_path, pulsar_pulse_max_rounds=8).converse_events("看总览"))


def test_repeated_idle_copy_keeps_pending_without_rules(tmp_path: Path, monkeypatch):
    def boom(_self, *_args, **_kwargs):
        raise RuntimeError("repeated_idle")

    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)
    rt = _runtime_llm(tmp_path)
    calls = {"propose": 0, "advance": 0}

    def propose(*_a, **_k):
        calls["propose"] += 1
        return {"ok": False}

    def advance(*_a, **_k):
        calls["advance"] += 1
        return {"ok": False, "fills": []}

    rt.propose_self_improve = propose
    rt.advance_second_sandbox = advance
    sid = rt.create_session(model="grok-4")["session"]["id"]
    text = "这句话重复空转了"
    chat = rt.handle_chat(text, session_id=sid, model="grok-4")
    assert chat["reply"] == "这句话跑不动了：重复空转。"
    assert "模型没连上" not in chat["reply"]
    assert "本地规则" not in chat["reply"]
    assert chat["tool"] == ""
    assert rt.db.get_chat_session(sid)["pending"] == text
    assert calls == {"propose": 0, "advance": 0}


def test_empty_idle_stream_fail_then_done(tmp_path: Path, monkeypatch):
    def boom(_self, *_args, **_kwargs):
        raise RuntimeError("empty_model_reply")

    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)
    rt = _runtime_llm(tmp_path)
    events = list(rt.handle_chat_events("空转流式", model="grok-4"))
    kinds = [ev.get("type") for ev in events]
    assert "fail" in kinds
    assert kinds.index("fail") < kinds.index("done")
    fail = next(ev for ev in events if ev.get("type") == "fail")
    assert fail["text"] == "这句话跑不动了：空转。"
    assert "模型没连上" not in fail["text"]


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


def _runtime_llm(tmp_path: Path, **extra):
    fields = {
        "pulsar_db_path": tmp_path / "p.db",
        "pulsar_data_dir": tmp_path,
        "pulsar_chat_backend": "llm",
        "pulsar_llm_provider": "grok",
        "pulsar_llm_api_key": "test-key",
        "pulsar_llm_base_url": HOST,
        "pulsar_llm_model": "grok-4",
        "pulsar_sentiment": False,
        "pulsar_remote_tape": False,
        "ibkr_enabled": False,
        "pulsar_fx_usd_cny": 7.25,
    }
    fields.update(extra)
    settings = Settings(**fields)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _endpoint() -> LlmEndpoint:
    return LlmEndpoint("compatible", "https://api.x.ai/v1", "test-key", "grok-4.6", "Grok")


def _agent(tmp_path: Path, **extra) -> PulseAgent:
    return PulseAgent(_runtime(tmp_path, **extra), _endpoint())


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

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            if not queue:
                raise AssertionError("script exhausted")
            lines = queue.pop(0)
            if seen is not None and json and isinstance(json, dict):
                for msg in json.get("messages") or []:
                    if msg.get("role") == "tool":
                        seen.append(str(msg.get("content") or ""))
            return FakeStream(lines)

    monkeypatch.setattr("pulsar.agents.pulse.httpx.Client", FakeClient)
