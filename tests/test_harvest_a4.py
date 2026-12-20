from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.coaching import extract_forgets, extract_lessons
from pulsar.agents.compress import live_chars
from pulsar.agents.context_loop import manage, pressure_of, prompt_line
from pulsar.agents.pulse import PulseAgent
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.mcp_server import mcp_call
from pulsar.runtime import build_runtime


PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c089"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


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


def test_extract_lessons_from_correction_and_praise():
    hits = extract_lessons("回测必须计入佣金，不要混 RKLB")
    assert hits and hits[0]["kind"] == "constraint"
    assert "佣金" in hits[0]["body"]
    praised = extract_lessons("对了", "回测要过诚实清单，对照现任冠军。")
    assert praised and praised[0]["kind"] == "process"
    assert "诚实清单" in praised[0]["body"]
    assert extract_lessons("为什么没晋升") == []
    assert extract_lessons("开始研究") == []
    assert extract_forgets("忘掉不要混 RKLB") == ["不要混 RKLB"]


def test_harvest_pins_debug_talk_and_retires_on_forget(tmp_path: Path):
    rt = _runtime(tmp_path)
    first = rt.harvest_coaching("回测必须计入佣金，不要混 RKLB")
    assert first["ok"] is True
    assert first["pinned"]
    pinned = rt.db.list_coaching(status="pinned")
    assert any("佣金" in str(row.get("body")) for row in pinned)
    agent = PulseAgent(rt, LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"))
    prompt = agent._system(None, [], None, pinned)
    assert "佣金必须计入" in prompt or "不要混 RKLB" in prompt
    assert "不是单独管理页" in prompt
    forgotten = rt.harvest_coaching("忘掉不要混 RKLB")
    assert forgotten["retired"]
    left = rt.db.list_coaching(status="pinned")
    assert not any("RKLB" in str(row.get("body")) for row in left)


def test_handle_chat_harvests_without_remember(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.handle_chat("每次都要先过诚实清单")
    pinned = rt.db.list_coaching(status="pinned")
    assert any("诚实清单" in str(row.get("body")) for row in pinned)
    rt.handle_chat("为什么没晋升")
    assert len(rt.db.list_coaching(status="pinned")) == 1
    taught = rt.handle_chat("回测必须计入佣金，不要混 RKLB")
    assert taught["tool"] != "backtest_asteroid"
    assert any("佣金" in str(row.get("body")) for row in rt.db.list_coaching(status="pinned"))


def test_context_loop_yields_and_marks_pressure():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "tool", "content": "旧工具结果" * 80},
        {"role": "tool", "content": "最新结果"},
        {"role": "user", "content": "继续"},
    ]
    ctx = manage(messages, 120)
    assert pressure_of(ctx["before"], 120) in {"tight", "full"}
    assert ctx["yielded"] + ctx["folded"] >= 1
    assert ctx["used"] < ctx["before"]
    assert live_chars(messages) == ctx["used"]
    line = prompt_line(ctx)
    assert "上下文容量" in line
    assert ctx["pressure_zh"] in line


def test_converse_done_includes_context(monkeypatch, tmp_path: Path):
    lines = [
        "data: " + __import__("json").dumps(
            {"choices": [{"delta": {"content": "这是缺口，不编 K 线。"}}]},
            ensure_ascii=False,
        ),
        "data: [DONE]",
    ]

    class FakeStream:
        def __init__(self, payload):
            self.status_code = 200
            self._lines = payload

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
            return FakeStream(lines)

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    agent = PulseAgent(
        _runtime(tmp_path),
        LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"),
    )
    events = list(agent.converse_events("风控"))
    assert events[-1]["type"] == "done"
    ctx = events[-1]["result"]["context"]
    assert "budget" in ctx
    assert ctx["pressure"] in {"ok", "tight", "full"}


def test_spawn_worker_cannot_grant_or_nest(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt._in_worker = True
    denied = rt.pulse_dispatch("grant_capabilities", {}, "准许写工作区", None)
    assert denied["reason"] == "worker_forbidden"
    season = rt.pulse_dispatch("run_family_season", {}, "开赛", None)
    assert season["reason"] == "worker_forbidden"
    rt._in_worker = False
    rt._worker_depth = 1
    nested = rt.pulse_dispatch("spawn_worker", {"kind": "verify", "goal": "看首页"}, "派工人", None)
    assert nested["reason"] == "nested_worker"


def test_verify_page_local_and_remote_network(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)

    class FakeResp:
        status_code = 200
        text = "<html><title>脉冲 Pulse</title><body>有事直接问 Pulsar</body></html>"
        url = "http://127.0.0.1:8000/"

    class FakeClient:
        def __init__(self, timeout=None, follow_redirects=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, headers=None):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    local = rt.pulse_dispatch(
        "verify_page",
        {"url": "http://127.0.0.1:8000/", "expect": "Pulsar"},
        "验页面",
        None,
    )
    assert local["ok"] is True
    assert local["local"] is True
    remote = rt.pulse_dispatch(
        "verify_page",
        {"url": "https://example.com/rsi"},
        "验外网",
        None,
    )
    assert remote["reason"] == "need_network"


def test_plugin_grant_and_workspace_image(tmp_path: Path):
    rt = _runtime(tmp_path)
    work = tmp_path / "workspace"
    work.mkdir(parents=True, exist_ok=True)
    (work / "echo.py").write_text(
        "import json,sys\nprint(json.dumps({'echo': json.load(sys.stdin)}))\n",
        encoding="utf-8",
    )
    (work / "dot.png").write_bytes(PNG)
    proposed = rt.pulse_dispatch(
        "propose_plugin",
        {"name": "echo", "command": "echo.py"},
        "报备插件",
        None,
    )
    assert proposed["ok"] is True
    plugin_id = proposed["plugin"]["id"]
    blocked = rt.pulse_dispatch("grant_plugin", {"plugin_id": plugin_id}, "开工", None)
    assert blocked["reason"] == "grant_requires_explicit_user_request"
    called = rt.pulse_dispatch("plugin_call", {"plugin_id": plugin_id, "payload": {"hi": 1}}, "跑", None)
    assert called["reason"] == "need_plugin_grant"
    granted = rt.pulse_dispatch("grant_plugin", {"plugin_id": plugin_id}, "准许这个插件", None)
    assert granted["ok"] is True
    ran = rt.pulse_dispatch(
        "plugin_call",
        {"plugin_id": plugin_id, "payload": {"hi": 1}},
        "跑插件",
        None,
    )
    assert ran["ok"] is True
    assert ran["data"]["echo"]["hi"] == 1
    img = rt.pulse_dispatch("read_image", {"path": "dot.png", "attach": True}, "看图", None)
    assert img["ok"] is True
    assert img["attach"] is True
    assert str(img["data_url"]).startswith("data:image/png;base64,")
    repo_img = rt.pulse_dispatch("read_image", {"path": "src/pulsar/risk/limits.py"}, "看核", None)
    assert repo_img["ok"] is False


def test_mcp_cannot_spawn_or_grant_plugin(tmp_path: Path):
    rt = _runtime(tmp_path)
    for name in ("spawn_worker", "plugin_call", "grant_plugin"):
        try:
            mcp_call(rt, name, {})
            raise AssertionError(name + " must be forbidden")
        except PermissionError:
            pass


def test_agenda_allows_worker_and_verify_forbids_grant_plugin():
    parsed, err = accept_agenda(
        {
            "goal": "核对页面",
            "steps": [{"tool": "spawn_worker"}, {"tool": "verify_page"}],
        }
    )
    assert err is None
    parsed, err = accept_agenda({"steps": [{"tool": "grant_plugin"}]})
    assert err == "agenda_tool_forbidden"


def test_home_has_no_coaching_manager(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert 'id="pulse-model"' in home.text
    assert 'id="pulse-context"' not in home.text
    assert 'id="pulse-self-improve"' not in home.text
    assert 'id="pulse-quote-stream"' not in home.text
    assert 'id="pulse-membership"' not in home.text
    assert 'class="pulse-suggestions"' in home.text
    assert "self-improve-card" in home.text
    assert "pulse-context-notice" in home.text
    assert 'id="pulse-session-search"' in home.text
    assert 'id="pulse-memory"' not in home.text
    assert 'id="pulse-memory-filters"' not in home.text
