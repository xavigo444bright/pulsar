"""Family season: schedule catalog horses against the sleeve champion.

RSI(14) is the seed champion, not a frozen ruler. Code owns the race.
The LLM does not invent horses.
"""

from __future__ import annotations

from typing import Any

from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import candidate_universe, spec_by_id
from pulsar.research.sources import SOURCE_GAPS, source_gap_notes


def season_horses() -> list[FactorSpec]:
    return list(candidate_universe())


def schedule_horses(universe: list[FactorSpec], champion_id: str) -> list[FactorSpec]:
    """Noise first (must fail), then challengers, defending champion last."""
    champ = str(champion_id or BASELINE_ID)
    noise = [spec for spec in universe if spec.kind == "noise"]
    rest = [spec for spec in universe if spec.kind != "noise" and spec.id != champ]
    defence = [spec for spec in universe if spec.id == champ]
    return [*noise, *rest, *defence]


def champion_id_or_seed(stored: str | None) -> str:
    fid = str(stored or "").strip()
    if fid and spec_by_id(fid) is not None:
        return fid
    return BASELINE_ID


def match_note(challenger: FactorSpec, incumbent_id: str, state: str, belt_changed: bool) -> str:
    name = challenger.name
    if challenger.kind == "noise":
        return f"{name} 是噪声对照，不能戴冠军。"
    if challenger.id == incumbent_id:
        return f"{name} 本场是卫冕。看挑战者有没有赢过它。"
    if belt_changed:
        return f"{name} 击败现任 {incumbent_id}，换冠。"
    if state == "paper":
        return f"{name} 赢过现在最好的，入选模拟盘。"
    if state == "rejected":
        return f"{name} 未击败现任 {incumbent_id}。"
    return f"{name} 对 {incumbent_id}：{state}"


def season_gaps() -> list[dict[str, str]]:
    return list(SOURCE_GAPS)


def public_season(detail: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": bool(detail.get("ok", True)),
        "champions": dict(detail.get("champions") or {}),
        "matches": list(detail.get("matches") or []),
        "source_gaps": list(detail.get("source_gaps") or source_gap_notes()),
        "paper": list(detail.get("paper") or []),
        "rejected": list(detail.get("rejected") or []),
    }
