"""Gemini 思考模型工具调用往返：签名保留、ID 对齐、400 原因透出、历史用户数字可引用。"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import httpx

import pulsar.agents.pulse as pulse_mod
from pulsar.agents.pulse import PulseAgent
from pulsar.agents.thought_chain import ThoughtChain
from pulsar.config import Settings
from pulsar.llm import GEMINI_BASE_URL, LlmEndpoint, extract_http_error_detail, sanitize_error_text
from pulsar.runtime import _http_error_detail, _pulse_failure, build_runtime

FAKE_KEY = "AIza-fake-secret-key-0042"
SIGNATURE = "CsYBAdHtim9-sig-from-gemini=="
DEEPSEEK_BASE = "https://api.deepseek.com/v1"


def _runtime(tmp_path: Path, **extra):
    fields: dict[str, Any] = {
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


def _sse(chunk: dict[str, Any]) -> str:
    return "data: " + json.dumps(chunk, ensure_ascii=False)


class _FakeStream:
    def __init__(self, lines: list[str], status_code: int = 200, body: bytes = b"") -> None:
        self.status_code = status_code
        self._lines = lines
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self) -> bytes:
        return self._body

    def iter_lines(self):
        return iter(self._lines)


def _install_stream(monkeypatch, rounds: list[list[str]], captured: list[dict[str, Any]]) -> None:
    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            captured.append(copy.deepcopy(json))
            return _FakeStream(rounds.pop(0))

        def post(self, *_a, **_k):
            raise AssertionError("流式应当成功，不该走非流式")

    monkeypatch.setattr(httpx, "Client", Client)


def _tool_round(extra_call: dict[str, Any], extra_message: dict[str, Any] | None = None) -> list[str]:
    call = {
        "index": 0,
        "id": "",
        "type": "function",
        "function": {"name": "overview", "arguments": "{}"},
        **extra_call,
    }
    delta: dict[str, Any] = {"role": "assistant", "tool_calls": [call]}
    if extra_message:
        delta.update(extra_message)
    return [_sse({"choices": [{"delta": delta}]}), "data: [DONE]"]


def _text_round(text: str) -> list[str]:
    return [_sse({"choices": [{"delta": {"content": text}}]}), "data: [DONE]"]


def _second_round_pair(body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    msgs = body["messages"]
    assistant = next(m for m in msgs if m.get("role") == "assistant" and m.get("tool_calls"))
    tool = next(m for m in msgs if m.get("role") == "tool")
    return assistant, tool


def test_gemini_stream_roundtrip_keeps_signature_and_aligns_ids(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini · gemini-4-hydrogen")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    rounds = [
        _tool_round(
            {"extra_content": {"google": {"thought_signature": SIGNATURE}}},
            {
                "reasoning_content": "先看总览。",
                "extra_content": {"google": {"thought_signature": "msg-level-sig"}},
            },
        ),
        _text_round("总览已核对完成。"),
    ]
    _install_stream(monkeypatch, rounds, captured)

    events = list(agent.converse_events("看看总览"))
    assert events[-1]["type"] == "done"
    assert len(captured) == 2

    assistant, tool = _second_round_pair(captured[1])
    call = assistant["tool_calls"][0]
    assert call["extra_content"]["google"]["thought_signature"] == SIGNATURE
    assert assistant["extra_content"]["google"]["thought_signature"] == "msg-level-sig"
    assert "reasoning_content" not in assistant
    assert call["id"] == "call_r1_0_overview"
    assert call["type"] == "function"
    assert tool["tool_call_id"] == call["id"]
    assert tool["name"] == "overview"
    assert assistant["content"] == ""


def test_stream_keeps_top_level_thought_signature_and_explicit_id(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    rounds = [
        _tool_round({"id": "fc_abc", "thought_signature": "top-sig"}),
        _text_round("好了。"),
    ]
    _install_stream(monkeypatch, rounds, captured)

    list(agent.converse_events("看看总览"))
    assistant, tool = _second_round_pair(captured[1])
    call = assistant["tool_calls"][0]
    assert call["id"] == "fc_abc"
    assert call["thought_signature"] == "top-sig"
    assert tool["tool_call_id"] == "fc_abc"


def test_deepseek_roundtrip_keeps_reasoning_content(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("deepseek", DEEPSEEK_BASE, "sk-deepseek-fake", "deepseek-reasoner", "DeepSeek")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    rounds = [
        _tool_round({"id": "call_ds_1"}, {"reasoning_content": "先看总览。"}),
        _text_round("总览已核对完成。"),
    ]
    _install_stream(monkeypatch, rounds, captured)

    list(agent.converse_events("看看总览"))
    assistant, tool = _second_round_pair(captured[1])
    assert assistant["reasoning_content"] == "先看总览。"
    assert assistant["tool_calls"][0]["id"] == "call_ds_1"
    assert tool["tool_call_id"] == "call_ds_1"
    assert tool["name"] == "overview"


def test_non_stream_fallback_keeps_extra_content_and_aligns_ids(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    posted: list[dict[str, Any]] = []
    replies = [
        {
            "role": "assistant",
            "content": None,
            "extra_content": {"google": {"thought_signature": "msg-sig"}},
            "tool_calls": [
                {
                    "id": "",
                    "type": "function",
                    "function": {"name": "overview", "arguments": "{}"},
                    "extra_content": {"google": {"thought_signature": SIGNATURE}},
                }
            ],
        },
        {"role": "assistant", "content": "非流式正常返回。"},
    ]

    class Resp:
        def __init__(self, message: dict[str, Any]) -> None:
            self._message = message

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": self._message}]}

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def stream(self, *_a, **_k):
            raise RuntimeError("stream_400")

        def post(self, url, headers=None, json=None):  # noqa: A002
            posted.append(copy.deepcopy(json))
            return Resp(replies.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    events = list(agent.converse_events("看看总览"))
    assert events[-1]["type"] == "done"
    assert len(posted) == 2
    assistant, tool = _second_round_pair(posted[1])
    call = assistant["tool_calls"][0]
    assert call["extra_content"]["google"]["thought_signature"] == SIGNATURE
    assert assistant["extra_content"]["google"]["thought_signature"] == "msg-sig"
    assert assistant["content"] == ""
    assert call["id"] == "call_r1_0_overview"
    assert tool["tool_call_id"] == call["id"]
    assert tool["name"] == "overview"


def test_extract_http_error_detail_formats_and_redacts():
    gemini = json.dumps([{"error": {"message": f"Bad  request\n KEY={FAKE_KEY}"}}])
    assert extract_http_error_detail(gemini.encode(), FAKE_KEY) == "Bad request KEY="
    assert extract_http_error_detail(json.dumps({"error": {"message": "openai style"}})) == "openai style"
    assert extract_http_error_detail(json.dumps({"message": "plain message"})) == "plain message"
    assert extract_http_error_detail(json.dumps({"detail": "detail field"})) == "detail field"
    assert extract_http_error_detail("upstream   overloaded") == "upstream overloaded"
    assert extract_http_error_detail(b"") == ""
    assert extract_http_error_detail("   ") == ""
    assert extract_http_error_detail(json.dumps({"foo": 1})) == ""
    long = extract_http_error_detail("x" * 500)
    assert len(long) == 160
    assert long.endswith("…")


def _gemini_400_runtime(tmp_path: Path, monkeypatch, body: bytes):
    rt = _runtime(
        tmp_path,
        pulsar_chat_backend="llm",
        pulsar_llm_provider="gemini",
        pulsar_llm_api_key=FAKE_KEY,
        pulsar_llm_base_url=GEMINI_BASE_URL,
        pulsar_llm_model="gemini-4-hydrogen",
    )

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            return _FakeStream([], status_code=400, body=body)

        def post(self, url, headers=None, json=None):  # noqa: A002
            request = httpx.Request("POST", url)
            return httpx.Response(400, content=body, request=request)

    monkeypatch.setattr(httpx, "Client", Client)
    return rt


def test_gemini_http_400_shows_reason_without_key(tmp_path: Path, monkeypatch):
    body = json.dumps(
        [
            {
                "error": {
                    "code": 400,
                    "message": f"Function call is missing a thought_signature in functionCall parts. KEY={FAKE_KEY}",
                    "status": "INVALID_ARGUMENT",
                }
            }
        ]
    ).encode()
    rt = _gemini_400_runtime(tmp_path, monkeypatch, body)
    chat = rt.handle_chat("看一下", model="gemini-4-hydrogen")
    reply = chat["reply"]
    assert reply.startswith("对话接口返回 HTTP 400（")
    assert "Function call is missing a thought_signature in functionCall parts." in reply
    assert reply.endswith("）。这句话没有执行。")
    assert FAKE_KEY not in reply
    assert chat["tool"] == ""


def test_gemini_http_400_without_body_keeps_plain_copy(tmp_path: Path, monkeypatch):
    rt = _gemini_400_runtime(tmp_path, monkeypatch, b"")
    chat = rt.handle_chat("看一下", model="gemini-4-hydrogen")
    assert chat["reply"] == "对话接口返回 HTTP 400。这句话没有执行。"


def test_pulse_failure_reads_stream_detail_and_redacts():
    exc = RuntimeError(f"stream_400: bad things KEY={FAKE_KEY}")
    note = _pulse_failure(exc, GEMINI_BASE_URL, api_key=FAKE_KEY)
    assert note == "对话接口返回 HTTP 400（bad things KEY=）。这句话没有执行。"
    assert _pulse_failure(RuntimeError("stream_400"), GEMINI_BASE_URL) == "对话接口返回 HTTP 400。这句话没有执行。"


def test_history_user_number_is_grounded_but_assistant_number_is_not():
    history_user = ["本月美股模拟盘净亏 -$154,435.84，帮我查一下"]
    chain = ThoughtChain("为什么亏这么多？", history_user_texts=history_user)
    payload, _beat = chain.apply(
        "note_check",
        {"items": [{"kind": "弄清", "what": "为什么亏了 154435.84"}]},
    )
    assert payload["ok"] is True

    bare = ThoughtChain("为什么亏这么多？")
    payload_bare, beat_bare = bare.apply(
        "note_check",
        {"items": [{"kind": "弄清", "what": "为什么亏了 154435.84"}]},
    )
    assert payload_bare["ok"] is False
    assert "154435.84" in beat_bare

    made_up = ThoughtChain("为什么亏这么多？", history_user_texts=history_user)
    payload_made, _ = made_up.apply(
        "note_check",
        {"items": [{"kind": "弄清", "what": "为什么亏了 98765.43"}]},
    )
    assert payload_made["ok"] is False
    assert payload_made["reason"] == "amount_not_in_tools"


def test_converse_events_passes_only_user_history_to_thought_chain(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    seen: list[list[str]] = []

    class RecordingChain(ThoughtChain):
        def __init__(self, user_text: str, *, history_user_texts: list[str] | None = None) -> None:
            seen.append(list(history_user_texts or []))
            super().__init__(user_text, history_user_texts=history_user_texts)

    monkeypatch.setattr(pulse_mod, "ThoughtChain", RecordingChain)
    captured: list[dict[str, Any]] = []
    _install_stream(monkeypatch, [_text_round("收到。")], captured)
    history = [
        {"role": "user", "content": "美股模拟盘净亏 -$154,435.84"},
        {"role": "assistant", "content": "我猜大概亏了 98,765.43"},
    ]
    list(agent.converse_events("为什么亏这么多？", history=history))
    assert seen == [["美股模拟盘净亏 -$154,435.84"]]


def test_stream_chunked_signature_kept_when_later_chunk_has_empty_extra_content(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    chunked_round = [
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "overview", "arguments": "{"},
                                    "extra_content": {"google": {"thought_signature": SIGNATURE}},
                                }
                            ],
                        }
                    }
                ]
            }
        ),
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "function": {"arguments": "}"},
                                    "extra_content": {"google": {"thought_signature": ""}},
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "extra_content": {},
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        "data: [DONE]",
    ]
    _install_stream(monkeypatch, [chunked_round, _text_round("完成。")], captured)

    events = list(agent.converse_events("看看总览"))
    assert events[-1]["type"] == "done"
    assistant, tool = _second_round_pair(captured[1])
    call = assistant["tool_calls"][0]
    assert call["extra_content"]["google"]["thought_signature"] == SIGNATURE
    assert call["function"]["arguments"] == "{}"
    assert tool["tool_call_id"] == call["id"]


def test_stream_chunked_empty_signature_then_real_signature(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    chunked_round = [
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "overview", "arguments": "{"},
                                    "extra_content": {"google": {"thought_signature": ""}},
                                }
                            ],
                        }
                    }
                ]
            }
        ),
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "function": {"arguments": "}"},
                                    "extra_content": {"google": {"thought_signature": SIGNATURE}},
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        "data: [DONE]",
    ]
    _install_stream(monkeypatch, [chunked_round, _text_round("完成。")], captured)

    events = list(agent.converse_events("看看总览"))
    assert events[-1]["type"] == "done"
    assistant, tool = _second_round_pair(captured[1])
    call = assistant["tool_calls"][0]
    assert call["extra_content"]["google"]["thought_signature"] == SIGNATURE
    assert call["function"]["arguments"] == "{}"
    assert tool["tool_call_id"] == call["id"]


def test_parallel_tool_calls_without_index_or_id_and_multi_round_same_tool_unique_ids(
    tmp_path: Path, monkeypatch
):
    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("gemini", GEMINI_BASE_URL, FAKE_KEY, "gemini-4-hydrogen", "Gemini")
    agent = PulseAgent(rt, endpoint)
    captured: list[dict[str, Any]] = []
    round1_parallel = [
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "overview", "arguments": "{}"},
                                    "extra_content": {"google": {"thought_signature": "sig-1"}},
                                },
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "risk_status", "arguments": "{"},
                                    "extra_content": {"google": {"thought_signature": "sig-2"}},
                                },
                            ],
                        }
                    }
                ]
            }
        ),
        # 纯追加 arguments 续片（省略 index、无 id、无 name），应复用最后槽位（risk_status）
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "function": {"arguments": "}"},
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        "data: [DONE]",
    ]
    # 第 2 轮再次调用同名工具 overview 且空 id、省略 index
    round2_repeat_name = [
        _sse(
            {
                "choices": [
                    {
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "overview", "arguments": "{}"},
                                    "extra_content": {"google": {"thought_signature": "sig-3"}},
                                }
                            ],
                        }
                    }
                ]
            }
        ),
        "data: [DONE]",
    ]
    _install_stream(monkeypatch, [round1_parallel, round2_repeat_name, _text_round("两轮核对完毕。")], captured)

    events = list(agent.converse_events("检查总览和状态"))
    assert events[-1]["type"] == "done"
    assert len(captured) == 3

    final_msgs = captured[2]["messages"]
    assistants = [m for m in final_msgs if m.get("role") == "assistant" and m.get("tool_calls")]
    tools = [m for m in final_msgs if m.get("role") == "tool"]
    assert len(assistants) == 2
    assert len(tools) == 3

    r1_calls = assistants[0]["tool_calls"]
    assert [c["function"]["name"] for c in r1_calls] == ["overview", "risk_status"]
    assert [c["function"]["arguments"] for c in r1_calls] == ["{}", "{}"]
    assert r1_calls[0]["extra_content"]["google"]["thought_signature"] == "sig-1"
    assert r1_calls[1]["extra_content"]["google"]["thought_signature"] == "sig-2"

    r2_calls = assistants[1]["tool_calls"]
    assert [c["function"]["name"] for c in r2_calls] == ["overview"]
    assert r2_calls[0]["extra_content"]["google"]["thought_signature"] == "sig-3"

    all_call_ids = [c["id"] for c in r1_calls] + [c["id"] for c in r2_calls]
    assert len(all_call_ids) == len(set(all_call_ids)) == 3
    assert all_call_ids == [t["tool_call_id"] for t in tools]
    assert r1_calls[0]["id"] != r2_calls[0]["id"]


def test_normalize_tool_calls_avoids_same_round_id_collision():
    calls = [
        {"id": "call_r1_1_overview", "function": {"name": "overview", "arguments": "{}"}},
        {"id": "", "function": {"name": "overview", "arguments": "{}"}},
    ]
    normalized = pulse_mod._normalize_tool_calls(calls, round_idx=1)
    ids = [item["id"] for item in normalized]
    assert len(set(ids)) == 2
    assert ids[0] == "call_r1_1_overview"
    assert ids[1].startswith("call_r1_1_overview_")


def test_fallback_exception_chain_and_angle_bracket_detail_preserved(tmp_path: Path, monkeypatch):
    stream_body = json.dumps(
        [{"error": {"message": f"<functionCall> missing signature KEY={FAKE_KEY}"}}]
    ).encode()
    rt = _runtime(
        tmp_path,
        pulsar_chat_backend="llm",
        pulsar_llm_provider="gemini",
        pulsar_llm_api_key=FAKE_KEY,
        pulsar_llm_base_url=GEMINI_BASE_URL,
        pulsar_llm_model="gemini-4-hydrogen",
    )

    class Client:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            return _FakeStream([], status_code=400, body=stream_body)

        def post(self, url, headers=None, json=None):  # noqa: A002
            request = httpx.Request("POST", url)
            return httpx.Response(400, content=b"", request=request)

    monkeypatch.setattr(httpx, "Client", Client)
    chat = rt.handle_chat("看一下", model="gemini-4-hydrogen")
    reply = chat["reply"]
    assert reply == "对话接口返回 HTTP 400（<functionCall> missing signature KEY=）。这句话没有执行。"
    assert FAKE_KEY not in reply


def test_pulse_failure_keeps_401_403_404_copy_unchanged():
    req = httpx.Request("POST", GEMINI_BASE_URL + "/chat/completions")
    for status, expected in (
        (401, "这把钥匙对话被拒绝。这句话没有执行。"),
        (403, "这把钥匙对话被拒绝。这句话没有执行。"),
        (404, "这个地址没有对话接口。这句话没有执行。"),
    ):
        resp = httpx.Response(
            status,
            content=json.dumps({"error": {"message": f"secret detail {FAKE_KEY}"}}).encode(),
            request=req,
        )
        exc = httpx.HTTPStatusError(f"HTTP {status}", request=req, response=resp)
        assert _pulse_failure(exc, GEMINI_BASE_URL, api_key=FAKE_KEY) == expected


def test_error_detail_extreme_inputs_never_raise_and_never_leak_key():
    # 非 UTF-8 字节含密钥
    non_utf8 = b"\xff\xfe\x80 upstream failure key=" + FAKE_KEY.encode()
    res_non_utf8 = extract_http_error_detail(non_utf8, FAKE_KEY)
    assert "upstream failure key=" in res_non_utf8
    assert FAKE_KEY not in res_non_utf8

    # 畸形 JSON 含密钥
    malformed = '{"error": {"message": "broken json ' + FAKE_KEY
    res_malformed = extract_http_error_detail(malformed, FAKE_KEY)
    assert "broken json" in res_malformed
    assert FAKE_KEY not in res_malformed

    # HTML 错误页（含密钥）
    html_page = f"<!DOCTYPE html><html><body>502 Bad Gateway {FAKE_KEY}</body></html>"
    assert extract_http_error_detail(html_page, FAKE_KEY) == ""
    assert extract_http_error_detail(html_page.encode(), FAKE_KEY) == ""

    # 2000 层超深嵌套 JSON（触发 RecursionError）与 30 层深嵌套 JSON（触发深度上限）
    deep_2000 = "[" * 2000 + "]" * 2000
    assert extract_http_error_detail(deep_2000, FAKE_KEY) == ""
    deep_30 = "[" * 30 + json.dumps({"error": {"message": "too deep"}}) + "]" * 30
    assert extract_http_error_detail(deep_30, FAKE_KEY) == ""

    # 超大体量输入（bytes / str / HTML）
    huge_bytes = (f"err {FAKE_KEY} " + "a" * 200_000).encode()
    res_huge = extract_http_error_detail(huge_bytes, FAKE_KEY)
    assert len(res_huge) == 160
    assert res_huge.endswith("…")
    assert FAKE_KEY not in res_huge
    assert extract_http_error_detail("<html>" + "x" * 200_000 + "</html>", FAKE_KEY) == ""

    # sanitize_error_text 保留 <functionCall> 前缀并脱敏
    assert (
        sanitize_error_text(f"<functionCall>   missing signature {FAKE_KEY}", FAKE_KEY)
        == "<functionCall> missing signature"
    )

    # _http_error_detail 对响应读取异常与超大响应体安全兜底
    class BrokenResponse:
        @property
        def content(self):
            raise RuntimeError("boom content")

        @property
        def text(self):
            raise RuntimeError("boom text")

    class FakeErr(Exception):
        def __init__(self, response):
            self.response = response

    assert _http_error_detail(FakeErr(BrokenResponse()), FAKE_KEY) == ""

    req = httpx.Request("POST", GEMINI_BASE_URL + "/chat/completions")
    huge_resp = httpx.Response(500, content=huge_bytes, request=req)
    huge_exc = httpx.HTTPStatusError("HTTP 500", request=req, response=huge_resp)
    huge_detail = _http_error_detail(huge_exc, FAKE_KEY)
    assert len(huge_detail) == 160
    assert FAKE_KEY not in huge_detail
