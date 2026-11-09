"""Honest data gaps. Synthetic tape stays labeled. Sentiment never becomes a promotion input."""

from __future__ import annotations

from typing import Any

from pulsar.markets.tapes import RESEARCH_TAPES, STORED_TAPES
from pulsar.sleeves import SLEEVE_BY_ID

REAL_TAPES = RESEARCH_TAPES


def data_gaps(sleeve_tapes: dict[str, str] | None, *, sentiment_ready: bool) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    for sid, tape in (sleeve_tapes or {}).items():
        sleeve = SLEEVE_BY_ID.get(str(sid))
        if sleeve is None:
            continue
        source = str(tape or "synthetic")
        if source in STORED_TAPES:
            gaps.append(
                {
                    "kind": "tape_stale",
                    "sleeve_id": sleeve.id,
                    "tape": source,
                    "label": sleeve.label_zh,
                    "note": (
                        f"{sleeve.label_zh}用的是本地已存真K线，不是此刻通道。"
                        "没有编K线。对照按已存序列，不当成此刻成交价。"
                    ),
                }
            )
            continue
        if source in RESEARCH_TAPES:
            continue
        gaps.append(
            {
                "kind": "tape",
                "sleeve_id": sleeve.id,
                "tape": "synthetic",
                "label": sleeve.label_zh,
                "note": (
                    f"{sleeve.label_zh}走合成盘口，不是真K线。"
                    "没有补造K线来冒充实盘。这次对照不能当成实盘证据。"
                ),
            }
        )
    if not sentiment_ready:
        gaps.append(
            {
                "kind": "sentiment",
                "note": "舆情源未接。没有编造舆情。",
            }
        )
    return gaps


def gap_notes(gaps: list[dict[str, Any]] | None) -> list[str]:
    return [str(row.get("note") or "") for row in gaps or [] if row.get("note")]
