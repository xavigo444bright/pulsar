"""Layer 4 failures and layer 5 lessons are required at research start.

This is code, not a prompt hint. Skipping either layer raises.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

LAYER4_MARK = "必读·第四层相关失败"
LAYER5_MARK = "必读·第五层教训"


class RequiredReadingError(RuntimeError):
    """Research started without loading layer 4 or layer 5."""


@dataclass
class RequiredReading:
    lessons: list[dict[str, Any]]
    memories_by_sleeve: dict[str, list[dict[str, Any]]]
    loaded: bool = True
    layer4: str = "memories"
    layer5: str = "self_improve_lessons"

    def for_sleeve(self, sleeve_id: str) -> list[dict[str, Any]]:
        return list(self.memories_by_sleeve.get(sleeve_id) or [])

    def lessons_for_researcher(self) -> list[dict[str, Any]]:
        return list(self.lessons[:8])


def load_required_reading(
    db: Any,
    sleeve_ids: list[str] | tuple[str, ...],
    harness_by_sleeve: dict[str, Any],
    factor_ids: list[str] | tuple[str, ...] | None = None,
) -> RequiredReading:
    """Always load both layers. Empty tables still count as read."""

    from pulsar.research.archive import memories_for_research

    lessons = list(db.list_self_improve_lessons(8))
    memories_by_sleeve: dict[str, list[dict[str, Any]]] = {}
    focus = list(factor_ids) if factor_ids else None
    for sid in sleeve_ids:
        harness = harness_by_sleeve.get(sid)
        topk = int(harness.memory_topk) if harness is not None else 8
        ids = focus
        if ids is None and harness is not None:
            ids = [spec.id for spec in harness.universe()]
        memories_by_sleeve[str(sid)] = memories_for_research(db, str(sid), topk, ids)
    return RequiredReading(lessons=lessons, memories_by_sleeve=memories_by_sleeve)


def assert_required_reading(reading: RequiredReading | None) -> RequiredReading:
    if reading is None or not reading.loaded:
        raise RequiredReadingError("研究循环启动必须读入第五层教训和第四层相关失败")
    if reading.lessons is None:
        raise RequiredReadingError("第五层教训未读入研究循环")
    if reading.memories_by_sleeve is None:
        raise RequiredReadingError("第四层相关失败未读入研究循环")
    return reading


def assert_prompt_read(prompt: str | None) -> None:
    text = str(prompt or "")
    missing: list[str] = []
    if LAYER5_MARK not in text:
        missing.append("第五层教训")
    if LAYER4_MARK not in text:
        missing.append("第四层相关失败")
    if missing:
        raise RequiredReadingError("研究循环漏读：" + "、".join(missing))
