from __future__ import annotations

from dataclasses import dataclass
import inspect
from typing import Any

from pulsar.backtest.gates import GateReport, evaluate_factor, evaluate_factor_on_names, fragility_diagnostic
from pulsar.db import Database
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.research_snapshot import load_research_bars, research_bar_limit
from pulsar.ports.decision import DecisionPort, DecisionRequest, Question
from pulsar.research.experiments import archive_failure
from pulsar.research.failures import kin_of_failures
from pulsar.research.report import market_state_from_metrics
from pulsar.research.harness import HarnessSpec
from pulsar.research.history_gate import classify_history, stamp_history
from pulsar.research.mining_eval import (
    estimate_factor_on_mining,
    persistable_research_metrics,
    research_mining_names,
    stamp_mining_fetch,
    window_as_of,
)
from pulsar.research.universe.store import listed_from_for_symbol
from pulsar.research.required_reading import RequiredReading, assert_required_reading
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import candidate_universe, spec_by_id
from pulsar.sleeves import SLEEVES, Sleeve, watchlist_for

STATES = ("hypothesis", "candidate", "paper", "live", "retired", "rejected")


def _invoke_evaluator(fn: Any, *args: Any, **kwargs: Any) -> GateReport:
    """兼容单测中只接 4 个位置参数的 fake evaluate_factor。"""
    if not kwargs:
        return fn(*args)
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(*args, **kwargs)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return fn(*args, **kwargs)
    filtered = {k: v for k, v in kwargs.items() if k in params}
    return fn(*args, **filtered)


@dataclass
class PromotionRecord:
    factor: FactorSpec
    sleeve_id: str
    state: str
    reason: str
    report: GateReport | None


class PromotionMachine:
    def __init__(self, db: Database, decision: DecisionPort, data_dir=None) -> None:
        self.db = db
        self.decision = decision
        self.data_dir = data_dir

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
        snapshot_ids: dict[str, str] | None = None,
        snapshot_conclusion_id: str | None = None,
        required_reading: RequiredReading | None = None,
        promote: bool = True,
        scan_watchlist: bool = True,
    ) -> list[PromotionRecord]:
        reading = assert_required_reading(required_reading)
        memories_by_sleeve = reading.memories_by_sleeve
        sleeves = SLEEVES if not sleeve_ids else tuple(s for s in SLEEVES if s.id in sleeve_ids)
        feed = snapshot_ids if snapshot_ids is not None else {}
        conclusion_id = snapshot_conclusion_id or (f"run_{run_id}" if run_id else None)
        bars_by_sleeve: dict[str, list[Any]] = {}
        snap_by_sleeve: dict[str, str | None] = {}
        tape_by_sleeve: dict[str, str] = {}
        history_by_sleeve: dict[str, Any] = {}
        blocked: dict[str, list[dict[str, Any]]] = {}
        for sleeve in sleeves:
            bars, snap, tape, blocks = _bars_from_snapshot(
                markets,
                sleeve,
                sleeve.symbol,
                feed,
                conclusion_id,
            )
            bars_by_sleeve[sleeve.id] = bars
            snap_by_sleeve[sleeve.id] = snap
            tape_by_sleeve[sleeve.id] = tape
            if blocks:
                blocked[sleeve.id] = blocks
                continue
            history_by_sleeve[sleeve.id] = classify_history(
                sleeve.id,
                sleeve.symbol,
                bars,
                tape=tape,
                pull_limit=research_bar_limit(sleeve.id),
                listed_from=listed_from_for_symbol(sleeve.symbol, data_dir=self.data_dir)
                if sleeve.id == "us_equity"
                else None,
                as_of=window_as_of(bars),
            )
        records: list[PromotionRecord] = []
        reports_by_factor: dict[str, dict[str, GateReport]] = {}
        upserted: set[str] = set()
        for sleeve in sleeves:
            bound = _harness_for(sleeve.id, harness, harness_by_sleeve, len(sleeves))
            baseline = self.incumbent_spec(sleeve.id)
            if sleeve.id in blocked:
                notes = "；".join(
                    str(item.get("note") or item.get("code") or "")
                    for item in blocked[sleeve.id]
                    if item.get("note") or item.get("code")
                )
                state = "rejected" if promote else "hypothesis"
                records.append(PromotionRecord(baseline, sleeve.id, state, notes or "unqualified", None))
                continue
            verdict = history_by_sleeve[sleeve.id]
            if not verdict.admit_eval:
                state = "rejected" if promote else "hypothesis"
                reason = verdict.reason if promote else "wide_sample_no_promote"
                records.append(PromotionRecord(baseline, sleeve.id, state, reason, None))
                continue
            mining_as_of = window_as_of(bars_by_sleeve[sleeve.id])
            mining_members = (
                research_mining_names(sleeve.id, mining_as_of, data_dir=self.data_dir)
                if sleeve.id == "us_equity"
                else None
            )
            mining_tape_cache: dict[str, dict[str, Any] | None] = {}
            if factor_ids:
                allow = set(factor_ids) | {baseline.id}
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
                    if promote:
                        self.db.set_promotion(spec.id, sleeve.id, "rejected", family_reason)
                        self._archive_failure(
                            spec,
                            sleeve,
                            family_reason,
                            {"snapshot_id": snap_by_sleeve[sleeve.id], "tape": tape_by_sleeve[sleeve.id]},
                            market_state="unknown",
                        )
                    memories.append({"kind": spec.kind, "factor_id": spec.id, "reason": family_reason})
                    records.append(
                        PromotionRecord(
                            spec,
                            sleeve.id,
                            "rejected" if promote else "hypothesis",
                            family_reason if promote else "wide_sample_no_promote",
                            None,
                        )
                    )
                    continue
                targeted = bool(factor_ids)
                kin = None if targeted else kin_of_failures(spec, memories, champion_id=baseline.id)
                if kin is not None:
                    reason = "kin_of_failed_horse"
                    if promote:
                        self.db.set_promotion(spec.id, sleeve.id, "rejected", reason)
                        self._archive_failure(
                            spec,
                            sleeve,
                            reason,
                            {"snapshot_id": snap_by_sleeve[sleeve.id], "tape": tape_by_sleeve[sleeve.id]},
                            market_state="unknown",
                        )
                    records.append(
                        PromotionRecord(
                            spec,
                            sleeve.id,
                            "rejected" if promote else "hypothesis",
                            reason if promote else "wide_sample_no_promote",
                            None,
                        )
                    )
                    continue
                bars_for_eval = _selection_bars_for_eval(
                    sleeve,
                    bars_by_sleeve[sleeve.id],
                    data_dir=self.data_dir,
                    tape_cache=mining_tape_cache,
                )
                if len(bars_for_eval) <= 1:
                    report = _invoke_evaluator(
                        evaluate_factor,
                        spec,
                        bars_by_sleeve[sleeve.id],
                        sleeve.fee_bps,
                        baseline,
                        sleeve_id=sleeve.id,
                        n_trials=max(1, len(universe)),
                    )
                    report.metrics["selection_symbols"] = list(bars_for_eval)
                    report.metrics["selection_n"] = len(bars_for_eval)
                else:
                    report = _invoke_evaluator(
                        evaluate_factor_on_names,
                        spec,
                        bars_for_eval,
                        sleeve.fee_bps,
                        baseline,
                        sleeve_id=sleeve.id,
                        n_trials=max(1, len(universe)),
                    )
                market = markets.get(sleeve.market_id)
                report.metrics["tape"] = tape_by_sleeve[sleeve.id] or getattr(
                    market, "tape_source", "synthetic"
                )
                report.metrics["snapshot_id"] = snap_by_sleeve[sleeve.id]
                report.metrics["sentiment_used"] = False
                report.metrics["run_id"] = run_id
                report.metrics["role"] = "primary"
                stamp_history(report.metrics, verdict)
                mining_estimate = None
                if spec.kind != "noise":
                    mining_estimate = estimate_factor_on_mining(
                        [spec.id],
                        sleeve_id=sleeve.id,
                        as_of=mining_as_of,
                        data_dir=self.data_dir,
                        fee_bps=sleeve.fee_bps,
                        evaluate=True,
                        tape_cache=mining_tape_cache,
                    )
                stamp_mining_fetch(
                    report.metrics,
                    sleeve_id=sleeve.id,
                    as_of=mining_as_of,
                    data_dir=self.data_dir,
                    estimate=mining_estimate,
                    members=mining_members,
                )
                reports_by_factor.setdefault(spec.id, {})[sleeve.id] = report
                self.db.add_evaluation(
                    spec.id,
                    sleeve.id,
                    sleeve.market_id,
                    sleeve.symbol,
                    persistable_research_metrics(report.metrics | {"sleeve_id": sleeve.id}),
                    report.passed,
                    run_id=run_id,
                )
                if scan_watchlist:
                    self._scan_watchlist(
                        spec,
                        sleeve,
                        market,
                        baseline,
                        run_id,
                        markets=markets,
                        snapshot_ids=feed,
                        conclusion_id=conclusion_id,
                    )
                if promote:
                    rec = self._dispose_sleeve(spec, sleeve, report, live_enabled, verdict=verdict)
                    if rec.state == "rejected":
                        memories.append({"kind": spec.kind, "factor_id": spec.id, "reason": rec.reason})
                else:
                    rec = PromotionRecord(spec, sleeve.id, "hypothesis", "wide_sample_no_promote", report)
                records.append(rec)
        for factor_id, reports in reports_by_factor.items():
            self.db.audit(
                "validator",
                "fragility_diagnostic",
                {"factor_id": factor_id, **fragility_diagnostic(reports)},
            )
        return records

    def _scan_watchlist(
        self,
        spec: FactorSpec,
        sleeve: Sleeve,
        market: Any,
        baseline: FactorSpec,
        run_id: str | None,
        *,
        markets: MarketRegistry,
        snapshot_ids: dict[str, str],
        conclusion_id: str | None,
    ) -> None:
        """Record the same factor on the sleeve watchlist. Promotion still uses the primary symbol only."""
        if spec.kind == "noise":
            return
        extras = [str(row.get("symbol") or "") for row in self.db.list_tape_watch(sleeve.id)]
        for symbol in watchlist_for(sleeve.id, extras):
            if symbol == sleeve.symbol:
                continue
            bars, snap, tape, blocks = _bars_from_snapshot(
                markets,
                sleeve,
                symbol,
                snapshot_ids,
                conclusion_id,
            )
            if blocks:
                continue
            scan_verdict = classify_history(
                sleeve.id,
                symbol,
                bars,
                tape=tape,
                pull_limit=research_bar_limit(sleeve.id),
                listed_from=listed_from_for_symbol(symbol, data_dir=self.data_dir)
                if sleeve.id == "us_equity"
                else None,
                as_of=window_as_of(bars),
            )
            if not scan_verdict.admit_eval:
                continue
            if len(bars) < 200:
                continue
            report = _invoke_evaluator(
                evaluate_factor,
                spec,
                bars,
                sleeve.fee_bps,
                baseline,
                sleeve_id=sleeve.id,
            )
            report.metrics["tape"] = tape or getattr(market, "tape_source", "synthetic")
            report.metrics["snapshot_id"] = snap
            report.metrics["sentiment_used"] = False
            report.metrics["run_id"] = run_id
            report.metrics["role"] = "scan"
            stamp_history(report.metrics, scan_verdict)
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
                    "is_catalog_operator": Question(
                        type="noul",
                        instructions=(
                            "The hypothesis is a registered published OHLCV operator "
                            "(RSI, MACD, MA, Bollinger, stochastic, CCI, Donchian, ROC, "
                            "Keltner, MFI, ADX, OBV), not sentiment or invented math."
                        ),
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
        catalog_p = float(decision.answers["is_catalog_operator"].noul)  # type: ignore[union-attr]
        if spec.kind != "noise" and catalog_p < 0.5:
            if spec_by_id(spec.id) is not None:
                return True, "ok"
            return False, "rejected_by_decisionport_not_catalog"
        return True, "ok"

    def incumbent_spec(self, sleeve_id: str) -> FactorSpec:
        fid = self.db.champion_factor(sleeve_id) or BASELINE_ID
        spec = spec_by_id(fid)
        if spec is not None:
            return spec
        seed = spec_by_id(BASELINE_ID)
        if seed is None:
            raise RuntimeError("missing_seed_champion")
        return seed

    def _archive_failure(
        self,
        spec: FactorSpec,
        sleeve: Sleeve,
        reason: str,
        metrics: dict[str, Any] | None = None,
        *,
        market_state: str | None = None,
    ) -> None:
        payload = dict(metrics or {})
        state = market_state or (
            market_state_from_metrics(payload) if payload else "unknown"
        )
        conditions: dict[str, Any] = {
            "sleeve_id": sleeve.id,
            "symbol": sleeve.symbol,
            "note": "这一段行情上的失败记录，不是把参数写死。",
        }
        if payload.get("snapshot_id"):
            conditions["snapshot_id"] = payload.get("snapshot_id")
        if payload.get("tape"):
            conditions["tape"] = payload.get("tape")
        archive_failure(
            self.db,
            spec,
            sleeve.id,
            reason,
            market_state=state,
            conditions=conditions,
            data_dir=self.data_dir,
        )

    def _dispose_sleeve(
        self,
        spec: FactorSpec,
        sleeve: Sleeve,
        report: GateReport,
        live_enabled: bool,
        verdict: Any | None = None,
    ) -> PromotionRecord:
        promo_id = str(getattr(verdict, "promotion_sleeve_id", None) or sleeve.id)
        if verdict is not None and getattr(verdict, "channel", "") == "observe":
            self.db.set_promotion(spec.id, promo_id, "candidate", "observe_only_short_history")
            return PromotionRecord(spec, promo_id, "candidate", "observe_only_short_history", report)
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
            self._archive_failure(spec, sleeve, reason, report.metrics)
            return PromotionRecord(spec, sleeve.id, "rejected", reason, report)
        incumbent_id = self.incumbent_spec(sleeve.id).id
        if spec.id == incumbent_id:
            reason = "baseline_reference" if incumbent_id == BASELINE_ID else "champion_reference"
            self.db.set_promotion(spec.id, sleeve.id, "candidate", reason)
            return PromotionRecord(spec, sleeve.id, "candidate", reason, report)
        if verdict is not None and not getattr(verdict, "admit_paper", True):
            self.db.set_promotion(spec.id, promo_id, "candidate", getattr(verdict, "reason", "observe_only"))
            return PromotionRecord(spec, promo_id, "candidate", getattr(verdict, "reason", "observe_only"), report)
        reason = f"passed_sleeve_gates:{promo_id}"
        if promo_id != sleeve.id:
            reason = "isolated_short_paper"
        if live_enabled:
            reason += ";live_opt_in_requires_operator"
        self.db.set_promotion(spec.id, promo_id, "paper", reason)
        return PromotionRecord(spec, promo_id, "paper", reason, report)


def _selection_bars_for_eval(
    sleeve: Sleeve,
    primary_bars: list[Any],
    *,
    data_dir,
    tape_cache: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, list[Any]]:
    """US equity: every local research daily. Other sleeves: the primary only."""

    from pulsar.research.picking import bars_for_picking

    return bars_for_picking(
        sleeve.id,
        data_dir,
        primary=sleeve.symbol,
        primary_bars=primary_bars,
        tape_cache=tape_cache,
    )


def _bars_from_snapshot(
    markets: MarketRegistry,
    sleeve: Sleeve,
    symbol: str,
    snapshot_ids: dict[str, str],
    conclusion_id: str | None,
) -> tuple[list[Any], str | None, str, list[dict[str, Any]]]:
    market = markets.get(sleeve.market_id)
    packed = load_research_bars(
        getattr(markets, "data_dir", None),
        market,
        symbol,
        sleeve_id=sleeve.id,
        snapshot_ids=snapshot_ids,
        conclusion_id=conclusion_id,
    )
    sid = packed.get("snapshot_id")
    tape = str(packed.get("tape") or getattr(market, "tape_source", "synthetic"))
    blocks = list(packed.get("reasons") or []) if packed.get("qualified") is False else []
    return list(packed.get("bars") or []), (str(sid) if sid else None), tape, blocks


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
