"""失败记忆：记下哪一类、什么参数、为什么不行。同类不再反复试。"""

from __future__ import annotations

import json
from typing import Any

from pulsar.research.rsi.family import FactorSpec
from pulsar.research.user_horses import KIND_ZH


def params_text(spec: FactorSpec) -> str:
    parts = [f"{key}={value}" for key, value in (spec.params or {}).items()]
    return "，".join(parts) if parts else "默认"


def failure_why(spec: FactorSpec, reason: str) -> str:
    from pulsar.research.archive import reason_label

    kind = KIND_ZH.get(spec.kind, spec.kind)
    label = reason_label(reason) or reason
    if reason == "kin_of_failed_horse":
        label = "和已经失败的太像"
    return f"{kind}。参数 {params_text(spec)}。{label}。同类不要再试。"


def record_failure(
    db: Any,
    spec: FactorSpec,
    sleeve_id: str,
    reason: str,
    *,
    market_state: str | None = None,
    conditions: dict[str, Any] | None = None,
) -> None:
    applicability = dict(conditions or {})
    if market_state:
        applicability.setdefault("market_state", market_state)
    applicability.setdefault("sleeve_id", sleeve_id)
    applicability.setdefault("note", "这一段行情上的失败记录，不是把参数写死。")
    db.remember_failure(
        spec.name,
        reason,
        spec.id,
        sleeve_id,
        kind=spec.kind,
        family=spec.family,
        params=json.dumps(spec.params or {}, ensure_ascii=False),
        why=failure_why(spec, reason),
        market_state=market_state,
        conditions=applicability,
    )


def kin_of_failures(
    spec: FactorSpec,
    memories: list[dict[str, Any]] | None,
    *,
    champion_id: str | None = None,
) -> dict[str, Any] | None:
    """同一类（kind）在这条资产线上已经失败过，就视为近亲。"""
    if spec.kind == "noise":
        return None
    if champion_id and spec.id == champion_id:
        return None
    kind = str(spec.kind or "")
    for row in memories or []:
        if str(row.get("kind") or "") != kind:
            continue
        return row
    return None
