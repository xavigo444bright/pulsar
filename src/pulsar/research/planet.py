"""Strategy planets: catalog legs, conservative/aggressive style, and local stops."""

from __future__ import annotations

import json
from typing import Any

from pulsar.research.rsi.family import FactorSpec
from pulsar.research.rsi.miner import candidate_universe

STYLES = ("conservative", "aggressive")
STYLE_ZH = {"conservative": "保守", "aggressive": "激进"}
DEFAULT_STOPS = {
    "conservative": (0.03, 0.06),
    "aggressive": (0.08, 0.16),
}


def allowed_factors() -> dict[str, FactorSpec]:
    return {spec.id: spec for spec in candidate_universe() if spec.kind != "noise"}


class _LiveAllowed:
    """Catalog lookup that sees user-granted horses after bind_user_horses."""

    def _fresh(self) -> dict[str, FactorSpec]:
        return allowed_factors()

    def __contains__(self, key: object) -> bool:
        return str(key) in self._fresh()

    def __getitem__(self, key: str) -> FactorSpec:
        return self._fresh()[str(key)]

    def get(self, key: str, default: Any = None) -> Any:
        return self._fresh().get(str(key), default)

    def keys(self):
        return self._fresh().keys()

    def values(self):
        return self._fresh().values()

    def items(self):
        return self._fresh().items()

    def __iter__(self):
        return iter(self._fresh())

    def __len__(self) -> int:
        return len(self._fresh())


ALLOWED_FACTORS = _LiveAllowed()


def parse_legs(row: dict[str, Any] | None) -> list[str]:
    if not row:
        return []
    raw = row.get("legs")
    legs: list[str] = []
    if isinstance(raw, str) and raw.strip():
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            loaded = []
        if isinstance(loaded, list):
            legs = [str(item) for item in loaded]
    elif isinstance(raw, list):
        legs = [str(item) for item in raw]
    if not legs and row.get("factor_id"):
        legs = [str(row["factor_id"])]
    return sanitize_legs(legs)


def sanitize_legs(factor_ids: list[str]) -> list[str]:
    allowed = allowed_factors()
    out: list[str] = []
    for factor_id in factor_ids:
        if factor_id in allowed and factor_id not in out:
            out.append(factor_id)
    return out


def mix_asteroid_id(sleeve_id: str, factor_ids: list[str]) -> str:
    legs = sanitize_legs(factor_ids)
    return f"ast_mix_{sleeve_id}_{'_'.join(legs)}"


def is_mix(asteroid_id: str) -> bool:
    return str(asteroid_id).startswith("ast_mix_")


def normalize_style(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    if text in {"aggressive", "激进", "疯狂", "wild"}:
        return "aggressive"
    return "conservative"


def size_mult(style: str) -> float:
    return 1.0 if normalize_style(style) == "aggressive" else 0.5


def resolve_stops(style: str, stop_loss_pct: Any, take_profit_pct: Any) -> tuple[float, float]:
    defaults = DEFAULT_STOPS[normalize_style(style)]
    sl = _pct(stop_loss_pct, defaults[0])
    tp = _pct(take_profit_pct, defaults[1])
    return sl, tp


def combine_raw(signs: list[float], style: str) -> float:
    if not signs:
        return 0.0
    if normalize_style(style) == "aggressive":
        total = sum(signs)
        if total > 0:
            return 1.0
        if total < 0:
            return -1.0
        return 0.0
    if any(value == 0 for value in signs):
        return 0.0
    if all(value > 0 for value in signs):
        return 1.0
    if all(value < 0 for value in signs):
        return -1.0
    return 0.0


def hit_stop(avg: float, mark: float, qty: float, stop_loss_pct: float, take_profit_pct: float) -> str | None:
    if avg <= 0 or abs(qty) < 1e-12:
        return None
    move = (mark - avg) / avg
    if qty < 0:
        move = -move
    if stop_loss_pct > 0 and move <= -stop_loss_pct:
        return "stop_loss"
    if take_profit_pct > 0 and move >= take_profit_pct:
        return "take_profit"
    return None


def book_is_synthetic(fills: list[dict[str, Any]]) -> bool:
    if not fills:
        return False
    from pulsar.markets.tapes import is_research_tape

    return any(not is_research_tape(str(row.get("tape") or "synthetic")) for row in fills)


def mix_board_state(legs: list[str], sleeve_id: str, board: dict[tuple[str, str], str]) -> str:
    states = [board.get((factor_id, sleeve_id)) for factor_id in legs]
    known = [state for state in states if state]
    if not known:
        return "hypothesis"
    if states and all(state == "paper" for state in states):
        return "paper"
    if any(state == "paper" for state in known):
        return "candidate"
    if len(known) == len(legs) and all(state == "rejected" for state in known):
        return "rejected"
    return "hypothesis"


def _pct(raw: Any, fallback: float) -> float:
    if raw is None or raw == "":
        return fallback
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return fallback
    if value > 1:
        value = value / 100.0
    return min(max(value, 0.0), 0.5)
