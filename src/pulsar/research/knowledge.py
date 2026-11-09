"""Sleeve knowledge cards. A catalog in the prompt; one sleeve expanded when that sleeve is in play.

Sources already on disk: family rules, mining notes, harness plan, lessons, walk-forward summaries.
Not a vector store and not an outside encyclopedia. The walk-forward packet stays in the table.
"""

from __future__ import annotations

import json
from typing import Any

from pulsar.research.archive import PACKET_KEYS, mining_card, walk_card
from pulsar.research.rsi.formula import factor_catalog
from pulsar.sleeves import SLEEVE_BY_ID, SLEEVES

NOTE_CAP = 8
LESSON_CAP = 4
WALK_CAP = 3
PLAN_CAP = 500


def knowledge_catalog(db: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        card = sleeve_card(db, sleeve.id)
        rows.append(
            {
                "sleeve_id": sleeve.id,
                "label": sleeve.label_zh,
                "symbol": sleeve.symbol,
                "notes": len(card.get("notes") or []),
                "walks": len(card.get("walks") or []),
                "lessons": len(card.get("lessons") or []),
                "has_plan": bool(card.get("plan")),
            }
        )
    return rows


def sleeve_card(db: Any, sleeve_id: str) -> dict[str, Any]:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if sleeve is None:
        return {"ok": False, "reason": "unknown_sleeve", "sleeve_id": sleeve_id}
    formulas = [
        {"id": row["id"], "rule": row["rule"]}
        for row in factor_catalog()
        if row.get("id") and row.get("rule")
    ]
    return {
        "ok": True,
        "sleeve_id": sleeve.id,
        "label": sleeve.label_zh,
        "symbol": sleeve.symbol,
        "plan": _plan(db, sleeve.id),
        "formulas": formulas,
        "notes": _notes(db, sleeve.id),
        "lessons": _lessons(db, sleeve.id),
        "walks": _walks(db, sleeve.id),
    }


def render_catalog(rows: list[dict[str, Any]]) -> str:
    lines = ["知识卡片目录（未展开）："]
    for row in rows:
        plan = "有说明书" if row.get("has_plan") else "说明书空"
        lines.append(
            f"- {row.get('label')} {row.get('sleeve_id')} · 笔记 {row.get('notes')} · "
            f"走步 {row.get('walks')} · 教训 {row.get('lessons')} · {plan}"
        )
    return "\n".join(lines)


def render_sleeve_card(card: dict[str, Any]) -> str:
    if not card.get("ok"):
        return "没有这条资产线的知识卡片。"
    lines = [
        f"知识卡片 · {card.get('label')}（{card.get('sleeve_id')}）",
        "本轮必读。其他资产线只在目录里。走步整包不在这张卡片里。",
        "说明书：" + (str(card.get("plan") or "").strip() or "还没有经营计划。"),
        "目录公式：",
    ]
    for row in card.get("formulas") or []:
        lines.append(f"- {row.get('id')}：{row.get('rule')}")
    lines.append("挖掘笔记：")
    notes = card.get("notes") or []
    if not notes:
        lines.append("- 还没有笔记。")
    for note in notes:
        bits = [str(note.get("asteroid_id") or "")]
        if note.get("hypothesis"):
            bits.append(str(note["hypothesis"]))
        if note.get("next_action"):
            bits.append(f"下一步 {note['next_action']}")
        lines.append("- " + " · ".join(bit for bit in bits if bit))
    lines.append("教训：")
    lessons = card.get("lessons") or []
    if not lessons:
        lines.append("- 还没有教训。")
    for text in lessons:
        lines.append(f"- {text}")
    lines.append("走步摘要：")
    walks = card.get("walks") or []
    if not walks:
        lines.append("- 还没有走步摘要。")
    for walk in walks:
        gate = "过门" if walk.get("passed") else "未过门"
        reasons = "、".join(str(item) for item in (walk.get("reasons_zh") or walk.get("reasons") or []))
        lines.append(f"- {walk.get('id')} {gate}" + (f" · {reasons}" if reasons else ""))
    return "\n".join(lines)


def _plan(db: Any, sleeve_id: str) -> str:
    version = db.current_harness_version(sleeve_id)
    if version is None:
        return ""
    row = db.load_harness_snapshot(sleeve_id, version)
    if not row:
        return ""
    raw = row.get("spec")
    try:
        spec = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except json.JSONDecodeError:
        spec = {}
    return " ".join(str(spec.get("notes") or "").split())[:PLAN_CAP]


def _notes(db: Any, sleeve_id: str) -> list[dict[str, Any]]:
    ranked: list[tuple[int, dict[str, Any]]] = []
    for row in db.list_asteroids():
        if str(row.get("sleeve_id") or "") != sleeve_id:
            continue
        card = mining_card(row)
        if not card:
            continue
        locked = 0 if card.get("hypothesis_locked") else 1
        filled = 0 if card.get("narrative") or card.get("next_action") else 1
        ranked.append((locked, filled, str(card.get("asteroid_id") or ""), card))
    ranked.sort()
    return [card for _, _, _, card in ranked[:NOTE_CAP]]


def _lessons(db: Any, sleeve_id: str) -> list[str]:
    exact: list[str] = []
    shared: list[str] = []
    for row in db.list_self_improve_lessons(40):
        text = " ".join(str(row.get("lesson") or "").split())
        if not text:
            continue
        owner = str(row.get("sleeve_id") or "")
        if owner == sleeve_id:
            exact.append(text[:240])
        elif not owner:
            shared.append(text[:240])
    return (exact + shared)[:LESSON_CAP]


def _walks(db: Any, sleeve_id: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for row in db.list_asteroid_backtests(sleeve_id=sleeve_id, limit=WALK_CAP):
        card = {key: value for key, value in walk_card(row).items() if key not in PACKET_KEYS}
        if card:
            cards.append(card)
    return cards
