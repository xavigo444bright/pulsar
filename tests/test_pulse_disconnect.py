"""模型没连上时说明卡在哪，停住，不进本地规则。未做完的话记在会话上。"""

import json
import sqlite3
from pathlib import Path

import httpx

from pulsar.agents.chat import CHAT_TOOLS
from pulsar.config import Settings
from pulsar.db import Database
from pulsar.decision.rules import RuleDecisionPort
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.runtime import build_runtime

HOST = "https://relay.example/v1"
TIMEOUT_REPLY = (
    "模型没连上。连 relay.example 超时。"
    "若你用代理，请给运行脉冲的进程设置 https_proxy 或 HTTPS_PROXY。"
    "这句话没有执行。"
)
PARSE_REPLY = "模型没连上。解析不了 relay.example。这句话没有执行。"
KEY_REPLY = "这把钥匙对话被拒绝。这句话没有执行。"
MISSING_REPLY = "这个地址没有对话接口。这句话没有执行。"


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


def _block(rt):
    calls = {"propose": 0, "advance": 0}

    def propose(*_args, **_kwargs):
        calls["propose"] += 1
        return {"ok": False, "reason": "blocked", "stage": None}

    def advance(*_args, **_kwargs):
        calls["advance"] += 1
        return {"ok": False, "fills": [], "sandbox": "second"}

    rt.propose_self_improve = propose
    rt.advance_second_sandbox = advance
    return calls


def _http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", HOST + "/chat/completions")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError(f"http {status}", request=request, response=response)


def _install(monkeypatch, stream_exc, post_exc=None):
    post_exc = stream_exc if post_exc is None else post_exc

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            assert str(url).startswith("https://relay.example/")
            raise stream_exc

        def post(self, url, headers=None, json=None):  # noqa: A002
            assert str(url).startswith("https://relay.example/")
            raise post_exc

    monkeypatch.setattr("pulsar.agents.pulse.httpx.Client", Client)


def _route(text: str) -> str:
    resp = RuleDecisionPort().decide(
        DecisionRequest(
            state={"intent": text, "text": text},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool for this user message.",
                    options=CHAT_TOOLS,
                )
            },
        )
    )
    return str(resp.answers["chat_tool"].selected)  # type: ignore[union-attr]


def test_connect_timeout_stops_without_report_or_sandbox(tmp_path: Path, monkeypatch):
    _install(monkeypatch, httpx.ConnectTimeout("timed out"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    wake = rt.handle_chat("唤醒递归自我改进", model="grok-4")
    walk = rt.handle_chat("推进第二沙箱", model="grok-4")
    for chat in (wake, walk):
        assert "超时" in chat["reply"]
        assert "https_proxy" in chat["reply"]
        assert "没有执行" in chat["reply"]
        assert chat["reply"] == TIMEOUT_REPLY
        assert chat["tool"] == ""
        assert "本地规则" not in chat["reply"]
    assert calls == {"propose": 0, "advance": 0}


def test_grok_sentence_does_not_propose_on_failure_or_local_rules(tmp_path: Path, monkeypatch):
    assert _route("没连上 grok 吗") == "overview"
    assert _route("交给 grokbot") == "overview"
    assert _route("去云端看看") == "overview"

    _install(monkeypatch, httpx.ConnectTimeout("timed out"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    failed = rt.handle_chat("没连上 grok 吗", model="grok-4")
    assert failed["tool"] == ""
    assert "没有执行" in failed["reply"]
    assert calls == {"propose": 0, "advance": 0}

    rules = _runtime(tmp_path / "rules", pulsar_chat_backend="rules")
    ruled = rules.handle_chat("没连上 grok 吗")
    assert ruled["tool"] == "overview"
    assert ruled["tool"] != "propose_self_improve"
    assert rules.db.list_self_improve_stages(8) == []


def test_disconnect_copy_names_parse_key_and_http(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    calls = _block(rt)
    cases = (
        (httpx.ConnectError("[Errno 8] nodename nor servname provided, or not known"), PARSE_REPLY),
        (_http_error(401), KEY_REPLY),
        (_http_error(403), KEY_REPLY),
        (_http_error(404), MISSING_REPLY),
        (_http_error(500), "对话接口返回 HTTP 500。这句话没有执行。"),
    )
    for exc, expected in cases:
        _install(monkeypatch, exc)
        chat = rt.handle_chat("看一下", model="grok-4")
        assert chat["reply"] == expected
        assert chat["tool"] == ""
        assert "本地规则" not in chat["reply"]
    assert calls == {"propose": 0, "advance": 0}


def test_stream_status_without_body_is_kept(tmp_path: Path, monkeypatch):
    _install(monkeypatch, RuntimeError("stream_400"), httpx.ConnectTimeout("timed out"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    chat = rt.handle_chat("看一下接口", model="grok-4")
    assert chat["reply"] == "对话接口返回 HTTP 400。这句话没有执行。"
    assert "https_proxy" not in chat["reply"]
    assert chat["tool"] == ""
    assert calls == {"propose": 0, "advance": 0}


def test_unfinished_sentence_survives_until_the_model_finishes(tmp_path: Path, monkeypatch):
    _install(monkeypatch, httpx.ConnectTimeout("timed out"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    sid = rt.create_session(model="grok-4")["session"]["id"]
    first = "第一句没做成"
    second = "第二句也失败"
    rt.handle_chat(first, session_id=sid, model="grok-4")
    assert rt.db.get_chat_session(sid)["pending"] == first
    rt.handle_chat(second, session_id=sid, model="grok-4")
    assert rt.db.get_chat_session(sid)["pending"] == first
    assert calls == {"propose": 0, "advance": 0}

    seen: list[dict] = []

    class Stream:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def iter_lines(self):
            return iter(
                [
                    'data: {"choices":[{"delta":{"content":"接着做完了。"}}]}',
                    "data: [DONE]",
                ]
            )

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            assert str(url).startswith("https://relay.example/")
            seen.append(json or {})
            return Stream()

        def post(self, *_args, **_kwargs):
            raise AssertionError("假模型已经流式返回，不该再连一次")

    monkeypatch.setattr("pulsar.agents.pulse.httpx.Client", Client)
    done = rt.handle_chat("现在连上了", session_id=sid, model="grok-4")
    assert done["reply"] == "接着做完了。"
    system = str((seen[-1].get("messages") or [{}])[0].get("content") or "")
    assert "还有一句没做成，接着做：第一句没做成" in system
    assert rt.db.get_chat_session(sid)["pending"] in (None, "")
    again = rt.handle_chat("再问一句", session_id=sid, model="grok-4")
    assert again["reply"] == "接着做完了。"
    system_after = str((seen[-1].get("messages") or [{}])[0].get("content") or "")
    assert "还有一句没做成" not in system_after
    assert "api.x.ai" not in json.dumps(seen)


def test_old_chat_sessions_gain_pending_column(tmp_path: Path):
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
        assert "pending" in db._columns("chat_sessions")
    finally:
        db.close()


def _raise_mid_converse(monkeypatch, exc: Exception):
    """模拟 LLM 路径已经起了，converse 中途抛错。"""

    def boom(_self, *_args, **_kwargs):
        raise exc

    monkeypatch.setattr("pulsar.agents.pulse.PulseAgent.converse_events", boom)


def test_tool_loop_exceeded_stops_honestly_without_rules(tmp_path: Path, monkeypatch):
    _raise_mid_converse(monkeypatch, RuntimeError("tool_loop_exceeded"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    sid = rt.create_session(model="grok-4")["session"]["id"]
    text = "这句话跑不动轮次"
    chat = rt.handle_chat(text, session_id=sid, model="grok-4")
    assert chat["reply"] == "这句话跑不动了：轮次用尽。"
    assert "模型没连上" not in chat["reply"]
    assert "本地规则" not in chat["reply"]
    assert chat["tool"] == ""
    assert rt.db.get_chat_session(sid)["pending"] == text
    assert calls == {"propose": 0, "advance": 0}


def test_empty_model_reply_stops_honestly_without_rules(tmp_path: Path, monkeypatch):
    _raise_mid_converse(monkeypatch, RuntimeError("empty_model_reply"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    sid = rt.create_session(model="grok-4")["session"]["id"]
    text = "这句话空转了"
    chat = rt.handle_chat(text, session_id=sid, model="grok-4")
    assert chat["reply"] == "这句话跑不动了：空转。"
    assert "模型没连上" not in chat["reply"]
    assert "本地规则" not in chat["reply"]
    assert chat["tool"] == ""
    assert rt.db.get_chat_session(sid)["pending"] == text
    assert calls == {"propose": 0, "advance": 0}


def test_other_runtime_error_stops_without_unreachable_copy(tmp_path: Path, monkeypatch):
    _raise_mid_converse(monkeypatch, RuntimeError("something_broke"))
    rt = _runtime(tmp_path)
    calls = _block(rt)
    sid = rt.create_session(model="grok-4")["session"]["id"]
    text = "其它异常也不回退"
    chat = rt.handle_chat(text, session_id=sid, model="grok-4")
    assert chat["reply"].startswith("这句话跑不动了。")
    assert "something_broke" in chat["reply"]
    assert "模型没连上" not in chat["reply"]
    assert "本地规则" not in chat["reply"]
    assert chat["tool"] == ""
    assert rt.db.get_chat_session(sid)["pending"] == text
    assert calls == {"propose": 0, "advance": 0}
