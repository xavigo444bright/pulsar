"""HTTP MCP-shaped tools for Grok Bot. Live execution is never exposed."""

from __future__ import annotations

from typing import Any

from pulsar.runtime import Runtime

TOOLS = [
    {
        "name": "overview",
        "description": "Accounts, promotion board, kill switch. Paper-safe.",
        "arguments": {},
    },
    {
        "name": "start_research",
        "description": "Run published-catalog mining plus per-sleeve gauntlet. Optional asteroid_id pins one named strategy pack.",
        "arguments": {"asteroid_id": "optional 小行星 id", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "list_factors",
        "description": "Promotion board.",
        "arguments": {},
    },
    {
        "name": "list_asteroids",
        "description": "Named strategy packs (小行星): hypothesis, sleeve, promotion state. Paper-safe.",
        "arguments": {},
    },
    {
        "name": "get_asteroid",
        "description": "Inspect one 小行星: hypothesis, evidence, evaluations with equity curves.",
        "arguments": {"asteroid_id": "required 小行星 id"},
    },
    {
        "name": "patch_asteroid",
        "description": "Rename a 小行星 or edit its hypothesis. Does not place orders.",
        "arguments": {"asteroid_id": "required id", "name": "optional", "hypothesis": "optional"},
    },
    {
        "name": "why_not_promoted",
        "description": "Explain a rejected factor, or one named 小行星 if asteroid_id is set.",
        "arguments": {
            "factor_id": "optional factor id",
            "sleeve_id": "optional sleeve id",
            "asteroid_id": "optional 小行星 id",
        },
    },
    {
        "name": "risk_status",
        "description": "Kill switch and risk events.",
        "arguments": {},
    },
    {
        "name": "get_evals",
        "description": "Recent gate metrics.",
        "arguments": {},
    },
    {
        "name": "harness_status",
        "description": "Research-harness snapshots. Does not roll back fills.",
        "arguments": {"sleeve_id": "optional sleeve id"},
    },
    {
        "name": "replay",
        "description": "List or load a research-run replay (gate metrics and equity curves). Paper-safe.",
        "arguments": {"run_id": "optional run id"},
    },
    {
        "name": "read_knowledge",
        "description": "Sleeve knowledge catalog, or one expanded card. No walk-forward packet.",
        "arguments": {"sleeve_id": "optional sleeve id", "asteroid_id": "optional 小行星 id"},
    },
    {
        "name": "search_archive",
        "description": "List-search failures, walk-forward cards, and mining notes. Does not return the walk-forward packet.",
        "arguments": {
            "asteroid_id": "optional 小行星 id",
            "factor_id": "optional factor id",
            "sleeve_id": "optional sleeve id",
            "reason": "optional failure reason",
            "backtest_id": "optional walk-forward package id",
            "q": "optional free-text over coaching and session titles",
        },
    },
    {
        "name": "read_path",
        "description": "Read a workspace or repo path. Paper-safe. Does not write.",
        "arguments": {"path": "required relative path"},
    },
    {
        "name": "grep_workspace",
        "description": "Search workspace or repo text. Read only.",
        "arguments": {
            "pattern": "required text",
            "glob": "optional glob",
            "zone": "workspace or repo",
        },
    },
    {
        "name": "audit_honesty",
        "description": "Honesty checklist for a backtest or sleeve season. Gaps stay gaps.",
        "arguments": {"asteroid_id": "optional 小行星 id", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "start_improve",
        "description": "One Recursive Self-Improvement step on the research harness (thrifty/chunked/global).",
        "arguments": {"mode": "thrifty|chunked|global", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "propose_self_improve",
        "description": "Wake Recursive Self-Improvement for the whole agent: inventory and resource quote. Does not run until a human grants on the operator laptop. Never enables live.",
        "arguments": {"mode": "thrifty|chunked|global", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "self_improve_briefing",
        "description": "Read the latest Recursive Self-Improvement stage briefing. Paper-safe.",
        "arguments": {"stage_id": "optional stage id"},
    },
    {
        "name": "queue_grokbot",
        "description": "Legacy paper queue. Planet Grok Bot research is folded. Prefer propose_self_improve.",
        "arguments": {"kind": "research|improve|validate", "asteroid_id": "optional"},
    },
    {
        "name": "list_grokbot_jobs",
        "description": "List Grok Bot jobs on this computer.",
        "arguments": {},
    },
    {
        "name": "work_grokbot",
        "description": "Claim and run the oldest queued Grok Bot job on this computer. Paper only.",
        "arguments": {},
    },
]


FORBIDDEN = {
    "place_live_order",
    "enable_live",
    "set_limits",
    "ibkr_live",
    "run_shell",
    "write_workspace",
    "edit_workspace",
    "write_repo",
    "web_search",
    "web_fetch",
    "grant_capabilities",
    "grant_self_improve",
    "grant_plugin",
    "grant_horse",
    "grant_external",
    "grant_assembly_limit",
    "plugin_call",
    "external_call",
    "propose_external",
    "spawn_worker",
    "trip_kill",
}


def mcp_manifest() -> dict[str, Any]:
    return {
        "name": "pulsar",
        "version": "0.1.0",
        "scope": "paper",
        "tools": TOOLS,
        "forbidden": sorted(FORBIDDEN),
        "note": "Grok Bot must run this process in paper mode on its own computer. Live keys stay on the operator laptop.",
    }


def mcp_call(runtime: Runtime, tool: str, arguments: dict[str, Any], token_scope: str = "paper") -> dict[str, Any]:
    if tool in FORBIDDEN:
        raise PermissionError(f"{tool} is not available to Grok Bot")
    if token_scope not in {"paper", "research", "local"}:
        raise PermissionError("mcp scope cannot include live")
    if tool == "overview":
        return runtime.overview()
    if tool == "start_research":
        sleeve_id = arguments.get("sleeve_id")
        sleeve_ids = (sleeve_id,) if sleeve_id else None
        return {
            "results": runtime.research(
                asteroid_id=arguments.get("asteroid_id"),
                sleeve_ids=sleeve_ids,
            )
        }
    if tool == "list_factors":
        return {"board": runtime.overview()["board"]}
    if tool == "list_asteroids":
        return {"asteroids": runtime.list_asteroids()}
    if tool == "get_asteroid":
        asteroid_id = arguments.get("asteroid_id")
        if not asteroid_id:
            raise KeyError("asteroid_id")
        return runtime.get_asteroid(str(asteroid_id))
    if tool == "patch_asteroid":
        asteroid_id = arguments.get("asteroid_id")
        if not asteroid_id:
            raise KeyError("asteroid_id")
        return runtime.patch_asteroid(
            str(asteroid_id),
            {"name": arguments.get("name"), "hypothesis": arguments.get("hypothesis")},
        )
    if tool == "why_not_promoted":
        asteroid_id = arguments.get("asteroid_id")
        if asteroid_id:
            payload, reply = runtime._why_chat(str(asteroid_id))
            return {"items": payload, "reply": reply}
        return {"items": runtime.why(arguments.get("factor_id"), arguments.get("sleeve_id"))}
    if tool == "risk_status":
        ov = runtime.overview()
        return {"kill": ov["kill"], "risk_events": ov["risk_events"], "limits": ov["limits"]}
    if tool == "get_evals":
        return {"evaluations": runtime.overview()["evaluations"]}
    if tool == "replay":
        return runtime.replay(arguments.get("run_id"))
    if tool == "read_knowledge":
        return runtime.read_knowledge(
            sleeve_id=arguments.get("sleeve_id"),
            asteroid_id=arguments.get("asteroid_id"),
        )
    if tool == "search_archive":
        return runtime.search_archive(
            asteroid_id=arguments.get("asteroid_id"),
            factor_id=arguments.get("factor_id"),
            sleeve_id=arguments.get("sleeve_id"),
            reason=arguments.get("reason"),
            backtest_id=arguments.get("backtest_id"),
            q=arguments.get("q") or arguments.get("query"),
        )
    if tool == "read_path":
        from pulsar.agents.workspace import read_path

        return read_path(runtime.settings.pulsar_data_dir, str(arguments.get("path") or ""))
    if tool == "grep_workspace":
        from pulsar.agents.workspace import grep_paths

        zone = "repo" if str(arguments.get("zone") or "") == "repo" else "workspace"
        return grep_paths(
            runtime.settings.pulsar_data_dir,
            str(arguments.get("pattern") or arguments.get("query") or ""),
            str(arguments.get("glob") or "*"),
            zone,
        )
    if tool == "audit_honesty":
        return runtime.audit_honesty(
            asteroid_id=arguments.get("asteroid_id"),
            sleeve_id=arguments.get("sleeve_id"),
        )
    if tool == "harness_status":
        return {"items": runtime.harness_status(arguments.get("sleeve_id"))}
    if tool == "start_improve":
        return runtime.improve(mode=str(arguments.get("mode") or "thrifty"), sleeve_id=arguments.get("sleeve_id"))
    if tool == "propose_self_improve":
        return runtime.propose_self_improve(str(arguments.get("mode") or "global"), arguments.get("sleeve_id"))
    if tool == "self_improve_briefing":
        return runtime.self_improve_public(arguments.get("stage_id"))
    if tool == "queue_grokbot":
        return runtime.queue_grokbot(str(arguments.get("kind") or "research"), arguments.get("asteroid_id"))
    if tool == "list_grokbot_jobs":
        return {"jobs": runtime.grokbot_jobs()}
    if tool == "work_grokbot":
        return runtime.work_grokbot()
    raise KeyError(tool)
