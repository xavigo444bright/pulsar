"""Per-round context capacity loop.

Measure live prompt size, yield older tool payloads, then clip early turns.
Pinned coaching lives in the system message and is not yielded.
"""

from __future__ import annotations

from typing import Any

from pulsar.agents.compress import (
    chars_to_tokens,
    fit_live_messages,
    live_chars,
    messages_tokens,
)

CLIP_NOTE = "本轮较早的对话已让出上下文"
PRESSURE_ZH = {"ok": "宽裕", "tight": "偏紧", "full": "已满"}
COMPACT_NOTICE_ZH = "较早对话与工具细节已自动整理"
COMPACT_FLUSHED_NOTICE_ZH = "较早对话与工具细节已自动整理，关键经验已记入长期记忆"


def compaction_notice(compacted: bool, flushed_n: int = 0) -> str:
    if not compacted:
        return ""
    if int(flushed_n or 0) > 0:
        return COMPACT_FLUSHED_NOTICE_ZH
    return COMPACT_NOTICE_ZH


def pressure_of(used: int, budget: int) -> str:
    if budget <= 0:
        return "full"
    ratio = used / budget
    if ratio > 0.95:
        return "full"
    if ratio > 0.8:
        return "tight"
    return "ok"


def snapshot(
    messages: list[dict[str, Any]],
    budget: int,
    *,
    model: str | None = None,
    budget_tokens: int | None = None,
    compacted: bool = False,
    flushed_n: int = 0,
    notice_zh: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    used = live_chars(messages)
    used_tokens = messages_tokens(messages)
    pressure = pressure_of(used, budget)
    did_compact = bool(compacted)
    flushed = max(0, int(flushed_n or 0))
    resolved_tokens = int(budget_tokens) if budget_tokens is not None else chars_to_tokens(int(budget))
    notice = str(notice_zh) if notice_zh is not None else compaction_notice(did_compact, flushed)
    return {
        "budget": int(budget),
        "used": used,
        "pressure": pressure,
        "pressure_zh": PRESSURE_ZH[pressure],
        "model": str(model or ""),
        "budget_tokens": resolved_tokens,
        "used_tokens": used_tokens,
        "compacted": did_compact,
        "flushed_n": flushed,
        "notice_zh": notice,
        **extra,
    }


def manage(
    messages: list[dict[str, Any]],
    budget: int,
    *,
    model: str | None = None,
    budget_tokens: int | None = None,
    history_compacted: bool = False,
    flushed_n: int = 0,
) -> dict[str, Any]:
    """Mutate this round's messages until they fit, or until nothing else can yield."""
    before = live_chars(messages)
    yielded = 0
    folded = 0
    if before > budget * 0.8:
        fit_live_messages(messages, budget)
        if live_chars(messages) < before:
            yielded = 1
    used = live_chars(messages)
    guard = 0
    while used > budget and guard < 16:
        guard += 1
        victim = _oldest_bulky(messages)
        if victim is None:
            break
        victim["content"] = _clip_content(victim.get("content"))
        folded += 1
        used = live_chars(messages)
    compacted = bool(history_compacted or yielded > 0 or folded > 0)
    return snapshot(
        messages,
        budget,
        model=model,
        budget_tokens=budget_tokens,
        compacted=compacted,
        flushed_n=flushed_n,
        yielded=yielded,
        folded=folded,
        before=before,
    )


def prompt_line(ctx: dict[str, Any] | None) -> str:
    if not ctx:
        return ""
    return (
        f"上下文容量 {ctx.get('used')}/{ctx.get('budget')} · {ctx.get('pressure_zh') or PRESSURE_ZH.get(str(ctx.get('pressure') or 'ok'), '宽裕')}。"
        "偏紧时让出较早工具结果；已满时再折早段。钉住的调教不让出。"
    )


def _oldest_bulky(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    if len(messages) <= 2:
        return None
    pool = messages[1:-2] if len(messages) > 3 else messages[1:-1]
    bulky = [item for item in pool if _is_bulky(item, 500)]
    if bulky:
        return bulky[0]
    mild = [item for item in pool if _is_bulky(item, 80)]
    return mild[0] if mild else None


def _is_bulky(item: dict[str, Any], floor: int) -> bool:
    if item.get("role") == "system":
        return False
    content = str(item.get("content") or "")
    if CLIP_NOTE in content:
        return False
    return len(content) > floor


def _clip_content(raw: Any) -> str:
    text = " ".join(str(raw or "").split())
    head = text[:400] + ("…" if len(text) > 400 else "")
    return f"{CLIP_NOTE}：{head}"
