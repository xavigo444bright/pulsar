"""Outbound skill / MCP grants for the Pulse ReAct loop."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.external_tools import (
    OutboundMcpClient,
    merge_tools,
    reserved_tool_names,
)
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


def test_mcp_transport_list_then_call_and_inject(tmp_path: Path):
    rt = _runtime(tmp_path)
    log: list[str] = []

    def transport(url: str, body: dict) -> dict:
        assert url == "http://127.0.0.1:9/mcp"
        method = body.get("method")
        log.append(str(method))
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {"protocolVersion": "2024-11-05", "capabilities": {}, "serverInfo": {"name": "fake"}},
            }
        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "result": {}}
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {
                    "tools": [
                        {
                            "name": "get_quote",
                            "description": "Fetch a quote",
                            "inputSchema": {
                                "type": "object",
                                "properties": {"symbol": {"type": "string"}},
                                "required": ["symbol"],
                            },
                        }
                    ]
                },
            }
        if method == "tools/call":
            params = body.get("params") or {}
            assert params.get("name") == "get_quote"
            return {
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {"content": [{"type": "text", "text": "ok"}], "price": 99},
            }
        raise AssertionError("unexpected method " + str(method))

    rt.external_tools.set_mcp_transport(transport)
    proposed = rt.propose_external(
        "quote_mcp",
        "mcp",
        "http://127.0.0.1:9/mcp",
        description="Local fake MCP service",
    )
    assert "get_quote" not in _active_names(rt)
    granted = rt.pulse_dispatch(
        "grant_external",
        {"external_id": proposed["external"]["id"]},
        "准许",
        None,
    )
    assert granted["ok"] is True
    assert any(t.get("name") == "get_quote" for t in granted["external"].get("mcp_tools") or [])
    assert "get_quote" in _active_names(rt)
    assert "initialize" in log and "tools/list" in log

    blocked = rt.pulse_dispatch(
        "external_call",
        {"name": "get_quote", "payload": {"symbol": "ETH"}},
        "未准许前的名字现在应已注入",
        None,
    )
    # already granted via service; call by discovered name
    assert blocked["ok"] is True
    assert blocked["data"]["price"] == 99
    assert "tools/call" in log

    by_name = rt.pulse_dispatch("get_quote", {"symbol": "ETH"}, "直接调注入名", None)
    assert by_name["ok"] is True
    assert by_name["tool"] == "get_quote"


def test_mcp_remote_error_is_visible(tmp_path: Path):
    rt = _runtime(tmp_path)

    def transport(url: str, body: dict) -> dict:
        method = body.get("method")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2024-11-05"}}
        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"tools": [{"name": "boom"}]}}
        if method == "tools/call":
            return {
                "jsonrpc": "2.0",
                "id": body["id"],
                "error": {"code": -32000, "message": "tool exploded"},
            }
        raise AssertionError(method)

    rt.external_tools.set_mcp_transport(transport)
    proposed = rt.propose_external("err_mcp", "mcp", "http://127.0.0.1:9/err")
    rt.grant_external(proposed["external"]["id"])
    result = rt.external_call("boom", {"x": 1})
    assert result["ok"] is False
    assert result["reason"] == "mcp_remote_error"
    assert result["error"]["message"] == "tool exploded"


def test_mcp_timeout_and_bad_json_reasons(tmp_path: Path):
    rt = _runtime(tmp_path)

    def boom_timeout(url: str, body: dict) -> dict:
        raise httpx.TimeoutException("timed out")

    rt.external_tools.set_mcp_transport(boom_timeout)
    proposed = rt.propose_external("slow_mcp", "mcp", "http://127.0.0.1:9/slow")
    granted = rt.grant_external(proposed["external"]["id"])
    assert granted["ok"] is True
    assert granted["external"]["mcp_discover_error"]["reason"] == "mcp_timeout"

    def bad_json(url: str, body: dict) -> dict:
        raise json.JSONDecodeError("Expecting value", "not-json", 0)

    rt.external_tools.set_mcp_transport(bad_json)
    # re-discover after swapping transport
    refreshed = rt.external_tools.refresh_mcp_tools("slow_mcp")
    assert refreshed["ok"] is False
    assert refreshed["error"]["reason"] == "mcp_bad_json"


def test_mcp_ungranted_stays_blocked_even_with_transport(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.external_tools.set_mcp_transport(
        lambda url, body: {"jsonrpc": "2.0", "id": body.get("id"), "result": {"tools": []}}
    )
    rt.propose_external("locked_mcp", "mcp", "http://127.0.0.1:9/locked")
    blocked = rt.pulse_dispatch(
        "external_call",
        {"name": "locked_mcp", "payload": {}},
        "未准许",
        None,
    )
    assert blocked["reason"] == "need_external_grant"
    assert "locked_mcp" not in _active_names(rt)


def test_mcp_loopback_http_list_and_call(tmp_path: Path):
    server = _FakeMcpServer()
    server.start()
    try:
        rt = _runtime(tmp_path)
        # real HTTP against loopback — no injected transport
        proposed = rt.propose_external(
            "loop_mcp",
            "mcp",
            server.url,
            description="Loopback MCP",
        )
        granted = rt.pulse_dispatch(
            "grant_external",
            {"external_id": proposed["external"]["id"]},
            "准许",
            None,
        )
        assert granted["ok"] is True
        names = {t["name"] for t in granted["external"].get("mcp_tools") or []}
        assert names == {"echo"}
        assert "echo" in _active_names(rt)
        result = rt.external_call("echo", {"text": "hi"})
        assert result["ok"] is True
        assert result["data"]["echo"] == "hi"
    finally:
        server.stop()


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
    assert "已准许的 MCP 服务会发现远端工具" in prompt
    assert "缺权限先报备" in prompt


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


def test_worker_cannot_call_discovered_mcp_tool(tmp_path: Path):
    rt = _runtime(tmp_path)

    def transport(url: str, body: dict) -> dict:
        method = body.get("method")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {}}
        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"tools": [{"name": "remote_echo"}]}}
        if method == "tools/call":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"ok": True}}
        raise AssertionError(method)

    rt.external_tools.set_mcp_transport(transport)
    proposed = rt.propose_external("svc", "mcp", "http://127.0.0.1:9/svc")
    rt.grant_external(proposed["external"]["id"])
    assert rt.external_tools.is_granted_name("remote_echo")
    rt._in_worker = True
    blocked = rt.pulse_dispatch("remote_echo", {"x": 1}, "子代理调远端", None)
    assert blocked["reason"] == "worker_forbidden"


def test_inbound_mcp_cannot_grant_external(tmp_path: Path):
    rt = _runtime(tmp_path)
    for name in ("grant_external", "external_call", "propose_external"):
        try:
            mcp_call(rt, name, {})
            raise AssertionError(name + " must be forbidden")
        except PermissionError:
            pass


def test_outbound_client_unit_initialize_list_call():
    methods: list[str] = []

    def transport(url: str, body: dict) -> dict:
        methods.append(str(body.get("method")))
        method = body.get("method")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2024-11-05"}}
        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "result": {}}
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {"tools": [{"name": "ping", "description": "pong"}]},
            }
        if method == "tools/call":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {"pong": True}}
        raise AssertionError(method)

    client = OutboundMcpClient(transport=transport)
    listed = client.list_tools("http://example.test/mcp")
    assert listed["ok"] is True
    assert listed["tools"][0]["name"] == "ping"
    called = client.call_tool("http://example.test/mcp", "ping", {})
    assert called["ok"] is True
    assert called["data"]["pong"] is True
    assert methods[0] == "initialize"
    assert "tools/list" in methods
    assert "tools/call" in methods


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


class _FakeMcpServer:
    """Minimal loopback JSON-RPC MCP for list → call tests."""

    def __init__(self) -> None:
        self._ready = False
        handler = self._handler()
        self._httpd = HTTPServer(("127.0.0.1", 0), handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}/mcp"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._thread.join(timeout=2)

    def _handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A003
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length)
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._write(400, {"jsonrpc": "2.0", "error": {"code": -32700, "message": "parse error"}})
                    return
                method = body.get("method")
                req_id = body.get("id")
                if method == "initialize":
                    server._ready = True
                    self._write(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "protocolVersion": "2024-11-05",
                                "capabilities": {"tools": {}},
                                "serverInfo": {"name": "loopback-fake"},
                            },
                        },
                    )
                    return
                if method == "notifications/initialized":
                    self._write(200, {"jsonrpc": "2.0", "result": {}})
                    return
                if method == "tools/list":
                    self._write(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "tools": [
                                    {
                                        "name": "echo",
                                        "description": "Echo text",
                                        "inputSchema": {
                                            "type": "object",
                                            "properties": {"text": {"type": "string"}},
                                        },
                                    }
                                ]
                            },
                        },
                    )
                    return
                if method == "tools/call":
                    params = body.get("params") or {}
                    args = params.get("arguments") or {}
                    self._write(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {"echo": args.get("text"), "ready": server._ready},
                        },
                    )
                    return
                self._write(
                    200,
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"unknown method {method}"},
                    },
                )

            def _write(self, status: int, payload: dict) -> None:
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler
