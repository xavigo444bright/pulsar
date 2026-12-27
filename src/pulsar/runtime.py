from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlparse

import httpx

from pulsar.agents.assembly import (
    DEFAULT_LIMITS,
    LIMIT_LABEL_ZH,
    cap_failure,
    merge_limits,
    public_limits,
    reply_backtest_full,
    reply_confirm_miss,
    reply_confirm_ok,
    reply_confirm_partial,
    reply_grant_limit,
    reply_limits_overview,
    reply_need_confirm,
    reply_propose_limit,
    reply_reject_limit,
    suggest_raise,
    user_said_grant,
)
from pulsar.agents.browse import extract_url, read_image, verify_page
from pulsar.agents.coaching import (
    PINNED_CAP,
    extract_forgets,
    extract_lessons,
    is_kernel_slogan,
    normalize_kind,
    public_row as coaching_public,
    same_lesson,
)
from pulsar.agents.context_loop import compaction_notice, snapshot as context_snapshot
from pulsar.agents.chat import (
    ChatRouter,
    ROUTE_THOUGHT_ZH,
    format_archive,
    format_asteroids,
    format_asteroid_brief,
    format_backtest,
    format_board,
    format_catalog,
    format_dust,
    format_harness,
    format_improve,
    format_knowledge,
    format_self_improve_briefing,
    format_self_improve_propose,
    format_grokbot,
    format_memories,
    format_overview,
    format_rejections,
    format_research,
    format_research_tape,
    format_risk,
    format_season,
    format_quote_stream,
    format_second_sandbox,
    format_tape_extend,
)
from pulsar.agents.compaction import FoldTracker, make_llm_summarizer, sleeve_from_asteroid_id
from pulsar.agents.compress import fold_history, model_context_budget
from pulsar.agents.distill import distill_session as distill_chat_session, recall_cross_session
from pulsar.agents.external_tools import ExternalRegistry, reserved_tool_names
from pulsar.agents.plugins import public_plugin, run_plugin
from pulsar.agents.workers import WORKER_DENY, run_worker
from pulsar.agents.workspace import (
    WRITE_SCOPES,
    edit_workspace,
    grep_paths,
    read_path,
    run_shell,
    web_fetch,
    web_search,
    write_repo,
    write_workspace,
)
from pulsar.agents.operator import Operator
from pulsar.agents.pulse import LONG_TOOLS, PulseAgent, iter_tool_heartbeats
from pulsar.agents.thought_chain import drop_negated_retire
from pulsar.agents.researcher import Researcher
from pulsar.agents.risk_officer import RiskOfficer
from pulsar.agents.validator import Validator
from pulsar.asteroids import asteroid_id, seed_hypothesis, seed_name
from pulsar.research.dust import (
    asteroid_candidates,
    blocks_permit,
    board_packs,
    build_incumbents,
    dust_lists,
    dust_row,
    dust_storage_id,
    filing_fields,
    is_computable,
    parse_sleeve,
    season_brief_line,
    season_row_note,
    spinning_brief,
    source_is_real,
    verdict_from_metrics,
)
from pulsar.research.gaps import data_gaps
from pulsar.research.hybrid_memory import HybridMemoryIndex, clamp_as_of, extract_goal_cutoff
from pulsar.runtime_runs import DurableRun, RunInterrupted, recover_zombie_runs
from pulsar.research.knowledge import knowledge_catalog, render_sleeve_card, sleeve_card
from pulsar.research.rsi.formula import factor_catalog, public_factor, spec_by_id
from pulsar.research.user_horses import (
    COMPUTABLE_KINDS,
    KIND_ZH,
    kind_family,
    kinds_public,
    merge_params,
    public_horse,
    slug_id,
    specs_from_rows,
)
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
from pulsar.db import Database, utcnow
from pulsar.decision.factory import get_decision_port
from pulsar.decision.rules import is_model_connection_query
from pulsar.backtest.engine import downsample_equity
from pulsar.backtest.planet import attach_packet, evaluate_planet, universe_row
from pulsar.backtest.window import public_window, resolve_window, window_choices
from pulsar.llm import (
    chat_ready,
    extract_http_error_detail,
    format_model_ref,
    parse_llm_usage,
    resolve_llm,
    sanitize_error_text,
)
from pulsar.llm_config import LABELS as LLM_LABELS
from pulsar.llm_config import apply_llm_file
from pulsar.llm_config import delete_llm_profile as delete_llm_profile_file
from pulsar.llm_config import list_models as list_llm_models
from pulsar.llm_config import llm_form as llm_form_view
from pulsar.llm_config import resolve_llm_ref, resolve_tier_endpoint
from pulsar.llm_config import save_llm as save_llm_file
from pulsar.llm_config import save_llm_routing as save_llm_routing_file
from pulsar.llm_config import switch_active_llm as switch_active_llm_file
from pulsar.markets.fx import fetch_usd_cny
from pulsar.markets.sentiment import compact_notes, fetch_sentiment
from pulsar.markets.registry import MarketRegistry
from pulsar.markets.research_snapshot import (
    ResearchSnapshotStore,
    SnapshotFrozenError,
    SnapshotMismatchError,
    assert_mining_tapes_match,
    assert_snapshot_match,
    freeze_mining_inputs,
    freeze_research_bars,
    load_research_bars,
    load_snapshot_bars,
    research_bar_limit,
    snapshot_feed_key,
)
from pulsar.markets.tape_extend_log import first_extend_previous
from pulsar.markets.tapes import is_research_tape, is_stored_tape, tape_label_zh
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.compute import LocalCompute, TaskRequest
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.ports.market import Order
from pulsar.promotion.machine import PromotionMachine
from pulsar.research.experiments import archive_failure
from pulsar.research.history_gate import allows_paper_fill, bar_day, classify_history, stamp_history
from pulsar.research.mining_eval import (
    collect_mining_tape_digests,
    estimate_factor_on_mining,
    load_local_equity_daily,
    mining_estimate_summary,
    persistable_research_metrics,
    research_mining_names,
    stamp_mining_fetch,
    universe_display,
    window_as_of,
)
from pulsar.research.universe.store import (
    known_members,
    listed_from_for_symbol,
    mining_universe_as_of as load_mining_universe,
)
from pulsar.research.failures import kin_of_failures
from pulsar.research.fills import (
    SLICE_PCT,
    affordable_lot_qty,
    flatten_us_equity_odd_lot,
    latest_raw_signal,
    lot_qty,
    net_qty_by_symbol,
    order_slices,
    plan_fill,
    tradable_sign,
)
from pulsar.dev.reflux import append_diary_note, reflux_session
from pulsar.research.archive import query_archive, reason_from_text
from pulsar.research.required_reading import (
    assert_prompt_read,
    load_required_reading,
)
from pulsar.research.honesty import audit_metrics, audit_season
from pulsar.recursive_self_improvement.drawdown import judge_drawdown
from pulsar.research.report import (
    ReportStore,
    drawdown_limit_for_sleeve,
    file_from_metrics,
    file_mining_walk_proposal,
    mining_walk_hypothesis,
)
from pulsar.research.harness import HarnessSpec
from pulsar.research.ledger import (
    attribute_orders,
    books_by_symbol,
    cash_from_orders,
    equity_from_books,
    mark_pnl,
    public_book,
    public_shares,
    replay_notes,
    symbol_reads,
)
from pulsar.research.rsi.indicators import rsi as rsi_indicator
from pulsar.research.picks import pick_symbols, screening_specs
from pulsar.research.rsi.miner import bind_user_horses, candidate_universe
from pulsar.research.season import champion_id_or_seed, match_note, schedule_horses, season_horses
from pulsar.research.second_sandbox import (
    dump_spec,
    load_spec,
    metrics_from_orders,
    parse_ts,
    research_freeze_cutoff,
    second_sample,
    walk_intents,
)
from pulsar.research.sources import source_gap_notes
from pulsar.markets.quote_stream import (
    QuoteStream,
    short_cache_last,
    subscription_targets,
    summarize_stream_state,
)
from pulsar.markets.sandbox import costs_for, quote_fill
from pulsar.db import utcnow
from pulsar.recursive_self_improvement import Budget, RecursiveSelfImprovement
from pulsar.recursive_self_improvement.schedule import (
    clamp_interval,
    due as schedule_due,
    sanitize_standing,
    schedule_public,
)
from pulsar.recursive_self_improvement.evolve import (
    advance_bottleneck,
    continuation_decision,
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
    SHORT_EQUITY_SLEEVE_ID,
    SLEEVE_BY_ID,
    SLEEVE_BY_MARKET,
    SLEEVES,
    infer_sleeve,
    quote_timeframe,
    resolve_sleeve,
    screen_for,
    selection_universe,
    sleeve_ids,
    symbol_fits_sleeve,
    watchlist_for,
)


class StageCancelled(Exception):
    """Human stopped a running Recursive Self-Improvement stage."""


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
    _screen_at: float = field(default=0.0, init=False, repr=False)
    _screen_rows: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _bars_by_key: dict[tuple[str, str], list[Any]] = field(default_factory=dict, init=False, repr=False)
    _sentiment_at: float = field(default=0.0, init=False, repr=False)
    _sentiment: dict[str, Any] = field(default_factory=dict, init=False, repr=False)
    _overnight_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _rsi_run_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _sandbox_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _rsi_clock_started: bool = field(default=False, init=False, repr=False)
    _tape_follow_at: float = field(default=0.0, init=False, repr=False)
    _chat_session_id: str | None = field(default=None, init=False, repr=False)
    _worker_depth: int = field(default=0, init=False, repr=False)
    _in_worker: bool = field(default=False, init=False, repr=False)
    _quote_stream: QuoteStream | None = field(default=None, init=False, repr=False)
    external_tools: ExternalRegistry = field(default_factory=ExternalRegistry, init=False, repr=False)
    _assembly_caps: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _assembly_round: str = field(default="session", init=False, repr=False)
    _assembly_new_by_sleeve: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _assembly_backtests: int = field(default=0, init=False, repr=False)
    _last_sandbox_skipped: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _chart_cache: dict[tuple[str, str, str], dict[str, Any]] = field(default_factory=dict, init=False, repr=False)
    memory_index: HybridMemoryIndex = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.memory_index = HybridMemoryIndex(self.db, settings=self.settings)
        self.bind_catalog()
        self.retire_kernel_coaching()
        self.restore_paper_books()
        recover_zombie_runs(self.db, current_pid=os.getpid())

    def assembly_caps(self) -> dict[str, int]:
        return merge_limits(self._assembly_caps)

    def begin_assembly_round(self, round_id: str | None = None) -> str:
        rid = " ".join(str(round_id or "").split()) or ("round_" + uuid.uuid4().hex[:10])
        self._assembly_round = rid
        self._assembly_new_by_sleeve = {}
        self._assembly_backtests = 0
        return rid

    def assembly_usage(self) -> dict[str, int]:
        pending_n = len(self.db.list_unconfirmed_asteroids())
        open_proposals = len(self.db.list_catalog_horses("proposed"))
        granted_peak = 0
        by_kind: dict[str, int] = {}
        for row in self.db.list_catalog_horses():
            status = str(row.get("status") or "")
            if status not in {"granted", "granted_pending"}:
                continue
            kind = str(row.get("kind") or "")
            by_kind[kind] = by_kind.get(kind, 0) + 1
            granted_peak = max(granted_peak, by_kind[kind])
        new_peak = max(self._assembly_new_by_sleeve.values(), default=0)
        return {
            "formulas_per_factor": granted_peak,
            "new_asteroids_per_sleeve_round": new_peak,
            "unconfirmed_pending_max": pending_n,
            "backtests_per_round": self._assembly_backtests,
            "formula_proposals_open": open_proposals,
        }

    def assembly_limits_status(self) -> dict[str, Any]:
        caps = self.assembly_caps()
        used = self.assembly_usage()
        limits = public_limits(
            caps,
            {
                "formulas_per_factor": int(used.get("formulas_per_factor") or 0),
                "new_asteroids_per_sleeve_round": int(used.get("new_asteroids_per_sleeve_round") or 0),
                "unconfirmed_pending_max": int(used.get("unconfirmed_pending_max") or 0),
                "backtests_per_round": int(used.get("backtests_per_round") or 0),
                "formula_proposals_open": int(used.get("formula_proposals_open") or 0),
            },
        )
        return {
            "ok": True,
            "limits": limits,
            "round_id": self._assembly_round,
            "reply": reply_limits_overview(caps),
        }

    def list_pending_asteroids(self) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        rows = []
        for row in self.db.list_unconfirmed_asteroids():
            rows.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "sleeve_id": row["sleeve_id"],
                    "created_round": row.get("assembly_round") or None,
                }
            )
        return {"ok": True, "pending": rows, "pending_n": len(rows)}

    def confirm_asteroids(self, asteroid_ids: list[Any] | None = None) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        wanted = [str(item).strip() for item in (asteroid_ids or []) if str(item).strip()]
        pending_rows = self.db.list_unconfirmed_asteroids()
        pending_by_id = {str(row["id"]): row for row in pending_rows}
        pending_by_name = {str(row["name"]).strip(): row for row in pending_rows}
        all_by_id = {str(row["id"]): row for row in self.db.list_asteroids()}
        all_by_name = {str(row["name"]).strip(): row for row in self.db.list_asteroids()}
        confirmed: list[dict[str, str]] = []
        still: list[dict[str, str]] = []
        seen: set[str] = set()
        if not wanted:
            return {
                "ok": False,
                "reason": "confirm_miss",
                "confirmed": [],
                "still_pending": [],
                "backtest_slots_left": max(0, self.assembly_caps()["backtests_per_round"] - self._assembly_backtests),
                "pending_n": len(pending_rows),
                "reply": reply_confirm_miss(),
            }
        for token in wanted:
            row = pending_by_id.get(token) or pending_by_name.get(token)
            if row is None:
                known = all_by_id.get(token) or all_by_name.get(token)
                if known and bool(known.get("confirmed")):
                    still.append(
                        {
                            "id": str(known["id"]),
                            "name": str(known["name"]),
                            "reason": "已确认过",
                        }
                    )
                elif known:
                    still.append(
                        {
                            "id": str(known["id"]),
                            "name": str(known["name"]),
                            "reason": "不在挂起名单",
                        }
                    )
                else:
                    still.append({"id": token, "name": token, "reason": "找不到"})
                continue
            aid = str(row["id"])
            if aid in seen:
                continue
            seen.add(aid)
            self.db.set_asteroid_confirmed(aid, True)
            confirmed.append({"id": aid, "name": str(row["name"])})
        pending_n = len(self.db.list_unconfirmed_asteroids())
        slots = max(0, self.assembly_caps()["backtests_per_round"] - self._assembly_backtests)
        confirmed_names = [item["name"] for item in confirmed]
        still_names = [f"{item['name']}（{item['reason']}）" for item in still]
        if confirmed and not still:
            reply = reply_confirm_ok(
                confirmed_names,
                backtest_slots_left=slots,
                pending_n=pending_n,
            )
            ok = True
        elif confirmed and still:
            reply = reply_confirm_partial(confirmed_names, still_names, pending_n=pending_n)
            ok = True
        else:
            reply = reply_confirm_miss()
            ok = False
        return {
            "ok": ok,
            "confirmed": confirmed,
            "still_pending": still,
            "backtest_slots_left": slots,
            "pending_n": pending_n,
            "reply": reply,
            "reason": None if ok else "confirm_miss",
        }

    def propose_assembly_limit(
        self,
        key: str,
        to_value: int | None = None,
        *,
        reason: str | None = None,
        limit_id: str | None = None,
    ) -> dict[str, Any]:
        kid = str(key or "").strip()
        if kid not in DEFAULT_LIMITS:
            return {"ok": False, "reason": "unknown_limit_key", "key": kid}
        try:
            target = int(to_value) if to_value is not None else suggest_raise(self.assembly_caps()[kid])
        except (TypeError, ValueError):
            return {"ok": False, "reason": "bad_to_value"}
        if target < 1:
            return {"ok": False, "reason": "bad_to_value"}
        old = self.assembly_caps()[kid]
        pid = " ".join(str(limit_id or "").split()) or ("lim_" + uuid.uuid4().hex[:12])
        why = " ".join(str(reason or "").split())[:240] or "需要更高上限"
        row = self.db.add_assembly_limit_proposal(pid, kid, old, target, why)
        label = LIMIT_LABEL_ZH.get(kid, kid)
        return {
            "ok": True,
            "proposal": row,
            "limit_id": pid,
            "key": kid,
            "from": old,
            "to": target,
            "reason": why,
            "need_grant": True,
            "reply": reply_propose_limit(label=label, old=old, new=target, reason=why),
        }

    def grant_assembly_limit(self, limit_id: str | None = None) -> dict[str, Any]:
        row = (
            self.db.get_assembly_limit_proposal(str(limit_id or ""))
            if limit_id
            else self.db.last_assembly_limit_proposal("proposed")
        )
        if row is None:
            return {"ok": False, "reason": "unknown_limit_proposal"}
        if str(row.get("status") or "") != "proposed":
            return {"ok": False, "reason": "not_proposed", "proposal": row}
        key = str(row["limit_key"])
        if key not in DEFAULT_LIMITS:
            return {"ok": False, "reason": "unknown_limit_key"}
        old = int(row["from_value"])
        new = int(row["to_value"])
        self._assembly_caps[key] = new
        patched = self.db.patch_assembly_limit_proposal(str(row["id"]), "granted")
        label = LIMIT_LABEL_ZH.get(key, key)
        self.db.audit(
            "pulse",
            "grant_assembly_limit",
            {"id": row["id"], "key": key, "from": old, "to": new},
        )
        return {
            "ok": True,
            "proposal": patched,
            "key": key,
            "from": old,
            "to": new,
            "limits": self.assembly_limits_status()["limits"],
            "reply": reply_grant_limit(label=label, old=old, new=new),
        }

    def reject_assembly_limit(self, limit_id: str | None = None) -> dict[str, Any]:
        row = (
            self.db.get_assembly_limit_proposal(str(limit_id or ""))
            if limit_id
            else self.db.last_assembly_limit_proposal("proposed")
        )
        if row is None:
            return {"ok": False, "reason": "unknown_limit_proposal"}
        if str(row.get("status") or "") != "proposed":
            return {"ok": False, "reason": "not_proposed", "proposal": row}
        old = int(row["from_value"])
        patched = self.db.patch_assembly_limit_proposal(str(row["id"]), "rejected")
        self.db.audit(
            "pulse",
            "reject_assembly_limit",
            {"id": row["id"], "key": row.get("limit_key"), "from": old, "to": row.get("to_value")},
        )
        return {
            "ok": True,
            "proposal": patched,
            "key": row.get("limit_key"),
            "from": old,
            "to": int(row["to_value"]),
            "reply": reply_reject_limit(old=old),
        }

    def _chat_sid(self, session_id: str | None = None) -> str | None:
        sid = " ".join(str(session_id or "").split())
        if sid:
            return sid
        current = getattr(self, "_chat_session_id", None)
        return str(current) if current else None

    def goal_public(
        self,
        session_id: str | None = None,
        *,
        goal: dict[str, Any] | None = None,
        cleared: bool = False,
    ) -> dict[str, Any] | None:
        """界面 / SSE 快照：id、status、title|goal、summary?。live 永不出现。"""

        sid = self._chat_sid(session_id)
        if not sid:
            return None
        if cleared:
            return {"id": sid, "status": "cleared", "title": "", "goal": ""}
        row = goal if isinstance(goal, dict) else self.db.get_chat_goal(sid)
        if not isinstance(row, dict):
            return None
        status = str(row.get("status") or "").strip()
        if status not in {"proposed", "running", "paused", "done"}:
            return None
        title = " ".join(str(row.get("text") or "").split())[:80]
        resources = row.get("resources") if isinstance(row.get("resources"), dict) else {}
        checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
        mode = None
        start = None
        freeze = None
        for box in (resources, checkpoint):
            if not isinstance(box, dict):
                continue
            if mode is None and box.get("replay_from") in {"freeze", "custom"}:
                mode = str(box.get("replay_from"))
            if start is None and box.get("start_ts"):
                start = str(box.get("start_ts"))
            if start is None and box.get("replay_from") and str(box.get("replay_from")) not in {
                "freeze",
                "custom",
            }:
                start = str(box.get("replay_from"))
            if freeze is None and (box.get("freeze_ts") or box.get("cutoff_ts")):
                freeze = str(box.get("freeze_ts") or box.get("cutoff_ts"))
        blind = bool(mode or start or self._goal_work_tool(row) == "replay_frozen_execution")
        # 仅蒙眼重放才查库里的冻结日、才对外挂 freeze_ts/cutoff_ts。
        if blind and freeze is None:
            freeze = self._earliest_freeze_cutoff()
        # 蒙眼重放：未选起点对外是 need_start；已选是 start_ready（库内仍是 proposed）。
        # freeze 可落到冻结点 → start_ready；custom 须有 start_ts，否则仍是 need_start。
        if status == "proposed" and blind:
            if start or mode == "freeze":
                status = "start_ready"
            else:
                status = "need_start"
        summary = ""
        if status == "need_start":
            summary = "先选重放起点，再准许"
        elif status == "start_ready":
            tip = _replay_from_tip(start or (freeze if mode == "freeze" else None))
            summary = f"自 {tip} 蒙眼重放到现在" if tip else "准许后才会接着跑"
        elif status == "proposed":
            summary = "准许后才会接着跑"
        elif status in {"running", "paused"}:
            box = checkpoint if isinstance(checkpoint, dict) else {}
            tool = str((box or {}).get("tool") or "").strip()
            progress = str(
                (box or {}).get("progress") or (box or {}).get("note") or ""
            ).strip()
            tip = _replay_from_tip(start)
            bits = [part for part in (tool, progress) if part]
            if blind:
                if tip and not any(tip in part for part in bits):
                    bits.append(f"自 {tip} 蒙眼重放到现在")
                elif not tip and not any("未记起点" in part for part in bits):
                    bits.append("未记起点")
            summary = " · ".join(bits)
        out: dict[str, Any] = {
            "id": sid,
            "status": status,
            "title": title,
            "goal": title,
        }
        if summary:
            out["summary"] = summary
        if row.get("updated"):
            out["updated_at"] = str(row.get("updated"))
        if blind:
            out["kind"] = "blind_replay"
        if mode:
            out["replay_from"] = mode
        elif start:
            out["replay_from"] = start
        if start:
            out["start_ts"] = start
        elif mode == "freeze" and freeze:
            out["start_ts"] = freeze
        if blind and freeze:
            out["freeze_ts"] = freeze
            out["cutoff_ts"] = freeze
        return out

    def apply_goal_action(
        self,
        action: str,
        session_id: str,
        *,
        live: bool = False,
        replay_from: datetime | str | None = None,
        start_ts: datetime | str | None = None,
    ) -> dict[str, Any]:
        """按钮入口：准许 / 继续 / 暂停 / 清除。live 必须为 false。"""

        act = str(action or "").strip().lower()
        if live:
            return {
                "ok": False,
                "reason": "live_forbidden",
                "live": False,
                "reply": "目标准许不能打开主网。",
            }
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session", "live": False}
        self._chat_session_id = sid
        if act == "grant":
            result = self.grant_goal(sid, replay_from=replay_from, start_ts=start_ts)
        elif act == "resume":
            result = self.resume_goal(sid)
        elif act == "pause":
            result = self.pause_goal(sid, reason="user_pause")
        elif act == "clear":
            result = self.clear_goal(sid)
        else:
            return {"ok": False, "reason": "unknown_goal_action", "live": False}
        snap = (
            self.goal_public(sid, cleared=True)
            if act == "clear" and result.get("ok")
            else self.goal_public(sid, goal=result.get("goal") if isinstance(result.get("goal"), dict) else None)
        )
        out = dict(result)
        out["live"] = False
        out["session_goal"] = snap
        # 给界面一条与 SSE 同形的 goal
        if snap is not None:
            out["goal"] = snap
        elif act == "clear" and result.get("ok"):
            out["goal"] = {"id": sid, "status": "cleared", "title": "", "goal": ""}
        # 准许 / 继续：前端拿 kickoff 进现有聊天流开跑；暂停 / 清除不开跑
        if act in {"grant", "resume"} and result.get("ok"):
            goal_row = result.get("goal") if isinstance(result.get("goal"), dict) else self.db.get_chat_goal(sid)
            out["start_work"] = True
            out["kickoff"] = self._goal_kickoff_message(goal_row)
        else:
            out["start_work"] = False
        return out

    def propose_goal(
        self,
        text: str,
        *,
        session_id: str | None = None,
        checklist: list[Any] | None = None,
        resources: dict[str, Any] | None = None,
        replay_from: datetime | str | None = None,
        start_ts: datetime | str | None = None,
    ) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session"}
        clean = " ".join(str(text or "").split())
        if not clean:
            return {"ok": False, "reason": "empty_goal"}
        items: list[Any] = []
        for item in checklist or []:
            if isinstance(item, dict):
                items.append(item)
            else:
                note = " ".join(str(item or "").split())
                if note:
                    items.append({"text": note, "done": False})
        box = dict(resources or {})
        draft = {"text": clean[:480], "checklist": items, "resources": box}
        if self._goal_work_tool(draft) == "replay_frozen_execution":
            box.setdefault("tool", "replay_frozen_execution")
        mode, raw = _split_replay_args(
            replay_from if replay_from is not None else box.get("replay_from"),
            start_ts if start_ts is not None else box.get("start_ts"),
        )
        # 未显式带起点时不偷写 freeze；只把认出的 tool 留下。
        if mode or (raw is not None and raw != ""):
            stamped = _stamp_replay_from(box, raw, mode=mode)
        else:
            stamped = {"ok": True, "resources": box}
        if stamped.get("ok") is False:
            return {
                "ok": False,
                "reason": stamped.get("reason") or "bad_replay_from",
                "reply": str(stamped.get("reply") or "重放起点无效。"),
            }
        goal = {
            "text": clean[:480],
            "status": "proposed",
            "checklist": items,
            "checkpoint": None,
            "resources": stamped["resources"],
            "updated": "",
        }
        stored = self.db.set_chat_goal(sid, goal)
        self.db.audit("pulse", "propose_goal", {"session_id": sid, "text": clean[:120]})
        tip = _replay_from_tip(_resource_start_ts(stamped["resources"]))
        if not tip and mode == "freeze":
            tip = _replay_from_tip(self._earliest_freeze_cutoff())
        blind = self._goal_work_tool(stored) == "replay_frozen_execution"
        if blind and not tip and mode != "freeze":
            reply = (
                f"已立项目标：{clean}。"
                "先选重放起点，再准许。"
                "这条准许只覆盖本会话长目标，不能开主网、不能改停机限额、不能替外环准许。"
            )
        else:
            reply = (
                f"已立项目标：{clean}。"
                + (f"重放起点 {tip}。" if tip else "")
                + "说「准许」后才开跑。"
                "这条准许只覆盖本会话长目标，不能开主网、不能改停机限额、不能替外环准许。"
            )
        return {
            "ok": True,
            "goal": stored,
            "need_grant": True,
            "reply": reply,
        }

    def grant_goal(
        self,
        session_id: str | None = None,
        *,
        replay_from: datetime | str | None = None,
        start_ts: datetime | str | None = None,
    ) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session"}
        goal = self.db.get_chat_goal(sid)
        if goal is None:
            return {"ok": False, "reason": "no_goal", "reply": "现在没有待准许的目标。"}
        if str(goal.get("status") or "") != "proposed":
            return {
                "ok": False,
                "reason": "not_proposed",
                "goal": goal,
                "reply": f"当前目标状态是 {goal.get('status')}，不是待准许。",
            }
        resources = dict(goal.get("resources") or {}) if isinstance(goal.get("resources"), dict) else {}
        blind = self._goal_work_tool(goal) == "replay_frozen_execution"
        mode, raw = _split_replay_args(
            replay_from if replay_from is not None else resources.get("replay_from"),
            start_ts if start_ts is not None else resources.get("start_ts"),
        )
        if blind:
            need_start_reply = "先在目标条选「冻结点」或自选日，再准许。"
            # 仅显式 freeze（请求或已落库）才落到冻结点；禁止口头「准许」默认 freeze。
            if mode == "freeze" and (raw is None or raw == ""):
                raw = self._earliest_freeze_cutoff()
            if mode not in {"freeze", "custom"} and not raw:
                return {
                    "ok": False,
                    "reason": "need_start",
                    "goal": goal,
                    "reply": need_start_reply,
                }
            if mode == "custom" and (raw is None or raw == ""):
                return {
                    "ok": False,
                    "reason": "need_start",
                    "goal": goal,
                    "reply": "先选自选日起，再准许。",
                }
            if mode is None and raw:
                mode = "custom"
            if mode not in {"freeze", "custom"}:
                return {
                    "ok": False,
                    "reason": "need_start",
                    "goal": goal,
                    "reply": need_start_reply,
                }
            stamped = _stamp_replay_from(resources, raw, mode=mode)
            if stamped.get("ok") is False:
                return {
                    "ok": False,
                    "reason": stamped.get("reason") or "bad_replay_from",
                    "goal": goal,
                    "reply": str(stamped.get("reply") or "重放起点无效。"),
                }
            resources = stamped["resources"]
            goal["resources"] = resources
        elif replay_from is not None or start_ts is not None:
            stamped = _stamp_replay_from(resources, raw, mode=mode)
            if stamped.get("ok") is False:
                return {
                    "ok": False,
                    "reason": stamped.get("reason") or "bad_replay_from",
                    "goal": goal,
                    "reply": str(stamped.get("reply") or "重放起点无效。"),
                }
            resources = stamped["resources"]
            goal["resources"] = resources
        goal["status"] = "running"
        goal["updated"] = ""
        stored = self.db.set_chat_goal(sid, goal)
        self.db.audit("pulse", "grant_goal", {"session_id": sid, "text": stored.get("text") if stored else ""})
        stored_resources = (
            (stored or {}).get("resources")
            if isinstance((stored or {}).get("resources"), dict)
            else {}
        )
        tip = _replay_from_tip(_resource_start_ts(stored_resources))
        return {
            "ok": True,
            "goal": stored,
            "start_work": True,
            "kickoff": self._goal_kickoff_message(stored),
            "reply": (
                f"已准许目标：{(stored or {}).get('text') or ''}。"
                + (f"自 {tip} 蒙眼重放。" if tip else "")
                + "开始跑这一段预算。不停机、不改限额、不开主网。"
            ),
        }

    def pause_goal(
        self,
        session_id: str | None = None,
        *,
        checkpoint: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session"}
        goal = self.db.get_chat_goal(sid)
        if goal is None:
            return {"ok": False, "reason": "no_goal", "reply": "现在没有目标可暂停。"}
        if str(goal.get("status") or "") not in {"running", "paused"}:
            return {
                "ok": False,
                "reason": "not_running",
                "goal": goal,
                "reply": "只有运行中的目标才能暂停。",
            }
        note = " ".join(str(reason or "").split())
        box = dict(checkpoint or {})
        if note and "note" not in box:
            box["note"] = note[:240]
        box = self._with_last_replay_checkpoint(box)
        if box:
            goal["checkpoint"] = box
        goal["status"] = "paused"
        goal["updated"] = ""
        stored = self.db.set_chat_goal(sid, goal)
        self.db.audit(
            "pulse",
            "pause_goal",
            {"session_id": sid, "reason": note[:80], "checkpoint": box or None},
        )
        return {
            "ok": True,
            "goal": stored,
            "reply": "目标已暂停，点继续或说继续",
        }

    def resume_goal(self, session_id: str | None = None) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session"}
        goal = self.db.get_chat_goal(sid)
        if goal is None:
            return {"ok": False, "reason": "no_goal", "reply": "现在没有可继续的目标。"}
        if str(goal.get("status") or "") != "paused":
            return {
                "ok": False,
                "reason": "not_paused",
                "goal": goal,
                "reply": "当前目标没有暂停，不用点继续。",
            }
        goal["status"] = "running"
        goal["updated"] = ""
        stored = self.db.set_chat_goal(sid, goal)
        checkpoint = (stored or {}).get("checkpoint") if stored else None
        self.db.audit("pulse", "resume_goal", {"session_id": sid})
        tip = ""
        if isinstance(checkpoint, dict) and checkpoint:
            tool = str(checkpoint.get("tool") or "").strip()
            progress = str(checkpoint.get("progress") or checkpoint.get("note") or "").strip()
            bits = [part for part in (tool, progress) if part]
            if bits:
                tip = "检查点：" + " · ".join(bits) + "。"
        return {
            "ok": True,
            "goal": stored,
            "checkpoint": checkpoint,
            "start_work": True,
            "kickoff": self._goal_kickoff_message(stored),
            "reply": (
                f"已继续目标：{(stored or {}).get('text') or ''}。"
                f"{tip}"
                "再跑下一段预算。不停机、不改限额、不开主网。"
            ),
        }

    def clear_goal(self, session_id: str | None = None) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session"}
        goal = self.db.get_chat_goal(sid)
        if goal is None:
            return {"ok": False, "reason": "no_goal", "reply": "现在没有目标可清除。"}
        self.db.clear_chat_goal(sid)
        self.db.audit("pulse", "clear_goal", {"session_id": sid, "text": goal.get("text")})
        return {"ok": True, "goal": None, "cleared": goal, "reply": "已清除目标，回到普通单句。"}

    def locked_as_of(
        self,
        session_id: str | None = None,
        goal: dict[str, Any] | None = None,
    ) -> str | None:
        """解析当前会话目标锁定的研究截止时间（防前视硬锁）；无活跃锁定时返回 None。"""
        row = goal if isinstance(goal, dict) else None
        if row is None:
            sid = self._chat_sid(session_id)
            if sid:
                row = self.db.get_chat_goal(sid)
        if not isinstance(row, dict):
            return None
        cutoff = extract_goal_cutoff(row)
        if cutoff is not None:
            return cutoff
        status = str(row.get("status") or "").strip().lower()
        if status in {"done", "cleared"}:
            return None
        resources = row.get("resources") if isinstance(row.get("resources"), dict) else {}
        if self._goal_work_tool(row) == "replay_frozen_execution" and resources.get("replay_from") == "freeze":
            return clamp_as_of(self._earliest_freeze_cutoff())
        return None

    def goal_status(self, session_id: str | None = None) -> dict[str, Any]:
        sid = self._chat_sid(session_id)
        if not sid:
            return {"ok": False, "reason": "no_session", "goal": None}
        goal = self.db.get_chat_goal(sid)
        if goal is None:
            return {"ok": True, "goal": None, "reply": "这一会话现在没有目标。"}
        status = str(goal.get("status") or "")
        label = {
            "proposed": "待准许",
            "running": "运行中",
            "paused": "已暂停",
            "done": "已完成",
        }.get(status, status)
        reply = f"当前目标（{label}）：{goal.get('text') or ''}。"
        if status == "proposed":
            reply += "说「准许」后才开跑。"
        elif status == "paused":
            reply += "点继续或说继续。"
        return {"ok": True, "goal": goal, "reply": reply}

    @staticmethod
    def _goal_kickoff_message(goal: dict[str, Any] | None) -> str:
        """准许 / 继续后塞进现有聊天流的开跑句。"""

        text = " ".join(str((goal or {}).get("text") or "").split())
        resources = (goal or {}).get("resources") if isinstance((goal or {}).get("resources"), dict) else {}
        tip = _replay_from_tip(_resource_start_ts(resources))
        if text and tip:
            return f"开始跑目标：{text}（自 {tip} 起）"
        if text:
            return f"开始跑目标：{text}"
        if tip:
            return f"开始跑目标（自 {tip} 起）"
        return "开始跑目标"

    def _earliest_freeze_cutoff(self) -> str | None:
        earliest: datetime | None = None
        text = None
        for freeze in self.db.list_sandbox_freezes():
            raw = freeze.get("cutoff_ts")
            ts = parse_ts(raw)
            if ts is None:
                continue
            if earliest is None or ts < earliest:
                earliest = ts
                text = str(raw)
        return text

    @staticmethod
    def _goal_work_tool(goal: dict[str, Any] | None) -> str | None:
        """从检查点 / 资源 / 目标文案认出这一段该调的重工具。"""

        if not isinstance(goal, dict):
            return None
        skip = {
            "grant_goal",
            "resume_goal",
            "propose_goal",
            "pause_goal",
            "clear_goal",
            "goal_status",
        }
        for box in (goal.get("checkpoint"), goal.get("resources")):
            if not isinstance(box, dict):
                continue
            name = str(box.get("tool") or "").strip()
            if name and name not in skip:
                return name
        bits = [str(goal.get("text") or "")]
        for item in goal.get("checklist") or []:
            if isinstance(item, dict):
                bits.append(str(item.get("text") or ""))
            else:
                bits.append(str(item or ""))
        blob = " ".join(bits)
        if any(
            word in blob
            for word in ("从冻结时点", "重放分钟", "重放", "重跑", "replay_frozen")
        ):
            return "replay_frozen_execution"
        if any(word in blob for word in ("赛马", "开赛", "优胜劣汰", "族内赛季")):
            return "run_family_season"
        if any(word in blob for word in ("第二沙箱", "对照推进", "买卖实测", "paper_trade")):
            return "paper_trade"
        return None

    def _reject_if_goal_blocks(self, name: str) -> dict[str, Any] | None:
        """重工具须目标 running；无目标时短问答照旧，重放必须先立项准许。"""

        sid = self._chat_sid()
        goal = self.db.get_chat_goal(sid) if sid else None
        status = str((goal or {}).get("status") or "")
        always_gate = name == "replay_frozen_execution"
        idle_blocks_long = bool(goal) and status != "running" and name in LONG_TOOLS
        if not always_gate and not idle_blocks_long:
            return None
        if status == "running":
            return None
        if status == "paused":
            tip = "目标已暂停，点继续或说继续"
        elif status == "proposed":
            tip = "目标还没准许。说「准许」后才开跑。"
        else:
            tip = "长重放须先立项并准许。说要从冻结时点重跑，再准许。"
        return {
            "ok": False,
            "reason": "goal_not_running",
            "tool": name,
            "goal": goal,
            "reply": tip,
        }

    def _freeze_last_replay_snapshot(self) -> list[dict[str, str]]:
        """可读的冻住条目重放指针，给目标检查点用。"""

        rows: list[dict[str, str]] = []
        for freeze in self.db.list_sandbox_freezes():
            ts = freeze.get("last_replay_ts")
            if not ts:
                continue
            aid = str(freeze.get("asteroid_id") or "").strip()
            sleeve = str(freeze.get("sleeve_id") or "").strip()
            item = {"last_replay": str(ts)}
            if aid:
                item["asteroid_id"] = aid
            if sleeve:
                item["sleeve_id"] = sleeve
            rows.append(item)
        return rows

    def _with_last_replay_checkpoint(self, checkpoint: dict[str, Any]) -> dict[str, Any]:
        """暂停时把 sandbox_freezes.last_replay_ts 与会话重放起点写进检查点。"""

        box = dict(checkpoint or {})
        if "last_replay" not in box:
            snap = self._freeze_last_replay_snapshot()
            if snap:
                box["last_replay"] = snap
                tip = _last_replay_progress_tip(snap)
                progress = str(box.get("progress") or box.get("note") or "").strip()
                if tip and tip not in progress:
                    progress = f"{progress} · {tip}".strip(" ·") if progress else tip
                    box["progress"] = progress
                    if box.get("note"):
                        box["note"] = progress
        if "start_ts" not in box and "replay_from" not in box:
            raw = self._goal_replay_from()
            if raw:
                box["start_ts"] = raw
            sid = self._chat_sid()
            goal = self.db.get_chat_goal(sid) if sid else None
            resources = goal.get("resources") if isinstance(goal, dict) and isinstance(goal.get("resources"), dict) else {}
            mode = (resources or {}).get("replay_from")
            if mode in {"freeze", "custom"}:
                box["replay_from"] = mode
        return box

    def _pause_running_goal_on_stall(
        self,
        session_id: str,
        exc: BaseException,
        *,
        tool: str | None = None,
    ) -> dict[str, Any] | None:
        kind = str(exc).strip()
        if kind not in {"tool_loop_exceeded", "empty_model_reply", "repeated_idle"}:
            return None
        goal = self.db.get_chat_goal(session_id)
        if goal is None or str(goal.get("status") or "") != "running":
            return None
        progress = {
            "tool_loop_exceeded": "轮次或时间用尽",
            "empty_model_reply": "空转",
            "repeated_idle": "重复空转",
        }.get(kind, kind)
        checkpoint = {
            "tool": str(tool or "").strip() or None,
            "progress": progress,
            "note": progress,
        }
        return self.pause_goal(session_id, checkpoint=checkpoint, reason=kind)

    def _asteroid_confirmed(self, asteroid_id: str) -> bool:
        row = self.db.get_asteroid(asteroid_id)
        if row is None:
            return False
        return bool(row.get("confirmed"))

    def _gate_unconfirmed(self, asteroid_id: str) -> dict[str, Any] | None:
        if self._asteroid_confirmed(asteroid_id):
            return None
        pending = self.list_pending_asteroids()["pending"]
        names = [str(item.get("name") or item.get("id")) for item in pending]
        if asteroid_id:
            row = self.db.get_asteroid(asteroid_id)
            if row and str(row.get("name") or "") not in names:
                names = [str(row.get("name") or asteroid_id)] + names
        return {
            "ok": False,
            "reason": "asteroid_unconfirmed",
            "asteroid_id": asteroid_id,
            "pending": pending,
            "pending_n": len(pending),
            "reply": reply_need_confirm(names or [asteroid_id]),
        }

    def _count_granted_formulas(self, kind: str) -> int:
        kid = str(kind or "").strip()
        n = 0
        for row in self.db.list_catalog_horses():
            if str(row.get("kind") or "") != kid:
                continue
            if str(row.get("status") or "") in {"granted", "granted_pending"}:
                n += 1
        return n

    def _count_open_formula_proposals(self) -> int:
        return len(self.db.list_catalog_horses("proposed"))

    def overview(self, session_id: str | None = None) -> dict[str, Any]:
        self.bind_catalog()
        rsi_readouts = self._rsi_readouts()
        for market in self.markets.all():
            sleeve = SLEEVE_BY_MARKET.get(market.market_id)
            book = self.markets.book_for(market.market_id)
            for pos in list(market.positions()):
                if sleeve is None:
                    continue
                mark = self._symbol_mark(sleeve.id, pos.symbol)
                if mark is not None:
                    book.mark(pos.symbol, mark)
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
            "SELECT sleeve_id, title, reason, kind, family, params, why, created FROM memories ORDER BY id DESC LIMIT 20"
        )
        audit = self.db.fetchall(
            "SELECT ts, actor, action, payload FROM audit_log ORDER BY id DESC LIMIT 30"
        )
        risk_events = self.db.fetchall(
            "SELECT ts, book, kind, detail FROM risk_events ORDER BY id DESC LIMIT 20"
        )
        orders = self.db.fetchall(
            """SELECT id, market_id, symbol, side, quantity, price, fee, mode, factor_id, sleeve_id, ts,
                      tape, asteroid_id, sandbox, delay_bars, slippage_bps, spread_bps, impact_bps,
                      commission_bps, mid_price, signal_ts, venue_touched
               FROM orders ORDER BY ts DESC LIMIT 40"""
        )
        for row in orders:
            if not row.get("sleeve_id"):
                sleeve = SLEEVE_BY_MARKET.get(row.get("market_id"))
                row["sleeve_id"] = sleeve.id if sleeve else None
        harness = [_harness_public(self.get_harness(sleeve.id)) for sleeve in SLEEVES]
        harness_snapshots = self.harness_status()
        asteroids = self.list_asteroids(include_hidden=True)
        hidden = [row for row in asteroids if row.get("hidden")]
        hidden_n = len(hidden)
        visible = [row for row in asteroids if not row.get("hidden")]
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
            "coaching": [coaching_public(row) for row in self.db.list_coaching(limit=40)],
            "capabilities": self.capability_status(),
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
            "asteroids": visible,
            "asteroids_hidden": hidden,
            "asteroids_hidden_n": hidden_n,
            "asteroids_hidden_note": (
                f"{hidden_n} 颗已经收起：没赢过现在最好的，或和已经失败的太像。" if hidden_n else ""
            ),
            "factor_catalog": factor_catalog(),
            "harness": harness,
            "harness_snapshots": harness_snapshots,
            "orders": orders,
            "fills": orders,
            "sandbox": self.sandbox_public(),
            "self_improve": self.self_improve_public(),
            "quote_stream": self.quote_stream_status(),
            "champions": {
                row["sleeve_id"]: {
                    "factor_id": row["factor_id"],
                    "holdout": row.get("holdout"),
                    "updated": row.get("updated"),
                }
                for row in self.db.list_champions()
            },
            "context": self._context_meter(session_id),
            "catalog_horses": [public_horse(row) for row in self.db.list_catalog_horses()],
            **self._dust_overview_fields(asteroids=visible),
            "assembly_limits": self.assembly_limits_status().get("limits"),
            "session_goal": self.goal_public(session_id),
        }

    def _rsi_readouts(self) -> list[dict[str, Any]]:
        """Relative Strength Index(14) only — never the Recursive Self-Improvement loop.

        Screen display only. Not a research-archive readout; bad tapes must not
        ride this path into backtest, second sandbox, or mining.
        """
        readouts: list[dict[str, Any]] = []
        for sleeve in SLEEVES:
            market = self.markets.get(sleeve.market_id)
            try:
                bars = market.candles(sleeve.symbol, timeframe=quote_timeframe(sleeve.id), limit=80)
            except Exception:  # noqa: BLE001
                bars = []
            close = bars_to_arrays(bars)["close"]
            values = rsi_indicator(close, 14) if len(close) else []
            last = float(values[-1]) if len(values) else None
            tape = getattr(market, "_last_tape", None) or getattr(market, "tape_source", "synthetic")
            readouts.append(
                {
                    "sleeve_id": sleeve.id,
                    "market_id": sleeve.market_id,
                    "symbol": sleeve.symbol,
                    "period": 14,
                    "last": last,
                    "oversold": 30,
                    "overbought": 70,
                    "display_only": True,
                    "source": "market_candles",
                    "tape": tape,
                    "research_archive": False,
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

    def _tape_snapshot(self) -> list[dict[str, Any]]:
        """Already-known venue labels. Propose does not ping TWS or treat last-screen quotes as K-lines."""
        markets = self.markets.all()
        if self._venues_rows and len(self._venues_rows) == len(markets):
            return [self._overlay_venue(row, market) for row, market in zip(self._venues_rows, markets)]
        rows: list[dict[str, Any]] = []
        for market in markets:
            rows.append(
                {
                    "market_id": getattr(market, "market_id", ""),
                    "venue": getattr(market, "venue", ""),
                    "mode": getattr(market, "mode", ""),
                    "tape": getattr(market, "tape_source", "synthetic"),
                    "has_keys": False,
                    "broker_ok": bool(getattr(market, "_broker_ok", False)),
                }
            )
        return rows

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

    def _display_watchlist(
        self,
        sleeve_id: str,
        extras: dict[str, list[str]] | None = None,
    ) -> tuple[str, ...]:
        extra_map = extras if extras is not None else self._tape_extras()
        base = watchlist_for(sleeve_id, extra_map.get(sleeve_id, []))
        prefs = self.db.list_tape_watch_prefs(sleeve_id)
        if not prefs:
            return base
        hidden = {str(p["symbol"]).upper() for p in prefs if p.get("hidden")}
        order_map = {
            str(p["symbol"]).upper(): int(p.get("sort_order") or 0)
            for p in prefs
            if not p.get("hidden")
        }
        visible = [(idx, sym) for idx, sym in enumerate(base) if sym not in hidden]
        visible.sort(
            key=lambda pair: (0, order_map[pair[1]]) if pair[1] in order_map else (1, pair[0])
        )
        return tuple(sym for _, sym in visible)

    def _cached_watch_tapes(self) -> dict[tuple[str, str], str]:
        tapes: dict[tuple[str, str], str] = {}
        for group in self._watch_rows:
            sid = str(group.get("sleeve_id") or "")
            for item in group.get("symbols") or []:
                sym = str(item.get("symbol") or "").upper()
                tape = str(item.get("tape") or "")
                if sid and sym and tape:
                    tapes[(sid, sym)] = tape
        return tapes

    def watchlists(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if not force and self._watch_rows and now - self._watch_at < 45:
            return self._watch_rows
        extras = self._tape_extras()
        rows, bars_by_key = self._quote_groups(
            {sleeve.id: self._display_watchlist(sleeve.id, extras) for sleeve in SLEEVES},
            allow_synthetic=False,
        )
        self._bars_by_key.update(bars_by_key)
        self._watch_at = now
        self._watch_rows = rows
        return rows

    def screen_quotes(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if not force and self._screen_rows and now - self._screen_at < 45:
            return self._screen_rows
        extras = self._tape_extras()
        rows, bars_by_key = self._quote_groups(
            {sleeve.id: screen_for(sleeve.id, extras.get(sleeve.id, [])) for sleeve in SLEEVES},
            allow_synthetic=True,
        )
        self._bars_by_key.update(bars_by_key)
        self._screen_at = time.time()
        self._screen_rows = rows
        return rows

    def _tape_extras(self) -> dict[str, list[str]]:
        extra_by_sleeve: dict[str, list[str]] = {}
        for row in self.db.list_tape_watch():
            sid = str(row["sleeve_id"])
            symbol = str(row["symbol"])
            if not symbol_fits_sleeve(sid, symbol):
                continue
            extra_by_sleeve.setdefault(sid, []).append(symbol)
        return extra_by_sleeve

    def _quote_groups(
        self,
        names_by_sleeve: dict[str, tuple[str, ...] | list[str]],
        *,
        allow_synthetic: bool = False,
    ) -> tuple[list[dict[str, Any]], dict[tuple[str, str], list[Any]]]:
        rows: list[dict[str, Any]] = []
        bars_by_key: dict[tuple[str, str], list[Any]] = {}
        for sleeve in SLEEVES:
            market = self.markets.get(sleeve.market_id)
            symbols = []
            tf = quote_timeframe(sleeve.id)
            quote_n = 60 if tf.startswith("1d") else 40
            seeds = set(watchlist_for(sleeve.id))
            for symbol in names_by_sleeve.get(sleeve.id, ()):
                bars, tape = _candles_for_quotes(
                    market, symbol, timeframe=tf, limit=quote_n, allow_synthetic=allow_synthetic
                )
                if bars and (allow_synthetic or is_research_tape(tape)):
                    quote = _quote_from_bars(
                        symbol, bars, tape, primary=symbol == sleeve.symbol, timeframe=tf
                    )
                    quote["stale"] = is_stored_tape(tape)
                    bars_by_key[(sleeve.id, symbol)] = bars
                elif not allow_synthetic:
                    quote = _unavailable_quote(
                        symbol, primary=symbol == sleeve.symbol, timeframe=tf
                    )
                else:
                    continue
                quote["custom"] = symbol not in seeds
                quote["display_only"] = True
                quote["source"] = "market_candles"
                quote["research_archive"] = False
                symbols.append(quote)
            rows.append(
                {
                    "sleeve_id": sleeve.id,
                    "market_id": sleeve.market_id,
                    "label_zh": sleeve.label_zh,
                    "symbols": symbols,
                }
            )
        return rows, bars_by_key

    def tape_board(self, *, force: bool = False) -> dict[str, Any]:
        watches = self.watchlists(force=force)
        flat: list[dict[str, Any]] = []
        for group in watches:
            for item in group.get("symbols") or []:
                row = {
                    **item,
                    "sleeve_id": group.get("sleeve_id"),
                    "market_id": group.get("market_id"),
                    "label_zh": group.get("label_zh"),
                }
                flat.append(row)
        return {
            "watchlist": flat,
            "sentiment": self.sentiment_board(),
        }

    def tape_suggest(
        self,
        q: str = "",
        *,
        limit: int = 8,
        include_remote: bool = True,
        crypto_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
        equity_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
    ) -> dict[str, Any]:
        """关注搜索只读联想。本机优先，联网可补；不回价量，不开主网，不订实时。"""

        from pulsar.markets.tape_suggest import suggest as build_suggest

        local_limit = max(1, min(int(limit or 8), 16))
        remote_limit = local_limit
        # 与 _stream_watchlists 同口径：只取代码名单，不进 _quote_groups / 读价。
        extras = self._tape_extras()
        watched: list[tuple[str, str]] = []
        for sleeve in SLEEVES:
            for sym in self._display_watchlist(sleeve.id, extras):
                name = str(sym or "").strip().upper()
                if name:
                    watched.append((sleeve.id, name))
        packed = build_suggest(
            q,
            watched=watched,
            data_dir=self.settings.pulsar_data_dir,
            local_limit=local_limit,
            remote_limit=remote_limit,
            include_remote=include_remote,
            crypto_fn=crypto_fn,
            equity_fn=equity_fn,
        )
        packed["live_enabled"] = bool(self.settings.live_enabled())
        return packed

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
        place_fills: bool = False,
        harness: HarnessSpec | None = None,
        asteroid_id: str | None = None,
        factor_ids: tuple[str, ...] | None = None,
        snapshot_ids: dict[str, str] | None = None,
        snapshot_conclusion_id: str | None = None,
        promote: bool = True,
        scan_watchlist: bool = True,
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
            blocked = self._gate_unconfirmed(asteroid_id)
            if blocked is not None:
                return [
                    {
                        "kind": "research",
                        "where": "local",
                        "ok": False,
                        "detail": blocked,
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
            focus_ids = list(factor_ids) if factor_ids else None
            reading = load_required_reading(self.db, target_ids, by_sleeve, focus_ids)
            memories_by_sleeve = reading.memories_by_sleeve
            feed = snapshot_ids if snapshot_ids is not None else {}
            records = self.validator.run_gauntlet(
                self.markets,
                live_enabled=self.settings.live_enabled(),
                sleeve_ids=sleeve_ids,
                harness_by_sleeve=by_sleeve,
                memories_by_sleeve=memories_by_sleeve,
                run_id=run_id,
                factor_ids=factor_ids,
                snapshot_ids=feed,
                snapshot_conclusion_id=snapshot_conclusion_id or f"run_{run_id}",
                required_reading=reading,
                promote=promote,
                scan_watchlist=scan_watchlist,
            )
            journals = self._write_mining_journals(records, memories_by_sleeve)
            fills = self._signal_fills(records) if place_fills else []
            knowledge = "\n\n".join(
                render_sleeve_card(sleeve_card(self.db, sid)) for sid in target_ids
            )
            sentiment_notes = compact_notes(self.db.latest_sentiment() or {})
            if len(target_ids) == 1:
                sid = target_ids[0]
                prompt = self.researcher.prompt_block(
                    by_sleeve[sid],
                    reading.for_sleeve(sid),
                    reading.lessons_for_researcher(),
                    sentiment_notes,
                    knowledge,
                    require_layers=True,
                )
            else:
                bundled: list[dict[str, Any]] = []
                for sid in target_ids:
                    bundled.extend(reading.for_sleeve(sid))
                prefix = "本轮各资产线知识卡片都要读。\n\n" if knowledge else ""
                prompt = prefix + self.researcher.prompt_block(
                    None,
                    bundled,
                    reading.lessons_for_researcher(),
                    sentiment_notes,
                    knowledge,
                    require_layers=True,
                )
            assert_prompt_read(prompt)
            tape = {
                sid: getattr(self.markets.get(SLEEVE_BY_ID[sid].market_id), "tape_source", "synthetic")
                for sid in target_ids
                if sid in SLEEVE_BY_ID
            }
            sentiment_ready = bool((self.db.latest_sentiment() or {}).get("ok"))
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
                "data_gaps": data_gaps(tape, sentiment_ready=sentiment_ready),
                "run_id": run_id,
                "snapshot_ids": dict(feed),
                "asteroid_id": asteroid_id,
                "factor_ids": list(factor_ids) if factor_ids else None,
                "mining": [
                    {"asteroid_id": row["asteroid_id"], "next_action": row["next_action"]}
                    for row in journals
                ],
            }
            if promote:
                self._sync_asteroids(records, journals)
            mining_estimates: list[dict[str, Any]] = []
            for rec in records:
                if getattr(rec.factor, "kind", "") == "noise" or rec.report is None:
                    continue
                packed = (rec.report.metrics or {}).get("mining_estimate")
                digest = mining_estimate_summary(packed) if isinstance(packed, dict) else None
                if digest:
                    mining_estimates.append(digest)
            if mining_estimates:
                summary["mining_estimate"] = mining_estimates[0]
                summary["mining_estimates"] = mining_estimates
            filed = self._file_research_reports(records)
            summary["reports"] = [_public_result_report(row) for row in filed]
            self.db.add_research_run(run_id, {k: v for k, v in summary.items() if k != "prompt"})
            return summary

        result = self.compute.submit(TaskRequest(kind="research", payload={}), _run)
        self.db.audit("researcher", "cycle", result.detail)
        return [result.model_dump()]

    def run_family_season(
        self,
        sleeve_ids: tuple[str, ...] | None = None,
        place_fills: bool = False,
        max_matches: int | None = None,
    ) -> list[dict[str, Any]]:
        """Code-owned horse race. RSI(14) defends until beaten. No invented kinds."""
        self.bind_catalog()
        self.ensure_seed_asteroids()
        targets = sleeve_ids or tuple(sleeve.id for sleeve in SLEEVES)
        killed = bool(self._kill_public().get("tripped"))
        fills_ok = bool(place_fills) and not killed
        cap = int(max_matches) if max_matches is not None else None
        matches: list[dict[str, Any]] = []
        research_rows: list[dict[str, Any]] = []
        paper: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        fills: list[dict[str, Any]] = []
        champions: dict[str, str] = {}
        season_id = uuid.uuid4().hex[:12]
        snapshot_ids: dict[str, str] = {}
        conclusion_id = f"season_{season_id}"
        for sid in targets:
            if sid not in SLEEVE_BY_ID:
                continue
            incumbent = champion_id_or_seed(self.db.champion_factor(sid))
            if self.db.champion_factor(sid) is None:
                self.db.set_champion(sid, incumbent, season_id=season_id)
            horses = schedule_horses(season_horses(), incumbent)
            if cap is not None:
                horses = horses[: max(1, cap)]
            for spec in horses:
                prior = incumbent
                mems = self.db.recent_memories(sid, 40)
                kin = kin_of_failures(spec, mems, champion_id=incumbent)
                if kin is not None:
                    archive_failure(
                        self.db,
                        spec,
                        sid,
                        "kin_of_failed_horse",
                        market_state="unknown",
                        conditions={
                            "sleeve_id": sid,
                            "symbol": SLEEVE_BY_ID[sid].symbol,
                            "note": "这一段行情上的失败记录，不是把参数写死。",
                        },
                        data_dir=self.settings.pulsar_data_dir,
                    )
                    self.db.set_promotion(spec.id, sid, "rejected", "kin_of_failed_horse")
                    self.db.set_asteroid_pinned(asteroid_id(spec.id, sid), False)
                    rejected.append({"factor_id": spec.id, "sleeve_id": sid, "reason": "kin_of_failed_horse"})
                    matches.append(
                        {
                            "sleeve_id": sid,
                            "challenger": spec.id,
                            "name": spec.name,
                            "source": spec.source,
                            "incumbent": prior,
                            "state": "rejected",
                            "reason": "kin_of_failed_horse",
                            "belt_changed": False,
                            "note": f"{spec.name} 和已经失败的太像，不再试。",
                        }
                    )
                    continue
                rows = self.research(
                    sleeve_ids=(sid,),
                    factor_ids=(spec.id,),
                    place_fills=fills_ok and spec.kind != "noise",
                    snapshot_ids=snapshot_ids,
                    snapshot_conclusion_id=conclusion_id,
                )
                research_rows.extend(rows)
                detail = (rows[0].get("detail") if rows else None) or {}
                rec_state = "rejected"
                rec_reason = ""
                if any(
                    row.get("factor_id") == spec.id and row.get("sleeve_id") == sid
                    for row in (detail.get("paper") or [])
                ):
                    rec_state = "paper"
                    rec_reason = "passed_sleeve_gates"
                elif any(
                    row.get("factor_id") == spec.id and row.get("sleeve_id") == sid
                    for row in (detail.get("candidate") or [])
                ):
                    rec_state = "candidate"
                    rec_reason = "champion_reference" if spec.id == prior else "candidate"
                elif any(
                    row.get("factor_id") == spec.id and row.get("sleeve_id") == sid
                    for row in (detail.get("rejected") or [])
                ):
                    rec_state = "rejected"
                    rec_reason = "gates_failed"
                belt_changed = False
                if rec_state == "paper" and spec.kind != "noise" and spec.id != prior:
                    holdout = self._latest_holdout(spec.id, sid)
                    self.db.set_champion(sid, spec.id, holdout=holdout, season_id=season_id)
                    incumbent = spec.id
                    belt_changed = True
                paper.extend(row for row in (detail.get("paper") or []) if isinstance(row, dict))
                rejected.extend(row for row in (detail.get("rejected") or []) if isinstance(row, dict))
                fills.extend(row for row in (detail.get("fills") or []) if isinstance(row, dict))
                matches.append(
                    {
                        "sleeve_id": sid,
                        "challenger": spec.id,
                        "name": spec.name,
                        "source": spec.source,
                        "incumbent": prior,
                        "state": rec_state,
                        "reason": rec_reason,
                        "belt_changed": belt_changed,
                        "note": match_note(spec, prior, rec_state, belt_changed),
                    }
                )
            champions[sid] = champion_id_or_seed(self.db.champion_factor(sid))
        tape = {
            sid: getattr(self.markets.get(SLEEVE_BY_ID[sid].market_id), "tape_source", "synthetic")
            for sid in targets
            if sid in SLEEVE_BY_ID
        }
        sentiment_ready = bool((self.db.latest_sentiment() or {}).get("ok"))
        summary = {
            "season_id": season_id,
            "snapshot_ids": dict(snapshot_ids),
            "champions": champions,
            "matches": matches,
            "paper": paper,
            "rejected": rejected,
            "fills": fills,
            "source_gaps": source_gap_notes(),
            "data_gaps": data_gaps(tape, sentiment_ready=sentiment_ready),
            "count": len(matches),
        }
        honesty = audit_season(summary)
        summary["honesty"] = honesty
        brief = self._stamp_season_notes(matches)
        summary["brief"] = brief
        self.db.audit(
            "season",
            "run",
            {"season_id": season_id, "champions": champions, "n": len(matches), "brief": brief},
        )
        return [
            {
                "ok": True,
                "kind": "season",
                "where": "local",
                "detail": summary,
                "research": research_rows,
                "honesty": honesty,
            }
        ]

    def _stamp_season_notes(self, matches: list[dict[str, Any]]) -> dict[str, Any]:
        incumbents = {item["sleeve"]: item for item in build_incumbents(self.db)}
        brief: dict[str, Any] = {}
        for match in matches:
            sid = str(match.get("sleeve_id") or "")
            sleeve = SLEEVE_BY_ID.get(sid)
            if sleeve is None:
                continue
            label = str((incumbents.get(sid) or {}).get("label") or "现任冠军")
            ahead = str(match.get("name") or label) if match.get("belt_changed") else label
            fid = str(match.get("challenger") or "")
            if fid and self.db.get_catalog_horse(fid):
                self._save_dossier(fid, {"season_note": season_row_note(sleeve.label_zh, ahead, label)})
            brief = {
                "sleeve": sid,
                "incumbent_label": label,
                "line": season_brief_line(sleeve.label_zh, label, ahead),
            }
        return brief

    def _latest_holdout(self, factor_id: str, sleeve_id: str) -> float | None:
        row = self.db.fetchone(
            """SELECT metrics FROM evaluations
               WHERE factor_id = ? AND sleeve_id = ?
               ORDER BY id DESC LIMIT 1""",
            (factor_id, sleeve_id),
        )
        if row is None:
            return None
        metrics = row.get("metrics")
        if isinstance(metrics, str):
            try:
                metrics = json.loads(metrics)
            except json.JSONDecodeError:
                return None
        if not isinstance(metrics, dict):
            return None
        value = metrics.get("test_sharpe")
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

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
            if spec.kind == "noise" or str(spec.id).startswith("usr_"):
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
            if current.get("retired") or str(current.get("state") or "") == "retired":
                continue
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
            _retain_dust_evidence(merged, current)
            row = existing.get(aid)
            name, hypothesis = _label_for_existing_dust(spec, promo["sleeve_id"], row, current)
            self.db.upsert_asteroid(
                aid,
                name,
                promo["sleeve_id"],
                spec.id,
                hypothesis,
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
            if previous.get("retired") or str(previous.get("state") or "") == "retired":
                continue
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
            _retain_dust_evidence(merged, previous)
            name, hypothesis = _label_for_existing_dust(spec, rec.sleeve_id, existing, previous)
            self.db.upsert_asteroid(
                aid,
                name,
                rec.sleeve_id,
                spec.id,
                hypothesis,
                merged,
            )

    def list_asteroids(self, *, include_hidden: bool = False) -> list[dict[str, Any]]:
        self.ensure_seed_asteroids()
        self._hydrate_asteroid_evidence()
        specs = {spec.id: spec for spec in candidate_universe()}
        board = self._promotion_board()
        frozen_ids = {str(item.get("asteroid_id") or "") for item in self.db.list_sandbox_freezes()}
        rows: list[dict[str, Any]] = []
        for row in self.db.list_asteroids():
            evidence = _json_obj(row.get("evidence"))
            spec = specs.get(row["factor_id"])
            mining = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else {}
            legs = parse_legs(row)
            mix = is_mix(row["id"])
            derived = mix_board_state(legs, row["sleeve_id"], board) if mix else (evidence.get("state") or "hypothesis")
            state = _state_from_evidence(evidence, str(derived))
            pinned = bool(row.get("pinned"))
            hidden = str(state) in {"rejected", "retired"} and not pinned
            if hidden and not include_hidden:
                continue
            rows.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "default_name": seed_name(spec, row["sleeve_id"]) if spec else row["name"],
                    "sleeve_id": row["sleeve_id"],
                    "factor_id": row["factor_id"],
                    "hypothesis": row["hypothesis"],
                    "state": state,
                    "hidden": hidden,
                    "reason": evidence.get("reason"),
                    "run_id": evidence.get("run_id"),
                    "excess_sharpe": evidence.get("excess_sharpe"),
                    "hypothesis_locked": bool(row.get("hypothesis_locked")),
                    "pinned": pinned,
                    "confirmed": bool(row.get("confirmed", 1)),
                    "dossier": str(evidence.get("dossier") or "") in {"backtest", "season"},
                    "board_ready": bool(row.get("confirmed", 1))
                    and str(evidence.get("source") or "") == "dust"
                    and str(evidence.get("dossier") or "") in {"backtest", "season"},
                    "season_note": evidence.get("season_note") or "",
                    "verdict_zh": evidence.get("verdict_zh") or "",
                    "assembly_round": row.get("assembly_round"),
                    "mining_next": mining.get("next_action"),
                    "updated": row["updated"],
                    "factor_ids": legs,
                    "style": normalize_style(row.get("style")),
                    "stop_loss_pct": resolve_stops(row.get("style"), row.get("stop_loss_pct"), row.get("take_profit_pct"))[0],
                    "take_profit_pct": resolve_stops(row.get("style"), row.get("stop_loss_pct"), row.get("take_profit_pct"))[1],
                    "mix": mix,
                    "frozen": row["id"] in frozen_ids,
                }
            )
        rank = {"paper": 0, "candidate": 1, "hypothesis": 2, "rejected": 3, "retired": 4}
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
        asteroid["hypothesis_locked"] = bool(row.get("hypothesis_locked"))
        asteroid["pinned"] = bool(row.get("pinned"))
        asteroid["confirmed"] = bool(row.get("confirmed", 1))
        asteroid["assembly_round"] = row.get("assembly_round")
        asteroid["default_name"] = seed_name(spec, row["sleeve_id"]) if spec else row["name"]
        asteroid["mining"] = mining
        asteroid["factor_ids"] = factor_ids
        asteroid["style"] = normalize_style(row.get("style"))
        asteroid["stop_loss_pct"] = row.get("stop_loss_pct")
        asteroid["take_profit_pct"] = row.get("take_profit_pct")
        asteroid["mix"] = is_mix(row["id"])
        derived = (
            mix_board_state(asteroid["factor_ids"], row["sleeve_id"], self._promotion_board())
            if asteroid["mix"]
            else (evidence.get("state") or (promo or {}).get("state") or "hypothesis")
        )
        asteroid["state"] = _state_from_evidence(evidence, str(derived))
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
            "sandbox": self._asteroid_sandbox(row, sleeve.symbol if sleeve else None),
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
            "active_ref": form.get("active_ref") or "rules",
            "catalog": form.get("catalog") or [],
            "routing": form.get("routing") or {"fast": "", "reasoning": "", "auto_subagent": True},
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

    def switch_active_llm(self, ref: str, session_id: str | None = None) -> dict[str, Any]:
        switched = switch_active_llm_file(self.settings, ref)
        if not switched.get("ok"):
            return switched
        active_ref = str(switched.get("active_ref") or "rules")
        patched_session = None
        if session_id:
            if self.db.get_chat_session(session_id) is not None:
                patched_session = self.db.patch_chat_session(session_id, model=active_ref)
        self.db.audit(
            "user",
            "llm_switch",
            {"active_ref": active_ref, "session_id": session_id if patched_session else None},
        )
        if patched_session is not None:
            switched["session"] = patched_session
        return switched

    def save_llm_routing(self, fields: dict[str, Any]) -> dict[str, Any]:
        saved = save_llm_routing_file(self.settings, fields)
        if saved.get("ok"):
            self.db.audit("user", "llm_routing", dict(saved.get("routing") or {}))
        return saved

    def delete_llm_profile(self, provider: str) -> dict[str, Any]:
        deleted = delete_llm_profile_file(self.settings, provider)
        if deleted.get("ok"):
            self.db.audit(
                "user",
                "llm_profile_delete",
                {"provider": provider, "active_ref": deleted.get("active_ref")},
            )
        return deleted

    def llm_usage(self, days: int = 7) -> dict[str, Any]:
        span = max(1, min(365, int(days or 7)))
        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=span)
        since_ts = cutoff_dt.isoformat()
        rows = self.db.list_llm_usage()
        form = llm_form_view(self.settings)
        catalog_labels = {
            str(item.get("ref") or ""): str(item.get("label") or "")
            for item in (form.get("catalog") or [])
            if isinstance(item, dict) and item.get("ref")
        }

        def _row_in_window(ts_raw: str) -> bool:
            text = str(ts_raw or "").strip()
            if not text:
                return False
            try:
                norm = text[:-1] + "+00:00" if text.endswith("Z") else text
                parsed = datetime.fromisoformat(norm)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed >= cutoff_dt
            except ValueError:
                return text >= since_ts

        def _aggregate(items: list[dict[str, Any]]) -> dict[str, Any]:
            calls = 0
            prompt_sum = 0
            comp_sum = 0
            total_sum = 0
            models_acc: dict[str, dict[str, Any]] = {}
            tiers_acc: dict[str, dict[str, int]] = {}
            for row in items:
                detail = row.get("detail") if isinstance(row.get("detail"), dict) else {}
                usage = parse_llm_usage(detail)
                p_tok = usage["prompt_tokens"]
                c_tok = usage["completion_tokens"]
                t_tok = usage["total_tokens"]
                calls += 1
                prompt_sum += p_tok
                comp_sum += c_tok
                total_sum += t_tok

                prov = str(detail.get("provider") or "").strip().lower()
                model = str(detail.get("model") or "").strip()
                ref = format_model_ref(prov, model) if (prov and model) else (model or prov or "unknown")
                prov_label = LLM_LABELS.get(prov, prov) if prov else ""
                fallback_label = f"{prov_label} · {model}" if (prov_label and model) else (model or prov_label or ref)
                label = catalog_labels.get(ref) or fallback_label
                entry = models_acc.get(ref)
                if entry is None:
                    entry = {
                        "ref": ref,
                        "provider": prov,
                        "model": model,
                        "label": label,
                        "calls": 0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                    }
                    models_acc[ref] = entry
                entry["calls"] += 1
                entry["prompt_tokens"] += p_tok
                entry["completion_tokens"] += c_tok
                entry["total_tokens"] += t_tok

                tier = str(detail.get("tier") or "default").strip().lower() or "default"
                t_entry = tiers_acc.get(tier)
                if t_entry is None:
                    t_entry = {
                        "calls": 0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                    }
                    tiers_acc[tier] = t_entry
                t_entry["calls"] += 1
                t_entry["prompt_tokens"] += p_tok
                t_entry["completion_tokens"] += c_tok
                t_entry["total_tokens"] += t_tok

            by_model = sorted(
                models_acc.values(),
                key=lambda item: (-item["total_tokens"], -item["calls"], item["ref"]),
            )
            return {
                "calls": calls,
                "prompt_tokens": prompt_sum,
                "completion_tokens": comp_sum,
                "total_tokens": total_sum,
                "by_model": by_model,
                "by_tier": tiers_acc,
            }

        recent_rows = [row for row in rows if _row_in_window(str(row.get("ts") or ""))]
        recent_agg = _aggregate(recent_rows)
        all_agg = _aggregate(rows)
        return {
            "ok": True,
            "days": span,
            "since_ts": since_ts,
            "calls": recent_agg["calls"],
            "prompt_tokens": recent_agg["prompt_tokens"],
            "completion_tokens": recent_agg["completion_tokens"],
            "total_tokens": recent_agg["total_tokens"],
            "by_model": recent_agg["by_model"],
            "by_tier": recent_agg["by_tier"],
            "recent": recent_agg,
            "all_time": all_agg,
        }

    def _last_local_bar(self, sleeve_id: str, symbol: str) -> Any | None:
        """研究档案最后一根。没有就返回空。"""

        if SLEEVE_BY_ID.get(sleeve_id) is None or not symbol:
            return None
        bars = list(self._load_local_tape(sleeve_id, symbol).get("bars") or [])
        if not bars:
            return None
        return bars[-1]

    def _close_at_cutoff(self, sleeve_id: str, symbol: str, cutoff: object) -> float | None:
        """冻结时点当时能看见的研究 K 线收盘。更晚的档案不拿来定股数。"""

        edge = parse_ts(cutoff)
        bars = list(self._load_local_tape(sleeve_id, symbol).get("bars") or [])
        visible = []
        for bar in bars:
            ts = parse_ts(getattr(bar, "ts", None))
            if ts is None or (edge is not None and ts > edge):
                continue
            visible.append(bar)
        if not visible:
            return None
        return float(visible[-1].close)

    def _equity_for_orders(self, orders: list[dict[str, Any]], sleeve_id: str, cutoff: object) -> float:
        """用这组成交重算权益。现价停在冻结时点，不看内存账。"""

        starting = float(self.settings.starting_cash)
        symbols = list(dict.fromkeys(str(row.get("symbol") or "") for row in orders if row.get("symbol")))
        marks = {symbol: self._close_at_cutoff(sleeve_id, symbol, cutoff) for symbol in symbols}
        books = books_by_symbol(orders, marks)
        cash = cash_from_orders(orders, starting)
        return equity_from_books(cash, books)

    def _symbol_mark(self, sleeve_id: str, symbol: str) -> float | None:
        bar = self._last_local_bar(sleeve_id, symbol)
        if bar is None:
            return None
        return float(bar.close)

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

    def retire_asteroid(
        self,
        asteroid_id: str | None = None,
        name: str | None = None,
        user_text: str = "",
    ) -> dict[str, Any]:
        """把一颗小行星标成退役。不删成交，不删冻结记录，不摘钉。"""

        self.ensure_seed_asteroids()
        rows = self.list_asteroids(include_hidden=True)
        kept = drop_negated_retire(user_text)
        spoken = _spoken_asteroids(rows, kept)
        if len(spoken) > 1:
            return _retire_ask(spoken)
        if len(spoken) == 1:
            return self._mark_asteroid_retired(str(spoken[0]["id"]))
        if _spoken_asteroids(rows, user_text) and not spoken:
            return _retire_miss("这句话没有要退役。")
        aid = " ".join(str(asteroid_id or "").split())
        label = " ".join(str(name or "").split())
        if aid:
            chosen = [row for row in rows if str(row.get("id") or "") == aid]
            if not chosen:
                return _retire_miss("没有这颗小行星。")
            twins = [row for row in rows if row.get("name") == chosen[0].get("name")]
            if len(twins) > 1:
                return _retire_ask(twins)
            return self._mark_asteroid_retired(str(chosen[0]["id"]))
        if label:
            chosen = [row for row in rows if row.get("name") == label or str(row.get("id") or "") == label]
            if len(chosen) > 1:
                return _retire_ask(chosen)
            if len(chosen) == 1:
                return self._mark_asteroid_retired(str(chosen[0]["id"]))
            return _retire_miss("没有这颗小行星。")
        return _retire_ask([])

    def _mark_asteroid_retired(self, asteroid_id: str) -> dict[str, Any]:
        row = self.db.get_asteroid(asteroid_id)
        if row is None:
            return _retire_miss("没有这颗小行星。")
        evidence = _json_obj(row.get("evidence"))
        evidence["state"] = "retired"
        evidence["retired"] = True
        if self.db.update_asteroid(asteroid_id, {"evidence": evidence}) is None:
            return _retire_miss("没有这颗小行星。")
        again = self.get_asteroid(asteroid_id)
        asteroid = again.get("asteroid") or {}
        state = str(asteroid.get("state") or "")
        pinned = bool(asteroid.get("pinned"))
        if state != "retired":
            return {
                "ok": False,
                "done": False,
                "reason": "没做成",
                "state": state or None,
                "pinned": pinned,
                "id": asteroid_id,
                "detail": "状态没有变成退役。",
            }
        detail = "钉住了，棋盘上还在。" if pinned else "已退役，棋盘上收起。历史成交和冻结记录还在。"
        return {
            "ok": True,
            "done": True,
            "state": "retired",
            "pinned": pinned,
            "still_on_board": pinned,
            "id": asteroid_id,
            "name": asteroid.get("name") or row.get("name"),
            "detail": detail,
        }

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
        existing = self.db.get_asteroid(aid)
        if existing is not None:
            return self.get_asteroid(aid)
        caps = self.assembly_caps()
        pending_n = len(self.db.list_unconfirmed_asteroids())
        if pending_n >= caps["unconfirmed_pending_max"]:
            return cap_failure(
                "unconfirmed_pending_max",
                n=pending_n,
                cap=caps["unconfirmed_pending_max"],
            )
        made = int(self._assembly_new_by_sleeve.get(sleeve_id, 0))
        if made >= caps["new_asteroids_per_sleeve_round"]:
            return cap_failure(
                "new_asteroids_per_sleeve_round",
                n=made,
                cap=caps["new_asteroids_per_sleeve_round"],
                sleeve_id=sleeve_id,
            )
        chosen = normalize_style(style)
        sl, tp = resolve_stops(chosen, stop_loss_pct, take_profit_pct)
        title = name or ("组合 · " + sleeve.label_zh)
        note = hypothesis or "同一资产线上的目录因子组合。仍对照现任冠军，不打开主网。"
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
            confirmed=False,
            assembly_round=self._assembly_round,
        )
        self._assembly_new_by_sleeve[sleeve_id] = made + 1
        self.db.audit("user", "asteroid_compose", {"id": aid, "legs": legs, "style": chosen})
        return self.get_asteroid(aid)

    def _promotion_board(self) -> dict[tuple[str, str], str]:
        return {
            (row["factor_id"], row["sleeve_id"]): row["state"]
            for row in self.db.fetchall("SELECT factor_id, sleeve_id, state FROM promotions")
        }

    def restore_paper_books(self) -> None:
        """Rebuild in-memory cash and holdings from saved fills after a process restart or sandbox reset."""

        for book in (
            self.markets.spot_book,
            self.markets.equity_book,
            self.markets.equity_short_book,
            self.markets.futures_book,
        ):
            book.cash = float(book.starting_cash)
            book._positions.clear()
            book._last.clear()
            book.fills.clear()
            book.day_realized = 0.0
            book.peak_equity = float(book.starting_cash)
        rows = self.db.fetchall(
            """SELECT id, market_id, sleeve_id, symbol, side, quantity, price, fee, ts
               FROM orders ORDER BY ts ASC, id ASC"""
        )
        dropped: set[str] = set()
        for freeze in self.db.list_sandbox_freezes():
            ids = _minute_replay_ids(freeze)
            if ids:
                dropped.update(ids)
        for row in rows:
            if str(row.get("id") or "") in dropped:
                continue
            sleeve_id = str(row.get("sleeve_id") or "")
            market_id = str(row.get("market_id") or "")
            history = "short_paper" if sleeve_id == SHORT_EQUITY_SLEEVE_ID else None
            if not market_id:
                sleeve = SLEEVE_BY_ID.get(sleeve_id)
                market_id = sleeve.market_id if sleeve else ""
            if not market_id:
                continue
            sleeve = SLEEVE_BY_ID.get(sleeve_id) or SLEEVE_BY_MARKET.get(market_id)
            asset = sleeve.asset_class if sleeve else "us_equity"
            self.markets.book_for(market_id, history_channel=history).apply_recorded(
                symbol=str(row.get("symbol") or ""),
                side=str(row.get("side") or ""),
                quantity=float(row.get("quantity") or 0),
                price=float(row.get("price") or 0),
                fee=float(row.get("fee") or 0),
                asset_class=asset,
            )

    def _ledger_from_orders(self, orders: list[dict[str, Any]], sleeve_id: str) -> dict[str, Any]:
        starting = float(self.settings.starting_cash)
        symbols = [str(item.get("symbol") or "") for item in orders if item.get("symbol")]
        marks = {symbol: self._symbol_mark(sleeve_id, symbol) for symbol in dict.fromkeys(symbols)}
        books = books_by_symbol(orders, marks)
        cash = cash_from_orders(orders, starting)
        realized = sum(float(book.get("realized_pnl") or 0) for book in books)
        fees = sum(float(book.get("fees") or 0) for book in books)
        unreal_parts = [book.get("unrealized_pnl") for book in books]
        unrealized = None
        if any(part is not None for part in unreal_parts):
            unrealized = sum(float(part or 0) for part in unreal_parts)
        equity = equity_from_books(cash, books)
        return {
            "starting_cash": starting,
            "cash": cash,
            "equity": equity,
            "books": [public_book(book, sleeve_id) for book in books],
            "realized_pnl": realized,
            "unrealized_pnl": unrealized,
            "fees": fees,
            "net_pnl": equity - starting,
        }

    def _asteroid_orders(self, row: dict[str, Any]) -> list[dict[str, Any]]:
        aid = row["id"]
        cols = """id, side, quantity, price, fee, ts, mode, symbol, tape, asteroid_id,
                  sandbox, delay_bars, slippage_bps, mid_price, signal_ts"""
        if is_mix(aid):
            return self.db.fetchall(
                f"SELECT {cols} FROM orders WHERE asteroid_id = ? ORDER BY ts ASC",
                (aid,),
            )
        return self.db.fetchall(
            f"""SELECT {cols} FROM orders
               WHERE asteroid_id = ?
                  OR (asteroid_id IS NULL AND factor_id = ? AND sleeve_id = ?)
               ORDER BY ts ASC""",
            (aid, row["factor_id"], row["sleeve_id"]),
        )

    def sandbox_public(self) -> dict[str, Any]:
        freezes = []
        pending_n = 0
        sample_n = 0
        fill_n = 0
        by_sleeve = {sleeve.id: 0 for sleeve in SLEEVES}
        ast_by_id = {row["id"]: row for row in self.db.list_asteroids()}
        for row in self.db.list_sandbox_freezes():
            pending = row.get("pending") if isinstance(row.get("pending"), dict) else {}
            pending_n += sum(1 for item in pending.values() if item)
            n = self._freeze_second_sample_n(row)
            sample_n += n
            public = self._freeze_public_row(row, ast_by_id.get(str(row.get("asteroid_id") or "")), n)
            freezes.append(public)
            fill_n += int(public.get("fill_n") or 0)
            sid = str(public.get("sleeve_id") or row.get("sleeve_id") or "")
            if sid == SHORT_EQUITY_SLEEVE_ID:
                sid = "us_equity"
            if sid in by_sleeve:
                by_sleeve[sid] += n
        last_skipped = list(self._last_sandbox_skipped)
        last_skip_summary: dict[str, int] = {}
        for item in last_skipped:
            reason = str(item.get("reason") or "")
            if reason:
                last_skip_summary[reason] = last_skip_summary.get(reason, 0) + 1
        return {
            "first": "行情通道，只拉K线，不下单",
            "second": "冻住策略后的模拟实盘：延迟、滑点、佣金",
            "freezes": freezes,
            "pending_n": pending_n,
            "freeze_n": len(freezes),
            "second_sample_n": sample_n,
            "fill_n": fill_n,
            "by_sleeve": by_sleeve,
            "last_skip_summary": last_skip_summary,
            "last_skipped": last_skipped,
            "auto_follow": bool(self._rsi_clock_started),
        }

    def _freeze_public_row(
        self,
        freeze: dict[str, Any],
        asteroid: dict[str, Any] | None,
        sample_n: int,
    ) -> dict[str, Any]:
        pending = freeze.get("pending") if isinstance(freeze.get("pending"), dict) else {}
        ast = asteroid or {
            "id": freeze.get("asteroid_id"),
            "factor_id": freeze.get("factor_id"),
            "sleeve_id": freeze.get("sleeve_id"),
            "name": freeze.get("factor_id"),
        }
        all_orders = self._asteroid_orders(ast)
        cutoff = freeze.get("cutoff_ts")
        before = [row for row in all_orders if not _fill_after_cutoff(row, cutoff)]
        post = [row for row in all_orders if _fill_after_cutoff(row, cutoff)]
        dropped = _minute_replay_ids(freeze)
        if dropped is None:
            after = post
            book_orders = all_orders
        else:
            after = [row for row in post if str(row.get("id") or "") not in dropped]
            book_orders = before + after
        sleeve_id = str(freeze.get("sleeve_id") or ast.get("sleeve_id") or "")
        live = self._ledger_from_orders(book_orders, sleeve_id)
        carry = self._ledger_from_orders(before, sleeve_id)
        carry_books = [
            book
            for book in carry["books"]
            if abs(float(book.get("quantity") or 0)) >= 1e-12
        ]
        # 页头/对照净盈亏只算冻住截止之后：现在权益 − 截止收盘估价的权益。
        # 冻住前已实现不进标题净盈亏；现金/权益仍是此刻整本绝对数。
        freeze_equity = self._equity_for_orders(before, sleeve_id, cutoff)
        live_equity = live["equity"]
        if freeze_equity is not None and live_equity is not None:
            post_net = float(live_equity) - float(freeze_equity)
        else:
            post_net = live["net_pnl"]
        post_realized = float(live["realized_pnl"] or 0) - float(carry["realized_pnl"] or 0)
        post_fees = float(live["fees"] or 0) - float(carry["fees"] or 0)
        fills = []
        for row in after:
            item = {
                "id": row.get("id"),
                "symbol": row.get("symbol"),
                "side": row.get("side"),
                "quantity": row.get("quantity"),
                "shares": public_shares(sleeve_id, row.get("quantity")),
                "price": row.get("price"),
                "fee": row.get("fee"),
                "ts": row.get("ts"),
                "tape": row.get("tape"),
                "sandbox": row.get("sandbox") or "second",
                "delay_bars": row.get("delay_bars"),
                "slippage_bps": row.get("slippage_bps"),
                "mid_price": row.get("mid_price"),
            }
            signal_ts = row.get("signal_ts")
            if signal_ts:
                item["signal_ts"] = signal_ts
            fills.append(item)
        spec = spec_by_id(str(freeze.get("factor_id") or ""))
        name = str(ast.get("name") or "") or (spec.name if spec else "") or str(freeze.get("factor_id") or "")
        fills_by_symbol = self._fills_by_symbol_public(
            sleeve_id=sleeve_id,
            before=before,
            after=after,
            book_orders=book_orders,
            cutoff=cutoff,
        )
        public = {
            "asteroid_id": freeze.get("asteroid_id"),
            "factor_id": freeze.get("factor_id"),
            "sleeve_id": freeze.get("sleeve_id"),
            "name": name,
            "cutoff_ts": freeze.get("cutoff_ts"),
            "frozen_at": freeze.get("frozen_at"),
            "last_replay_ts": freeze.get("last_replay_ts"),
            "pending": bool(any(pending.values()) if pending else False),
            "second_sample_n": sample_n,
            "fill_n": len(fills),
            "fills": fills,
            "fills_by_symbol": fills_by_symbol,
            "books": live["books"],
            "carry": carry_books,
            "starting_cash": live["starting_cash"],
            "cash": live["cash"],
            "equity": live["equity"],
            "realized_pnl": post_realized,
            "unrealized_pnl": live["unrealized_pnl"],
            "fees": post_fees,
            "net_pnl": post_net,
        }
        mark_day = self._held_mark_day(sleeve_id, live["books"])
        if mark_day:
            public["mark_day"] = mark_day
        return public

    def _fills_by_symbol_public(
        self,
        *,
        sleeve_id: str,
        before: list[dict[str, Any]],
        after: list[dict[str, Any]],
        book_orders: list[dict[str, Any]],
        cutoff: object,
    ) -> list[dict[str, Any]]:
        """每标的对页头「冻住截止之后」净盈亏的贡献，给组头用。"""

        symbols = list(
            dict.fromkeys(
                str(row.get("symbol") or "")
                for row in [*before, *after, *book_orders]
                if str(row.get("symbol") or "").strip()
            )
        )
        if not symbols:
            return []
        freeze_marks = {symbol: self._close_at_cutoff(sleeve_id, symbol, cutoff) for symbol in symbols}
        live_marks = {symbol: self._symbol_mark(sleeve_id, symbol) for symbol in symbols}
        freeze_books = {
            str(book.get("symbol") or ""): book for book in books_by_symbol(before, freeze_marks)
        }
        live_books = {
            str(book.get("symbol") or ""): book for book in books_by_symbol(book_orders, live_marks)
        }
        after_by: dict[str, list[dict[str, Any]]] = {symbol: [] for symbol in symbols}
        for row in after:
            symbol = str(row.get("symbol") or "").strip()
            if not symbol:
                continue
            after_by.setdefault(symbol, []).append(row)
        rows: list[dict[str, Any]] = []
        for symbol in symbols:
            fills = after_by.get(symbol) or []
            buy_n = sell_n = other_n = 0
            for row in fills:
                side = str(row.get("side") or "").lower()
                if side in {"buy", "long"}:
                    buy_n += 1
                elif side in {"sell", "short"}:
                    sell_n += 1
                else:
                    other_n += 1
            live_book = live_books.get(symbol)
            freeze_book = freeze_books.get(symbol)
            net = (
                cash_from_orders(fills, 0.0)
                + equity_from_books(0.0, [live_book] if live_book else [])
                - equity_from_books(0.0, [freeze_book] if freeze_book else [])
            )
            item: dict[str, Any] = {
                "symbol": symbol,
                "net_pnl": net,
                "buy_n": buy_n,
                "sell_n": sell_n,
                "fill_n": buy_n + sell_n + other_n,
            }
            if other_n:
                item["other_n"] = other_n
            rows.append(item)
        return rows

    def _held_mark_day(self, sleeve_id: str, books: list[dict[str, Any]]) -> str:
        """还拿着的仓，现价那根研究档案 K 线的日期。平仓和没有档案的不算。"""

        days: list[date] = []
        for book in books:
            if abs(float(book.get("quantity") or 0)) < 1e-12:
                continue
            bar = self._last_local_bar(sleeve_id, str(book.get("symbol") or ""))
            if bar is None:
                continue
            day = bar_day(bar)
            if day is not None:
                days.append(day)
        return mark_day_label(days)

    def _select_reset_freezes(
        self,
        *,
        sleeve_id: str | None = None,
        asteroid_id: str | None = None,
    ) -> tuple[list[dict[str, Any]] | None, str | None]:
        sid = str(sleeve_id or "").strip() or None
        aid = str(asteroid_id or "").strip() or None
        known = set(SLEEVE_BY_ID) | {SHORT_EQUITY_SLEEVE_ID}
        if sid and sid not in known:
            return None, "unknown_sleeve"
        wanted_sleeves: set[str] | None = None
        if sid:
            wanted_sleeves = {sid}
            if sid == "us_equity":
                wanted_sleeves.add(SHORT_EQUITY_SLEEVE_ID)
        selected: list[dict[str, Any]] = []
        for freeze in self.db.list_sandbox_freezes():
            if aid and str(freeze.get("asteroid_id") or "") != aid:
                continue
            if wanted_sleeves is not None and str(freeze.get("sleeve_id") or "") not in wanted_sleeves:
                continue
            selected.append(freeze)
        return selected, None

    def _sandbox_reset_snapshot(
        self,
        target_freezes: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        target_ids = [
            str(item.get("asteroid_id") or "")
            for item in target_freezes
            if str(item.get("asteroid_id") or "").strip()
        ]
        order_rows: list[dict[str, Any]] = []
        if target_ids:
            placeholders = ", ".join("?" for _ in target_ids)
            order_rows = self.db.fetchall(
                f"SELECT * FROM orders WHERE sandbox = 'second' AND asteroid_id IN ({placeholders}) ORDER BY ts ASC, id ASC",
                tuple(target_ids),
            )
        count_by_aid: dict[str, int] = {}
        for row in order_rows:
            row_aid = str(row.get("asteroid_id") or "")
            if row_aid:
                count_by_aid[row_aid] = count_by_aid.get(row_aid, 0) + 1
        pub_by_aid = {
            str(item.get("asteroid_id") or ""): item
            for item in (self.sandbox_public().get("freezes") or [])
            if isinstance(item, dict) and item.get("asteroid_id")
        }
        freeze_summaries: list[dict[str, Any]] = []
        total_net = 0.0
        total_cash = 0.0
        total_equity = 0.0
        for item in target_freezes:
            aid = str(item.get("asteroid_id") or "")
            pub = pub_by_aid.get(aid) or {}
            net_pnl = float(pub.get("net_pnl") or 0.0)
            cash = float(pub.get("cash") if pub.get("cash") is not None else self.settings.starting_cash)
            equity = float(pub.get("equity") if pub.get("equity") is not None else cash)
            total_net += net_pnl
            total_cash += cash
            total_equity += equity
            freeze_summaries.append(
                {
                    "asteroid_id": aid,
                    "factor_id": item.get("factor_id"),
                    "sleeve_id": item.get("sleeve_id"),
                    "name": pub.get("name") or item.get("factor_id"),
                    "cutoff_ts": item.get("cutoff_ts"),
                    "last_replay_ts": item.get("last_replay_ts"),
                    "second_order_count": count_by_aid.get(aid, 0),
                    "net_pnl": net_pnl,
                    "cash": cash,
                    "equity": equity,
                }
            )
        preview = {
            "target_asteroids": target_ids,
            "freeze_count": len(freeze_summaries),
            "order_count": len(order_rows),
            "total_net_pnl": total_net,
            "total_cash": total_cash,
            "total_equity": total_equity,
            "freezes": freeze_summaries,
        }
        return preview, order_rows

    def _execute_sandbox_reset(
        self,
        *,
        target_freezes: list[dict[str, Any]],
        reason: str,
        origin: str,
        proposal_id: str | None = None,
    ) -> dict[str, Any]:
        clean_reason = " ".join(str(reason or "").split())
        preview, order_rows = self._sandbox_reset_snapshot(target_freezes)
        target_ids = list(preview["target_asteroids"])
        reset_id = "rst_" + uuid.uuid4().hex[:12]
        created_at = utcnow()
        archive_core = {
            "reset_id": reset_id,
            "proposal_id": proposal_id,
            "created_at": created_at,
            "origin": origin,
            "reason": clean_reason,
            "target_asteroids": target_ids,
            "order_count": len(order_rows),
            "summary": preview,
            "orders": order_rows,
        }
        canonical = json.dumps(archive_core, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()
        archive_doc = {**archive_core, "sha256": digest}
        archive_dir = Path(self.settings.pulsar_data_dir) / "sandbox_resets"
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archive_dir / f"{reset_id}.json"
        archive_path.write_text(
            json.dumps(archive_doc, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        self.db.audit(
            "sandbox",
            "sandbox_reset",
            {
                "category": "sandbox",
                "reset_id": reset_id,
                "proposal_id": proposal_id,
                "origin": origin,
                "reason": clean_reason,
                "target_asteroids": target_ids,
                "order_count": len(order_rows),
                "archive_path": str(archive_path),
                "sha256": digest,
            },
        )
        deleted = self.db.clear_second_sandbox_orders(target_ids)
        self.restore_paper_books()
        return {
            "ok": True,
            "reset_id": reset_id,
            "proposal_id": proposal_id,
            "origin": origin,
            "reason": clean_reason,
            "target_asteroids": target_ids,
            "archived_orders": len(order_rows),
            "deleted_orders": deleted,
            "archive_path": str(archive_path),
            "sha256": digest,
            "preview": preview,
            "venue_touched": False,
            "live_enabled": bool(self.settings.live_enabled()),
        }

    def propose_sandbox_reset(
        self,
        *,
        sleeve_id: str | None = None,
        asteroid_id: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        """只读预览将归档并清空的第二沙箱模拟成交并落库提案，绝不删数据。"""

        selected, err = self._select_reset_freezes(sleeve_id=sleeve_id, asteroid_id=asteroid_id)
        if err or selected is None:
            return {"ok": False, "reason": err or "invalid_target", "deleted_orders": 0}
        preview, _order_rows = self._sandbox_reset_snapshot(selected)
        proposal_id = "srp_" + uuid.uuid4().hex[:12]
        clean_reason = " ".join(str(reason or "").split())
        proposal = self.db.add_sandbox_reset_proposal(
            proposal_id,
            sleeve_id=str(sleeve_id or "").strip() or None,
            asteroid_id=str(asteroid_id or "").strip() or None,
            reason=clean_reason,
            preview=preview,
            status="proposed",
        )
        return {
            "ok": True,
            "proposal": proposal,
            "preview": preview,
            "deleted_orders": 0,
            "requires_human": True,
            "venue_touched": False,
            "live_enabled": bool(self.settings.live_enabled()),
        }

    def grant_sandbox_reset(
        self,
        *,
        proposal_id: str | None = None,
        user_text: str = "",
        confirmed: bool = False,
        origin: str = "pulse",
    ) -> dict[str, Any]:
        """人明确准许后归档留证并清空对应第二沙箱模拟单，外环/子代理/定时无权调用。"""

        clean_origin = str(origin or "pulse").strip()
        if clean_origin in {"self_improve", "worker", "schedule"} or getattr(self, "_in_worker", False):
            return {
                "ok": False,
                "reason": "forbidden_origin",
                "origin": clean_origin,
                "deleted_orders": 0,
            }
        explicit_text = user_said_grant(user_text) or ("确认重置" in str(user_text or ""))
        if not confirmed and not explicit_text:
            return {
                "ok": False,
                "reason": "grant_requires_explicit_user_request",
                "deleted_orders": 0,
            }
        pid = str(proposal_id or "").strip() or None
        if pid:
            proposal = self.db.get_sandbox_reset_proposal(pid)
        else:
            pending = self.db.list_sandbox_reset_proposals(status="proposed", limit=1)
            proposal = pending[0] if pending else None
        if proposal is None:
            return {"ok": False, "reason": "no_proposal", "deleted_orders": 0}
        if str(proposal.get("status") or "") != "proposed":
            return {
                "ok": False,
                "reason": "proposal_not_pending",
                "proposal_id": proposal["id"],
                "status": proposal.get("status"),
                "deleted_orders": 0,
            }
        selected, err = self._select_reset_freezes(
            sleeve_id=proposal.get("sleeve_id"),
            asteroid_id=proposal.get("asteroid_id"),
        )
        if err or selected is None:
            return {"ok": False, "reason": err or "invalid_target", "deleted_orders": 0}
        result = self._execute_sandbox_reset(
            target_freezes=selected,
            reason=str(proposal.get("reason") or user_text or "user_granted_reset"),
            origin=clean_origin,
            proposal_id=str(proposal["id"]),
        )
        updated = self.db.set_sandbox_reset_proposal_status(
            str(proposal["id"]),
            "granted",
            archive_path=result["archive_path"],
            archive_sha256=result["sha256"],
        )
        result["proposal"] = updated
        return result

    def reset_second_sandbox_manual(
        self,
        *,
        sleeve_id: str | None = None,
        asteroid_id: str | None = None,
        reason: str = "",
        confirmed: bool = False,
        origin: str = "manual_cli",
    ) -> dict[str, Any]:
        """CLI/API 人工重置入口：未确认只返回预览，确认且写明理由后走归档+审计+清理流水线。"""

        clean_origin = str(origin or "manual_cli").strip()
        if clean_origin in {"self_improve", "worker", "schedule"} or getattr(self, "_in_worker", False):
            return {
                "ok": False,
                "reason": "forbidden_origin",
                "origin": clean_origin,
                "deleted_orders": 0,
            }
        selected, err = self._select_reset_freezes(sleeve_id=sleeve_id, asteroid_id=asteroid_id)
        if err or selected is None:
            return {"ok": False, "reason": err or "invalid_target", "deleted_orders": 0}
        preview, _order_rows = self._sandbox_reset_snapshot(selected)
        if not confirmed:
            return {
                "ok": False,
                "reason": "confirmation_required",
                "preview": preview,
                "deleted_orders": 0,
                "venue_touched": False,
                "live_enabled": bool(self.settings.live_enabled()),
            }
        clean_reason = " ".join(str(reason or "").split())
        if not clean_reason:
            return {
                "ok": False,
                "reason": "reason_required",
                "preview": preview,
                "deleted_orders": 0,
                "venue_touched": False,
                "live_enabled": bool(self.settings.live_enabled()),
            }
        return self._execute_sandbox_reset(
            target_freezes=selected,
            reason=clean_reason,
            origin=clean_origin,
            proposal_id=None,
        )

    def follow_second_sandbox(self, *, extend: bool = False) -> dict[str, Any]:
        """Walk frozen horses. A saved screening list uses its closed 1-minute bars."""

        if not self._sandbox_lock.acquire(blocking=False):
            return {"ok": True, "reason": "busy", "followed": False, "fills": [], "extended": []}
        extended: list[dict[str, Any]] = []
        try:
            if extend:
                for name, fn in (
                    ("btcusdt_hourly", self.extend_btcusdt_hourly),
                    ("mes_daily", self.extend_mes_daily),
                    ("us_equity_daily", lambda: self.extend_us_equity_daily(limit=12)),
                ):
                    try:
                        row = fn()
                    except Exception as exc:  # noqa: BLE001
                        row = {"ok": False, "reason": str(exc)[:180]}
                    extended.append({"name": name, "ok": bool(row.get("ok")), "reason": row.get("reason")})
            out = self.advance_second_sandbox()
            out["followed"] = True
            out["extended"] = extended
            return out
        finally:
            self._sandbox_lock.release()

    def replay_frozen_execution(
        self,
        *,
        asteroid_id: str | None = None,
        sleeve_id: str | None = None,
        now: datetime | None = None,
        fetch: Any = None,
        on_progress: Any = None,
        replay_from: datetime | str | None = None,
    ) -> dict[str, Any]:
        """从冻结时点（或会话选定的重放起点）蒙眼走到已收完分钟。冻结时点不动。没有这段分钟就不成交。"""

        def progress(text: str) -> None:
            if on_progress is None:
                return
            detail = str(text or "").strip()
            if detail:
                on_progress(detail)

        self.ensure_seed_asteroids()
        known = set(SLEEVE_BY_ID) | {SHORT_EQUITY_SLEEVE_ID}
        if sleeve_id and sleeve_id not in known:
            progress("没有这条资产线")
            return {
                "ok": False,
                "reason": "unknown_sleeve",
                "replay": True,
                "sandbox": "second",
                "venue_touched": False,
                "fills": [],
                "missing": [],
                "reply": "没有这条资产线。",
            }
        from pulsar.markets.minute_screen import last_closed_minute

        clock = last_closed_minute(now)
        start_raw = replay_from if replay_from is not None else self._goal_replay_from()
        chosen = []
        for freeze in self.db.list_sandbox_freezes():
            if asteroid_id and str(freeze.get("asteroid_id") or "") != asteroid_id:
                continue
            if sleeve_id and str(freeze.get("sleeve_id") or "") != sleeve_id:
                continue
            chosen.append(freeze)
        total = len(chosen)
        explicit_start = start_raw is not None and str(start_raw).strip() not in {"", "freeze", "custom"}
        will_reset = False
        can_resume_any = False
        for freeze in chosen:
            preview = _resolve_replay_start(freeze.get("cutoff_ts"), start_raw, now=now)
            if (
                explicit_start
                and preview is not None
                and _minute_replay_needs_reset(freeze, preview)
            ):
                will_reset = True
            elif _minute_replay_can_resume(freeze):
                can_resume_any = True
        if total == 0:
            progress("没有已冻住的策略")
        else:
            tip = _replay_from_tip(start_raw)
            if will_reset:
                progress(f"按新起点重跑，共 {total} 条" + (f"（自 {tip} 起）" if tip else ""))
            elif can_resume_any:
                progress(f"从上次重放点继续，共 {total} 条")
            else:
                progress(f"开始重放，共 {total} 条" + (f"（自 {tip} 起）" if tip else ""))
        fills: list[dict[str, Any]] = []
        missing: list[str] = []
        pull_failed: list[dict[str, Any]] = []
        walked_all = bool(chosen)
        any_ready = False
        for index, freeze in enumerate(chosen, start=1):
            sleeve_key = str(freeze.get("sleeve_id") or "")
            sleeve = resolve_sleeve(sleeve_key)
            label = sleeve.label_zh if sleeve is not None else (sleeve_key or "策略")
            # 人选了与已记起点不同的日子时先重置，再决定续跑还是重走。
            preview_start = _resolve_replay_start(
                freeze.get("cutoff_ts"), start_raw, now=now
            )
            live = freeze
            if (
                explicit_start
                and preview_start is not None
                and _minute_replay_needs_reset(freeze, preview_start)
            ):
                live = self._reset_minute_replay(freeze, preview_start)
                progress(f"{label}按新起点重跑 {index}/{total}（自 {_replay_from_tip(preview_start)}）")
            elif _minute_replay_can_resume(live):
                tip = _short_replay_ts(live.get("last_replay_ts"))
                progress(
                    f"{label}从上次重放点继续 {index}/{total}"
                    + (f"（{tip}）" if tip else "")
                )
            else:
                progress(f"{label}正在走 {index}/{total}")
            row = self._replay_one_freeze(
                live,
                now=now,
                fetch=fetch,
                clock=clock,
                on_progress=progress,
                replay_from=start_raw,
            )
            fills.extend(row.get("fills") or [])
            missing.extend(row.get("missing") or [])
            pull_failed.extend(row.get("pull_failed") or [])
            if row.get("had_ready"):
                any_ready = True
            if not row.get("walked"):
                walked_all = False
            progress(f"{label}已走完 {index}/{total}")
        reply = _replay_reply(
            chosen,
            missing,
            fills,
            walked_all,
            any_ready=any_ready,
            pull_failed=pull_failed,
        )
        return {
            "ok": True,
            "replay": True,
            "sandbox": "second",
            "venue_touched": False,
            "fills": fills,
            "missing": missing,
            "reply": reply,
            "freeze_n": len(chosen),
        }

    def _goal_replay_from(self) -> str | None:
        """本会话目标里记下的重放起点；没有就返回 None，调用方按冻结点。"""

        sid = self._chat_sid()
        if not sid:
            return None
        goal = self.db.get_chat_goal(sid)
        if not isinstance(goal, dict):
            return None
        resources = goal.get("resources") if isinstance(goal.get("resources"), dict) else {}
        checkpoint = goal.get("checkpoint") if isinstance(goal.get("checkpoint"), dict) else {}
        for box in (resources, checkpoint):
            start = _resource_start_ts(box)
            if start:
                return start
        return None

    def _reset_minute_replay(self, freeze: dict[str, Any], start: datetime) -> dict[str, Any]:
        """人选新起点：清掉已走完标记，指针收到新起点，再蒙眼重走。"""

        aid = str(freeze.get("asteroid_id") or "")
        start_iso = start.isoformat()
        spec_blob = dict(freeze.get("spec") or {}) if isinstance(freeze.get("spec"), dict) else {}
        prior = (
            dict(spec_blob.get("minute_replay") or {})
            if isinstance(spec_blob.get("minute_replay"), dict)
            else {}
        )
        mr = {
            **{k: v for k, v in prior.items() if k not in {"done", "dropped_ids", "replay_from"}},
            "started": True,
            "done": False,
            "replay_from": start_iso,
        }
        spec_blob["minute_replay"] = mr
        if aid:
            self.db.update_sandbox_freeze_spec(aid, spec_blob)
            self.db.update_sandbox_replay(aid, start_iso, {})
        return {**freeze, "spec": spec_blob, "last_replay_ts": start_iso, "pending": {}}

    def _replay_one_freeze(
        self,
        freeze: dict[str, Any],
        *,
        now: datetime | None,
        fetch: Any,
        clock: datetime,
        on_progress: Any = None,
        replay_from: datetime | str | None = None,
    ) -> dict[str, Any]:
        """一条已冻住的策略。先按冻结时点选名单，再拉分钟。有分钟的照常走，缺的记 missing。"""

        from pulsar.markets.minute_screen import (
            _names,
            pull_closed_minute_bars,
            record_minute_screen,
        )
        from pulsar.markets.realtime_cache import RealtimeCache
        from pulsar.research.execution_clock import clip_execution_bars, minute_fill_is_next

        aid = str(freeze.get("asteroid_id") or "")
        factor_id = str(freeze.get("factor_id") or "")
        sleeve_key = str(freeze.get("sleeve_id") or "")
        cutoff = freeze.get("cutoff_ts")
        sleeve = resolve_sleeve(sleeve_key)
        empty = {
            "fills": [],
            "missing": [],
            "walked": False,
            "had_ready": False,
            "pull_failed": [],
        }
        if sleeve is None or not cutoff or self.settings.pulsar_data_dir is None:
            return empty
        start = _resolve_replay_start(cutoff, replay_from, now=now)
        start_iso = start.isoformat() if start is not None else (
            cutoff if isinstance(cutoff, str) else (
                cutoff.isoformat() if hasattr(cutoff, "isoformat") else str(cutoff)
            )
        )
        ast = self.db.get_asteroid(aid) or {
            "id": aid,
            "factor_id": factor_id,
            "sleeve_id": sleeve_key,
            "name": factor_id,
            "style": "conservative",
        }
        recorded = record_minute_screen(
            factor_id,
            sleeve.id,
            self.settings.pulsar_data_dir,
            as_of=cutoff,
        )
        if not recorded.get("ok"):
            return empty
        symbols = _names(list(recorded.get("symbols") or []))
        orders = self._asteroid_orders(ast)
        pulled = pull_closed_minute_bars(
            factor_id,
            sleeve.id,
            self.settings.pulsar_data_dir,
            now=now,
            since=start_iso,
            orders=orders,
            fetch=fetch,
            on_progress=on_progress,
        )
        pull_failed = [
            row for row in list((pulled or {}).get("failed") or []) if isinstance(row, dict)
        ]
        cache = RealtimeCache(self.settings.pulsar_data_dir)
        edge = parse_ts(cutoff)
        walk_edge = start if start is not None else edge
        missing: list[str] = []
        ready: list[str] = []
        for symbol in symbols:
            packed = cache.load(sleeve.market_id, symbol, "1m") or {}
            visible = clip_execution_bars(
                list(packed.get("bars") or []),
                clock=clock,
                sleeve_id=sleeve.id,
            )
            usable = []
            for bar in visible:
                ts = parse_ts(getattr(bar, "ts", None))
                if ts is None or (walk_edge is not None and ts <= walk_edge):
                    continue
                usable.append(bar)
            if not usable:
                missing.append(symbol)
            else:
                ready.append(symbol)
        if not ready:
            return {
                "fills": [],
                "missing": missing or list(symbols),
                "walked": False,
                "had_ready": False,
                "pull_failed": pull_failed,
            }
        spec_blob = dict(freeze.get("spec") or {}) if isinstance(freeze.get("spec"), dict) else {}
        frozen_specs = [item for item in (load_spec(row) for row in (spec_blob.get("legs") or [])) if item]
        if not frozen_specs:
            spec = spec_by_id(factor_id)
            frozen_specs = [spec] if spec is not None else []
        if not frozen_specs:
            return {
                "fills": [],
                "missing": symbols,
                "walked": False,
                "had_ready": False,
                "pull_failed": pull_failed,
            }
        style = normalize_style(spec_blob.get("style") or ast.get("style"))
        costs = costs_for(sleeve)
        history_channel = "short_paper" if sleeve_key == SHORT_EQUITY_SLEEVE_ID else None
        # 有分钟可走时才对齐指针：首次把 last_replay 收到重放起点（默认冻结点），续跑接着走。
        # 全缺分钟时不改日线对照指针，也不假装走过。
        # 旧数据可能只有 done、没有 started：视为已开跑，不要重置指针。
        # 人选新起点已在外层 _reset_minute_replay 对齐；这里只处理首次开跑。
        mr = dict(spec_blob.get("minute_replay") or {}) if isinstance(spec_blob.get("minute_replay"), dict) else {}
        if not _minute_replay_started(freeze):
            mr = {
                "started": True,
                "done": False,
                "replay_from": start_iso,
                **{k: v for k, v in mr.items() if k not in {"started", "done", "replay_from"}},
            }
            spec_blob["minute_replay"] = mr
            self.db.update_sandbox_freeze_spec(aid, spec_blob)
            self.db.update_sandbox_replay(aid, start_iso, {})
            freeze = {**freeze, "spec": spec_blob, "last_replay_ts": start_iso, "pending": {}}
        elif _minute_replay_can_resume(freeze) and on_progress is not None:
            tip = _short_replay_ts(freeze.get("last_replay_ts"))
            on_progress("从上次重放点继续" + (f"（{tip}）" if tip else ""))
        saved_drop = _minute_replay_ids(freeze)
        if saved_drop is None:
            dropped = [
                str(row.get("id") or "")
                for row in orders
                if row.get("id")
                and _fill_after_cutoff(row, cutoff)
                and not minute_fill_is_next(row.get("signal_ts"), row.get("ts"))
            ]
        else:
            dropped = sorted(saved_drop)
        ban = set(dropped)
        counted = [row for row in orders if str(row.get("id") or "") not in ban]
        held = net_qty_by_symbol(counted)
        known = {
            _minute_fill_key(row.get("symbol"), row.get("side"), row.get("signal_ts"), row.get("ts"))
            for row in orders
        }
        notional = self._equity_for_orders(counted, sleeve.id, cutoff) * SLICE_PCT * size_mult(style)
        replay_cash = max(0.0, cash_from_orders(counted, float(self.settings.starting_cash)))
        screen = {"symbols": ready, "factor_id": factor_id, "sleeve_id": sleeve.id}
        pending_all = dict(freeze.get("pending") or {}) if isinstance(freeze.get("pending"), dict) else {}
        result = self._fill_screen_minutes(
            ast,
            sleeve,
            factor_id,
            frozen_specs,
            style,
            freeze,
            screen,
            held,
            pending_all,
            costs,
            history_channel,
            now=now,
            execution_minute=None,
            from_cutoff=True,
            require_clock_minute=False,
            known_fills=known,
            replay_notional=notional,
            available_cash=replay_cash,
        )
        if result.get("place_blocked"):
            # 名单里已有可走分钟时不算「全灭」；个别缺分钟或平仓卡住另说。
            return {
                "fills": list(result.get("fills") or []),
                "missing": missing,
                "walked": bool(result.get("walked_symbols")),
                "had_ready": True,
                "pull_failed": pull_failed,
            }
        mr = dict(spec_blob.get("minute_replay") or {}) if isinstance(spec_blob.get("minute_replay"), dict) else {}
        if not mr.get("replay_from"):
            mr["replay_from"] = start_iso
        mr.update({"started": True, "done": True, "dropped_ids": dropped})
        spec_blob["minute_replay"] = mr
        self.db.update_sandbox_freeze_spec(aid, spec_blob)
        self.db.update_sandbox_replay(aid, result.get("last_replay"), result.get("pending") or {})
        return {
            "fills": list(result.get("fills") or []),
            "missing": missing,
            "walked": True,
            "had_ready": True,
            "pull_failed": pull_failed,
        }

    def advance_second_sandbox(
        self,
        *,
        sleeve_ids: tuple[str, ...] | None = None,
        asteroid_id: str | None = None,
        now: datetime | None = None,
        execution_minute: datetime | str | None = None,
    ) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        board = self._promotion_board()
        specs = {spec.id: spec for spec in candidate_universe()}
        fills: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        walked: list[dict[str, Any]] = []
        wanted = {s.id for s in SLEEVES} if not sleeve_ids else set(sleeve_ids)
        if "us_equity" in wanted:
            wanted.add(SHORT_EQUITY_SLEEVE_ID)
        for ast in self.db.list_asteroids():
            if asteroid_id and ast["id"] != asteroid_id:
                continue
            if ast["sleeve_id"] not in wanted:
                continue
            row = self._fill_one_asteroid(
                ast,
                specs,
                board,
                requested=bool(asteroid_id),
                now=now,
                execution_minute=execution_minute,
            )
            fills.extend(row.get("fills") or [])
            skipped.extend(row.get("skipped") or [])
            if row.get("walked"):
                walked.append(row["walked"])
        fills.extend(self._apply_stops(wanted))
        reports = self._file_sandbox_reports(fills, walked=walked, skipped=skipped)
        for row in skipped:
            if isinstance(row, dict) and not row.get("name"):
                aid = str(row.get("asteroid_id") or "")
                ast = self.db.get_asteroid(aid) if aid else None
                if ast and ast.get("name"):
                    row["name"] = ast["name"]
                elif row.get("factor_id"):
                    spec = specs.get(str(row.get("factor_id")))
                    if spec is not None and getattr(spec, "name", None):
                        row["name"] = spec.name
        for row in walked:
            if isinstance(row, dict) and not row.get("name"):
                aid = str(row.get("asteroid_id") or "")
                ast = self.db.get_asteroid(aid) if aid else None
                if ast and ast.get("name"):
                    row["name"] = ast["name"]
                elif row.get("factor_id"):
                    spec = specs.get(str(row.get("factor_id")))
                    if spec is not None and getattr(spec, "name", None):
                        row["name"] = spec.name
        self._last_sandbox_skipped = [dict(row) for row in skipped if isinstance(row, dict)]
        return {
            "ok": True,
            "sandbox": "second",
            "venue_touched": False,
            "hard_stop": False,
            "fills": fills,
            "reports": [_public_result_report(row) for row in reports],
            "skipped": skipped,
            "walked": walked,
            "freeze_n": len(self.db.list_sandbox_freezes()),
        }

    def _signal_fills(self, records: list[Any]) -> list[dict[str, Any]]:
        """Walk frozen paper horses on the second sample. First sandbox stays data-only."""
        sleeves_in = {rec.sleeve_id for rec in records}
        return self.advance_second_sandbox(sleeve_ids=tuple(sleeves_in)).get("fills") or []

    def _fill_one_asteroid(
        self,
        ast: dict[str, Any],
        specs: dict[str, Any],
        board: dict[tuple[str, str], str],
        *,
        requested: bool = False,
        now: datetime | None = None,
        execution_minute: datetime | str | None = None,
    ) -> dict[str, Any]:
        empty: dict[str, Any] = {"fills": [], "skipped": [], "walked": None}
        sleeve = resolve_sleeve(ast["sleeve_id"])
        if sleeve is None:
            return empty
        legs = parse_legs(ast)
        if not legs:
            return empty
        style = normalize_style(ast.get("style"))
        paper_legs = [fid for fid in legs if board.get((fid, ast["sleeve_id"])) == "paper"]
        if not paper_legs:
            if requested:
                return {
                    "fills": [],
                    "skipped": [
                        {
                            "asteroid_id": ast["id"],
                            "sleeve_id": ast["sleeve_id"],
                            "factor_id": ast.get("factor_id"),
                            "reason": "not_paper",
                        }
                    ],
                    "walked": None,
                }
            return empty
        if style == "conservative" and len(paper_legs) != len(legs):
            return empty
        market = self.markets.get(sleeve.market_id)
        factor_id = paper_legs[0]
        probe = self._load_local_tape(sleeve.id, sleeve.symbol)
        if probe.get("qualified") is False:
            return {
                "fills": [],
                "skipped": [
                    {
                        "asteroid_id": ast["id"],
                        "sleeve_id": ast["sleeve_id"],
                        "symbol": sleeve.symbol,
                        "factor_id": factor_id,
                        "reason": "unqualified",
                        "reasons": list(probe.get("reasons") or []),
                        "file_report": False,
                    }
                ],
                "walked": None,
            }
        names = self._paper_symbols(ast["sleeve_id"], legs)
        freeze = self._ensure_sandbox_freeze(ast, paper_legs, specs, [sleeve.symbol])
        if freeze is None:
            skip = {
                "asteroid_id": ast["id"],
                "sleeve_id": ast["sleeve_id"],
                "factor_id": factor_id,
                "reason": "no_local_tape",
            }
            return {"fills": [], "skipped": [skip], "walked": None}
        frozen_specs = [load_spec(item) for item in (freeze.get("spec") or {}).get("legs") or []]
        frozen_specs = [item for item in frozen_specs if item is not None] or [
            specs[fid] for fid in paper_legs if fid in specs
        ]
        pending_all = freeze.get("pending") if isinstance(freeze.get("pending"), dict) else {}
        first_walk = freeze.get("last_replay_ts") is None
        orders = self._asteroid_orders(ast)
        held = net_qty_by_symbol(_without_dropped(orders, freeze))
        history_channel = "short_paper" if ast["sleeve_id"] == SHORT_EQUITY_SLEEVE_ID else None
        book = self.markets.book_for(sleeve.market_id, history_channel=history_channel)
        costs = costs_for(sleeve)
        from pulsar.markets.minute_screen import load_minute_screen

        screen = load_minute_screen(self.settings.pulsar_data_dir, sleeve.id, factor_id)
        if screen is not None:
            return self._fill_screen_minutes(
                ast,
                sleeve,
                factor_id,
                frozen_specs,
                style,
                freeze,
                screen,
                held,
                pending_all,
                costs,
                history_channel,
                now=now,
                execution_minute=execution_minute,
            )
        out: list[dict[str, Any]] = []

        next_pending: dict[str, Any] = dict(pending_all)
        freeze_replay = freeze.get("last_replay_ts")
        last_replay = freeze_replay
        spec_payload = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
        replay_ids = spec_payload.get("replay_snapshot_ids")
        if not isinstance(replay_ids, dict):
            replay_ids = None
        sample_n = 0
        snapshot_id = freeze.get("spec", {}).get("cutoff_snapshot_id") if isinstance(freeze.get("spec"), dict) else None
        loaded: list[tuple[str, dict[str, Any], list[Any]]] = []
        blocked_names: list[str] = []
        for symbol in names:
            packed = self._local_or_sandbox_bars(
                market,
                sleeve.id,
                symbol,
                snapshot_ids=replay_ids,
                conclusion_id=f"sandbox_walk_{ast['id']}",
            )
            if packed.get("qualified") is False:
                blocked_names.append(symbol)
                continue
            bars = list(packed.get("bars") or [])
            if not bars or bars[-1].close <= 0:
                continue
            loaded.append((symbol, packed, bars))
        if sleeve.id == "us_equity" and loaded and frozen_specs:
            from pulsar.research.picks import TOP_N, pick_mix_rows, pick_rows

            quotes = [
                {
                    "symbol": symbol,
                    "last": float(bars[-1].close),
                    "tape": packed.get("tape"),
                    "change_pct": 0.0,
                }
                for symbol, packed, bars in loaded
            ]
            bars_map = {symbol: bars for symbol, packed, bars in loaded}
            if len(frozen_specs) > 1:
                picked = pick_mix_rows(frozen_specs, quotes, bars_map, style, top_n=TOP_N)
            else:
                picked = pick_rows(frozen_specs[0], quotes, bars_map, top_n=TOP_N)
            pick_set = {str(row.get("symbol") or "") for row in picked if row.get("symbol")}
            for symbol, qty in held.items():
                if abs(float(qty or 0)) >= 1e-12:
                    pick_set.add(str(symbol))
            loaded = [item for item in loaded if item[0] in pick_set]
        name_n = max(1, len(loaded))
        strategy_cash = cash_from_orders(_without_dropped(orders, freeze), float(self.settings.starting_cash))
        avail_cash = max(0.0, min(float(book.cash), float(strategy_cash)))
        cash_cap = sleeve.id in {"us_equity", "us_equity_short", "crypto_spot"}
        for symbol, packed, bars in loaded:
            sample_n += len(second_sample(bars, freeze.get("cutoff_ts")))
            snapshot_id = packed.get("snapshot_id") or snapshot_id
            listed = (
                listed_from_for_symbol(symbol, data_dir=self.settings.pulsar_data_dir)
                if sleeve.id == "us_equity"
                else None
            )
            fill_verdict = classify_history(
                sleeve.id,
                symbol,
                bars,
                tape=str(packed.get("tape") or ""),
                listed_from=listed,
                as_of=bar_day(bars[-1]) if bars else None,
            )
            px = float(bars[-1].close)
            current = float(held.get(symbol) or 0.0)
            if sleeve.id == "us_equity":
                odd = flatten_us_equity_odd_lot(current)
                if odd is not None:
                    odd_side, odd_qty = odd
                    before_out = len(out)
                    if self._place_urgent_fill(
                        ast=ast,
                        sleeve=sleeve,
                        factor_id=factor_id,
                        symbol=symbol,
                        side=odd_side,
                        quantity=odd_qty,
                        packed=packed,
                        bars=bars,
                        costs=costs,
                        history_channel=history_channel,
                        out=out,
                        reason="odd_lot",
                    ):
                        held[symbol] = 0.0
                        current = 0.0
                        for rec in out[before_out:]:
                            rec_px = float(rec.get("price") or px)
                            rec_qty = float(rec.get("quantity") or 0.0)
                            if rec.get("side") == "buy":
                                avail_cash = max(0.0, avail_cash - rec_px * rec_qty)
                            else:
                                avail_cash += rec_px * rec_qty
                        avail_cash = max(0.0, min(float(book.cash), avail_cash))
            if not allows_paper_fill(ast["sleeve_id"], fill_verdict):
                continue
            notional = book.equity() * SLICE_PCT * size_mult(style)
            equity_max_notional = max(0.0, float(book.equity())) * float(
                limits_from_settings(self.settings)["equity"].max_notional_pct
            )
            if sleeve.id in {"us_equity", "us_equity_short"}:
                unit = affordable_lot_qty(
                    sleeve.id,
                    notional,
                    px,
                    available_cash=avail_cash,
                    max_order_notional=equity_max_notional,
                )
            else:
                unit = lot_qty(
                    sleeve.id,
                    max(sleeve.min_qty, notional / name_n / px),
                )

            def _signal(prefix: list[Any], _specs=frozen_specs, _style=style) -> float:
                signs = [
                    float(tradable_sign(latest_raw_signal(spec, prefix), sleeve.asset_class))
                    for spec in _specs
                ]
                return float(combine_raw(signs, _style))

            intents, waiting, replay_ts = walk_intents(
                bars,
                symbol=symbol,
                cutoff=freeze.get("cutoff_ts"),
                last_replay=freeze_replay,
                pending=pending_all.get(symbol),
                signal_fn=_signal,
                asset_class=sleeve.asset_class,
                costs=costs,
                current_qty=current,
                unit=unit,
                tape=str(packed.get("tape") or ""),
                available_cash=avail_cash,
                cash_cap=cash_cap,
            )
            last_replay = replay_ts or last_replay
            next_pending[symbol] = waiting
            for intent in intents:
                slice_unit = min(unit, intent.quantity) if unit > 0 else intent.quantity
                for step in order_slices(intent.quantity, slice_unit):
                    placed = self.operator.place(
                        sleeve.market_id,
                        Order(
                            symbol=symbol,
                            side=intent.side,
                            quantity=step,
                            factor_id=factor_id,
                            asteroid_id=ast["id"],
                        ),
                        live_enabled=False,
                        grokbot_scope="local",
                        quote=intent.quote,
                        history_channel=history_channel,
                    )
                    if not placed.get("ok"):
                        break
                    fill = placed.get("fill") or {}
                    fill_px = float(fill.get("price") or intent.quote.price or 0.0)
                    fill_fee = float(fill.get("fee") or 0.0)
                    if intent.side == "buy":
                        avail_cash = max(0.0, avail_cash - (step * fill_px + fill_fee))
                    else:
                        avail_cash += max(0.0, step * fill_px - fill_fee)
                    out.append(
                        {
                            "factor_id": factor_id,
                            "sleeve_id": ast["sleeve_id"],
                            "asteroid_id": ast["id"],
                            "symbol": symbol,
                            "side": intent.side,
                            "quantity": step,
                            "signal": intent.signal,
                            "price": fill.get("price"),
                            "tape": fill.get("tape"),
                            "sandbox": "second",
                            "delay_bars": fill.get("delay_bars"),
                            "slippage_bps": fill.get("slippage_bps"),
                            "mid_price": fill.get("mid_price"),
                            "snapshot_id": packed.get("snapshot_id"),
                            "reason": intent.reason,
                        }
                    )
                    held[symbol] = current + step if intent.side == "buy" else current - step
                    current = float(held.get(symbol) or 0.0)
        self.db.update_sandbox_replay(ast["id"], last_replay, next_pending)
        wanted = {symbol for symbol, _, _ in loaded}
        for symbol, current in list(held.items()):
            if symbol in wanted or abs(float(current or 0.0)) < 1e-12:
                continue
            self._flatten_off_screen(
                ast=ast,
                sleeve=sleeve,
                factor_id=factor_id,
                symbol=symbol,
                current=float(current),
                costs=costs,
                history_channel=history_channel,
                out=out,
                held_maps=(held,),
            )
        skipped: list[dict[str, Any]] = []
        unqualified_block = bool(blocked_names and not loaded and not out)
        if unqualified_block:
            skipped.append(
                {
                    "asteroid_id": ast["id"],
                    "sleeve_id": ast["sleeve_id"],
                    "factor_id": factor_id,
                    "reason": "unqualified",
                    "symbols": blocked_names[:8],
                    "file_report": False,
                }
            )
        elif sample_n == 0 and not out:
            skipped.append(
                {
                    "asteroid_id": ast["id"],
                    "sleeve_id": ast["sleeve_id"],
                    "factor_id": factor_id,
                    "reason": "no_new_bars",
                    "cutoff_ts": freeze.get("cutoff_ts"),
                    "second_sample_n": 0,
                    "as_of": last_replay,
                    "file_report": first_walk,
                }
            )
        walked = {
            "asteroid_id": ast["id"],
            "sleeve_id": ast["sleeve_id"],
            "factor_id": factor_id,
            "cutoff_ts": freeze.get("cutoff_ts"),
            "second_sample_n": sample_n,
            "snapshot_id": snapshot_id,
            "reason": skipped[0]["reason"] if skipped else None,
            "file_report": False if unqualified_block else (first_walk or bool(out)),
        }
        return {"fills": out, "skipped": skipped, "walked": walked}

    def _fill_screen_minutes(
        self,
        ast: dict[str, Any],
        sleeve: Any,
        factor_id: str,
        frozen_specs: list[Any],
        style: str,
        freeze: dict[str, Any],
        screen: dict[str, Any],
        held: dict[str, float],
        pending_all: dict[str, Any],
        costs: Any,
        history_channel: str | None,
        *,
        now: datetime | None,
        execution_minute: datetime | str | None,
        from_cutoff: bool = False,
        require_clock_minute: bool = True,
        known_fills: set[tuple[str, str, str, str]] | None = None,
        replay_notional: float | None = None,
        available_cash: float | None = None,
    ) -> dict[str, Any]:
        """对照这份初筛名单上已收完的 1 分钟。缺了就不退回日线开新仓。

        名单外还有净仓的，走收口，不并进可新开集合。
        from_cutoff 按分钟成交口径走：首次从冻结时点起，续跑接着 last_replay_ts，
        不拿日线对照的旧指针当起点（由调用方在开跑时把指针对齐到冻结点）。
        数量按信号那根的收盘定，更晚一根的收盘不参加这一笔。
        """

        from pulsar.markets.minute_screen import _names
        from pulsar.markets.realtime_cache import RealtimeCache
        from pulsar.research.execution_clock import (
            clip_execution_bars,
            has_clock_minute,
            minute_fill_can_book,
            minute_fill_is_next,
            resolve_execution_clock,
        )

        clock = resolve_execution_clock(execution_minute, now)
        names = _names(list(screen.get("symbols") or []))
        cache = RealtimeCache(self.settings.pulsar_data_dir)
        out: list[dict[str, Any]] = []
        last_replay = freeze.get("last_replay_ts")
        edge = parse_ts(freeze.get("cutoff_ts"))
        cursor = parse_ts(last_replay) if from_cutoff else None
        continuing = bool(
            from_cutoff and cursor is not None and edge is not None and cursor > edge
        )
        if from_cutoff:
            freeze_replay = last_replay or freeze.get("cutoff_ts")
        else:
            freeze_replay = last_replay
        next_pending: dict[str, Any] = {} if (from_cutoff and not continuing) else dict(pending_all)
        seen_fills = known_fills or set()
        walked_symbols: list[str] = []
        place_blocked = False
        held_by_name = _held_by_screen_name(held)
        counted = _without_dropped(self._asteroid_orders(ast), freeze)
        if replay_notional is not None:
            notional = replay_notional
        else:
            notional = (
                self._equity_for_orders(counted, sleeve.id, freeze.get("cutoff_ts"))
                * SLICE_PCT
                * size_mult(style)
            )
        book = self.markets.book_for(sleeve.market_id, history_channel=history_channel)
        if available_cash is not None:
            avail_cash = max(0.0, float(available_cash))
        else:
            strategy_cash = cash_from_orders(counted, float(self.settings.starting_cash))
            avail_cash = max(0.0, min(float(book.cash), float(strategy_cash)))
        equity_max_notional = max(0.0, float(book.equity())) * float(
            limits_from_settings(self.settings)["equity"].max_notional_pct
        )
        cash_cap = sleeve.id in {"us_equity", "us_equity_short", "crypto_spot"}
        for symbol in names:
            if sleeve.id != "crypto_spot":
                research = self._load_local_tape(sleeve.id, symbol)
                research_bars = list(research.get("bars") or [])
                if research.get("qualified") is False or not research_bars:
                    continue
                listed = (
                    listed_from_for_symbol(symbol, data_dir=self.settings.pulsar_data_dir)
                    if sleeve.id == "us_equity"
                    else None
                )
                verdict = classify_history(
                    sleeve.id,
                    symbol,
                    research_bars,
                    tape=str(research.get("tape") or ""),
                    listed_from=listed,
                    as_of=bar_day(research_bars[-1]),
                )
                if not allows_paper_fill(ast["sleeve_id"], verdict):
                    continue
            packed = cache.load(sleeve.market_id, symbol, "1m")
            visible = clip_execution_bars(
                list((packed or {}).get("bars") or []),
                clock=clock,
                sleeve_id=sleeve.id,
            )
            if not visible:
                continue
            if require_clock_minute and not has_clock_minute(visible, clock):
                continue
            px = float(visible[-1].close)
            if px <= 0:
                continue
            current = float(held_by_name.get(symbol) or 0.0)
            if sleeve.id in {"us_equity", "us_equity_short"}:
                unit = affordable_lot_qty(
                    sleeve.id,
                    notional,
                    px,
                    available_cash=avail_cash,
                    max_order_notional=equity_max_notional,
                )
            else:
                unit = lot_qty(sleeve.id, max(sleeve.min_qty, notional / max(1, len(names)) / px))
            unit_fn = None
            if from_cutoff:
                unit_fn = partial(
                    _minute_unit,
                    sleeve=sleeve,
                    notional=notional,
                    names=max(1, len(names)),
                    available_cash=avail_cash,
                    max_order_notional=equity_max_notional,
                )

            def _signal(prefix: list[Any], _specs=frozen_specs, _style=style) -> float:
                signs = [
                    float(tradable_sign(latest_raw_signal(spec, prefix), sleeve.asset_class))
                    for spec in _specs
                ]
                return float(combine_raw(signs, _style))

            walked_symbols.append(symbol)
            intents, waiting, replay_ts = walk_intents(
                visible,
                symbol=symbol,
                cutoff=freeze.get("cutoff_ts"),
                last_replay=freeze_replay,
                pending=None if (from_cutoff and not continuing) else pending_all.get(symbol),
                signal_fn=_signal,
                asset_class=sleeve.asset_class,
                costs=costs,
                current_qty=current,
                unit=unit,
                unit_fn=unit_fn,
                tape=str((packed or {}).get("tape") or ""),
                accept_fill=lambda signal_ts, fill_ts: minute_fill_is_next(signal_ts, fill_ts),
                accept_book=lambda side, size, quote, bar: minute_fill_can_book(
                    sleeve.id,
                    side,
                    size,
                    size,
                    quote,
                    bar,
                    costs,
                ),
                available_cash=avail_cash,
                cash_cap=cash_cap,
            )
            next_pending[symbol] = waiting
            last_replay = replay_ts or last_replay
            for intent in intents:
                fill_key = _minute_fill_key(
                    symbol,
                    intent.side,
                    intent.quote.signal_ts,
                    intent.quote.fill_ts,
                )
                if fill_key in seen_fills:
                    continue
                slice_unit = intent.quantity if (from_cutoff or unit <= 0) else min(unit, intent.quantity)
                for step in order_slices(intent.quantity, slice_unit):
                    placed = self.operator.place(
                        sleeve.market_id,
                        Order(
                            symbol=symbol,
                            side=intent.side,
                            quantity=step,
                            factor_id=factor_id,
                            asteroid_id=ast["id"],
                        ),
                        live_enabled=False,
                        grokbot_scope="local",
                        quote=intent.quote,
                        history_channel=history_channel,
                    )
                    if not placed.get("ok"):
                        place_blocked = True
                        break
                    fill = placed.get("fill") or {}
                    fill_px = float(fill.get("price") or intent.quote.price or 0.0)
                    fill_fee = float(fill.get("fee") or 0.0)
                    if intent.side == "buy":
                        avail_cash = max(0.0, avail_cash - (step * fill_px + fill_fee))
                    else:
                        avail_cash += max(0.0, step * fill_px - fill_fee)
                    out.append(
                        {
                            "factor_id": factor_id,
                            "sleeve_id": ast["sleeve_id"],
                            "asteroid_id": ast["id"],
                            "symbol": symbol,
                            "side": intent.side,
                            "quantity": step,
                            "signal": intent.signal,
                            "price": fill.get("price"),
                            "tape": fill.get("tape"),
                            "sandbox": "second",
                            "delay_bars": fill.get("delay_bars"),
                            "slippage_bps": fill.get("slippage_bps"),
                            "mid_price": fill.get("mid_price"),
                            "signal_ts": fill.get("signal_ts"),
                            "ts": fill.get("ts"),
                            "reason": intent.reason,
                        }
                    )
                    held_by_name[symbol] = current + step if intent.side == "buy" else current - step
                    held[symbol] = held_by_name[symbol]
                    current = float(held_by_name.get(symbol) or 0.0)
        screen_set = set(names)
        for symbol, current in list(held_by_name.items()):
            if symbol in screen_set or abs(float(current or 0.0)) < 1e-12:
                continue
            if not self._flatten_off_screen(
                ast=ast,
                sleeve=sleeve,
                factor_id=factor_id,
                symbol=symbol,
                current=float(current),
                costs=costs,
                history_channel=history_channel,
                out=out,
                held_maps=(held, held_by_name),
                cache=cache,
                clock=clock,
            ):
                place_blocked = True
                break
        if not from_cutoff:
            self.db.update_sandbox_replay(ast["id"], last_replay, next_pending)
        skipped: list[dict[str, Any]] = []
        if not out:
            skipped.append(
                {
                    "asteroid_id": ast["id"],
                    "sleeve_id": ast["sleeve_id"],
                    "factor_id": factor_id,
                    "reason": "no_minute",
                    "cutoff_ts": freeze.get("cutoff_ts"),
                    "as_of": last_replay,
                    "file_report": False,
                }
            )
        walked = {
            "asteroid_id": ast["id"],
            "sleeve_id": ast["sleeve_id"],
            "factor_id": factor_id,
            "cutoff_ts": freeze.get("cutoff_ts"),
            "second_sample_n": 0,
            "snapshot_id": None,
            "reason": skipped[0]["reason"] if skipped else None,
            "file_report": bool(out),
        }
        return {
            "fills": out,
            "skipped": skipped,
            "walked": walked,
            "walked_symbols": walked_symbols,
            "place_blocked": place_blocked,
            "last_replay": last_replay,
            "pending": next_pending,
        }

    def _place_urgent_fill(
        self,
        *,
        ast: dict[str, Any],
        sleeve: Any,
        factor_id: str,
        symbol: str,
        side: str,
        quantity: float,
        packed: dict[str, Any],
        bars: list[Any],
        costs: Any,
        history_channel: str | None,
        out: list[dict[str, Any]],
        reason: str,
    ) -> bool:
        """紧急平仓/收口下单。日线与分钟共用。"""

        quote = quote_fill(
            side,
            bars[-1],
            quantity,
            costs,
            urgent=True,
            tape=str(packed.get("tape") or ""),
        )
        placed = self.operator.place(
            sleeve.market_id,
            Order(
                symbol=symbol,
                side=side,
                quantity=quantity,
                factor_id=factor_id,
                asteroid_id=ast["id"],
            ),
            live_enabled=False,
            grokbot_scope="local",
            quote=quote,
            urgent=True,
            history_channel=history_channel,
        )
        if not placed.get("ok"):
            return False
        fill = placed.get("fill") or {}
        out.append(
            {
                "factor_id": factor_id,
                "sleeve_id": ast["sleeve_id"],
                "asteroid_id": ast["id"],
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "signal": 0,
                "price": fill.get("price"),
                "tape": fill.get("tape"),
                "sandbox": "second",
                "reason": reason,
            }
        )
        return True

    def _flatten_off_screen(
        self,
        *,
        ast: dict[str, Any],
        sleeve: Any,
        factor_id: str,
        symbol: str,
        current: float,
        costs: Any,
        history_channel: str | None,
        out: list[dict[str, Any]],
        held_maps: tuple[dict[str, float], ...],
        packed: dict[str, Any] | None = None,
        bars: list[Any] | None = None,
        cache: Any = None,
        clock: datetime | None = None,
    ) -> bool:
        """名单外净仓减到平：odd_lot → plan_fill(0) → order_slices。

        日线直接用研究日线；分钟可先日线，没有再按 cache/clock 回退到已收完分钟。
        """

        qty = float(current)
        use_packed = dict(packed or {})
        use_bars = list(bars or [])
        if not use_bars or float(getattr(use_bars[-1], "close", 0) or 0) <= 0:
            use_packed = self._load_local_tape(sleeve.id, symbol)
            use_bars = list(use_packed.get("bars") or [])
        if (not use_bars or float(getattr(use_bars[-1], "close", 0) or 0) <= 0) and cache is not None and clock is not None:
            from pulsar.research.execution_clock import clip_execution_bars

            minute = cache.load(sleeve.market_id, symbol, "1m") or {}
            use_bars = clip_execution_bars(
                list(minute.get("bars") or []),
                clock=clock,
                sleeve_id=sleeve.id,
            )
            if use_bars:
                use_packed = minute
        if not use_bars or float(getattr(use_bars[-1], "close", 0) or 0) <= 0:
            return True

        def _set_qty(value: float) -> None:
            for row in held_maps:
                row[symbol] = value

        if sleeve.id == "us_equity":
            odd = flatten_us_equity_odd_lot(qty)
            if odd is not None:
                odd_side, odd_qty = odd
                if not self._place_urgent_fill(
                    ast=ast,
                    sleeve=sleeve,
                    factor_id=factor_id,
                    symbol=symbol,
                    side=odd_side,
                    quantity=odd_qty,
                    packed=use_packed,
                    bars=use_bars,
                    costs=costs,
                    history_channel=history_channel,
                    out=out,
                    reason="odd_lot",
                ):
                    return False
                _set_qty(0.0)
                return True
        unit = max(float(getattr(sleeve, "min_qty", 0) or 0), abs(qty))
        planned = plan_fill(0, qty, unit)
        if planned is None:
            return True
        side, size = planned
        for step in order_slices(size, unit):
            if not self._place_urgent_fill(
                ast=ast,
                sleeve=sleeve,
                factor_id=factor_id,
                symbol=symbol,
                side=side,
                quantity=step,
                packed=use_packed,
                bars=use_bars,
                costs=costs,
                history_channel=history_channel,
                out=out,
                reason="not_in_picks",
            ):
                return False
            qty = qty - step if side == "sell" else qty + step
            _set_qty(qty)
        return True

    def _ensure_sandbox_freeze(
        self,
        ast: dict[str, Any],
        paper_legs: list[str],
        specs: dict[str, Any],
        names: list[str],
    ) -> dict[str, Any] | None:
        existing = self.db.get_sandbox_freeze(ast["id"])
        if existing:
            return existing
        sleeve = SLEEVE_BY_ID.get(ast["sleeve_id"])
        if sleeve is None:
            return None
        market = self.markets.get(sleeve.market_id)
        symbol = names[0] if names else sleeve.symbol
        tf = quote_timeframe(sleeve.id)
        packed = self._local_or_sandbox_bars(
            market,
            sleeve.id,
            symbol,
            conclusion_id=f"sandbox_freeze_{ast['id']}",
        )
        bars = list(packed.get("bars") or [])
        if not bars:
            return None
        data_dir = self.settings.pulsar_data_dir
        as_ofs: list[str] = []
        prev = None
        if data_dir is not None:
            as_ofs = ResearchSnapshotStore(data_dir).as_ofs_for(
                symbol=symbol,
                timeframe=tf,
                venue=sleeve.market_id,
            )
            prev = first_extend_previous(
                data_dir,
                venue=sleeve.market_id,
                symbol=symbol,
                timeframe=tf,
            )
        cutoff = research_freeze_cutoff(
            bars,
            snapshot_as_ofs=as_ofs,
            extend_previous_as_of=prev,
        )
        if not cutoff:
            return None
        payload = {
            "legs": [dump_spec(specs[fid]) for fid in paper_legs if fid in specs],
            "style": normalize_style(ast.get("style")),
            "tape": packed.get("tape") or getattr(market, "tape_source", "synthetic"),
        }
        return self.db.upsert_sandbox_freeze(ast["id"], paper_legs[0], sleeve.id, payload, cutoff)

    def _load_local_tape(self, sleeve_id: str, symbol: str) -> dict[str, Any]:
        """Research archive only. US equity and MES are daily; BTCUSDT is hourly.

        Does not read the realtime short cache. Does not switch to watchlist hourly
        just because that file exists.
        """

        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        data_dir = self.settings.pulsar_data_dir
        if sleeve is None or data_dir is None:
            return {"bars": []}
        from pulsar.markets.qualify import read_research_archive

        archive = read_research_archive(
            data_dir, sleeve.market_id, symbol, quote_timeframe(sleeve_id)
        )
        if archive["state"] == "missing":
            return {"bars": []}
        if archive["state"] != "ok":
            return {
                "bars": [],
                "qualified": False,
                "reasons": list(archive.get("reasons") or []),
                "tape": archive.get("tape"),
                "snapshot_id": None,
            }
        return {
            "bars": list(archive["bars"]),
            "tape": archive.get("tape") or "stored",
            "qualified": True,
            "snapshot_id": None,
        }

    def _local_or_sandbox_bars(
        self,
        market: Any,
        sleeve_id: str,
        symbol: str,
        *,
        snapshot_id: str | None = None,
        snapshot_ids: dict[str, str] | None = None,
        conclusion_id: str | None = None,
    ) -> dict[str, Any]:
        local = self._load_local_tape(sleeve_id, symbol)
        if local.get("qualified") is False:
            return local
        if local.get("bars"):
            return local
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        data_dir = self.settings.pulsar_data_dir
        tape_root = (
            Path(data_dir) / "tapes" / sleeve.market_id
            if data_dir is not None and sleeve is not None
            else None
        )
        if tape_root is not None and tape_root.is_dir():
            return {"bars": []}
        return self._sandbox_bar_pack(
            market,
            sleeve_id,
            symbol,
            snapshot_id=snapshot_id,
            snapshot_ids=snapshot_ids,
            conclusion_id=conclusion_id,
        )

    def _sandbox_bar_pack(
        self,
        market: Any,
        sleeve_id: str,
        symbol: str,
        *,
        snapshot_id: str | None = None,
        snapshot_ids: dict[str, str] | None = None,
        conclusion_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            return load_research_bars(
                self.settings.pulsar_data_dir,
                market,
                symbol,
                sleeve_id=sleeve_id,
                snapshot_id=snapshot_id,
                snapshot_ids=snapshot_ids,
                conclusion_id=conclusion_id,
            )
        except Exception:  # noqa: BLE001
            return {"bars": [], "snapshot_id": snapshot_id}

    def _file_sandbox_reports(
        self,
        fills: list[dict[str, Any]],
        *,
        walked: list[dict[str, Any]] | None = None,
        skipped: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in fills:
            aid = str(row.get("asteroid_id") or "")
            if not aid:
                continue
            grouped.setdefault(aid, []).append(row)
        filed: list[dict[str, Any]] = []
        seen: set[str] = set()
        for aid, rows in grouped.items():
            report = self._file_one_sandbox_report(
                aid,
                sleeve_id=str(rows[0].get("sleeve_id") or ""),
                factor_id=str(rows[0].get("factor_id") or aid),
                snapshot_id=rows[0].get("snapshot_id"),
                mark=_mark_price(rows),
                extra={"sandbox": "second"},
            )
            if report:
                filed.append(report)
            seen.add(aid)
        for item in list(skipped or []) + list(walked or []):
            aid = str(item.get("asteroid_id") or "")
            if not aid or aid in seen or item.get("file_report") is False:
                continue
            extra = {
                "sandbox": "second",
                "second_sample_n": item.get("second_sample_n"),
                "cutoff_ts": item.get("cutoff_ts"),
                "skip_reason": item.get("reason"),
            }
            reasons = [str(item["reason"])] if item.get("reason") else None
            report = self._file_one_sandbox_report(
                aid,
                sleeve_id=str(item.get("sleeve_id") or ""),
                factor_id=str(item.get("factor_id") or aid),
                snapshot_id=item.get("snapshot_id"),
                mark=None,
                extra=extra,
                reasons=reasons,
            )
            if report:
                filed.append(report)
            seen.add(aid)
        return filed

    def _file_one_sandbox_report(
        self,
        asteroid_id: str,
        *,
        sleeve_id: str,
        factor_id: str,
        snapshot_id: object,
        mark: float | None,
        extra: dict[str, Any] | None = None,
        reasons: list[str] | None = None,
    ) -> dict[str, Any] | None:
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        book = self.markets.book_for(sleeve.market_id) if sleeve else None
        orders = self.db.fetchall(
            """SELECT side, quantity, price, fee, ts, sandbox FROM orders
               WHERE asteroid_id = ? ORDER BY ts ASC""",
            (asteroid_id,),
        )
        metrics = metrics_from_orders(
            orders or [],
            starting_cash=float(book.starting_cash) if book else 10_000.0,
            last_mark=mark,
            snapshot_id=str(snapshot_id) if snapshot_id else None,
        )
        packet = dict(metrics.get("packet") or {})
        packet.update(extra or {})
        metrics["packet"] = packet
        return self._file_result_report(
            metrics,
            strategy_id=str(factor_id or asteroid_id),
            sleeve_id=sleeve_id,
            reasons=reasons,
        )

    def _freeze_second_sample_n(self, freeze: dict[str, Any]) -> int:
        sleeve = SLEEVE_BY_ID.get(str(freeze.get("sleeve_id") or ""))
        if sleeve is None:
            return 0
        bars = list(self._load_local_tape(sleeve.id, sleeve.symbol).get("bars") or [])
        if not bars:
            return 0
        return len(second_sample(bars, freeze.get("cutoff_ts")))

    def _asteroid_sandbox(self, row: dict[str, Any], symbol: str | None) -> dict[str, Any]:
        freeze = self.db.get_sandbox_freeze(row["id"])
        following = bool(self._rsi_clock_started)
        if freeze is None:
            return {
                "first": "行情通道，只拉K线，不下单",
                "second": "冻住策略后的模拟实盘：延迟、滑点、佣金",
                "frozen": False,
                "auto_follow": following,
            }
        sleeve = SLEEVE_BY_ID.get(row["sleeve_id"])
        sample_n = self._freeze_second_sample_n(freeze)
        tape = "synthetic"
        if sleeve and symbol:
            local = self._load_local_tape(sleeve.id, symbol)
            bars = list(local.get("bars") or [])
            tape = str(local.get("tape") or "stored") if bars else "synthetic"
        public = self._freeze_public_row(freeze, row, sample_n)
        public.update(
            {
                "first": "行情通道，只拉K线，不下单",
                "second": "冻住策略后的模拟实盘：延迟、滑点、佣金",
                "frozen": True,
                "tape": tape,
                "auto_follow": following,
            }
        )
        return public

    def _paper_symbols(self, sleeve_id: str, legs: list[str]) -> list[str]:
        _ = legs
        sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
        if sleeve is None:
            return []
        from pulsar.research.picking import local_picking_names

        return local_picking_names(
            sleeve.id,
            self.settings.pulsar_data_dir,
            primary=sleeve.symbol,
        )

    def _classify_symbol(self, sleeve_id: str, symbol: str, bars: list[Any] | None = None, tape: str | None = None):
        sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
        sid = sleeve.id if sleeve else sleeve_id
        limit = research_bar_limit(sid)
        use = list(bars or [])
        used_tape = str(tape or "")
        if sleeve is not None:
            try:
                market = self.markets.get(sleeve.market_id)
                fetched = list(
                    market.candles(symbol, timeframe=quote_timeframe(sid), limit=limit) or []
                )
                if fetched:
                    use = fetched
                    used_tape = str(getattr(market, "tape_source", used_tape) or used_tape)
            except Exception:  # noqa: BLE001
                pass
        listed = listed_from_for_symbol(symbol, data_dir=self.settings.pulsar_data_dir) if sid == "us_equity" else None
        as_of = bar_day(use[-1]) if use else None
        return classify_history(
            sid,
            symbol,
            use,
            tape=used_tape,
            pull_limit=limit,
            listed_from=listed,
            as_of=as_of,
        )

    def _apply_stops(self, sleeves: set[str]) -> list[dict[str, Any]]:
        from pulsar.markets.minute_screen import load_minute_screen

        fills: list[dict[str, Any]] = []
        for ast in self.db.list_asteroids():
            if ast["sleeve_id"] not in sleeves:
                continue
            sleeve = resolve_sleeve(ast["sleeve_id"])
            if sleeve is None:
                continue
            orders = self._asteroid_orders(ast)
            if book_is_synthetic(orders):
                continue
            sl, tp = resolve_stops(ast.get("style"), ast.get("stop_loss_pct"), ast.get("take_profit_pct"))
            legs = parse_legs(ast)
            factor_id = legs[0] if legs else ast["factor_id"]
            screen = load_minute_screen(
                self.settings.pulsar_data_dir,
                sleeve.id,
                str(factor_id),
            )
            if screen is not None:
                continue
            history_channel = "short_paper" if ast["sleeve_id"] == SHORT_EQUITY_SLEEVE_ID else None
            by_symbol: dict[str, list[dict[str, Any]]] = {}
            for row in orders:
                symbol = str(row.get("symbol") or sleeve.symbol)
                by_symbol.setdefault(symbol, []).append(row)
            for symbol, rows in by_symbol.items():
                book = attribute_orders(rows)
                qty = float(book.get("quantity") or 0)
                avg = float(book.get("avg_price") or 0)
                if abs(qty) < 1e-12 or avg <= 0:
                    continue
                packed = self._load_local_tape(sleeve.id, symbol)
                bars = list(packed.get("bars") or [])
                if not bars or bars[-1].close <= 0:
                    continue
                mark = float(bars[-1].close)
                if hit_stop(avg, float(mark), qty, sl, tp) is None:
                    continue
                price = float(mark)
                unit = max(
                    sleeve.min_qty,
                    (
                        self.markets.book_for(sleeve.market_id, history_channel=history_channel).equity()
                        * SLICE_PCT
                    )
                    / price,
                )
                planned = plan_fill(0, qty, unit)
                if planned is None:
                    continue
                side, size = planned
                costs = costs_for(sleeve)
                for step in order_slices(size, unit):
                    quote = quote_fill(
                        side,
                        bars[-1],
                        step,
                        costs,
                        urgent=True,
                        tape=str(packed.get("tape") or ""),
                    )
                    placed = self.operator.place(
                        sleeve.market_id,
                        Order(
                            symbol=symbol,
                            side=side,
                            quantity=step,
                            factor_id=factor_id,
                            asteroid_id=ast["id"],
                            reduce_only=True,
                        ),
                        live_enabled=False,
                        grokbot_scope="local",
                        quote=quote,
                        urgent=True,
                        history_channel=history_channel,
                    )
                    if not placed.get("ok"):
                        break
                    fill = placed.get("fill") or {}
                    fills.append(
                        {
                            "factor_id": factor_id,
                            "sleeve_id": ast["sleeve_id"],
                            "asteroid_id": ast["id"],
                            "symbol": symbol,
                            "side": side,
                            "quantity": step,
                            "signal": 0,
                            "price": fill.get("price"),
                            "tape": fill.get("tape"),
                            "sandbox": "second",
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
        unfinished = str(session.get("pending") or "").strip()
        session_goal = session.get("goal") if isinstance(session.get("goal"), dict) else self.db.get_chat_goal(sid)
        chosen = (model or session.get("model") or "").strip()
        use_rules = (self.settings.pulsar_chat_backend or "auto").strip().lower() == "rules" or chosen == "rules"
        # 准许/继续后的系统 kickoff：目标已 running 且能认出重工具 → 直走规则，不进 LLM 核对环。
        # 普通人随口说重跑仍走下方 LLM，核对闸不削弱。
        if (
            not use_rules
            and "开始跑目标" in text
            and isinstance(session_goal, dict)
            and str(session_goal.get("status") or "") == "running"
            and self._goal_work_tool(session_goal)
        ):
            use_rules = True
        endpoint = None if use_rules else resolve_llm_ref(self.settings, chosen or None)
        active_ref = (
            format_model_ref(endpoint.provider, endpoint.model)
            if endpoint is not None
            else (chosen or "rules")
        )
        active_model = active_ref
        budget_info = model_context_budget(active_model, self.settings)
        budget = int(budget_info["budget_chars"])
        budget_tokens = int(budget_info["budget_tokens"])
        budget_model = str(budget_info["model"])
        sum_ep, sum_tier = (
            resolve_tier_endpoint(self.settings, "fast", fallback_ref=active_ref)
            if (not use_rules and endpoint is not None and chat_ready(endpoint.base_url))
            else (None, "default")
        )

        def _record_summarizer_usage(usage: dict[str, int]) -> None:
            if sum_ep is None or int(usage.get("total_tokens") or 0) <= 0:
                return
            self.db.audit(
                "llm",
                "usage",
                {
                    "provider": sum_ep.provider,
                    "model": sum_ep.model,
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                    "role": "summarizer",
                    "tier": sum_tier,
                },
            )

        summarizer = (
            make_llm_summarizer(sum_ep, on_usage=_record_summarizer_usage)
            if (sum_ep is not None and chat_ready(sum_ep.base_url))
            else None
        )
        prev_active_ref = getattr(self, "_chat_active_model_ref", None)
        self._chat_active_model_ref = active_ref if endpoint is not None else None
        try:
            prior = str(session.get("summary") or "")
            prior_until = int(session.get("summary_until") or 0)
            pending = self.db.list_messages_after(sid, prior_until)
            fold_tracker = FoldTracker(
                self.db,
                session_id=sid,
                asteroid_id=asteroid_id,
            )

            summary, until, history = fold_history(
                pending,
                prior,
                prior_until,
                budget_chars=budget,
                summarizer=summarizer,
                on_fold=fold_tracker.on_fold,
            )
            if summary != prior or until != prior_until:
                self.db.set_chat_summary(sid, summary, until)
                self._write_session_diary(
                    sid,
                    kind="context_fold",
                    title=str(session.get("title") or "会话要点"),
                    summary=summary,
                )
            memories = self.db.list_pulse_memories(12)
            self._chat_session_id = sid
            prior_assistant = ""
            for item in reversed(pending):
                if item.get("role") == "assistant":
                    prior_assistant = str(item.get("content") or "")
                    break
            self.harvest_coaching(text, prior_assistant)
            self.db.add_chat_message(sid, "user", text)
            if (session.get("title") or "新对话") == "新对话":
                title = " ".join(text.strip().split())[:24] or "新对话"
                self.db.patch_chat_session(sid, title=title)
            locked_cutoff = self.locked_as_of(session_id=sid, goal=session_goal)
            recalled_memories = recall_cross_session(
                self.memory_index,
                query=text,
                current_session_id=sid,
                sleeve_id=sleeve_from_asteroid_id(asteroid_id),
                as_of=locked_cutoff,
                regime_fn=self._current_regime_tag,
                champion_fn=self._current_champion_id,
                limit=4,
            )
            def _persist(event: dict[str, Any]) -> dict[str, Any]:
                if event.get("type") != "done":
                    return event
                result = dict(event.get("result") or {})
                result["session_id"] = sid
                tightened = result.pop("context_summary", None)
                tightened_until = int(result.pop("context_until", until) or 0)
                if isinstance(tightened, str) and (tightened != summary or tightened_until != until):
                    self.db.set_chat_summary(sid, tightened, tightened_until)
                self.db.add_chat_message(
                    sid,
                    "assistant",
                    str(result.get("reply") or ""),
                    tool=result.get("tool"),
                    data=self._persist_assistant_message_data(result.get("tool"), result),
                )
                extra = dict(result.get("context")) if isinstance(result.get("context"), dict) else {}
                extra.setdefault("model", budget_model)
                extra.setdefault("budget_tokens", budget_tokens)
                extra.setdefault("recalled_n", len(recalled_memories))
                merged_compacted = bool(extra.get("compacted") or fold_tracker.compacted)
                merged_flushed = max(int(extra.get("flushed_n") or 0), fold_tracker.flushed_n)
                extra["compacted"] = merged_compacted
                extra["flushed_n"] = merged_flushed
                if merged_compacted and not extra.get("notice_zh"):
                    extra["notice_zh"] = compaction_notice(True, merged_flushed)
                result["context"] = self._context_meter(sid, extra)
                result.setdefault("recalled_n", int(extra.get("recalled_n") or 0))
                result["goal"] = self.goal_public(sid)
                result["session_goal"] = result["goal"]
                if str(result["context"].get("pressure") or "") in {"tight", "full"}:
                    self._write_session_diary(
                        sid,
                        kind="context_pressure",
                        title=str(session.get("title") or "会话要点"),
                        summary=summary or str(result.get("reply") or ""),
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
                    saw_done = False
                    for event in PulseAgent(self, endpoint, usage_role="pulse", usage_tier="default").converse_events(
                        text,
                        asteroid_id,
                        history=history,
                        memories=memories,
                        coaching=self.db.list_coaching(status="pinned", limit=PINNED_CAP),
                        summary=summary,
                        summary_until=until,
                        unfinished=unfinished,
                        goal=session_goal,
                        session_id=sid,
                        pre_compacted=fold_tracker.compacted,
                        pre_flushed_n=fold_tracker.flushed_n,
                        summarizer=summarizer,
                        recalled_memories=recalled_memories,
                        locked_as_of=locked_cutoff,
                    ):
                        persisted = _persist(event)
                        if persisted.get("type") == "done":
                            saw_done = True
                        yield persisted
                    if saw_done and unfinished:
                        self.db.set_chat_pending(sid, None)
                    snap = self.goal_public(sid)
                    if snap is not None:
                        yield {"type": "goal", **snap}
                    return
                except Exception as exc:  # noqa: BLE001
                    # LLM 路径已起：连不上或跑不动都停住，不回退本地规则。
                    self._keep_unfinished(sid, text)
                    note = _pulse_failure(exc, str(endpoint.base_url or ""), api_key=str(endpoint.api_key or ""))
                    paused = self._pause_running_goal_on_stall(sid, exc)
                    if paused and paused.get("ok"):
                        note = f"{note}\n目标已暂停，点继续或说继续"
                        snap = self.goal_public(sid)
                        if snap is not None:
                            yield {"type": "goal", **snap}
                    yield {"type": "fail", "text": note}
                    yield _persist(
                        {
                            "type": "done",
                            "result": {
                                "tool": "",
                                "reply": note,
                                "data": paused if paused and paused.get("ok") else None,
                                "model": endpoint.label,
                                "trace": [{"kind": "thought", "text": note}],
                            },
                        }
                    )
                    return
            for event in self._rule_chat_events(text, asteroid_id):
                yield _persist(event)
            snap = self.goal_public(sid)
            if snap is not None:
                yield {"type": "goal", **snap}
        finally:
            self._chat_active_model_ref = prev_active_ref

    def pulse_dispatch(
        self,
        name: str,
        args: dict[str, Any],
        user_text: str,
        asteroid_id: str | None,
        on_progress: Any = None,
    ) -> dict[str, Any]:
        args = args or {}
        target = str(args.get("asteroid_id") or asteroid_id or "")
        if getattr(self, "_in_worker", False) and name in WORKER_DENY:
            return {"ok": False, "reason": "worker_forbidden", "tool": name}
        blocked = self._reject_if_goal_blocks(name)
        if blocked is not None:
            return blocked
        if name == "propose_goal":
            resources = args.get("resources") if isinstance(args.get("resources"), dict) else None
            return self.propose_goal(
                str(args.get("text") or args.get("goal") or user_text or ""),
                checklist=args.get("checklist") if isinstance(args.get("checklist"), list) else None,
                resources=resources,
                replay_from=args.get("replay_from"),
                start_ts=args.get("start_ts"),
            )
        if name == "grant_goal":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            # 蒙眼重放禁止默认 freeze：未显式带起点 → grant_goal 拒 need_start。
            return self.grant_goal(
                replay_from=args.get("replay_from"),
                start_ts=args.get("start_ts"),
            )
        if name == "pause_goal":
            return self.pause_goal(
                checkpoint=args.get("checkpoint") if isinstance(args.get("checkpoint"), dict) else None,
                reason=str(args.get("reason") or "") or None,
            )
        if name == "resume_goal":
            return self.resume_goal()
        if name == "clear_goal":
            return self.clear_goal()
        if name == "goal_status":
            return self.goal_status()
        if name == "overview":
            ov = self.overview()
            starting = float(self.settings.starting_cash)
            accounts = []
            for row in ov.get("accounts") or []:
                equity = row.get("equity")
                net = None
                if equity is not None:
                    try:
                        net = float(equity) - starting
                    except (TypeError, ValueError):
                        net = None
                accounts.append(
                    {
                        "sleeve_id": row.get("sleeve_id") or row.get("market_id"),
                        "equity": equity,
                        "cash": row.get("cash"),
                        "net_pnl": net,
                    }
                )
            books = []
            for row in ((ov.get("sandbox") or {}).get("freezes") or [])[:12]:
                books.append(
                    {
                        "name": row.get("name"),
                        "sleeve_id": row.get("sleeve_id"),
                        "asteroid_id": row.get("asteroid_id"),
                        "cash": row.get("cash"),
                        "net_pnl": row.get("net_pnl"),
                        "unrealized_pnl": row.get("unrealized_pnl"),
                        "realized_pnl": row.get("realized_pnl"),
                    }
                )
            return {
                "live_enabled": ov.get("live_enabled"),
                "kill": ov.get("kill"),
                "accounts": accounts,
                "sandbox_books": books,
                "paper": sum(1 for row in ov.get("board") or [] if row.get("state") == "paper"),
                "pinned": [row.get("name") for row in board_packs(ov.get("asteroids")) if row.get("pinned")],
                "assembly_limits": ov.get("assembly_limits"),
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
                    for row in board_packs(self.list_asteroids())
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
        if name == "diagnose_tape":
            return self.diagnose_tape(
                symbol=str(args.get("symbol") or "") or None,
                sleeve_id=str(args.get("sleeve_id") or "") or None,
            )
        if name == "warehouse_audit":
            return self.warehouse_audit(
                sleeve_id=str(args.get("sleeve_id") or "") or None,
            )
        if name == "maintain_warehouse":
            raw_syms = args.get("symbols")
            syms_m: list[str] | None = None
            if isinstance(raw_syms, (list, tuple)):
                syms_m = [str(s).strip().upper() for s in raw_syms if str(s).strip()]
            elif isinstance(raw_syms, str) and raw_syms.strip():
                syms_m = [s.strip().upper() for s in raw_syms.split(",") if s.strip()]
            limit_raw = args.get("limit_symbols")
            try:
                limit_val = int(limit_raw) if limit_raw is not None and str(limit_raw) != "" else 20
            except (TypeError, ValueError):
                limit_val = 20
            return self.maintain_warehouse(
                action=str(args.get("action") or ""),
                sleeve_id=str(args.get("sleeve_id") or "") or None,
                symbols=syms_m,
                limit_symbols=limit_val,
            )
        if name == "extend_us_equity_daily":
            limit_raw = args.get("limit")
            try:
                limit = int(limit_raw) if limit_raw is not None and str(limit_raw) != "" else None
            except (TypeError, ValueError):
                limit = None
            freeze = args.get("freeze")
            return self.extend_us_equity_daily(
                as_of=str(args.get("as_of") or "") or None,
                end=str(args.get("end") or "") or None,
                limit=limit,
                freeze=True if freeze is None else bool(freeze),
            )
        if name == "extend_mes_daily":
            freeze = args.get("freeze")
            return self.extend_mes_daily(
                as_of=str(args.get("as_of") or "") or None,
                end=str(args.get("end") or "") or None,
                freeze=True if freeze is None else bool(freeze),
            )
        if name == "extend_btcusdt_hourly":
            freeze = args.get("freeze")
            return self.extend_btcusdt_hourly(
                as_of=str(args.get("as_of") or "") or None,
                end=str(args.get("end") or "") or None,
                freeze=True if freeze is None else bool(freeze),
            )
        if name == "start_quote_stream":
            return self.start_quote_stream()
        if name == "stop_quote_stream":
            return self.stop_quote_stream()
        if name == "quote_stream_status":
            return self.quote_stream_status()
        if name in {"membership_as_of", "tape_coverage", "gaps_tail", "snapshot_get", "sputnik_context"}:
            if args.get("live_pull") or args.get("backfill") or args.get("full_pull"):
                from pulsar.datawarehouse import refuse_write

                return refuse_write()
            if name == "membership_as_of":
                eff_as_of = clamp_as_of(
                    str(args.get("as_of") or "") or None,
                    locked_cutoff=self.locked_as_of(),
                )
                return self.membership_as_of(
                    str(args.get("sleeve_id") or "us_equity"),
                    eff_as_of,
                )
            if name == "tape_coverage":
                return self.tape_coverage(str(args.get("sleeve_id") or "us_equity"))
            if name == "gaps_tail":
                try:
                    limit = int(args.get("limit") or 6)
                except (TypeError, ValueError):
                    limit = 6
                return self.gaps_tail(str(args.get("sleeve_id") or "us_equity"), limit)
            if name == "sputnik_context":
                try:
                    limit = int(args.get("limit") or 6)
                except (TypeError, ValueError):
                    limit = 6
                eff_as_of = clamp_as_of(
                    str(args.get("as_of") or "") or None,
                    locked_cutoff=self.locked_as_of(),
                )
                return self.sputnik_context(
                    str(args.get("sleeve_id") or "us_equity"),
                    str(args.get("symbol") or "") or None,
                    eff_as_of,
                    limit=limit,
                )
            return self.snapshot_get(str(args.get("snapshot_id") or ""))
        if name == "start_research":
            result = self.research(asteroid_id=target or None, place_fills=False)
            detail = result[0].get("detail") if result else {}
            return {
                "ok": bool(result and result[0].get("ok")),
                "paper": len((detail or {}).get("paper") or []),
                "rejected": len((detail or {}).get("rejected") or []),
                "fills": (detail or {}).get("fills") or [],
            }
        if name == "advance_second_sandbox":
            return self.advance_second_sandbox(
                asteroid_id=target or None,
                sleeve_ids=(str(args.get("sleeve_id")),) if str(args.get("sleeve_id") or "") in SLEEVE_BY_ID else None,
            )
        if name == "replay_frozen_execution":
            sid = str(args.get("sleeve_id") or "").strip()
            return self.replay_frozen_execution(
                asteroid_id=target or None,
                sleeve_id=sid or None,
                on_progress=on_progress,
            )
        if name == "monitor_decay":
            return self.monitor_decay()
        if name == "run_family_season":
            sid = str(args.get("sleeve_id") or "").strip()
            sleeves = (sid,) if sid in SLEEVE_BY_ID else None
            result = self.run_family_season(sleeve_ids=sleeves)
            detail = result[0].get("detail") if result else {}
            return {
                "ok": True,
                "kind": "season",
                "champions": (detail or {}).get("champions"),
                "matches": (detail or {}).get("matches") or [],
                "paper": (detail or {}).get("paper") or [],
                "rejected": (detail or {}).get("rejected") or [],
                "source_gaps": (detail or {}).get("source_gaps") or [],
                "honesty": (detail or {}).get("honesty") or (result[0].get("honesty") if result else None),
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
        if name == "read_knowledge":
            return self.read_knowledge(
                sleeve_id=str(args.get("sleeve_id") or "") or None,
                asteroid_id=str(args.get("asteroid_id") or "") or target,
            )
        if name == "search_archive":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            return self.search_archive(
                asteroid_id=str(args.get("asteroid_id") or "") or None,
                factor_id=str(args.get("factor_id") or "") or None,
                sleeve_id=str(args.get("sleeve_id") or "") or None,
                reason=str(args.get("reason") or "") or None,
                backtest_id=str(args.get("backtest_id") or "") or None,
                q=str(args.get("q") or args.get("query") or "") or None,
                as_of=eff_as_of,
                symbol=str(args.get("symbol") or "") or None,
            )
        if name == "explore_alpha_dsl":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            return self.explore_alpha_dsl(
                sleeve_id=str(args.get("sleeve_id") or ""),
                expr=str(args.get("expr") or ""),
                hypothesis=str(args.get("hypothesis") or ""),
                symbol=str(args.get("symbol") or "") or None,
                entry=float(args["entry"]) if args.get("entry") is not None else 0.5,
                exit=float(args["exit"]) if args.get("exit") is not None else 0.0,
                zscore_window=int(args["zscore_window"]) if args.get("zscore_window") is not None else 60,
                hold=bool(args["hold"]) if args.get("hold") is not None else True,
                as_of=eff_as_of,
                dsr_min=float(args["dsr_min"]) if args.get("dsr_min") is not None else 0.95,
            )
        if name == "screen_universe_alpha":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            raw_syms = args.get("symbols")
            syms_s: list[str] | None = None
            if isinstance(raw_syms, (list, tuple)):
                syms_s = [str(s).strip().upper() for s in raw_syms if str(s).strip()]
            elif isinstance(raw_syms, str) and raw_syms.strip():
                syms_s = [s.strip().upper() for s in raw_syms.split(",") if s.strip()]
            return self.screen_universe_alpha(
                sleeve_id=str(args.get("sleeve_id") or ""),
                expr=str(args.get("expr") or ""),
                hypothesis=str(args.get("hypothesis") or ""),
                sample_size=int(args["sample_size"]) if args.get("sample_size") is not None else 15,
                mode=str(args.get("mode") or "stratified"),
                symbols=syms_s,
                exclude_watchlist=bool(args.get("exclude_watchlist") or False),
                entry=float(args["entry"]) if args.get("entry") is not None else 0.5,
                exit=float(args["exit"]) if args.get("exit") is not None else 0.0,
                zscore_window=int(args["zscore_window"]) if args.get("zscore_window") is not None else 60,
                hold=bool(args["hold"]) if args.get("hold") is not None else True,
                as_of=eff_as_of,
                dsr_min=float(args["dsr_min"]) if args.get("dsr_min") is not None else 0.95,
            )
        if name == "propose_dsl_freeze":
            return self.propose_dsl_freeze(
                experiment_id=str(args.get("experiment_id") or ""),
                name=str(args.get("name") or ""),
                hypothesis=str(args.get("hypothesis") or ""),
            )
        if name == "explore_cross_sectional":
            from pulsar.services.dsl_explore import normalize_max_symbols

            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            return self.explore_cross_sectional(
                sleeve_id=str(args.get("sleeve_id") or ""),
                expr=str(args.get("expr") or ""),
                hypothesis=str(args.get("hypothesis") or ""),
                as_of=eff_as_of,
                rebalance_every=int(args["rebalance_every"]) if args.get("rebalance_every") is not None else None,
                top_q=float(args["top_q"]) if args.get("top_q") is not None else 0.20,
                hold_q=float(args["hold_q"]) if args.get("hold_q") is not None else 0.35,
                weight_mode=str(args.get("weight_mode") or "equal"),
                max_symbols=normalize_max_symbols(args.get("max_symbols")),
                dsr_min=float(args["dsr_min"]) if args.get("dsr_min") is not None else 0.95,
            )
        if name == "portfolio_risk_summary":
            return self.portfolio_risk_summary(
                sleeve_id=str(args.get("sleeve_id") or ""),
                style=str(args["style"]) if args.get("style") is not None else None,
                use_user_preferences=bool(args.get("use_user_preferences") or False),
            )
        if name == "run_research_loop":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            rl_kwargs: dict[str, Any] = {
                "sleeve_id": str(args.get("sleeve_id") or ""),
                "eval_mode": str(args.get("eval_mode") or "auto"),
                "max_experiments": int(args["max_experiments"]) if args.get("max_experiments") is not None else 8,
                "max_generations": int(args["max_generations"]) if args.get("max_generations") is not None else 3,
                "as_of": eff_as_of,
                "run_id": str(args.get("run_id") or "") or None,
                "resume": bool(args.get("resume") or False),
                "use_user_preferences": bool(args.get("use_user_preferences") or False),
                "on_progress": on_progress,
            }
            if args.get("style") is not None:
                rl_kwargs["style"] = str(args["style"])
            return self.run_research_loop(**rl_kwargs)
        if name == "train_rolling_model":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            raw_feats = args.get("feature_exprs")
            feats = (
                [str(x) for x in raw_feats]
                if isinstance(raw_feats, (list, tuple))
                else ([str(raw_feats)] if raw_feats else [])
            )
            ml_kwargs: dict[str, Any] = {
                "sleeve_id": str(args.get("sleeve_id") or ""),
                "feature_exprs": feats,
                "model_type": str(args.get("model_type") or "ridge"),
                "eval_mode": str(args.get("eval_mode") or "auto"),
                "hypothesis": str(args.get("hypothesis") or ""),
                "symbol": str(args.get("symbol") or "") or None,
                "as_of": eff_as_of,
            }
            for key, caster in (
                ("label_horizon", int),
                ("purge_bars", int),
                ("embargo_bars", int),
                ("min_train_bars", int),
                ("test_bars", int),
                ("rebalance_every", int),
                ("sample_size", int),
                ("top_q", float),
                ("hold_q", float),
                ("dsr_min", float),
                ("rolling_mode", str),
                ("weight_mode", str),
                ("sample_mode", str),
            ):
                if args.get(key) is not None:
                    ml_kwargs[key] = caster(args[key])
            from pulsar.services.dsl_explore import normalize_max_symbols

            norm_max_syms = normalize_max_symbols(args.get("max_symbols"))
            if norm_max_syms is not None:
                ml_kwargs["max_symbols"] = norm_max_syms
            raw_ml_syms = args.get("symbols")
            if isinstance(raw_ml_syms, (list, tuple)):
                cleaned_ml_syms = [str(s).strip().upper() for s in raw_ml_syms if str(s).strip()]
                if cleaned_ml_syms:
                    ml_kwargs["symbols"] = cleaned_ml_syms
            elif isinstance(raw_ml_syms, str) and raw_ml_syms.strip():
                cleaned_ml_syms = [s.strip().upper() for s in raw_ml_syms.split(",") if s.strip()]
                if cleaned_ml_syms:
                    ml_kwargs["symbols"] = cleaned_ml_syms
            if args.get("exclude_watchlist") is not None:
                ml_kwargs["exclude_watchlist"] = bool(args["exclude_watchlist"])
            return self.train_rolling_model(**ml_kwargs)
        if name == "mine_literature_hypotheses":
            eff_as_of = clamp_as_of(
                str(args.get("as_of") or "") or None,
                locked_cutoff=self.locked_as_of(),
            )
            lit_kwargs: dict[str, Any] = {
                "query": str(args.get("query") or ""),
                "sleeve_id": str(args.get("sleeve_id") or "crypto_spot"),
                "eval_mode": str(args.get("eval_mode") or "auto"),
                "as_of": eff_as_of,
                "run_loop": bool(args.get("run_loop") or False),
                "max_experiments": int(args["max_experiments"]) if args.get("max_experiments") is not None else 4,
            }
            if args.get("categories") is not None:
                raw_cats = args.get("categories")
                if isinstance(raw_cats, (list, tuple)):
                    lit_kwargs["categories"] = tuple(str(c) for c in raw_cats if str(c).strip())
            if args.get("limit") is not None:
                lit_kwargs["limit"] = int(args["limit"])
            raw_abs = args.get("local_abstracts")
            if raw_abs is not None:
                if isinstance(raw_abs, (list, tuple)):
                    lit_kwargs["local_abstracts"] = list(raw_abs)
                elif isinstance(raw_abs, dict):
                    lit_kwargs["local_abstracts"] = [raw_abs]
                elif isinstance(raw_abs, str):
                    if raw_abs.strip():
                        lit_kwargs["local_abstracts"] = [raw_abs]
                else:
                    return {
                        "ok": False,
                        "reason": "invalid_local_abstracts",
                        "detail": "local_abstracts 必须为摘要列表、单篇摘要对象或非空文本。",
                        "promotion_eligible": False,
                        "placed_fills": False,
                    }
            if args.get("arxiv_xml") is not None:
                lit_kwargs["arxiv_xml"] = str(args["arxiv_xml"])
            return self.mine_literature_hypotheses(**lit_kwargs)
        if name == "run_agent_evals":
            return self.run_agent_evals(
                suites=args.get("suites"),
                layer=str(args.get("layer") or "kernel"),
                persist=bool(args["persist"]) if args.get("persist") is not None else True,
            )
        if name == "oms_execution_status":
            return self.oms_execution_status(
                str(args.get("sleeve_id") or "crypto_spot"),
                limit=int(args.get("limit") or 40),
            )
        if name == "reconcile_and_slippage_check":
            return self.reconcile_and_slippage_check(
                str(args.get("sleeve_id") or "crypto_spot"),
                window_fills=int(args.get("window_fills") or 50),
                trip_kill_on_critical=False,
            )
        if name == "canary_readiness_check":
            sid = str(args.get("sleeve_id") or "").strip() or None
            pct = (
                float(args["canary_alloc_pct"])
                if args.get("canary_alloc_pct") is not None
                else 0.02
            )
            return self.canary_readiness_check(sid, canary_alloc_pct=pct)
        if name == "forget":
            return self.forget(args.get("memory_id"))
        if name == "propose_coaching":
            return self.propose_coaching(
                str(args.get("kind") or "process"),
                str(args.get("body") or args.get("text") or ""),
            )
        if name == "pin_coaching":
            return self.pin_coaching(args.get("coaching_id") or args.get("id"))
        if name == "retire_coaching":
            return self.retire_coaching(args.get("coaching_id") or args.get("id"))
        if name == "read_path":
            return read_path(self.settings.pulsar_data_dir, str(args.get("path") or ""))
        if name == "write_workspace":
            return write_workspace(
                self.settings.pulsar_data_dir,
                str(args.get("path") or ""),
                str(args.get("content") or args.get("text") or ""),
                allowed=self.has_capability("workspace_write"),
            )
        if name == "edit_workspace":
            return edit_workspace(
                self.settings.pulsar_data_dir,
                str(args.get("path") or ""),
                str(args.get("old") or args.get("old_string") or ""),
                str(args.get("new") or args.get("new_string") or ""),
                allowed=self.has_capability("workspace_write"),
            )
        if name == "grep_workspace":
            zone = "repo" if str(args.get("zone") or "") == "repo" else "workspace"
            return grep_paths(
                self.settings.pulsar_data_dir,
                str(args.get("pattern") or args.get("query") or ""),
                str(args.get("glob") or "*"),
                zone,
            )
        if name == "run_shell":
            return run_shell(
                self.settings.pulsar_data_dir,
                str(args.get("command") or args.get("cmd") or ""),
                shell_ok=self.has_capability("shell"),
                network_ok=self.has_capability("network"),
            )
        if name == "web_search":
            return web_search(
                str(args.get("query") or args.get("q") or ""),
                allowed=self.has_capability("network"),
            )
        if name == "web_fetch":
            return web_fetch(str(args.get("url") or ""), allowed=self.has_capability("network"))
        if name == "write_repo":
            return write_repo(
                str(args.get("path") or ""),
                str(args.get("content") or args.get("text") or ""),
                allowed=self.has_capability("repo_patch"),
            )
        if name == "ask_user":
            question = " ".join(str(args.get("question") or args.get("prompt") or "").split())
            if not question:
                return {"ok": False, "reason": "empty_question"}
            return {"ok": True, "ask_user": True, "question": question[:800]}
        if name == "audit_honesty":
            return self.audit_honesty(
                asteroid_id=str(args.get("asteroid_id") or "") or None,
                sleeve_id=str(args.get("sleeve_id") or "") or None,
            )
        if name == "propose_capabilities":
            return self.propose_capabilities(list(args.get("scopes") or []))
        if name == "grant_capabilities":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.grant_capabilities(str(args.get("grant_id") or "") or None, args.get("scopes"))
        if name == "add_watch":
            return self.add_watch(
                str(args.get("sleeve_id") or "") or None,
                str(args.get("symbol") or ""),
            )
        if name == "remove_watch":
            return self.remove_watch(str(args.get("sleeve_id") or ""), str(args.get("symbol") or ""))
        if name == "propose_self_improve":
            return self.propose_self_improve(
                str(args.get("mode") or "global"),
                args.get("sleeve_id"),
                on_progress=on_progress,
            )
        if name == "grant_self_improve":
            sid = str(args.get("stage_id") or "")
            if not sid:
                latest = self.db.last_self_improve_stage("proposed") or self.db.last_self_improve_stage("granted")
                sid = str((latest or {}).get("id") or "")
            scopes = args.get("scopes")
            if not sid:
                return {"ok": False, "reason": "no_stage"}
            return self.grant_and_run_self_improve(sid, scopes, on_progress=on_progress)
        if name == "self_improve_briefing":
            return self.self_improve_public(args.get("stage_id"))
        if name == "propose_sandbox_reset":
            return self.propose_sandbox_reset(
                sleeve_id=str(args.get("sleeve_id") or "") or None,
                asteroid_id=str(args.get("asteroid_id") or "") or None,
                reason=str(args.get("reason") or ""),
            )
        if name == "grant_sandbox_reset":
            if getattr(self, "_in_worker", False):
                return {"ok": False, "reason": "worker_forbidden", "tool": name}
            return self.grant_sandbox_reset(
                proposal_id=str(args.get("proposal_id") or args.get("id") or "") or None,
                user_text=user_text,
                confirmed=False,
                origin="pulse",
            )
        if name == "spawn_worker":
            return run_worker(
                self,
                str(args.get("kind") or "verify"),
                str(args.get("goal") or args.get("task") or user_text),
                target or None,
                tier=str(args.get("tier") or "auto"),
                parent_model=getattr(self, "_chat_active_model_ref", None),
            )
        if name == "verify_page":
            return verify_page(
                str(args.get("url") or ""),
                network_ok=self.has_capability("network"),
                expect=str(args.get("expect") or "") or None,
            )
        if name == "read_image":
            attach = args.get("attach")
            return read_image(
                self.settings.pulsar_data_dir,
                str(args.get("path") or ""),
                attach=bool(attach) if attach is not None else False,
            )
        if name == "propose_plugin":
            return self.propose_plugin(
                str(args.get("name") or ""),
                str(args.get("command") or args.get("path") or ""),
                str(args.get("note") or "") or None,
            )
        if name == "grant_plugin":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.grant_plugin(str(args.get("plugin_id") or args.get("id") or ""))
        if name == "plugin_call":
            return self.plugin_call(str(args.get("plugin_id") or args.get("id") or ""), args.get("payload"))
        if name == "propose_external":
            return self.propose_external(
                str(args.get("name") or ""),
                str(args.get("kind") or ""),
                str(args.get("entry") or args.get("url") or args.get("command") or ""),
                description=str(args.get("description") or "") or None,
                permission=str(args.get("permission") or "") or None,
                note=str(args.get("note") or "") or None,
            )
        if name == "grant_external":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.grant_external(
                str(args.get("external_id") or args.get("id") or "") or None,
                str(args.get("name") or "") or None,
            )
        if name == "external_call":
            return self.external_call(
                str(args.get("external_id") or args.get("name") or args.get("id") or ""),
                args.get("payload") if "payload" in args else args.get("arguments"),
            )
        if name == "list_catalog":
            return self.list_catalog()
        if name == "propose_horse":
            return self.propose_horse(
                str(args.get("name") or args.get("id") or ""),
                str(args.get("kind") or ""),
                args.get("params") if isinstance(args.get("params"), dict) else {},
                str(args.get("source") or ""),
                str(args.get("note") or args.get("description") or "") or None,
                str(args.get("formula_text") or args.get("formula") or "") or None,
            )
        if name == "grant_horse":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.grant_horse(str(args.get("horse_id") or args.get("id") or ""))
        if name == "dust_cloud":
            return self.dust_public()
        if name == "compose_dust":
            return self.compose_dust(
                str(args.get("text") or user_text or ""),
                str(args.get("sleeve_id") or "") or None,
            )
        if name == "fetch_dust_link":
            return self.fetch_dust_link(
                str(args.get("url") or user_text or ""),
                str(args.get("sleeve_id") or parse_sleeve(user_text) or ""),
            )
        if name == "complete_dust":
            return self.complete_dust(
                str(args.get("dust_id") or args.get("id") or ""),
                str(args.get("text") or ""),
                str(args.get("source") or "") or None,
            )
        if name == "permit_dust":
            if not user_said_grant(user_text) and "准许" not in str(user_text or ""):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.permit_dust(str(args.get("dust_id") or args.get("id") or ""))
        if name == "request_dust_promote":
            return self.request_dust_promote(
                str(args.get("dust_id") or args.get("id") or ""),
                str(args.get("origin") or "pulse"),
            )
        if name == "confirm_dust_promote":
            return self.confirm_dust_promote(str(args.get("dust_id") or args.get("id") or ""))
        if name == "cancel_dust_promote":
            return self.cancel_dust_promote(str(args.get("dust_id") or args.get("id") or ""))
        if name == "list_pending_asteroids":
            return self.list_pending_asteroids()
        if name == "confirm_asteroids":
            ids = args.get("asteroid_ids") or args.get("ids") or []
            if isinstance(ids, str):
                ids = [ids]
            return self.confirm_asteroids(list(ids))
        if name == "assembly_limits_status":
            return self.assembly_limits_status()
        if name == "propose_assembly_limit":
            to_raw = args.get("to") if args.get("to") is not None else args.get("to_value")
            try:
                to_value = int(to_raw) if to_raw is not None and str(to_raw) != "" else None
            except (TypeError, ValueError):
                to_value = None
            return self.propose_assembly_limit(
                str(args.get("key") or args.get("limit_key") or ""),
                to_value,
                reason=str(args.get("reason") or "") or None,
                limit_id=str(args.get("limit_id") or args.get("id") or "") or None,
            )
        if name == "grant_assembly_limit":
            if not user_said_grant(user_text):
                return {"ok": False, "reason": "grant_requires_explicit_user_request"}
            return self.grant_assembly_limit(str(args.get("limit_id") or args.get("id") or "") or None)
        if name == "reject_assembly_limit":
            return self.reject_assembly_limit(str(args.get("limit_id") or args.get("id") or "") or None)
        if name == "retire_asteroid":
            return self.retire_asteroid(
                str(args.get("asteroid_id") or "") or None,
                str(args.get("name") or "") or None,
                user_text,
            )
        if self.external_tools.is_granted_name(name):
            if getattr(self, "_in_worker", False):
                return {"ok": False, "reason": "worker_forbidden", "tool": name}
            payload = args.get("payload") if isinstance(args.get("payload"), dict) else args
            return self.external_call(name, payload)
        return {"ok": False, "reason": "unknown_tool", "tool": name}

    def _keep_unfinished(self, session_id: str, text: str) -> None:
        """LLM 路径停住时记下这句。已经有未完成的，后来的失败不覆盖。"""

        clean = text.strip()
        if not clean:
            return
        row = self.db.get_chat_session(session_id)
        if row is None or str(row.get("pending") or "").strip():
            return
        self.db.set_chat_pending(session_id, clean)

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

    def distill_session(
        self,
        session_id: str,
        *,
        summarizer: Any = None,
        min_messages: int = 4,
    ) -> dict[str, Any]:
        """将历史会话沉淀为一条结构化 session_note 写入 HybridMemoryIndex（不进晋升）。"""
        return distill_chat_session(
            self.db,
            session_id,
            memory_index=self.memory_index,
            summarizer=summarizer,
            regime_fn=lambda sid, sym=None: self._current_regime_tag(sid, symbol=sym),
            champion_fn=self._current_champion_id,
            min_messages=min_messages,
        )

    def create_session(self, title: str | None = None, model: str | None = None) -> dict[str, Any]:
        prev_rows = self.db.list_chat_sessions(limit=1)
        form = self._llm_public()
        chosen = (model or form.get("active_ref") or form.get("model") or "rules").strip() or "rules"
        row = self.db.create_chat_session("ses_" + uuid.uuid4().hex[:12], title or "新对话", chosen)
        if prev_rows:
            prev_id = str(prev_rows[0].get("id") or "")
            if prev_id and prev_id != row["id"]:
                try:
                    self.distill_session(prev_id)
                except Exception:  # noqa: BLE001
                    pass
        return {"ok": True, "session": row, "messages": []}

    def list_sessions(self, q: str | None = None) -> dict[str, Any]:
        needle = " ".join(str(q or "").split())
        sessions = self.db.search_chat_sessions(needle, 80) if needle else self.db.list_chat_sessions()
        return {
            "sessions": sessions,
            "memories": self.db.list_pulse_memories(12),
            "coaching": [coaching_public(row) for row in self.db.list_coaching(limit=80)],
            "capabilities": self.capability_status(),
        }

    def get_session(self, session_id: str) -> dict[str, Any]:
        row = self.db.get_chat_session(session_id)
        if row is None:
            return {"ok": False, "reason": "unknown_session"}
        return {
            "ok": True,
            "session": row,
            "session_goal": self.goal_public(session_id),
            "messages": self.db.list_chat_messages(session_id),
            "memories": self.db.list_pulse_memories(12),
            "coaching": [coaching_public(item) for item in self.db.list_coaching(limit=80)],
            "capabilities": self.capability_status(),
            "context": self._context_meter(session_id),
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

    def end_session(self, session_id: str) -> dict[str, Any]:
        row = self.db.get_chat_session(session_id)
        if row is None:
            return {"ok": False, "reason": "unknown_session"}
        summary = str(row.get("summary") or "").strip()
        if not summary:
            bits = []
            for item in self.db.list_chat_messages(session_id, limit=12):
                text = str(item.get("content") or "").strip()
                if text:
                    bits.append(text[:240])
            summary = " ".join(bits)
        draft = reflux_session(
            self.settings.pulsar_data_dir,
            self.db,
            session_id=session_id,
            title=str(row.get("title") or "会话结束"),
            summary=summary,
        )
        return {"ok": True, "session_id": session_id, "reflux": draft}

    def delete_session(self, session_id: str) -> dict[str, Any]:
        ended = self.end_session(session_id)
        if not ended.get("ok"):
            return ended
        if not self.db.delete_chat_session(session_id):
            return {"ok": False, "reason": "unknown_session"}
        return {"ok": True, "session_id": session_id}

    def _write_session_diary(
        self,
        session_id: str,
        *,
        kind: str,
        title: str,
        summary: str,
    ) -> dict[str, Any]:
        try:
            return append_diary_note(
                self.settings.pulsar_data_dir,
                session_id=session_id,
                title=title,
                summary=summary,
                kind=kind,
            )
        except OSError:
            return {}

    def remember(self, title: str, body: str) -> dict[str, Any]:
        text = (body or "").strip()
        if not text:
            return {"ok": False, "reason": "empty_memory"}
        if is_kernel_slogan(text):
            return {"ok": False, "reason": "kernel_slogan"}
        heading = (title or text[:24]).strip() or "记忆"
        row = self.db.add_pulse_memory(heading[:80], text[:2000])
        coached = self.db.add_coaching(
            "preference",
            text[:2000],
            status="pinned",
            source_session_id=self._chat_session_id,
        )
        self.memory_index.index_pulse_memory(row)
        self.memory_index.index_coaching(coached)
        return {"ok": True, "memory": row, "coaching": coaching_public(coached)}

    def recall(self) -> dict[str, Any]:
        return {
            "ok": True,
            "memories": self.db.list_pulse_memories(),
            "coaching": [coaching_public(row) for row in self.db.list_coaching(limit=80)],
        }

    def propose_coaching(self, kind: str, body: str) -> dict[str, Any]:
        text = " ".join(str(body or "").split())
        if not text:
            return {"ok": False, "reason": "empty_coaching"}
        row = self.db.add_coaching(
            normalize_kind(kind),
            text[:2000],
            status="proposed",
            source_session_id=self._chat_session_id,
        )
        self.memory_index.index_coaching(row)
        return {"ok": True, "coaching": coaching_public(row)}

    def pin_coaching(self, coaching_id: Any) -> dict[str, Any]:
        try:
            mid = int(coaching_id)
        except (TypeError, ValueError):
            return {"ok": False, "reason": "unknown_coaching"}
        row = self.db.set_coaching_status(mid, "pinned")
        if row is None:
            return {"ok": False, "reason": "unknown_coaching"}
        self.memory_index.index_coaching(row)
        return {"ok": True, "coaching": coaching_public(row)}

    def retire_coaching(self, coaching_id: Any) -> dict[str, Any]:
        try:
            mid = int(coaching_id)
        except (TypeError, ValueError):
            return {"ok": False, "reason": "unknown_coaching"}
        row = self.db.set_coaching_status(mid, "retired")
        if row is None:
            return {"ok": False, "reason": "unknown_coaching"}
        self.memory_index.index_coaching(row)
        return {"ok": True, "coaching": coaching_public(row)}

    def harvest_coaching(self, user_text: str, prior_assistant: str | None = None) -> dict[str, Any]:
        pinned: list[dict[str, Any]] = []
        retired: list[dict[str, Any]] = []
        existing = self.db.list_coaching(status="pinned", limit=PINNED_CAP)
        for hit in extract_lessons(user_text, prior_assistant):
            body = str(hit.get("body") or "").strip()
            if not body:
                continue
            if any(same_lesson(body, str(row.get("body") or "")) for row in existing + pinned):
                continue
            if len(existing) + len(pinned) >= PINNED_CAP:
                break
            row = self.db.add_coaching(
                normalize_kind(str(hit.get("kind") or "process")),
                body[:2000],
                status="pinned",
                source_session_id=self._chat_session_id,
            )
            self.memory_index.index_coaching(row)
            pinned.append(coaching_public(row))
        for needle in extract_forgets(user_text):
            for row in self.db.list_coaching(status="pinned", limit=PINNED_CAP):
                if same_lesson(needle, str(row.get("body") or "")) or needle in str(row.get("body") or ""):
                    updated = self.db.set_coaching_status(int(row["id"]), "retired") or row
                    self.memory_index.index_coaching(updated)
                    retired.append(coaching_public(updated))
        return {"ok": True, "pinned": pinned, "retired": retired}

    def retire_kernel_coaching(self) -> dict[str, Any]:
        retired: list[dict[str, Any]] = []
        for row in self.db.list_coaching(status="pinned", limit=PINNED_CAP):
            if is_kernel_slogan(str(row.get("body") or "")):
                done = self.db.set_coaching_status(int(row["id"]), "retired")
                updated = done or row
                self.memory_index.index_coaching(updated)
                retired.append(coaching_public(updated))
        return {"ok": True, "retired": retired}

    def bind_catalog(self) -> None:
        rows = self.db.list_catalog_horses(status="granted")
        bind_user_horses(specs_from_rows(rows))

    def _sleeve_benchmark(self, sleeve_id: str):
        self.bind_catalog()
        fid = champion_id_or_seed(self.db.champion_factor(sleeve_id))
        spec = spec_by_id(fid) or spec_by_id("rsi14_mr")
        if spec is None:
            raise RuntimeError("missing_seed_champion")
        return spec

    def _context_meter(self, session_id: str | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        sid = session_id or self._chat_session_id
        session_model = ""
        if sid:
            row = self.db.get_chat_session(sid)
            if isinstance(row, dict):
                session_model = str(row.get("model") or "").strip()
        active_model = ""
        if isinstance(extra, dict) and extra.get("model"):
            active_model = str(extra.get("model") or "").strip()
        if not active_model:
            if session_model:
                active_model = session_model
            elif (self.settings.pulsar_chat_backend or "auto").strip().lower() == "rules":
                active_model = "rules"
            else:
                ep = resolve_llm(self.settings)
                active_model = ep.model if ep is not None else "rules"
        budget_info = model_context_budget(active_model, self.settings)
        budget = int(budget_info["budget_chars"])
        messages: list[dict[str, Any]] = []
        if sid:
            for row in self.db.list_chat_messages(sid, limit=80):
                messages.append(
                    {
                        "role": str(row.get("role") or "user"),
                        "content": str(row.get("content") or ""),
                    }
                )
        snap = context_snapshot(
            messages,
            budget,
            model=str(budget_info["model"]),
            budget_tokens=int(budget_info["budget_tokens"]),
        )
        if isinstance(extra, dict):
            for key in (
                "used",
                "budget",
                "pressure",
                "pressure_zh",
                "yielded",
                "folded",
                "before",
                "model",
                "budget_tokens",
                "used_tokens",
                "compacted",
                "flushed_n",
                "notice_zh",
                "recalled_n",
                "active_groups",
            ):
                if extra.get(key) is not None:
                    snap[key] = extra[key]
            if snap.get("compacted") and not snap.get("notice_zh"):
                snap["notice_zh"] = compaction_notice(True, int(snap.get("flushed_n") or 0))
        return snap

    def list_catalog(self) -> dict[str, Any]:
        self.bind_catalog()
        horses = factor_catalog()
        user = [public_horse(row) for row in self.db.list_catalog_horses()]
        return {
            "ok": True,
            "horses": horses,
            "user": user,
            "kinds": kinds_public(),
            "gaps": source_gap_notes(),
            "seed_champion": "rsi14_mr",
        }

    def propose_horse(
        self,
        name: str,
        kind: str,
        params: dict[str, Any] | None,
        source: str,
        note: str | None = None,
        formula_text: str | None = None,
        sleeve_id: str | None = None,
    ) -> dict[str, Any]:
        label = " ".join(str(name or "").split())
        kid = str(kind or "").strip()
        src = " ".join(str(source or "").split())
        if not label:
            return {**self.list_catalog(), "ok": False, "reason": "empty_name"}
        if not src:
            return {
                **self.list_catalog(),
                "ok": False,
                "reason": "need_published_source",
                "note": "登记马必须带来源（论文、书或已发表规则）。目录外公式也可以报备，人核来源并准许后才进目录。",
            }
        caps = self.assembly_caps()
        open_n = self._count_open_formula_proposals()
        if open_n >= caps["formula_proposals_open"]:
            fail = cap_failure(
                "formula_proposals_open",
                n=open_n,
                cap=caps["formula_proposals_open"],
            )
            return {**self.list_catalog(), **fail}
        granted_n = self._count_granted_formulas(kid)
        if granted_n >= caps["formulas_per_factor"]:
            fail = cap_failure(
                "formulas_per_factor",
                n=granted_n,
                cap=caps["formulas_per_factor"],
                factor_name=label or kid,
            )
            return {**self.list_catalog(), **fail}
        computable = kid in COMPUTABLE_KINDS
        formula = " ".join(str(formula_text or "").split())[:800] or None
        if not computable and not formula:
            formula = (
                f"{label} · {kid}。引擎还不会算。人核来源并准许后，仍须把算子写进目录才会赛马。"
            )
        horse_id = slug_id(label)
        existing = self.db.get_catalog_horse(horse_id)
        if existing:
            return {**self.list_catalog(), "ok": True, "horse": public_horse(existing), "already": True}
        row = self.db.add_catalog_horse(
            horse_id,
            label[:80],
            kind_family(kid) or ("proposed" if not computable else "rsi"),
            kid,
            merge_params(kid, params) if computable else (params or {}),
            src[:240],
            note=(note or "")[:400] or None,
            formula_text=formula,
            computable=computable,
            sleeve_id=sleeve_id,
        )
        return {
            **self.list_catalog(),
            "ok": True,
            "horse": public_horse(row),
            "need_grant": True,
            "gap": not computable,
            "note": (
                None
                if computable
                else "已报备。引擎还不会算，人准许后也不会立刻赛马，先记在待写目录里。"
            ),
        }

    def explore_alpha_dsl(
        self,
        *,
        sleeve_id: str,
        expr: str,
        hypothesis: str = "",
        symbol: str | None = None,
        entry: float = 0.5,
        exit: float = 0.0,
        zscore_window: int = 60,
        hold: bool = True,
        as_of: str | None = None,
        dsr_min: float = 0.95,
        bars: list[Any] | None = None,
        tape: str | None = None,
    ) -> dict[str, Any]:
        from pulsar.services.dsl_explore import explore_alpha_dsl as _explore

        return _explore(
            self,
            sleeve_id=sleeve_id,
            expr=expr,
            hypothesis=hypothesis,
            symbol=symbol,
            entry=entry,
            exit=exit,
            zscore_window=zscore_window,
            hold=hold,
            as_of=as_of,
            dsr_min=dsr_min,
            bars=bars,
            tape=tape,
        )

    def screen_universe_alpha(
        self,
        *,
        sleeve_id: str,
        expr: str,
        hypothesis: str = "",
        sample_size: int = 15,
        mode: str = "stratified",
        symbols: list[str] | tuple[str, ...] | None = None,
        exclude_watchlist: bool = False,
        entry: float = 0.5,
        exit: float = 0.0,
        zscore_window: int = 60,
        hold: bool = True,
        as_of: str | None = None,
        dsr_min: float = 0.95,
        bars_by_symbol: dict[str, list[Any]] | None = None,
    ) -> dict[str, Any]:
        """纯本地离线沙箱全池单标的 Alpha DSL 批量初筛，绝不下单、绝不开主网。"""

        from pulsar.services.universe_screen import screen_universe_alpha as _screen

        eff_as_of = clamp_as_of(as_of, locked_cutoff=self.locked_as_of())
        return _screen(
            self,
            sleeve_id=sleeve_id,
            expr=expr,
            hypothesis=hypothesis,
            sample_size=sample_size,
            mode=mode,
            symbols=symbols,
            exclude_watchlist=exclude_watchlist,
            entry=entry,
            exit=exit,
            zscore_window=zscore_window,
            hold=hold,
            as_of=eff_as_of,
            dsr_min=dsr_min,
            bars_by_symbol=bars_by_symbol,
        )

    def warehouse_audit(self, sleeve_id: str | None = None) -> dict[str, Any]:
        """只读数仓健康度自检：各资产线最新日期、原生 VWAP 覆盖率、过期 overlay 计数与最近缺口。"""

        from pulsar.datawarehouse.maintenance import audit_warehouse as _audit

        sid = str(sleeve_id or "").strip() or None
        if sid is not None and sid not in SLEEVE_BY_ID:
            return {
                "ok": False,
                "kind": "warehouse_audit",
                "reason": "unknown_sleeve",
                "detail": f"未知资产线：{sleeve_id}",
                "sleeve_id": sid,
                "live_enabled": False,
                "placed_fills": False,
            }
        raw = _audit(self.settings.pulsar_data_dir, reconcile_overlay=False)
        enriched: list[dict[str, Any]] = []
        for row in raw.get("sleeves") or []:
            row_sid = str(row.get("sleeve_id") or "")
            if sid is not None and row_sid != sid:
                continue
            gaps = self.gaps_tail(row_sid, limit=6)
            overlay_counts = dict(row.get("overlay_counts") or {})
            item = {
                **row,
                "stale_overlay_gap_n": int(overlay_counts.get("gap") or 0),
                "recent_gaps": list(gaps.get("rows") or []),
            }
            enriched.append(item)
        needs_backfill = [
            row["sleeve_id"] for row in enriched if bool(row.get("vwap_needs_backfill"))
        ]
        parts = [
            f"{row['label']} {row['covered_n']} 只（最新 {row['data_latest_as_of'] or '—'}，"
            f"原生 VWAP 覆盖 {float((row.get('vwap_coverage') or {}).get('vwap_native_ratio') or 0.0):.0%}）"
            for row in enriched
        ]
        out: dict[str, Any] = {
            **raw,
            "sleeve_id": sid,
            "sleeves": enriched,
            "vwap_needs_backfill_sleeves": needs_backfill,
            "stale_overlay_gap_total": sum(int(r.get("stale_overlay_gap_n") or 0) for r in enriched),
            "placed_fills": False,
            "live_enabled": False,
            "reply": "数仓自检：" + "；".join(parts) + "。",
        }
        if sid is not None:
            out["sleeve"] = enriched[0] if enriched else None
        return out

    def maintain_warehouse(
        self,
        action: str,
        sleeve_id: str | None = None,
        symbols: list[str] | tuple[str, ...] | str | None = None,
        limit_symbols: int = 20,
        *,
        fetch_bars: Any | None = None,
    ) -> dict[str, Any]:
        """纯行情通道数仓刷新与纠偏：绝不下单、绝不开主网、绝不编造 K 线，每次记录审计。"""

        from pulsar.datawarehouse.maintenance import (
            audit_warehouse as _audit,
            backfill_vwap as _backfill_vwap,
            sync_warehouse as _sync_warehouse,
        )
        from pulsar.sleeves import SLEEVES

        act = str(action or "").strip().lower()
        sid_raw = str(sleeve_id or "").strip()
        sid = None if (not sid_raw or sid_raw.lower() == "all") else sid_raw
        norm_symbols: list[str] = []
        if isinstance(symbols, str):
            norm_symbols = [s.strip().upper() for s in symbols.split(",") if s.strip()]
        elif isinstance(symbols, (list, tuple)):
            norm_symbols = [str(s).strip().upper() for s in symbols if str(s).strip()]
        try:
            limit_cap = max(1, int(limit_symbols))
        except (TypeError, ValueError):
            limit_cap = 20

        if act not in {"sync", "backfill_vwap", "reconcile_overlay"}:
            res: dict[str, Any] = {
                "ok": False,
                "action": act,
                "reason": "unknown_action",
                "detail": f"不支持的维护动作：{action}（可选 sync / backfill_vwap / reconcile_overlay）。",
                "live_enabled": False,
                "placed_fills": False,
            }
            self.db.audit(
                "pulse",
                "maintain_warehouse",
                {
                    "action": act,
                    "sleeve_id": sid,
                    "symbols": norm_symbols,
                    "limit_symbols": limit_cap,
                    "ok": False,
                    "reason": "unknown_action",
                },
            )
            return res

        if sid is not None and sid not in SLEEVE_BY_ID:
            res = {
                "ok": False,
                "action": act,
                "sleeve_id": sid,
                "reason": "unknown_sleeve",
                "detail": f"未知资产线：{sleeve_id}",
                "live_enabled": False,
                "placed_fills": False,
            }
            self.db.audit(
                "pulse",
                "maintain_warehouse",
                {
                    "action": act,
                    "sleeve_id": sid,
                    "symbols": norm_symbols,
                    "limit_symbols": limit_cap,
                    "ok": False,
                    "reason": "unknown_sleeve",
                },
            )
            return res

        if act == "sync":
            raw = _sync_warehouse(
                self.settings,
                sleeve=(sid or "all"),
                limit=limit_cap,
                reconcile_overlay=True,
            )
            result = {
                **raw,
                "action": act,
                "sleeve_id": sid,
                "placed_fills": False,
                "live_enabled": False,
            }
        elif act == "backfill_vwap":
            if sid is not None:
                raw = _backfill_vwap(
                    self.settings.pulsar_data_dir,
                    self.settings,
                    sleeve_id=sid,
                    symbols=norm_symbols or None,
                    limit_symbols=limit_cap,
                    fetch_bars=fetch_bars,
                )
                result = {
                    **raw,
                    "action": act,
                    "placed_fills": False,
                    "live_enabled": False,
                }
            else:
                per_sleeve: dict[str, dict[str, Any]] = {}
                for slv in SLEEVES:
                    per_sleeve[slv.id] = _backfill_vwap(
                        self.settings.pulsar_data_dir,
                        self.settings,
                        sleeve_id=slv.id,
                        symbols=norm_symbols or None,
                        limit_symbols=limit_cap,
                        fetch_bars=fetch_bars,
                    )
                updated_total = sum(int(v.get("updated_n") or 0) for v in per_sleeve.values())
                error_total = sum(int(v.get("error_n") or 0) for v in per_sleeve.values())
                result = {
                    "ok": all(bool(v.get("ok")) for v in per_sleeve.values()),
                    "kind": "vwap_backfill",
                    "action": act,
                    "sleeve_id": None,
                    "data_dir": str(self.settings.pulsar_data_dir),
                    "live_enabled": False,
                    "promoted": False,
                    "paper_fills": [],
                    "placed_fills": False,
                    "updated_n": updated_total,
                    "error_n": error_total,
                    "results": per_sleeve,
                    "reply": "；".join(str(v.get("reply") or "") for v in per_sleeve.values() if v.get("reply")),
                }
        else:
            raw = _audit(self.settings.pulsar_data_dir, reconcile_overlay=True)
            sleeves_filtered = (
                [row for row in (raw.get("sleeves") or []) if row.get("sleeve_id") == sid]
                if sid is not None
                else list(raw.get("sleeves") or [])
            )
            rec = dict(raw.get("reconcile") or {})
            result = {
                **raw,
                "action": act,
                "sleeve_id": sid,
                "sleeves": sleeves_filtered,
                "promoted": False,
                "paper_fills": [],
                "placed_fills": False,
                "live_enabled": False,
                "reply": (
                    f"overlay 纠偏完成：更新 {int(rec.get('updated_n') or 0)} 条，"
                    f"清理已收口记录 {int(rec.get('settled_dropped') or 0)} 条。"
                ),
            }

        self.db.audit(
            "pulse",
            "maintain_warehouse",
            {
                "action": act,
                "sleeve_id": sid,
                "symbols": norm_symbols,
                "limit_symbols": limit_cap,
                "ok": bool(result.get("ok")),
                "placed_fills": False,
                "live_enabled": False,
            },
        )
        return result

    def propose_dsl_freeze(
        self,
        *,
        experiment_id: str,
        name: str = "",
        hypothesis: str = "",
    ) -> dict[str, Any]:
        from pulsar.services.dsl_explore import propose_dsl_freeze as _propose

        return _propose(
            self,
            experiment_id=experiment_id,
            name=name,
            hypothesis=hypothesis,
        )

    def explore_cross_sectional(self, **kwargs: Any) -> dict[str, Any]:
        from pulsar.services.dsl_explore import explore_cross_sectional_dsl as _explore_cs

        return _explore_cs(self, **kwargs)

    def run_research_loop(self, **kwargs: Any) -> dict[str, Any]:
        from pulsar.services.research_loop import run_research_loop as _run_loop

        return _run_loop(self, **kwargs)

    def portfolio_risk_summary(
        self,
        sleeve_id: str,
        *,
        style: str | None = None,
        use_user_preferences: bool = False,
        returns_by_id: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        from pulsar.agents.preferences import extract_user_research_profile
        from pulsar.services.research_loop import portfolio_risk_summary as _pm_summary

        eff_style = style
        if not eff_style and use_user_preferences:
            profile = extract_user_research_profile(
                self.db,
                memory_index=getattr(self, "memory_index", None),
                sleeve_id=sleeve_id,
                as_of=self.locked_as_of(),
            )
            eff_style = profile.preferred_style
        return _pm_summary(
            self,
            sleeve_id,
            style=eff_style or "conservative",
            returns_by_id=returns_by_id,
        )

    def oms_execution_status(self, sleeve_id: str, *, limit: int = 40) -> dict[str, Any]:
        sid = str(sleeve_id or "").strip()
        if sid not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sleeve_id}"}
        from pulsar.execution import PaperFirstOMS, slippage_drift_report

        oms = PaperFirstOMS(self.db, settings=self.settings, kill_switch=self.kill)
        status = oms.status_summary(sid, limit=limit)
        drift = slippage_drift_report(self, sid)
        return {
            **status,
            "slippage_drift": drift,
            "live_enabled": bool(self.settings.live_enabled()),
        }

    def reconcile_and_slippage_check(
        self,
        sleeve_id: str,
        *,
        window_fills: int = 50,
        trip_kill_on_critical: bool = False,
    ) -> dict[str, Any]:
        sid = str(sleeve_id or "").strip()
        if sid not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sleeve_id}"}
        from pulsar.execution import reconcile_sleeve, slippage_drift_report

        rec = reconcile_sleeve(
            self,
            sid,
            trip_kill_on_critical=bool(trip_kill_on_critical),
            kill_switch=self.kill,
        )
        slip = slippage_drift_report(self, sid, window_fills=window_fills)
        return {
            "ok": True,
            "sleeve_id": rec["sleeve_id"],
            "sleeve_label_zh": rec["sleeve_label_zh"],
            "status": rec["status"],
            "discrepancies_n": len(rec.get("discrepancies") or []),
            "drift_ratio": slip.get("drift_ratio", 0.0),
            "cost_model_alert": bool(slip.get("cost_model_alert")),
            "reconcile": rec,
            "slippage_drift": slip,
            "ledger_modified": False,
            "venue_touched": False,
            "placed_fills": False,
            "live_enabled": bool(self.settings.live_enabled()),
            "summary_zh": f"{rec['summary_zh']} {slip['advice_zh']}".strip(),
        }

    def canary_readiness_check(
        self,
        sleeve_id: str | None = None,
        *,
        canary_alloc_pct: float = 0.02,
    ) -> dict[str, Any]:
        from pulsar.execution import evaluate_canary_readiness
        from pulsar.sleeves import sleeve_ids

        sid = str(sleeve_id or "").strip() or None
        if sid is not None:
            if sid not in SLEEVE_BY_ID:
                return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sleeve_id}"}
            return evaluate_canary_readiness(
                self,
                sid,
                canary_alloc_pct=canary_alloc_pct,
                kill_switch=self.kill,
                live_enabled=self.settings.live_enabled(),
            )
        by_sleeve = {
            item_sid: evaluate_canary_readiness(
                self,
                item_sid,
                canary_alloc_pct=canary_alloc_pct,
                kill_switch=self.kill,
                live_enabled=self.settings.live_enabled(),
            )
            for item_sid in sleeve_ids()
        }
        ready_sleeves = [k for k, v in by_sleeve.items() if v.get("ready")]
        return {
            "ok": True,
            "sleeve_id": None,
            "by_sleeve": by_sleeve,
            "sleeves": list(by_sleeve.values()),
            "ready_sleeves": ready_sleeves,
            "ready_n": len(ready_sleeves),
            "total_sleeves_n": len(by_sleeve),
            "ready": len(ready_sleeves) == len(by_sleeve) and len(by_sleeve) > 0,
            "canary_alloc_pct": float(canary_alloc_pct),
            "mainnet_auto_open": False,
            "requires_offline_human_dual_switch": True,
            "live_enabled": bool(self.settings.live_enabled()),
            "summary_zh": (
                f"三条资产线灰度准入体检：{len(ready_sleeves)}/{len(by_sleeve)} 条达标。"
                "主网保持关闭，须人线下确认双物理开关。"
            ),
        }

    def ml_backends(self) -> dict[str, Any]:
        from pulsar.ml.models import available_ml_backends

        raw = available_ml_backends()
        th = raw.get("thresholds") or {}
        np_info = raw.get("numpy") or {}
        lgb_info = raw.get("lightgbm") or {}
        torch_info = raw.get("torch") or {}
        lgb_ok = bool(lgb_info.get("available"))
        torch_ok = bool(torch_info.get("available"))
        backends = [
            {
                "id": "ridge",
                "name_zh": "NumPy 岭回归",
                "available": bool(np_info.get("available", True)),
                "install_hint": str(np_info.get("status_zh") or "内置就绪"),
                "min_samples": 60,
                "max_params": None,
            },
            {
                "id": "gbdt",
                "name_zh": "LightGBM 浅树" if lgb_ok else "NumPy 浅层梯度提升树",
                "available": True,
                "install_hint": str(lgb_info.get("status_zh") or "内置就绪"),
                "min_samples": 60,
                "max_params": None,
            },
            {
                "id": "lightgbm",
                "name_zh": "LightGBM（可选专业扩展）",
                "available": lgb_ok,
                "install_hint": (
                    f"已就绪 ({lgb_info.get('version') or 'installed'})"
                    if lgb_ok
                    else "pip install -e '.[ml]'（未装时 GBDT 自动使用纯 NumPy 实现）"
                ),
                "min_samples": 60,
                "max_params": None,
            },
            {
                "id": "torch",
                "name_zh": "PyTorch 轻量时序模型 (Conv1d / GRU)",
                "available": torch_ok,
                "install_hint": (
                    f"已就绪 ({torch_info.get('version') or 'installed'})"
                    if torch_ok
                    else "pip install -e '.[dl]'（未装或样本不足时诚实降级）"
                ),
                "min_samples": int(th.get("min_dl_samples") or 1500),
                "max_params": int(th.get("max_dl_params") or 32_000),
            },
        ]
        return {**raw, "backends": backends}

    def train_rolling_model(self, **kwargs: Any) -> dict[str, Any]:
        from pulsar.ml.rolling_sandbox import run_rolling_ml_sandbox

        return run_rolling_ml_sandbox(self, **kwargs)

    def mine_literature_hypotheses(self, **kwargs: Any) -> dict[str, Any]:
        from pulsar.services.literature_miner import mine_literature_hypotheses as _mine_lit

        return _mine_lit(self, **kwargs)

    @staticmethod
    def _infer_eval_layer(row: dict[str, Any]) -> str:
        suite = str(row.get("suite") or "").strip().lower()
        if suite == "all_layers" or suite.startswith("all_layers:"):
            return "all"
        if suite == "behavior" or suite.startswith("behavior:"):
            return "behavior"
        cases = row.get("cases") or []
        case_ids = {str(c.get("id") or "") for c in cases if isinstance(c, dict)}
        behavior_ids = {
            "preference_steering",
            "negative_memory_avoidance",
            "anti_sycophancy_guard",
            "multi_turn_tool_discipline",
        }
        if case_ids & behavior_ids:
            return "all" if len(case_ids - behavior_ids) > 0 else "behavior"
        return "kernel"

    def latest_agent_evals(self, *, layer: str | None = None) -> dict[str, Any]:
        norm_layer = str(layer).strip().lower() if layer is not None and str(layer).strip() else None
        if norm_layer is not None and norm_layer not in {"kernel", "behavior", "all"}:
            return {
                "ok": False,
                "reason": "unknown_layer",
                "detail": f"未知评测层级：{layer}（可选：kernel, behavior, all）",
                "placed_fills": False,
                "live_enabled": bool(self.settings.live_enabled()),
            }
        if norm_layer is None:
            row = self.db.latest_eval_run()
        else:
            row = next(
                (
                    r
                    for r in self.db.list_eval_runs(limit=100)
                    if self._infer_eval_layer(r) == norm_layer
                ),
                None,
            )
        if row is None:
            empty_total = {"kernel": 5, "behavior": 4, "all": 9}.get(norm_layer or "kernel", 5)
            empty_zh = {
                "behavior": "尚未运行行为自检",
                "all": "尚未运行双层自检",
            }.get(norm_layer or "kernel", "尚未运行科研自检")
            return {
                "ok": True,
                "has_run": False,
                "layer": norm_layer or "kernel",
                "score_n": 0,
                "total_n": empty_total,
                "cases": [],
                "summary_zh": empty_zh,
                "placed_fills": False,
                "live_enabled": bool(self.settings.live_enabled()),
            }
        return {
            "ok": True,
            "has_run": True,
            "eval_id": row["eval_id"],
            "layer": self._infer_eval_layer(row),
            "suite": row["suite"],
            "passed": bool(row["passed"]),
            "score_n": int(row["score_n"]),
            "total_n": int(row["total_n"]),
            "summary_zh": row["summary_zh"],
            "cases": list(row.get("cases") or []),
            "created_at": row["created_at"],
            "placed_fills": False,
            "live_enabled": bool(self.settings.live_enabled()),
        }

    def run_agent_evals(
        self,
        *,
        suites: Any = None,
        layer: str = "kernel",
        live_llm: bool = False,
        persist: bool = True,
    ) -> dict[str, Any]:
        from pulsar.evals.research_evals import run_agent_evals as _run_evals

        return _run_evals(
            self,
            suites=suites,
            layer=layer,
            live_llm=live_llm,
            persist=persist,
        )

    def propose_horse_from_text(self, text: str) -> dict[str, Any]:
        blob = " ".join(str(text or "").split())
        kid = ""
        for item, zh in KIND_ZH.items():
            if item in blob or zh in blob:
                kid = item
                break
        source = ""
        for sep in ("来源", "出处", "论文"):
            if sep in blob:
                source = blob.split(sep, 1)[-1].lstrip("：: ").strip()
                break
        name = blob
        for cut in ("登记马", "报备新马", "登记因子", "来源", "出处", "论文"):
            name = name.replace(cut, " ")
        name = " ".join(name.split())[:80]
        if not kid or not source:
            return {**self.list_catalog(), "ok": False, "reason": "need_kind_and_source"}
        return self.propose_horse(name or slug_id(kid), kid, {}, source)

    def grant_horse(self, horse_id: str) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(horse_id or ""))
        if row is None:
            latest = (self.db.list_catalog_horses("proposed", 1) or [None])[0]
            row = latest
        if row is None:
            return {**self.list_catalog(), "ok": False, "reason": "unknown_horse"}
        blocked = self._dust_permit_block(row)
        if blocked:
            return {**self.list_catalog(), **blocked, "horse": public_horse(row)}
        kid = str(row.get("kind") or "")
        caps = self.assembly_caps()
        granted_n = self._count_granted_formulas(kid)
        if str(row.get("status") or "") in {"proposed", "draft"} and granted_n >= caps["formulas_per_factor"]:
            fail = cap_failure(
                "formulas_per_factor",
                n=granted_n,
                cap=caps["formulas_per_factor"],
                factor_name=str(row.get("name") or kid),
            )
            return {**self.list_catalog(), **fail}
        card = public_horse(row)
        if not card.get("computable"):
            granted = self.db.set_catalog_horse_status(str(row["id"]), "granted_pending")
            return {
                **self.list_catalog(),
                "ok": True,
                "horse": public_horse(granted),
                "need_impl": True,
                "note": "你准许了来源。引擎还不会算，下一轮不会拿它赛马。",
            }
        granted = self.db.set_catalog_horse_status(str(row["id"]), "granted")
        self.bind_catalog()
        return {**self.list_catalog(), "ok": True, "horse": public_horse(granted)}

    def _dust_permit_block(self, row: dict[str, Any]) -> dict[str, Any] | None:
        if blocks_permit(row):
            return {
                "ok": False,
                "reason": "need_summary",
                "fetch": "failed",
                "note": "先补齐摘要。未取到正文不能准许。",
            }
        if not is_computable(row) and not source_is_real(row.get("source")):
            return {
                "ok": False,
                "reason": "need_published_source",
                "note": "目录外公式要有已发表来源，才能准许。",
            }
        return None

    def _horse_dossier(self, row: dict[str, Any] | None) -> dict[str, Any]:
        if not row:
            return {}
        raw = row.get("dossier")
        if isinstance(raw, dict):
            return dict(raw)
        if isinstance(raw, str) and raw.strip():
            try:
                loaded = json.loads(raw)
            except json.JSONDecodeError:
                return {}
            return dict(loaded) if isinstance(loaded, dict) else {}
        return {}

    def _save_dossier(self, horse_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        current = self._horse_dossier(self.db.get_catalog_horse(horse_id))
        current.update(patch)
        self.db.patch_catalog_horse(horse_id, {"dossier": current})
        return current

    def _latest_season_brief(self) -> dict[str, Any]:
        row = self.db.fetchone(
            "SELECT payload FROM audit_log WHERE actor = ? AND action = ? ORDER BY id DESC LIMIT 1",
            ("season", "run"),
        )
        if not row:
            return {}
        raw = row.get("payload")
        if isinstance(raw, str) and raw.strip():
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return {}
        brief = raw.get("brief") if isinstance(raw, dict) else None
        return dict(brief) if isinstance(brief, dict) and brief.get("line") else {}

    def _dust_card(self, row: dict[str, Any] | None) -> dict[str, Any]:
        if not row:
            return {}
        incumbents = {item["sleeve"]: item["label"] for item in build_incumbents(self.db)}
        sleeve_id = str(row.get("sleeve_id") or "")
        dossier = self._horse_dossier(row)
        last = dossier.get("last_backtest") if isinstance(dossier.get("last_backtest"), dict) else None
        card = dust_row(
            row,
            incumbent=incumbents.get(sleeve_id) or "—",
            last_backtest=last,
            verdict_zh=str(dossier.get("verdict_zh") or ""),
            season_note=str(dossier.get("season_note") or ""),
        )
        card["backtest_windows"] = window_choices(quote_timeframe(sleeve_id)) if sleeve_id in SLEEVE_BY_ID else []
        return card

    def _dust_open_block(self) -> dict[str, Any] | None:
        caps = self.assembly_caps()
        open_n = 0
        for row in self.db.list_catalog_horses():
            if str(row.get("status") or "") in {"proposed", "draft"}:
                open_n += 1
        if open_n >= caps["formula_proposals_open"]:
            return cap_failure(
                "formula_proposals_open",
                n=open_n,
                cap=caps["formula_proposals_open"],
            )
        return None

    def dust_public(self, asteroids: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        incumbents = build_incumbents(self.db)
        rows = [self._dust_card(row) for row in self.db.list_catalog_horses()]
        packed = dust_lists(rows)
        ast_rows = asteroids if asteroids is not None else self.list_asteroids()
        return {
            "incumbents": incumbents,
            "rows": rows,
            "season_brief": self._latest_season_brief(),
            "asteroid_candidates": asteroid_candidates(ast_rows),
            **packed,
        }

    def _dust_overview_fields(self, asteroids: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        dust = self.dust_public(asteroids=asteroids)
        return {
            "incumbents": dust["incumbents"],
            "dust_drafts": dust["dust_drafts"],
            "dust_pending": dust["dust_pending"],
            "dust_promote_pending": dust["dust_promote_pending"],
            "asteroid_candidates": dust["asteroid_candidates"],
            "dust": dust,
        }

    def _dust_result(self, row: dict[str, Any] | None, **extra: Any) -> dict[str, Any]:
        dust = self.dust_public()
        card = {}
        if row is not None:
            card = next((item for item in dust["rows"] if item.get("id") == row.get("id")), self._dust_card(row))
        return {"dust": card, **dust, **extra}

    def import_dust(
        self,
        text: str,
        sleeve_id: str,
        source: str | None = None,
        *,
        origin: str = "spinning",
    ) -> dict[str, Any]:
        blob = str(text or "").strip()[:8000]
        if not blob:
            return {"ok": False, "reason": "empty_text", "note": "先贴一句公式或代码。"}
        sleeve = str(sleeve_id or "").strip() or parse_sleeve(blob)
        if sleeve not in SLEEVE_BY_ID:
            return {
                "ok": False,
                "reason": "need_sleeve",
                "note": "先说清资产线：BTC 现货、美股，或美股期货。",
            }
        filed = filing_fields(blob, source)
        horse_id = dust_storage_id(str(filed["name"]), blob, sleeve)
        existing = self.db.get_catalog_horse(horse_id)
        if existing:
            existing_sleeve = str(existing.get("sleeve_id") or "")
            if existing_sleeve and existing_sleeve != sleeve:
                return {
                    "ok": False,
                    "reason": "sleeve_mismatch",
                    "note": "这一条已经在另一条资产线上，没有并进去。",
                }
            if not existing_sleeve:
                existing = self.db.patch_catalog_horse(horse_id, {"sleeve_id": sleeve}) or existing
            return self._dust_result(existing, ok=True, already=True, note="尘埃云里已经有这一条。")
        blocked = self._dust_open_block()
        if blocked:
            return {**blocked, "ok": False}
        ready = bool(filed["computable"])
        note = (
            "已放进尘埃云草稿。还没进目录，也不会赛马。"
            if ready
            else "已报备待准许。引擎还不会算，不赛马。"
        )
        if not ready and not source_is_real(filed["source"]):
            note = "已报备待准许。来源还空着，准许前要补上。引擎还不会算，不赛马。"
        row = self.db.add_catalog_horse(
            horse_id,
            str(filed["name"])[:80],
            str(filed["family"]),
            str(filed["kind"]),
            filed["params"] if isinstance(filed["params"], dict) else {},
            str(filed["source"] or "")[:240],
            status=str(filed["status"]),
            note=note[:400],
            formula_text=blob[:800],
            computable=ready,
            sleeve_id=sleeve,
            fetch_status="",
            promote_origin=origin if origin in {"spinning", "pulse"} else "spinning",
        )
        self.db.audit("user", "dust_import", {"id": horse_id, "sleeve_id": sleeve, "computable": ready})
        return self._dust_result(row, ok=True, need_grant=not ready, gap=not ready, note=note)

    def compose_dust(self, text: str, sleeve_id: str | None = None) -> dict[str, Any]:
        return self.import_dust(text, str(sleeve_id or ""), None, origin="pulse")

    def fetch_dust_link(self, url: str, sleeve_id: str, *, page: dict[str, Any] | None = None) -> dict[str, Any]:
        target = extract_url(url) or str(url or "").strip()
        sleeve = str(sleeve_id or "").strip() or parse_sleeve(url)
        if sleeve not in SLEEVE_BY_ID:
            return {
                "ok": False,
                "reason": "need_sleeve",
                "note": "先说清资产线：BTC 现货、美股，或美股期货。",
            }
        if not target.startswith(("http://", "https://")):
            return {"ok": False, "reason": "need_url", "note": "没有看到链接。"}
        fetched = page if page is not None else verify_page(target, network_ok=True)
        title = str((fetched or {}).get("title") or "").strip()
        excerpt = str((fetched or {}).get("excerpt") or "").strip()
        if not (fetched or {}).get("ok") or not (title or excerpt):
            return self._dust_fetch_failed(target, sleeve, str((fetched or {}).get("reason") or "fetch_failed"))
        text = "\n".join(part for part in (title, excerpt) if part)
        result = self.import_dust(text, sleeve, target, origin="pulse")
        dust = result.get("dust") if isinstance(result.get("dust"), dict) else {}
        dust_id = str(dust.get("id") or "")
        if dust_id:
            row = self.db.patch_catalog_horse(dust_id, {"fetch_status": "ok", "source": target[:240]})
            result = self._dust_result(row, ok=True, fetch="ok", note=result.get("note"))
        result["fetch"] = "ok"
        return result

    def _dust_fetch_failed(self, url: str, sleeve_id: str, reason: str) -> dict[str, Any]:
        horse_id = dust_storage_id(url, url, sleeve_id)
        note = "摘要没取到。先补齐摘要，才能准许进目录。"
        existing = self.db.get_catalog_horse(horse_id)
        if existing is None:
            blocked = self._dust_open_block()
            if blocked:
                return {**blocked, "ok": False, "fetch": "failed", "note": note}
            existing = self.db.add_catalog_horse(
                horse_id,
                "摘要失败",
                "proposed",
                "custom",
                {},
                url[:240],
                status="proposed",
                note=note,
                formula_text=None,
                computable=False,
                sleeve_id=sleeve_id,
                fetch_status="failed",
                body="",
                promote_origin="pulse",
            )
        else:
            existing_sleeve = str(existing.get("sleeve_id") or "")
            has_body = bool(str(existing.get("body") or "").strip())
            same_line = (not existing_sleeve) or existing_sleeve == sleeve_id
            if same_line and not has_body:
                fields: dict[str, Any] = {
                    "fetch_status": "failed",
                    "source": url[:240],
                    "status": "proposed",
                    "computable": False,
                }
                if not existing_sleeve:
                    fields["sleeve_id"] = sleeve_id
                existing = self.db.patch_catalog_horse(horse_id, fields) or existing
        self.db.audit("user", "dust_fetch_failed", {"id": horse_id, "reason": reason[:180]})
        return self._dust_result(
            existing,
            ok=False,
            reason="fetch_failed",
            fetch="failed",
            note=note,
        )

    def complete_dust(self, dust_id: str, text: str, source: str | None = None) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "没有这一条。"}
        blob = str(text or "").strip()[:8000]
        if not blob:
            return {
                "ok": False,
                "reason": "need_summary",
                "fetch": "failed",
                "note": "先补齐摘要。未取到正文不能准许。",
                "dust": self._dust_card(row),
            }
        filed = filing_fields(blob, source or row.get("source"))
        fields: dict[str, Any] = {
            "body": blob[:2000],
            "formula_text": blob[:800],
            "fetch_status": "filled",
            "kind": filed["kind"],
            "family": filed["family"],
            "params": filed["params"],
            "computable": bool(filed["computable"]),
        }
        if str(row.get("name") or "") in {"", "摘要失败", "未命名"}:
            fields["name"] = filed["name"]
        if source_is_real(source):
            fields["source"] = " ".join(str(source or "").split())[:240]
        elif source_is_real(filed["source"]) and not source_is_real(row.get("source")):
            fields["source"] = str(filed["source"])[:240]
        status = str(row.get("status") or "")
        if status in {"draft", "proposed"}:
            fields["status"] = "draft" if filed["computable"] else "proposed"
        updated = self.db.patch_catalog_horse(str(row["id"]), fields) or row
        return self._dust_result(updated, ok=True, note="摘要已补上。可以再点准许进目录。")

    def permit_dust(self, dust_id: str) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "没有这一条。"}
        blocked = self._dust_permit_block(row)
        if blocked:
            return {**blocked, "dust": self._dust_card(row)}
        granted = self.grant_horse(str(row["id"]))
        fresh = self.db.get_catalog_horse(str(row["id"]))
        note = granted.get("note")
        if granted.get("ok") and fresh is not None and not is_computable(fresh):
            note = note or "你准许了来源。引擎还不会算，不赛马。"
        elif granted.get("ok"):
            note = note or "已进目录。会算，才可以对照现任冠军。"
        return self._dust_result(fresh, ok=bool(granted.get("ok")), reason=granted.get("reason"), note=note)

    def request_dust_promote(self, dust_id: str, origin: str = "spinning") -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "尘埃云里没有这一条。"}
        card = self._dust_card(row)
        if str(row.get("promote_state") or "") == "confirmed" or card.get("state") == "promoted":
            return self._dust_result(row, ok=True, already=True, note="这一条已经升为小行星。")
        if not card.get("promote_ready"):
            return self._dust_result(
                row,
                ok=False,
                reason="not_ready",
                note=card.get("promote_block") or "还不能升为小行星。",
            )
        where = origin if origin in {"spinning", "pulse"} else "spinning"
        if str(row.get("promote_state") or "") != "pending":
            row = self.db.patch_catalog_horse(
                str(row["id"]),
                {"promote_state": "pending", "promote_origin": where},
            ) or row
        fresh = self._dust_result(row, ok=True)
        note = (fresh.get("dust") or {}).get("confirm_zh") or "升为小行星还待确认。自转和脉冲读的是同一条。"
        fresh["note"] = note
        return fresh

    def confirm_dust_promote(self, dust_id: str) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "没有这一条。"}
        if str(row.get("promote_state") or "") != "pending":
            return self._dust_result(row, ok=False, reason="not_pending", note="没有等待确认的升小行星。")
        card = self._dust_card(row)
        if not card.get("promote_ready"):
            return self._dust_result(
                row,
                ok=False,
                reason="not_ready",
                note=card.get("promote_block") or "还不能升为小行星。",
            )
        sleeve_id = str(row.get("sleeve_id") or "")
        if sleeve_id not in SLEEVE_BY_ID:
            return self._dust_result(row, ok=False, reason="need_sleeve", note="这条还没有资产线。")
        fid = str(row["id"])
        aid = asteroid_id(fid, sleeve_id)
        dossier_kind = "backtest" if card.get("backtest_ready") else "season"
        evidence = {
            "state": "hypothesis",
            "source": "dust",
            "dust_id": fid,
            "dossier": dossier_kind,
            "verdict_zh": card.get("verdict_zh") or "",
            "season_note": card.get("season_note") or "",
        }
        name = str(row.get("name") or fid)[:80]
        hypothesis = "从尘埃云升为小行星。假设和公式冻住。不会自动冻住买卖，不打开主网。"
        existing = self.db.get_asteroid(aid)
        if existing is None:
            self.db.insert_asteroid(
                aid,
                name,
                sleeve_id,
                fid,
                hypothesis,
                legs=[fid],
                confirmed=True,
                evidence=evidence,
            )
            stamped = evidence
        else:
            self.db.set_asteroid_confirmed(aid, True)
            stamped = _json_obj(existing.get("evidence"))
            for key in _DUST_EVIDENCE_KEYS:
                stamped[key] = evidence[key]
        self.db.update_asteroid(
            aid,
            {"name": name, "hypothesis": hypothesis, "evidence": stamped},
        )
        last = self._horse_dossier(row).get("last_backtest")
        metrics = last.get("metrics") if isinstance(last, dict) and isinstance(last.get("metrics"), dict) else None
        if metrics and self.db.last_asteroid_backtest(aid) is None:
            self.db.add_asteroid_backtest(
                f"bt_{uuid.uuid4().hex[:12]}",
                aid,
                sleeve_id,
                list(last.get("factor_ids") or [fid]),
                str(last.get("style") or "conservative"),
                metrics,
                list(last.get("reasons") or []),
                bool(last.get("passed")),
            )
        updated = self.db.patch_catalog_horse(fid, {"promote_state": "confirmed"}) or row
        self.db.audit("user", "dust_promote", {"id": fid, "asteroid_id": aid, "dossier": dossier_kind})
        return self._dust_result(
            updated,
            ok=True,
            asteroid_id=aid,
            note="已升为小行星。假设和公式已冻住，出现在棋盘上。不会自动冻住买卖，也不会打开主网。",
        )

    def cancel_dust_promote(self, dust_id: str) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "没有这一条。"}
        if str(row.get("promote_state") or "") != "pending":
            return self._dust_result(row, ok=False, reason="not_pending", note="没有等待确认的升小行星。")
        updated = self.db.patch_catalog_horse(str(row["id"]), {"promote_state": "cancelled"}) or row
        return self._dust_result(updated, ok=True, note="已取消。另一边也不会再显示待确认。")

    def _dust_by_mention(self, text: str) -> dict[str, Any] | None:
        blob = str(text or "")
        for row in self.db.list_catalog_horses():
            name = str(row.get("name") or "")
            if len(name) >= 2 and name in blob:
                return row
            horse_id = str(row.get("id") or "")
            if horse_id and horse_id in blob:
                return row
        return None

    def _dust_rows_where(self, pred: Any) -> list[dict[str, Any]]:
        return [row for row in self.db.list_catalog_horses() if pred(row)]

    def compose_dust_text(self, text: str) -> dict[str, Any]:
        return self.compose_dust(text, parse_sleeve(text))

    def fetch_dust_text(self, text: str) -> dict[str, Any]:
        url = extract_url(text)
        if not url:
            return {"ok": False, "reason": "need_url", "note": "没有看到链接。"}
        return self.fetch_dust_link(url, parse_sleeve(text))

    def complete_dust_text(self, text: str) -> dict[str, Any]:
        body = str(text or "")
        for cut in ("补齐摘要", "补齐正文"):
            if cut in body:
                body = body.split(cut, 1)[-1]
                break
        body = body.lstrip("：: \n").strip()
        named = self._dust_by_mention(text)
        if named is None:
            failed = self._dust_rows_where(blocks_permit)
            if len(failed) == 1:
                named = failed[0]
            elif not failed:
                return {"ok": False, "reason": "unknown_dust", "note": "没有待补齐的摘要。"}
            else:
                names = "、".join(str(row.get("name") or row.get("id")) for row in failed[:6])
                return {"ok": False, "reason": "need_which", "note": f"有多条摘要失败：{names}。点名一条再补。"}
        return self.complete_dust(str(named["id"]), body)

    def permit_dust_text(self, text: str) -> dict[str, Any]:
        named = self._dust_by_mention(text)
        if named is not None:
            return self.permit_dust(str(named["id"]))
        failed = self._dust_rows_where(blocks_permit)
        if len(failed) == 1:
            return self.permit_dust(str(failed[0]["id"]))
        if len(failed) > 1:
            names = "、".join(str(row.get("name") or row.get("id")) for row in failed[:6])
            return {"ok": False, "reason": "need_which", "note": f"有多条摘要没补齐：{names}。点名一条。"}
        open_rows = self._dust_rows_where(
            lambda row: str(row.get("status") or "") in {"draft", "proposed"} and not blocks_permit(row)
        )
        if len(open_rows) == 1:
            return self.permit_dust(str(open_rows[0]["id"]))
        if not open_rows:
            return {"ok": False, "reason": "unknown_dust", "note": "没有待准许的一条。"}
        names = "、".join(str(row.get("name") or row.get("id")) for row in open_rows[:6])
        return {"ok": False, "reason": "need_which", "note": f"有多条可准许：{names}。点名一条。"}

    def _promote_named_or_only(self, text: str, pending_only: bool) -> dict[str, Any] | None:
        named = self._dust_by_mention(text)
        if named is not None:
            return named
        if pending_only:
            rows = self._dust_rows_where(lambda row: str(row.get("promote_state") or "") == "pending")
        else:
            rows = []
            for row in self.db.list_catalog_horses():
                if self._dust_card(row).get("can_promote"):
                    rows.append(row)
        if len(rows) == 1:
            return rows[0]
        if not rows:
            return None
        return {"_many": rows}

    def request_dust_promote_text(self, text: str, origin: str = "pulse") -> dict[str, Any]:
        picked = self._promote_named_or_only(text, pending_only=False)
        if picked is None:
            return {"ok": False, "reason": "unknown_dust", "note": "尘埃云里没有可升的一条。先准许进目录。"}
        if picked.get("_many"):
            names = "、".join(str(row.get("name") or row.get("id")) for row in picked["_many"][:6])
            return {"ok": False, "reason": "need_which", "note": f"有多条可升：{names}。点名一条。"}
        return self.request_dust_promote(str(picked["id"]), origin)

    def confirm_dust_promote_text(self, text: str) -> dict[str, Any]:
        picked = self._promote_named_or_only(text, pending_only=True)
        if picked is None:
            return {"ok": False, "reason": "not_pending", "note": "没有等待确认的升小行星。"}
        if picked.get("_many"):
            names = "、".join(str(row.get("name") or row.get("id")) for row in picked["_many"][:6])
            return {"ok": False, "reason": "need_which", "note": f"有多条待确认：{names}。点名一条再确认。"}
        return self.confirm_dust_promote(str(picked["id"]))

    def cancel_dust_promote_text(self, text: str) -> dict[str, Any]:
        picked = self._promote_named_or_only(text, pending_only=True)
        if picked is None:
            return {"ok": False, "reason": "not_pending", "note": "没有等待确认的升小行星。"}
        if picked.get("_many"):
            names = "、".join(str(row.get("name") or row.get("id")) for row in picked["_many"][:6])
            return {"ok": False, "reason": "need_which", "note": f"有多条待确认：{names}。点名一条再取消。"}
        return self.cancel_dust_promote(str(picked["id"]))

    def propose_plugin(self, name: str, command: str, note: str | None = None) -> dict[str, Any]:
        label = " ".join(str(name or "").split())
        rel = str(command or "").strip()
        if not label or not rel:
            return {"ok": False, "reason": "empty_plugin"}
        row = self.db.add_mcp_plugin(
            "plug_" + uuid.uuid4().hex[:12],
            label[:80],
            rel[:240],
            note=(note or "")[:400] or None,
        )
        return {"ok": True, "plugin": public_plugin(row)}

    def grant_plugin(self, plugin_id: str) -> dict[str, Any]:
        row = self.db.get_mcp_plugin(str(plugin_id or ""))
        if row is None:
            latest = (self.db.list_mcp_plugins("proposed", 1) or [None])[0]
            row = latest
        if row is None:
            return {"ok": False, "reason": "unknown_plugin"}
        granted = self.db.set_mcp_plugin_status(str(row["id"]), "granted")
        return {"ok": True, "plugin": public_plugin(granted)}

    def plugin_call(self, plugin_id: str, payload: Any = None) -> dict[str, Any]:
        row = self.db.get_mcp_plugin(str(plugin_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_plugin"}
        if str(row.get("status") or "") != "granted":
            return {"ok": False, "reason": "need_plugin_grant"}
        return run_plugin(
            self.settings.pulsar_data_dir,
            str(row.get("command") or ""),
            payload,
            allowed=True,
            network_ok=self.has_capability("network"),
        )

    def propose_external(
        self,
        name: str,
        kind: str,
        entry: str,
        *,
        description: str | None = None,
        permission: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        from pulsar.agents.pulse import TOOLS

        return self.external_tools.propose(
            name,
            kind,
            entry,
            description=description,
            permission=permission,
            note=note,
            reserved=reserved_tool_names(TOOLS),
        )

    def grant_external(
        self,
        external_id: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        return self.external_tools.grant(external_id, name)

    def external_call(self, name_or_id: str, payload: Any = None) -> dict[str, Any]:
        return self.external_tools.call(str(name_or_id or ""), payload)

    def capability_status(self) -> dict[str, Any]:
        active = self.db.last_capability_grant("granted")
        proposed = self.db.last_capability_grant("proposed")
        scopes = list((active or {}).get("scopes") or [])
        return {
            "granted": scopes,
            "active": active,
            "proposed": proposed,
            "need_grant": [name for name in WRITE_SCOPES if name not in scopes],
        }

    def has_capability(self, name: str) -> bool:
        active = self.db.last_capability_grant("granted") or {}
        return name in set(active.get("scopes") or [])

    def propose_capabilities(self, scopes: list[Any] | None) -> dict[str, Any]:
        granted, denied = sanitize_scopes([str(item) for item in (scopes or [])])
        wanted = [name for name in granted if name in WRITE_SCOPES]
        if not wanted:
            return {"ok": False, "reason": "empty_scopes", "denied": denied}
        grant_id = "cap_" + uuid.uuid4().hex[:12]
        row = self.db.add_capability_grant(
            grant_id,
            wanted,
            "写工作区 / 终端 / 联网 / 改仓库须人准许。停机和限额仍冻。",
        )
        return {
            "ok": True,
            "grant": row,
            "requested": requested_payload(wanted),
            "denied": denied,
            "frozen": True,
        }

    def grant_capabilities(self, grant_id: str | None, scopes: list[Any] | None = None) -> dict[str, Any]:
        row = self.db.get_capability_grant(grant_id) if grant_id else self.db.last_capability_grant("proposed")
        if row is None:
            return {"ok": False, "reason": "unknown_grant"}
        wanted = scopes if scopes is not None else row.get("scopes")
        granted, denied = sanitize_scopes([str(item) for item in (wanted or [])])
        kept = [name for name in granted if name in WRITE_SCOPES]
        current = list((self.db.last_capability_grant("granted") or {}).get("scopes") or [])
        merged = list(dict.fromkeys([*current, *kept]))
        patched = self.db.patch_capability_grant(str(row["id"]), "granted", merged)
        self.db.audit("pulse", "grant_capabilities", {"id": row["id"], "granted": merged, "denied": denied})
        return {"ok": True, "grant": patched, "granted": merged, "denied": denied}

    def audit_honesty(
        self,
        asteroid_id: str | None = None,
        sleeve_id: str | None = None,
    ) -> dict[str, Any]:
        if asteroid_id:
            stored = self.db.list_asteroid_backtests(asteroid_id=asteroid_id, limit=1)
            metrics = (stored[0].get("metrics") if stored else None) or {}
            if isinstance(metrics, str):
                try:
                    metrics = json.loads(metrics)
                except json.JSONDecodeError:
                    metrics = {}
            row = self.db.get_asteroid(asteroid_id) or {}
            report = audit_metrics(
                metrics if isinstance(metrics, dict) else {},
                sleeve_id=str(row.get("sleeve_id") or sleeve_id or ""),
                symbol=str((metrics or {}).get("symbol") or ""),
            )
            return {"ok": report["ok"], "target": asteroid_id, **report}
        sid = str(sleeve_id or "").strip() or None
        tapes = {
            sleeve.id: getattr(self.markets.get(sleeve.market_id), "tape_source", "synthetic")
            for sleeve in SLEEVES
            if sid is None or sleeve.id == sid
        }
        season = audit_season(
            {
                "data_gaps": data_gaps(tapes, sentiment_ready=bool((self.db.latest_sentiment() or {}).get("ok"))),
                "source_gaps": [],
                "sentiment_used": False,
            }
        )
        return {"ok": season["ok"], "target": sid or "all_sleeves", **season}

    def read_knowledge(self, sleeve_id: str | None = None, asteroid_id: str | None = None) -> dict[str, Any]:
        self.ensure_seed_asteroids()
        catalog = knowledge_catalog(self.db)
        if not sleeve_id and asteroid_id:
            row = self.db.get_asteroid(asteroid_id)
            sleeve_id = str((row or {}).get("sleeve_id") or "") or None
        if not sleeve_id:
            return {"ok": True, "catalog": catalog, "card": None}
        card = sleeve_card(self.db, sleeve_id)
        if not card.get("ok"):
            return {"ok": False, "reason": card.get("reason") or "unknown_sleeve", "catalog": catalog}
        return {"ok": True, "catalog": catalog, "card": card}

    def _current_regime_tag(
        self,
        sleeve_id: str | None,
        symbol: str | None = None,
        *,
        as_of: str | None = None,
    ) -> str | None:
        sid = str(sleeve_id or "").strip()
        sleeve = SLEEVE_BY_ID.get(sid)
        if sleeve is None:
            return None
        from pulsar.datawarehouse.sputnik import format_regime_tag, split_regime

        sym = str(symbol or sleeve.symbol).strip().upper()
        key = (sleeve.id, sym)
        mem_bars = self._bars_by_key.get(key)
        mem_tape = self._cached_watch_tapes().get(key)
        use_mem = bool(mem_bars) and is_research_tape(mem_tape)
        try:
            regime = split_regime(
                mem_bars if use_mem else None,
                sleeve_id=sleeve.id,
                symbol=sym,
                timeframe=quote_timeframe(sleeve.id),
                tape=mem_tape if use_mem else None,
                data_dir=self.settings.pulsar_data_dir,
                as_of=as_of,
            )
            return format_regime_tag(regime)
        except Exception:  # noqa: BLE001
            return None

    def _current_champion_id(self, sleeve_id: str | None) -> str | None:
        sid = str(sleeve_id or "").strip()
        if sid not in SLEEVE_BY_ID:
            return None
        try:
            return champion_id_or_seed(self.db.champion_factor(sid))
        except Exception:  # noqa: BLE001
            return None

    def search_archive(
        self,
        asteroid_id: str | None = None,
        factor_id: str | None = None,
        sleeve_id: str | None = None,
        reason: str | None = None,
        backtest_id: str | None = None,
        q: str | None = None,
        *,
        as_of: str | None = None,
        symbol: str | None = None,
        include_expired: bool = False,
    ) -> dict[str, Any]:
        if asteroid_id:
            self.ensure_seed_asteroids()
        eff_sleeve = sleeve_id
        if not eff_sleeve and asteroid_id:
            ast_row = self.db.get_asteroid(asteroid_id)
            if isinstance(ast_row, dict):
                eff_sleeve = str(ast_row.get("sleeve_id") or "") or None
        found = query_archive(
            self.db,
            asteroid_id=asteroid_id,
            factor_id=factor_id,
            sleeve_id=sleeve_id,
            reason=reason,
            backtest_id=backtest_id,
            q=q,
            as_of=as_of,
            symbol=symbol,
            current_regime=self._current_regime_tag(eff_sleeve, symbol=symbol, as_of=as_of),
            current_champion_id=self._current_champion_id(eff_sleeve),
            include_expired=include_expired,
            memory_index=self.memory_index,
        )
        data_dir = self.settings.pulsar_data_dir
        if data_dir is None:
            return found
        from pulsar.research.experiments import search_records

        ledger = search_records(data_dir, self.db, strategy_id=factor_id)
        rows = list(ledger.get("rows") or [])
        needle = " ".join(str(q or "").split())
        if needle:
            rows = [
                row
                for row in rows
                if needle in json.dumps(row, ensure_ascii=False, default=str)
            ]
        found["experiments"] = rows
        found["reports"] = [row for row in rows if row.get("source") == "report"]
        return found

    def search_experiments(
        self,
        strategy_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
        market_state: str | None = None,
    ) -> dict[str, Any]:
        from pulsar.research.experiments import search_records

        return search_records(
            self.settings.pulsar_data_dir,
            self.db,
            strategy_id=strategy_id,
            start=start,
            end=end,
            market_state=market_state,
        )

    def monitor_decay(self, *, now=None, force: bool = False) -> dict[str, Any]:
        """Independent decay entry. Default every two weeks; skip if not due."""
        from pulsar.research.decay import run_decay_monitor

        return run_decay_monitor(self, now=now, force=force)

    def forget(self, memory_id: Any) -> dict[str, Any]:
        try:
            mid = int(memory_id)
        except (TypeError, ValueError):
            return {"ok": False, "reason": "unknown_memory"}
        if not self.db.delete_pulse_memory(mid):
            return {"ok": False, "reason": "unknown_memory"}
        self.memory_index.delete_doc("pulse_memories", mid)
        return {"ok": True, "memory_id": mid}

    def add_watch(self, sleeve_id: str | None, symbol: str) -> dict[str, Any]:
        raw_sleeve = str(sleeve_id or "").strip()
        if raw_sleeve and raw_sleeve not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve"}
        name = _clean_symbol(symbol)
        if not name:
            return {"ok": False, "reason": "bad_symbol"}
        if raw_sleeve:
            resolved_sleeve = raw_sleeve
            if not symbol_fits_sleeve(resolved_sleeve, name):
                return {
                    "ok": False,
                    "reason": "cross_sleeve",
                    "symbol": name,
                    "sleeve_id": resolved_sleeve,
                    "belongs_to": infer_sleeve(name),
                }
        else:
            inferred = infer_sleeve(name)
            if not inferred or inferred not in SLEEVE_BY_ID:
                return {"ok": False, "reason": "unknown_symbol", "symbol": name}
            resolved_sleeve = inferred
        visible = set(self._display_watchlist(resolved_sleeve))
        if name in visible:
            return {
                "ok": False,
                "reason": "already_watched",
                "symbol": name,
                "sleeve_id": resolved_sleeve,
            }
        prefs = self.db.list_tape_watch_prefs(resolved_sleeve)
        max_order = max((int(p.get("sort_order") or 0) for p in prefs if not p.get("hidden")), default=-1)
        if name in watchlist_for(resolved_sleeve):
            self.db.upsert_tape_watch_pref(
                resolved_sleeve, name, hidden=False, sort_order=max_order + 1
            )
        else:
            self.db.add_tape_watch(resolved_sleeve, name)
            if prefs:
                self.db.upsert_tape_watch_pref(
                    resolved_sleeve, name, hidden=False, sort_order=max_order + 1
                )
        self._watch_rows = []
        self._screen_rows = []
        self._watch_at = 0.0
        return {
            "ok": True,
            "symbol": name,
            "sleeve_id": resolved_sleeve,
            "tape": self.tape_board(force=True),
        }

    def remove_watch(
        self,
        sleeve_id: str,
        symbol: str,
        *,
        allow_seed: bool = False,
    ) -> dict[str, Any]:
        name = _clean_symbol(symbol)
        if sleeve_id not in SLEEVE_BY_ID or not name:
            return {"ok": False, "reason": "unknown_watch"}
        if name in watchlist_for(sleeve_id):
            if not allow_seed:
                return {"ok": False, "reason": "seed_watch_locked"}
            if name not in self._display_watchlist(sleeve_id):
                return {"ok": False, "reason": "unknown_watch"}
            self.db.upsert_tape_watch_pref(sleeve_id, name, hidden=True, sort_order=0)
        else:
            if not self.db.delete_tape_watch(sleeve_id, name):
                return {"ok": False, "reason": "unknown_watch"}
            self.db.delete_tape_watch_pref(sleeve_id, name)
        self._watch_rows = []
        self._screen_rows = []
        self._watch_at = 0.0
        return {"ok": True, "symbol": name, "sleeve_id": sleeve_id, "tape": self.tape_board(force=True)}

    def reorder_watch(
        self,
        sleeve_id: str,
        symbols: list[str],
        *,
        allow_seed: bool = False,
    ) -> dict[str, Any]:
        sid = str(sleeve_id or "").strip()
        if sid not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve"}
        cleaned: list[str] = []
        for raw in symbols or []:
            name = _clean_symbol(str(raw or ""))
            if not name:
                return {"ok": False, "reason": "bad_symbol"}
            if not symbol_fits_sleeve(sid, name):
                return {
                    "ok": False,
                    "reason": "cross_sleeve",
                    "symbol": name,
                    "sleeve_id": sid,
                    "belongs_to": infer_sleeve(name),
                }
            if name not in cleaned:
                cleaned.append(name)
        seeds = list(watchlist_for(sid))
        missing_seeds = [seed for seed in seeds if seed not in cleaned]
        if missing_seeds and not allow_seed:
            return {
                "ok": False,
                "reason": "seed_watch_locked",
                "sleeve_id": sid,
                "missing_seeds": missing_seeds,
            }
        seed_set = set(seeds)
        existing_custom = {
            _clean_symbol(str(row.get("symbol") or ""))
            for row in self.db.list_tape_watch(sid)
        }
        for old_custom in existing_custom:
            if old_custom and old_custom not in cleaned:
                self.db.delete_tape_watch(sid, old_custom)
                self.db.delete_tape_watch_pref(sid, old_custom)
        for sym in cleaned:
            if sym not in seed_set and sym not in existing_custom:
                self.db.add_tape_watch(sid, sym)
        for idx, sym in enumerate(cleaned):
            self.db.upsert_tape_watch_pref(sid, sym, hidden=False, sort_order=idx)
        for seed in missing_seeds:
            self.db.upsert_tape_watch_pref(sid, seed, hidden=True, sort_order=0)
        self._watch_rows = []
        self._screen_rows = []
        self._watch_at = 0.0
        return {
            "ok": True,
            "sleeve_id": sid,
            "symbols": cleaned,
            "tape": self.tape_board(force=True),
        }

    def _backtest_universe(self, sleeve_id: str, legs: list[str]) -> list[str]:
        names: list[str] = []
        sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
        sid = sleeve.id if sleeve else sleeve_id
        if sleeve:
            names.append(sleeve.symbol)
        extras = [str(row.get("symbol") or "") for row in self.db.list_tape_watch(sid)]
        for symbol in extras:
            name = str(symbol or "").strip().upper()
            if name and name not in names and symbol_fits_sleeve(sid, name):
                names.append(name)
        if sid == "us_equity":
            # 关注名单展示上限。美股策略买卖不走这里，走本机研究日线。
            for symbol in selection_universe(sid, extras):
                if symbol not in names:
                    names.append(symbol)
            return names[:12]
        if not self._screen_rows:
            self.screen_quotes()
        group = next((row for row in self._screen_rows if row.get("sleeve_id") == sid), None)
        quotes = list((group or {}).get("symbols") or [])
        bars_map = {
            str(item.get("symbol") or ""): self._bars_by_key.get((sid, str(item.get("symbol") or "")), [])
            for item in quotes
        }
        specs = {spec.id: spec for spec in screening_specs()}
        chosen = next((fid for fid in legs if fid in specs), None)
        picked = pick_symbols(specs[chosen], quotes, bars_map) if chosen else []
        for symbol in picked:
            if symbol not in names:
                names.append(symbol)
        for symbol in watchlist_for(sid, extras):
            if symbol not in names:
                names.append(symbol)
        return names[:12]

    def _file_result_report(
        self,
        metrics: dict[str, Any],
        *,
        strategy_id: str,
        sleeve_id: str,
        reasons: list[str] | None = None,
    ) -> dict[str, Any] | None:
        return file_from_metrics(
            self.settings.pulsar_data_dir,
            self.db,
            metrics,
            strategy_id=strategy_id,
            sleeve_id=sleeve_id,
            reasons=reasons,
            settings=self.settings,
        )

    def _file_research_reports(self, records: list[Any]) -> list[dict[str, Any]]:
        filed: list[dict[str, Any]] = []
        for rec in records:
            report = getattr(rec, "report", None)
            factor = getattr(rec, "factor", None)
            if report is None or factor is None or getattr(factor, "kind", "") == "noise":
                continue
            row = self._file_result_report(
                report.metrics or {},
                strategy_id=str(factor.id),
                sleeve_id=str(rec.sleeve_id),
                reasons=list(report.reasons or []),
            )
            if row:
                filed.append(row)
        return filed

    def _drawdown_reports(self) -> list[dict[str, Any]]:
        data_dir = self.settings.pulsar_data_dir
        if data_dir is None:
            return []
        try:
            return list((ReportStore(data_dir).search().get("rows") or []))
        except OSError:
            return []

    def _backtest_cap_block(self) -> dict[str, Any] | None:
        caps = self.assembly_caps()
        if self._assembly_backtests >= caps["backtests_per_round"]:
            fail = cap_failure(
                "backtests_per_round",
                n=self._assembly_backtests,
                cap=caps["backtests_per_round"],
            )
            fail["reply"] = reply_backtest_full(
                cap=caps["backtests_per_round"],
                suggest=suggest_raise(caps["backtests_per_round"]),
            )
            return fail
        return None

    def backtest_asteroid(
        self,
        asteroid_id: str,
        window: str | None = None,
        start: str | None = None,
        end: str | None = None,
        style: str | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        snapshot_id: str | None = None,
        snapshot_ids: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return self._backtest_subject(
            asteroid_id=asteroid_id,
            dust_id="",
            window=window,
            start=start,
            end=end,
            style=style,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            snapshot_id=snapshot_id,
            snapshot_ids=snapshot_ids,
        )

    def backtest_dust(
        self,
        dust_id: str,
        window: str | None = None,
        start: str | None = None,
        end: str | None = None,
        style: str | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
    ) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust", "note": "尘埃云里没有这一条。"}
        if blocks_permit(row) or not is_computable(row) or str(row.get("status") or "") != "granted":
            return self._dust_result(
                row,
                ok=False,
                reason="not_ready",
                note="还没进目录，或引擎不会算，或摘要没补齐。先准许进目录，才能回测。",
            )
        sleeve_id = str(row.get("sleeve_id") or "")
        if sleeve_id not in SLEEVE_BY_ID:
            return self._dust_result(row, ok=False, reason="need_sleeve", note="这条还没有资产线。")
        self.bind_catalog()
        walked = self._backtest_subject(
            asteroid_id="",
            dust_id=str(row["id"]),
            window=window,
            start=start,
            end=end,
            style=style,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            sleeve_id=sleeve_id,
            legs_in=[str(row["id"])],
        )
        fresh = self.db.get_catalog_horse(str(row["id"]))
        if not walked.get("ok"):
            return self._dust_result(
                fresh or row,
                ok=False,
                reason=walked.get("reason"),
                note="回测没有写成。没有编 K 线，也没有升成小行星。",
                placed_fills=False,
            )
        return self._dust_result(
            fresh or row,
            ok=True,
            placed_fills=False,
            last_backtest=walked.get("backtest"),
            backtest=walked.get("backtest"),
            chart=walked.get("chart"),
            bars=walked.get("bars") or [],
            overlays=walked.get("overlays") or [],
            indicators=walked.get("indicators") or [],
            trade_list=walked.get("trade_list") or [],
            holdout_start_ts=walked.get("holdout_start_ts"),
            symbols=walked.get("symbols") or [],
            note="回测已写明。对照现任冠军。没有升成小行星，也没有打开主网。",
        )

    def _backtest_subject(
        self,
        *,
        asteroid_id: str,
        dust_id: str,
        window: str | None = None,
        start: str | None = None,
        end: str | None = None,
        style: str | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        snapshot_id: str | None = None,
        snapshot_ids: dict[str, str] | None = None,
        sleeve_id: str = "",
        legs_in: list[str] | None = None,
    ) -> dict[str, Any]:
        if dust_id:
            blocked = self._backtest_cap_block()
            if blocked is not None:
                return blocked
            sleeve = resolve_sleeve(sleeve_id)
            if sleeve is None:
                return {"ok": False, "reason": "unknown_sleeve"}
            legs = [str(item) for item in (legs_in or []) if item]
            style = normalize_style(style or "conservative")
            sl, tp = resolve_stops(style, stop_loss_pct, take_profit_pct)
        else:
            self.ensure_seed_asteroids()
            row = self.db.get_asteroid(asteroid_id)
            if row is None:
                return {"ok": False, "reason": "unknown_asteroid"}
            blocked = self._gate_unconfirmed(asteroid_id)
            if blocked is not None:
                return blocked
            capped = self._backtest_cap_block()
            if capped is not None:
                return capped
            sleeve = resolve_sleeve(row["sleeve_id"])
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
        conclusion_id = f"backtest_{asteroid_id or dust_id}"
        data_dir = self.settings.pulsar_data_dir
        feed: dict[str, str] = dict(snapshot_ids) if snapshot_ids is not None else {}
        primary_key = snapshot_feed_key(sleeve.market_id, sleeve.symbol, tf)
        if snapshot_id:
            feed[primary_key] = str(snapshot_id)
        replay_only = snapshot_id is not None or snapshot_ids is not None
        packed = load_research_bars(
            data_dir,
            market,
            sleeve.symbol,
            sleeve_id=sleeve.id,
            snapshot_ids=feed,
            conclusion_id=conclusion_id,
            window=None if (not replay_only) or primary_key in feed else guessed,
            start=None,
            end=None,
        )
        load_state = str(packed.get("state") or "")
        if packed.get("qualified") is False or load_state == "unqualified":
            return {
                "ok": False,
                "reason": "unqualified",
                "reasons": list(packed.get("reasons") or []),
                "placed_fills": False,
            }
        if load_state in {"missing", "fetch_error"} and not packed.get("bars"):
            return {
                "ok": False,
                "reason": load_state,
                "reasons": list(packed.get("reasons") or []),
                "error": packed.get("error"),
                "placed_fills": False,
            }
        bars = list(packed.get("bars") or [])
        snapshot_id = packed.get("snapshot_id")
        tape = packed.get("tape") or getattr(market, "tape_source", "synthetic")
        if replay_only:
            history = classify_history(
                sleeve.id,
                sleeve.symbol,
                bars,
                tape=tape,
                pull_limit=research_bar_limit(sleeve.id),
                listed_from=listed_from_for_symbol(sleeve.symbol, data_dir=data_dir)
                if sleeve.id == "us_equity"
                else None,
                as_of=window_as_of(bars, end),
            )
        else:
            history = self._classify_symbol(sleeve.id, sleeve.symbol, bars=bars, tape=tape)
            if not history.admit_eval:
                return {
                    "ok": False,
                    "reason": history.reason,
                    "history": history.as_dict(),
                    "placed_fills": False,
                }
        resolved = resolve_window(
            timeframe=tf,
            bars=bars,
            window="max" if replay_only else window,
            start=None if replay_only else start,
            end=None if replay_only else end,
        )
        before = self.db.fetchone("SELECT COUNT(*) AS n FROM orders") or {"n": 0}
        bench = self._sleeve_benchmark(sleeve.id)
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
            benchmark_spec=bench,
            window_start=resolved["start"] if resolved.get("id") != "max" else None,
            window_end=resolved["end"] if resolved.get("id") != "max" else None,
        )
        pub = public_window(resolved)
        report.metrics.update(pub)
        if bars:
            actual_start = str(report.metrics.get("first_ts") or "")[:10] or bars[0].ts.date().isoformat()
            actual_end = str(report.metrics.get("last_ts") or "")[:10] or bars[-1].ts.date().isoformat()
            report.metrics["actual_start"] = actual_start
            report.metrics["actual_end"] = actual_end
            req_start = pub.get("start")
            report.metrics["window_truncated"] = bool(req_start and actual_start > str(req_start))
        report.metrics["style"] = style
        report.metrics["stop_loss_pct"] = sl
        report.metrics["take_profit_pct"] = tp
        stamp_history(report.metrics, history)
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
        extras[0]["snapshot_id"] = snapshot_id
        universe_names = self._backtest_universe(sleeve.id, legs)
        for symbol in universe_names:
            if symbol == sleeve.symbol:
                continue
            extra_key = snapshot_feed_key(sleeve.market_id, symbol, tf)
            if replay_only and extra_key not in feed:
                continue
            other_packed = load_research_bars(
                data_dir,
                market,
                symbol,
                sleeve_id=sleeve.id,
                snapshot_ids=feed,
                conclusion_id=conclusion_id,
                window=None if (not replay_only) or extra_key in feed else guessed,
                start=None,
                end=None,
            )
            if other_packed.get("qualified") is False:
                continue
            other = list(other_packed.get("bars") or [])
            other_tape = other_packed.get("tape") or tape
            extra_history = (
                classify_history(
                    sleeve.id,
                    symbol,
                    other,
                    tape=other_tape,
                    pull_limit=research_bar_limit(sleeve.id),
                    listed_from=listed_from_for_symbol(symbol, data_dir=data_dir)
                    if sleeve.id == "us_equity"
                    else None,
                    as_of=window_as_of(other, end),
                )
                if replay_only
                else self._classify_symbol(sleeve.id, symbol, bars=other, tape=other_tape)
            )
            if not extra_history.admit_eval:
                continue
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
                benchmark_spec=bench,
                window_start=resolved["start"] if resolved.get("id") != "max" else None,
                window_end=resolved["end"] if resolved.get("id") != "max" else None,
            )
            extra.metrics["snapshot_id"] = other_packed.get("snapshot_id")
            stamp_history(extra.metrics, extra_history)
            need = 80 if tf.startswith("1d") else 200
            if int((extra.metrics or {}).get("bar_count") or 0) >= need:
                extra_row = universe_row(extra)
                extra_row["snapshot_id"] = other_packed.get("snapshot_id")
                extras.append(extra_row)
        report.metrics["snapshot_id"] = snapshot_id
        report.metrics["snapshot_ids"] = dict(feed)
        report.metrics["universe"] = extras
        if asteroid_id:
            report.metrics["asteroid_id"] = asteroid_id
        if dust_id:
            report.metrics["dust_id"] = dust_id
        mining_day = window_as_of(bars, end)
        mining_estimate = None
        if sleeve.id == "us_equity":
            mining_estimate = estimate_factor_on_mining(
                legs,
                sleeve_id=sleeve.id,
                as_of=mining_day,
                data_dir=self.settings.pulsar_data_dir,
                fee_bps=sleeve.fee_bps,
                style=style,
                evaluate=True,
            )
        stamp_mining_fetch(
            report.metrics,
            sleeve_id=sleeve.id,
            as_of=mining_day,
            data_dir=self.settings.pulsar_data_dir,
            estimate=mining_estimate,
        )
        if report.metrics.get("packet") is not None or report.metrics.get("primary"):
            attach_packet(report)
        honesty = audit_metrics(report.metrics, sleeve_id=sleeve.id, symbol=sleeve.symbol)
        report.metrics["honesty"] = {key: honesty[key] for key in ("ok", "gaps", "synthetic", "tape") if key in honesty}
        packed_metrics = persistable_research_metrics(report.metrics)
        subject_key = f"ast:{asteroid_id}" if asteroid_id else f"dust:{dust_id}"
        symbols_list = [
            str(item.get("symbol"))
            for item in extras
            if isinstance(item, dict) and item.get("symbol")
        ] or [sleeve.symbol]
        primary_chart = self._chart_payload_from_metrics(
            report.metrics,
            subject_key=subject_key,
            symbols=symbols_list,
        )
        if asteroid_id:
            stored = self.db.add_asteroid_backtest(
                f"bt_{uuid.uuid4().hex[:12]}",
                asteroid_id,
                sleeve.id,
                legs,
                style,
                packed_metrics,
                report.reasons,
                report.passed,
            )
        else:
            labels = {item["sleeve"]: item["label"] for item in build_incumbents(self.db)}
            verdict = verdict_from_metrics(packed_metrics, labels.get(sleeve.id) or "—")
            stored = {
                "id": f"bt_{uuid.uuid4().hex[:12]}",
                "dust_id": dust_id,
                "sleeve_id": sleeve.id,
                "factor_ids": list(legs),
                "style": style,
                "metrics": packed_metrics,
                "reasons": list(report.reasons or []),
                "passed": bool(report.passed),
            }
            self._save_dossier(dust_id, {"last_backtest": stored, "verdict_zh": verdict})
        bt_id = str(stored.get("id") or "latest")
        self._chart_cache[(subject_key, sleeve.symbol, bt_id)] = primary_chart
        self._chart_cache[(subject_key, sleeve.symbol, "latest")] = primary_chart
        returned_bt = dict(stored)
        returned_bt["metrics"] = {
            **dict(stored.get("metrics") or {}),
            "bars": primary_chart["bars"],
            "overlays": primary_chart["overlays"],
            "indicators": primary_chart["indicators"],
            "trade_list": primary_chart["trade_list"],
            "holdout_start_ts": primary_chart["holdout_start_ts"],
        }
        after = self.db.fetchone("SELECT COUNT(*) AS n FROM orders") or {"n": 0}
        self.db.audit(
            "pulse",
            "backtest",
            {
                "asteroid_id": asteroid_id or None,
                "dust_id": dust_id or None,
                "passed": report.passed,
                "placed_fills": False,
                "honesty_ok": honesty["ok"],
            },
        )
        filed = self._file_result_report(
            report.metrics,
            strategy_id=asteroid_id or dust_id,
            sleeve_id=sleeve.id,
            reasons=list(report.reasons or []),
        )
        self._assembly_backtests += 1
        return {
            "ok": True,
            "placed_fills": False,
            "orders_unchanged": int(before.get("n") or 0) == int(after.get("n") or 0),
            "backtest": returned_bt,
            "chart": primary_chart,
            "bars": primary_chart["bars"],
            "overlays": primary_chart["overlays"],
            "indicators": primary_chart["indicators"],
            "trade_list": primary_chart["trade_list"],
            "holdout_start_ts": primary_chart["holdout_start_ts"],
            "symbols": symbols_list,
            "honesty": honesty,
            "report": _public_result_report(filed),
            "history": history.as_dict(),
            "backtest_slots_left": max(
                0, self.assembly_caps()["backtests_per_round"] - self._assembly_backtests
            ),
        }

    def _chart_payload_from_metrics(
        self,
        metrics: dict[str, Any],
        *,
        subject_key: str,
        symbols: list[str],
    ) -> dict[str, Any]:
        tape = str(metrics.get("tape") or "unavailable")
        holdout_ts = metrics.get("holdout_start_ts") or metrics.get("oos_first_ts")
        return {
            "ok": True,
            "mode": "backtest",
            "subject": subject_key,
            "symbol": str(metrics.get("symbol") or ""),
            "symbols": list(symbols),
            "sleeve_id": str(metrics.get("sleeve_id") or ""),
            "timeframe": str(metrics.get("timeframe") or ""),
            "tape": tape,
            "tape_zh": tape_label_zh(tape),
            "fill_clock": "next_bar_close",
            "holdout_start_ts": holdout_ts,
            "first_ts": metrics.get("first_ts"),
            "last_ts": metrics.get("last_ts"),
            "bar_count": len(metrics.get("bars") or []),
            "bars": list(metrics.get("bars") or []),
            "overlays": list(metrics.get("overlays") or []),
            "indicators": list(metrics.get("indicators") or []),
            "trade_list": list(metrics.get("trade_list") or []),
            "trades_omitted": int(metrics.get("trades_omitted") or 0),
            "sharpe": metrics.get("sharpe"),
            "total_return": metrics.get("total_return"),
            "max_drawdown": metrics.get("max_drawdown"),
        }

    def _subject_chart(
        self,
        *,
        subject_key: str,
        sleeve_id: str,
        legs: list[str],
        backtest: dict[str, Any] | None,
        symbol: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(backtest, dict):
            return {"ok": False, "reason": "no_backtest"}
        sleeve = resolve_sleeve(sleeve_id) or SLEEVE_BY_ID.get(sleeve_id)
        if sleeve is None:
            return {"ok": False, "reason": "unknown_sleeve"}
        metrics = backtest.get("metrics") if isinstance(backtest.get("metrics"), dict) else {}
        universe_rows = [
            row for row in (metrics.get("universe") or []) if isinstance(row, dict) and row.get("symbol")
        ]
        symbols_list = [str(row["symbol"]) for row in universe_rows] or [sleeve.symbol]
        target = _clean_symbol(symbol) if symbol else str(metrics.get("symbol") or sleeve.symbol)
        if not target or (
            target not in symbols_list and not symbol_fits_sleeve(sleeve.id, target)
        ):
            return {"ok": False, "reason": "unknown_symbol", "symbols": symbols_list}
        bt_id = str(backtest.get("id") or "latest")
        cached = self._chart_cache.get((subject_key, target, bt_id)) or self._chart_cache.get(
            (subject_key, target, "latest")
        )
        if cached is not None:
            return {**cached, "symbols": symbols_list}
        tf = quote_timeframe(sleeve.id)
        feed = dict(metrics.get("snapshot_ids") or {})
        uni_row = next((row for row in universe_rows if str(row.get("symbol")) == target), None)
        snap_id = (uni_row or {}).get("snapshot_id") or feed.get(
            snapshot_feed_key(sleeve.market_id, target, tf)
        )
        win_id = metrics.get("window_id")
        start = metrics.get("start")
        end = metrics.get("end")
        guessed = resolve_window(
            timeframe=tf,
            bars=[],
            window=None if win_id == "custom" else win_id,
            start=start,
            end=end,
        )
        bars: list[Any] = []
        tape = "unavailable"
        qualified = True
        data_dir = self.settings.pulsar_data_dir
        if snap_id and data_dir is not None:
            sid = str(snap_id)
            snap_meta = self.snapshot_get(sid)
            if snap_meta.get("ok"):
                try:
                    assert_snapshot_match(snap_meta, symbol=target, timeframe=tf)
                    bars = load_snapshot_bars(data_dir, sid)
                    tape = str(snap_meta.get("tape") or "unavailable")
                except (KeyError, SnapshotMismatchError, SnapshotFrozenError, ValueError):
                    bars = []
                    tape = "unavailable"
        else:
            local = self._load_local_tape(sleeve.id, target)
            bars = list(local.get("bars") or [])
            tape = str(local.get("tape") or "unavailable") if bars else "unavailable"
            qualified = local.get("qualified") is not False
            if bars and is_research_tape(tape):
                limit = research_bar_limit(
                    sleeve.id,
                    window=guessed if win_id not in {None, "", "max"} else None,
                )
                if len(bars) > limit:
                    bars = bars[-limit:]
        if not bars or not qualified or not is_research_tape(tape):
            return {
                "ok": True,
                "mode": "backtest",
                "subject": subject_key,
                "symbol": target,
                "symbols": symbols_list,
                "sleeve_id": sleeve.id,
                "timeframe": tf,
                "tape": "unavailable",
                "tape_zh": tape_label_zh("unavailable"),
                "fill_clock": "next_bar_close",
                "holdout_start_ts": None,
                "first_ts": None,
                "last_ts": None,
                "bar_count": 0,
                "bars": [],
                "overlays": [],
                "indicators": [],
                "trade_list": [],
                "trades_omitted": 0,
            }
        resolved = resolve_window(
            timeframe=tf,
            bars=bars,
            window=None if (snap_id or win_id == "custom") else win_id,
            start=None if snap_id else start,
            end=None if snap_id else end,
        )
        style = normalize_style(backtest.get("style") or metrics.get("style"))
        sl = metrics.get("stop_loss_pct")
        tp = metrics.get("take_profit_pct")
        sl_val, tp_val = resolve_stops(style, sl, tp)
        bench = self._sleeve_benchmark(sleeve.id)
        report = evaluate_planet(
            legs,
            bars,
            sleeve.fee_bps,
            style,
            symbol=target,
            sleeve_id=sleeve.id,
            timeframe=tf,
            tape=tape,
            primary=True,
            stop_loss_pct=sl_val,
            take_profit_pct=tp_val,
            include_legs=False,
            benchmark_spec=bench,
            window_start=resolved["start"] if resolved.get("id") != "max" else None,
            window_end=resolved["end"] if resolved.get("id") != "max" else None,
        )
        chart = self._chart_payload_from_metrics(
            report.metrics,
            subject_key=subject_key,
            symbols=symbols_list,
        )
        self._chart_cache[(subject_key, target, bt_id)] = chart
        return chart

    def dust_chart(self, dust_id: str, *, symbol: str | None = None) -> dict[str, Any]:
        row = self.db.get_catalog_horse(str(dust_id or ""))
        if row is None:
            return {"ok": False, "reason": "unknown_dust"}
        dossier = self._horse_dossier(row)
        bt = dossier.get("last_backtest") if isinstance(dossier.get("last_backtest"), dict) else None
        if bt is None:
            return {"ok": False, "reason": "no_backtest"}
        return self._subject_chart(
            subject_key=f"dust:{dust_id}",
            sleeve_id=str(row.get("sleeve_id") or ""),
            legs=[str(row["id"])],
            backtest=bt,
            symbol=symbol,
        )

    def asteroid_chart(
        self,
        asteroid_id: str,
        *,
        symbol: str | None = None,
        mode: str = "backtest",
    ) -> dict[str, Any]:
        chosen_mode = str(mode or "backtest").strip().lower()
        if chosen_mode not in {"backtest", "sandbox"}:
            return {"ok": False, "reason": "bad_mode"}
        self.ensure_seed_asteroids()
        row = self.db.get_asteroid(asteroid_id)
        if row is None:
            return {"ok": False, "reason": "unknown_asteroid"}
        if chosen_mode == "backtest":
            bt = self.db.last_asteroid_backtest(asteroid_id)
            if bt is None:
                return {"ok": False, "reason": "no_backtest"}
            return self._subject_chart(
                subject_key=f"ast:{asteroid_id}",
                sleeve_id=str(row.get("sleeve_id") or ""),
                legs=parse_legs(row),
                backtest=bt,
                symbol=symbol,
            )
        freeze = self.db.get_sandbox_freeze(asteroid_id)
        if freeze is None:
            return {"ok": False, "reason": "not_frozen"}
        sleeve = resolve_sleeve(str(row.get("sleeve_id") or "")) or SLEEVE_BY_ID.get(
            str(row.get("sleeve_id") or "")
        )
        if sleeve is None:
            return {"ok": False, "reason": "unknown_sleeve"}
        sample_n = self._freeze_second_sample_n(freeze)
        pub = self._freeze_public_row(freeze, row, sample_n)
        all_fills = list(pub.get("fills") or [])
        symbols_list: list[str] = [sleeve.symbol]
        for fill in all_fills:
            sym = str(fill.get("symbol") or "").upper()
            if sym and sym not in symbols_list:
                symbols_list.append(sym)
        target = _clean_symbol(symbol) if symbol else symbols_list[0]
        if not target or (
            target not in symbols_list and not symbol_fits_sleeve(sleeve.id, target)
        ):
            return {"ok": False, "reason": "unknown_symbol", "symbols": symbols_list}
        if target not in symbols_list:
            symbols_list.append(target)
        local = self._load_local_tape(sleeve.id, target)
        raw_bars = list(local.get("bars") or [])
        tape = str(local.get("tape") or "unavailable") if raw_bars else "unavailable"
        from pulsar.backtest.charts import serialize_bars

        bars = serialize_bars(raw_bars, tape=tape)
        if not bars:
            tape = "unavailable"
        filtered_fills = [fill for fill in all_fills if str(fill.get("symbol") or "").upper() == target]
        return {
            "ok": True,
            "mode": "sandbox",
            "asteroid_id": asteroid_id,
            "symbol": target,
            "symbols": symbols_list,
            "sleeve_id": sleeve.id,
            "timeframe": quote_timeframe(sleeve.id),
            "tape": tape,
            "tape_zh": tape_label_zh(tape),
            "fill_clock": "next_bar_open_plus_costs",
            "cutoff_ts": freeze.get("cutoff_ts"),
            "bar_count": len(bars),
            "bars": bars,
            "fills": filtered_fills,
            "trade_list": [],
            "overlays": [],
            "indicators": [],
        }

    def mining_universe_as_of(self, sleeve_id: str, as_of: str | None = None) -> dict[str, Any]:
        """Exact-time mining universe. Selection/watchlist is not replaced."""

        return load_mining_universe(
            sleeve_id,
            as_of,
            data_dir=self.settings.pulsar_data_dir,
        )

    def research_mining_names(self, sleeve_id: str, as_of: str | None = None) -> list[dict[str, Any]]:
        """US equity research name-fetch at an exact as_of. Not SCREEN, not the watchlist."""

        return research_mining_names(
            sleeve_id,
            as_of,
            data_dir=self.settings.pulsar_data_dir,
        )

    def universe_display(self, sleeve_id: str = "us_equity", as_of: str | None = None) -> dict[str, Any]:
        """Read-only mining vs selection payload for Spinning. No RAG, no live pull."""

        return universe_display(
            sleeve_id,
            as_of,
            data_dir=self.settings.pulsar_data_dir,
        )

    def membership_as_of(
        self,
        sleeve_id: str = "us_equity",
        as_of: str | None = None,
        *,
        live_pull: bool = False,
    ) -> dict[str, Any]:
        """历史成员表只读。走数仓门面，不拉全量。"""

        from pulsar.datawarehouse import membership_as_of as read_membership

        return read_membership(
            sleeve_id,
            as_of,
            data_dir=self.settings.pulsar_data_dir,
            live_pull=live_pull,
        )

    def tape_coverage(self, sleeve_id: str = "us_equity", *, live_pull: bool = False) -> dict[str, Any]:
        """本机研究档覆盖。不返回 K 线。"""

        from pulsar.datawarehouse import tape_coverage as read_coverage

        return read_coverage(
            sleeve_id,
            data_dir=self.settings.pulsar_data_dir,
            live_pull=live_pull,
        )

    def gaps_tail(
        self,
        sleeve_id: str = "us_equity",
        limit: int = 6,
        *,
        live_pull: bool = False,
    ) -> dict[str, Any]:
        """缺口尾巴。不编 K 线。"""

        from pulsar.datawarehouse import gaps_tail as read_gaps

        return read_gaps(
            sleeve_id,
            limit,
            data_dir=self.settings.pulsar_data_dir,
            live_pull=live_pull,
        )

    def snapshot_get(self, snapshot_id: str) -> dict[str, Any]:
        """冻结说明。不带整段 K 线。"""

        from pulsar.datawarehouse import snapshot_get as read_snapshot

        return read_snapshot(snapshot_id, data_dir=self.settings.pulsar_data_dir)

    def datawarehouse_page(
        self,
        as_of: str | None = None,
        limit: int = 8,
        *,
        live_pull: bool = False,
    ) -> dict[str, Any]:
        """数据后台整页。只读，不拉全量。"""

        from pulsar.datawarehouse import warehouse_page

        if live_pull:
            return warehouse_page(
                as_of=as_of,
                limit=limit,
                data_dir=self.settings.pulsar_data_dir,
                live_pull=True,
            )
        board = self.tape_board()
        return warehouse_page(
            as_of=as_of,
            limit=limit,
            data_dir=self.settings.pulsar_data_dir,
            live_pull=False,
            db=self.db,
            watchlist=board.get("watchlist") or [],
            bars_by_key=self._bars_by_key,
            tape_by_key=self._cached_watch_tapes(),
        )

    def sputnik_context(
        self,
        sleeve_id: str = "us_equity",
        symbol: str | None = None,
        as_of: str | None = None,
        *,
        limit: int = 6,
        live_pull: bool = False,
    ) -> dict[str, Any]:
        """全 Agent 统一只读门面：成员、覆盖、缺口、环境与投研笔记。"""

        from pulsar.datawarehouse import sputnik_context as read_sputnik

        return read_sputnik(
            sleeve_id,
            symbol,
            as_of,
            db=self.db,
            data_dir=self.settings.pulsar_data_dir,
            bars_by_key=self._bars_by_key,
            tape_by_key=self._cached_watch_tapes(),
            limit=limit,
            live_pull=live_pull,
        )

    def list_sputnik_intel(
        self,
        *,
        sleeve_id: str | None = None,
        symbol: str | None = None,
        kind: str | None = None,
        limit: int = 40,
    ) -> dict[str, Any]:
        from pulsar.datawarehouse.sputnik import INTEL_KINDS, INTEL_NOTE, sputnik_intel_list

        sid = str(sleeve_id or "").strip() or None
        if sid and sid not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve"}
        k = str(kind or "").strip() or None
        if k and k not in INTEL_KINDS:
            return {"ok": False, "reason": "bad_kind"}
        sym = _clean_symbol(symbol) if symbol and str(symbol).strip() else None
        items = sputnik_intel_list(self.db, sleeve_id=sid, symbol=sym, kind=k, limit=limit)
        return {
            "ok": True,
            "promotion_eligible": False,
            "note": INTEL_NOTE,
            "items": items,
        }

    def add_sputnik_intel(
        self,
        *,
        sleeve_id: str | None = None,
        symbol: str | None = None,
        kind: str,
        title: str,
        body: str,
        source: str,
        published_at: str | None = None,
    ) -> dict[str, Any]:
        from pulsar.datawarehouse.sputnik import INTEL_KINDS, INTEL_NOTE

        k = str(kind or "").strip()
        if k not in INTEL_KINDS:
            return {"ok": False, "reason": "bad_kind"}
        clean_title = " ".join(str(title or "").split())[:240]
        clean_body = str(body or "").strip()[:4000]
        clean_source = " ".join(str(source or "").split())[:240]
        if not clean_title or not clean_body or not clean_source:
            return {"ok": False, "reason": "empty_intel"}
        sid = str(sleeve_id or "").strip() or None
        if sid and sid not in SLEEVE_BY_ID:
            return {"ok": False, "reason": "unknown_sleeve"}
        sym = _clean_symbol(symbol) if symbol and str(symbol).strip() else None
        if symbol and str(symbol).strip() and not sym:
            return {"ok": False, "reason": "bad_symbol"}
        if sid and sym and not symbol_fits_sleeve(sid, sym):
            return {
                "ok": False,
                "reason": "cross_sleeve",
                "symbol": sym,
                "sleeve_id": sid,
                "belongs_to": infer_sleeve(sym),
            }
        pub_at = str(published_at or "").strip() or None
        item = self.db.add_sputnik_intel(
            sleeve_id=sid,
            symbol=sym,
            kind=k,
            title=clean_title,
            body=clean_body,
            source=clean_source,
            published_at=pub_at,
        )
        self.memory_index.index_sputnik_intel(
            item,
            regime_tag=self._current_regime_tag(sid, symbol=sym),
            champion_id=self._current_champion_id(sid),
        )
        self.db.audit(
            "user",
            "sputnik_intel",
            {"id": item.get("id"), "kind": k, "sleeve_id": sid, "symbol": sym},
        )
        return {
            "ok": True,
            "promotion_eligible": False,
            "note": INTEL_NOTE,
            "item": item,
        }

    def run_frozen_local_mining_research(
        self,
        *,
        sleeve_id: str = "us_equity",
        mining_snapshot_id: str | None = None,
        primary_snapshot_id: str | None = None,
        factor_ids: tuple[str, ...] | None = None,
        out_path: Path | None = None,
    ) -> dict[str, Any]:
        """Freeze local US equity dailies, estimate the catalog, file a proposal.

        No TWS, no live pull, no synthetic fill-in, no auto-promotion.
        """

        if sleeve_id != "us_equity":
            return {"ok": False, "reason": "us_equity_only", "live_pull": False}
        if self.settings.live_enabled() or self.settings.ibkr_enabled or self.settings.pulsar_remote_tape:
            return {"ok": False, "reason": "walk_must_be_offline", "live_pull": False}
        if self.settings.pulsar_data_dir is None:
            return {"ok": False, "reason": "missing_data_dir", "live_pull": False}
        data_dir = Path(self.settings.pulsar_data_dir)
        requested = [str(item) for item in factor_ids] if factor_ids is not None else None
        ids = requested if requested is not None else [
            spec.id for spec in candidate_universe() if spec.kind != "noise"
        ]
        conclusion_id = "mining_walk_" + uuid.uuid4().hex[:12]
        try:
            packed, frozen_in = self._freeze_local_mining_window(
                data_dir,
                mining_snapshot_id=mining_snapshot_id,
                primary_snapshot_id=primary_snapshot_id,
                factor_ids=ids,
                conclusion_id=conclusion_id,
            )
            frozen_ids = [str(item) for item in (frozen_in.get("factor_ids") or [])]
            if mining_snapshot_id:
                if requested is not None and requested != frozen_ids:
                    raise SnapshotMismatchError("估计用的马名单对不上快照里冻住的那一份。")
                ids = frozen_ids
        except (SnapshotMismatchError, SnapshotFrozenError, KeyError, ValueError) as exc:
            return {"ok": False, "reason": str(exc), "live_pull": False}
        feed = {snapshot_feed_key("ibkr_equity", "SPY", "1d"): str(packed.get("snapshot_id") or "")}
        as_of = window_as_of(packed.get("bars")).isoformat()
        rows = self.research(
            sleeve_ids=(sleeve_id,),
            factor_ids=tuple(ids),
            place_fills=False,
            snapshot_ids=feed,
            snapshot_conclusion_id=conclusion_id,
            promote=False,
            scan_watchlist=False,
        )
        detail = (rows[0].get("detail") or {}) if rows else {}
        digest = detail.get("mining_estimate") if isinstance(detail.get("mining_estimate"), dict) else {}
        reports = [row for row in (detail.get("reports") or []) if isinstance(row, dict)]
        primary = next((row for row in reports if row.get("report_id")), reports[0] if reports else {})
        summary = (primary.get("summary") if isinstance(primary, dict) else None) or {}
        mining = summary.get("mining") if isinstance(summary.get("mining"), dict) else digest
        report_id = primary.get("report_id") if isinstance(primary, dict) else None
        loaded: dict[str, Any] = {}
        if report_id and data_dir is not None:
            try:
                loaded = ReportStore(data_dir).read(str(report_id))
            except KeyError:
                loaded = {}
        by_channel = mining.get("by_channel") or digest.get("by_channel") or {}
        five = by_channel.get("five_year") if isinstance(by_channel.get("five_year"), dict) else {}
        short = by_channel.get("short_paper") if isinstance(by_channel.get("short_paper"), dict) else {}
        channel_drawdown = five.get("mean_drawdown")
        channel_judgment = judge_drawdown(
            drawdown=float(channel_drawdown or 0.0),
            limit=drawdown_limit_for_sleeve(sleeve_id, self.settings),
            sharpe=five.get("mean_sharpe"),
            win_rate=five.get("mean_win_rate"),
        )
        next_hypothesis = mining_walk_hypothesis(
            channel_judgment,
            str(loaded.get("strategy_id") or (ids[0] if ids else "wide_sample_mining")),
            mining,
        ) or (
            f"宽样本估计已落盘。as_of {as_of}。"
            "下一轮若要换规则或重估参数，先进入报备，等人准许。宽样本赢家不自动晋级。"
        )
        stage = file_mining_walk_proposal(
            self.db,
            sleeve_id=sleeve_id,
            drawdown=float(channel_drawdown or 0.0),
            verdict=str(channel_judgment.get("verdict") or "observe"),
            hypothesis=str(next_hypothesis),
            report_id=str(report_id) if report_id else None,
            market_state=str((loaded.get("agent") or {}).get("market_state") or "") or None,
        )
        paper_promos = self.db.fetchall(
            "SELECT factor_id, state FROM promotions WHERE sleeve_id = ? AND state = ?",
            (sleeve_id, "paper"),
        )
        record = {
            "ok": bool(rows and rows[0].get("ok") and (digest.get("live_pull") is False or mining.get("live_pull") is False)),
            "offline": True,
            "live_pull": False,
            "source": mining.get("source") or digest.get("source") or "mining_universe_as_of",
            "as_of": mining.get("as_of") or digest.get("as_of") or as_of,
            "snapshot_id": packed.get("snapshot_id"),
            "mining_snapshot_id": frozen_in.get("snapshot_id"),
            "conclusion_id": conclusion_id,
            "n": mining.get("n") or digest.get("n"),
            "fetched_n": mining.get("fetched_n") or digest.get("fetched_n"),
            "estimated_n": mining.get("estimated_n") or digest.get("estimated_n"),
            "skipped_n": mining.get("skipped_n") or digest.get("skipped_n"),
            "skipped_by_reason": mining.get("skipped_by_reason") or digest.get("skipped_by_reason") or {},
            "channels": mining.get("channels") or digest.get("channels") or {},
            "by_channel": mining.get("by_channel") or digest.get("by_channel") or {},
            "factor_ids": list(ids),
            "factor_n": len(ids),
            "return": five.get("mean_total_return"),
            "drawdown": five.get("mean_drawdown"),
            "win_rate": five.get("mean_win_rate"),
            "five_year_mean_sharpe": five.get("mean_sharpe"),
            "five_year_mean_return": five.get("mean_total_return"),
            "five_year_mean_drawdown": five.get("mean_drawdown"),
            "short_paper_mean_sharpe": short.get("mean_sharpe"),
            "short_paper_mean_return": short.get("mean_total_return"),
            "short_paper_mean_drawdown": short.get("mean_drawdown"),
            "text": summary.get("text"),
            "reports": [
                {
                    "report_id": row.get("report_id"),
                    "summary": row.get("summary"),
                    "rsi_verdict": row.get("rsi_verdict"),
                    "proposal": row.get("proposal"),
                    "triggers": row.get("triggers"),
                }
                for row in reports
            ],
            "proposal": {
                "stage_id": stage.get("id"),
                "status": stage.get("status"),
                "requires_human": True,
                "granted_scopes": stage.get("granted_scopes") or [],
            },
            "next_hypothesis": next_hypothesis,
            "promoted": False,
            "paper_fills": list(detail.get("fills") or []),
            "paper_promotions": [dict(row) for row in paper_promos],
        }
        path = out_path or (data_dir / "universe" / "us_equity" / "mining_walk_summary.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str) + "\n")
        record["record_path"] = str(path)
        return record

    def _freeze_local_mining_window(
        self,
        data_dir: Path,
        *,
        mining_snapshot_id: str | None,
        primary_snapshot_id: str | None,
        factor_ids: list[str],
        conclusion_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if mining_snapshot_id:
            frozen_in = ResearchSnapshotStore(data_dir).get_mining_inputs(mining_snapshot_id)
            current = collect_mining_tape_digests(data_dir, frozen_in.get("as_of"))
            assert_mining_tapes_match(frozen_in, current)
            primary_id = str(frozen_in.get("primary_snapshot_id") or "")
            if primary_snapshot_id and str(primary_snapshot_id) != primary_id:
                raise SnapshotMismatchError("主窗口快照编号对不上宽样本输入快照。")
            packed = freeze_research_bars(
                data_dir,
                symbol="SPY",
                timeframe="1d",
                venue="ibkr_equity",
                bars=[],
                tape="ibkr_stored",
                snapshot_id=primary_id,
                conclusion_id=conclusion_id,
            )
            return packed, frozen_in
        spy = load_local_equity_daily(data_dir, "SPY")
        if spy is None or not spy.get("bars"):
            raise ValueError("spy_local_daily_missing")
        packed = freeze_research_bars(
            data_dir,
            symbol="SPY",
            timeframe="1d",
            venue="ibkr_equity",
            bars=list(spy["bars"]),
            tape=str(spy.get("tape") or "ibkr_stored"),
            snapshot_id=primary_snapshot_id,
            conclusion_id=conclusion_id,
        )
        as_of = window_as_of(packed.get("bars")).isoformat()
        digests = collect_mining_tape_digests(data_dir, as_of)
        frozen_in = freeze_mining_inputs(
            data_dir,
            as_of=as_of,
            primary_snapshot_id=str(packed.get("snapshot_id") or ""),
            tape_digests=digests,
            factor_ids=factor_ids,
        )
        return packed, frozen_in

    def run_offline_mining_research_trial(
        self,
        *,
        sleeve_id: str = "us_equity",
        factor_id: str = "rsi14_mr",
        out_path: Path | None = None,
    ) -> dict[str, Any]:
        """Walk research() with local TWS daily only. No live pull, no fills."""

        if self.settings.live_enabled() or self.settings.ibkr_enabled or self.settings.pulsar_remote_tape:
            return {"ok": False, "reason": "trial_must_be_offline"}
        rows = self.research(
            sleeve_ids=(sleeve_id,),
            factor_ids=(factor_id,),
            place_fills=False,
        )
        research_detail = (rows[0].get("detail") or {}) if rows else {}
        digest = (
            research_detail.get("mining_estimate")
            if isinstance(research_detail.get("mining_estimate"), dict)
            else {}
        )
        eval_row = self.db.fetchone(
            "SELECT metrics FROM evaluations WHERE sleeve_id = ? AND factor_id = ? AND symbol = ? ORDER BY created DESC",
            (sleeve_id, factor_id, "SPY"),
        )
        raw_metrics = eval_row["metrics"] if eval_row else {}
        metrics = json.loads(raw_metrics) if isinstance(raw_metrics, str) else (raw_metrics or {})
        packed = metrics.get("mining_estimate") or {}
        metric_detail = (
            metrics.get("mining_estimate_detail")
            if isinstance(metrics.get("mining_estimate_detail"), dict)
            else {}
        )
        estimated_rows = list(metric_detail.get("estimated") or packed.get("estimated") or [])
        skipped_rows = list(metric_detail.get("skipped") or packed.get("skipped") or [])
        if not estimated_rows and not skipped_rows and self.settings.pulsar_data_dir is not None:
            store = ReportStore(Path(self.settings.pulsar_data_dir))
            report_id = None
            for row in (research_detail.get("reports") or []):
                if isinstance(row, dict) and row.get("report_id"):
                    report_id = row.get("report_id")
                    break
            if report_id is None:
                filed = next(
                    (
                        item
                        for item in store._all()
                        if item.get("strategy_id") == factor_id and item.get("sleeve_id") == sleeve_id
                    ),
                    None,
                )
                report_id = (filed or {}).get("report_id")
            if report_id:
                sidecar = store.read_mining_detail(str(report_id)) or {}
                estimated_rows = list(sidecar.get("estimated") or [])
                skipped_rows = list(sidecar.get("skipped") or [])
        estimated = {row["symbol"]: row for row in estimated_rows}
        skipped = {row["symbol"]: row for row in skipped_rows}
        as_of = packed.get("as_of") or digest.get("as_of")
        roster = {
            str(row.get("symbol") or "")
            for row in research_mining_names(sleeve_id, as_of, data_dir=self.settings.pulsar_data_dir)
        }
        archive_ids = {
            str(row["instrument_id"])
            for row in known_members(data_dir=self.settings.pulsar_data_dir)
        }
        tape_dir = Path(self.settings.pulsar_data_dir) / "tapes" / "ibkr_equity"
        record = {
            "ok": bool(rows and rows[0].get("ok") and packed.get("live_pull") is False),
            "offline": True,
            "live_pull": packed.get("live_pull"),
            "source": packed.get("source") or digest.get("source"),
            "as_of": packed.get("as_of") or digest.get("as_of"),
            "n": packed.get("n") or digest.get("n"),
            "fetched_n": packed.get("fetched_n") or digest.get("fetched_n"),
            "estimated_n": packed.get("estimated_n") or digest.get("estimated_n"),
            "skipped_n": packed.get("skipped_n") or digest.get("skipped_n"),
            "skipped_by_reason": packed.get("skipped_by_reason") or digest.get("skipped_by_reason"),
            "channels": packed.get("channels") or digest.get("channels"),
            "by_channel": packed.get("by_channel") or digest.get("by_channel"),
            "factor_ids": packed.get("factor_ids") or [factor_id],
            "local_1d_files": len(list(tape_dir.glob("*_1d.json"))) if tape_dir.is_dir() else 0,
            "short_paper_symbols": [
                str(row.get("symbol") or "")
                for row in estimated_rows
                if row.get("history_channel") == "short_paper"
            ],
            "exclude_skipped": [
                {"symbol": row.get("symbol"), "reason": row.get("reason")}
                for row in skipped_rows
                if row.get("history_channel") == "exclude"
                or str(row.get("reason") or "") in {"tws_unavailable", "tws_history_incomplete", "cache_too_short"}
            ],
            "tape": metrics.get("tape"),
            "reports": [row for row in (research_detail.get("reports") or []) if isinstance(row, dict)],
            "spot_checks": {
                "SPY": estimated.get("SPY"),
                "in_roster": {
                    name: name in roster
                    for name in (
                        "SPY",
                        "SBNY",
                        "SHLD",
                        "JCP",
                        "CTRA",
                        "WBD",
                        "TWTR",
                        "SIVB",
                        "FRC",
                        "ATVI",
                        "XLNX",
                        "RAD",
                    )
                },
                "in_estimated": {
                    name: name in estimated
                    for name in ("SPY", "QQQ", "IWM", "SBNY", "SHLD", "JCP", "CTRA", "WBD")
                },
                "QQQ": estimated.get("QQQ"),
                "IWM": estimated.get("IWM"),
                "SBNY": skipped.get("SBNY"),
                "SHLD": skipped.get("SHLD"),
                "JCP": skipped.get("JCP"),
                "CTRA": skipped.get("CTRA"),
                "WBD": skipped.get("WBD"),
                "archive_kept": {
                    "us.sbny": "us.sbny" in archive_ids,
                    "us.shld": "us.shld" in archive_ids,
                    "us.jcp": "us.jcp" in archive_ids,
                    "us.ctra": "us.ctra" in archive_ids,
                    "us.wbd": "us.wbd" in archive_ids,
                    "us.twtr": "us.twtr" in archive_ids,
                    "us.sivb": "us.sivb" in archive_ids,
                    "us.frc": "us.frc" in archive_ids,
                    "us.atvi": "us.atvi" in archive_ids,
                    "us.xlnx": "us.xlnx" in archive_ids,
                    "us.rad": "us.rad" in archive_ids,
                },
            },
        }
        if not record["reports"] and self.settings.pulsar_data_dir is not None:
            store = ReportStore(Path(self.settings.pulsar_data_dir))
            packed_rows = [
                _public_result_report(item)
                for item in store._all()
                if item.get("strategy_id") == factor_id and item.get("sleeve_id") == sleeve_id
            ]
            record["reports"] = [row for row in packed_rows if row]
        path = out_path or (
            Path(self.settings.pulsar_data_dir) / "universe" / "us_equity" / "research_mining_trial.json"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str) + "\n")
        record["record_path"] = str(path)
        return record

    def extend_us_equity_daily(
        self,
        *,
        as_of: str | None = None,
        end: str | None = None,
        limit: int | None = None,
        freeze: bool = True,
    ) -> dict[str, Any]:
        """Append stale US equity dailies from the last local bar. History only.

        Research, proposals, and promotion do not call this.
        """

        from pulsar.markets.equity_daily_extend import extend_us_equity_daily

        if self.settings.pulsar_data_dir is None:
            out = {
                "ok": False,
                "reason": "missing_data_dir",
                "extended_n": 0,
                "promoted": False,
                "sleeve_id": "us_equity",
            }
            out["reply"] = format_tape_extend(out)
            return out
        equity = self.markets.get("ibkr_equity")
        out = extend_us_equity_daily(
            self.settings.pulsar_data_dir,
            host=str(getattr(equity, "host", self.settings.ibkr_host)),
            port=int(getattr(equity, "port", self.settings.ibkr_port)),
            client_id=int(getattr(equity, "client_id", self.settings.ibkr_client_id)),
            as_of=as_of,
            end=end,
            limit=limit,
            freeze=freeze,
            pause_s=0.4,
        )
        out["sleeve_id"] = "us_equity"
        out["reply"] = format_tape_extend(out)
        return out

    def extend_mes_daily(
        self,
        *,
        as_of: str | None = None,
        end: str | None = None,
        freeze: bool = True,
    ) -> dict[str, Any]:
        """Append local MES daily bars from the last local bar. History only.

        Research, proposals, and promotion do not call this. Pure MES, no ES.
        """

        from pulsar.markets.sleeve_tape_extend import extend_mes_daily

        if self.settings.pulsar_data_dir is None:
            out = {
                "ok": False,
                "reason": "missing_data_dir",
                "extended_n": 0,
                "promoted": False,
                "sleeve_id": "us_future",
                "symbol": "MES",
            }
            out["reply"] = format_tape_extend(out)
            return out
        futures = self.markets.get("ibkr_futures")
        out = extend_mes_daily(
            self.settings.pulsar_data_dir,
            host=str(getattr(futures, "host", self.settings.ibkr_host)),
            port=int(getattr(futures, "port", self.settings.ibkr_port)),
            client_id=int(getattr(futures, "client_id", self.settings.ibkr_client_id + 1)),
            as_of=as_of,
            end=end,
            freeze=freeze,
        )
        out.setdefault("sleeve_id", "us_future")
        out.setdefault("symbol", "MES")
        out["reply"] = format_tape_extend(out)
        return out

    def extend_btcusdt_hourly(
        self,
        *,
        as_of: str | None = None,
        end: str | None = None,
        freeze: bool = True,
    ) -> dict[str, Any]:
        """Append local BTCUSDT hourly bars from Binance public klines.

        Research, proposals, and promotion do not call this. No mainnet orders.
        """

        from pulsar.markets.sleeve_tape_extend import extend_btcusdt_hourly

        if self.settings.pulsar_data_dir is None:
            out = {
                "ok": False,
                "reason": "missing_data_dir",
                "extended_n": 0,
                "promoted": False,
                "sleeve_id": "crypto_spot",
                "symbol": "BTCUSDT",
            }
            out["reply"] = format_tape_extend(out)
            return out
        out = extend_btcusdt_hourly(
            self.settings.pulsar_data_dir,
            as_of=as_of,
            end=end,
            freeze=freeze,
        )
        out.setdefault("sleeve_id", "crypto_spot")
        out.setdefault("symbol", "BTCUSDT")
        out["reply"] = format_tape_extend(out)
        return out

    def diagnose_tape(
        self,
        *,
        symbol: str | None = None,
        sleeve_id: str | None = None,
    ) -> dict[str, Any]:
        """Read one research archive and qualify it. Missing is not unqualified."""

        from pulsar.markets.qualify import read_research_archive

        sid = str(sleeve_id or "").strip()
        if sid == "us_equity_short":
            sid = "us_equity"
        name = str(symbol or "").strip().upper()
        sleeve = SLEEVE_BY_ID.get(sid) if sid else None
        if sleeve is None and name:
            for row in SLEEVES:
                if str(row.symbol).upper() == name:
                    sleeve = row
                    sid = row.id
                    break
        if sleeve is None and not name:
            out = {"ok": False, "reason": "empty_query", "state": "empty_query"}
            out["reply"] = format_research_tape(out)
            return out
        if sleeve is None and sid in {"us_equity", "us_future", "crypto_spot"}:
            sleeve = SLEEVE_BY_ID.get(sid)
        if sleeve is None and not name:
            out = {"ok": False, "reason": "empty_query", "state": "empty_query"}
            out["reply"] = format_research_tape(out)
            return out
        if sleeve is None:
            sleeve = SLEEVE_BY_ID["us_equity"]
            sid = "us_equity"
        if not name:
            name = str(sleeve.symbol).upper()
        archive = read_research_archive(
            self.settings.pulsar_data_dir,
            sleeve.market_id,
            name,
            quote_timeframe(sid or sleeve.id),
        )
        out = {
            "ok": archive.get("state") == "ok",
            "state": archive.get("state"),
            "symbol": name,
            "sleeve_id": sid or sleeve.id,
            "tape": archive.get("tape"),
            "as_of": archive.get("as_of"),
            "n": archive.get("n") or len(archive.get("bars") or []),
            "reasons": list(archive.get("reasons") or []),
            "bars": [],
        }
        out["reply"] = format_research_tape(out)
        return out

    def _warehouse_args(self, text: str) -> dict[str, Any]:
        """从问句里取出资产线、研究时点和缺口条数。协议键不进回复。"""

        raw = str(text or "")
        upper = raw.upper()
        sleeve_id = "us_equity"
        if any(word in raw for word in ("美股期货", "期货")) or "MES" in upper:
            sleeve_id = "us_future"
        elif any(word in raw for word in ("比特币", "加密", "现货")) or "BTC" in upper:
            sleeve_id = "crypto_spot"
        elif "美股" in raw:
            sleeve_id = "us_equity"
        found = re.search(r"\d{4}-\d{2}-\d{2}", raw)
        limit = 6
        counted = re.search(r"最近\s*(\d+)\s*条", raw)
        if counted:
            try:
                limit = max(1, min(20, int(counted.group(1))))
            except ValueError:
                limit = 6
        snap = re.search(r"snap_[A-Za-z0-9]+", raw)
        return {
            "sleeve_id": sleeve_id,
            "as_of": found.group(0) if found else None,
            "limit": limit,
            "snapshot_id": snap.group(0) if snap else "",
        }

    def _diagnose_tape_args(self, text: str) -> tuple[str | None, str | None]:
        """Pull a symbol or sleeve hint from a diagnose question. Keys stay internal."""

        raw = str(text or "")
        upper = raw.upper()
        for sleeve in SLEEVES:
            token = str(sleeve.symbol).upper()
            if token and token in upper:
                return token, sleeve.id
        if any(word in raw for word in ("美股期货", "期货", "MES")):
            return "MES", "us_future"
        if any(word in raw for word in ("比特币", "BTC", "加密")):
            return "BTCUSDT", "crypto_spot"
        if "美股" in raw:
            return "SPY", "us_equity"
        return None, None

    def _stream_watchlists(self) -> dict[str, tuple[str, ...]]:
        extras = self._tape_extras()
        return {sleeve.id: watchlist_for(sleeve.id, extras.get(sleeve.id, [])) for sleeve in SLEEVES}

    def _get_quote_stream(self) -> QuoteStream:
        if self._quote_stream is None:
            self._quote_stream = QuoteStream(
                self.settings.pulsar_data_dir,
                self.settings,
                self._stream_watchlists,
            )
        return self._quote_stream

    def start_quote_stream(self, connectors: dict | None = None) -> dict[str, Any]:
        """Open the long-lived watchlist quote stream into the realtime short cache.

        Estimate, proposal, promotion, incremental load, and second-sandbox
        advance do not call this.
        """

        if self.settings.pulsar_data_dir is None:
            targets = subscription_targets(self._stream_watchlists())
            return {
                "ok": False,
                "reason": "missing_data_dir",
                "running": False,
                "subscribed": [],
                "not_subscribed": [],
                "venue_touched": False,
                "orders": False,
                **summarize_stream_state(targets, [], [], running=False),
            }
        return self._get_quote_stream().start(connectors=connectors)

    def stop_quote_stream(self) -> dict[str, Any]:
        if self._quote_stream is None:
            targets = subscription_targets(self._stream_watchlists())
            return {
                "ok": True,
                "running": False,
                "stopped": False,
                "targets": [item.as_dict() for item in targets],
                "subscribed": [],
                "not_subscribed": [],
                "venue_touched": False,
                "orders": False,
                "cache_root": str(Path(self.settings.pulsar_data_dir) / "realtime")
                if self.settings.pulsar_data_dir
                else None,
                **summarize_stream_state(targets, [], [], running=False),
            }
        return self._quote_stream.stop()

    def quote_stream_status(self) -> dict[str, Any]:
        if self._quote_stream is None:
            targets = subscription_targets(self._stream_watchlists())
            return {
                "ok": True,
                "running": False,
                "stopped": False,
                "targets": [item.as_dict() for item in targets],
                "subscribed": [],
                "not_subscribed": [],
                "venue_touched": False,
                "orders": False,
                "cache_root": str(Path(self.settings.pulsar_data_dir) / "realtime")
                if self.settings.pulsar_data_dir
                else None,
                "cache_last": short_cache_last(self.settings.pulsar_data_dir, targets),
                "wrote_research": False,
                **summarize_stream_state(targets, [], [], running=False),
            }
        return self._quote_stream.status()

    def backfill_mining_universe(self, *, limit: int | None = None) -> dict[str, Any]:
        """Batch-backfill currently tradable mining names. History only."""

        from pulsar.markets.mining_backfill import run_mining_universe_backfill

        equity = self.markets.get("ibkr_equity")
        return run_mining_universe_backfill(
            self.settings.pulsar_data_dir,
            host=str(getattr(equity, "host", self.settings.ibkr_host)),
            port=int(getattr(equity, "port", self.settings.ibkr_port)),
            client_id=int(getattr(equity, "client_id", self.settings.ibkr_client_id)),
            limit=limit,
        )

    def backfill_offline_daily(self) -> dict[str, Any]:
        """Lengthen existing local US equity daily and MES daily archives. No orders."""

        from pulsar.markets.offline_daily import run_offline_daily_backfill

        equity = self.markets.get("ibkr_equity")
        futures = self.markets.get("ibkr_futures")
        return run_offline_daily_backfill(
            self.settings.pulsar_data_dir,
            host=str(getattr(equity, "host", self.settings.ibkr_host)),
            port=int(getattr(equity, "port", self.settings.ibkr_port)),
            client_id=int(getattr(equity, "client_id", self.settings.ibkr_client_id)),
            futures_client_id=int(getattr(futures, "client_id", self.settings.ibkr_client_id + 1)),
        )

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

    def dispatch_grokbot_planet(
        self,
        asteroid_id: str,
        kind: str = "research",
        *,
        drain: bool = False,
    ) -> dict[str, Any]:
        """Planet Grok Bot research is folded. Use agent-wide Recursive Self-Improvement."""
        del kind, drain
        self.ensure_seed_asteroids()
        if self.db.get_asteroid(asteroid_id) is None:
            return {"ok": False, "reason": "unknown_asteroid", "live_enabled": self.settings.live_enabled()}
        return {
            "ok": False,
            "reason": "folded",
            "live_enabled": self.settings.live_enabled(),
            "note": "Grok Bot 研究已收起。整台代理的递归自我改进走唤醒、资源预估和人准许。",
        }

    def _kick_overnight(self, mode: str = "thrifty") -> str:
        if mode not in ("thrifty", "chunked", "global"):
            return "unknown_mode"
        if not self._overnight_lock.acquire(blocking=False):
            return "busy"

        def _run() -> None:
            try:
                self._drain_grokbot(mode)
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._overnight_lock.release()

        threading.Thread(target=_run, daemon=True, name="pulsar-grokbot").start()
        return "started"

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
        rows = self.db.fetchall(
            "SELECT factor_id, sleeve_id, state FROM promotions WHERE factor_id = 'noise_control'"
        )
        noise_open = [row for row in rows if row.get("state") != "rejected"]
        return {"ok": not noise_open, "noise_open": noise_open, "live_enabled": self.settings.live_enabled()}

    @staticmethod
    def _appended_bars(payload: dict[str, Any]) -> int:
        rows = payload.get("extended") or []
        if not rows or not isinstance(rows[0], dict):
            return 0
        return int(rows[0].get("appended") or 0)

    def _rule_chat(self, text: str, asteroid_id: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        for event in self._rule_chat_events(text, asteroid_id):
            if event.get("type") == "done":
                result = event.get("result")
        return result or {"tool": "overview", "reply": "没有回复。", "data": None, "model": "rules", "trace": []}

    def _model_connection_status_reply(self) -> tuple[dict[str, Any], str]:
        llm_info = self._llm_public()
        ep = resolve_llm(self.settings)
        backend = str(self.settings.pulsar_chat_backend or "auto").strip() or "auto"
        base_url = ep.base_url if ep is not None else str(self.settings.pulsar_llm_base_url or "")
        ready = chat_ready(base_url) if ep is not None else False
        payload = {
            "llm": llm_info,
            "chat_backend": backend,
            "chat_ready": ready,
            "base_url": base_url,
        }
        if ep is None:
            reply = (
                f"当前没有连上大模型，对话运行在本地规则模式（模式：{backend}）。"
                "未检测到有效的 api_key 密钥或模型名；请在配置中填写密钥并核对 base_url，"
                "若需要代理请设置 https_proxy / HTTPS_PROXY。"
            )
        elif not ready:
            reply = (
                f"当前配置的接口 {ep.label}（base_url：{base_url}）不可用于脉冲对话，目前由本地规则应答。"
                "请更换可用的 OpenAI 兼容 base_url 与有效 api_key（如 DeepSeek、xAI、Gemini 或 OpenRouter），"
                "若使用代理请检查 https_proxy / HTTPS_PROXY。"
            )
        else:
            mode_note = "当前会话设置为本地规则（backend=rules）" if backend == "rules" else "若对话超时或回退到规则"
            reply = (
                f"当前已配置接口 {ep.label}（base_url：{base_url}，模式：{backend}）。"
                f"{mode_note}，建议按三项排查：1）进程环境是否设置了 https_proxy / HTTPS_PROXY 代理；"
                "2）api_key 密钥是否有效且未过期；3）base_url 地址与模型名是否匹配且网络可达。"
            )
        return payload, reply

    def _rule_chat_events(self, text: str, asteroid_id: str | None = None):
        teaching = bool(extract_lessons(text))
        if not self._chat_sid():
            created = self.create_session()
            self._chat_session_id = created["session"]["id"]
        chat_sid = self._chat_sid()
        session_goal = self.db.get_chat_goal(chat_sid) if chat_sid else None
        goal_status = str((session_goal or {}).get("status") or "")
        model_query = is_model_connection_query(text)
        if model_query:
            tool = "overview"
        elif any(word in text for word in ("准许开工", "准许进化", "准了")):
            tool = "grant_self_improve"
        elif "升为小行星" in text and any(word in text for word in ("取消", "先不升", "不要升")):
            tool = "cancel_dust_promote"
        elif "升为小行星" in text and "确认" in text:
            tool = "confirm_dust_promote"
        elif "升为小行星" in text:
            tool = "request_dust_promote"
        elif any(word in text for word in ("一句话生成", "生成目录因子")):
            tool = "compose_dust"
        elif any(word in text for word in ("贴链接", "取摘要", "论文链")) or (
            extract_url(text) and any(word in text for word in ("链接", "摘要", "论文"))
        ):
            tool = "fetch_dust_link"
        elif any(word in text for word in ("补齐摘要", "补齐正文")):
            tool = "complete_dust"
        elif "准许进目录" in text:
            tool = "permit_dust"
        elif any(word in text for word in ("准许这匹马", "准许新马", "准许登记")):
            tool = "grant_horse"
        elif goal_status == "proposed" and user_said_grant(text) and not any(
            word in text for word in ("调高", "上限", "递归", "进化", "开工", "这匹马", "新马", "登记", "外部", "进目录", "升为小行星")
        ):
            tool = "grant_goal"
        elif goal_status == "paused" and any(
            word in text for word in ("继续", "接着跑", "再跑一段", "resume")
        ):
            tool = "resume_goal"
        elif goal_status == "running" and any(
            word in text for word in ("暂停目标", "先暂停", "暂停这个目标", "pause_goal")
        ):
            tool = "pause_goal"
        elif session_goal is not None and any(
            word in text for word in ("清除目标", "取消目标", "丢掉目标", "clear_goal")
        ):
            tool = "clear_goal"
        elif goal_status == "running" and (
            "开始跑目标" in text
            or (
                str((session_goal or {}).get("text") or "").strip()
                and text.strip() == str((session_goal or {}).get("text") or "").strip()
            )
        ):
            tool = self._goal_work_tool(session_goal) or "goal_status"
        elif any(word in text for word in ("现在的目标", "当前目标", "goal_status")):
            tool = "goal_status"
        elif any(
            word in text
            for word in ("不要调高", "先不调", "不调了", "取消调高", "拒绝调高", "维持原上限", "维持现在的上限")
        ) or (
            any(word in text for word in ("拒绝", "取消", "不要", "维持"))
            and any(word in text for word in ("调高", "上限"))
        ):
            tool = "reject_assembly_limit"
        elif any(word in text for word in ("调高", "组建上限")) and user_said_grant(text):
            tool = "grant_assembly_limit"
        elif any(word in text for word in ("调高本轮", "调高上限", "把未确认上限", "把每轮", "把同时报备", "公式上限调到")):
            tool = "propose_assembly_limit"
        elif any(word in text for word in ("还有哪些没确认", "没确认的", "未确认名单", "挂起小行星")):
            tool = "list_pending_asteroids"
        elif any(
            word in text
            for word in ("确认这几张", "确认这些", "确认小行星", "准这张进回测", "准「", "可以晋升对照")
        ) or ("确认" in text and ("小行星" in text or "进回测" in text or "这几" in text)):
            tool = "confirm_asteroids"
        elif any(word in text for word in ("组建上限", "现在的组建上限", "assembly_limits")):
            tool = "assembly_limits_status"
        elif any(word in text for word in ("登记马", "报备新马", "登记因子")):
            tool = "propose_horse"
        elif any(word in text for word in ("阶段简报", "进化简报")):
            tool = "self_improve_briefing"
        elif not teaching and any(word in text for word in ("优胜劣汰", "赛马", "开赛", "生成因子")):
            tool = "run_family_season"
        elif any(
            word in text
            for word in (
                "因子目录",
                "自行挖掘",
                "只能挖",
                "只能挖掘",
                "为什么只能",
                "挖掘因子",
                "新因子",
                "因子族",
            )
        ):
            tool = "list_catalog"
        elif any(word in text for word in ("唤醒递归自我改进", "唤醒", "自行进化")):
            tool = "propose_self_improve"
        elif any(word in text for word in ("知识卡片", "知识库")):
            tool = "read_knowledge"
        elif any(
            word in text
            for word in (
                "档案合格",
                "盘口怎么了",
                "研究档案",
                "为何没续上",
                "diagnose_tape",
                "缺盘",
            )
        ):
            tool = "diagnose_tape"
        elif any(word in text for word in ("档案", "检索", "走步包", "失败原因")):
            tool = "search_archive"
        elif any(word in text for word in ("解释拒绝", "为什么没过", "没过门", "为什么被拒", "为什么没晋升", "未过门")):
            tool = "why_not_promoted"
        elif not teaching and any(word in text for word in ("回测", "backtest")):
            tool = "backtest_asteroid"
        elif any(word in text for word in ("忘掉", "forget")):
            tool = "forget"
        elif any(word in text for word in ("记住", "remember")):
            tool = "remember"
        elif "记忆" in text:
            tool = "recall"
        elif any(word in text for word in ("停止订阅", "关掉订阅", "停止实时", "stop_quote_stream")):
            tool = "stop_quote_stream"
        elif any(word in text for word in ("开始订阅", "打开订阅", "订上实时", "start_quote_stream")):
            tool = "start_quote_stream"
        elif any(word in text for word in ("实时行情", "订阅状态", "quote_stream_status")):
            tool = "quote_stream_status"
        elif any(word in text for word in ("拉全量", "拉齐", "九千", "回补全部")):
            tool = "membership_as_of"
        elif "缺口尾巴" in text:
            tool = "gaps_tail"
        elif "研究快照" in text and "snap_" in text:
            tool = "snapshot_get"
        elif "覆盖" in text and any(word in text for word in ("成员", "研究档", "到哪")):
            tool = "tape_coverage"
        elif any(word in text for word in ("历史成员", "成员表", "as_of", "成员覆盖", "有多少只")):
            tool = "membership_as_of"
        elif ("MES" in text.upper() and any(word in text for word in ("续", "追加", "加载", "extend"))) or any(
            word in text for word in ("续上MES", "MES日线", "续期货日线", "extend_mes_daily")
        ):
            tool = "extend_mes_daily"
        elif any(
            word in text
            for word in ("续小时线", "续上比特币", "比特币小时", "extend_btcusdt_hourly")
        ) or ("BTC" in text.upper() and any(word in text for word in ("续", "追加", "小时"))):
            tool = "extend_btcusdt_hourly"
        elif ("续上" in text and "日线" in text) or any(
            word in text for word in ("续日线", "追加日线", "增量加载", "extend_us_equity_daily")
        ):
            tool = "extend_us_equity_daily"
        elif any(
            word in text
            for word in (
                "从冻结时点重跑",
                "重放分钟",
                "第二沙箱重跑",
                "replay_frozen_execution",
            )
        ):
            tool = "replay_frozen_execution" if goal_status == "running" else "propose_goal"
        elif any(
            word in text
            for word in (
                "第二沙箱",
                "对照推进",
                "买卖实测",
                "advance_second_sandbox",
                "paper_trade",
            )
        ):
            tool = "paper_trade"
        else:
            tool = self.chat.route(text)
        thought = (
            "这句话在确认大模型接口连通状态，直接查看当前接口配置并给出排查建议。"
            if model_query
            else (ROUTE_THOUGHT_ZH.get(tool) or f"按本地规则走 {tool}。")
        )
        yield {"type": "thought", "text": thought + "\n"}
        yield {"type": "tool", "name": tool}
        if tool == "start_quote_stream":
            payload = self.start_quote_stream()
            reply = format_quote_stream(payload)
        elif tool == "stop_quote_stream":
            payload = self.stop_quote_stream()
            reply = format_quote_stream(payload)
        elif tool == "quote_stream_status":
            payload = self.quote_stream_status()
            reply = format_quote_stream(payload)
        elif tool in {"membership_as_of", "tape_coverage", "gaps_tail", "snapshot_get"}:
            asked = self._warehouse_args(text)
            if any(word in text for word in ("拉全量", "拉齐", "九千", "回补全部")):
                from pulsar.datawarehouse import refuse_write

                payload = refuse_write()
            elif tool == "membership_as_of":
                payload = self.membership_as_of(asked["sleeve_id"], asked["as_of"])
            elif tool == "tape_coverage":
                payload = self.tape_coverage(asked["sleeve_id"])
            elif tool == "gaps_tail":
                payload = self.gaps_tail(asked["sleeve_id"], asked["limit"])
            else:
                payload = self.snapshot_get(asked["snapshot_id"])
            reply = str(payload.get("reply") or "")
        elif tool == "diagnose_tape":
            diag_symbol, diag_sleeve = self._diagnose_tape_args(text)
            payload = self.diagnose_tape(symbol=diag_symbol, sleeve_id=diag_sleeve)
            reply = str(payload.get("reply") or format_research_tape(payload))
        elif tool == "extend_us_equity_daily":
            payload = self.extend_us_equity_daily()
            reply = str(payload.get("reply") or format_tape_extend(payload))
        elif tool == "extend_mes_daily":
            payload = self.extend_mes_daily()
            reply = str(payload.get("reply") or format_tape_extend(payload))
        elif tool == "extend_btcusdt_hourly":
            payload = self.extend_btcusdt_hourly()
            reply = str(payload.get("reply") or format_tape_extend(payload))
        elif tool == "start_research":
            payload = self.research(asteroid_id=asteroid_id, place_fills=False)
            reply = format_research(payload[0])
        elif tool == "run_family_season":
            sid = None
            if asteroid_id:
                ast = self.db.get_asteroid(asteroid_id)
                if ast:
                    sid = str(ast.get("sleeve_id") or "")
            payload = self.run_family_season(sleeve_ids=(sid,) if sid in SLEEVE_BY_ID else None)
            reply = format_season(payload[0])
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
            focus, how = self._rule_focus(asteroid_id)
            if how == "many":
                payload = {"ok": False, "reason": "many_pinned"}
                reply = "钉住了多颗小行星。先对准其中一颗，再解释为什么没赢过。"
            else:
                payload, reply = self._why_chat(focus)
        elif tool == "risk_status":
            payload = self._kill_public()
            reply = format_risk(payload)
        elif tool == "kill":
            payload = self.trip("chat_kill")
            reply = "已停机。后续下单将被拒绝。不能从对话打开主网。"
        elif tool == "propose_goal":
            payload = self.propose_goal(
                text,
                checklist=[{"text": "从冻结时点重放分钟", "done": False}],
                resources={"tool": "replay_frozen_execution", "needs_minutes": True},
            )
            reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "grant_goal":
            if not user_said_grant(text):
                payload = {"ok": False, "reason": "grant_requires_explicit_user_request"}
                reply = "还没听到准许。说「准许」后才开跑。"
            else:
                # 对话「准许」不默认冻结点；未选起点 → need_start，引导去目标条选。
                payload = self.grant_goal()
                reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "resume_goal":
            payload = self.resume_goal()
            reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "pause_goal":
            payload = self.pause_goal(reason="user_pause")
            reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "clear_goal":
            payload = self.clear_goal()
            reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "goal_status":
            payload = self.goal_status()
            reply = str(payload.get("reply") or "")
        elif tool == "replay_frozen_execution":
            blocked = self._reject_if_goal_blocks("replay_frozen_execution")
            if blocked is not None:
                payload = blocked
                reply = str(blocked.get("reply") or "")
            else:
                payload = None
                for ev in iter_tool_heartbeats(
                    lambda on_p: self.replay_frozen_execution(
                        asteroid_id=asteroid_id, on_progress=on_p
                    ),
                    tool="replay_frozen_execution",
                ):
                    if ev.get("type") == "_result":
                        payload = ev.get("data")
                    else:
                        yield ev
                payload = payload or {}
                reply = str(payload.get("reply") or "")
        elif tool == "paper_trade":
            payload = self.advance_second_sandbox(asteroid_id=asteroid_id)
            reply = format_second_sandbox(payload)
        elif tool == "monitor_decay":
            payload = self.monitor_decay()
            n_watch = len(payload.get("watched") or [])
            n_pending = len(payload.get("pending") or [])
            n_alert = len(payload.get("alerts") or [])
            reply = (
                f"衰减监控看了 {n_watch} 条冻住的纸面策略。"
                f"待确认 {n_pending} 条，报备 {n_alert} 条。"
                "只告警，不自动淘汰、不改公式。"
            )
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
        elif tool == "list_catalog":
            payload = self.list_catalog()
            reply = format_catalog(payload)
        elif tool == "propose_horse":
            payload = self.propose_horse_from_text(text)
            reply = format_catalog(payload if payload.get("ok") else {**self.list_catalog(), **payload})
        elif tool == "grant_horse":
            payload = self.grant_horse("")
            reply = format_catalog({**self.list_catalog(), **payload})
        elif tool == "compose_dust":
            payload = self.compose_dust_text(text)
            reply = format_dust(payload)
        elif tool == "fetch_dust_link":
            payload = self.fetch_dust_text(text)
            reply = format_dust(payload)
        elif tool == "complete_dust":
            payload = self.complete_dust_text(text)
            reply = format_dust(payload)
        elif tool == "permit_dust":
            payload = self.permit_dust_text(text)
            reply = format_dust(payload)
        elif tool == "request_dust_promote":
            payload = self.request_dust_promote_text(text, "pulse")
            reply = format_dust(payload)
        elif tool == "confirm_dust_promote":
            payload = self.confirm_dust_promote_text(text)
            reply = format_dust(payload)
        elif tool == "cancel_dust_promote":
            payload = self.cancel_dust_promote_text(text)
            reply = format_dust(payload)
        elif tool == "dust_cloud":
            payload = self.dust_public()
            reply = spinning_brief(payload)
        elif tool == "list_pending_asteroids":
            payload = self.list_pending_asteroids()
            pending = payload.get("pending") or []
            if not pending:
                reply = "现在没有未确认的小行星。"
            else:
                names = "、".join(str(item.get("name") or item.get("id")) for item in pending[:12])
                reply = f"未确认还挂 {payload.get('pending_n')} 张：{names}。可以说「确认这几张」。"
        elif tool == "confirm_asteroids":
            pending = self.list_pending_asteroids().get("pending") or []
            ids: list[str] = []
            if any(word in text for word in ("确认这几张", "确认这些", "全部确认")):
                ids = [str(item.get("id")) for item in pending]
            else:
                for item in pending:
                    name = str(item.get("name") or "")
                    aid = str(item.get("id") or "")
                    if name and name in text:
                        ids.append(aid)
                    elif aid and aid in text:
                        ids.append(aid)
            payload = self.confirm_asteroids(ids)
            reply = str(payload.get("reply") or "")
        elif tool == "assembly_limits_status":
            payload = self.assembly_limits_status()
            reply = str(payload.get("reply") or "")
        elif tool == "propose_assembly_limit":
            key = "backtests_per_round"
            if "未确认" in text:
                key = "unconfirmed_pending_max"
            elif "新组" in text or "每轮新组" in text:
                key = "new_asteroids_per_sleeve_round"
            elif "公式上限" in text or "因子公式" in text:
                key = "formulas_per_factor"
            elif "报备" in text:
                key = "formula_proposals_open"
            elif "回测" in text:
                key = "backtests_per_round"
            target = None
            for token in text.replace("，", " ").replace(",", " ").split():
                digits = "".join(ch for ch in token if ch.isdigit())
                if digits:
                    try:
                        target = int(digits)
                        break
                    except ValueError:
                        continue
            payload = self.propose_assembly_limit(key, target, reason="脉冲对话调高")
            reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "grant_assembly_limit":
            if not user_said_grant(text):
                payload = {"ok": False, "reason": "grant_requires_explicit_user_request"}
                reply = "还没听到准许。说「准许」后才改上限。"
            else:
                payload = self.grant_assembly_limit()
                reply = str(payload.get("reply") or payload.get("reason") or "")
        elif tool == "reject_assembly_limit":
            payload = self.reject_assembly_limit()
            reply = str(payload.get("reply") or payload.get("reason") or "")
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
            focus, how = self._rule_focus(asteroid_id)
            if how == "many":
                payload = {"ok": False, "reason": "many_pinned"}
                reply = "钉住了多颗小行星。先对准其中一颗，再回测。回测对照现任冠军，不下模拟成交。"
            elif how == "none":
                payload = {"ok": False, "reason": "no_asteroid"}
                reply = "先对准一颗小行星，或钉住一颗，再回测。回测对照现任冠军，不下模拟成交。"
            else:
                payload = self.backtest_asteroid(str(focus))
                reply = format_backtest(payload)
        elif tool == "remember":
            body = text.split("记住", 1)[-1].lstrip("：: ").strip() or text
            payload = self.remember("", body)
            reply = format_memories(payload)
        elif tool == "recall":
            payload = self.recall()
            reply = format_memories(payload)
        elif tool == "read_knowledge":
            payload = self.read_knowledge(asteroid_id=asteroid_id)
            reply = format_knowledge(payload)
        elif tool == "search_archive":
            payload = self.search_archive(asteroid_id=asteroid_id, reason=reason_from_text(text))
            reply = format_archive(payload)
        elif tool == "forget":
            payload = {"ok": False, "reason": "need_memory_id"}
            reply = "忘掉哪一条？先看记忆列表，再指定编号。"
        else:
            if model_query:
                payload, reply = self._model_connection_status_reply()
            else:
                payload = self.overview()
                reply = format_overview(payload)
        # 准许 / 继续成功后：用 kickoff 再走本函数已有选路与执行，不抄第二份重工具分支
        if tool in {"grant_goal", "resume_goal"} and isinstance(payload, dict) and payload.get("ok"):
            goal_row = (
                payload.get("goal")
                if isinstance(payload.get("goal"), dict)
                else self.db.get_chat_goal(chat_sid)
            )
            snap = self.goal_public(chat_sid, goal=goal_row if isinstance(goal_row, dict) else None)
            if snap is not None:
                yield {"type": "goal", **snap}
            gate_reply = reply
            kickoff = self._goal_kickoff_message(goal_row if isinstance(goal_row, dict) else None)
            work_done: dict[str, Any] | None = None
            for ev in self._rule_chat_events(kickoff, asteroid_id):
                if ev.get("type") == "done":
                    work_done = ev.get("result") if isinstance(ev.get("result"), dict) else None
                else:
                    yield ev
            if work_done:
                tool = str(work_done.get("tool") or tool)
                payload = work_done.get("data")
                work_reply = str(work_done.get("reply") or "")
                reply = f"{gate_reply}\n{work_reply}".strip() if gate_reply else work_reply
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
            return
        self.db.audit("chat", tool, {"text": text, "asteroid_id": asteroid_id})
        if tool in {"propose_goal", "grant_goal", "resume_goal", "pause_goal", "clear_goal", "goal_status"}:
            if tool == "clear_goal" and isinstance(payload, dict) and payload.get("ok"):
                cleared = self.goal_public(chat_sid, cleared=True)
                if cleared is not None:
                    yield {"type": "goal", **cleared}
            else:
                snap = self.goal_public(chat_sid)
                if snap is not None:
                    yield {"type": "goal", **snap}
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

    def _pinned_asteroid_ids(self) -> list[str]:
        rows = self.db.fetchall("SELECT id FROM asteroids WHERE pinned = 1 ORDER BY updated DESC")
        return [str(row["id"]) for row in rows if row.get("id")]

    def _rule_focus(self, asteroid_id: str | None) -> tuple[str | None, str]:
        """Chat focus wins. Otherwise the single pinned asteroid. Never guess among several."""
        if asteroid_id:
            return asteroid_id, "focused"
        pinned = self._pinned_asteroid_ids()
        if len(pinned) == 1:
            return pinned[0], "focused"
        if len(pinned) > 1:
            return None, "many"
        return None, "none"

    def _refresh_data_gaps(
        self, sleeves: tuple[str, ...], gaps: list[str]
    ) -> tuple[list[str], list[dict[str, Any]]]:
        kwargs = self._self_improve_diagnose_kwargs(sleeves, force_tape=False)
        fresh = data_gaps(kwargs["sleeve_tapes"], sentiment_ready=bool(kwargs["sentiment_ready"]))
        kept = [
            item
            for item in gaps
            if "合成盘口" not in item and "舆情源未接" not in item and "不是真K线" not in item and "还没有真K线" not in item
        ]
        return merge_gaps(kept, [str(row["note"]) for row in fresh]), fresh

    def _why_chat(self, asteroid_id: str | None) -> tuple[list[dict[str, Any]], str]:
        if asteroid_id:
            ast_row = self.db.get_asteroid(asteroid_id)
            if ast_row is None:
                return [{"ok": False, "reason": "unknown_asteroid"}], "没有这颗小行星。先打开总览，再对准一颗。"
        else:
            ast_row = None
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
        pending = [
            public_horse(item)
            for item in self.db.list_catalog_horses()
            if str(item.get("status") or "") in {"proposed", "granted_pending"}
        ]
        return {
            "stage": row,
            "lessons": lessons,
            "goal": GOAL,
            "schedule": self.schedule_public(),
            "pending_horses": pending,
            **(self._self_improve_card_fields(row) if row else {}),
        }

    def schedule_public(self) -> dict[str, Any]:
        pending_n = sum(
            1
            for item in self.db.list_catalog_horses()
            if str(item.get("status") or "") in {"proposed", "granted_pending"}
        )
        return schedule_public(
            self.db.get_self_improve_schedule(),
            unseen_briefing=self._unseen_briefing(),
            pending_n=pending_n,
        )

    def _unseen_briefing(self) -> bool:
        done = (
            self.db.last_self_improve_stage("done")
            or self.db.last_self_improve_stage("failed")
            or self.db.last_self_improve_stage("cancelled")
        )
        if not done:
            return False
        from pulsar.recursive_self_improvement.schedule import parse_ts

        informed = parse_ts(self.db.get_self_improve_schedule().get("informed_at"))
        finished = parse_ts(done.get("finished") or done.get("updated"))
        if finished is None:
            return False
        if informed is None:
            return True
        if finished.tzinfo is None:
            finished = finished.replace(tzinfo=informed.tzinfo)
        return finished > informed

    def patch_self_improve_schedule(self, fields: dict[str, Any] | None) -> dict[str, Any]:
        payload = dict(fields or {})
        updates: dict[str, Any] = {}
        denied: list[str] = []
        if "enabled" in payload:
            updates["enabled"] = bool(payload.get("enabled"))
        if "paused" in payload:
            updates["paused"] = bool(payload.get("paused"))
        if "interval_seconds" in payload:
            updates["interval_seconds"] = clamp_interval(
                payload.get("interval_seconds"),
                float(self.settings.pulsar_improve_schedule_min_seconds),
            )
        if "standing_scopes" in payload:
            kept, denied = sanitize_standing(payload.get("standing_scopes"))
            updates["standing_scopes"] = kept
        if updates:
            self.db.patch_self_improve_schedule(updates)
            self.db.audit("recursive_self_improvement", "schedule", updates)
        return {"ok": True, "schedule": self.schedule_public(), "denied": denied}

    def ack_self_improve(self, stage_id: str | None = None) -> dict[str, Any]:
        self.db.patch_self_improve_schedule({"informed_at": utcnow()})
        return self.self_improve_public(stage_id)

    def _persist_assistant_message_data(
        self,
        tool: Any,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """落库助手消息 data：保留 model，并为递归自我改进审批卡保留回放所需字段。"""
        payload: dict[str, Any] = {"model": result.get("model")}
        tool_name = str(tool or "").strip()
        raw = result.get("data")
        if tool_name not in {"propose_self_improve", "grant_self_improve", "self_improve_briefing"}:
            return payload
        if not isinstance(raw, dict):
            return payload
        stage = raw.get("stage") if isinstance(raw.get("stage"), dict) else None
        card: dict[str, Any] = self._self_improve_card_fields(stage) if stage else {}
        for key in (
            "id",
            "stage_id",
            "status",
            "target",
            "quote",
            "estimate",
            "scopes",
            "gates",
            "briefing",
            "cancel_requested",
        ):
            if key in raw and raw.get(key) is not None:
                card[key] = raw.get(key)
        stage_id = card.get("stage_id") or card.get("id") or (stage.get("id") if stage else None)
        if stage_id:
            card["stage_id"] = stage_id
            card["id"] = stage_id
        if "cancel_requested" not in card:
            card["cancel_requested"] = bool(stage.get("cancel_requested")) if stage else False
        if card:
            payload.update(card)
        return payload

    def _self_improve_card_fields(self, row: dict[str, Any] | None) -> dict[str, Any]:
        stage = row if isinstance(row, dict) else {}
        inventory = stage.get("inventory") if isinstance(stage.get("inventory"), dict) else {}
        resources = stage.get("resources") if isinstance(stage.get("resources"), dict) else {}
        briefing = stage.get("briefing") if isinstance(stage.get("briefing"), dict) else {}
        steps_list = briefing.get("steps") if isinstance(briefing.get("steps"), list) else []
        done_steps = [
            item
            for item in steps_list
            if isinstance(item, dict) and str(item.get("status") or "") == "done"
        ]
        completed_steps_n = len(done_steps)
        last_completed_step = (
            str(done_steps[-1].get("label") or done_steps[-1].get("id") or "")
            if done_steps
            else ""
        )
        interrupted_reason = str(briefing.get("interrupted_reason") or "").strip()
        if str(stage.get("status") or "") == "interrupted" and not interrupted_reason:
            interrupted_reason = (
                f"执行中途断网或服务重启，已完成前 {completed_steps_n} 步并保存断点，不会打开主网。"
            )
        req = list(stage.get("requested_scopes") or [])
        return {
            "id": stage.get("id"),
            "stage_id": stage.get("id"),
            "status": stage.get("status"),
            "target": {
                "mode": stage.get("mode"),
                "sleeves": list(stage.get("sleeves") or []),
                "goal": stage.get("goal") or GOAL,
                "bottleneck": inventory.get("bottleneck"),
            },
            "quote": dict(resources),
            "estimate": dict(resources),
            "scopes": requested_payload(req),
            "gates": {
                "requires_human_grant": True,
                "live_enabled": bool(self.settings.live_enabled()),
                "live_opened_by_loop": False,
                "kill_tripped": bool(inventory.get("kill")),
                "frozen": list(inventory.get("frozen") or []),
            },
            "briefing": stage.get("briefing"),
            "completed_steps_n": completed_steps_n,
            "last_completed_step": last_completed_step,
            "interrupted_reason": interrupted_reason,
        }

    def dismiss_self_improve(self, stage_id: str) -> dict[str, Any]:
        """仅允许取消尚在 proposed 或 interrupted 态的递归自我改进报备，绝不改写已准许或已跑完记录，也不开主网。"""
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        status = str(row.get("status") or "")
        if status not in {"proposed", "interrupted"}:
            return {"ok": False, "reason": "not_proposed", "stage": row, "status": status}
        patched = self.db.patch_self_improve_stage(
            stage_id,
            {"status": "dismissed", "finished": utcnow()},
        )
        run_row = self.db.get_agent_run(f"run_{stage_id}")
        if run_row is not None and str(run_row.get("status") or "") not in {"done", "dismissed", "cancelled"}:
            self.db.upsert_agent_run(
                run_id=str(run_row["run_id"]),
                kind=str(run_row.get("kind") or "self_improve"),
                ref_id=stage_id,
                status="dismissed",
                current_step=run_row.get("current_step"),
                checkpoint=dict(run_row.get("checkpoint") or {}),
                budget=dict(run_row.get("budget") or {}),
                error_code="dismissed",
                error_detail="已暂缓本次继续执行",
                finished_at=utcnow(),
            )
        self.db.audit("recursive_self_improvement", "dismiss", {"id": stage_id, "from_status": status})
        stage = patched or row
        return {
            "ok": True,
            "stage": stage,
            "live_enabled": self.settings.live_enabled(),
            "live_opened_by_loop": False,
            **self._self_improve_card_fields(stage),
        }

    def cancel_self_improve(self, stage_id: str) -> dict[str, Any]:
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        status = str(row.get("status") or "")
        if status in {"proposed", "granted"}:
            patched = self.db.patch_self_improve_stage(
                stage_id, {"status": "cancelled", "finished": utcnow()}
            )
            self.db.audit("recursive_self_improvement", "cancel", {"id": stage_id, "status": status})
            return {"ok": True, "stage": patched}
        if status == "running":
            patched = self.db.patch_self_improve_stage(stage_id, {"cancel_requested": 1})
            self.db.audit("recursive_self_improvement", "cancel_request", {"id": stage_id})
            return {"ok": True, "stage": patched, "note": "正在停这一轮"}
        return {"ok": False, "reason": "already_finished", "stage": row}

    def _self_improve_should_stop(self, stage_id: str) -> bool:
        row = self.db.get_self_improve_stage(stage_id)
        return bool(row and (row.get("cancel_requested") or row.get("status") == "cancelled"))

    def ensure_self_improve_clock(self) -> None:
        if self._rsi_clock_started:
            return
        self._rsi_clock_started = True

        def _loop() -> None:
            while True:
                time.sleep(20)
                try:
                    self.tick_self_improve_schedule()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    now = time.time()
                    extend = self._tape_follow_at <= 0 or (now - self._tape_follow_at) >= 900
                    if extend:
                        self._tape_follow_at = now
                    self.follow_second_sandbox(extend=extend)
                except Exception:  # noqa: BLE001
                    pass

        threading.Thread(target=_loop, daemon=True, name="pulsar-rsi-clock").start()

    def _kick_self_improve_run(self, stage_id: str, *, resume: bool = False) -> str:
        if not self._rsi_run_lock.acquire(blocking=False):
            return "busy"

        def _run() -> None:
            try:
                self.run_self_improve(stage_id, resume=resume)
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._rsi_run_lock.release()

        threading.Thread(target=_run, daemon=True, name="pulsar-rsi-run").start()
        return "started"

    def resume_self_improve(
        self,
        stage_id: str,
        *,
        drain: bool = False,
        on_progress: Any = None,
        retry_backoff_base: float = 1.0,
    ) -> dict[str, Any]:
        """从断点恢复被中断的递归自我改进阶段，不重跑已完成步骤，不开主网。"""
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        status = str(row.get("status") or "")
        if status != "interrupted":
            return {"ok": False, "reason": "not_interrupted", "stage": row, "status": status}
        if drain:
            return self.run_self_improve(
                stage_id,
                on_progress=on_progress,
                resume=True,
                retry_backoff_base=retry_backoff_base,
            )
        if not self._rsi_run_lock.acquire(blocking=False):
            latest = self.db.get_self_improve_stage(stage_id) or row
            return {
                **self._self_improve_card_fields(latest),
                "ok": False,
                "reason": "busy",
                "stage": latest,
                "live_opened_by_loop": False,
            }
        cur = self.db.get_self_improve_stage(stage_id)
        if cur is None or str(cur.get("status") or "") != "interrupted":
            self._rsi_run_lock.release()
            if cur is None:
                return {"ok": False, "reason": "unknown_stage"}
            return {
                **self._self_improve_card_fields(cur),
                "ok": False,
                "reason": "not_interrupted",
                "stage": cur,
                "status": cur.get("status"),
            }
        # 在启动后台线程前同步落盘 status="running"，彻底消除返回旧态 interrupted 与双启动竞态
        running_stage = self.db.patch_self_improve_stage(stage_id, {"status": "running"}) or cur

        def _run() -> None:
            try:
                self.run_self_improve(
                    stage_id,
                    resume=True,
                    retry_backoff_base=retry_backoff_base,
                    _premarked_running=True,
                )
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._rsi_run_lock.release()

        threading.Thread(target=_run, daemon=True, name="pulsar-rsi-run").start()
        return {
            **self._self_improve_card_fields(running_stage),
            "ok": True,
            "reason": "started",
            "stage": running_stage,
            "live_opened_by_loop": False,
        }

    def list_runs(
        self,
        *,
        status: str | None = None,
        kind: str | None = None,
        limit: int = 30,
    ) -> dict[str, Any]:
        rows = self.db.list_agent_runs(status=status, kind=kind, limit=limit)
        return {"ok": True, "runs": rows, "count": len(rows)}

    def get_run(self, run_id: str) -> dict[str, Any]:
        row = self.db.get_agent_run(run_id)
        if row is None:
            return {"ok": False, "reason": "unknown_run"}
        steps = self.db.list_run_steps(run_id)
        return {"ok": True, "run": row, "steps": steps}

    def tick_self_improve_schedule(self, *, force: bool = False, drain: bool = False) -> dict[str, Any]:
        sched = self.db.get_self_improve_schedule()
        if not sched.get("enabled") or sched.get("paused"):
            return {"ok": True, "reason": "idle", "schedule": self.schedule_public()}
        busy = self.db.last_self_improve_stage("running")
        if busy:
            return {"ok": True, "reason": "busy", "stage": busy, "schedule": self.schedule_public()}
        standing = list(sched.get("standing_scopes") or [])
        waiting = self.db.last_self_improve_stage("proposed")
        if waiting and not standing:
            return {
                "ok": True,
                "reason": "waiting_grant",
                "stage": waiting,
                "schedule": self.schedule_public(),
            }
        if waiting and standing:
            granted = self.grant_self_improve(str(waiting["id"]), standing)
            if not granted.get("ok"):
                return granted
            if drain:
                ran = self.run_self_improve(str(waiting["id"]))
                return {**ran, "reason": "started", "schedule": self.schedule_public()}
            kick = self._kick_self_improve_run(str(waiting["id"]))
            return {
                "ok": True,
                "reason": kick,
                "stage": granted.get("stage"),
                "schedule": self.schedule_public(),
            }
        if not force and not schedule_due(sched.get("last_tick"), int(sched.get("interval_seconds") or 86400)):
            return {"ok": True, "reason": "wait", "schedule": self.schedule_public()}
        proposed = self.propose_self_improve(mode="global", origin="schedule")
        if not proposed.get("ok"):
            return proposed
        stage_id = str((proposed.get("stage") or {}).get("id") or "")
        self.db.patch_self_improve_schedule({"last_tick": utcnow(), "last_stage_id": stage_id})
        if not standing:
            return {
                "ok": True,
                "reason": "proposed",
                "stage": proposed.get("stage"),
                "schedule": self.schedule_public(),
            }
        granted = self.grant_self_improve(stage_id, standing)
        if not granted.get("ok"):
            return granted
        if drain:
            ran = self.run_self_improve(stage_id)
            return {**ran, "reason": "started", "schedule": self.schedule_public()}
        kick = self._kick_self_improve_run(stage_id)
        return {
            "ok": True,
            "reason": kick,
            "stage": granted.get("stage"),
            "schedule": self.schedule_public(),
        }

    def propose_self_improve(
        self,
        mode: str = "global",
        sleeve_id: str | None = None,
        *,
        origin: str = "human",
        on_progress: Any = None,
    ) -> dict[str, Any]:
        busy = self.db.last_self_improve_stage("running")
        if busy:
            return {"ok": False, "reason": "busy", "stage": busy}
        chosen = mode if mode in {"thrifty", "chunked", "global"} else "thrifty"
        sleeves = sleeves_for_mode(chosen, sleeve_id)
        _emit_progress(on_progress, "盘点三条资产线状态与缺口…")
        accounts = []
        for market in self.markets.all():
            dump = market.account().model_dump()
            sleeve = SLEEVE_BY_MARKET.get(market.market_id)
            dump["sleeve_id"] = sleeve.id if sleeve else None
            accounts.append(dump)
        diagnosis = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=False))
        inventory = build_inventory(
            venues=self._tape_snapshot(),
            accounts=accounts,
            kill=self._kill_public(),
            live_enabled=self.settings.live_enabled(),
            diagnosis=diagnosis,
        )
        resources = resource_quote(self.settings, chosen, sleeves)
        resources["origin"] = origin if origin in {"human", "schedule"} else "human"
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
            **self._self_improve_card_fields(row),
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
        extra_caps = [name for name in granted if name in WRITE_SCOPES]
        if extra_caps:
            cap_id = "cap_" + uuid.uuid4().hex[:12]
            self.db.add_capability_grant(cap_id, extra_caps, "self_improve")
            self.db.patch_capability_grant(cap_id, "granted", extra_caps)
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
            **self._self_improve_card_fields(patched),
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
            "incumbent_id": metrics.get("incumbent_id"),
            "incumbent_label": metrics.get("incumbent_label"),
        }

    def _self_improve_diagnose_kwargs(self, sleeves: tuple[str, ...], *, force_tape: bool) -> dict[str, Any]:
        sleeve_tapes: dict[str, str] = {}
        venues_by_market = {
            str(row.get("market_id") or ""): row for row in self._tape_snapshot()
        }
        for sleeve in SLEEVES:
            row = venues_by_market.get(sleeve.market_id) or {}
            sleeve_tapes[sleeve.id] = str(
                row.get("tape")
                or getattr(self.markets.get(sleeve.market_id), "tape_source", "synthetic")
            )
        wanted = set(sleeves)
        watch_rows: list[dict[str, Any]] = []
        if force_tape:
            try:
                board = self.tape_board(force=True)
                watch_rows = [
                    item
                    for item in (board.get("watchlist") or [])
                    if item.get("sleeve_id") in wanted
                ]
            except Exception:  # noqa: BLE001
                watch_rows = []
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
            "drawdown_reports": self._drawdown_reports(),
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

    def _self_improve_draft_horses(self, stage_id: str, sleeves: tuple[str, ...]) -> list[dict[str, Any]]:
        del sleeves
        existing = {str(row.get("id") or "") for row in self.db.list_catalog_horses()}
        names = {str(row.get("name") or "") for row in self.db.list_catalog_horses()}
        label = "相对强弱21"
        if label in names or slug_id(label) in existing:
            return []
        out = self.propose_horse(
            label,
            "rsi_mean_reversion",
            {"period": 21, "oversold": 30, "overbought": 70},
            "Wilder 1978 New Concepts in Technical Trading Systems",
            note=f"origin:{stage_id} 递归自我改进报备，周期 21，待人核是否采用",
        )
        horse = out.get("horse") or {}
        return [horse] if horse and out.get("ok") else []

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
                symbol = str(row.get("symbol") or "")
                if not symbol_fits_sleeve(sid, symbol):
                    continue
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
                    "symbol": symbol,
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

    def run_self_improve(
        self,
        stage_id: str,
        *,
        on_progress: Any = None,
        resume: bool = False,
        retry_backoff_base: float = 1.0,
        _premarked_running: bool = False,
    ) -> dict[str, Any]:
        row = self.db.get_self_improve_stage(stage_id)
        if row is None:
            return {"ok": False, "reason": "unknown_stage"}
        status = str(row.get("status") or "")
        if status == "proposed":
            return {"ok": False, "reason": "not_granted", "stage": row}
        if status == "running" and not (resume and _premarked_running):
            return {"ok": False, "reason": "busy", "stage": row}
        if (
            status != "granted"
            and not (resume and status == "interrupted")
            and not (resume and _premarked_running and status == "running")
        ):
            return {"ok": False, "reason": "already_finished", "stage": row}
        granted = set(row.get("granted_scopes") or [])
        if not granted:
            return {"ok": False, "reason": "empty_grant", "stage": row}
        self.begin_assembly_round(str(stage_id))
        sleeves = tuple(row.get("sleeves") or []) or (SLEEVES[0].id,)
        mode = str(row.get("mode") or "thrifty")
        existing_brief = row.get("briefing") if isinstance(row.get("briefing"), dict) else {}
        steps: list[dict[str, Any]] = (
            [dict(item) for item in (existing_brief.get("steps") or []) if isinstance(item, dict)]
            if resume
            else []
        )
        research_rows: list[Any] = []
        research_view: list[dict[str, Any]] = []
        backtests: list[dict[str, Any]] = []
        harness_steps: list[dict[str, Any]] = []
        paper_rows: list[dict[str, Any]] = []
        did: list[str] = []
        findings: list[str] = []
        live_before = self.settings.live_enabled()
        force_tape = "watchlist" in granted or "remote_tape" in granted
        diagnosis: dict[str, Any] = {}
        focus: tuple[str, ...] = sleeves
        gaps = merge_gaps((row.get("inventory") or {}).get("gaps"), [])
        selection: dict[str, Any] = {
            "ranked": [],
            "universe_best": None,
            "scan": [],
        }
        trade = {
            "fills_delta": 0,
            "live_used": False,
            "paper": "paper_trade" in granted,
            "sandbox": "second",
            "hard_stop": False,
            "reports": [],
        }
        killed = bool(self._kill_public().get("tripped"))

        durable = DurableRun(
            self.db,
            f"run_{stage_id}",
            kind="self_improve",
            ref_id=stage_id,
            budget={"mode": mode, "sleeves": list(sleeves)},
            backoff_base=retry_backoff_base,
            on_progress=on_progress,
        )
        restored_ckpt = durable.start_or_resume()
        if restored_ckpt.get("fills_before") is not None:
            fills_before = int(restored_ckpt["fills_before"])
        else:
            fills_before = len(self.db.fetchall("SELECT id FROM orders"))
            durable.checkpoint["fills_before"] = fills_before
            self.db.upsert_agent_run(
                run_id=durable.run_id,
                kind=durable.kind,
                ref_id=durable.ref_id,
                status="running",
                current_step=durable.checkpoint.get("current_step"),
                checkpoint=durable.checkpoint,
                budget=durable.budget,
                pid=os.getpid(),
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
            if self._self_improve_should_stop(stage_id):
                raise StageCancelled()
            self._self_improve_upsert(steps, step)
            publish(extra)
            _emit_progress(on_progress, _format_self_improve_progress(step))

        self.db.patch_self_improve_stage(
            stage_id,
            {"status": "running", "started": row.get("started") or utcnow()},
        )
        try:
            _emit_progress(on_progress, "诊断三条资产线瓶颈…")
            diag_pack = durable.run_step(
                "diagnose",
                "诊断",
                lambda: {"diagnosis": diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=force_tape))},
                input_data={"sleeves": list(sleeves), "force_tape": force_tape},
            )
            diagnosis = dict((diag_pack or {}).get("diagnosis") or {})
            focus = tuple(diagnosis.get("focus_sleeves") or sleeves) or sleeves
            gaps = merge_gaps((row.get("inventory") or {}).get("gaps"), diagnosis.get("gaps"))
            selection["ranked"] = diagnosis.get("ranked_symbols") or []
            killed = bool((diagnosis.get("bottleneck") or {}).get("id") == "kill") or bool(
                self._kill_public().get("tripped")
            )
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
                durable.run_step(
                    "harness_pre_plan",
                    "开工说明书",
                    lambda: {
                        "written": [
                            self._self_improve_write_plan(
                                sid, diagnosis=diagnosis, did=did, findings=findings
                            )
                            for sid in focus
                        ]
                    },
                    input_data={"focus": list(focus), "bottleneck": bottleneck.get("id")},
                )
                did.append("开工前把瓶颈写入说明书")
            upsert({"id": "pick", "label": "选股", "status": "running"})

            def _do_pick() -> dict[str, Any]:
                if "watchlist" in granted or "remote_tape" in granted:
                    scoped_rows = [
                        item
                        for item in (self.tape_board(force=True).get("watchlist") or [])
                        if item.get("sleeve_id") in focus
                        and symbol_fits_sleeve(str(item.get("sleeve_id") or ""), str(item.get("symbol") or ""))
                    ]
                else:
                    scoped_rows = []
                preferred = [
                    (sid, sym)
                    for sid, sym in parse_focus(self.db.list_self_improve_lessons(8))
                    if symbol_fits_sleeve(sid, sym)
                ]
                ranked_syms = rank_watch_symbols(scoped_rows, focus, preferred) or watch_symbols_for(focus)
                if scoped_rows:
                    tape_list = sorted({str(item.get("tape") or "synthetic") for item in scoped_rows})
                else:
                    sleeve_tapes = self._self_improve_diagnose_kwargs(focus, force_tape=False)["sleeve_tapes"]
                    tape_list = sorted({str(sleeve_tapes.get(sid) or "synthetic") for sid in focus}) or ["synthetic"]
                return {
                    "symbols": ranked_syms,
                    "tapes": tape_list,
                    "scoped_n": len(scoped_rows),
                }

            pick_pack = durable.run_step(
                "pick",
                "选股",
                _do_pick,
                input_data={"focus": list(focus), "force_tape": force_tape},
            )
            symbols = list((pick_pack or {}).get("symbols") or []) or watch_symbols_for(focus)
            tapes = list((pick_pack or {}).get("tapes") or ["synthetic"])
            scoped_n = int((pick_pack or {}).get("scoped_n") or 0)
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
                    "n": scoped_n or len(symbols),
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
                    "family": "catalog",
                    "factors": factor_ids,
                    "note": "对照现任冠军。种子是 RSI(14)，可以被打败。马只来自已登记目录。",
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

                def _do_research() -> dict[str, Any]:
                    rows_local: list[Any] = []
                    for sid in focus:
                        rows_local.extend(
                            self.run_family_season(
                                sleeve_ids=(sid,),
                                place_fills=place_fills,
                            )
                        )
                    r_view, p_rows, _fills = self._self_improve_research_view(rows_local)
                    scan_local = self._self_improve_scan_insight(focus)
                    return {
                        "research_view": r_view,
                        "paper_rows": p_rows,
                        "scan": scan_local,
                        "rows_n": len(rows_local),
                    }

                res_pack = durable.run_step(
                    "research",
                    "研究循环",
                    _do_research,
                    input_data={"focus": list(focus), "place_fills": place_fills},
                )
                research_view = list((res_pack or {}).get("research_view") or [])
                paper_rows = list((res_pack or {}).get("paper_rows") or [])
                scan = list((res_pack or {}).get("scan") or [])
                rows_n = int((res_pack or {}).get("rows_n") or len(research_view))
                paper_ids = [row.get("factor_id") for row in paper_rows]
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
                        "n": rows_n,
                        "paper": [row.get("factor_id") for row in paper_rows],
                        "rejected": research_view[0].get("rejected_ids") if research_view else [],
                        "note": f"入选模拟盘 {len(paper_ids)} · 拒绝 {sum(item.get('rejected') or 0 for item in research_view)}",
                    }
                )
                did.append(f"研究 {','.join(focus)} 入选模拟盘 {len(paper_ids)}")
            else:
                upsert({"id": "research", "label": "研究循环", "status": "skipped", "reason": "未准许研究"})
            if "catalog_propose" in granted:
                drafts = self._self_improve_draft_horses(stage_id, focus)
                if drafts:
                    diagnosis.setdefault("next_human", [])
                    names = "、".join(str(row.get("name") or row.get("id")) for row in drafts)
                    hint = f"有 {len(drafts)} 匹新马等你核来源并准许：{names}"
                    if hint not in diagnosis["next_human"]:
                        diagnosis["next_human"].insert(0, hint)
                    upsert(
                        {
                            "id": "catalog_propose",
                            "label": "报备新公式",
                            "status": "done",
                            "n": len(drafts),
                            "horses": [row.get("id") for row in drafts],
                            "note": "只报备，人准许后才进目录。引擎还不会算的不会赛马。",
                        }
                    )
                    did.append(hint)
                else:
                    upsert(
                        {
                            "id": "catalog_propose",
                            "label": "报备新公式",
                            "status": "skipped",
                            "reason": "这一轮没有新的可报备公式",
                        }
                    )
            composed: list[str] = []
            if "mix_planet" in granted:
                upsert({"id": "multifactor", "label": "多因子", "status": "running"})

                def _do_mix_planet() -> dict[str, Any]:
                    ids: list[str] = []
                    for sid in focus:
                        legs = paper_legs_for_mix(paper_rows, sid)
                        if len(legs) < 2:
                            continue
                        made = self.compose_asteroid(
                            sid,
                            legs,
                            name="阶段组合 · " + SLEEVE_BY_ID[sid].label_zh,
                            style="conservative",
                            hypothesis="本阶段入选模拟盘的目录因子组合。仍对照现任冠军，不打开主网。",
                        )
                        mix_id = str(((made.get("asteroid") or {}).get("id")) or "")
                        if made.get("ok") and mix_id:
                            ids.append(mix_id)
                    return {"composed": ids}

                mix_pack = durable.run_step(
                    "mix_planet",
                    "多因子",
                    _do_mix_planet,
                    input_data={
                        "focus": list(focus),
                        "paper_ids": [row.get("factor_id") for row in paper_rows],
                    },
                )
                composed = list((mix_pack or {}).get("composed") or [])
                if composed:
                    upsert(
                        {
                            "id": "multifactor",
                            "label": "多因子",
                            "status": "done",
                            "n": len(composed),
                            "asteroid_ids": composed,
                            "note": "已组好，须在脉冲里确认后才回测：" + "、".join(composed),
                        }
                    )
                    did.append("组合同资产线行星（待确认）")
                    findings.append(
                        "新组小行星还没确认，不能进回测。可以说「确认这几张」。"
                    )
                else:
                    upsert(
                        {
                            "id": "multifactor",
                            "label": "多因子",
                            "status": "skipped",
                            "reason": "本阶段入选模拟盘的因子不足两只，不能组合同资产线行星",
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

                def _do_backtests() -> dict[str, Any]:
                    bt_local: list[dict[str, Any]] = []
                    u_best: dict[str, Any] | None = None
                    bt_notes: list[str] = []
                    for aid in targets:
                        if not self._asteroid_confirmed(aid):
                            bt_local.append(
                                {
                                    "asteroid_id": aid,
                                    "ok": False,
                                    "reason": "asteroid_unconfirmed",
                                    "passed": False,
                                    "mix": is_mix(aid),
                                }
                            )
                            continue
                        row_bt = self._self_improve_backtest_one(aid)
                        if row_bt:
                            bt_local.append(row_bt)
                            best = row_bt.get("universe_best")
                            if isinstance(best, dict) and best.get("symbol"):
                                u_best = best
                                primary_sym = row_bt.get("symbol")
                                if best.get("symbol") != primary_sym:
                                    bt_notes.append(
                                        f"回测宇宙 {best.get('symbol')} 收益优于主标的 {primary_sym}"
                                    )
                        upsert(
                            {
                                "id": "backtest",
                                "label": "回测",
                                "status": "running",
                                "n": len(bt_local),
                                "asteroid_ids": [item.get("asteroid_id") for item in bt_local],
                            }
                        )
                    return {"backtests": bt_local, "universe_best": u_best, "bt_findings": bt_notes}

                bt_pack = durable.run_step(
                    "backtest",
                    "回测",
                    _do_backtests,
                    input_data={"targets": targets},
                )
                backtests = list((bt_pack or {}).get("backtests") or [])
                if (bt_pack or {}).get("universe_best"):
                    selection["universe_best"] = bt_pack["universe_best"]
                for note in (bt_pack or {}).get("bt_findings") or []:
                    if note not in findings:
                        findings.append(note)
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
            sandbox_out: dict[str, Any] = {
                "ok": True,
                "sandbox": "second",
                "fills": [],
                "reports": [],
                "hard_stop": False,
                "venue_touched": False,
            }
            if place_fills:
                _emit_progress(on_progress, "第二沙箱 · 进行中")
                sb_pack = durable.run_step(
                    "second_sandbox",
                    "第二沙箱",
                    lambda: {"sandbox_out": self.advance_second_sandbox(sleeve_ids=focus)},
                    input_data={"focus": list(focus), "place_fills": place_fills},
                )
                sandbox_out = dict((sb_pack or {}).get("sandbox_out") or sandbox_out)
            fills_delta = len(self.db.fetchall("SELECT id FROM orders")) - fills_before
            trade["fills_delta"] = fills_delta
            trade["sandbox"] = "second"
            trade["hard_stop"] = False
            trade["venue_touched"] = bool(sandbox_out.get("venue_touched"))
            trade["reports"] = sandbox_out.get("reports") or []
            upsert(
                {
                    "id": "trade",
                    "label": "成交",
                    "status": "done" if place_fills else "skipped",
                    "fills_delta": fills_delta,
                    "paper": place_fills,
                    "live_used": False,
                    "sandbox": "second",
                    "hard_stop": False,
                    "reports": trade["reports"],
                    "reason": None if place_fills else ("停机中" if killed else "未准许模拟实盘成交"),
                }
            )
            if place_fills:
                did.append(f"第二沙箱模拟成交 {fills_delta} 笔")
            decay_out = self.monitor_decay()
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
                if sid and symbol and symbol != primary and symbol_fits_sleeve(sid, symbol):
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
            if (
                best_sym
                and best_sleeve
                and best_sym != primary_sym
                and symbol_fits_sleeve(best_sleeve, best_sym)
            ):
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
            next_bn = advance_bottleneck(this_id, next_diag)
            diagnosis["next_agent"] = [next_bn.get("action") or next_bn.get("why") or next_bn.get("id")]
            diagnosis["next_human"] = next_diag.get("next_human") or diagnosis.get("next_human") or []
            if "harness_edit" in granted:
                upsert({"id": "harness", "label": "说明书", "status": "running"})
                hp_pack = durable.run_step(
                    "harness_post_plan",
                    "说明书",
                    lambda: {
                        "harness_steps": [
                            self._self_improve_write_plan(
                                sid, diagnosis=diagnosis, did=did, findings=findings
                            )
                            for sid in focus
                        ]
                    },
                    input_data={"focus": list(focus), "next_bottleneck": next_bn.get("id")},
                )
                harness_steps = list((hp_pack or {}).get("harness_steps") or [])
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
            allowed, why = continuation_decision(
                granted=granted,
                rounds_done=1,
                max_rounds=int(self.settings.pulsar_improve_max_rounds),
                killed=killed,
                next_bottleneck_id=str(next_bn.get("id") or ""),
                lessons_written=len(lesson_rows),
                live_changed=self.settings.live_enabled() != live_before,
            )
            continuation: dict[str, Any] = {"continued": False, "reason": why, "read_lessons": 0}
            if allowed:
                followed = durable.run_step(
                    "continue_round",
                    "续跑轮次",
                    lambda: self._self_improve_continue_round(
                        stage_id=stage_id,
                        granted=granted,
                        sleeves=sleeves,
                        steps=steps,
                        research_rows=research_rows,
                        research_view=research_view,
                        backtests=backtests,
                        did=did,
                        findings=findings,
                        place_fills=place_fills,
                        selection=selection,
                        force_tape=force_tape,
                        on_progress=on_progress,
                    ),
                    input_data={"focus": list(focus), "granted": sorted(granted)},
                )
                diagnosis = followed["diagnosis"]
                next_bn = followed["next_bottleneck"]
                research_view = list(followed["research_view"])
                for st in followed.get("steps") or []:
                    if isinstance(st, dict):
                        self._self_improve_upsert(steps, st)
                existing_bt_keys = {
                    (str(item.get("asteroid_id") or ""), str(item.get("backtest_id") or ""))
                    for item in backtests
                    if isinstance(item, dict)
                }
                for bt_item in followed.get("backtests") or []:
                    if isinstance(bt_item, dict):
                        key = (str(bt_item.get("asteroid_id") or ""), str(bt_item.get("backtest_id") or ""))
                        if key not in existing_bt_keys:
                            backtests.append(bt_item)
                            existing_bt_keys.add(key)
                for item in followed.get("did") or []:
                    if item and item not in did:
                        did.append(item)
                for item in followed.get("findings") or []:
                    if item and item not in findings:
                        findings.append(item)
                continuation = {
                    "continued": True,
                    "reason": "read_lessons",
                    "read_lessons": followed["read_lessons"],
                    "bottleneck": (diagnosis.get("bottleneck") or {}).get("id"),
                }
            gaps, fresh_gaps = self._refresh_data_gaps(sleeves, gaps)
            research_loop_summary: dict[str, Any] | None = None
            if (
                focus
                and "research" in granted
                and "catalog_propose" in granted
                and (str((next_bn or {}).get("id") or "") == "human_gap" or mode == "research")
            ):
                try:
                    rl_out = self.run_research_loop(
                        sleeve_id=focus[0],
                        max_experiments=3,
                        max_generations=2,
                        max_seconds=30.0,
                        on_progress=on_progress,
                    )
                    research_loop_summary = {
                        "ok": bool(rl_out.get("ok")),
                        "run_id": rl_out.get("run_id"),
                        "sleeve_id": rl_out.get("sleeve_id"),
                        "eval_mode": rl_out.get("eval_mode"),
                        "experiments_run": int(rl_out.get("experiments_run") or 0),
                        "passed_n": int(rl_out.get("passed_n") or 0),
                        "proposals_n": len(rl_out.get("proposals") or []),
                        "stop_reason": rl_out.get("stop_reason"),
                    }
                except Exception:  # noqa: BLE001
                    research_loop_summary = None
            briefing = publish(
                {
                    "memory_written": True,
                    "next_bottleneck": next_bn,
                    "next_agent": [next_bn.get("action") or next_bn.get("why") or next_bn.get("id")],
                    "next_human": diagnosis.get("next_human") or [],
                    "rounds": 2 if continuation["continued"] else 1,
                    "continued": bool(continuation["continued"]),
                    "continuation": continuation,
                    "data_gaps": fresh_gaps,
                    "decay": decay_out,
                    **({"research_loop": research_loop_summary} if research_loop_summary is not None else {}),
                }
            )
            finished = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "done", "briefing": briefing, "finished": utcnow()},
            )
            durable.finish(status="done")
            self.db.audit("recursive_self_improvement", "run", {"id": stage_id, "expected_met": briefing["expected_met"]})
            return {
                **self._self_improve_card_fields(finished),
                "ok": True,
                "stage": finished,
                "briefing": briefing,
                "live_opened_by_loop": False,
            }
        except StageCancelled:
            briefing = publish({"cancelled": True})
            finished = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "cancelled", "briefing": briefing, "finished": utcnow()},
            )
            durable.finish(status="cancelled", error_code="cancelled")
            self.db.audit("recursive_self_improvement", "cancelled", {"id": stage_id})
            return {
                **self._self_improve_card_fields(finished),
                "ok": True,
                "cancelled": True,
                "stage": finished,
                "briefing": briefing,
                "live_opened_by_loop": False,
            }
        except RunInterrupted as exc:
            briefing = publish(
                {
                    "interrupted": True,
                    "interrupted_reason": exc.detail,
                    "error_code": exc.error_code,
                }
            )
            interrupted = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "interrupted", "briefing": briefing},
            )
            self.db.audit(
                "recursive_self_improvement",
                "interrupted",
                {"id": stage_id, "error_code": exc.error_code},
            )
            stage_out = interrupted or row
            return {
                **self._self_improve_card_fields(stage_out),
                "ok": False,
                "interrupted": True,
                "reason": exc.error_code,
                "detail": exc.detail,
                "stage": stage_out,
                "briefing": briefing,
                "live_opened_by_loop": False,
            }
        except Exception as exc:  # noqa: BLE001
            durable.finish(status="failed", error_code=type(exc).__name__, error_detail=str(exc)[:240])
            failed = self.db.patch_self_improve_stage(
                stage_id,
                {"status": "failed", "briefing": {"error": str(exc)[:240], "steps": steps}, "finished": utcnow()},
            )
            return {
                **self._self_improve_card_fields(failed),
                "ok": False,
                "reason": str(exc)[:240],
                "stage": failed,
            }

    def _self_improve_continue_round(
        self,
        *,
        stage_id: str,
        granted: set[str],
        sleeves: tuple[str, ...],
        steps: list[dict[str, Any]],
        research_rows: list[Any],
        research_view: list[dict[str, Any]],
        backtests: list[dict[str, Any]],
        did: list[str],
        findings: list[str],
        place_fills: bool,
        selection: dict[str, Any],
        force_tape: bool,
        on_progress: Any = None,
    ) -> dict[str, Any]:
        """Read this stage's lessons and run one more research round. Same grant. No cron. No live."""

        added_steps: list[dict[str, Any]] = []
        added_backtests: list[dict[str, Any]] = []
        added_did: list[str] = []
        added_findings: list[str] = []

        def _record(step: dict[str, Any]) -> None:
            self._self_improve_upsert(steps, step)
            self._self_improve_upsert(added_steps, step)
            _emit_progress(on_progress, _format_self_improve_progress(step))

        _emit_progress(on_progress, "续跑 · 读教训 · 进行中")
        diagnosis = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=force_tape))
        focus = tuple(diagnosis.get("focus_sleeves") or sleeves) or sleeves
        bottleneck = diagnosis.get("bottleneck") or {}
        read_n = int(diagnosis.get("read_lessons") or 0)
        _record(
            {
                "id": "continue_diagnose",
                "label": "续跑 · 读教训",
                "status": "done",
                "n": read_n,
                "bottleneck": bottleneck.get("id"),
                "note": bottleneck.get("why") or bottleneck.get("label") or bottleneck.get("id"),
            }
        )
        preferred = [
            (sid, sym)
            for sid, sym in parse_focus(self.db.list_self_improve_lessons(8))
            if symbol_fits_sleeve(sid, sym)
        ]
        symbols = rank_watch_symbols([], focus, preferred) or watch_symbols_for(focus)
        selection["ranked"] = symbols
        _record(
            {
                "id": "continue_pick",
                "label": "续跑 · 选股",
                "status": "done",
                "symbols": symbols,
                "sleeves": list(focus),
                "note": "按上一轮教训重排，不编造新标的",
            }
        )
        if "research" in granted:
            _emit_progress(on_progress, "续跑 · 研究 · 进行中")
            round2_rows: list[Any] = []
            for sid in focus:
                round2_rows.extend(
                    self.run_family_season(sleeve_ids=(sid,), place_fills=place_fills)
                )
            research_rows.extend(round2_rows)
            view2, _paper, _fills = self._self_improve_research_view(round2_rows)
            # 合并追加二轮研究结果，不覆盖抹掉第一轮研究摘要
            research_view.extend(view2)
            _record(
                {
                    "id": "continue_research",
                    "label": "续跑 · 研究",
                    "status": "done",
                    "n": len(round2_rows),
                    "note": f"读了 {read_n} 条教训后再研究",
                }
            )
            note_did = f"读教训后续跑研究 {','.join(focus)}"
            did.append(note_did)
            added_did.append(note_did)
        if "backtest" in granted:
            _emit_progress(on_progress, "续跑 · 回测 · 进行中")
            added = 0
            for sid in focus:
                row_bt = self._self_improve_backtest_one(primary_asteroid(sid))
                if row_bt:
                    backtests.append(row_bt)
                    added_backtests.append(row_bt)
                    added += 1
            _record(
                {
                    "id": "continue_backtest",
                    "label": "续跑 · 回测",
                    "status": "done",
                    "n": added,
                    "note": "对照现任冠军",
                }
            )
            note_bt = f"续跑回测 {added} 颗"
            did.append(note_bt)
            added_did.append(note_bt)
        else:
            _record(
                {
                    "id": "continue_backtest",
                    "label": "续跑 · 回测",
                    "status": "skipped",
                    "reason": "未准许回测",
                }
            )
        this_id = str(bottleneck.get("id") or "")
        sleeve_id = focus[0] if focus else None
        if this_id:
            self.db.add_self_improve_lesson(
                stage_id,
                sleeve_id,
                f"LESSON:did:{this_id}",
                {"continued": True, "read_lessons": read_n},
            )
        self.db.add_self_improve_lesson(
            stage_id,
            sleeve_id,
            f"LESSON:did:continued 同一准许内读了 {read_n} 条教训，又跑了一轮研究。",
            {"read_lessons": read_n, "bottleneck": this_id},
        )
        self.remember("递归自我改进", f"同一准许续跑：读了 {read_n} 条教训。未开主网。")
        _record(
            {
                "id": "continue_remember",
                "label": "续跑 · 记忆",
                "status": "done",
                "n": read_n,
                "note": "教训已读，本轮写回",
            }
        )
        did.append("同一准许内读教训后续跑一轮")
        added_did.append("同一准许内读教训后续跑一轮")
        finding_note = f"续跑前读了 {read_n} 条教训"
        findings.append(finding_note)
        added_findings.append(finding_note)
        nxt = diagnose(**self._self_improve_diagnose_kwargs(sleeves, force_tape=False))
        next_bn = advance_bottleneck(this_id, nxt)
        diagnosis["next_agent"] = [next_bn.get("action") or next_bn.get("why") or next_bn.get("id")]
        diagnosis["next_human"] = nxt.get("next_human") or diagnosis.get("next_human") or []
        return {
            "diagnosis": diagnosis,
            "next_bottleneck": next_bn,
            "research_view": list(research_view),
            "read_lessons": read_n,
            "steps": added_steps,
            "backtests": added_backtests,
            "did": added_did,
            "findings": added_findings,
        }

    def grant_and_run_self_improve(
        self,
        stage_id: str,
        scopes: list[str] | None = None,
        *,
        on_progress: Any = None,
    ) -> dict[str, Any]:
        granted = self.grant_self_improve(stage_id, scopes)
        if not granted.get("ok"):
            return granted
        return self.run_self_improve(stage_id, on_progress=on_progress)


def _emit_progress(on_progress: Any, text: str) -> None:
    if not callable(on_progress):
        return
    detail = " ".join(str(text or "").split())
    if not detail:
        return
    try:
        on_progress(detail)
    except Exception:  # noqa: BLE001
        pass


def _format_self_improve_progress(step: dict[str, Any]) -> str:
    label = str(step.get("label") or step.get("id") or "步骤").strip()
    status = str(step.get("status") or "").strip().lower()
    status_zh = {
        "running": "进行中",
        "done": "完成",
        "skipped": "跳过",
        "failed": "失败",
    }.get(status, status or "进行中")
    detail = ""
    symbols = step.get("symbols")
    if isinstance(symbols, list) and symbols:
        detail = "、".join(str(item) for item in symbols[:3] if item)
    elif step.get("id") == "trade" and status == "done":
        detail = f"模拟成交 {int(step.get('fills_delta') or 0)} 笔"
    elif step.get("id") == "backtest" and status == "running" and step.get("n"):
        detail = f"已测 {int(step.get('n') or 0)} 颗"
    elif step.get("note"):
        detail = " ".join(str(step.get("note") or "").split())[:48]
    elif step.get("reason"):
        detail = " ".join(str(step.get("reason") or "").split())[:48]
    elif step.get("tapes") and isinstance(step.get("tapes"), list):
        detail = "、".join(str(item) for item in step["tapes"][:3] if item)
    if detail:
        return f"{label} · {status_zh} · {detail}"
    return f"{label} · {status_zh}"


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
        "confirmed": bool(ast.get("confirmed", True)),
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
        "honesty": payload.get("honesty") or metrics.get("honesty"),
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
            "honesty": payload.get("honesty") or metrics.get("honesty"),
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


def _candles_for_quotes(
    market: Any,
    symbol: str,
    *,
    timeframe: str,
    limit: int,
    allow_synthetic: bool,
) -> tuple[list[Any], str]:
    if market is None:
        return [], "unavailable"
    try:
        try:
            bars = market.candles(
                symbol, timeframe=timeframe, limit=limit, allow_synthetic=allow_synthetic
            )
        except TypeError:
            bars = market.candles(symbol, timeframe=timeframe, limit=limit)
    except Exception:  # noqa: BLE001
        return [], "unavailable"
    tape = str(getattr(market, "_last_tape", None) or getattr(market, "tape_source", "") or "synthetic")
    return list(bars or []), tape


def _unavailable_quote(
    symbol: str,
    *,
    primary: bool,
    timeframe: str = "1h",
) -> dict[str, Any]:
    daily = str(timeframe or "").startswith("1d")
    return {
        "symbol": symbol,
        "last": None,
        "prev": None,
        "change_pct": None,
        "rsi14": None,
        "sparkline": [],
        "primary": primary,
        "tape": "unavailable",
        "stale": False,
        "timeframe": timeframe,
        "last_bar_at": None,
        "change_basis": "prev_close" if daily else "approx_1d",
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
    last_bar_at = None
    if bars:
        ts = getattr(bars[-1], "ts", None)
        if ts is not None:
            last_bar_at = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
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
        "last_bar_at": last_bar_at,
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


_DUST_EVIDENCE_KEYS = ("source", "dust_id", "dossier", "verdict_zh", "season_note")


def _retain_dust_evidence(merged: dict[str, Any], previous: dict[str, Any]) -> None:
    """覆盖证据前留下尘埃云来源、编号、卷宗和结论。这几项不看名字有没有冻住。"""
    for key in _DUST_EVIDENCE_KEYS:
        if key in previous and previous[key] is not None:
            merged[key] = previous[key]


def _label_for_existing_dust(
    spec: Any,
    sleeve_id: str,
    row: dict[str, Any] | None,
    evidence: dict[str, Any],
) -> tuple[str, str]:
    """来源已是尘埃云时，沿用库里的名字和假设。"""
    name = seed_name(spec, sleeve_id)
    hypothesis = seed_hypothesis(spec)
    if str(evidence.get("source") or "") != "dust" or not row:
        return name, hypothesis
    stored_name = str(row.get("name") or "").strip()
    stored_hypothesis = str(row.get("hypothesis") or "").strip()
    return stored_name or name, stored_hypothesis or hypothesis


def _state_from_evidence(evidence: dict[str, Any], derived: str) -> str:
    if evidence.get("retired") or str(evidence.get("state") or "") == "retired":
        return "retired"
    return derived


def _ascii_id(ch: str) -> bool:
    return bool(ch) and (ch.isascii() and (ch.isalnum() or ch == "_"))


def _has_token(text: str, token: str) -> bool:
    if not token or not text:
        return False
    start = 0
    while True:
        at = text.find(token, start)
        if at < 0:
            return False
        before = text[at - 1] if at else ""
        after_at = at + len(token)
        after = text[after_at] if after_at < len(text) else ""
        if not _ascii_id(before) and not _ascii_id(after):
            return True
        start = at + 1


def _spoken_asteroids(rows: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """原话里的名字或编号。同名多颗都算上，不靠工具参数猜。"""

    by_id: list[dict[str, Any]] = []
    by_name: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in rows:
        aid = str(row.get("id") or "")
        name = str(row.get("name") or "").strip()
        if aid and aid not in seen_ids and _has_token(text, aid):
            seen_ids.add(aid)
            by_id.append(row)
        if name and _has_token(text, name):
            by_name.append(row)
    if by_id:
        return by_id
    named: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in by_name:
        aid = str(row.get("id") or "")
        if aid in seen:
            continue
        seen.add(aid)
        named.append(row)
    return named


def _retire_miss(detail: str) -> dict[str, Any]:
    return {"ok": False, "done": False, "reason": "没做成", "detail": detail}


def _retire_ask(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        question = "要退役哪一颗？请点名字或编号。"
    else:
        bits = []
        for row in rows:
            sid = str(row.get("sleeve_id") or "")
            sleeve = SLEEVE_BY_ID.get(sid)
            label = sleeve.label_zh if sleeve else sid
            bits.append(f"{row.get('id')} {row.get('name')} {label}".strip())
        title = str(rows[0].get("name") or "这个策略")
        question = f"有多颗都叫「{title}」，要退役哪一颗？" + "；".join(bits)
    return {
        "ok": False,
        "done": False,
        "ask_user": True,
        "reason": "ambiguous",
        "question": question[:800],
        "candidates": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "sleeve_id": row.get("sleeve_id"),
            }
            for row in rows
        ],
    }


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
    data.pop("bars", None)
    data.pop("overlays", None)
    data.pop("indicators", None)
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


def _exception_chain(exc: BaseException) -> list[BaseException]:
    found: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        found.append(current)
        cause = current.__cause__
        if isinstance(cause, BaseException):
            current = cause
            continue
        context = current.__context__
        if isinstance(context, BaseException) and not current.__suppress_context__:
            current = context
            continue
        current = None
    return found


def _http_status(exc: BaseException) -> int | None:
    for item in _exception_chain(exc):
        response = getattr(item, "response", None)
        status = getattr(response, "status_code", None)
        if isinstance(status, int):
            return status
        matched = re.search(r"stream_(\d{3})", str(item))
        if matched:
            return int(matched.group(1))
    return None


def _endpoint_host(base_url: str) -> str:
    host = (urlparse(base_url or "").hostname or "").strip()
    return host or "这个地址"


_NAME_MARKERS = (
    "nodename nor servname",
    "name or service not known",
    "getaddrinfo",
    "name resolution",
    "temporary failure in name resolution",
    "no address associated with hostname",
    "nodename not known",
)


def _is_name_failure(exc: BaseException) -> bool:
    for item in _exception_chain(exc):
        if isinstance(item, (socket.gaierror, httpx.InvalidURL, httpx.UnsupportedProtocol)):
            return True
        text = str(item).lower()
        if any(mark in text for mark in _NAME_MARKERS):
            return True
    return False


def _is_connect_failure(exc: BaseException) -> bool:
    kinds = (
        httpx.TimeoutException,
        httpx.ConnectError,
        httpx.NetworkError,
        httpx.ProxyError,
        TimeoutError,
        ConnectionError,
    )
    return any(isinstance(item, kinds) for item in _exception_chain(exc))


def _model_unreachable(exc: BaseException) -> bool:
    if _http_status(exc) is not None:
        return True
    for item in _exception_chain(exc):
        if isinstance(item, (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ConnectionError, socket.gaierror)):
            return True
    return False


def _http_error_detail(exc: BaseException, api_key: str = "") -> str:
    try:
        chain = list(_exception_chain(exc))
    except Exception:  # noqa: BLE001
        return ""
    for item in chain:
        response = getattr(item, "response", None)
        if response is not None:
            raw_body: bytes | str = b""
            try:
                content = response.content
                if isinstance(content, (bytes, bytearray, memoryview)) and content:
                    raw_body = bytes(content[:16384])
                elif isinstance(content, str) and content:
                    raw_body = content[:16384]
            except Exception:  # noqa: BLE001
                raw_body = b""
            if not raw_body:
                try:
                    text = response.text
                    if isinstance(text, str) and text:
                        raw_body = text[:16384]
                except Exception:  # noqa: BLE001
                    raw_body = b""
            try:
                detail = extract_http_error_detail(raw_body, api_key)
            except Exception:  # noqa: BLE001
                detail = ""
            if detail:
                return detail
        try:
            matched = re.search(r"stream_\d{3}:\s*(.+)", str(item))
        except Exception:  # noqa: BLE001
            matched = None
        if matched:
            try:
                detail = sanitize_error_text(matched.group(1), api_key)
            except Exception:  # noqa: BLE001
                detail = ""
            if detail:
                return detail
    return ""


def _pulse_failure(exc: Exception, base_url: str = "", api_key: str = "") -> str:
    """LLM 路径失败文案：连不上 vs 跑不动。不拼「先用本地规则」。"""

    if _model_unreachable(exc):
        status = _http_status(exc)
        if status in (401, 403):
            return "这把钥匙对话被拒绝。这句话没有执行。"
        if status == 404:
            return "这个地址没有对话接口。这句话没有执行。"
        if status:
            detail = _http_error_detail(exc, api_key=api_key)
            if detail:
                return f"对话接口返回 HTTP {status}（{detail}）。这句话没有执行。"
            return f"对话接口返回 HTTP {status}。这句话没有执行。"
        host = _endpoint_host(base_url)
        if _is_name_failure(exc):
            return f"模型没连上。解析不了 {host}。这句话没有执行。"
        if _is_connect_failure(exc):
            return (
                f"模型没连上。连 {host} 超时。"
                "若你用代理，请给运行脉冲的进程设置 https_proxy 或 HTTPS_PROXY。"
                "这句话没有执行。"
            )
        return "模型没连上。这句话没有执行。"
    kind = str(exc).strip()
    if kind == "tool_loop_exceeded":
        return "这句话跑不动了：轮次用尽。"
    if kind == "empty_model_reply":
        return "这句话跑不动了：空转。"
    if kind == "repeated_idle":
        return "这句话跑不动了：重复空转。"
    brief = kind[:80] if kind else type(exc).__name__
    return f"这句话跑不动了。{brief}"


def _mark_price(rows: list[dict[str, Any]]) -> float | None:
    for item in reversed(rows):
        if item.get("price"):
            return float(item["price"])
    return None


def _public_result_report(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if not report:
        return None
    return {
        "report_id": report.get("report_id"),
        "summary": report.get("summary"),
        "rsi_verdict": report.get("rsi_verdict"),
        "proposal": report.get("proposal"),
        "triggers": report.get("triggers"),
        "mining": (report.get("summary") or {}).get("mining"),
    }


def mark_day_label(days: Iterable[date | None]) -> str:
    """几个日期收成一句。同一天写当天，跨天从早到晚。没有日期就空。"""

    kept = sorted({
        day for day in days if isinstance(day, date) and not isinstance(day, datetime)
    })
    if not kept:
        return ""
    first = kept[0].isoformat()
    last = kept[-1].isoformat()
    if first == last:
        return first
    return f"{first} 至 {last}"


REPLAY_NO_MINUTE = "从冻结时点重放已收完的分钟。冻结时点没改。没有这段分钟，没有用日线代替。"


def _held_by_screen_name(held: dict[str, float]) -> dict[str, float]:
    """把账上符号收成名单写法，方便和初筛对照。"""

    from pulsar.markets.minute_screen import _names

    merged: dict[str, float] = {}
    for raw, qty in held.items():
        names = _names([str(raw)])
        key = names[0] if names else str(raw or "")
        if not key:
            continue
        merged[key] = float(merged.get(key) or 0.0) + float(qty or 0.0)
    return merged


def _minute_unit(
    prefix: list,
    *,
    sleeve: Any,
    notional: float,
    names: int,
    available_cash: float | None = None,
    max_order_notional: float | None = None,
) -> float:
    """数量只看信号这根已经收完的收盘。后面那根的收盘不参加。"""

    if not prefix:
        return 0.0
    mark = float(getattr(prefix[-1], "close", 0) or 0)
    if mark <= 0:
        return 0.0
    width = max(1, int(names))
    sid = str(getattr(sleeve, "id", "") or "")
    if sid in {"us_equity", "us_equity_short"}:
        return affordable_lot_qty(
            sid,
            notional,
            mark,
            available_cash=available_cash,
            max_order_notional=max_order_notional,
        )
    return lot_qty(sid, max(float(getattr(sleeve, "min_qty", 0) or 0), notional / width / mark))


def _minute_fill_key(symbol: object, side: object, signal_ts: object, fill_ts: object) -> tuple[str, str, str, str]:
    signal = parse_ts(signal_ts)
    fill = parse_ts(fill_ts)
    return (
        str(symbol or ""),
        str(side or ""),
        signal.isoformat() if signal is not None else "",
        fill.isoformat() if fill is not None else "",
    )


def _minute_replay_ids(freeze: dict[str, Any]) -> set[str] | None:
    """重放走完后，要排除的是重放前那些冻住之后的旧日线成交。

    没走完返回空，旧账仍算在里面。走完之后冻结前的仓和后来的分钟成交都留着。
    """

    spec = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
    replay = spec.get("minute_replay") if isinstance(spec, dict) else None
    if not isinstance(replay, dict) or not replay.get("done"):
        return None
    return {str(item) for item in (replay.get("dropped_ids") or []) if item}


def _minute_replay_started(freeze: dict[str, Any]) -> bool:
    spec = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
    replay = spec.get("minute_replay") if isinstance(spec, dict) else None
    return isinstance(replay, dict) and bool(replay.get("started") or replay.get("done"))


def _minute_replay_can_resume(freeze: dict[str, Any]) -> bool:
    """分钟重放已开跑且指针已越过已记起点，可接着走。

    人选新起点重置后 last_replay 会贴在 replay_from 上，此时不算续跑，
    避免再打「从上次重放点继续」与「按新起点重跑」打架。旧数据没有
    replay_from 时仍对照冻结点。
    """

    if not _minute_replay_started(freeze):
        return False
    spec = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
    replay = spec.get("minute_replay") if isinstance(spec, dict) else None
    mr = replay if isinstance(replay, dict) else {}
    edge = parse_ts(mr.get("replay_from")) or parse_ts(freeze.get("cutoff_ts"))
    cursor = parse_ts(freeze.get("last_replay_ts"))
    return edge is not None and cursor is not None and cursor > edge


def _minute_stamp(value: object) -> datetime | None:
    ts = parse_ts(value)
    if ts is None:
        return None
    return ts.astimezone(timezone.utc).replace(second=0, microsecond=0)


def _minute_replay_needs_reset(freeze: dict[str, Any], start: datetime) -> bool:
    """人选新起点与冻住条已记的重放起点不一致 → 要蒙眼重跑，不能卡在尖上。"""

    if not _minute_replay_started(freeze):
        return False
    want = _minute_stamp(start)
    if want is None:
        return False
    spec = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
    replay = spec.get("minute_replay") if isinstance(spec, dict) else None
    mr = replay if isinstance(replay, dict) else {}
    stored = _minute_stamp(mr.get("replay_from"))
    if stored is not None:
        return stored != want
    # 旧数据没记下 replay_from：已走完或指针不在新起点上，都按新起点重跑。
    last = _minute_stamp(freeze.get("last_replay_ts"))
    if last is None:
        return True
    if mr.get("done") and last != want:
        return True
    return last != want and last > want


def _short_replay_ts(value: object) -> str:
    ts = parse_ts(value)
    if ts is None:
        return ""
    return ts.strftime("%Y-%m-%d %H:%M")


def _replay_from_tip(value: object) -> str:
    ts = parse_ts(value)
    if ts is None:
        text = " ".join(str(value or "").split())
        if text in {"freeze", "custom"}:
            return ""
        return text[:32]
    if ts.hour == 0 and ts.minute == 0 and ts.second == 0:
        return ts.strftime("%Y-%m-%d")
    return ts.strftime("%Y-%m-%d %H:%M")


def _resource_start_ts(box: dict[str, Any] | None) -> str | None:
    if not isinstance(box, dict):
        return None
    start = box.get("start_ts")
    if start:
        return str(start)
    raw = box.get("replay_from")
    if raw and str(raw) not in {"freeze", "custom"}:
        return str(raw)
    return None


def _split_replay_args(
    replay_from: object,
    start_ts: object = None,
) -> tuple[str | None, object]:
    """界面：replay_from=freeze|custom + start_ts；工具：replay_from 直接是时间。"""

    mode = None
    raw: object = None
    rf = str(replay_from).strip() if replay_from is not None and replay_from != "" else ""
    if rf in {"freeze", "custom"}:
        mode = rf
        raw = start_ts
    elif rf:
        raw = replay_from
        mode = "custom"
    elif start_ts is not None and start_ts != "":
        raw = start_ts
        mode = "custom"
    return mode, raw


def _parse_replay_from_raw(raw: object) -> datetime | None:
    """读用户选定的重放起点。仅日期时按美东零点。"""

    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    text = str(raw).strip()
    if not text or text in {"freeze", "custom"}:
        return None
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            from zoneinfo import ZoneInfo

            day = date.fromisoformat(text)
            return datetime(day.year, day.month, day.day, 0, 0, tzinfo=ZoneInfo("America/New_York"))
        except ValueError:
            return None
    return parse_ts(text)


def _stamp_replay_from(
    resources: dict[str, Any] | None,
    raw: object,
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """把重放起点记进 resources。界面记 replay_from=freeze|custom + start_ts。"""

    from pulsar.markets.minute_screen import last_closed_minute

    box = dict(resources or {})
    if mode in {"freeze", "custom"}:
        box["replay_from"] = mode
    if raw is None or raw == "":
        if mode == "freeze":
            box.pop("start_ts", None)
        return {"ok": True, "resources": box}
    moment = _parse_replay_from_raw(raw)
    if moment is None:
        return {
            "ok": False,
            "reason": "bad_replay_from",
            "reply": "重放起点看不懂，请用日期或带时区的时间。",
        }
    closed = last_closed_minute()
    stamped = moment.astimezone(timezone.utc).replace(second=0, microsecond=0)
    if stamped > closed:
        stamped = closed
    box["start_ts"] = stamped.isoformat()
    if mode in {"freeze", "custom"}:
        box["replay_from"] = mode
    elif box.get("replay_from") not in {"freeze", "custom"}:
        box["replay_from"] = stamped.isoformat()
    return {"ok": True, "resources": box}


def _resolve_replay_start(
    cutoff: object,
    replay_from: object,
    *,
    now: datetime | None = None,
) -> datetime | None:
    """重放 walk / pull 起点：默认冻结点；用户选定日夹到 [cutoff, last_closed]。"""

    from pulsar.markets.minute_screen import last_closed_minute

    edge = parse_ts(cutoff)
    if edge is None:
        return None
    edge = edge.astimezone(timezone.utc).replace(second=0, microsecond=0)
    closed = last_closed_minute(now)
    chosen = _parse_replay_from_raw(replay_from)
    if chosen is None:
        return edge
    stamped = chosen.astimezone(timezone.utc).replace(second=0, microsecond=0)
    if stamped < edge:
        return edge
    if stamped > closed:
        return closed
    return stamped


def _last_replay_progress_tip(rows: list[dict[str, str]]) -> str:
    if not rows:
        return ""
    if len(rows) == 1:
        tip = _short_replay_ts(rows[0].get("last_replay"))
        return f"上次重放点 {tip}" if tip else "上次重放点已记下"
    return f"上次重放点 {len(rows)} 条"


def _without_dropped(orders: list[dict[str, Any]], freeze: dict[str, Any]) -> list[dict[str, Any]]:
    dropped = _minute_replay_ids(freeze)
    if not dropped:
        return orders
    return [row for row in orders if str(row.get("id") or "") not in dropped]


def _replay_reply(
    chosen: list[dict[str, Any]],
    missing: list[str],
    fills: list[dict[str, Any]],
    walked_all: bool,
    *,
    any_ready: bool = False,
    pull_failed: list[dict[str, Any]] | None = None,
) -> str:
    if not chosen:
        return "没有已冻住的策略。冻结时点没改。"
    names: list[str] = []
    seen: set[str] = set()
    for name in missing:
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    gap = f"{'、'.join(names)} 没有这段分钟。" if names else ""
    fill_note = _pull_failed_tip(pull_failed)
    # 已走到尖（0 笔）或个别缺分钟：不要用「没有这段分钟」盖掉整句。
    if fills or walked_all or any_ready:
        body = f"从冻结时点重放已收完的分钟。冻结时点没改。分钟成交 {len(fills)} 笔。"
        parts = [body]
        if gap:
            parts.append(gap)
        if fill_note:
            parts.append(fill_note)
        return "".join(parts) if gap or fill_note else body
    # 真正没有任何可走分钟
    if names:
        return f"{REPLAY_NO_MINUTE}{gap}" + (fill_note or "")
    if fill_note:
        return f"{REPLAY_NO_MINUTE}{fill_note}"
    return REPLAY_NO_MINUTE


def _pull_failed_tip(rows: list[dict[str, Any]] | None) -> str:
    """短缓存按日补历史分钟失败时说人话：写明超时/空历史/哪一天。"""

    if not rows:
        return ""
    days: list[str] = []
    seen_days: set[str] = set()
    symbols: list[str] = []
    seen_sym: set[str] = set()
    kinds: list[str] = []
    seen_kind: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        day = str(row.get("day") or "").strip()
        if day and day not in seen_days:
            seen_days.add(day)
            days.append(day)
        name = str(row.get("symbol") or "").strip()
        if name and name not in seen_sym:
            seen_sym.add(name)
            symbols.append(name)
        reason = str(row.get("reason") or "")
        kind = ""
        if "超时" in reason:
            kind = "超时"
        elif "空历史" in reason:
            kind = "空历史"
        elif "限流" in reason:
            kind = "限流"
        if kind and kind not in seen_kind:
            seen_kind.add(kind)
            kinds.append(kind)
    if not days and not symbols:
        return ""
    why = "、".join(kinds) if kinds else "没补上"
    if days:
        span = days[0] if len(days) == 1 else f"{days[0]} 至 {days[-1]}"
        who = f"{'、'.join(symbols[:4])} 等" if len(symbols) > 4 else "、".join(symbols)
        if who:
            return f"短缓存补历史分钟失败（{why}，{span}）；现在只有最近已写入的日子。涉及 {who}。"
        return f"短缓存补历史分钟失败（{why}，{span}）；现在只有最近已写入的日子。"
    who = "、".join(symbols[:6])
    return f"短缓存补历史分钟失败（{why}）；涉及 {who}。"


def _fill_after_cutoff(row: dict[str, Any], cutoff: object) -> bool:
    """Second-sandbox fills on or after the freeze cutoff. Older paper fills stay out."""

    if str(row.get("sandbox") or "").lower() == "second":
        ts = parse_ts(row.get("ts"))
        edge = parse_ts(cutoff)
        if ts is None or edge is None:
            return True
        return ts >= edge
    ts = parse_ts(row.get("ts"))
    edge = parse_ts(cutoff)
    if ts is None or edge is None:
        return False
    return ts >= edge


def build_runtime(settings: Settings | None = None, db_path=None) -> Runtime:
    settings = settings or get_settings()
    settings.ensure_dirs()
    apply_llm_file(settings)
    db = Database(db_path or settings.pulsar_db_path)
    markets = MarketRegistry(settings)
    decision = get_decision_port(settings)
    kill = KillSwitch()
    risk = RiskOfficer(db, decision, kill, limits_from_settings(settings))
    machine = PromotionMachine(db, decision, data_dir=settings.pulsar_data_dir)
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
