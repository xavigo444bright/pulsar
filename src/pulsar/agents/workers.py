"""Restricted pulse workers. Cannot grant, kill, season, or write the repo."""

from __future__ import annotations

import re
from typing import Any

from pulsar.agents.browse import extract_url, verify_page
from pulsar.agents.workspace import grep_paths, web_fetch, web_search

KINDS = ("research", "verify", "fetch", "review")
MAX_ROUNDS = 4
_COMPLEX_RE = re.compile(
    r"深度|多因子|归因|前视|偏差|审计|推导|假设|复核|对比多个|排查根因|回测诊断|策略设计|交叉验证|过拟合|诚实"
)
_SIMPLE_RE = re.compile(r"查一下|列出|确认状态|看看状态|抓取|打开网页|核验页面")
_VALID_TIERS = frozenset({"auto", "fast", "default", "reasoning"})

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
        "maintain_warehouse",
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
        "warehouse_audit",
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
        "warehouse_audit",
        "audit_honesty",
        "read_knowledge",
    },
}


def infer_worker_tier(kind: str, goal: str) -> str:
    """按子代理类型与目标难易确定模型档位。"""
    name = kind if kind in KINDS else "verify"
    text = " ".join(str(goal or "").split())
    if _COMPLEX_RE.search(text):
        return "reasoning" if name in {"research", "review"} else "default"
    if _SIMPLE_RE.search(text):
        if name in {"verify", "fetch"}:
            return "fast"
        return "fast" if len(text) <= 40 else "reasoning"
    if name in {"verify", "fetch"}:
        return "fast"
    return "reasoning"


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
    tier: str = "auto",
    parent_model: str | None = None,
) -> dict[str, Any]:
    name = kind if kind in KINDS else "verify"
    text = " ".join(str(goal or "").split())
    requested_tier = str(tier or "auto").strip().lower()
    if requested_tier not in _VALID_TIERS:
        requested_tier = "auto"
    if getattr(runtime, "_worker_depth", 0) >= 1:
        return {"ok": False, "reason": "nested_worker"}
    runtime._worker_depth = getattr(runtime, "_worker_depth", 0) + 1
    runtime._in_worker = True
    try:
        chosen_tier = _choose_tier(runtime, name, text, requested_tier)
        endpoint, effective_tier = _ready_tier_endpoint(runtime, chosen_tier, parent_model)
        if endpoint is not None:
            try:
                from pulsar.agents.pulse import PulseAgent, TOOLS

                agent = PulseAgent(
                    runtime,
                    endpoint,
                    tools=tools_for(name, TOOLS),
                    max_rounds=MAX_ROUNDS,
                    worker=True,
                    usage_role=f"worker:{name}",
                    usage_tier=effective_tier,
                )
                result = agent.converse(text or name, asteroid_id)
                return {
                    "ok": True,
                    "kind": name,
                    "worker": True,
                    "reply": result.get("reply"),
                    "data": result.get("data"),
                    "model": result.get("model"),
                    "tier": effective_tier,
                    "requested_tier": requested_tier,
                }
            except Exception as exc:  # noqa: BLE001
                fallback = scripted_worker(runtime, name, text, asteroid_id)
                fallback["tier"] = effective_tier
                fallback["requested_tier"] = requested_tier
                fallback["fallback"] = str(exc)[:180]
                return fallback
        scripted = scripted_worker(runtime, name, text, asteroid_id)
        scripted["tier"] = effective_tier
        scripted["requested_tier"] = requested_tier
        return scripted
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


def _choose_tier(runtime: Any, kind: str, goal: str, requested_tier: str) -> str:
    settings = getattr(runtime, "settings", None)
    auto_subagent = True
    if settings is not None:
        try:
            from pulsar.llm_config import get_llm_routing

            routing = get_llm_routing(settings)
            auto_subagent = bool(routing.get("auto_subagent", True))
        except Exception:  # noqa: BLE001
            auto_subagent = True
    if not auto_subagent:
        return "default"
    if requested_tier in {"fast", "default", "reasoning"}:
        return requested_tier
    return infer_worker_tier(kind, goal)


def _ready_tier_endpoint(
    runtime: Any,
    tier: str,
    parent_model: str | None = None,
) -> tuple[Any | None, str]:
    settings = getattr(runtime, "settings", None)
    if settings is None:
        return (None, "default")
    backend = str(getattr(settings, "pulsar_chat_backend", "") or "").strip().lower()
    if backend == "rules":
        return (None, "default")
    try:
        from pulsar.llm_config import resolve_tier_endpoint

        return resolve_tier_endpoint(settings, tier, fallback_ref=parent_model)
    except Exception:  # noqa: BLE001
        return (None, "default")
