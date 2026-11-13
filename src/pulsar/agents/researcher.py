from __future__ import annotations

from typing import Any

from pulsar.db import Database
from pulsar.ports.decision import DecisionPort, DecisionRequest, Question
from pulsar.promotion.machine import PromotionRecord
from pulsar.research.archive import reason_label
from pulsar.research.brain import coerce_next_action, journal_for
from pulsar.research.harness import HarnessSpec
from pulsar.research.required_reading import (
    LAYER4_MARK,
    LAYER5_MARK,
    RequiredReadingError,
)
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.rsi.miner import candidate_universe, describe_for_llm


def _memory_reason(row: dict[str, Any]) -> str:
    reason = str(row.get("reason") or "")
    label = reason_label(reason)
    if label and label != reason:
        return f"{reason}（{label}）"
    return reason


class Researcher:
    """Proposes published-catalog hypotheses and writes the mining journal. Has no order tool."""

    name = "researcher"
    tools = ("list_family", "propose", "interpret")

    def __init__(self, decision: DecisionPort | None = None, db: Database | None = None) -> None:
        self.decision = decision
        self.db = db

    def propose(self, harness: HarnessSpec | None = None) -> list[dict]:
        specs = harness.universe() if harness else candidate_universe()
        return [
            {
                "id": spec.id,
                "name": spec.name,
                "description": spec.description,
                "params": spec.params,
                "kind": spec.kind,
                "complexity": spec.complexity,
            }
            for spec in specs
        ]

    def prompt_block(
        self,
        harness: HarnessSpec | None = None,
        memories: list[dict[str, Any]] | None = None,
        lessons: list[dict[str, Any]] | None = None,
        sentiment: str | None = None,
        knowledge: str | None = None,
        require_layers: bool = False,
    ) -> str:
        if require_layers:
            if lessons is None:
                raise RequiredReadingError("第五层教训未读入研究循环")
            if memories is None:
                raise RequiredReadingError("第四层相关失败未读入研究循环")
        specs = harness.universe() if harness else candidate_universe()
        lines = [describe_for_llm(specs)]
        if harness:
            lines.append(
                f"Harness {harness.sleeve_id} v{harness.version}: "
                f"memory_topk={harness.memory_topk} max_hypotheses={harness.max_hypotheses}."
            )
            if harness.notes:
                lines.append(f"Notes: {harness.notes}")
        if sentiment:
            lines.append(sentiment)
            lines.append("舆情只是笔记，不能当成晋升证据。")
        if require_layers or lessons:
            lines.append(LAYER5_MARK)
            lines.append("Recursive self-improve lessons (must change the next cycle, never repeat noop knobs):")
            wrote = False
            for row in lessons or []:
                text = str(row.get("lesson") or "").strip()
                if text:
                    lines.append(f"- {text}")
                    wrote = True
            if not wrote:
                lines.append("（本轮没有新教训，仍须过这一层再开跑。）")
        if require_layers or memories:
            lines.append(LAYER4_MARK)
            retrieved = [row for row in (memories or []) if row.get("retrieved")]
            rest = [row for row in (memories or []) if not row.get("retrieved")]
            if retrieved:
                lines.append(
                    "Retrieved failures for these factors (rank is the factor, not recency; do not repeat them):"
                )
                for row in retrieved:
                    lines.append(f"- {row.get('title')}: {_memory_reason(row)}")
            if rest:
                lines.append("Recent failures (do not repeat these hypotheses):")
                for row in rest:
                    lines.append(f"- {row.get('title')}: {_memory_reason(row)}")
            if not retrieved and not rest:
                lines.append("（本轮没有对得上的失败，仍须过这一层再开跑。）")
        if knowledge and knowledge.strip():
            lines.append(knowledge.strip())
        return "\n".join(lines)

    def interpret_record(
        self,
        rec: PromotionRecord,
        thesis: str,
        memories: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        action = coerce_next_action("revise" if rec.state == "rejected" else "keep", rec)
        holds: float | None = None
        if self.decision is not None:
            memory_blob = " | ".join(
                f"{row.get('title','')}:{row.get('reason','')}" for row in (memories or [])[:8]
            )
            metrics = rec.report.metrics if rec.report else {}
            decision = self.decision.decide(
                DecisionRequest(
                    state={
                        "name": rec.factor.name,
                        "description": rec.factor.description,
                        "family": rec.factor.family,
                        "spec": {"kind": rec.factor.kind, "family": rec.factor.family},
                        "gates_ran": rec.report is not None,
                        "gates_passed": bool(rec.report.passed) if rec.report else False,
                        "excess_sharpe": metrics.get("excess_sharpe", 0.0),
                        "state": rec.state,
                        "reason": rec.reason,
                        "sleeve_id": rec.sleeve_id,
                        "recent_failures": memory_blob,
                        "is_noise": rec.factor.kind == "noise",
                        "is_baseline": rec.factor.id == BASELINE_ID,
                    },
                    questions={
                        "next_action": Question(
                            type="choice",
                            instructions="What should the mining brain do next for this named strategy pack?",
                            options={
                                "keep": "Keep watching this asteroid",
                                "revise": "Revise the hypothesis and re-test inside the published catalog",
                                "retire": "Retire this asteroid",
                            },
                        ),
                        "claim_holds": Question(
                            type="noul",
                            instructions="The original thesis still holds after this sleeve tape and incumbent-champion comparison.",
                        ),
                    },
                )
            )
            if self.db is not None:
                self.db.log_decision(
                    decision.backend,
                    {"stage": "mining_brain", "factor": rec.factor.id, "sleeve_id": rec.sleeve_id},
                    {k: v.model_dump() for k, v in decision.answers.items()},
                )
            picked = str(decision.answers["next_action"].selected)  # type: ignore[union-attr]
            action = coerce_next_action(picked, rec)
            holds = float(decision.answers["claim_holds"].noul)  # type: ignore[union-attr]
        journal = journal_for(rec, thesis, action, claim_holds=holds)
        if rec.factor.kind != "noise" and self.db is not None:
            status = {"keep": "supported", "revise": "open", "retire": "falsified"}.get(action, "open")
            self.db.add_hypothesis(
                f"h-{rec.factor.id}-{rec.sleeve_id}",
                rec.factor.id,
                rec.factor.name,
                journal["narrative"],
                status,
            )
        return journal
