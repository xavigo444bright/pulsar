import json
from pathlib import Path

import httpx

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.pulse import PulseAgent
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.runtime import build_runtime


def test_agenda_rejects_live_kill_and_overlong_plans():
    parsed, err = accept_agenda({"steps": [{"tool": "trip_kill"}]})
    assert parsed is None
    assert err == "agenda_tool_forbidden"
    parsed, err = accept_agenda({"steps": [{"tool": "grant_self_improve"}]})
    assert err is None
    parsed, err = accept_agenda({"steps": []})
    assert err == "empty_agenda"
    parsed, err = accept_agenda({"steps": [{"tool": "overview"}] * 9})
    assert err is None
    parsed, err = accept_agenda({"steps": [{"tool": "overview"}] * 25})
    assert err == "agenda_too_long"
    parsed, err = accept_agenda(
        {"goal": "对照 RSI(14)", "steps": [{"tool": "backtest_asteroid", "detail": "这颗星"}]}
    )
    assert err is None
    assert parsed["steps"][0]["status"] == "pending"


def test_agenda_runs_past_four_tool_rounds(monkeypatch, tmp_path: Path):
    steps = [
        {"tool": "overview"},
        {"tool": "risk_status"},
        {"tool": "list_asteroids"},
        {"tool": "search_archive", "detail": "失败原因"},
        {"tool": "remember", "detail": "记下这轮"},
    ]
    script = [
        _tool("submit_agenda", {"goal": "对照 RSI(14)", "steps": steps}),
        _tool("overview", {}),
        _tool("risk_status", {}),
        _tool("list_asteroids", {}),
        _tool("search_archive", {"reason": "时段留出未击败 RSI(14)"}),
        _tool("remember", {"title": "这轮", "body": "对照过 RSI(14)"}),
        _text("议程做完了。"),
    ]
    _install(monkeypatch, script)
    events = list(_agent(tmp_path).converse_events("研究这颗星"))
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "议程做完了。"
    names = [event["name"] for event in events if event["type"] == "tool"]
    assert names == [
        "submit_agenda",
        "overview",
        "risk_status",
        "list_asteroids",
        "search_archive",
        "remember",
    ]
    assert pending(events[-1]["result"]["agenda"]) == 0


def test_chat_without_agenda_still_stops_at_four_rounds(monkeypatch, tmp_path: Path):
    # 换工具避免先撞上同参重复空转；无议程时仍按轮次上限停。
    names = ["overview", "risk_status", "list_asteroids", "search_archive"]
    script = [_tool(name, {}) for name in names]
    _install(monkeypatch, script)
    try:
        list(_agent(tmp_path, pulsar_pulse_max_rounds=4).converse_events("看一下总览"))
    except RuntimeError as exc:
        assert "tool_loop_exceeded" in str(exc)
    else:
        raise AssertionError("four rounds should still stop a chat with no agenda")


def test_agenda_blocks_a_tool_that_skips_the_line(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    before = rt.db.fetchone("SELECT COUNT(*) AS n FROM orders")["n"]
    seen: list[str] = []
    script = [
        _tool(
            "submit_agenda",
            {"steps": [{"tool": "overview"}, {"tool": "risk_status"}]},
        ),
        _tool("start_research", {"asteroid_id": "ast_rsi14_slope_crypto_spot"}),
        _tool("overview", {}),
        _tool("risk_status", {}),
        _text("按顺序做完了。"),
    ]
    _install(monkeypatch, script, seen)
    events = list(PulseAgent(rt, _endpoint()).converse_events("先看总览再看风控"))
    assert events[-1]["result"]["reply"] == "按顺序做完了。"
    assert any("agenda_next" in blob for blob in seen)
    after = rt.db.fetchone("SELECT COUNT(*) AS n FROM orders")["n"]
    assert after == before


def test_agenda_nudges_when_the_model_stops_early(monkeypatch, tmp_path: Path):
    script = [
        _tool("submit_agenda", {"steps": [{"tool": "overview", "detail": "看账"}]}),
        _text("先停一下"),
        _tool("overview", {}),
        _text("看完了。"),
    ]
    _install(monkeypatch, script)
    events = list(_agent(tmp_path).converse_events("看总览"))
    assert events[-1]["result"]["reply"] == "看完了。"
    assert any(event["type"] == "tool" and event["name"] == "overview" for event in events)
    assert any(event["type"] == "thought" and "overview" in event["text"] for event in events)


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


def pending(agenda: dict) -> int:
    return sum(1 for step in agenda["steps"] if step["status"] == "pending")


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
