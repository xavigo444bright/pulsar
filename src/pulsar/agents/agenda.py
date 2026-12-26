"""Visible pulse plan. Mix workspace tools with ledger verbs.

Kill, live, and limit changes stay off the plan. Scheduled Recursive Self-Improvement still needs a human grant or standing scopes.
"""

from __future__ import annotations

from typing import Any

SHORT_ROUNDS = 4
MAX_STEPS = 24

AGENDA_TOOLS = (
    "read_knowledge",
    "search_archive",
    "diagnose_tape",
    "get_asteroid",
    "list_asteroids",
    "backtest_asteroid",
    "extend_us_equity_daily",
    "extend_mes_daily",
    "extend_btcusdt_hourly",
    "warehouse_audit",
    "maintain_warehouse",
    "start_quote_stream",
    "stop_quote_stream",
    "quote_stream_status",
    "membership_as_of",
    "tape_coverage",
    "gaps_tail",
    "snapshot_get",
    "sputnik_context",
    "start_research",
    "advance_second_sandbox",
    "replay_frozen_execution",
    "monitor_decay",
    "run_family_season",
    "list_catalog",
    "propose_horse",
    "explore_alpha_dsl",
    "screen_universe_alpha",
    "propose_dsl_freeze",
    "explore_cross_sectional",
    "portfolio_risk_summary",
    "run_research_loop",
    "train_rolling_model",
    "mine_literature_hypotheses",
    "run_agent_evals",
    "oms_execution_status",
    "reconcile_and_slippage_check",
    "canary_readiness_check",
    "dust_cloud",
    "compose_dust",
    "fetch_dust_link",
    "complete_dust",
    "request_dust_promote",
    "confirm_dust_promote",
    "cancel_dust_promote",
    "list_pending_asteroids",
    "confirm_asteroids",
    "assembly_limits_status",
    "propose_assembly_limit",
    "remember",
    "recall",
    "overview",
    "risk_status",
    "propose_coaching",
    "pin_coaching",
    "read_path",
    "write_workspace",
    "edit_workspace",
    "grep_workspace",
    "run_shell",
    "web_search",
    "web_fetch",
    "write_repo",
    "ask_user",
    "audit_honesty",
    "propose_capabilities",
    "grant_self_improve",
    "propose_sandbox_reset",
    "spawn_worker",
    "verify_page",
    "read_image",
    "propose_plugin",
    "plugin_call",
    "propose_external",
    "external_call",
)

FORBIDDEN_PLAN_TOOLS = (
    "trip_kill",
    "enable_live",
    "grant_self_improve_live",
    "disable_kill",
    "raise_limits",
    "divert_funds",
    "patch_risk",
    "silent_live",
    "place_live_order",
    "grant_assembly_limit",
    "reject_assembly_limit",
    "grant_horse",
    "permit_dust",
    "grant_capabilities",
    "grant_plugin",
    "grant_external",
    "grant_sandbox_reset",
)


def accept_agenda(args: dict[str, Any] | None) -> tuple[dict[str, Any] | None, str | None]:
    payload = args or {}
    raw_steps = payload.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        return None, "empty_agenda"
    if len(raw_steps) > MAX_STEPS:
        return None, "agenda_too_long"
    steps: list[dict[str, str]] = []
    for index, item in enumerate(raw_steps, start=1):
        tool, detail = _step_fields(item)
        if tool in FORBIDDEN_PLAN_TOOLS:
            return None, "agenda_tool_forbidden"
        if tool not in AGENDA_TOOLS:
            return None, "agenda_tool_forbidden"
        steps.append({"id": str(index), "tool": tool, "detail": detail[:240], "status": "pending"})
    goal = " ".join(str(payload.get("goal") or "").split())
    return {
        "ok": True,
        "goal": (goal or "量化研究计划")[:240],
        "steps": steps,
    }, None


def next_step(agenda: dict[str, Any] | None) -> dict[str, str] | None:
    if not agenda:
        return None
    for step in agenda.get("steps") or []:
        if step.get("status") == "pending":
            return step
    return None


def mark_done(agenda: dict[str, Any], tool: str) -> bool:
    step = next_step(agenda)
    if step is None or step.get("tool") != tool:
        return False
    step["status"] = "done"
    return True


def pending_count(agenda: dict[str, Any] | None) -> int:
    if not agenda:
        return 0
    return sum(1 for step in agenda.get("steps") or [] if step.get("status") == "pending")


def _step_fields(item: Any) -> tuple[str, str]:
    if isinstance(item, str):
        return item.strip(), ""
    if isinstance(item, dict):
        tool = str(item.get("tool") or item.get("name") or "").strip()
        detail = " ".join(str(item.get("detail") or item.get("note") or "").split())
        return tool, detail
    return "", ""
