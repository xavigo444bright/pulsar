"""Restricted pulse workers. Cannot grant, kill, season, or write the repo."""

from __future__ import annotations

from typing import Any

from pulsar.agents.browse import extract_url, verify_page
from pulsar.agents.workspace import grep_paths, web_fetch, web_search

KINDS = ("research", "verify", "fetch", "review")
MAX_ROUNDS = 4
WORKER_DENY = frozenset(
    {
        "grant_capabilities",
        "grant_self_improve",
        "grant_plugin",
        "grant_horse",
        "permit_dust",
        "confirm_dust_promote",
        "compose_dust",
        "fetch_dust_link",
        "import_dust",
        "request_dust_promote",
        "complete_dust",
        "cancel_dust_promote",
        "grant_external",
        "grant_assembly_limit",
        "grant_goal",
        "grant_sandbox_reset",
        "propose_horse",
        "propose_capabilities",
        "propose_plugin",
        "propose_external",
        "propose_assembly_limit",
        "propose_goal",
        "propose_sandbox_reset",
        "resume_goal",
        "pause_goal",
        "clear_goal",
        "plugin_call",
        "external_call",
        "trip_kill",
        "write_repo",
        "run_family_season",
        "spawn_worker",
        "enable_live",
        "place_live_order",
        "start_quote_stream",
        "stop_quote_stream",
    }
)
WORKER_ALLOW = {
    "research": {
        "overview",
        "list_asteroids",
        "get_asteroid",
        "search_archive",
        "diagnose_tape",
        "membership_as_of",
        "tape_coverage",
        "gaps_tail",
        "snapshot_get",
        "read_knowledge",
        "audit_honesty",
        "backtest_asteroid",
        "list_catalog",
        "read_path",
        "grep_workspace",
    },
    "verify": {"verify_page", "read_path", "grep_workspace", "read_image"},
    "fetch": {"web_search", "web_fetch", "read_path", "verify_page"},
    "review": {
        "read_path",
        "grep_workspace",
        "search_archive",
        "diagnose_tape",
        "audit_honesty",
        "read_knowledge",
    },
}


def tools_for(kind: str, catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    allow = WORKER_ALLOW.get(kind if kind in KINDS else "verify", WORKER_ALLOW["verify"])
    picked: list[dict[str, Any]] = []
    for item in catalog:
        fn = (item.get("function") or {}) if isinstance(item, dict) else {}
        name = str(fn.get("name") or "")
        if name in allow:
            picked.append(item)
    return picked


def run_worker(
    runtime: Any,
    kind: str,
    goal: str,
    asteroid_id: str | None = None,
) -> dict[str, Any]:
    name = kind if kind in KINDS else "verify"
    text = " ".join(str(goal or "").split())
    if getattr(runtime, "_worker_depth", 0) >= 1:
        return {"ok": False, "reason": "nested_worker"}
    runtime._worker_depth = getattr(runtime, "_worker_depth", 0) + 1
    runtime._in_worker = True
    try:
        endpoint = _ready_endpoint(runtime)
        if endpoint is not None:
            try:
                from pulsar.agents.pulse import PulseAgent, TOOLS

                agent = PulseAgent(
                    runtime,
                    endpoint,
                    tools=tools_for(name, TOOLS),
                    max_rounds=MAX_ROUNDS,
                    worker=True,
                )
                result = agent.converse(text or name, asteroid_id)
                return {
                    "ok": True,
                    "kind": name,
                    "worker": True,
                    "reply": result.get("reply"),
                    "data": result.get("data"),
                    "model": result.get("model"),
                }
            except Exception as exc:  # noqa: BLE001
                fallback = scripted_worker(runtime, name, text, asteroid_id)
                fallback["fallback"] = str(exc)[:180]
                return fallback
        return scripted_worker(runtime, name, text, asteroid_id)
    finally:
        runtime._worker_depth = max(0, getattr(runtime, "_worker_depth", 1) - 1)
        runtime._in_worker = False


def scripted_worker(
    runtime: Any,
    kind: str,
    goal: str,
    asteroid_id: str | None,
) -> dict[str, Any]:
    if kind == "verify":
        url = extract_url(goal) or "http://127.0.0.1:8000/"
        data = verify_page(url, network_ok=runtime.has_capability("network"))
        return {"ok": bool(data.get("ok")), "kind": kind, "worker": True, "data": data, "model": "script"}
    if kind == "fetch":
        url = extract_url(goal)
        if url:
            data = web_fetch(url, allowed=runtime.has_capability("network"))
        else:
            data = web_search(goal, allowed=runtime.has_capability("network"))
        return {"ok": bool(data.get("ok")), "kind": kind, "worker": True, "data": data, "model": "script"}
    if kind == "research":
        data = runtime.audit_honesty(asteroid_id=asteroid_id)
        return {"ok": True, "kind": kind, "worker": True, "data": data, "model": "script"}
    needle = (goal.split() or ["诚实"])[0]
    data = grep_paths(runtime.settings.pulsar_data_dir, needle, "*", "repo")
    return {"ok": bool(data.get("ok")), "kind": kind, "worker": True, "data": data, "model": "script"}


def _ready_endpoint(runtime: Any) -> Any | None:
    settings = getattr(runtime, "settings", None)
    backend = str(getattr(settings, "pulsar_chat_backend", "") or "").strip().lower()
    if backend == "rules":
        return None
    try:
        from pulsar.llm import chat_ready, resolve_llm

        endpoint = resolve_llm(settings)
        if endpoint and chat_ready(endpoint.base_url):
            return endpoint
    except Exception:  # noqa: BLE001
        return None
    return None
