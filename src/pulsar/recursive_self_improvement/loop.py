"""One-change-per-step Recursive Self-Improvement of the research harness."""

from __future__ import annotations

import json

from pulsar.research.harness import HarnessSpec
from pulsar.recursive_self_improvement.guard import assert_writable
from pulsar.sleeves import SLEEVES, sleeve_ids


class RecursiveSelfImprovement:
    """May mutate HarnessSpec. Must not place orders, trip live, or edit risk."""

    name = "recursive_self_improvement"
    tools = ("improve_harness", "rollback_harness")

    def apply_file_patch(self, path: str, _contents: str) -> None:
        assert_writable(path)
        raise PermissionError("v0 only writes harness snapshots in sqlite, not source files")

    def propose_change(self, spec: HarnessSpec, mode: str = "thrifty") -> tuple[str, HarnessSpec]:
        data = spec.to_dict()
        if mode == "chunked":
            if spec.max_hypotheses < 16:
                data["max_hypotheses"] = spec.max_hypotheses + 1
                return "max_hypotheses", HarnessSpec.from_dict(data)
            data["notes"] = (spec.notes + " | search-space-capped").strip(" |")
            return "notes", HarnessSpec.from_dict(data)
        if spec.memory_topk < 50:
            data["memory_topk"] = spec.memory_topk + 5
            return "memory_topk", HarnessSpec.from_dict(data)
        data["notes"] = (spec.notes + " | stable").strip(" |")
        return "notes", HarnessSpec.from_dict(data)

    def sleeves_for_mode(self, mode: str, sleeve_id: str | None) -> tuple[str, ...]:
        if mode == "global":
            return sleeve_ids()
        if sleeve_id:
            return (sleeve_id,)
        return (SLEEVES[0].id,)


def paper_count(db, sleeve_id: str) -> int:
    row = db.fetchone(
        "SELECT COUNT(*) AS n FROM promotions WHERE sleeve_id = ? AND state = 'paper'",
        (sleeve_id,),
    )
    return int(row["n"]) if row else 0


def sleeve_holdout(db, sleeve_id: str) -> float:
    """Mean latest holdout Sharpe on this sleeve. Never mixes other sleeves."""
    rows = db.fetchall(
        """SELECT e.factor_id, e.metrics FROM evaluations e
           INNER JOIN (
             SELECT factor_id, MAX(id) AS mid FROM evaluations
             WHERE sleeve_id = ? GROUP BY factor_id
           ) latest ON e.id = latest.mid""",
        (sleeve_id,),
    )
    values: list[float] = []
    for row in rows:
        if row["factor_id"] == "noise_control":
            continue
        raw = row["metrics"]
        try:
            metrics = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except json.JSONDecodeError:
            metrics = {}
        values.append(float(metrics.get("test_sharpe") or metrics.get("excess_sharpe") or 0.0))
    if not values:
        return 0.0
    return sum(values) / len(values)
