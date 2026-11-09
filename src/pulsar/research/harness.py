"""Research-harness spec. This is what Recursive Self-Improvement may change.

Not fills, not risk limits, not live flags.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import candidate_universe
from pulsar.research.user_horses import COMPUTABLE_KINDS

MUTABLE_KEYS = ("memory_topk", "max_hypotheses", "notes")
DEFAULT_KIND_ALLOWLIST = COMPUTABLE_KINDS


@dataclass
class HarnessSpec:
    sleeve_id: str
    version: int = 1
    memory_topk: int = 20
    max_hypotheses: int = 12
    extra_kind_allowlist: list[str] = field(default_factory=lambda: list(DEFAULT_KIND_ALLOWLIST))
    notes: str = ""
    last_paper_count: int | None = None
    last_holdout: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> HarnessSpec:
        allow = data.get("extra_kind_allowlist") or list(DEFAULT_KIND_ALLOWLIST)
        return cls(
            sleeve_id=str(data["sleeve_id"]),
            version=int(data.get("version", 1)),
            memory_topk=int(data.get("memory_topk", 20)),
            max_hypotheses=int(data.get("max_hypotheses", 12)),
            extra_kind_allowlist=list(allow),
            notes=str(data.get("notes") or ""),
            last_paper_count=data.get("last_paper_count"),
            last_holdout=data.get("last_holdout"),
        )

    def universe(self) -> list[FactorSpec]:
        allowed = set(self.extra_kind_allowlist) | set(DEFAULT_KIND_ALLOWLIST)
        kept: list[FactorSpec] = []
        extras: list[FactorSpec] = []
        for spec in candidate_universe():
            if spec.id == BASELINE_ID or spec.kind == "noise":
                kept.append(spec)
            elif spec.kind in allowed:
                extras.append(spec)
        # Published catalog horses of allowed kinds always race. Tiny
        # max_hypotheses is only a test throttle, never a family lock.
        cap = int(self.max_hypotheses)
        if cap <= 4:
            room = max(0, cap - len(kept))
            return [*kept, *extras[:room]]
        return [*kept, *extras]
