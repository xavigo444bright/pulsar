"""Anchored session summary and structured tool cards for the pulse prompt.

Older turns fold into fixed sections. Walk-forward packets never enter the prompt.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from typing import Any

from pulsar.llm import parse_model_ref
from pulsar.research.archive import PACKET_KEYS, walk_card

# 单次调用兜底字符上限；环境变量 PULSAR_CONTEXT_CHARS 可显式覆盖。
DEFAULT_CONTEXT_CHARS = 320_000
CHARS_PER_TOKEN = 2.5
SECTIONS = ("意图", "对准", "工具", "结论", "未完成")
_AST = re.compile(r"ast_[A-Za-z0-9_]+")
_CONCLUSION = ("拒绝", "过门", "Sharpe", "失败", "未击败", "记住", "摘要")
_CJK_RE = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")

# 各模型家族输入安全预算（已为回复输出与工具定义留出安全余量）。
MODEL_BUDGET_TOKENS: tuple[tuple[str, int], ...] = (
    ("grok-4", 180_000),
    ("grok-3", 96_000),
    ("grok", 96_000),
    ("deepseek", 48_000),
    ("claude-", 140_000),
    ("claude", 140_000),
    ("gemini-2.5", 240_000),
    ("gemini-2.0", 240_000),
    ("gemini-1.5", 240_000),
    ("gemini", 240_000),
    ("gpt-5", 160_000),
    ("gpt-4o", 92_000),
    ("gpt-4", 92_000),
    ("o1", 92_000),
    ("o3", 92_000),
    ("o4", 92_000),
    ("rules", 32_000),
)
DEFAULT_MODEL_TOKENS = 64_000


def estimate_tokens(text: Any) -> int:
    """中英混排 Token 估算器：中文/全角约 0.70 token/字，英文与符号约 0.28 token/字符。"""
    raw = str(text or "")
    if not raw:
        return 0
    cjk_n = len(_CJK_RE.findall(raw))
    other_n = len(raw) - cjk_n
    est = math.ceil(cjk_n * 0.70 + other_n * 0.28)
    return max(1, int(est))


def messages_tokens(messages: list[dict[str, Any]]) -> int:
    total = 0
    for item in messages or []:
        content = item.get("content")
        if isinstance(content, list):
            text = json.dumps(content, ensure_ascii=False, default=str)
        else:
            text = str(content or "")
        total += estimate_tokens(text) + 4
        calls = item.get("tool_calls")
        if calls:
            total += estimate_tokens(json.dumps(calls, ensure_ascii=False, default=str))
    return total


def chars_to_tokens(chars: int) -> int:
    if chars <= 0:
        return 0
    return max(1, int(round(chars / CHARS_PER_TOKEN)))


def _canonical_model(model: str | None) -> str:
    raw = str(model or "").strip()
    if " · " in raw:
        raw = raw.split(" · ", 1)[1].strip()
    prov, parsed = parse_model_ref(raw)
    if prov == "rules":
        return "rules"
    if prov:
        raw = parsed
    if "/" in raw:
        vendor, _, tail = raw.partition("/")
        if vendor.strip() and tail.strip():
            raw = tail.strip()
    return raw.lower() or "rules"


def _explicit_context_chars(settings: Any) -> int | None:
    if settings is None:
        return None
    raw = getattr(settings, "pulsar_context_chars", None)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if value < 1:
        return None
    fields_set = getattr(settings, "model_fields_set", None)
    if isinstance(fields_set, (set, frozenset)) and "pulsar_context_chars" in fields_set:
        return value
    if value != DEFAULT_CONTEXT_CHARS:
        return value
    return None


def model_context_budget(model: str | None = None, settings: Any = None) -> dict[str, Any]:
    """按模型家族动态计算上下文预算；若显式配置了 PULSAR_CONTEXT_CHARS，优先尊重显式配置。"""
    canonical = _canonical_model(model)
    explicit = _explicit_context_chars(settings)
    if explicit is not None:
        return {
            "model": canonical,
            "budget_chars": explicit,
            "budget_tokens": chars_to_tokens(explicit),
            "explicit": True,
        }
    tokens = DEFAULT_MODEL_TOKENS
    for prefix, cap in MODEL_BUDGET_TOKENS:
        if canonical == prefix or canonical.startswith(prefix):
            tokens = cap
            break
    chars = int(round(tokens * CHARS_PER_TOKEN))
    return {
        "model": canonical,
        "budget_chars": chars,
        "budget_tokens": tokens,
        "explicit": False,
    }


def context_budget(settings: Any, model: str | None = None) -> int:
    if model is not None:
        return int(model_context_budget(model, settings)["budget_chars"])
    explicit = _explicit_context_chars(settings)
    if explicit is not None:
        return explicit
    return DEFAULT_CONTEXT_CHARS


def fold_history(
    messages: list[dict[str, Any]],
    summary: str | None,
    summary_until: int,
    *,
    budget_chars: int = DEFAULT_CONTEXT_CHARS,
    overhead_chars: int = 0,
    summarizer: Callable[[str, list[dict[str, Any]]], str | None] | None = None,
    on_fold: Callable[[list[dict[str, Any]]], None] | None = None,
) -> tuple[str, int, list[dict[str, Any]]]:
    """预算内原样保留；超预算时先触发折叠前钩子，再优先语义总结，失败无缝回退本地五栏。"""
    turns = [
        item
        for item in messages
        if item.get("role") in {"user", "assistant"} and str(item.get("content") or "").strip()
    ]
    prior = summary or ""
    until = int(summary_until or 0)
    if len(turns) <= 1:
        return prior, until, turns
    room = int(budget_chars) - max(0, int(overhead_chars))
    if room < 1:
        room = _turn_chars(turns[-1])
    older, recent = _split_turns(turns, prior, room)
    if not older:
        return prior, until, recent
    local_merged = merge_summary(prior, older)
    while len(recent) > 1 and _block_chars(local_merged, recent) > room:
        older.append(recent.pop(0))
        local_merged = merge_summary(prior, older)

    merged = local_merged
    if summarizer is not None:
        try:
            semantic_raw = summarizer(prior, list(older))
        except Exception:  # noqa: BLE001
            semantic_raw = None
        normalized = _normalize_anchored_summary(semantic_raw, fallback=local_merged)
        if normalized:
            merged = normalized

    while len(recent) > 1 and _block_chars(merged, recent) > room:
        extra = recent.pop(0)
        older.append(extra)
        merged = merge_summary(merged, [extra])

    if on_fold is not None:
        try:
            on_fold(list(older))
        except Exception:  # noqa: BLE001
            pass

    ids = [int(item["id"]) for item in older if item.get("id") is not None]
    if ids:
        until = max(until, max(ids))
    return merged, until, recent


def _normalize_anchored_summary(raw: str | None, *, fallback: str) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    parsed = parse_summary(text)
    if not any(parsed.values()):
        return None
    base = parse_summary(fallback)
    # 兜底保住关键锚点：若语义摘要漏掉小行星编号、工具或核心意图，从本地摘要补齐。
    if not parsed["意图"] and base["意图"]:
        parsed["意图"] = base["意图"]
    if base["对准"]:
        parsed["对准"] = _uniq(parsed["对准"], [part.strip() for part in base["对准"].split("、") if part.strip()], 8)
    if base["工具"]:
        parsed["工具"] = _uniq(parsed["工具"], [part.strip() for part in base["工具"].split("、") if part.strip()], 10)
    if not parsed["结论"] and base["结论"]:
        parsed["结论"] = base["结论"]
    if not parsed["未完成"] and base["未完成"]:
        parsed["未完成"] = base["未完成"]
    return "\n".join(f"{name}：{parsed[name]}" for name in SECTIONS)


def merge_summary(prior: str, older: list[dict[str, Any]]) -> str:
    sections = parse_summary(prior)
    users = [_clip(str(item.get("content") or ""), 180) for item in older if item.get("role") == "user"]
    users = [item for item in users if item]
    if not sections["意图"] and users:
        sections["意图"] = users[0]
    asteroid_ids: list[str] = []
    tools: list[str] = []
    conclusions: list[str] = []
    for item in older:
        content = str(item.get("content") or "")
        asteroid_ids.extend(_AST.findall(content))
        tool = str(item.get("tool") or "").strip()
        if tool:
            tools.append(tool)
        if any(token in content for token in _CONCLUSION):
            conclusions.append(_clip(content, 160))
    if asteroid_ids:
        sections["对准"] = _uniq(sections["对准"], asteroid_ids, 6)
    if tools:
        sections["工具"] = _uniq(sections["工具"], tools, 8)
    if conclusions:
        sections["结论"] = _uniq(sections["结论"], conclusions, 6)
    if users:
        sections["未完成"] = users[-1]
    return "\n".join(f"{name}：{sections[name]}" for name in SECTIONS)


def parse_summary(text: str | None) -> dict[str, str]:
    sections = {name: "" for name in SECTIONS}
    current: str | None = None
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        cleaned = stripped.lstrip("-*• ").strip()
        matched_head: str | None = None
        rest = ""
        for sep in ("：", ":"):
            head, found, tail = cleaned.partition(sep)
            head_clean = head.strip()
            if found and head_clean in sections:
                matched_head = head_clean
                rest = tail.strip()
                break
        if matched_head is not None:
            current = matched_head
            sections[matched_head] = rest
            continue
        if current:
            sections[current] = _clip(f"{sections[current]} {stripped}", 500)
    return sections


def dumps_for_prompt(payload: Any, limit: int | None = None) -> str:
    """Drop walk-forward curves. Size-cap only when one result exceeds the call valve."""
    omitted = {"hit": False}
    slim = _strip_packets(payload, 0, omitted)
    body: Any = slim
    if omitted["hit"] and isinstance(slim, dict):
        body = {"prompt_note": "结构化摘要，走步整包未放入提示", **slim}
    text = json.dumps(body, ensure_ascii=False, default=str)
    if limit is None or len(text) <= limit:
        return text
    shrunk = _shrink_extreme(slim, 0)
    packed: dict[str, Any] = {"prompt_note": "单次结果超过上下文安全阀，已再压缩"}
    if isinstance(shrunk, dict):
        packed.update(shrunk)
    else:
        packed["value"] = shrunk
    text = json.dumps(packed, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return text
    card = _scalar_card(packed)
    text = json.dumps(card, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return text
    return text[:limit] + "…"


def live_chars(messages: list[dict[str, Any]]) -> int:
    return _live_chars(messages)


def fit_live_messages(messages: list[dict[str, Any]], budget: int) -> None:
    """Let this turn's older tool payloads yield once the live call exceeds the valve."""
    note = "本轮较早的工具结果已让出上下文"
    guard = 0
    while _live_chars(messages) > budget and guard < 24:
        guard += 1
        tools = [item for item in messages if item.get("role") == "tool"]
        pool = tools[:-1] if len(tools) > 1 else []
        victim = next((item for item in pool if note not in str(item.get("content") or "")), None)
        if victim is None:
            break
        victim["content"] = json.dumps({"prompt_note": note}, ensure_ascii=False)


def _strip_packets(value: Any, depth: int, omitted: dict[str, bool]) -> Any:
    if depth > 12:
        omitted["hit"] = True
        return "…"
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if _drop_key(str(key)):
                omitted["hit"] = True
                continue
            if key == "metrics" and isinstance(item, dict):
                nested = {"hit": False}
                stripped = _strip_packets(item, depth + 1, nested)
                if nested["hit"]:
                    omitted["hit"] = True
                    card = walk_card(
                        {"metrics": item, "reasons": item.get("reasons") or [], "passed": item.get("passed")}
                    )
                    out[key] = {field: card[field] for field in card if not _drop_key(str(field))}
                else:
                    out[key] = stripped
                continue
            out[str(key)] = _strip_packets(item, depth + 1, omitted)
        return out
    if isinstance(value, list):
        return [_strip_packets(item, depth + 1, omitted) for item in value]
    return value


def _shrink_extreme(value: Any, depth: int) -> Any:
    if depth > 6:
        return "…"
    if isinstance(value, dict):
        return {
            str(key): _shrink_extreme(item, depth + 1)
            for key, item in value.items()
            if not _drop_key(str(key))
        }
    if isinstance(value, list):
        if len(value) > 12:
            return {
                "omitted_list": True,
                "n": len(value),
                "head": [_shrink_extreme(item, depth + 1) for item in value[:3]],
            }
        return [_shrink_extreme(item, depth + 1) for item in value]
    if isinstance(value, str) and len(value) > 500:
        return value[:500] + "…"
    return value


def _drop_key(key: str) -> bool:
    return key in PACKET_KEYS or key.endswith("_curve") or key.endswith("_curves")


def _split_turns(
    turns: list[dict[str, Any]],
    summary: str,
    room: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if _block_chars(summary, turns) <= room:
        return [], turns
    kept: list[dict[str, Any]] = [turns[-1]]
    used = _turn_chars(turns[-1])
    for item in reversed(turns[:-1]):
        cost = _turn_chars(item)
        if len(summary) + 600 + used + cost > room:
            break
        kept.append(item)
        used += cost
    kept.reverse()
    return turns[: len(turns) - len(kept)], kept


def _block_chars(summary: str, turns: list[dict[str, Any]]) -> int:
    return len(summary) + sum(_turn_chars(item) for item in turns)


def _turn_chars(item: dict[str, Any]) -> int:
    return len(str(item.get("content") or "")) + len(str(item.get("tool") or ""))


def _live_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for item in messages:
        total += len(str(item.get("content") or ""))
        calls = item.get("tool_calls")
        if calls:
            total += len(json.dumps(calls, ensure_ascii=False, default=str))
    return total


def _scalar_card(payload: dict[str, Any]) -> dict[str, Any]:
    card: dict[str, Any] = {"prompt_note": "结构化摘要，走步整包未放入提示"}
    for key, value in payload.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            card[key] = value
    return card


def _clip(text: str, limit: int) -> str:
    flat = " ".join(str(text).split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def _uniq(existing: str, extra: list[str], cap: int) -> str:
    items: list[str] = []
    for part in existing.split("、"):
        text = part.strip()
        if text and text not in items:
            items.append(text)
    for part in extra:
        text = " ".join(str(part).split())
        if text and text not in items:
            items.append(text)
    if len(items) > cap:
        items = items[-cap:]
    return "、".join(items)
