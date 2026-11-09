from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.coaching import prompt_lines
from pulsar.agents.pulse import PulseAgent
from pulsar.agents.workspace import write_repo
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.mcp_server import mcp_call
from pulsar.research.honesty import audit_metrics
from pulsar.runtime import build_runtime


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


def test_coaching_pin_loads_into_system_prompt(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_coaching("constraint", "佣金必须计入，不要混 RKLB")
    cid = proposed["coaching"]["id"]
    agent = PulseAgent(rt, LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"))
    before = agent._system(None, [], None, rt.db.list_coaching(status="pinned"))
    assert "佣金必须计入" not in before
    rt.pin_coaching(cid)
    pinned = rt.db.list_coaching(status="pinned")
    assert any("RKLB" in str(row.get("body")) for row in pinned)
    after = agent._system(None, [], None, pinned)
    assert "佣金必须计入" in after
    assert "钉住的调教" in after
    rt.retire_coaching(cid)
    retired = agent._system(None, [], None, rt.db.list_coaching(status="pinned"))
    assert "佣金必须计入" not in retired


def test_remember_also_pins_preference_coaching(tmp_path: Path):
    rt = _runtime(tmp_path)
    out = rt.remember("口味", "只讲简体中文")
    assert out["ok"] is True
    assert out["coaching"]["kind"] == "preference"
    assert out["coaching"]["status"] == "pinned"


def test_search_archive_finds_coaching_and_sessions(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.propose_coaching("process", "回测要过诚实清单")
    rt.pin_coaching(rt.db.list_coaching(limit=1)[0]["id"])
    rt.create_session(title="对照 RSI(14) 的赛季", model="rules")
    found = rt.search_archive(q="诚实清单")
    assert found["ok"] is True
    assert any("诚实清单" in str(row.get("body")) for row in found["coaching"])
    sessions = rt.search_archive(q="对照 RSI")
    assert any("对照 RSI" in str(row.get("title")) for row in sessions["sessions"])


def test_workspace_write_needs_grant_and_stays_in_sandbox(tmp_path: Path):
    rt = _runtime(tmp_path)
    denied = rt.pulse_dispatch(
        "write_workspace",
        {"path": "notes/fees.md", "content": "佣金 5bps"},
        "写笔记",
        None,
    )
    assert denied["ok"] is False
    assert denied["reason"] == "need_workspace_write"
    proposed = rt.propose_capabilities(["workspace_write", "shell"])
    assert proposed["ok"] is True
    blocked = rt.pulse_dispatch("grant_capabilities", {}, "请开工", None)
    assert blocked["reason"] == "grant_requires_explicit_user_request"
    granted = rt.pulse_dispatch("grant_capabilities", {}, "准许写工作区", None)
    assert granted["ok"] is True
    written = rt.pulse_dispatch(
        "write_workspace",
        {"path": "notes/fees.md", "content": "佣金 5bps"},
        "写笔记",
        None,
    )
    assert written["ok"] is True
    read = rt.pulse_dispatch("read_path", {"path": "notes/fees.md"}, "读笔记", None)
    assert "佣金 5bps" in str(read.get("text"))
    frozen = write_repo("src/pulsar/risk/killswitch.py", "nope", allowed=True)
    assert frozen["ok"] is False
    assert "frozen" in str(frozen["reason"])
    shell = rt.pulse_dispatch("run_shell", {"command": "ls"}, "列目录", None)
    assert shell["ok"] is True
    net = rt.pulse_dispatch("web_search", {"query": "AQR momentum"}, "搜", None)
    assert net["reason"] == "need_network"


def test_repo_patch_still_denies_frozen_kernel(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.propose_capabilities(["repo_patch"])
    rt.pulse_dispatch("grant_capabilities", {}, "准许改仓库", None)
    out = rt.pulse_dispatch(
        "write_repo",
        {"path": "src/pulsar/risk/limits.py", "content": "x"},
        "改限额",
        None,
    )
    assert out["ok"] is False
    assert "frozen" in str(out["reason"])


def test_mcp_readonly_workspace_and_no_shell(tmp_path: Path):
    rt = _runtime(tmp_path)
    listed = mcp_call(rt, "read_path", {"path": "."})
    assert listed["ok"] is True
    try:
        mcp_call(rt, "run_shell", {"command": "ls"})
        raise AssertionError("mcp must not run shell")
    except PermissionError:
        pass
    try:
        mcp_call(rt, "grant_capabilities", {"scopes": ["shell"]})
        raise AssertionError("mcp must not grant")
    except PermissionError:
        pass


def test_audit_honesty_on_backtest_and_season(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    bt = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")
    assert bt["ok"] is True
    honesty = bt["honesty"]
    assert "fees" in {row["id"] for row in honesty["checks"]}
    assert "next_bar" in {row["id"] for row in honesty["checks"]}
    report = rt.audit_honesty(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert "checks" in report
    season = rt.run_family_season(sleeve_ids=("crypto_spot",))
    assert season[0]["honesty"]["checks"]
    missing = audit_metrics({"tape": "synthetic"}, sleeve_id="crypto_spot", symbol="RKLB")
    assert missing["ok"] is False
    assert any("下一根" in row["gap"] or row["id"] == "next_bar" for row in missing["checks"] if not row["ok"])


def test_agenda_allows_workspace_and_season_forbids_kill():
    parsed, err = accept_agenda(
        {
            "goal": "对照冠军",
            "steps": [
                {"tool": "audit_honesty"},
                {"tool": "run_family_season"},
                {"tool": "write_workspace"},
            ],
        }
    )
    assert err is None
    assert [step["tool"] for step in parsed["steps"]] == [
        "audit_honesty",
        "run_family_season",
        "write_workspace",
    ]
    parsed, err = accept_agenda({"steps": [{"tool": "enable_live"}]})
    assert err == "agenda_tool_forbidden"


def test_ask_user_ends_the_turn(monkeypatch, tmp_path: Path):
    script = [
        [
            "data: " + __import__("json").dumps(
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "ask_user",
                                        "function": {
                                            "name": "ask_user",
                                            "arguments": '{"question": "这一条是美股还是现货？"}',
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                },
                ensure_ascii=False,
            ),
            "data: [DONE]",
        ]
    ]
    queue = list(script)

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

        def stream(self, method, url, headers=None, json=None):
            return FakeStream(queue.pop(0))

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    agent = PulseAgent(
        _runtime(tmp_path),
        LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"),
    )
    events = list(agent.converse_events("研究这颗星"))
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "这一条是美股还是现货？"
    assert events[-1]["result"]["tool"] == "ask_user"


def test_capabilities_api_and_prompt_lines(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    proposed = client.post("/v1/capabilities", json={"scopes": ["workspace_write", "live_trade"]})
    assert proposed.status_code == 200
    assert "workspace_write" in proposed.json()["grant"]["scopes"]
    granted = client.post("/v1/capabilities/grant", json={})
    assert granted.status_code == 200
    status = client.get("/v1/capabilities").json()
    assert "workspace_write" in status["granted"]
    lines = prompt_lines([{"kind": "process", "body": "先过诚实清单"}])
    assert lines[0].startswith("- [过程]")
