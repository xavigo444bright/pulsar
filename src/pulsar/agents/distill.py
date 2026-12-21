"""P4 跨会话自动沉淀与新会话自动召回。

严守边界：
- 仅沉淀有真实研究信号的会话结论，复用 compaction 的问句/假设句/缩写过滤，不写入闲聊垃圾；
- 沉淀文档统一写入 HybridMemoryIndex（source_table="session_notes", kind="session_note"），固定 promotion_eligible=False；
- 召回严格遵循跨资产线硬隔离、as_of 防前视硬锁，并透出环境切换与换冠漂移提醒；
- 无模型钥匙或断网时完全离线可跑。
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from pulsar.agents.compaction import (
    _AST_ANY_RE,
    _QUANT_CONTEXT_RE,
    _declarative_clauses,
    _extract_entities,
    extract_compaction_memories,
    sleeve_from_asteroid_id,
)
from pulsar.agents.compress import parse_summary
from pulsar.agents.thought_chain import CHAIN_TOOLS
from pulsar.research.hybrid_memory import (
    HybridMemoryIndex,
    content_digest,
    normalize_doc_ts,
)

_RESULT_HINT_RE = re.compile(
    r"(击败|赢过|未击败|没赢过|通过|未通过|失败|回撤|换手|夏普|Sharpe|缺口|过时|"
    r"晋升|冠军|留出|走步|结论|有效|不建议|暂停|确认|收益|盈亏|模拟)",
    re.IGNORECASE,
)


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def _clip(text: Any, limit: int) -> str:
    flat = _norm(text)
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def _dominant(counter: Counter[str]) -> str | None:
    if not counter:
        return None
    return counter.most_common(1)[0][0]


def distill_session(
    db: Any,
    session_id: str,
    *,
    memory_index: HybridMemoryIndex | None = None,
    summarizer: Callable[[str], str | None] | None = None,
    regime_fn: Callable[[str | None, str | None], str | None] | None = None,
    champion_fn: Callable[[str | None], str | None] | None = None,
    min_messages: int = 4,
) -> dict[str, Any]:
    """将已结束或历史活跃会话提炼为一条结构化 session_note 并幂等写入 HybridMemoryIndex。"""
    sid = str(session_id or "").strip()
    if not sid or db is None:
        return {"ok": False, "distilled": False, "reason": "unknown_session"}
    session = db.get_chat_session(sid)
    if session is None:
        return {"ok": False, "distilled": False, "reason": "unknown_session"}

    raw_messages = db.list_chat_messages(sid, limit=200)
    turns = [
        item
        for item in raw_messages
        if isinstance(item, dict)
        and item.get("role") in {"user", "assistant"}
        and _norm(item.get("content"))
    ]
    if len(turns) < max(1, int(min_messages)):
        return {"ok": True, "distilled": False, "reason": "too_short"}

    idx = memory_index if memory_index is not None else HybridMemoryIndex(db)

    asteroids: list[str] = []
    tools: list[str] = []
    sleeve_counts: Counter[str] = Counter()
    symbol_counts: Counter[str] = Counter()
    conclusions: list[str] = []
    cautions: list[str] = []

    extracted = extract_compaction_memories(turns)
    for item in extracted.get("positive") or []:
        body = _clip(item.get("body"), 120)
        if body and body not in conclusions:
            conclusions.append(body)
    for item in extracted.get("negative") or []:
        why = _clip(item.get("why"), 120)
        if why and why not in cautions:
            cautions.append(why)
        if item.get("sleeve_id"):
            sleeve_counts[str(item["sleeve_id"])] += 2
        if item.get("symbol"):
            symbol_counts[str(item["symbol"])] += 2

    has_quant_declarative = bool(conclusions or cautions)
    for item in turns:
        role = str(item.get("role") or "")
        content = _norm(item.get("content"))
        tool = str(item.get("tool") or "").strip()
        if tool and tool not in CHAIN_TOOLS and tool not in tools:
            tools.append(tool)

        clauses = _declarative_clauses(content)
        if not clauses:
            continue
        decl_blob = " ".join(clauses)

        for ast_id in _AST_ANY_RE.findall(decl_blob):
            if ast_id not in asteroids:
                asteroids.append(ast_id)
            ast_sleeve = sleeve_from_asteroid_id(ast_id)
            if ast_sleeve:
                sleeve_counts[ast_sleeve] += 2

        s_id, f_id, sym = _extract_entities(decl_blob)
        if s_id:
            sleeve_counts[s_id] += 1
        if sym:
            symbol_counts[sym] += 1
        if s_id or f_id or sym or _QUANT_CONTEXT_RE.search(decl_blob):
            has_quant_declarative = True

        if role == "assistant":
            for clause in clauses:
                if len(clause) < 8:
                    continue
                if _QUANT_CONTEXT_RE.search(clause) or _RESULT_HINT_RE.search(clause):
                    clipped = _clip(clause, 120)
                    if clipped not in conclusions and clipped not in cautions:
                        conclusions.append(clipped)
                    if len(conclusions) >= 4:
                        break

    # 若会话有折叠后的五栏摘要，补充其中的锚点与结论
    prior_summary = str(session.get("summary") or "").strip()
    if prior_summary:
        parsed = parse_summary(prior_summary)
        for ast_id in _AST_ANY_RE.findall(parsed.get("对准") or ""):
            if ast_id not in asteroids:
                asteroids.append(ast_id)
            ast_sleeve = sleeve_from_asteroid_id(ast_id)
            if ast_sleeve:
                sleeve_counts[ast_sleeve] += 1
        if parsed.get("结论") and _QUANT_CONTEXT_RE.search(parsed["结论"]):
            has_quant_declarative = True
            c_text = _clip(parsed["结论"], 120)
            if c_text not in conclusions:
                conclusions.append(c_text)
        if parsed.get("未完成") and _QUANT_CONTEXT_RE.search(parsed["未完成"]):
            u_text = _clip(parsed["未完成"], 100)
            if u_text not in cautions:
                cautions.append(u_text)

    # 闲聊/纯问句过滤：没有任何研究实体、有效工具或量化结论，不写入索引
    if not (has_quant_declarative or asteroids or sleeve_counts or symbol_counts or tools):
        return {"ok": True, "distilled": False, "reason": "no_research_signal"}

    main_sleeve = _dominant(sleeve_counts)
    main_symbol = _dominant(symbol_counts)
    session_title = _clip(session.get("title") or "研究会话", 48)
    title = f"会话沉淀 · {session_title}"

    scope_bits: list[str] = []
    if main_sleeve:
        scope_bits.append(f"资产线 {main_sleeve}")
    if main_symbol:
        scope_bits.append(f"标的 {main_symbol}")
    if asteroids:
        scope_bits.append("小行星 " + "、".join(asteroids[:4]))
    if tools:
        scope_bits.append("工具 " + "、".join(tools[:4]))

    body_parts: list[str] = []
    if scope_bits:
        body_parts.append("涉及：" + "，".join(scope_bits))
    if conclusions:
        body_parts.append("结论：" + "；".join(conclusions[:3]))
    if cautions:
        body_parts.append("下次注意：" + "；".join(cautions[:2]))
    deterministic_body = _clip("。".join(body_parts), 380)
    if not deterministic_body:
        return {"ok": True, "distilled": False, "reason": "no_research_signal"}

    body = deterministic_body
    if callable(summarizer):
        try:
            refined = _clip(summarizer(deterministic_body), 380)
            if refined and len(refined) >= 12:
                body = refined
        except Exception:  # noqa: BLE001
            body = deterministic_body

    last_ts_raw = turns[-1].get("created") or session.get("updated") or session.get("created")
    last_ts_iso = normalize_doc_ts(last_ts_raw)
    doc_id = f"session_notes:{sid}"
    digest = content_digest(title, body)

    existing = db.fetchone(
        "SELECT doc_id, content_hash, published_at FROM memory_docs WHERE doc_id = ?",
        (doc_id,),
    )
    if (
        existing is not None
        and str(existing.get("content_hash") or "") == digest
        and str(existing.get("published_at") or "") == last_ts_iso
    ):
        return {
            "ok": True,
            "distilled": False,
            "reason": "up_to_date",
            "doc_id": doc_id,
            "promotion_eligible": False,
        }

    regime_tag: str | None = None
    if callable(regime_fn) and main_sleeve:
        try:
            regime_tag = regime_fn(main_sleeve, main_symbol)
        except Exception:  # noqa: BLE001
            regime_tag = None

    champion_id: str | None = None
    if callable(champion_fn) and main_sleeve:
        try:
            champion_id = champion_fn(main_sleeve)
        except Exception:  # noqa: BLE001
            champion_id = None

    doc = idx.upsert_doc(
        source_table="session_notes",
        source_id=sid,
        sleeve_id=main_sleeve,
        symbol=main_symbol,
        kind="session_note",
        subkind="note",
        title=title,
        body=body,
        published_at=last_ts_iso,
        created_at=last_ts_iso,
        valid_until=None,
        status="active",
        champion_id=champion_id,
        regime_tag=regime_tag,
    )
    return {
        "ok": True,
        "distilled": True,
        "doc_id": doc_id,
        "doc": doc,
        "promotion_eligible": False,
    }


def recall_cross_session(
    memory_index: HybridMemoryIndex | None,
    *,
    query: str,
    current_session_id: str | None = None,
    sleeve_id: str | None = None,
    symbol: str | None = None,
    as_of: str | None = None,
    current_regime: str | None = None,
    current_champion_id: str | None = None,
    regime_fn: Callable[[str | None, str | None], str | None] | None = None,
    champion_fn: Callable[[str | None], str | None] | None = None,
    limit: int = 4,
    now: str | None = None,
) -> list[dict[str, Any]]:
    """按本句问题 + 焦点资产线/标的 + as_of 防前视硬锁，自动召回跨会话高相关研究记忆。"""
    if memory_index is None:
        return []
    clean_q = _norm(query)
    eff_sleeve = str(sleeve_id or "").strip() or None
    eff_symbol = str(symbol or "").strip().upper() or None

    if (not eff_sleeve or not eff_symbol) and clean_q:
        q_sleeve, _q_factor, q_symbol = _extract_entities(clean_q)
        if not eff_sleeve and q_sleeve:
            eff_sleeve = q_sleeve
        if not eff_symbol and q_symbol:
            eff_symbol = q_symbol

    if not clean_q and not eff_sleeve and not eff_symbol:
        return []

    eff_regime = current_regime
    if eff_regime is None and callable(regime_fn) and eff_sleeve:
        try:
            eff_regime = regime_fn(eff_sleeve, eff_symbol)
        except Exception:  # noqa: BLE001
            eff_regime = None

    eff_champ = current_champion_id
    if eff_champ is None and callable(champion_fn) and eff_sleeve:
        try:
            eff_champ = champion_fn(eff_sleeve)
        except Exception:  # noqa: BLE001
            eff_champ = None

    cap = max(1, min(int(limit or 4), 8))
    try:
        memory_index.sync_from_db()
        hits = memory_index.search(
            query=clean_q,
            sleeve_id=eff_sleeve,
            symbol=eff_symbol,
            kinds=("session_note", "failure_memory", "sputnik_intel"),
            as_of=as_of,
            limit=cap + 2,
            include_global_coaching=False,
            current_regime=eff_regime,
            current_champion_id=eff_champ,
            now=now,
        )
    except Exception:  # noqa: BLE001
        return []

    skip_id = f"session_notes:{current_session_id}" if current_session_id else ""
    out: list[dict[str, Any]] = []
    for card in hits:
        if skip_id and str(card.get("doc_id") or "") == skip_id:
            continue
        out.append(card)
        if len(out) >= cap:
            break
    return out


def format_recalled_memories(cards: list[dict[str, Any]] | None) -> str:
    """将自动召回的跨会话记忆卡片格式化为精简提示区块。"""
    if not cards:
        return ""
    lines = ["跨会话相关研究记忆（自动召回 · 仅作研究参考，不进晋升）："]
    for card in cards:
        day = str(card.get("published_at") or "")[:10] or "—"
        sleeve = str(card.get("sleeve_id") or "全局")
        title = _clip(card.get("title") or "", 64)
        body = _clip(card.get("body") or "", 200)
        warnings = [
            *(str(tag) for tag in (card.get("stale_tags") or []) if tag),
            *(str(warn) for warn in (card.get("drift_warnings") or []) if warn),
        ]
        warn_txt = f"（提醒：{'；'.join(warnings)}）" if warnings else ""
        lines.append(f"- [{day} · {sleeve}] {title}：{body}{warn_txt}")
    return "\n".join(lines) + "\n"
