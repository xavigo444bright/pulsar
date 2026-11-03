from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from pulsar.agents.chat import (
    ChatRouter,
    ROUTE_THOUGHT_ZH,
    format_asteroids,
    format_asteroid_brief,
    format_backtest,
    format_board,
    format_harness,
    format_improve,
    format_self_improve_briefing,
    format_self_improve_propose,
    format_grokbot,
    format_memories,
    format_overview,
    format_rejections,
    format_research,
    format_risk,
)
from pulsar.agents.operator import Operator
from pulsar.agents.pulse import PulseAgent
from pulsar.agents.researcher import Researcher
from pulsar.agents.risk_officer import RiskOfficer
from pulsar.agents.validator import Validator
from pulsar.asteroids import asteroid_id, seed_hypothesis, seed_name
from pulsar.research.rsi.formula import factor_catalog, public_factor, spec_by_id
from pulsar.research.planet import (
    book_is_synthetic,
    combine_raw,
    hit_stop,
    is_mix,
    mix_asteroid_id,
    mix_board_state,
    normalize_style,
    parse_legs,
    resolve_stops,
    sanitize_legs,
    size_mult,
)
from pulsar.config import Settings, get_settings
from pulsar.db import Database
from pulsar.decision.factory import get_decision_port
from pulsar.backtest.engine import downsample_equity
from pulsar.backtest.planet import attach_packet, evaluate_planet, universe_row
from pulsar.backtest.window import fetch_limit, public_window, resolve_window, slice_bars, window_choices
from pulsar.llm import chat_ready, resolve_llm, with_model
from pulsar.llm_config import apply_llm_file
from pulsar.llm_config import list_models as list_llm_models
from pulsar.llm_config import llm_form as llm_form_view
from pulsar.llm_config import save_llm as save_llm_file
from pulsar.markets.fx import fetch_usd_cny
from pulsar.markets.sentiment import compact_notes, fetch_sentiment
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.compute import LocalCompute, TaskRequest
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.ports.market import Order
from pulsar.promotion.machine import PromotionMachine
from pulsar.research.fills import (
    SLICE_PCT,
    latest_raw_signal,
    net_qty,
    order_slices,
    plan_fill,
    tradable_sign,
)
from pulsar.research.harness import HarnessSpec
from pulsar.research.ledger import attribute_orders, books_by_symbol, mark_pnl, replay_notes, symbol_reads
from pulsar.research.rsi.indicators import rsi as rsi_indicator
from pulsar.research.picks import pick_symbols, screening_specs, sleeve_factor_picks
from pulsar.research.rsi.miner import candidate_universe
from pulsar.db import utcnow
from pulsar.recursive_self_improvement import Budget, RecursiveSelfImprovement
from pulsar.recursive_self_improvement.evolve import (
    diagnose,
    format_plan_notes,
    merge_gaps,
    parse_focus,
    rank_watch_symbols,
)
from pulsar.recursive_self_improvement.stage import (
    DEFAULT_SCOPES,
    GOAL,
    build_inventory,
    expected_met,
    paper_legs_for_mix,
    primary_asteroid,
    requested_payload,
    resource_quote,
    sanitize_scopes,
    sleeves_for_mode,
    watch_symbols_for,
)
from pulsar.recursive_self_improvement.loop import paper_count, sleeve_holdout
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import limits_from_settings
from pulsar.sleeves import (
    MARKETS_STRIP,
    SLEEVE_BY_ID,
    SLEEVE_BY_MARKET,
    SLEEVES,
    quote_timeframe,
    screen_for,
    sleeve_ids,
    watchlist_for,
)


@dataclass
class Runtime:
    settings: Settings
    db: Database
    markets: MarketRegistry
    decision: Any
    compute: LocalCompute
    kill: KillSwitch
    researcher: Researcher
    validator: Validator
    operator: Operator
    risk: RiskOfficer
    chat: ChatRouter
    _venues_at: float = field(default=0.0, init=False, repr=False)
    _venues_rows: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _fx_at: float = field(default=0.0, init=False, repr=False)
    _fx_quote: dict[str, Any] = field(default_factory=dict, init=False, repr=False)
    _watch_at: float = field(default=0.0, init=False, repr=False)
    _watch_rows: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _bars_by_key: dict[tuple[str, str], list[Any]] = field(default_factory=dict, init=False, repr=False)
    _sentiment_at: float = field(default=0.0, init=False, repr=False)
    _sentiment: dict[str, Any] = field(default_factory=dict, init=False, repr=False)
    _overnight_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def overview(self) -> dict[str, Any]:
        rsi_readouts = self._rsi_readouts()
        accounts = []
        for market in self.markets.all():
            dump = market.account().model_dump()
            sleeve = SLEEVE_BY_MARKET.get(market.market_id)
            dump["sleeve_id"] = sleeve.id if sleeve else None
            dump["sleeve_label"] = sleeve.label_zh if sleeve else market.market_id
            accounts.append(dump)
        positions = []
        for market in self.markets.all():
            for pos in market.positions():
                dump = pos.model_dump()
                sleeve = SLEEVE_BY_MARKET.get(market.market_id)
                dump["sleeve_id"] = sleeve.id if sleeve else None
                positions.append(dump)
        board = self.db.fetchall(
            """SELECT p.factor_id, p.sleeve_id, p.state, p.reason, f.name, f.family, f.spec, p.updated
               FROM promotions p LEFT JOIN factors f ON f.id = p.factor_id
               ORDER BY p.sleeve_id, p.updated DESC"""
        )
        for row in board:
            spec = spec_by_id(row.get("factor_id"))
            raw_spec = row.pop("spec", None)
            if spec:
                pub = public_factor(spec)
                row["params"] = dict(pub["params"])
                row["params"]["kind"] = spec.kind
                row["kind"] = spec.kind
                row["formula"] = pub["formula"]
                row["rule"] = pub["rule"]
                row["python"] = pub["python"]
                row["python_ptrade"] = pub["python_ptrade"]
                row["python_qmt"] = pub["python_qmt"]
            else:
                row["params"] = _factor_display_params(raw_spec)
        evals = self.db.fetchall(
            """SELECT factor_id, sleeve_id, market_id, symbol, metrics, passed, created, run_id
               FROM evaluations ORDER BY id DESC LIMIT 40"""
        )
        for row in evals:
            row["metrics"] = _metrics_public(row.get("metrics"))
        memories = self.db.fetchall(
            "SELECT sleeve_id, title, reason, created FROM memories ORDER BY id DESC LIMIT 20"
        )
        audit = self.db.fetchall(
            "SELECT ts, actor, action, payload FROM audit_log ORDER BY id DESC LIMIT 30"
        )
        risk_events = self.db.fetchall(
            "SELECT ts, book, kind, detail FROM risk_events ORDER BY id DESC LIMIT 20"
        )
        orders = self.db.fetchall(
            """SELECT id, market_id, symbol, side, quantity, price, fee, mode, factor_id, sleeve_id, ts
               FROM orders ORDER BY ts DESC LIMIT 40"""
        )
        for row in orders:
            if not row.get("sleeve_id"):
                sleeve = SLEEVE_BY_MARKET.get(row.get("market_id"))
                row["sleeve_id"] = sleeve.id if sleeve else None
        harness = [_harness_public(self.get_harness(sleeve.id)) for sleeve in SLEEVES]
        harness_snapshots = self.harness_status()
        asteroids = self.list_asteroids()
        return {
            "live_enabled": self.settings.live_enabled(),
            "decision_backend": self.decision.backend,
            "llm": self._llm_public(),
            "compute": self.compute.name,
            "kill": self._kill_public(),
            "sleeves": [
                {
                    "id": sleeve.id,
                    "market_id": sleeve.market_id,
                    "symbol": sleeve.symbol,
                    "label_zh": sleeve.label_zh,
                    "asset_class": sleeve.asset_class,
                }
                for sleeve in SLEEVES
            ],
            "rsi_readouts": rsi_readouts,
            "venues": self.venue_status(),
            "accounts": accounts,
            "positions": positions,
            "board": board,
            "evaluations": evals,
            "memories": memories,
            "audit": audit,
            "risk_events": risk_events,
            "limits": {k: v.__dict__ for k, v in limits_from_settings(self.settings).items()},
            "ui": {
                "modes": ["pulse", "spinning"],
                "default": "pulse",
                "currencies": ["USD", "CNY"],
                "default_currency": "USD",
            },
            "fx": self.fx_quote(),
            "watchlists": self.watchlists(),
            "tape": self.tape_board(),
            "sentiment": self.sentiment_board(),
            "replay": self.replay_index(),
            "grokbot_jobs": self.grokbot_public_jobs(),
            "asteroids": asteroids,
            "factor_catalog": factor_catalog(),
            "harness": harness,
            "harness_snapshots": harness_snapshots,
            "orders": orders,
            "fills": orders,
            "self_improve": self.self_improve_public(),
        }

    def _rsi_readouts(self) -> list[dict[str, Any]]:
        """Relative Strength Index(14) only — never the Recursive Self-Improvement loop."""
        readouts: list[dict[str, Any]] = []
        for sleeve in SLEEVES:
            try:
                bars = self.markets.get(sleeve.market_id).candles(
                    sleeve.symbol, timeframe=quote_timeframe(sleeve.id), limit=80
                )
            except Exception:  # noqa: BLE001
                bars = []
            close = bars_to_arrays(bars)["close"]
            values = rsi_indicator(close, 14) if len(close) else []
            last = float(values[-1]) if len(values) else None
            readouts.append(
                {
                    "sleeve_id": sleeve.id,
                    "market_id": sleeve.market_id,
                    "symbol": sleeve.symbol,
                    "period": 14,
                    "last": last,
                    "oversold": 30,
                    "overbought": 70,
                }
            )
        return readouts

    def venue_status(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if force or not self._venues_rows or now - self._venues_at >= 45:
            rows: list[dict[str, Any]] = []
            for market in self.markets.all():
                status_fn = getattr(market, "venue_status", None)
                if callable(status_fn):
                    rows.append(status_fn())
                else:
                    rows.append(
                        {
                            "market_id": market.market_id,
                            "venue": market.venue,
                            "mode": market.mode,
                            "tape": "synthetic",
                            "has_keys": False,
                            "broker_ok": False,
                        }
                    )
            self._venues_at = now
            self._venues_rows = rows
        markets = self.markets.all()
        return [self._overlay_venue(row, market) for row, market in zip(self._venues_rows, markets)]

    def fx_quote(self, *, force: bool = False) -> dict[str, Any]:
        pinned = float(self.settings.pulsar_fx_usd_cny or 0.0)
        if pinned > 0:
            return {
                "base": "USD",
                "usd_cny": pinned,
                "source": "settings",
                "stale": False,
                "as_of": None,
            }
        now = time.time()
        if not force and self._fx_quote and now - self._fx_at < 3600:
            return self._fx_quote
        quote = fetch_usd_cny()
        quote["base"] = "USD"
        self._fx_at = now
        self._fx_quote = quote
        return quote

    def watchlists(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if not force and self._watch_rows and now - self._watch_at < 45:
            return self._watch_rows
        extras = self.db.list_tape_watch()
        extra_by_sleeve: dict[str, list[str]] = {}
        for row in extras:
            extra_by_sleeve.setdefault(str(row["sleeve_id"]), []).append(str(row["symbol"]))
        rows: list[dict[str, Any]] = []
        bars_by_key: dict[tuple[str, str], list[Any]] = {}
        for sleeve in SLEEVES:
            market = self.markets.get(sleeve.market_id)
            symbols = []
            tf = quote_timeframe(sleeve.id)
            quote_n = 60 if tf.startswith("1d") else 40
            for symbol in screen_for(sleeve.id, extra_by_sleeve.get(sleeve.id, [])):
                try:
                    bars = market.candles(symbol, timeframe=tf, limit=quote_n)
                except Exception:  # noqa: BLE001
                    bars = []
                tape = getattr(market, "_last_tape", None) or getattr(market, "tape_source", "synthetic")
                if not bars:
                    continue
                quote = _quote_from_bars(
                    symbol, bars, tape, primary=symbol == sleeve.symbol, timeframe=tf
                )
                quote["custom"] = symbol not in watchlist_for(sleeve.id)
                quote["timeframe"] = tf
                symbols.append(quote)
                bars_by_key[(sleeve.id, symbol)] = bars
            rows.append(
                {
                    "sleeve_id": sleeve.id,
                    "market_id": sleeve.market_id,
                    "label_zh": sleeve.label_zh,
                    "symbols": symbols,
                }
            )
        self._bars_by_key = bars_by_key
        self._watch_at = now
        self._watch_rows = rows
        return rows

    def tape_board(self, *, force: bool = False) -> dict[str, Any]:
        watches = self.watchlists(force=force)
        flat: list[dict[str, Any]] = []
        index: dict[tuple[str, str], dict[str, Any]] = {}
        for group in watches:
            for item in group.get("symbols") or []:
                row = {
                    **item,
                    "sleeve_id": group.get("sleeve_id"),
                    "market_id": group.get("market_id"),
                    "label_zh": group.get("label_zh"),
                }
                key = (str(row["sleeve_id"]), str(row["symbol"]))
                index[key] = row
                flat.append(row)
        markets = [index[key] for key in MARKETS_STRIP if key in index]
        movers = sorted(
            [row for row in flat if row.get("change_pct") is not None],
            key=lambda row: abs(float(row["change_pct"])),
            reverse=True,
        )[:8]
        picks: list[dict[str, Any]] = []
        for group in watches:
            sid = str(group.get("sleeve_id") or "")
            quotes = list(group.get("symbols") or [])
            bars_map = {
                str(item.get("symbol") or ""): self._bars_by_key.get((sid, str(item.get("symbol") or "")), [])
                for item in quotes
            }
            picks.extend(sleeve_factor_picks(sid, quotes, bars_map))
        return {
            "markets": markets,
            "watchlist": flat,
            "picks": picks,
            "movers": movers,
            "sentiment": self.sentiment_board(),
        }

    def sentiment_board(self, *, force: bool = False) -> dict[str, Any]:
        if not getattr(self.settings, "pulsar_sentiment", True):
            stored = self.db.latest_sentiment()
            return stored or {"ok": False, "ready": False, "items": [], "reason": "disabled"}
        now = time.time()
        if not force and self._sentiment and now - self._sentiment_at < 300:
            return self._sentiment
        try:
            snapshot = fetch_sentiment()
        except Exception as exc:  # noqa: BLE001
            snapshot = {"ok": False, "ready": False, "items": [], "error": str(exc)[:160]}
        snapshot["note"] = compact_notes(snapshot) or snapshot.get("note") or ""
        self.db.add_sentiment_snapshot(snapshot)
        self._sentiment = snapshot
        self._sentiment_at = now
        return snapshot

    def replay_index(self) -> dict[str, Any]:
        runs = []
        for row in self.db.list_research_runs(12):
            summary = row.get("summary") or {}
            runs.append(
                {
                    "id": row["id"],
                    "created": row["created"],
                    "paper": len(summary.get("paper") or []),
                    "rejected": len(summary.get("rejected") or []),
                    "fills": len(summary.get("fills") or []),
                    "tape": summary.get("tape") or {},
                }
            )
        return {"latest_run_id": runs[0]["id"] if runs else None, "runs": runs}

    def replay(self, run_id: str | None = None) -> dict[str, Any]:
        if run_id is None:
            latest = self.replay_index()["latest_run_id"]
            if latest is None:
                return {"ok": False, "reason": "no_runs"}
            run_id = latest
        row = self.db.get_research_run(run_id)
        if row is None:
            return {"ok": False, "reason": "unknown_run"}
        return {"ok": True, "run": row}

    def _overlay_venue(self, row: dict[str, Any], market: Any) -> dict[str, Any]:
        out = dict(row)
        tape = getattr(market, "tape_source", None)
        if tape:
            out["tape"] = tape
        if getattr(market, "_broker_ok", False):
            out["broker_ok"] = True
        err = getattr(market, "_tape_error", None)
        if err and not out.get("error"):
            out["error"] = err
        return out

    def get_harness(self, sleeve_id: str) -> HarnessSpec:
        version = self.db.current_harness_version(sleeve_id)
        if version is None:
            spec = HarnessSpec(sleeve_id=sleeve_id, version=1)
            self.db.add_harness_snapshot(sleeve_id, 1, spec.to_dict(), "seed")
            return spec
        row = self.db.load_harness_snapshot(sleeve_id, version)
        data = json.loads(row["spec"]) if row else {"sleeve_id": sleeve_id}
        return HarnessSpec.from_dict(data)

    def research(
        self,
        sleeve_ids: tuple[str, ...] | None = None,
        place_fills: bool = True,
        harness: HarnessSpec | None = None,
        asteroid_id: str | None = None,
        factor_ids: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_seed_asteroids()
        if asteroid_id:
            ast = self.db.get_asteroid(asteroid_id)
            if ast is None:
                return [
                    {
                        "kind": "research",
                        "where": "local",
                        "ok": False,
                        "detail": {"error": "unknown_asteroid", "asteroid_id": asteroid_id},
                    }
                ]
            sleeve_ids = (ast["sleeve_id"],)
            legs = parse_legs(ast)
            factor_ids = tuple(legs) if legs else (ast["factor_id"],)

        def _run() -> dict[str, Any]:
            run_id = uuid.uuid4().hex
            target_ids = sleeve_ids or tuple(sleeve.id for sleeve in SLEEVES)
            by_sleeve = {sid: self.get_harness(sid) for sid in target_ids}
            if harness is not None and len(target_ids) == 1:
                by_sleeve[target_ids[0]] = harness
            memories_by_sleeve = {
                sid: self.db.recent_memories(sid, by_sleeve[sid].memory_topk) for sid in target_ids
            }
            records = self.validator.run_gauntlet(
                self.markets,
                live_enabled=self.settings.live_enabled(),
                sleeve_ids=sleeve_ids,
                harness_by_sleeve=by_sleeve,
                memories_by_sleeve=memories_by_sleeve,
                run_id=run_id,
                factor_ids=factor_ids,
            )
            journals = self._write_mining_journals(records, memories_by_sleeve)
            fills = self._signal_fills(records) if place_fills else []
            prompt = None
            if len(target_ids) == 1:
                sid = target_ids[0]
                prompt = self.researcher.prompt_block(
                    by_sleeve[sid],
                    memories_by_sleeve[sid],
                    self.db.list_self_improve_lessons(40),
                    compact_notes(self.db.latest_sentiment() or {}),
                )
            tape = {
                sid: getattr(self.markets.get(SLEEVE_BY_ID[sid].market_id), "tape_source", "synthetic")
                for sid in target_ids
                if sid in SLEEVE_BY_ID
            }
            summary = {
                "count": len(records),
                "paper": [{"factor_id": r.factor.id, "sleeve_id": r.sleeve_id} for r in records if r.state == "paper"],
                "candidate": [
                    {"factor_id": r.factor.id, "sleeve_id": r.sleeve_id} for r in records if r.state == "candidate"
                ],
                "rejected": [
                    {"factor_id": r.factor.id, "sleeve_id": r.sleeve_id} for r in records if r.state == "rejected"
                ],
                "fills": fills,
                "prompt": prompt,
                "tape": tape,
                "run_id": run_id,
                "asteroid_id": asteroid_id,
                "factor_ids": list(factor_ids) if factor_ids else None,
                "mining": [
                    {"asteroid_id": row["asteroid_id"], "next_action": row["next_action"]}
                    for row in journals
                ],
            }
            self._sync_asteroids(records, journals)
            self.db.add_research_run(run_id, {k: v for k, v in summary.items() if k != "prompt"})
            return summary

        result = self.compute.submit(TaskRequest(kind="research", payload={}), _run)
        self.db.audit("researcher", "cycle", result.detail)
        return [result.model_dump()]

    def why(self, factor_id: str | None = None, sleeve_id: str | None = None) -> list[dict[str, Any]]:
        if factor_id:
            sql = "SELECT * FROM promotions WHERE factor_id = ?"
            params: tuple = (factor_id,)
            if sleeve_id:
                sql += " AND sleeve_id = ?"
                params = (factor_id, sleeve_id)
            rows = self.db.fetchall(sql, params)
            ev_sql = "SELECT * FROM evaluations WHERE factor_id = ?"
            ev_params: tuple = (factor_id,)
            if sleeve_id:
                ev_sql += " AND sleeve_id = ?"
                ev_params = (factor_id, sleeve_id)
            ev = self.db.fetchall(ev_sql, ev_params)
            if not rows:
                return [{"promotion": None, "evaluations": ev}]
            return [{"promotion": row, "evaluations": ev} for row in rows]
        return self.db.fetchall("SELECT * FROM promotions WHERE state = 'rejected'")

    def trip(self, reason: str = "user_requested") -> dict[str, Any]:
        self.kill.trip(reason, "all")
        self.db.add_risk_event("all", "kill", {"reason": reason})
        self.db.audit("user", "kill_switch", {"reason": reason})
        return {"tripped": True, "reason": reason}

    def reset_kill(self) -> dict[str, Any]:
        self.kill.reset()
        self.db.audit("user", "kill_reset", {})
        return {"tripped": False}

    def ensure_seed_asteroids(self) -> None:
        existing = {row["id"] for row in self.db.list_asteroids()}
        for spec in candidate_universe():
            if spec.kind == "noise":
                continue
            for sleeve in SLEEVES:
                aid = asteroid_id(spec.id, sleeve.id)
                if aid in existing:
                    continue
                self.db.upsert_asteroid(
                    aid,
                    seed_name(spec, sleeve.id),
                    sleeve.id,
                    spec.id,
                    seed_hypothesis(spec),
                    {"state": "hypothesis", "source": "seed"},
                )

    def _hydrate_asteroid_evidence(self) -> None:
        """Attach promotion + latest eval onto seeded planets without a new research cycle."""
        specs = {spec.id: spec for spec in candidate_universe()}
        board = self.db.fetchall("SELECT factor_id, sleeve_id, state, reason FROM promotions")
        if not board:
            return
        latest = self.db.fetchall(
            """SELECT e.factor_id, e.sleeve_id, e.metrics, e.passed, e.run_id
               FROM evaluations e
               JOIN (
                 SELECT factor_id, sleeve_id, MAX(id) AS max_id
                 FROM evaluations GROUP BY factor_id, sleeve_id
               ) latest
                 ON e.id = latest.max_id"""
        )
        eval_map = {(row["factor_id"], row["sleeve_id"]): row for row in latest}
        existing = {row["id"]: row for row in self.db.list_asteroids()}
        for promo in board:
            spec = specs.get(promo["factor_id"])
            if spec is None or spec.kind == "noise":
                continue
            ev = eval_map.get((promo["factor_id"], promo["sleeve_id"]))
            metrics = _json_obj(ev.get("metrics") if ev else None)
            aid = asteroid_id(spec.id, promo["sleeve_id"])
            current = _json_obj((existing.get(aid) or {}).get("evidence"))
            run_id = (ev or {}).get("run_id") or metrics.get("run_id")
            if current.get("state") == promo["state"] and current.get("run_id") == run_id and current.get("reason") == promo["reason"]:
                continue
            merged = {
                "state": promo["state"],
                "reason": promo["reason"],
                "passed": bool(ev["passed"]) if ev else False,
                "excess_sharpe": metrics.get("excess_sharpe"),
                "holdout_sharpe": metrics.get("holdout_sharpe") or metrics.get("sharpe"),
                "tape": metrics.get("tape"),
                "run_id": run_id,
                "bar_fingerprint": metrics.get("bar_fingerprint"),
            }
            if current.get("mining"):
                merged["mining"] = current["mining"]
            if current.get("mining_history"):
                merged["mining_history"] = current["mining_history"]
            self.db.upsert_asteroid(
                aid,
                seed_name(spec, promo["sleeve_id"]),
                promo["sleeve_id"],
                spec.id,
                seed_hypothesis(spec),
                merged,
            )

    def _write_mining_journals(
        self,
        records: list[Any],
        memories_by_sleeve: dict[str, list[dict[str, Any]]],
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rec in records:
            if rec.factor.kind == "noise":
                continue
            aid = asteroid_id(rec.factor.id, rec.sleeve_id)
            ast = self.db.get_asteroid(aid)
            thesis = (ast or {}).get("hypothesis") or seed_hypothesis(rec.factor)
            out.append(
                self.researcher.interpret_record(rec, thesis, memories_by_sleeve.get(rec.sleeve_id, []))
            )
        return out

    def _sync_asteroids(self, records: list[Any], journals: list[dict[str, Any]] | None = None) -> None:
        by_id = {row["asteroid_id"]: row for row in journals or [] if row.get("asteroid_id")}
        for rec in records:
            spec = rec.factor
            if spec.kind == "noise":
                continue
            aid = asteroid_id(spec.id, rec.sleeve_id)
            existing = self.db.get_asteroid(aid)
            previous = _json_obj((existing or {}).get("evidence"))
            metrics = rec.report.metrics if rec.report else {}
            merged: dict[str, Any] = {
                "state": rec.state,
                "reason": rec.reason,
                "passed": bool(rec.report.passed) if rec.report else False,
                "excess_sharpe": metrics.get("excess_sharpe"),
                "holdout_sharpe": metrics.get("holdout_sharpe") or metrics.get("sharpe"),
                "tape": metrics.get("tape"),
                "run_id": metrics.get("run_id"),
                "bar_fingerprint": metrics.get("bar_fingerprint"),
            }
            mining = by_id.get(aid)
            if mining:
                history = list(previous.get("mining_history") or [])
                if previous.get("mining"):
                    history.append(previous["mining"])
                merged["mining"] = mining
                merged["mining_history"] = history[-5:]
            else:
                if previous.get("mining"):
                    merged["mining"] = previous["mining"]
                if previous.get("mining_history"):
                    merged["mining_history"] = previous["mining_history"]
            self.db.upsert_asteroid(
                aid,
                seed_name(spec, rec.sleeve_id),
                rec.sleeve_id,
                spec.id,
                seed_hypothesis(spec),
                merged,
            )

    def list_asteroids(self) -> list[dict[str, Any]]:
        self.ensure_seed_asteroids()
        self._hydrate_asteroid_evidence()
        specs = {spec.id: spec for spec in candidate_universe()}
        board = self._promotion_board()
        rows: list[dict[str, Any]] = []
        for row in self.db.list_asteroids():
            evidence = _json_obj(row.get("evidence"))
            spec = specs.get(row["factor_id"])
            mining = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else {}
            legs = parse_legs(row)
            mix = is_mix(row["id"])
            state = mix_board_state(legs, row["sleeve_id"], board) if mix else (evidence.get("state") or "hypothesis")
            rows.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "default_name": seed_name(spec, row["sleeve_id"]) if spec else row["name"],
                    "sleeve_id": row["sleeve_id"],
                    "factor_id": row["factor_id"],
                    "hypothesis": row["hypothesis"],
                    "state": state,
                    "reason": evidence.get("reason"),
                    "run_id": evidence.get("run_id"),
                    "excess_sharpe": evidence.get("excess_sharpe"),
                    "hypothesis_locked": bool(row.get("hypothesis_locked")),
                    "pinned": bool(row.get("pinned")),
                    "mining_next": mining.get("next_action"),
                    "updated": row["updated"],
                    "factor_ids": legs,
                    "style": normalize_style(row.get("style")),
                    "stop_loss_pct": resolve_stops(row.get("style"), row.get("stop_loss_pct"), row.get("take_profit_pct"))[0],
                    "take_profit_pct": resolve_stops(row.get("style"), row.get("stop_loss_pct"), row.get("take_profit_pct"))[1],
                    "mix": mix,
                }
            )
        rank = {"paper": 0, "candidate": 1, "hypothesis": 2, "rejected": 3}
        rows.sort(key=lambda row: (rank.get(str(row["state"]), 9), str(row["sleeve_id"]), str(row["name"])))
        return rows

    def get_asteroid(self, asteroid_id: str) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        self._hydrate_asteroid_evidence()
        row = self.db.get_asteroid(asteroid_id)
        if row is None:
            return {"ok": False, "reason": "unknown_asteroid"}
        evidence = _json_obj(row.get("evidence"))
        legs = parse_legs(row)
        factor_ids = legs or ([str(row["factor_id"])] if row.get("factor_id") else [])
        placeholders = ",".join("?" for _ in factor_ids) or "?"
        eval_params: tuple[Any, ...]
        if factor_ids:
            eval_params = (*factor_ids, row["sleeve_id"])
            evals = self.db.fetchall(
                f"""SELECT factor_id, sleeve_id, market_id, symbol, metrics, passed, created, run_id
                    FROM evaluations WHERE factor_id IN ({placeholders}) AND sleeve_id = ?
                    ORDER BY id DESC LIMIT 48""",
                eval_params,
            )
        else:
            evals = []
        for ev in evals:
            ev["metrics"] = _json_obj(ev.get("metrics"))
        promo = self.db.fetchone(
            """SELECT factor_id, sleeve_id, state, reason, updated
               FROM promotions WHERE factor_id = ? AND sleeve_id = ?""",
            (row["factor_id"], row["sleeve_id"]),
        )
        spec = next((item for item in candidate_universe() if item.id == row["factor_id"]), None)
        mining = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else {}
        asteroid = dict(row)
        asteroid["evidence"] = evidence
        asteroid["state"] = evidence.get("state") or (promo or {}).get("state") or "hypothesis"
        asteroid["hypothesis_locked"] = bool(row.get("hypothesis_locked"))
        asteroid["pinned"] = bool(row.get("pinned"))
        asteroid["default_name"] = seed_name(spec, row["sleeve_id"]) if spec else row["name"]
        asteroid["mining"] = mining
        asteroid["factor_ids"] = factor_ids
        asteroid["style"] = normalize_style(row.get("style"))
        asteroid["stop_loss_pct"] = row.get("stop_loss_pct")
        asteroid["take_profit_pct"] = row.get("take_profit_pct")
        asteroid["mix"] = is_mix(row["id"])
        if asteroid["mix"]:
            asteroid["state"] = mix_board_state(asteroid["factor_ids"], row["sleeve_id"], self._promotion_board())
        sl, tp = resolve_stops(asteroid["style"], asteroid["stop_loss_pct"], asteroid["take_profit_pct"])
        asteroid["stop_loss_pct"] = sl
        asteroid["take_profit_pct"] = tp
        orders = self._asteroid_orders(row)
        sleeve = SLEEVE_BY_ID.get(row["sleeve_id"])
        symbols_seen = {str(item.get("symbol") or "") for item in orders if item.get("symbol")}
        marks = {symbol: self._symbol_mark(row["sleeve_id"], symbol) for symbol in symbols_seen}
        mark = marks.get(sleeve.symbol) if sleeve else None
        if mark is None:
            mark = self._sleeve_mark(row["sleeve_id"])
        ledger = mark_pnl(attribute_orders(orders), mark)
        ledger["books"] = books_by_symbol(orders, marks)
        tapes = sorted({str(item.get("tape") or "synthetic") for item in orders}) if orders else []
        ledger["tapes"] = tapes
        ledger["tape_synthetic"] = book_is_synthetic(orders)
        replays = replay_notes(evidence, evals)
        last_backtest = self.db.last_asteroid_backtest(asteroid_id)
        tf = quote_timeframe(row["sleeve_id"])
        return {
            "ok": True,
            "asteroid": asteroid,
            "promotion": promo,
            "evaluations": evals,
            "symbols": symbol_reads(evals, sleeve.symbol if sleeve else ""),
            "mining": mining,
            "ledger": ledger,
            "replays": replays,
            "last_backtest": last_backtest,
            "backtest_windows": window_choices(tf),
            "factors": [public_factor(item) for fid in factor_ids if (item := spec_by_id(fid))],
            "factor_catalog": factor_catalog(),
        }

    def _kill_public(self) -> dict[str, Any]:
        return {
            "tripped": self.kill.tripped,
            "reason": self.kill.reason,
            "book": self.kill.book,
        }

    def _llm_public(self) -> dict[str, Any]:
        form = llm_form_view(self.settings)
        return {
            "configured": form["configured"],
            "chat": form.get("chat"),
            "provider": form["provider"],
            "model": form["model"],
            "label": form["label"],
        }

    def llm_form(self) -> dict[str, Any]:
        return llm_form_view(self.settings)

    def list_models(self, fields: dict[str, Any]) -> dict[str, Any]:
        listed = list_llm_models(self.settings, fields)
        listed.pop("detail", None)
        return listed

    def save_llm(self, fields: dict[str, Any]) -> dict[str, Any]:
        saved = save_llm_file(self.settings, fields)
        if saved.get("ok"):
            shown = saved.get("llm") or {}
            self.db.audit(
                "user",
                "llm_config",
                {"provider": shown.get("provider"), "model": shown.get("model"), "configured": shown.get("configured")},
            )
        return saved

    def _symbol_mark(self, sleeve_id: str, symbol: str) -> float | None:
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        if sleeve is None or not symbol:
            return None
        try:
            bars = self.markets.get(sleeve.market_id).candles(symbol, limit=2)
        except Exception:  # noqa: BLE001
            return None
        if not bars:
            return None
        return float(bars[-1].close)

    def _sleeve_mark(self, sleeve_id: str) -> float | None:
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        if sleeve is None:
            return None
        try:
            bars = self.markets.get(sleeve.market_id).candles(sleeve.symbol, limit=2)
        except Exception:  # noqa: BLE001
            return None
        if not bars:
            return None
        return float(bars[-1].close)

    def patch_asteroid(self, asteroid_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        pin = fields.get("pinned") if "pinned" in fields else None
        allowed = {
            k: v
            for k, v in fields.items()
            if k in {"name", "hypothesis", "style", "stop_loss_pct", "take_profit_pct"} and v is not None
        }
        if "style" in allowed:
            allowed["style"] = normalize_style(allowed["style"])
        if "factor_ids" in fields and fields.get("factor_ids") is not None:
            row = self.db.get_asteroid(asteroid_id)
            if row is None:
                return {"ok": False, "reason": "unknown_asteroid"}
            if not is_mix(asteroid_id):
                return {"ok": False, "reason": "seed_legs_locked"}
            legs = sanitize_legs(list(fields.get("factor_ids") or []))
            if len(legs) < 2:
                return {"ok": False, "reason": "need_two_factors"}
            allowed["legs"] = legs
            allowed["factor_id"] = legs[0]
        if not allowed and pin is None:
            return {"ok": False, "reason": "empty_patch"}
        if allowed:
            row = self.db.update_asteroid(asteroid_id, allowed)
            if row is None:
                return {"ok": False, "reason": "unknown_asteroid"}
        if pin is not None:
            row = self.db.set_asteroid_pinned(asteroid_id, bool(pin))
            if row is None:
                return {"ok": False, "reason": "unknown_asteroid"}
        touched = sorted(k for k in allowed if k != "factor_id")
        if pin is not None:
            touched.append("pinned")
        self.db.audit("user", "asteroid_patch", {"id": asteroid_id, "fields": touched})
        return self.get_asteroid(asteroid_id)

    def compose_asteroid(
        self,
        sleeve_id: str,
        factor_ids: list[str],
        *,
        name: str | None = None,
        style: str = "conservative",
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        hypothesis: str | None = None,
    ) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        if sleeve is None:
            return {"ok": False, "reason": "unknown_sleeve"}
        legs = sanitize_legs(factor_ids)
        if len(legs) < 2:
            return {"ok": False, "reason": "need_two_factors"}
        aid = mix_asteroid_id(sleeve_id, legs)
        chosen = normalize_style(style)
        sl, tp = resolve_stops(chosen, stop_loss_pct, take_profit_pct)
        title = name or ("组合 · " + sleeve.label_zh)
        note = hypothesis or "同一资产线上的 RSI 族组合。仍对照 RSI(14)，不打开主网。"
        self.db.insert_asteroid(
            aid,
            title,
            sleeve_id,
            legs[0],
            note,
            legs=legs,
            style=chosen,
            stop_loss_pct=sl,
            take_profit_pct=tp,
        )
        self.db.audit("user", "asteroid_compose", {"id": aid, "legs": legs, "style": chosen})
        return self.get_asteroid(aid)

    def _promotion_board(self) -> dict[tuple[str, str], str]:
        return {
            (row["factor_id"], row["sleeve_id"]): row["state"]
            for row in self.db.fetchall("SELECT factor_id, sleeve_id, state FROM promotions")
        }

    def _asteroid_orders(self, row: dict[str, Any]) -> list[dict[str, Any]]:
        aid = row["id"]
        if is_mix(aid):
            return self.db.fetchall(
                """SELECT id, side, quantity, price, fee, ts, mode, symbol, tape, asteroid_id
                   FROM orders WHERE asteroid_id = ? ORDER BY ts ASC""",
                (aid,),
            )
        return self.db.fetchall(
            """SELECT id, side, quantity, price, fee, ts, mode, symbol, tape, asteroid_id
               FROM orders
               WHERE asteroid_id = ?
                  OR (asteroid_id IS NULL AND factor_id = ? AND sleeve_id = ?)
               ORDER BY ts ASC""",
            (aid, row["factor_id"], row["sleeve_id"]),
        )

    def _signal_fills(self, records: list[Any]) -> list[dict[str, Any]]:
        """Match each planet to its latest signal on the real paper tape when available."""
        sleeves_in = {rec.sleeve_id for rec in records}
        board = {
            (row["factor_id"], row["sleeve_id"]): row["state"]
            for row in self.db.fetchall("SELECT factor_id, sleeve_id, state FROM promotions")
        }
        specs = {spec.id: spec for spec in candidate_universe()}
        fills: list[dict[str, Any]] = []
        for ast in self.db.list_asteroids():
            if ast["sleeve_id"] not in sleeves_in:
                continue
            fills.extend(self._fill_one_asteroid(ast, specs, board))
        fills.extend(self._apply_stops(sleeves_in))
        return fills

    def _fill_one_asteroid(
        self,
        ast: dict[str, Any],
        specs: dict[str, Any],
        board: dict[tuple[str, str], str],
    ) -> list[dict[str, Any]]:
        sleeve = SLEEVE_BY_ID.get(ast["sleeve_id"])
        if sleeve is None:
            return []
        legs = parse_legs(ast)
        if not legs:
            return []
        style = normalize_style(ast.get("style"))
        paper_legs = [fid for fid in legs if board.get((fid, sleeve.id)) == "paper"]
        if not paper_legs:
            return []
        if style == "conservative" and len(paper_legs) != len(legs):
            return []
        market = self.markets.get(sleeve.market_id)
        bars = market.candles(sleeve.symbol, limit=800)
        if not bars or bars[-1].close <= 0:
            return []
        price = bars[-1].close
        signs = []
        for fid in legs:
            spec = specs.get(fid)
            if spec is None:
                signs.append(0.0)
                continue
            signs.append(float(tradable_sign(latest_raw_signal(spec, bars), sleeve.asset_class)))
        sign = tradable_sign(combine_raw(signs, style), sleeve.asset_class)
        book = self.markets.book_for(sleeve.market_id)
        unit = max(sleeve.min_qty, (book.equity() * SLICE_PCT * size_mult(style)) / price)
        current = net_qty(self._asteroid_orders(ast))
        planned = plan_fill(sign, current, unit)
        if planned is None:
            return []
        side, qty = planned
        factor_id = paper_legs[0]
        out: list[dict[str, Any]] = []
        for step in order_slices(qty, unit):
            placed = self.operator.place(
                sleeve.market_id,
                Order(
                    symbol=sleeve.symbol,
                    side=side,
                    quantity=step,
                    factor_id=factor_id,
                    asteroid_id=ast["id"],
                ),
                live_enabled=False,
                grokbot_scope="local",
            )
            if not placed.get("ok"):
                break
            fill = placed.get("fill") or {}
            out.append(
                {
                    "factor_id": factor_id,
                    "sleeve_id": sleeve.id,
                    "asteroid_id": ast["id"],
                    "side": side,
                    "quantity": step,
                    "signal": sign,
                    "price": fill.get("price"),
                    "tape": fill.get("tape"),
                }
            )
        return out

    def _apply_stops(self, sleeves: set[str]) -> list[dict[str, Any]]:
        fills: list[dict[str, Any]] = []
        for ast in self.db.list_asteroids():
            if ast["sleeve_id"] not in sleeves:
                continue
            sleeve = SLEEVE_BY_ID.get(ast["sleeve_id"])
            if sleeve is None:
                continue
            orders = self._asteroid_orders(ast)
            if book_is_synthetic(orders):
                continue
            book = attribute_orders(orders)
            qty = float(book.get("quantity") or 0)
            avg = float(book.get("avg_price") or 0)
            if abs(qty) < 1e-12 or avg <= 0:
                continue
            mark = self._symbol_mark(sleeve.id, sleeve.symbol)
            if mark is None:
                continue
            sl, tp = resolve_stops(ast.get("style"), ast.get("stop_loss_pct"), ast.get("take_profit_pct"))
            if hit_stop(avg, float(mark), qty, sl, tp) is None:
                continue
            price = float(mark)
            unit = max(sleeve.min_qty, (self.markets.book_for(sleeve.market_id).equity() * SLICE_PCT) / price)
            planned = plan_fill(0, qty, unit)
            if planned is None:
                continue
            side, size = planned
            legs = parse_legs(ast)
            factor_id = legs[0] if legs else ast["factor_id"]
            for step in order_slices(size, unit):
                placed = self.operator.place(
                    sleeve.market_id,
                    Order(
                        symbol=sleeve.symbol,
                        side=side,
                        quantity=step,
                        factor_id=factor_id,
                        asteroid_id=ast["id"],
                        reduce_only=True,
                    ),
                    live_enabled=False,
                    grokbot_scope="local",
                )
                if not placed.get("ok"):
                    break
                fill = placed.get("fill") or {}
                fills.append(
                    {
                        "factor_id": factor_id,
                        "sleeve_id": sleeve.id,
                        "asteroid_id": ast["id"],
                        "side": side,
                        "quantity": step,
                        "signal": 0,
                        "price": fill.get("price"),
                        "tape": fill.get("tape"),
                        "reason": "stop",
                    }
                )
        return fills

    def handle_chat(
        self,
        text: str,
        asteroid_id: str | None = None,
        session_id: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        for event in self.handle_chat_events(text, asteroid_id, session_id=session_id, model=model):
            if event.get("type") == "done":
                result = event.get("result")
        return result or {"tool": "overview", "reply": "没有回复。", "data": None, "model": "rules", "trace": []}

    def handle_chat_events(
        self,
        text: str,
        asteroid_id: str | None = None,
        session_id: str | None = None,
        model: str | None = None,
    ):
        session = self._ensure_session(session_id, model)
        sid = session["id"]
        chosen = (model or session.get("model") or "").strip()
        history = self.db.list_chat_messages(sid)
        memories = self.db.list_pulse_memories(12)
        self.db.add_chat_message(sid, "user", text)
        if (session.get("title") or "新对话") == "新对话":
            title = " ".join(text.strip().split())[:24] or "新对话"
            self.db.patch_chat_session(sid, title=title)
        use_rules = (self.settings.pulsar_chat_backend or "auto").strip().lower() == "rules" or chosen == "rules"
        endpoint = None if use_rules else with_model(resolve_llm(self.settings), chosen or None)
        def _persist(event: dict[str, Any]) -> dict[str, Any]:
            if event.get("type") != "done":
                return event
            result = dict(event.get("result") or {})
            result["session_id"] = sid
            self.db.add_chat_message(
                sid,
                "assistant",
                str(result.get("reply") or ""),
                tool=result.get("tool"),
                data={"model": result.get("model")},
            )
            event = dict(event)
            event["result"] = result
            return event
        if endpoint is not None and not chat_ready(endpoint.base_url):
            note = (
                f"{endpoint.model or '这个模型'} 已记下，但 Cursor 官方没有脉冲要用的对话接口。"
                "先用本地规则。要开口请换成 DeepSeek，或 xAI 控制台那把 xai- 钥匙。"
            )
            yield {"type": "thought", "text": note + "\n"}
            for event in self._rule_chat_events(text, asteroid_id):
                if event.get("type") == "done":
                    routed = event["result"]
                    routed["reply"] = note + "\n" + routed["reply"]
                    routed["model"] = "rules"
                    routed["trace"] = [{"kind": "thought", "text": note}] + list(routed.get("trace") or [])
                yield _persist(event)
            return
        if endpoint is not None:
            try:
                for event in PulseAgent(self, endpoint).converse_events(
                    text, asteroid_id, history=history, memories=memories
                ):
                    yield _persist(event)
                return
            except Exception as exc:  # noqa: BLE001
                note = _pulse_failure(exc) + "先用本地规则。"
                yield {"type": "thought", "text": note + "\n"}
                for event in self._rule_chat_events(text, asteroid_id):
                    if event.get("type") == "done":
                        routed = event["result"]
                        routed["reply"] = note + "\n" + routed["reply"]
                        routed["model"] = "rules"
                    yield _persist(event)
                return
        for event in self._rule_chat_events(text, asteroid_id):
            yield _persist(event)

    def pulse_dispatch(
        self,
        name: str,
        args: dict[str, Any],
        user_text: str,
        asteroid_id: str | None,
    ) -> dict[str, Any]:
        args = args or {}
        target = str(args.get("asteroid_id") or asteroid_id or "")
        if name == "overview":
            ov = self.overview()
            return {
                "live_enabled": ov.get("live_enabled"),
                "kill": ov.get("kill"),
                "accounts": [
                    {
                        "sleeve_id": row.get("sleeve_id") or row.get("market_id"),
                        "equity": row.get("equity"),
                        "cash": row.get("cash"),
                    }
                    for row in ov.get("accounts") or []
                ],
                "paper": sum(1 for row in ov.get("board") or [] if row.get("state") == "paper"),
                "pinned": [row.get("name") for row in ov.get("asteroids") or [] if row.get("pinned")],
            }
        if name == "list_asteroids":
            return {
                "asteroids": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "state": row["state"],
                        "sleeve_id": row["sleeve_id"],
                        "pinned": row["pinned"],
                        "mining_next": row.get("mining_next"),
                    }
                    for row in self.list_asteroids()
                ]
            }
        if name == "get_asteroid":
            if not target:
                return {"ok": False, "reason": "no_asteroid"}
            return _slim_asteroid(self.get_asteroid(target))
        if name == "patch_asteroid":
            if not target:
                return {"ok": False, "reason": "no_asteroid"}
            fields = {
                "name": args.get("name"),
                "hypothesis": args.get("hypothesis"),
                "style": args.get("style"),
                "stop_loss_pct": args.get("stop_loss_pct"),
                "take_profit_pct": args.get("take_profit_pct"),
            }
            if "pinned" in args:
                fields["pinned"] = args.get("pinned")
            if args.get("factor_ids"):
                fields["factor_ids"] = args.get("factor_ids")
            return _slim_asteroid(self.patch_asteroid(target, fields))
        if name == "compose_asteroid":
            return _slim_asteroid(
                self.compose_asteroid(
                    str(args.get("sleeve_id") or ""),
                    list(args.get("factor_ids") or []),
                    name=args.get("name"),
                    style=str(args.get("style") or "conservative"),
                    stop_loss_pct=args.get("stop_loss_pct"),
                    take_profit_pct=args.get("take_profit_pct"),
                    hypothesis=args.get("hypothesis"),
                )
            )
        if name == "start_research":
            result = self.research(asteroid_id=target or None)
            detail = result[0].get("detail") if result else {}
            return {
                "ok": bool(result and result[0].get("ok")),
                "paper": len((detail or {}).get("paper") or []),
                "rejected": len((detail or {}).get("rejected") or []),
                "fills": (detail or {}).get("fills") or [],
            }
        if name == "queue_grokbot":
            kind = str(args.get("kind") or "research")
            return self.queue_grokbot(kind, target or None)
        if name == "risk_status":
            return {"kill": self._kill_public()}
        if name == "trip_kill":
            if not any(word in user_text.lower() for word in ("停机", "kill", "halt")):
                return {"ok": False, "reason": "kill_requires_explicit_user_request"}
            return self.trip("pulse_kill")
        if name == "backtest_asteroid":
            if not target:
                return {"ok": False, "reason": "no_asteroid"}
            return _slim_backtest(
                self.backtest_asteroid(
                    target,
                    window=args.get("window"),
                    start=args.get("start"),
                    end=args.get("end"),
                    style=args.get("style"),
                    stop_loss_pct=args.get("stop_loss_pct"),
                    take_profit_pct=args.get("take_profit_pct"),
                )
            )
        if name == "remember":
            return self.remember(str(args.get("title") or ""), str(args.get("body") or args.get("text") or ""))
        if name == "recall":
            return self.recall()
        if name == "forget":
            return self.forget(args.get("memory_id"))
        if name == "add_watch":
            return self.add_watch(str(args.get("sleeve_id") or ""), str(args.get("symbol") or ""))
        if name == "remove_watch":
            return self.remove_watch(str(args.get("sleeve_id") or ""), str(args.get("symbol") or ""))
        if name == "propose_self_improve":
            return self.propose_self_improve(str(args.get("mode") or "thrifty"), args.get("sleeve_id"))
        if name == "grant_self_improve":
            sid = str(args.get("stage_id") or "")
            if not sid:
                latest = self.db.last_self_improve_stage("proposed") or self.db.last_self_improve_stage("granted")
                sid = str((latest or {}).get("id") or "")
            scopes = args.get("scopes")
            if not sid:
                return {"ok": False, "reason": "no_stage"}
            return self.grant_and_run_self_improve(sid, scopes)
        if name == "self_improve_briefing":
            return self.self_improve_public(args.get("stage_id"))
        return {"ok": False, "reason": "unknown_tool", "tool": name}

    def _ensure_session(self, session_id: str | None, model: str | None = None) -> dict[str, Any]:
        if session_id:
            row = self.db.get_chat_session(session_id)
            if row:
                if model and model != row.get("model"):
                    patched = self.db.patch_chat_session(session_id, model=model)
                    return patched or row
                return row
        created = self.create_session(model=model)
        return created["session"]

    def create_session(self, title: str | None = None, model: str | None = None) -> dict[str, Any]:
        form = self._llm_public()
        chosen = (model or form.get("model") or "rules").strip() or "rules"
        row = self.db.create_chat_session("ses_" + uuid.uuid4().hex[:12], title or "新对话", chosen)
        return {"ok": True, "session": row, "messages": []}

    def list_sessions(self) -> dict[str, Any]:
        return {"sessions": self.db.list_chat_sessions(), "memories": self.db.list_pulse_memories(12)}

    def get_session(self, session_id: str) -> dict[str, Any]:
        row = self.db.get_chat_session(session_id)
        if row is None:
            return {"ok": False, "reason": "unknown_session"}
        return {
            "ok": True,
            "session": row,
            "messages": self.db.list_chat_messages(session_id),
            "memories": self.db.list_pulse_memories(12),
        }

    def patch_session(self, session_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        row = self.db.patch_chat_session(
            session_id,
            title=fields.get("title"),
            model=fields.get("model"),
        )
        if row is None:
            return {"ok": False, "reason": "unknown_session"}
        return {"ok": True, "session": row}

    def delete_session(self, session_id: str) -> dict[str, Any]:
        if not self.db.delete_chat_session(session_id):
            return {"ok": False, "reason": "unknown_session"}
        return {"ok": True}

    def remember(self, title: str, body: str) -> dict[str, Any]:
        text = (body or "").strip()
        if not text:
            return {"ok": False, "reason": "empty_memory"}
        heading = (title or text[:24]).strip() or "记忆"
        row = self.db.add_pulse_memory(heading[:80], text[:2000])
        return {"ok": True, "memory": row}

    def recall(self) -> dict[str, Any]:
        return {"ok": True, "memories": self.db.list_pulse_memories()}

    def forget(self, memory_id: Any) -> dict[str, Any]:
        try:
            mid = int(memory_id)
        except (TypeError, ValueError):
            return {"ok": False, "reason": "unknown_memory"}
        if not self.db.delete_pulse_memory(mid):
            return {"ok": False, "reason": "unknown_memory"}
        return {"ok": True, "memory_id": mid}

    def add_watch(self, sleeve_id: str, symbol: str) -> dict[str, Any]:
        if sleeve_id not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve"}
        name = _clean_symbol(symbol)
        if not name:
            return {"ok": False, "reason": "bad_symbol"}
        self.db.add_tape_watch(sleeve_id, name)
        self._watch_rows = []
        return {"ok": True, "symbol": name, "sleeve_id": sleeve_id, "tape": self.tape_board(force=True)}

    def remove_watch(self, sleeve_id: str, symbol: str) -> dict[str, Any]:
        name = _clean_symbol(symbol)
        if sleeve_id not in SLEEVE_BY_ID or not name:
            return {"ok": False, "reason": "unknown_watch"}
        if name in watchlist_for(sleeve_id):
            return {"ok": False, "reason": "seed_watch_locked"}
        if not self.db.delete_tape_watch(sleeve_id, name):
            return {"ok": False, "reason": "unknown_watch"}
        self._watch_rows = []
        return {"ok": True, "symbol": name, "sleeve_id": sleeve_id, "tape": self.tape_board(force=True)}

    def _backtest_universe(self, sleeve_id: str, legs: list[str]) -> list[str]:
        if not self._watch_rows:
            self.watchlists()
        group = next((row for row in self._watch_rows if row.get("sleeve_id") == sleeve_id), None)
        quotes = list((group or {}).get("symbols") or [])
        bars_map = {
            str(item.get("symbol") or ""): self._bars_by_key.get((sleeve_id, str(item.get("symbol") or "")), [])
            for item in quotes
        }
        names: list[str] = []
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        if sleeve:
            names.append(sleeve.symbol)
        specs = {spec.id: spec for spec in screening_specs()}
        chosen = next((fid for fid in legs if fid in specs), None)
        picked = pick_symbols(specs[chosen], quotes, bars_map) if chosen else []
        for symbol in picked:
            if symbol not in names:
                names.append(symbol)
        if len(names) < 2:
            for symbol in watchlist_for(sleeve_id):
                if symbol not in names:
                    names.append(symbol)
        return names[:8]

    def backtest_asteroid(
        self,
        asteroid_id: str,
        window: str | None = None,
        start: str | None = None,
        end: str | None = None,
        style: str | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
    ) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        row = self.db.get_asteroid(asteroid_id)
        if row is None:
            return {"ok": False, "reason": "unknown_asteroid"}
        sleeve = SLEEVE_BY_ID.get(row["sleeve_id"])
        if sleeve is None:
            return {"ok": False, "reason": "unknown_sleeve"}
        legs = parse_legs(row)
        style = normalize_style(style if style else row.get("style"))
        if stop_loss_pct is None:
            stop_loss_pct = row.get("stop_loss_pct")
        if take_profit_pct is None:
            take_profit_pct = row.get("take_profit_pct")
        sl, tp = resolve_stops(style, stop_loss_pct, take_profit_pct)
        market = self.markets.get(sleeve.market_id)
        tf = quote_timeframe(sleeve.id)
        guessed = resolve_window(timeframe=tf, bars=[], window=window, start=start, end=end)
        limit = fetch_limit(tf, guessed)
        try:
            bars = market.candles(sleeve.symbol, timeframe=tf, limit=limit)
        except Exception:  # noqa: BLE001
            bars = []
        resolved = resolve_window(timeframe=tf, bars=bars, window=window, start=start, end=end)
        if resolved.get("id") != "max":
            bars = slice_bars(bars, resolved["start"], resolved["end"])
        tape = getattr(market, "_last_tape", None) or getattr(market, "tape_source", "synthetic")
        before = self.db.fetchone("SELECT COUNT(*) AS n FROM orders") or {"n": 0}
        report = evaluate_planet(
            legs,
            bars,
            sleeve.fee_bps,
            style,
            symbol=sleeve.symbol,
            sleeve_id=sleeve.id,
            timeframe=tf,
            tape=tape,
            primary=True,
            stop_loss_pct=sl,
            take_profit_pct=tp,
        )
        pub = public_window(resolved)
        report.metrics.update(pub)
        if bars:
            actual_start = bars[0].ts.date().isoformat()
            actual_end = bars[-1].ts.date().isoformat()
            report.metrics["actual_start"] = actual_start
            report.metrics["actual_end"] = actual_end
            req_start = pub.get("start")
            report.metrics["window_truncated"] = bool(req_start and actual_start > str(req_start))
        report.metrics["style"] = style
        report.metrics["stop_loss_pct"] = sl
        report.metrics["take_profit_pct"] = tp
        for leg in report.metrics.get("factor_legs") or []:
            if not isinstance(leg, dict):
                continue
            leg.update(pub)
            leg["style"] = style
            leg["stop_loss_pct"] = sl
            leg["take_profit_pct"] = tp
            if bars:
                leg["actual_start"] = report.metrics.get("actual_start")
                leg["actual_end"] = report.metrics.get("actual_end")
                leg["window_truncated"] = report.metrics.get("window_truncated")
        extras: list[dict[str, Any]] = [universe_row(report)]
        universe_names = self._backtest_universe(sleeve.id, legs)
        for symbol in universe_names:
            if symbol == sleeve.symbol:
                continue
            try:
                other = market.candles(symbol, timeframe=tf, limit=limit)
            except Exception:  # noqa: BLE001
                other = []
            if resolved.get("id") != "max":
                other = slice_bars(other, resolved["start"], resolved["end"])
            other_tape = getattr(market, "_last_tape", None) or getattr(market, "tape_source", tape)
            extra = evaluate_planet(
                legs,
                other,
                sleeve.fee_bps,
                style,
                symbol=symbol,
                sleeve_id=sleeve.id,
                timeframe=tf,
                tape=other_tape,
                primary=False,
                stop_loss_pct=sl,
                take_profit_pct=tp,
                include_legs=False,
            )
            need = 80 if tf.startswith("1d") else 200
            if int((extra.metrics or {}).get("bar_count") or 0) >= need:
                extras.append(universe_row(extra))
        report.metrics["universe"] = extras
        report.metrics["asteroid_id"] = asteroid_id
        if report.metrics.get("packet") is not None or report.metrics.get("primary"):
            attach_packet(report)
        stored = self.db.add_asteroid_backtest(
            f"bt_{uuid.uuid4().hex[:12]}",
            asteroid_id,
            sleeve.id,
            legs,
            style,
            report.metrics,
            report.reasons,
            report.passed,
        )
        after = self.db.fetchone("SELECT COUNT(*) AS n FROM orders") or {"n": 0}
        self.db.audit(
            "pulse",
            "backtest",
            {"asteroid_id": asteroid_id, "passed": report.passed, "placed_fills": False},
        )
        return {
            "ok": True,
            "placed_fills": False,
            "orders_unchanged": int(before.get("n") or 0) == int(after.get("n") or 0),
            "backtest": stored,
        }

    def queue_grokbot(self, kind: str, asteroid_id: str | None = None, mode: str = "thrifty") -> dict[str, Any]:
        allowed = {"research", "improve", "validate"}
        if kind not in allowed:
            return {"ok": False, "reason": "unknown_job"}
        payload: dict[str, Any] = {"kind": kind}
        if asteroid_id:
            payload["asteroid_id"] = asteroid_id
        if kind == "improve":
            payload["mode"] = mode
            if asteroid_id:
                row = self.db.get_asteroid(asteroid_id)
                if row:
                    payload["sleeve_id"] = row["sleeve_id"]
        job = self.db.enqueue_job(uuid.uuid4().hex, kind, payload)
        self.db.audit("grokbot", "enqueue", {"id": job["id"], "kind": kind})
        return {"ok": True, "job": job}

    def grokbot_jobs(self) -> list[dict[str, Any]]:
        return self.db.list_jobs()

    def grokbot_public_jobs(self, asteroid_id: str | None = None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for job in self.grokbot_jobs():
            payload = job.get("payload") or {}
            target = payload.get("asteroid_id")
            if asteroid_id and target != asteroid_id:
                continue
            rows.append(
                {
                    "id": job.get("id"),
                    "kind": job.get("kind"),
                    "status": job.get("status"),
                    "asteroid_id": target,
                    "updated": job.get("updated"),
                }
            )
        return rows

    def work_grokbot(self) -> dict[str, Any]:
        job = self.db.claim_job()
        if job is None:
            return {"ok": False, "reason": "empty"}
        payload = job.get("payload") or {}
        try:
            if job["kind"] == "research":
                result = self.research(asteroid_id=payload.get("asteroid_id"))
                detail = {"results": result}
            elif job["kind"] == "improve":
                detail = self.improve(
                    mode=str(payload.get("mode") or "thrifty"),
                    sleeve_id=payload.get("sleeve_id"),
                )
            else:
                detail = self._grokbot_validate()
            saved = self.db.finish_job(job["id"], "done", detail)
            return {"ok": True, "job": saved}
        except Exception as exc:  # noqa: BLE001
            saved = self.db.finish_job(job["id"], "failed", {"error": str(exc)})
            return {"ok": False, "job": saved, "reason": str(exc)}

    def dispatch_grokbot_planet(self, asteroid_id: str, kind: str = "research") -> dict[str, Any]:
        """Queue overnight research and replay for one planet. No live keys in the payload."""
        self.ensure_seed_asteroids()
        if self.db.get_asteroid(asteroid_id) is None:
            return {"ok": False, "reason": "unknown_asteroid", "live_enabled": self.settings.live_enabled()}
        job_kind = kind if kind in {"research", "improve", "validate"} else "research"
        queued = self.queue_grokbot(job_kind, asteroid_id)
        if not queued.get("ok"):
            return {
                "ok": False,
                "reason": queued.get("reason") or "queue_failed",
                "live_enabled": self.settings.live_enabled(),
            }
        replay = self.queue_grokbot("validate", asteroid_id) if job_kind == "research" else {"ok": True, "job": None}
        overnight = self.overnight_grokbot("thrifty")
        return {
            "ok": True,
            "live_enabled": self.settings.live_enabled(),
            "job": self._job_card(queued.get("job")),
            "replay_job": self._job_card(replay.get("job")),
            "overnight": overnight,
            "jobs": self.grokbot_public_jobs(asteroid_id),
        }

    def _job_card(self, job: dict[str, Any] | None) -> dict[str, Any] | None:
        if not job:
            return None
        payload = job.get("payload") or {}
        return {
            "id": job.get("id"),
            "kind": job.get("kind"),
            "status": job.get("status"),
            "asteroid_id": payload.get("asteroid_id"),
            "updated": job.get("updated"),
        }

    def overnight_grokbot(self, mode: str = "thrifty") -> dict[str, Any]:
        """Drain already queued paper jobs until the research budget stops. Does not start a cloud loop."""
        if mode not in ("thrifty", "chunked", "global"):
            return {"ok": False, "reason": "unknown_mode", "live_enabled": self.settings.live_enabled()}
        if not self._overnight_lock.acquire(blocking=False):
            return {"ok": True, "reason": "busy", "where": "local", "live_enabled": self.settings.live_enabled(), "jobs": []}
        try:
            return self._drain_grokbot(mode)
        finally:
            self._overnight_lock.release()

    def _drain_grokbot(self, mode: str) -> dict[str, Any]:
        budget = Budget.from_settings(self.settings, mode)
        worked: list[dict[str, Any]] = []
        while budget.stop_reason() is None:
            queued = self.db.fetchone(
                "SELECT id FROM grokbot_jobs WHERE status = 'queued' ORDER BY created ASC LIMIT 1"
            )
            if queued is None:
                break
            outcome = self.work_grokbot()
            job = outcome.get("job") or {}
            worked.append(
                {
                    "id": job.get("id"),
                    "kind": job.get("kind"),
                    "status": job.get("status"),
                    "ok": bool(outcome.get("ok")),
                }
            )
            budget.charge(0)
        reason = None if worked else "empty"
        self.db.audit(
            "grokbot",
            "overnight",
            {"jobs": len(worked), "mode": mode, "reason": reason, "stop": budget.snapshot().get("stop_reason")},
        )
        return {
            "ok": True,
            "reason": reason,
            "where": "local",
            "mode": mode,
            "live_enabled": self.settings.live_enabled(),
            "jobs": worked,
            "budget": budget.snapshot(),
        }

    def _grokbot_validate(self) -> dict[str, Any]:
        board = self.overview()["board"]
        noise_open = [
            row
            for row in board
            if row.get("factor_id") == "noise_control" and row.get("state") != "rejected"
        ]
        return {"ok": not noise_open, "noise_open": noise_open, "live_enabled": self.settings.live_enabled()}

    def _rule_chat(self, text: str, asteroid_id: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        for event in self._rule_chat_events(text, asteroid_id):
            if event.get("type") == "done":
                result = event.get("result")
        return result or {"tool": "overview", "reply": "没有回复。", "data": None, "model": "rules", "trace": []}

    def _rule_chat_events(self, text: str, asteroid_id: str | None = None):
        if any(word in text for word in ("准许开工", "准许进化", "准了")):
            tool = "grant_self_improve"
        elif any(word in text for word in ("阶段简报", "进化简报")):
            tool = "self_improve_briefing"
        elif any(word in text for word in ("唤醒递归自我改进", "唤醒", "自行进化")):
            tool = "propose_self_improve"
        elif any(word in text for word in ("回测", "backtest")):
            tool = "backtest_asteroid"
        elif any(word in text for word in ("忘掉", "forget")):
            tool = "forget"
        elif any(word in text for word in ("记住", "remember")):
            tool = "remember"
        elif "记忆" in text:
            tool = "recall"
        else:
            tool = self.chat.route(text)
        thought = ROUTE_THOUGHT_ZH.get(tool) or f"按本地规则走 {tool}。"
        yield {"type": "thought", "text": thought + "\n"}
        yield {"type": "tool", "name": tool}
        if tool == "start_research":
            payload = self.research(asteroid_id=asteroid_id)
            reply = format_research(payload[0])
        elif tool == "queue_grokbot":
            kind = "improve" if any(word in text for word in ("改进", "improve", "自迭代")) else "research"
            payload = self.queue_grokbot(kind, asteroid_id)
            reply = format_grokbot(payload)
        elif tool == "list_asteroids":
            payload = self.list_asteroids()
            reply = format_asteroids(payload)
        elif tool == "read_asteroid":
            payload, reply = self._asteroid_brief(asteroid_id)
        elif tool == "why_not_promoted":
            payload, reply = self._why_chat(asteroid_id)
        elif tool == "risk_status":
            payload = self._kill_public()
            reply = format_risk(payload)
        elif tool == "kill":
            payload = self.trip("chat_kill")
            reply = "已停机。后续下单将被拒绝。不能从对话打开主网。"
        elif tool == "paper_trade":
            payload = {"ok": False, "reason": "use_start_research_to_paper_fill_promoted"}
            reply = "过门之后按最新信号记模拟成交。信号和仓位没变就不再加仓。聊天里没有下单席。"
        elif tool == "list_factors":
            payload = self.overview()["board"]
            ast_row = self.db.get_asteroid(asteroid_id) if asteroid_id else None
            if ast_row:
                payload = [
                    row
                    for row in payload
                    if row.get("factor_id") == ast_row["factor_id"] and row.get("sleeve_id") == ast_row["sleeve_id"]
                ]
            reply = format_board(payload)
        elif tool == "start_improve":
            payload = self.improve()
            reply = format_improve(payload)
        elif tool == "propose_self_improve":
            payload = self.propose_self_improve()
            reply = format_self_improve_propose(payload)
        elif tool == "grant_self_improve":
            latest = self.db.last_self_improve_stage("proposed") or self.db.last_self_improve_stage("granted")
            if not latest:
                payload = {"ok": False, "reason": "no_stage"}
                reply = "还没有待准许的阶段。先说「唤醒递归自我改进」。"
            else:
                payload = self.grant_and_run_self_improve(str(latest["id"]))
                reply = format_self_improve_briefing(payload)
        elif tool == "self_improve_briefing":
            payload = self.self_improve_public()
            reply = format_self_improve_briefing(payload)
        elif tool == "harness_status":
            payload = self.harness_status()
            reply = format_harness(payload)
        elif tool == "backtest_asteroid":
            if not asteroid_id:
                payload = {"ok": False, "reason": "no_asteroid"}
                reply = "先对准一颗小行星，再回测。回测对照 RSI(14)，不下模拟成交。"
            else:
                payload = self.backtest_asteroid(asteroid_id)
                reply = format_backtest(payload)
        elif tool == "remember":
            body = text.split("记住", 1)[-1].lstrip("：: ").strip() or text
            payload = self.remember("", body)
            reply = format_memories(payload)
        elif tool == "recall":
            payload = self.recall()
            reply = format_memories(payload)
        elif tool == "forget":
            payload = {"ok": False, "reason": "need_memory_id"}
            reply = "忘掉哪一条？先看记忆列表，再指定编号。"
        else:
            payload = self.overview()
            reply = format_overview(payload)
        self.db.audit("chat", tool, {"text": text, "asteroid_id": asteroid_id})
        yield {
            "type": "done",
            "result": {
                "tool": tool,
                "reply": reply,
                "data": payload,
                "model": "rules",
                "trace": [
                    {"kind": "thought", "text": thought},
                    {"kind": "route", "name": tool, "note": "本地规则选了这个工具"},
                ],
            },
        }

    def _why_chat(self, asteroid_id: str | None) -> tuple[list[dict[str, Any]], str]:
        ast_row = self.db.get_asteroid(asteroid_id) if asteroid_id else None
        if ast_row is None:
            payload = self.why()
            return payload, format_rejections(payload)
        got, reply = self._asteroid_brief(asteroid_id)
        ast = got.get("asteroid") or {}
        promo = got.get("promotion") or {}
        item = {
            "factor_id": ast.get("factor_id"),
            "sleeve_id": ast.get("sleeve_id"),
            "state": ast.get("state") or promo.get("state"),
            "reason": promo.get("reason") or "",
        }
        return [item], reply

    def _asteroid_brief(self, asteroid_id: str | None) -> tuple[dict[str, Any], str]:
        if not asteroid_id:
            return {"ok": False, "reason": "no_asteroid"}, (
                "先对准一颗小行星，再问为什么被拒、假设还成不成立、下一步改不改。"
            )
        got = self.get_asteroid(asteroid_id)
        if not got.get("ok"):
            return got, "没有这颗小行星。先打开总览，再对准一颗。"
        ast = got["asteroid"]
        mining = got.get("mining") if isinstance(got.get("mining"), dict) else {}
        reply = format_asteroid_brief(ast, got.get("promotion"), mining)
        return got, reply

    def harness_status(self, sleeve_id: str | None = None) -> list[dict[str, Any]]:
        ids = (sleeve_id,) if sleeve_id else sleeve_ids()
        out: list[dict[str, Any]] = []
        for sid in ids:
            current = self.get_harness(sid)
            history = self.db.list_harness_snapshots(sid)[:8]
            for row in history:
                if isinstance(row.get("spec"), str):
                    try:
                        row["spec"] = json.loads(row["spec"])
                    except json.JSONDecodeError:
                        pass
            public = _harness_public(current)
            out.append({"current": public, "history": history, "reason": public["reason"]})
        return out

    def rollback_harness(self, sleeve_id: str, version: int) -> dict[str, Any]:
        row = self.db.rollback_harness(sleeve_id, version)
        if row is None:
            return {"ok": False, "reason": "unknown_version"}
        self.db.audit(
            "recursive_self_improvement",
            "rollback",
            {"sleeve_id": sleeve_id, "version": version},
        )
        return {"ok": True, "sleeve_id": sleeve_id, "version": version}

    def improve(self, mode: str = "thrifty", sleeve_id: str | None = None) -> dict[str, Any]:
        improver = RecursiveSelfImprovement()
        budget = Budget.from_settings(self.settings, mode)
        targets = improver.sleeves_for_mode(mode, sleeve_id)
        steps: list[dict[str, Any]] = []
        for sid in targets:
            if budget.stop_reason():
                break
            spec = self.get_harness(sid)
            before = sleeve_holdout(self.db, sid)
            knob, proposed = improver.propose_change(spec, mode=mode)
            parent = spec.version
            proposed.version = parent + 1
            proposed.sleeve_id = sid
            proposed.last_paper_count = paper_count(self.db, sid)
            proposed.last_holdout = before
            self.db.add_harness_snapshot(
                sid, proposed.version, proposed.to_dict(), f"improve:{knob}", parent
            )
            self.research(sleeve_ids=(sid,), place_fills=False, harness=proposed)
            after = sleeve_holdout(self.db, sid)
            delta = after - before
            advisory = self.decision.decide(
                DecisionRequest(
                    state={
                        "sleeve_id": sid,
                        "knob": knob,
                        "holdout_before": before,
                        "holdout_after": after,
                        "holdout_delta": delta,
                    },
                    questions={
                        "keep_harness": Question(
                            type="noul",
                            instructions="Keep this research-harness version given this sleeve's holdout only.",
                        )
                    },
                )
            )
            noul = float(advisory.answers["keep_harness"].noul)  # type: ignore[union-attr]
            self.db.log_decision(
                advisory.backend,
                {"stage": "keep_harness", "sleeve_id": sid, "version": proposed.version},
                advisory.answers["keep_harness"].model_dump(),
            )
            hard_worse = after < before - 1e-12
            kept = (not hard_worse) and noul >= 0.35
            if not kept:
                self.db.rollback_harness(sid, parent)
            budget.charge(tokens=48)
            steps.append(
                {
                    "sleeve_id": sid,
                    "knob": knob,
                    "from_version": parent,
                    "to_version": proposed.version,
                    "holdout_before": before,
                    "holdout_after": after,
                    "keep_noul": noul,
                    "kept": kept,
                }
            )
            if mode != "global":
                break
        result = {"mode": mode, "budget": budget.snapshot(), "steps": steps}
        self.db.audit("recursive_self_improvement", "step", result)
        return result

    def self_improve_public(self, stage_id: str | None = None) -> dict[str, Any]:
        row = self.db.get_self_improve_stage(stage_id) if stage_id else self.db.last_self_improve_stage()
        lessons = self.db.list_self_improve_lessons(8)
        return {"stage": row, "lessons": lessons, "goal": GOAL}

    def propose_self_improve(self, mode: str = "thrifty", sleeve_id: str | None = None) -> dict[str, Any]:
        busy = self.db.last_self_improve_stage("running")
        if busy:
            return {"ok": False, "reason": "busy", "stage": busy}
        chosen = mode if mode in {"thrifty", "chunked", "global"} else "thrifty"
        sleeves = sleeves_for_mode(chosen, sleeve_id)
        accounts = []
        for market in self.markets.all():
            dump = market.account().model_dump()
            sleeve = SLEEVE_BY_MARKET.get(market.market_id)
            dump["sleeve_id"] = sleeve.id if sleeve else None
            accounts.append(dump)
        diagnosis = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=False))
        inventory = build_inventory(
            venues=self.venue_status(),
            accounts=accounts,
            kill=self._kill_public(),
            live_enabled=self.settings.live_enabled(),
            diagnosis=diagnosis,
        )
        resources = resource_quote(self.settings, chosen, sleeves)
        requested = list(DEFAULT_SCOPES)
        row = self.db.add_self_improve_stage(
            "sis_" + uuid.uuid4().hex[:12],
            mode=chosen,
            goal=GOAL,
            sleeves=list(sleeves),
            inventory=inventory,
            resources=resources,
            requested_scopes=requested,
        )
        self.db.audit("recursive_self_improvement", "propose", {"id": row["id"], "mode": chosen})
        return {
            "ok": True,
            "stage": row,
            "requested": requested_payload(requested),
            "absolute_denied": inventory.get("frozen") or [],
        }

    def grant_self_improve(self, stage_id: str, scopes: list[str] | None = None) -> dict[str, Any]:
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        if row.get("status") not in {"proposed", "granted"}:
            return {"ok": False, "reason": "not_proposable", "stage": row}
        wanted = scopes if scopes is not None else (row.get("requested_scopes") or DEFAULT_SCOPES)
        if isinstance(wanted, str):
            wanted = [part.strip() for part in wanted.replace(",", " ").split() if part.strip()]
        granted, denied = sanitize_scopes(wanted)
        live_on = self.settings.live_enabled()
        if "live_trade" in granted:
            denied = [*denied, "live_trade"]
            granted = [name for name in granted if name != "live_trade"]
        patched = self.db.patch_self_improve_stage(
            stage_id,
            {
                "status": "granted",
                "granted_scopes": granted,
                "denied_scopes": denied,
            },
        )
        self.db.audit(
            "recursive_self_improvement",
            "grant",
            {"id": stage_id, "granted": granted, "denied": denied, "live_enabled": live_on},
        )
        return {
            "ok": True,
            "stage": patched,
            "granted": requested_payload(granted),
            "denied": denied,
            "live_enabled": live_on,
            "live_opened_by_loop": False,
        }

    def _self_improve_publish(
        self,
        stage_id: str,
        *,
        steps: list[dict[str, Any]],
        research: list[dict[str, Any]],
        backtests: list[dict[str, Any]],
        harness: list[dict[str, Any]],
        trade: dict[str, Any],
        pnl: list[dict[str, Any]],
        gaps: list[str],
        live_before: bool,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        briefing = {
            "goal": GOAL,
            "expected_met": False,
            "steps": list(steps),
            "research": list(research),
            "backtests": list(backtests),
            "harness": list(harness),
            "trade": dict(trade),
            "pnl": list(pnl),
            "gaps": list(gaps),
            "live_enabled_before": live_before,
            "live_enabled_after": self.settings.live_enabled(),
            "live_opened_by_loop": False,
        }
        if extra:
            briefing.update(extra)
        briefing["expected_met"] = expected_met(briefing)
        self.db.patch_self_improve_stage(stage_id, {"briefing": briefing})
        return briefing

    def _self_improve_upsert(self, steps: list[dict[str, Any]], step: dict[str, Any]) -> None:
        for index, row in enumerate(steps):
            if row.get("id") == step.get("id"):
                steps[index] = step
                return
        steps.append(step)

    def _self_improve_research_view(self, research_rows: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        summaries: list[dict[str, Any]] = []
        paper: list[dict[str, Any]] = []
        fills: list[dict[str, Any]] = []
        for item in research_rows:
            detail = item.get("detail") or {}
            paper_rows = [row for row in (detail.get("paper") or []) if isinstance(row, dict)]
            rejected_rows = [row for row in (detail.get("rejected") or []) if isinstance(row, dict)]
            fill_rows = [row for row in (detail.get("fills") or []) if isinstance(row, dict)]
            paper.extend(paper_rows)
            fills.extend(fill_rows)
            summaries.append(
                {
                    "ok": item.get("ok"),
                    "paper": len(paper_rows),
                    "rejected": len(rejected_rows),
                    "fills": len(fill_rows),
                    "paper_ids": [row.get("factor_id") for row in paper_rows],
                    "rejected_ids": [row.get("factor_id") for row in rejected_rows],
                }
            )
        return summaries, paper, fills

    def _self_improve_pnl(self, sleeves: tuple[str, ...]) -> list[dict[str, Any]]:
        pnl: list[dict[str, Any]] = []
        wanted = set(sleeves)
        for sleeve in SLEEVES:
            if sleeve.id not in wanted:
                continue
            acct = self.markets.get(sleeve.market_id).account()
            pnl.append(
                {
                    "sleeve_id": sleeve.id,
                    "label": sleeve.label_zh,
                    "equity": acct.equity,
                    "cash": acct.cash,
                    "tape": getattr(self.markets.get(sleeve.market_id), "tape_source", "synthetic"),
                }
            )
        return pnl

    def _self_improve_backtest_one(self, asteroid_id: str) -> dict[str, Any] | None:
        result = self.backtest_asteroid(asteroid_id)
        if not result.get("ok"):
            return {
                "asteroid_id": asteroid_id,
                "ok": False,
                "reason": result.get("reason"),
                "passed": False,
            }
        metrics = (result.get("backtest") or {}).get("metrics") or {}
        universe = metrics.get("universe") or []
        best = None
        for row in universe:
            if not isinstance(row, dict):
                continue
            ret = row.get("total_return")
            if not isinstance(ret, (int, float)):
                continue
            if best is None or ret > float(best.get("total_return") or -1e9):
                best = row
        return {
            "asteroid_id": asteroid_id,
            "ok": True,
            "symbol": metrics.get("symbol"),
            "passed": (result.get("backtest") or {}).get("passed"),
            "total_return": metrics.get("total_return"),
            "buy_hold_return": metrics.get("buy_hold_return"),
            "tape": metrics.get("tape"),
            "closed_trades": metrics.get("closed_trades"),
            "bar_count": metrics.get("bar_count"),
            "first_ts": metrics.get("first_ts"),
            "last_ts": metrics.get("last_ts"),
            "timeframe": metrics.get("timeframe"),
            "sharpe": metrics.get("sharpe"),
            "max_drawdown": metrics.get("max_drawdown"),
            "mix": is_mix(asteroid_id),
            "universe_best": best,
            "universe_n": len(universe) if isinstance(universe, list) else 0,
        }

    def _self_improve_diagnose_kwargs(self, sleeves: tuple[str, ...], *, force_tape: bool) -> dict[str, Any]:
        sleeve_tapes: dict[str, str] = {}
        venues_by_market = {
            str(row.get("market_id") or ""): row for row in (self.venue_status() or [])
        }
        for sleeve in SLEEVES:
            row = venues_by_market.get(sleeve.market_id) or {}
            sleeve_tapes[sleeve.id] = str(
                row.get("tape")
                or getattr(self.markets.get(sleeve.market_id), "tape_source", "synthetic")
            )
        watch_rows: list[dict[str, Any]] = []
        try:
            if force_tape or self._watch_rows:
                board = self.tape_board(force=force_tape)
                watch_rows = [
                    item
                    for item in (board.get("watchlist") or [])
                    if item.get("sleeve_id") in sleeves
                ]
        except Exception:  # noqa: BLE001
            watch_rows = []
        wanted = set(sleeves)
        paper: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for row in self.db.fetchall("SELECT factor_id, sleeve_id, state, reason FROM promotions"):
            if row.get("sleeve_id") not in wanted:
                continue
            if row.get("state") == "paper":
                paper.append(row)
            elif row.get("state") == "rejected":
                rejected.append(row)
        mixes = [
            row
            for row in self.db.list_asteroids()
            if is_mix(str(row.get("id") or "")) and row.get("sleeve_id") in wanted
        ]
        lessons = list(self.db.list_self_improve_lessons(40))
        for row in self.db.list_self_improve_stages(8):
            if row.get("status") != "done":
                continue
            closed = ((row.get("briefing") or {}).get("bottleneck") or {}).get("id")
            if closed:
                lessons.insert(0, {"lesson": f"LESSON:did:{closed}"})
        return {
            "sleeves": sleeves,
            "sleeve_tapes": sleeve_tapes,
            "kill": bool(self._kill_public().get("tripped")),
            "live_enabled": self.settings.live_enabled(),
            "lessons": lessons,
            "pulse_memories": self.db.list_pulse_memories(12),
            "custom_watches": self.db.list_tape_watch(),
            "paper_factors": paper,
            "rejected_factors": rejected,
            "mixes": mixes,
            "harness_notes": {sid: self.get_harness(sid).notes for sid in sleeves},
            "watch_rows": watch_rows,
            "sentiment_ready": bool((self.db.latest_sentiment() or {}).get("ok")),
        }

    def _self_improve_write_plan(
        self,
        sleeve_id: str,
        *,
        diagnosis: dict[str, Any],
        did: list[str],
        findings: list[str] | None = None,
    ) -> dict[str, Any]:
        spec = self.get_harness(sleeve_id)
        notes = format_plan_notes(diagnosis, did, findings)
        data = spec.to_dict()
        data["notes"] = notes
        data["version"] = spec.version + 1
        holdout = sleeve_holdout(self.db, sleeve_id)
        data["last_holdout"] = holdout
        self.db.add_harness_snapshot(
            sleeve_id, data["version"], data, "improve:plan_notes", spec.version
        )
        return {
            "sleeve_id": sleeve_id,
            "knob": "plan_notes",
            "from_version": spec.version,
            "to_version": data["version"],
            "holdout_before": holdout,
            "holdout_after": holdout,
            "kept": True,
        }

    def _self_improve_scan_insight(self, sleeve_ids: tuple[str, ...]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for sid in sleeve_ids:
            sleeve = SLEEVE_BY_ID.get(sid)
            if sleeve is None:
                continue
            rows = self.db.fetchall(
                """SELECT factor_id, symbol, metrics, passed FROM evaluations
                   WHERE sleeve_id = ? AND factor_id != 'noise_control'
                   ORDER BY id DESC LIMIT 80""",
                (sid,),
            )
            best: dict[str, Any] | None = None
            primary: dict[str, Any] | None = None
            for row in rows:
                metrics = _json_obj(row.get("metrics"))
                score = float(
                    metrics.get("test_sharpe")
                    or metrics.get("excess_sharpe")
                    or metrics.get("sharpe")
                    or 0.0
                )
                item = {
                    "sleeve_id": sid,
                    "factor_id": row.get("factor_id"),
                    "symbol": row.get("symbol"),
                    "score": score,
                    "passed": bool(row.get("passed")),
                }
                if row.get("symbol") == sleeve.symbol:
                    if primary is None or score > primary["score"]:
                        primary = item
                if best is None or score > best["score"]:
                    best = item
            if best and best.get("symbol") != sleeve.symbol:
                out.append(
                    {
                        **best,
                        "primary": sleeve.symbol,
                        "primary_score": (primary or {}).get("score"),
                    }
                )
        return out

    def _self_improve_fetch_sentiment(self) -> dict[str, Any]:
        if not getattr(self.settings, "pulsar_sentiment", True):
            stored = self.db.latest_sentiment()
            if stored and stored.get("ok"):
                return {
                    "id": "sentiment",
                    "label": "舆情",
                    "status": "done",
                    "n": len([row for row in (stored.get("items") or []) if row.get("ok")]),
                    "note": stored.get("note") or "沿用已拉到的公共舆情",
                }
            return {
                "id": "sentiment",
                "label": "舆情",
                "status": "skipped",
                "reason": "本轮未拉取公共舆情源",
            }
        board = self.sentiment_board()
        ok_items = [row for row in (board.get("items") or []) if row.get("ok")]
        if ok_items:
            return {
                "id": "sentiment",
                "label": "舆情",
                "status": "done",
                "n": len(ok_items),
                "tapes": [str(row.get("source") or row.get("id")) for row in ok_items],
                "note": board.get("note") or compact_notes(board),
            }
        errors = [str(row.get("error") or row.get("id")) for row in (board.get("items") or []) if not row.get("ok")]
        return {
            "id": "sentiment",
            "label": "舆情",
            "status": "skipped",
            "reason": "公共源都没拉到，不编造。" + ((" " + "；".join(errors[:3])) if errors else ""),
        }

    def run_self_improve(self, stage_id: str) -> dict[str, Any]:
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        status = str(row.get("status") or "")
        if status == "proposed":
            return {"ok": False, "reason": "not_granted", "stage": row}
        if status == "running":
            return {"ok": False, "reason": "busy", "stage": row}
        if status != "granted":
            return {"ok": False, "reason": "already_finished", "stage": row}
        granted = set(row.get("granted_scopes") or [])
        if not granted:
            return {"ok": False, "reason": "empty_grant", "stage": row}
        sleeves = tuple(row.get("sleeves") or []) or (SLEEVES[0].id,)
        mode = str(row.get("mode") or "thrifty")
        steps: list[dict[str, Any]] = []
        research_rows: list[Any] = []
        research_view: list[dict[str, Any]] = []
        backtests: list[dict[str, Any]] = []
        harness_steps: list[dict[str, Any]] = []
        paper_rows: list[dict[str, Any]] = []
        did: list[str] = []
        findings: list[str] = []
        fills_before = len(self.db.fetchall("SELECT id FROM orders"))
        live_before = self.settings.live_enabled()
        force_tape = "watchlist" in granted or "remote_tape" in granted
        diagnosis = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=force_tape))
        focus = tuple(diagnosis.get("focus_sleeves") or sleeves) or sleeves
        gaps = merge_gaps((row.get("inventory") or {}).get("gaps"), diagnosis.get("gaps"))
        selection: dict[str, Any] = {
            "ranked": diagnosis.get("ranked_symbols") or [],
            "universe_best": None,
            "scan": [],
        }
        trade = {"fills_delta": 0, "live_used": False, "paper": "paper_trade" in granted}
        killed = bool((diagnosis.get("bottleneck") or {}).get("id") == "kill") or bool(
            self._kill_public().get("tripped")
        )

        def evolve_extra(memory_written: bool = False) -> dict[str, Any]:
            return {
                "diagnosis": diagnosis,
                "bottleneck": diagnosis.get("bottleneck"),
                "did": list(did),
                "next_agent": diagnosis.get("next_agent") or [],
                "next_human": diagnosis.get("next_human") or [],
                "memory_written": memory_written,
                "focus_sleeves": list(focus),
                "selection": selection,
            }

        def publish(extra: dict[str, Any] | None = None) -> dict[str, Any]:
            trade["fills_delta"] = len(self.db.fetchall("SELECT id FROM orders")) - fills_before
            payload = evolve_extra()
            if extra:
                payload.update(extra)
            return self._self_improve_publish(
                stage_id,
                steps=steps,
                research=research_view,
                backtests=backtests,
                harness=harness_steps,
                trade=trade,
                pnl=self._self_improve_pnl(sleeves),
                gaps=gaps,
                live_before=live_before,
                extra=payload,
            )

        def upsert(step: dict[str, Any], extra: dict[str, Any] | None = None) -> None:
            self._self_improve_upsert(steps, step)
            publish(extra)

        self.db.patch_self_improve_stage(stage_id, {"status": "running", "started": utcnow()})
        try:
            bottleneck = diagnosis.get("bottleneck") or {}
            upsert(
                {
                    "id": "diagnose",
                    "label": "诊断",
                    "status": "done",
                    "note": bottleneck.get("why") or bottleneck.get("label") or bottleneck.get("id"),
                    "bottleneck": bottleneck.get("id"),
                    "n": diagnosis.get("read_lessons") or 0,
                }
            )
            did.append("诊断工作台/数据/选股/记忆缺口")
            if "harness_edit" in granted and "research" in granted:
                for sid in focus:
                    self._self_improve_write_plan(sid, diagnosis=diagnosis, did=did, findings=findings)
                did.append("开工前把瓶颈写入说明书")
            upsert({"id": "pick", "label": "选股", "status": "running"})
            if "watchlist" in granted or "remote_tape" in granted:
                scoped = [
                    item
                    for item in (self.tape_board(force=True).get("watchlist") or [])
                    if item.get("sleeve_id") in focus
                ]
            else:
                scoped = []
            preferred = parse_focus(self.db.list_self_improve_lessons(8))
            symbols = rank_watch_symbols(scoped, focus, preferred) or watch_symbols_for(focus)
            if scoped:
                tapes = sorted({str(item.get("tape") or "synthetic") for item in scoped})
            else:
                sleeve_tapes = self._self_improve_diagnose_kwargs(focus, force_tape=False)["sleeve_tapes"]
                tapes = sorted({str(sleeve_tapes.get(sid) or "synthetic") for sid in focus}) or ["synthetic"]
            selection["ranked"] = symbols
            upsert(
                {
                    "id": "pick",
                    "label": "选股",
                    "status": "done",
                    "symbols": symbols,
                    "sleeves": list(focus),
                    "note": "按涨跌幅与上一阶段焦点排序，不编造新标的",
                }
            )
            did.append("按盘面给关注列表排序")
            upsert(
                {
                    "id": "clean",
                    "label": "清洗盘口",
                    "status": "done",
                    "tapes": tapes,
                    "n": len(scoped) or len(symbols),
                }
            )
            factor_ids: list[str] = []
            for sid in focus:
                for spec in self.get_harness(sid).universe():
                    if spec.id == "noise_control" or spec.id in factor_ids:
                        continue
                    factor_ids.append(spec.id)
            upsert(
                {
                    "id": "indicators",
                    "label": "技术与交易指标",
                    "status": "done",
                    "family": "RSI",
                    "factors": factor_ids,
                    "note": "对照 RSI(14)。不扩未实现的指标族。",
                }
            )
            sent = self._self_improve_fetch_sentiment()
            upsert(sent)
            if sent.get("status") == "done":
                did.append("接入公共舆情源")
                findings.append(str(sent.get("note") or "公共舆情已写入工作台"))
            place_fills = "paper_trade" in granted and not killed
            if "research" in granted:
                upsert({"id": "research", "label": "研究循环", "status": "running"})
                for sid in focus:
                    research_rows.extend(
                        self.research(
                            sleeve_ids=(sid,),
                            place_fills=place_fills,
                        )
                    )
                research_view, paper_rows, _fills = self._self_improve_research_view(research_rows)
                paper_ids = [row.get("factor_id") for row in paper_rows]
                scan = self._self_improve_scan_insight(focus)
                selection["scan"] = scan
                for item in scan:
                    findings.append(
                        f"{item.get('sleeve_id')} 扫描 {item.get('symbol')} {item.get('factor_id')} "
                        f"优于主标的 {item.get('primary')}"
                    )
                    diagnosis.setdefault("next_agent", [])
                    hint = f"下一阶段把 {item.get('symbol')} 当作 {item.get('sleeve_id')} 的选股焦点"
                    if hint not in diagnosis["next_agent"]:
                        diagnosis["next_agent"].insert(0, hint)
                upsert(
                    {
                        "id": "research",
                        "label": "研究循环",
                        "status": "done",
                        "n": len(research_rows),
                        "paper": [row.get("factor_id") for row in paper_rows],
                        "rejected": research_view[0].get("rejected_ids") if research_view else [],
                        "note": f"过门 {len(paper_ids)} · 拒绝 {sum(item.get('rejected') or 0 for item in research_view)}",
                    }
                )
                did.append(f"研究 {','.join(focus)} 过门 {len(paper_ids)}")
            else:
                upsert({"id": "research", "label": "研究循环", "status": "skipped", "reason": "未准许研究"})
            composed: list[str] = []
            if "mix_planet" in granted:
                upsert({"id": "multifactor", "label": "多因子", "status": "running"})
                for sid in focus:
                    legs = paper_legs_for_mix(paper_rows, sid)
                    if len(legs) < 2:
                        continue
                    made = self.compose_asteroid(
                        sid,
                        legs,
                        name="阶段组合 · " + SLEEVE_BY_ID[sid].label_zh,
                        style="conservative",
                        hypothesis="本阶段过门的 RSI 族组合。仍对照 RSI(14)，不打开主网。",
                    )
                    mix_id = str(((made.get("asteroid") or {}).get("id")) or "")
                    if made.get("ok") and mix_id:
                        composed.append(mix_id)
                if composed:
                    upsert(
                        {
                            "id": "multifactor",
                            "label": "多因子",
                            "status": "done",
                            "n": len(composed),
                            "asteroid_ids": composed,
                            "note": "、".join(composed),
                        }
                    )
                    did.append("组合同资产线行星")
                else:
                    upsert(
                        {
                            "id": "multifactor",
                            "label": "多因子",
                            "status": "skipped",
                            "reason": "本阶段过门因子不足两只，不能组合同资产线行星",
                        }
                    )
            else:
                upsert({"id": "multifactor", "label": "多因子", "status": "skipped", "reason": "未准许多因子"})
            if "backtest" in granted:
                upsert({"id": "backtest", "label": "回测", "status": "running"})
                targets: list[str] = []
                for sid in focus:
                    aid = primary_asteroid(sid)
                    if aid not in targets:
                        targets.append(aid)
                for aid in composed:
                    if aid not in targets:
                        targets.append(aid)
                if mode != "thrifty":
                    for item in self.list_asteroids():
                        if item.get("mix") and item.get("sleeve_id") in focus:
                            mix_id = str(item.get("id") or "")
                            if mix_id and mix_id not in targets:
                                targets.append(mix_id)
                        if len(targets) >= 4:
                            break
                for aid in targets:
                    row_bt = self._self_improve_backtest_one(aid)
                    if row_bt:
                        backtests.append(row_bt)
                        best = row_bt.get("universe_best")
                        if isinstance(best, dict) and best.get("symbol"):
                            selection["universe_best"] = best
                            primary_sym = row_bt.get("symbol")
                            if best.get("symbol") != primary_sym:
                                findings.append(
                                    f"回测宇宙 {best.get('symbol')} 收益优于主标的 {primary_sym}"
                                )
                    upsert(
                        {
                            "id": "backtest",
                            "label": "回测",
                            "status": "running",
                            "n": len(backtests),
                            "asteroid_ids": [item.get("asteroid_id") for item in backtests],
                        }
                    )
                upsert(
                    {
                        "id": "backtest",
                        "label": "回测",
                        "status": "done",
                        "n": len(backtests),
                        "asteroid_ids": [item.get("asteroid_id") for item in backtests],
                        "passed": sum(1 for item in backtests if item.get("passed")),
                    }
                )
                did.append(f"回测 {len(backtests)} 颗")
            else:
                upsert({"id": "backtest", "label": "回测", "status": "skipped", "reason": "未准许回测"})
            fills_delta = len(self.db.fetchall("SELECT id FROM orders")) - fills_before
            upsert(
                {
                    "id": "trade",
                    "label": "成交",
                    "status": "done" if place_fills else "skipped",
                    "fills_delta": fills_delta,
                    "paper": place_fills,
                    "live_used": False,
                    "reason": None if place_fills else ("停机中" if killed else "未准许模拟实盘成交"),
                }
            )
            if place_fills:
                did.append(f"模拟成交 {fills_delta} 笔")
            this_bn = diagnosis.get("bottleneck") or {}
            this_id = str(this_bn.get("id") or "")
            lesson_rows: list[tuple[str, dict[str, Any]]] = []
            if this_id:
                lesson_rows.append((f"LESSON:did:{this_id}", {"findings": findings, "did": did}))
            if this_id == "glue_watch_to_research":
                lesson_rows.append(
                    (
                        "LESSON:research_ignores_watch 晋升仍只看资产线主标的；选股走扫描与回测宇宙。",
                        {"glue": "watch_to_research"},
                    )
                )
            if sent.get("status") == "done":
                lesson_rows.append(
                    (
                        "LESSON:did:sentiment_feed 公共舆情已进工作台，不是新的可晋升因子族。",
                        {"note": sent.get("note")},
                    )
                )
            if this_id == "plan_missing" or "harness_edit" in granted:
                lesson_rows.append(("LESSON:plan_written 说明书 notes 已更新，研究循环会读。", {"notes": True}))
            if research_view and (research_view[0].get("rejected_ids") or []):
                lesson_rows.append(
                    (
                        "LESSON:failures_logged 拒绝因子已进失败记忆。",
                        {"rejected": research_view[0].get("rejected_ids")},
                    )
                )
            for item in selection.get("scan") or []:
                sid = str(item.get("sleeve_id") or "")
                symbol = str(item.get("symbol") or "")
                primary = str(item.get("primary") or "")
                if sid and symbol and symbol != primary:
                    lesson_rows.append(
                        (
                            f"LESSON:focus:{sid}:{symbol} 扫描里优于主标的 {primary}",
                            item,
                        )
                    )
            best = selection.get("universe_best") or {}
            best_sym = str(best.get("symbol") or "")
            best_sleeve = str(best.get("sleeve_id") or (focus[0] if focus else ""))
            primary_sym = ""
            if best_sleeve and SLEEVE_BY_ID.get(best_sleeve):
                primary_sym = SLEEVE_BY_ID[best_sleeve].symbol
            if best_sym and best_sleeve and best_sym != primary_sym:
                lesson_rows.append(
                    (
                        f"LESSON:focus:{best_sleeve}:{best_sym} 回测宇宙收益优于主标的 {primary_sym}",
                        best,
                    )
                )
            if this_id == "paper_focus":
                for item in diagnosis.get("preferred_focus") or []:
                    sid = str(item.get("sleeve_id") or "")
                    symbol = str(item.get("symbol") or "")
                    if not sid or not symbol:
                        continue
                    sleeve = SLEEVE_BY_ID.get(sid)
                    if sleeve and symbol == sleeve.symbol:
                        continue
                    lesson_rows.append((f"LESSON:acted:focus:{sid}:{symbol}", item))
                    break
                if not any(text.startswith("LESSON:acted:focus:") for text, _ev in lesson_rows):
                    for item in selection.get("scan") or []:
                        sid = str(item.get("sleeve_id") or "")
                        symbol = str(item.get("symbol") or "")
                        if sid and symbol and symbol != str(item.get("primary") or ""):
                            lesson_rows.append((f"LESSON:acted:focus:{sid}:{symbol}", item))
                            break
            for text, evidence in lesson_rows:
                self.db.add_self_improve_lesson(stage_id, focus[0] if focus else None, text, evidence)
            next_diag = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=False))
            next_bn = dict(next_diag.get("bottleneck") or {})
            if next_bn.get("id") == this_id:
                human = "；".join(str(item) for item in (next_diag.get("next_human") or [])[:3])
                next_bn = {
                    "id": "human_gap",
                    "label": "等人补缺口",
                    "why": "这一阶段能补的已经补过，下一阶段不会重复同一诊断。" + (human or ""),
                    "action": human or "等人补舆情或接通 TWS。",
                }
            diagnosis["next_agent"] = [next_bn.get("action") or next_bn.get("why") or next_bn.get("id")]
            diagnosis["next_human"] = next_diag.get("next_human") or diagnosis.get("next_human") or []
            if "harness_edit" in granted:
                upsert({"id": "harness", "label": "说明书", "status": "running"})
                harness_steps = []
                for sid in focus:
                    harness_steps.append(
                        self._self_improve_write_plan(
                            sid, diagnosis=diagnosis, did=did, findings=findings
                        )
                    )
                upsert(
                    {
                        "id": "harness",
                        "label": "说明书",
                        "status": "done",
                        "n": len(harness_steps),
                        "kept": len(harness_steps),
                        "note": "已写入经营计划，没有拧 memory_topk",
                    }
                )
                did.append("说明书写入经营计划")
            else:
                upsert({"id": "harness", "label": "说明书", "status": "skipped", "reason": "未准许改说明书"})
            memory_bits: list[str] = ["阶段教训"]
            plan = format_plan_notes(diagnosis, did, findings)
            self.remember("递归自我改进", plan[:2000])
            memory_bits.insert(0, "脉冲记忆")
            if research_view and (research_view[0].get("rejected_ids") or []):
                memory_bits.append("失败记忆")
            upsert(
                {
                    "id": "remember",
                    "label": "记忆",
                    "status": "done",
                    "note": "、".join(memory_bits),
                    "n": len(lesson_rows),
                }
            )
            did.append("写入脉冲记忆与阶段教训")
            briefing = publish(
                {
                    "memory_written": True,
                    "next_bottleneck": next_bn,
                    "next_agent": [next_bn.get("action") or next_bn.get("why") or next_bn.get("id")],
                    "next_human": diagnosis.get("next_human") or [],
                }
            )
            finished = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "done", "briefing": briefing, "finished": utcnow()},
            )
            self.db.audit("recursive_self_improvement", "run", {"id": stage_id, "expected_met": briefing["expected_met"]})
            return {"ok": True, "stage": finished, "briefing": briefing, "live_opened_by_loop": False}
        except Exception as exc:  # noqa: BLE001
            failed = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "failed", "briefing": {"error": str(exc)[:240], "steps": steps}, "finished": utcnow()},
            )
            return {"ok": False, "reason": str(exc)[:240], "stage": failed}

    def grant_and_run_self_improve(self, stage_id: str, scopes: list[str] | None = None) -> dict[str, Any]:
        granted = self.grant_self_improve(stage_id, scopes)
        if not granted.get("ok"):
            return granted
        return self.run_self_improve(stage_id)


def _slim_asteroid(payload: dict[str, Any]) -> dict[str, Any]:
    if not payload.get("ok"):
        return payload
    ast = payload.get("asteroid") or {}
    ledger = payload.get("ledger") or {}
    fills = ledger.get("fills") or []
    return {
        "ok": True,
        "id": ast.get("id"),
        "name": ast.get("name"),
        "hypothesis": ast.get("hypothesis"),
        "state": ast.get("state"),
        "sleeve_id": ast.get("sleeve_id"),
        "pinned": ast.get("pinned"),
        "factor_ids": ast.get("factor_ids"),
        "style": ast.get("style"),
        "stop_loss_pct": ast.get("stop_loss_pct"),
        "take_profit_pct": ast.get("take_profit_pct"),
        "mix": ast.get("mix"),
        "mining": payload.get("mining"),
        "promotion": payload.get("promotion"),
        "ledger": {
            "quantity": ledger.get("quantity"),
            "avg_price": ledger.get("avg_price"),
            "realized_pnl": ledger.get("realized_pnl"),
            "unrealized_pnl": ledger.get("unrealized_pnl"),
            "fees": ledger.get("fees"),
            "net_pnl": ledger.get("net_pnl"),
            "mark": ledger.get("mark"),
            "tapes": ledger.get("tapes") or [],
            "tape_synthetic": bool(ledger.get("tape_synthetic")),
            "fills": fills[-12:],
        },
        "replays": payload.get("replays"),
        "last_backtest": _slim_backtest({"ok": True, "backtest": payload.get("last_backtest")}).get("backtest")
        if payload.get("last_backtest")
        else None,
    }


def _slim_backtest(payload: dict[str, Any]) -> dict[str, Any]:
    if not payload.get("ok"):
        return payload
    row = payload.get("backtest") or {}
    metrics = row.get("metrics") or {}
    return {
        "ok": True,
        "placed_fills": False,
        "backtest": {
            "id": row.get("id"),
            "asteroid_id": row.get("asteroid_id"),
            "sleeve_id": row.get("sleeve_id"),
            "factor_ids": row.get("factor_ids"),
            "style": row.get("style"),
            "passed": row.get("passed"),
            "reasons": row.get("reasons") or [],
            "created": row.get("created"),
            "symbol": metrics.get("symbol"),
            "sleeve_id": row.get("sleeve_id") or metrics.get("sleeve_id"),
            "timeframe": metrics.get("timeframe"),
            "tape": metrics.get("tape"),
            "first_ts": metrics.get("first_ts"),
            "last_ts": metrics.get("last_ts"),
            "calendar_days": metrics.get("calendar_days"),
            "sharpe": metrics.get("sharpe"),
            "baseline_sharpe": metrics.get("baseline_sharpe"),
            "buy_hold_return": metrics.get("buy_hold_return"),
            "total_return": metrics.get("total_return"),
            "total_return_gross": metrics.get("total_return_gross"),
            "cost_drag": metrics.get("cost_drag"),
            "sharpe_gross": metrics.get("sharpe_gross"),
            "wf_kind": metrics.get("wf_kind"),
            "wf_label": metrics.get("wf_label"),
            "holdout_kind": metrics.get("holdout_kind"),
            "holdout_label": metrics.get("holdout_label"),
            "holdout_window": metrics.get("holdout_window"),
            "execution": metrics.get("execution"),
            "purge_bars": metrics.get("purge_bars"),
            "embargo_bars": metrics.get("embargo_bars"),
            "excess_sharpe": metrics.get("excess_sharpe"),
            "trades": metrics.get("trades"),
            "closed_trades": metrics.get("closed_trades"),
            "win_rate": metrics.get("win_rate"),
            "max_drawdown": metrics.get("max_drawdown"),
            "bar_count": metrics.get("bar_count"),
            "window_id": metrics.get("window_id"),
            "window_label": metrics.get("window_label"),
            "start": metrics.get("start"),
            "end": metrics.get("end"),
            "actual_start": metrics.get("actual_start"),
            "actual_end": metrics.get("actual_end"),
            "window_truncated": metrics.get("window_truncated"),
            "stop_loss_pct": metrics.get("stop_loss_pct"),
            "take_profit_pct": metrics.get("take_profit_pct"),
            "factor_legs": [
                {
                    "factor_id": leg.get("factor_id"),
                    "name": leg.get("name"),
                    "formula": leg.get("formula"),
                    "rule": leg.get("rule"),
                    "sharpe": leg.get("sharpe"),
                    "total_return": leg.get("total_return"),
                    "style": leg.get("style"),
                    "window_id": leg.get("window_id"),
                    "window_label": leg.get("window_label"),
                    "start": leg.get("start"),
                    "end": leg.get("end"),
                    "stop_loss_pct": leg.get("stop_loss_pct"),
                    "take_profit_pct": leg.get("take_profit_pct"),
                }
                for leg in (metrics.get("factor_legs") or [])
                if isinstance(leg, dict)
            ],
        },
    }


def _quote_from_bars(
    symbol: str,
    bars: list[Any],
    tape: str,
    *,
    primary: bool,
    timeframe: str = "1h",
) -> dict[str, Any]:
    close = bars_to_arrays(bars)["close"]
    last = float(close[-1]) if len(close) else None
    daily = str(timeframe or "").startswith("1d")
    if daily and len(close) >= 2:
        ref = float(close[-2])
    elif len(close) >= 25:
        ref = float(close[-25])
    elif len(close):
        ref = float(close[0])
    else:
        ref = None
    change = ((last - ref) / ref) * 100.0 if last is not None and ref else None
    values = rsi_indicator(close, 14) if len(close) else []
    spark = downsample_equity(close, 24) if len(close) >= 2 else []
    return {
        "symbol": symbol,
        "last": last,
        "prev": ref,
        "change_pct": change,
        "rsi14": float(values[-1]) if len(values) else None,
        "sparkline": spark,
        "primary": primary,
        "tape": tape,
        "timeframe": timeframe,
        "change_basis": "prev_close" if daily else "approx_1d",
    }


def _clean_symbol(raw: str) -> str:
    name = "".join(ch for ch in str(raw or "").upper() if ch.isalnum())
    return name if 2 <= len(name) <= 16 else ""


def _harness_public(spec: HarnessSpec) -> dict[str, Any]:
    data = spec.to_dict()
    hold = spec.last_holdout
    hold_txt = f" holdout={hold:.3f}" if isinstance(hold, (int, float)) else ""
    data["reason"] = f"记忆 top-k={spec.memory_topk} 每轮假设={spec.max_hypotheses}{hold_txt}"
    return data


def _json_obj(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if not raw:
        return {}
    try:
        loaded = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _metrics_public(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        data = dict(raw)
    else:
        try:
            loaded = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            loaded = {}
        data = loaded if isinstance(loaded, dict) else {}
    data.pop("equity_curve", None)
    data.pop("baseline_equity_curve", None)
    return data


def _factor_display_params(spec_raw: Any) -> dict[str, Any]:
    spec: dict[str, Any]
    if isinstance(spec_raw, dict):
        spec = spec_raw
    else:
        try:
            loaded = json.loads(spec_raw) if spec_raw else {}
        except (TypeError, json.JSONDecodeError):
            loaded = {}
        spec = loaded if isinstance(loaded, dict) else {}
    return {
        "period": spec.get("period"),
        "oversold": spec.get("oversold"),
        "overbought": spec.get("overbought"),
        "lookback": spec.get("lookback"),
        "kind": spec.get("kind"),
    }


def _pulse_failure(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status == 404:
        return "这个地址没有对话接口。"
    if status in (401, 403):
        return "这把钥匙对话被拒绝。"
    if status:
        return f"对话接口返回 HTTP {status}。"
    return "模型没连上。"


def build_runtime(settings: Settings | None = None, db_path=None) -> Runtime:
    settings = settings or get_settings()
    settings.ensure_dirs()
    apply_llm_file(settings)
    db = Database(db_path or settings.pulsar_db_path)
    markets = MarketRegistry(settings)
    decision = get_decision_port(settings)
    kill = KillSwitch()
    risk = RiskOfficer(db, decision, kill, limits_from_settings(settings))
    machine = PromotionMachine(db, decision)
    return Runtime(
        settings=settings,
        db=db,
        markets=markets,
        decision=decision,
        compute=LocalCompute(),
        kill=kill,
        researcher=Researcher(decision, db),
        validator=Validator(machine),
        operator=Operator(db, markets, risk),
        risk=risk,
        chat=ChatRouter(decision),
    )
