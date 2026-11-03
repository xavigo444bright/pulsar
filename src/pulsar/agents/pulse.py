"""Pulse talks to Grok or DeepSeek, then calls the local runtime. The model never places live orders."""

from __future__ import annotations

import json
from typing import Any

import httpx

from pulsar.llm import LlmEndpoint, chat_completions_url

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "overview",
            "description": "Accounts, kill switch, promotion counts, pinned asteroids. No secrets.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_asteroids",
            "description": "List named strategy packs (小行星).",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_asteroid",
            "description": "One asteroid: hypothesis, mining note, ledger pnl, fills, replay passes.",
            "parameters": {
                "type": "object",
                "properties": {"asteroid_id": {"type": "string"}},
                "required": ["asteroid_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "patch_asteroid",
            "description": "Rename, edit hypothesis, pin, or set conservative/aggressive stops. Does not place live orders.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "name": {"type": "string"},
                    "hypothesis": {"type": "string"},
                    "pinned": {"type": "boolean"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                    "factor_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["asteroid_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compose_asteroid",
            "description": "Compose a same-sleeve RSI-family mix planet. Does not place live orders or invent new factors.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "factor_ids": {"type": "array", "items": {"type": "string"}},
                    "name": {"type": "string"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                    "hypothesis": {"type": "string"},
                },
                "required": ["sleeve_id", "factor_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_research",
            "description": "Run the RSI-family research cycle locally. Optional asteroid_id pins one sleeve.",
            "parameters": {
                "type": "object",
                "properties": {"asteroid_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_grokbot",
            "description": "Queue a paper Grok Bot job. Overnight research plus replay is started from the planet sheet, not from Pulse. Never sends live keys.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["research", "improve", "validate"]},
                    "asteroid_id": {"type": "string"},
                },
                "required": ["kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "risk_status",
            "description": "Kill switch status.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "trip_kill",
            "description": "Trip the kill switch. Only if the user explicitly asked to halt.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "backtest_asteroid",
            "description": "Walk-forward backtest one asteroid vs RSI(14). Does not place fills or open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "window": {"type": "string", "description": "1m/3m/6m/1y/2y/ytd/max"},
                    "start": {"type": "string", "description": "YYYY-MM-DD"},
                    "end": {"type": "string", "description": "YYYY-MM-DD"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Write a long-term pulse memory the agent should recall later.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "List long-term pulse memories.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "Delete one long-term pulse memory by id.",
            "parameters": {
                "type": "object",
                "properties": {"memory_id": {"type": "integer"}},
                "required": ["memory_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_watch",
            "description": "Add a quote symbol to one sleeve watchlist. Quotes only, not a new factor.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "symbol": {"type": "string"},
                },
                "required": ["sleeve_id", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_watch",
            "description": "Remove a custom watchlist symbol. Seed names stay.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "symbol": {"type": "string"},
                },
                "required": ["sleeve_id", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_self_improve",
            "description": "Wake Recursive Self-Improvement: diagnose workbench/data/selection/memory gaps toward paper profit, quote resources, request permissions. Does not start until the user grants. Never enables live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "enum": ["thrifty", "chunked", "global"]},
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_self_improve",
            "description": "Grant a proposed Recursive Self-Improvement stage. Diagnoses bottlenecks, runs granted quant steps, writes lessons the next wake must read. Cannot disable kill, raise limits, divert funds, patch risk, or enable live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "stage_id": {"type": "string"},
                    "scopes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "self_improve_briefing",
            "description": "Latest Recursive Self-Improvement stage briefing: bottleneck, what changed, remaining gaps, next agent step, next human step, memories written.",
            "parameters": {
                "type": "object",
                "properties": {"stage_id": {"type": "string"}},
            },
        },
    },
]


class PulseAgent:
    def __init__(self, runtime: Any, endpoint: LlmEndpoint) -> None:
        self.runtime = runtime
        self.endpoint = endpoint

    def converse(self, text: str, asteroid_id: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        for event in self.converse_events(text, asteroid_id):
            if event.get("type") == "done":
                result = event.get("result")
        if not result:
            raise RuntimeError("empty_model_reply")
        return result

    def converse_events(
        self,
        text: str,
        asteroid_id: str | None = None,
        history: list[dict[str, Any]] | None = None,
        memories: list[dict[str, Any]] | None = None,
    ):
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system(asteroid_id, memories)},
        ]
        for item in (history or [])[-16:]:
            role = item.get("role")
            content = str(item.get("content") or "").strip()
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": text})
        last_tool = "overview"
        last_data: Any = None
        trace: list[dict[str, Any]] = []
        for _ in range(4):
            message: dict[str, Any] | None = None
            streamed_thought = False
            for event in self._complete_stream(messages):
                if event.get("type") == "thought":
                    streamed_thought = True
                    chunk = str(event.get("text") or "")
                    if chunk:
                        trace.append({"kind": "thought", "text": chunk})
                        yield event
                elif event.get("type") == "message":
                    message = event.get("message") or {}
            if message is None:
                raise RuntimeError("empty_model_reply")
            thought = _thought(message)
            if thought and not streamed_thought:
                trace.append({"kind": "thought", "text": thought})
                yield {"type": "thought", "text": thought}
            calls = message.get("tool_calls") or []
            scratch = (message.get("content") or "").strip()
            if calls and scratch and not thought and not streamed_thought:
                trace.append({"kind": "thought", "text": scratch})
                yield {"type": "thought", "text": scratch}
            if not calls:
                reply = scratch
                if not reply:
                    raise RuntimeError("empty_model_reply")
                self.runtime.db.audit(
                    "pulse",
                    last_tool,
                    {"text": text, "asteroid_id": asteroid_id, "model": self.endpoint.label},
                )
                yield {
                    "type": "done",
                    "result": {
                        "tool": last_tool,
                        "reply": reply,
                        "data": last_data,
                        "model": self.endpoint.label,
                        "trace": trace,
                    },
                }
                return
            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": calls,
                }
            )
            for call in calls:
                name, args, call_id = _parse_call(call)
                last_tool = name or last_tool
                last_data = self.runtime.pulse_dispatch(name, args, text, asteroid_id)
                trace.append({"kind": "tool", "name": name, "args": _public_args(args)})
                yield {"type": "tool", "name": name, "args": _public_args(args)}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": _compact(last_data),
                    }
                )
        raise RuntimeError("tool_loop_exceeded")

    def _system(self, asteroid_id: str | None, memories: list[dict[str, Any]] | None = None) -> str:
        focus = asteroid_id or "未对准"
        rows = []
        try:
            for row in self.runtime.list_asteroids()[:24]:
                pin = "钉住" if row.get("pinned") else ""
                rows.append(f"{row.get('id')} {row.get('name')} {row.get('state')} {row.get('sleeve_id')} {pin}".strip())
        except Exception:  # noqa: BLE001
            rows = []
        catalog = "\n".join(rows) or "还没有小行星。"
        notes = []
        for item in memories or []:
            title = str(item.get("title") or "").strip()
            body = str(item.get("body") or "").strip()
            if title or body:
                notes.append(f"- {title}: {body}" if title else f"- {body}")
        memory_block = "\n".join(notes) or "还没有长期记忆。"
        lesson_lines = []
        try:
            for row in self.runtime.db.list_self_improve_lessons(6):
                text = str(row.get("lesson") or "").strip()
                if text:
                    lesson_lines.append(f"- {text}")
        except Exception:  # noqa: BLE001
            lesson_lines = []
        lesson_block = "\n".join(lesson_lines) or "还没有递归自我改进教训。"
        return (
            "你是 Pulsar 的脉冲。用简体中文回答，像一个盯着这本策略账的研究员，不要客服腔。\n"
            "事实、成交、盈亏、晋升只能来自工具返回。不许编造价格或成交。\n"
            "改名、改假设、钉到脉冲、本机研究、回测、风控，都用这些工具，走用户配的对话钥匙。\n"
            "隔夜研究加复盘是自转里点行星选 Grok Bot，不要在脉冲里假装已经云端跑完。\n"
            "不许打开主网，不许改限额，不许发明 RSI 族以外的因子，不许替用户下真单。\n"
            "策略行星可组合同一资产线的 RSI 族因子，并设保守/激进与止盈止损。模拟成交尽量走真纸带。\n"
            "回测只走 walk-forward，对照 RSI(14)，不下模拟成交。\n"
            "长期记忆用 remember/recall/forget。用户说记住就写入。\n"
            "递归自我改进不是手动点一次研究。进化是：诊断工作台、数据、选股、记忆、环节捏合的缺口，"
            "对准模拟或已准许成交收益补一块，把教训写进说明书和记忆，下一唤醒必须先读教训。\n"
            "用户要唤醒递归自我改进、自行进化时，先 propose_self_improve 报备诊断、资源与权限，等用户准许后再 grant_self_improve。\n"
            "外环目标只有一个：优化量化策略，在模拟实盘里得到收益。"
            "公共舆情源由本环去拉，写进工作台和研究笔记；拉不到就写缺口，不编造，不把它做成新的可晋升因子族。\n"
            "不准许就不开工。永不调用打开主网、改限额、改停机、挪用资金。不要请求 live_trade，成交只走模拟实盘 paper_trade。\n"
            "不要把拧 memory_topk 当成进化。只有用户明确说停机时才调用 trip_kill。\n"
            f"当前对准的小行星：{focus}。\n"
            f"小行星目录：\n{catalog}\n"
            f"长期记忆：\n{memory_block}\n"
            f"递归自我改进教训（下一阶段必须读，不许重复无效旋钮）：\n{lesson_block}"
        )

    def _complete_body(self, messages: list[dict[str, Any]], stream: bool) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.endpoint.model,
            "temperature": 0.2,
            "messages": messages,
            "tools": TOOLS,
            "stream": stream,
        }
        if self.endpoint.provider == "deepseek":
            body["thinking"] = {"type": "enabled"}
        elif _grok_host(self.endpoint.base_url):
            # grok-4.6 defaults to high effort and hides the trace unless we ask.
            body["reasoning_effort"] = "low"
        return body

    def _complete(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        url = chat_completions_url(self.endpoint.base_url)
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {self.endpoint.api_key}"},
                json=self._complete_body(messages, False),
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]

    def _complete_stream(self, messages: list[dict[str, Any]]):
        try:
            yield from self._iter_stream(messages)
        except Exception:
            message = self._complete(messages)
            thought = _thought(message)
            if thought:
                yield {"type": "thought", "text": thought}
            yield {"type": "message", "message": message}

    def _iter_stream(self, messages: list[dict[str, Any]]):
        url = chat_completions_url(self.endpoint.base_url)
        tool_calls: dict[int, dict[str, Any]] = {}
        content: list[str] = []
        reasoning: list[str] = []
        timeout = httpx.Timeout(120.0, connect=15.0)
        with httpx.Client(timeout=timeout) as client:
            with client.stream(
                "POST",
                url,
                headers={
                    "Authorization": f"Bearer {self.endpoint.api_key}",
                    "Accept": "text/event-stream",
                },
                json=self._complete_body(messages, True),
            ) as resp:
                if resp.status_code >= 400:
                    raise RuntimeError(f"stream_{resp.status_code}")
                for raw in resp.iter_lines():
                    line = raw.decode() if isinstance(raw, bytes) else str(raw)
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choice = (chunk.get("choices") or [{}])[0]
                    delta = choice.get("delta") or choice.get("message") or {}
                    thought = _delta_thought(delta)
                    if thought:
                        reasoning.append(thought)
                        yield {"type": "thought", "text": thought}
                    piece = delta.get("content")
                    if isinstance(piece, str) and piece:
                        content.append(piece)
                    for call in delta.get("tool_calls") or []:
                        idx = int(call.get("index") or 0)
                        slot = tool_calls.setdefault(
                            idx,
                            {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                        )
                        if call.get("id"):
                            slot["id"] = call["id"]
                        fn = call.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += str(fn["arguments"])
        message: dict[str, Any] = {
            "role": "assistant",
            "content": "".join(content),
            "reasoning_content": "".join(reasoning),
        }
        if tool_calls:
            message["tool_calls"] = [tool_calls[idx] for idx in sorted(tool_calls)]
        yield {"type": "message", "message": message}


def _parse_call(call: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    fn = call.get("function") or {}
    name = str(fn.get("name") or "")
    raw = fn.get("arguments") or "{}"
    if isinstance(raw, str):
        try:
            args = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            args = {}
    elif isinstance(raw, dict):
        args = raw
    else:
        args = {}
    return name, args, str(call.get("id") or name)


def _thought(message: dict[str, Any]) -> str:
    return _delta_thought(message)[:4000]


def _grok_host(base: str) -> bool:
    return "x.ai" in (base or "").lower()


def _delta_thought(delta: dict[str, Any]) -> str:
    for key in ("reasoning_content", "reasoning", "thinking", "reasoning_text"):
        val = delta.get(key)
        if isinstance(val, str) and val:
            return val
        if isinstance(val, list):
            parts: list[str] = []
            for item in val:
                if isinstance(item, str) and item:
                    parts.append(item)
                elif isinstance(item, dict):
                    text = item.get("text") or item.get("content") or ""
                    if isinstance(text, str) and text:
                        parts.append(text)
            if parts:
                return "".join(parts)
        if isinstance(val, dict):
            text = val.get("content") or val.get("text") or ""
            if isinstance(text, str) and text:
                return text
    return ""


def _public_args(args: dict[str, Any]) -> dict[str, Any]:
    keep = (
        "asteroid_id",
        "kind",
        "name",
        "pinned",
        "hypothesis",
        "style",
        "stop_loss_pct",
        "take_profit_pct",
        "factor_ids",
        "sleeve_id",
        "title",
        "body",
        "memory_id",
        "symbol",
    )
    return {key: args[key] for key in keep if key in args}


def _compact(payload: Any) -> str:
    text = json.dumps(payload, default=str, ensure_ascii=False)
    if len(text) <= 7000:
        return text
    return text[:7000] + "…"
