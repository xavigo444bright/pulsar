"""长任务流式进度：progress / stall / fail，不回退本地规则。"""

from __future__ import annotations

import time
from pathlib import Path

import httpx

from pulsar.agents.pulse import STALL_AFTER_SECONDS, iter_tool_heartbeats
from pulsar.config import Settings
from pulsar.runtime import build_runtime

HOST = "https://relay.example/v1"


def _runtime(tmp_path: Path, **extra):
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


def _install_timeout(monkeypatch):
    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            raise httpx.ConnectTimeout("timed out")

        def post(self, url, headers=None, json=None):  # noqa: A002
            raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr("pulsar.agents.pulse.httpx.Client", Client)


def test_iter_tool_heartbeats_emits_progress_then_result():
    seen: list[str] = []

    def run(on_progress):
        on_progress("第一步")
        on_progress("第二步")
        seen.append("ran")
        return {"ok": True}

    events = list(iter_tool_heartbeats(run, tool="demo", stall_after=30.0))
    assert [ev["type"] for ev in events] == ["progress", "progress", "_result"]
    assert events[0]["tool"] == "demo"
    assert events[0]["text"] == "第一步"
    assert events[1]["text"] == "第二步"
    assert events[2]["data"] == {"ok": True}
    assert seen == ["ran"]


def test_iter_tool_heartbeats_emits_stall_when_quiet(monkeypatch):
    monkeypatch.setattr("pulsar.agents.pulse.STALL_AFTER_SECONDS", 0.6)

    def run(on_progress):
        time.sleep(1.4)
        on_progress("终于有了")
        return "done"

    kinds = [ev["type"] for ev in iter_tool_heartbeats(run, tool="slow", stall_after=0.6)]
    assert "stall" in kinds
    assert kinds[-2:] == ["progress", "_result"]
    assert kinds.count("stall") >= 1


def _assert_fail_then_done_without_echo_thought(events: list[dict]) -> tuple[dict, dict]:
    kinds = [ev.get("type") for ev in events]
    assert "fail" in kinds
    assert "done" in kinds
    fail_i = kinds.index("fail")
    done_i = kinds.index("done")
    assert fail_i < done_i
    fail = events[fail_i]
    done = events[done_i]
    between = events[fail_i + 1 : done_i]
    assert not any(
        ev.get("type") == "thought" and str(ev.get("text") or "").strip() == str(fail.get("text") or "").strip()
        for ev in between
    )
    assert done["result"]["reply"] == fail["text"]
    assert "本地规则" not in fail["text"]
    assert "本地规则" not in str(done["result"]["reply"] or "")
    return fail, done


def test_disconnect_stream_yields_fail_before_done(tmp_path: Path, monkeypatch):
    _install_timeout(monkeypatch)
    rt = _runtime(tmp_path)
    events = list(rt.handle_chat_events("看一下", model="grok-4"))
    fail, done = _assert_fail_then_done_without_echo_thought(events)
    assert "超时" in fail["text"]
    assert "没有执行" in fail["text"]
    assert done["result"]["tool"] == ""
    assert done["result"]["trace"] == [{"kind": "thought", "text": fail["text"]}]


def test_tool_loop_fail_does_not_fall_back_to_rules(tmp_path: Path, monkeypatch):
    def boom(_self, *_args, **_kwargs):
        raise RuntimeError("tool_loop_exceeded")

    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)
    rt = _runtime(tmp_path)
    called = {"propose": 0}

    def propose(*_a, **_k):
        called["propose"] += 1
        return {"ok": False}

    rt.propose_self_improve = propose
    events = list(rt.handle_chat_events("唤醒递归自我改进", model="grok-4"))
    fail, done = _assert_fail_then_done_without_echo_thought(events)
    assert fail["text"] == "这句话跑不动了：轮次用尽。"
    assert done["result"]["tool"] == ""
    assert called["propose"] == 0


def test_long_tool_progress_streams_via_fake_dispatch(tmp_path: Path, monkeypatch):
    """长工具走心跳框架时，假 on_progress 文案会冒成 progress 事件。"""

    from pulsar.agents.pulse import LONG_TOOLS, PulseAgent
    from pulsar.llm import LlmEndpoint

    # 挑不进思考链拦网的长工具，只测心跳框架。
    tool = "start_research"
    assert tool in LONG_TOOLS
    notes: list[str] = []

    def fake_dispatch(_self, name, args, user_text, asteroid_id, on_progress=None):
        assert name == tool
        if on_progress is not None:
            on_progress("假进度一")
            notes.append("假进度一")
            on_progress("假进度二")
            notes.append("假进度二")
        return {"ok": True, "tool": name}

    monkeypatch.setattr("pulsar.runtime.Runtime.pulse_dispatch", fake_dispatch)

    payload = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "c1",
                            "function": {"name": tool, "arguments": "{}"},
                        }
                    ]
                }
            }
        ]
    }
    first = ["data: " + __import__("json").dumps(payload, ensure_ascii=False), "data: [DONE]"]
    second = [
        'data: {"choices":[{"delta":{"content":"做完了。"}}]}',
        "data: [DONE]",
    ]
    queue = [first, second]

    class FakeStream:
        def __init__(self, lines):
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
            return FakeStream(queue.pop(0))

    monkeypatch.setattr("pulsar.agents.pulse.httpx.Client", FakeClient)
    rt = _runtime(tmp_path, pulsar_chat_backend="rules")
    agent = PulseAgent(rt, LlmEndpoint("compatible", HOST, "test-key", "grok-4", "Grok"))
    events = list(agent.converse_events("跑长工具"))
    kinds = [ev.get("type") for ev in events]
    assert "progress" in kinds
    progress = [ev for ev in events if ev.get("type") == "progress"]
    assert progress[0]["tool"] == tool
    assert progress[0]["text"] == "假进度一"
    assert progress[1]["text"] == "假进度二"
    assert notes == ["假进度一", "假进度二"]
    assert kinds.index("tool") < kinds.index("progress")
    assert STALL_AFTER_SECONDS >= 1.0
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "做完了。"
