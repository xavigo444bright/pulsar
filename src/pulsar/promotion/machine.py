from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pulsar.backtest.gates import GateReport, evaluate_factor, fragility_diagnostic
from pulsar.db import Database
from pulsar.markets.registry import MarketRegistry
from pulsar.ports.decision import DecisionPort, DecisionRequest, Question
from pulsar.research.harness import HarnessSpec
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec, SEEDS
from pulsar.research.rsi.miner import candidate_universe
from pulsar.sleeves import SLEEVES, Sleeve, watchlist_for

STATES = ("hypothesis", "candidate", "paper", "live", "retired", "rejected")


@dataclass
class PromotionRecord:
    factor: FactorSpec
    sleeve_id: str
    state: str
    reason: str
    report: GateReport | None


class PromotionMachine:
    def __init__(self, db: Database, decision: DecisionPort) -> None:
        self.db = db
        self.decision = decision

    def run_cycle(
        self,
        markets: MarketRegistry,
        live_enabled: bool = False,
        sleeve_ids: tuple[str, ...] | None = None,
        harness: HarnessSpec | None = None,
        harness_by_sleeve: dict[str, HarnessSpec] | None = None,
        memories_by_sleeve: dict[str, list[dict[str, Any]]] | None = None,
        run_id: str | None = None,
        factor_ids: tuple[str, ...] | None = None,
    ) -> list[PromotionRecord]:
        baseline = next(seed for seed in SEEDS if seed.id == BASELINE_ID)
        sleeves = SLEEVES if not sleeve_ids else tuple(s for s in SLEEVES if s.id in sleeve_ids)
        bars_by_sleeve = {
            sleeve.id: markets.get(sleeve.market_id).candles(sleeve.symbol, limit=800) for sleeve in sleeves
        }
        records: list[PromotionRecord] = []
        reports_by_factor: dict[str, dict[str, GateReport]] = {}
        upserted: set[str] = set()
        for sleeve in sleeves:
            bound = _harness_for(sleeve.id, harness, harness_by_sleeve, len(sleeves))
            if factor_ids:
                allow = set(factor_ids) | {BASELINE_ID}
                universe = [spec for spec in candidate_universe() if spec.id in allow or spec.kind == "noise"]
            else:
                universe = bound.universe() if bound else candidate_universe()
            memories = (memories_by_sleeve or {}).get(sleeve.id, [])
            for spec in universe:
                if spec.id not in upserted:
                    self.db.upsert_factor(spec.id, spec.name, spec.family, spec.params | {"kind": spec.kind})
                    self.db.add_hypothesis(f"h-{spec.id}", spec.id, spec.name, spec.description, "open")
                    upserted.add(spec.id)
                family_ok, family_reason = self._family_gate(spec, memories)
                if not family_ok:
                    self.db.set_promotion(spec.id, sleeve.id, "rejected", family_reason)
                    self.db.remember_failure(spec.name, family_reason, spec.id, sleeve.id)
                    records.append(PromotionRecord(spec, sleeve.id, "rejected", family_reason, None))
                    continue
                report = evaluate_factor(spec, bars_by_sleeve[sleeve.id], sleeve.fee_bps, baseline)
                market = markets.get(sleeve.market_id)
                report.metrics["tape"] = getattr(market, "tape_source", "synthetic")
                report.metrics["run_id"] = run_id
                report.metrics["role"] = "primary"
                reports_by_factor.setdefault(spec.id, {})[sleeve.id] = report
                self.db.add_evaluation(
                    spec.id,
                    sleeve.id,
                    sleeve.market_id,
                    sleeve.symbol,
                    report.metrics | {"sleeve_id": sleeve.id},
                    report.passed,
                    run_id=run_id,
                )
                self._scan_watchlist(spec, sleeve, market, baseline, run_id)
                records.append(self._dispose_sleeve(spec, sleeve, report, live_enabled))
        for factor_id, reports in reports_by_factor.items():
            self.db.audit(
                "validator",
                "fragility_diagnostic",
                {"factor_id": factor_id, **fragility_diagnostic(reports)},
            )
        return records

    def _scan_watchlist(self, spec: FactorSpec, sleeve: Sleeve, market: Any, baseline: FactorSpec, run_id: str | None) -> None:
        """Record the same factor on the sleeve watchlist. Promotion still uses the primary symbol only."""
        if spec.kind == "noise":
            return
        extras = [str(row.get("symbol") or "") for row in self.db.list_tape_watch(sleeve.id)]
        for symbol in watchlist_for(sleeve.id, extras):
            if symbol == sleeve.symbol:
                continue
            bars = market.candles(symbol, limit=800)
            if len(bars) < 200:
                continue
            report = evaluate_factor(spec, bars, sleeve.fee_bps, baseline)
            report.metrics["tape"] = getattr(market, "tape_source", "synthetic")
            report.metrics["run_id"] = run_id
            report.metrics["role"] = "scan"
            self.db.add_evaluation(
                spec.id,
                sleeve.id,
                sleeve.market_id,
                symbol,
                report.metrics | {"sleeve_id": sleeve.id},
                report.passed,
                run_id=run_id,
            )

    def _family_gate(self, spec: FactorSpec, memories: list[dict[str, Any]] | None = None) -> tuple[bool, str]:
        memory_blob = " | ".join(
            f"{row.get('title','')}:{row.get('reason','')}" for row in (memories or [])[:12]
        )
        decision = self.decision.decide(
            DecisionRequest(
                state={
                    "name": spec.name,
                    "description": spec.description,
                    "family": spec.family,
                    "spec": {"kind": spec.kind, "family": spec.family},
                    "complexity": spec.complexity,
                    "novelty": min(1.0, spec.complexity / 5),
                    "recent_failures": memory_blob,
                },
                questions={
                    "is_rsi_family": Question(
                        type="noul",
                        instructions="The hypothesis belongs to the RSI / StochRSI / RSI-divergence family.",
                    ),
                    "novelty": Question(
                        type="score",
                        instructions="Novelty versus the RSI(14) seed and recent failure memories.",
                        levels=["duplicate", "near", "fresh", "very_new"],
                    ),
                    "disposition": Question(
                        type="choice",
                        instructions="What should happen next?",
                        options={
                            "gauntlet": "Run statistical gates",
                            "memory": "Store as a failed idea",
                            "discard": "Drop immediately",
                        },
                    ),
                },
            )
        )
        self.db.log_decision(
            decision.backend,
            {"factor": spec.id},
            {k: v.model_dump() for k, v in decision.answers.items()},
        )
        rsi_p = float(decision.answers["is_rsi_family"].noul)  # type: ignore[union-attr]
        if spec.kind != "noise" and rsi_p < 0.5:
            return False, "rejected_by_decisionport_not_rsi_family"
        return True, "ok"

    def _dispose_sleeve(
        self,
        spec: FactorSpec,
        sleeve: Sleeve,
        report: GateReport,
        live_enabled: bool,
    ) -> PromotionRecord:
        disp = self.decision.decide(
            DecisionRequest(
                state={
                    "name": spec.name,
                    "description": spec.description,
                    "family": spec.family,
                    "spec": {"kind": spec.kind},
                    "gates_ran": True,
                    "gates_passed": report.passed,
                    "excess_sharpe": report.metrics.get("excess_sharpe", 0.0),
                    "complexity": spec.complexity,
                    "folds_failed": 0 if report.passed else 1,
                    "sleeve_id": sleeve.id,
                },
                questions={
                    "disposition": Question(
                        type="choice",
                        instructions="Promote to paper, remember failure, or discard.",
                        options={
                            "promote_paper": "Paper trading",
                            "memory": "Write failure memory",
                            "discard": "Discard",
                        },
                    )
                },
            )
        )
        self.db.log_decision(
            disp.backend,
            {"factor": spec.id, "sleeve_id": sleeve.id, "stage": "post_gate"},
            {k: v.model_dump() for k, v in disp.answers.items()},
        )
        if not report.passed:
            reason = ",".join(report.reasons) or "gates_failed"
            self.db.set_promotion(spec.id, sleeve.id, "rejected", reason)
            self.db.remember_failure(f"{spec.name} / {sleeve.id}", reason, spec.id, sleeve.id)
            return PromotionRecord(spec, sleeve.id, "rejected", reason, report)
        if spec.id == BASELINE_ID:
            self.db.set_promotion(spec.id, sleeve.id, "candidate", "baseline_reference")
            return PromotionRecord(spec, sleeve.id, "candidate", "baseline_reference", report)
        reason = f"passed_sleeve_gates:{sleeve.id}"
        if live_enabled:
            reason += ";live_opt_in_requires_operator"
        self.db.set_promotion(spec.id, sleeve.id, "paper", reason)
        return PromotionRecord(spec, sleeve.id, "paper", reason, report)


def _harness_for(
    sleeve_id: str,
    harness: HarnessSpec | None,
    harness_by_sleeve: dict[str, HarnessSpec] | None,
    sleeve_count: int,
) -> HarnessSpec | None:
    if harness is not None and (harness.sleeve_id == sleeve_id or sleeve_count == 1):
        return harness
    if harness_by_sleeve and sleeve_id in harness_by_sleeve:
        return harness_by_sleeve[sleeve_id]
    return None
