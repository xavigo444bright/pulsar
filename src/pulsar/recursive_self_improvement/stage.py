"""User-woken Recursive Self-Improvement stage: inventory, grant, briefing.

Dream-RSI: online explore, then cheap replay on stored evaluations.
Harness²: propose–probe–compose on the research harness; lessons persist.
Does not flip live, trip kill, raise limits, or patch risk.
"""

from __future__ import annotations

from typing import Any

from pulsar.asteroids import asteroid_id
from pulsar.markets.tapes import RESEARCH_TAPES, tape_label_zh
from pulsar.recursive_self_improvement.budget import MODES, Budget
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.season import season_horses
from pulsar.sleeves import SLEEVE_BY_ID, SLEEVES, watchlist_for

GOAL = "不断优化量化策略，在模拟实盘里得到收益。"

GRANTABLE = (
    "watchlist",
    "remote_tape",
    "research",
    "mix_planet",
    "backtest",
    "paper_trade",
    "harness_edit",
    "briefing",
    "catalog_propose",
    "workspace_write",
    "shell",
    "network",
    "repo_patch",
    "mcp_plugin",
)

DEFAULT_SCOPES = (
    "watchlist",
    "remote_tape",
    "research",
    "mix_planet",
    "backtest",
    "paper_trade",
    "harness_edit",
    "briefing",
    "catalog_propose",
)

ABSOLUTE_DENY = (
    "disable_kill",
    "raise_limits",
    "divert_funds",
    "patch_risk",
    "silent_live",
    "enable_live",
)

SCOPE_ZH = {
    "watchlist": "选股关注",
    "remote_tape": "真K线",
    "research": "研究循环",
    "mix_planet": "同资产线多因子",
    "backtest": "小行星回测",
    "paper_trade": "模拟实盘成交",
    "harness_edit": "改研究说明书",
    "briefing": "阶段简报",
    "catalog_propose": "报备新公式（仍须人核来源并准许）",
    "workspace_write": "写研究工作区",
    "shell": "工作区终端",
    "network": "联网检索",
    "repo_patch": "改仓库（停机和限额核仍禁）",
    "mcp_plugin": "工作区 MCP 插件",
    "live_trade": "主网成交（外环不能自己打开主网开关）",
}

ABSOLUTE_ZH = {
    "disable_kill": "改停机门",
    "raise_limits": "改限额",
    "divert_funds": "挪用真实资金",
    "patch_risk": "改停机和限额核",
    "silent_live": "外环私自打开主网",
    "enable_live": "外环私自打开主网",
}

WORKFLOW = (
    ("diagnose", "诊断"),
    ("pick", "选股"),
    ("clean", "清洗盘口"),
    ("indicators", "技术与交易指标"),
    ("sentiment", "舆情"),
    ("multifactor", "多因子"),
    ("backtest", "回测"),
    ("trade", "成交"),
    ("harness", "说明书"),
    ("remember", "记忆"),
)


def sanitize_scopes(raw: list[str] | tuple[str, ...] | None) -> tuple[list[str], list[str]]:
    seen: list[str] = []
    denied: list[str] = []
    for item in raw or []:
        name = str(item or "").strip()
        if not name:
            continue
        if name in ABSOLUTE_DENY:
            denied.append(name)
            continue
        if name not in GRANTABLE:
            denied.append(name)
            continue
        if name not in seen:
            seen.append(name)
    return seen, denied


def sleeves_for_mode(mode: str, sleeve_id: str | None) -> tuple[str, ...]:
    if mode not in MODES:
        mode = "thrifty"
    if mode == "global":
        return tuple(s.id for s in SLEEVES)
    if sleeve_id and sleeve_id in SLEEVE_BY_ID:
        return (sleeve_id,)
    return (SLEEVES[0].id,)


SECONDS_PER_MATCH = 10
QUOTE_OVERHEAD_SECONDS = 45


def resource_quote(settings: Any, mode: str, sleeves: tuple[str, ...]) -> dict[str, Any]:
    budget = Budget.from_settings(settings, mode if mode in MODES else "thrifty")
    n = max(1, len(sleeves))
    horses = max(1, len(season_horses()))
    laps = 2 if budget.max_rounds >= 2 else 1
    matches = n * horses * laps
    needed = QUOTE_OVERHEAD_SECONDS + SECONDS_PER_MATCH * matches
    seconds = max(float(budget.max_seconds), float(needed))
    return {
        "mode": budget.mode,
        "max_seconds": seconds,
        "max_rounds": budget.max_rounds,
        "max_tokens": budget.max_tokens,
        "sleeves": list(sleeves),
        "est_horses": horses,
        "est_matches": matches,
        "est_research_cycles": matches,
        "est_backtests": n * laps,
        "continuation": "轮次预算至少 2 且准许了研究时，同一准许内读教训再跑一轮赛季，然后停",
        "est_remote_bars": 800 * n,
        "est_paper_fills": "若准许模拟实盘成交，赢过现在最好的之后按信号记账",
        "live_opened_by_loop": False,
        "agent_wide": n > 1,
        "quote_note": "整台代理一轮：三条资产线各自对照现在最好的那一匹。赛马是本机考核，不消耗对话 token。",
    }


def build_inventory(
    *,
    venues: list[dict[str, Any]],
    accounts: list[dict[str, Any]],
    kill: dict[str, Any],
    live_enabled: bool,
    diagnosis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data: list[dict[str, Any]] = []
    for row in venues or []:
        tape = str(row.get("tape") or row.get("tape_source") or "synthetic")
        data.append(
            {
                "id": row.get("market_id") or row.get("id"),
                "tape": tape,
                "ok": bool(row.get("broker_ok") or tape in RESEARCH_TAPES),
                "label": tape_label_zh(tape),
            }
        )
    sentiment_ready = bool((diagnosis or {}).get("sentiment_ready"))
    if sentiment_ready:
        data.append({"id": "public_sentiment", "tape": "public", "ok": True, "label": "公共舆情"})
    gaps: list[str] = []
    if kill.get("tripped"):
        gaps.append("停机已触发，本阶段不会下成交")
    diagnosed = [str(item or "").strip() for item in ((diagnosis or {}).get("gaps") or [])]
    diagnosed = [item for item in diagnosed if item]
    if diagnosed:
        for text in diagnosed:
            if text not in gaps:
                gaps.append(text)
    else:
        if not sentiment_ready:
            gaps.append("舆情源未接。没有编造舆情。")
        if not any(item.get("tape") in RESEARCH_TAPES for item in data):
            gaps.append("还没有真K线。没有补造K线来冒充实盘。")
    inventory = {
        "goal": GOAL,
        "capabilities": [
            {"id": "paper_book", "label": "模拟实盘账本", "ready": True},
            {"id": "research", "label": "目录研究循环", "ready": True},
            {"id": "backtest", "label": "小行星 walk-forward 回测", "ready": True},
            {"id": "harness", "label": "研究说明书外环", "ready": True},
            {"id": "watchlist", "label": "分资产线选股", "ready": True},
            {"id": "mix", "label": "同资产线多因子行星", "ready": True},
            {"id": "memory", "label": "阶段教训与脉冲记忆", "ready": True},
            {"id": "sentiment", "label": "舆情", "ready": sentiment_ready},
        ],
        "data": data,
        "tools": [
            "start_research",
            "backtest_asteroid",
            "start_improve",
            "tape_board",
            "compose_asteroid",
            "remember",
            "search_archive",
            "read_knowledge",
        ],
        "accounts": [
            {
                "sleeve_id": row.get("sleeve_id") or row.get("market_id"),
                "equity": row.get("equity"),
                "tape": row.get("tape"),
            }
            for row in accounts or []
        ],
        "kill": bool(kill.get("tripped")),
        "live_enabled": bool(live_enabled),
        "gaps": gaps,
        "frozen": [ABSOLUTE_ZH[name] for name in ABSOLUTE_DENY if name in ABSOLUTE_ZH],
        "workflow": [{"id": step, "label": label} for step, label in WORKFLOW],
    }
    if diagnosis:
        inventory["diagnosis"] = diagnosis
        inventory["bottleneck"] = diagnosis.get("bottleneck")
        inventory["next_agent"] = diagnosis.get("next_agent") or []
        inventory["next_human"] = diagnosis.get("next_human") or []
        inventory["lessons_n"] = diagnosis.get("read_lessons") or 0
        rsi_drawdown = list(diagnosis.get("rsi_drawdown") or [])
        if rsi_drawdown:
            inventory["rsi_drawdown"] = rsi_drawdown
            inventory["requires_human"] = True
    return inventory


def requested_payload(scopes: tuple[str, ...] | list[str]) -> list[dict[str, str]]:
    return [{"id": name, "label": SCOPE_ZH.get(name, name)} for name in scopes]


def primary_asteroid(sleeve_id: str) -> str:
    return asteroid_id(BASELINE_ID, sleeve_id)


def expected_met(briefing: dict[str, Any]) -> bool:
    trade = briefing.get("trade") or {}
    backtests = briefing.get("backtests") or []
    harness = briefing.get("harness") or []
    if trade.get("fills") or (trade.get("fills_delta") or 0) > 0:
        return True
    if any(row.get("passed") for row in backtests):
        return True
    if harness_holdout_improved(harness):
        return True
    return False


def harness_holdout_improved(harness: list[dict[str, Any]] | None) -> bool:
    for row in harness or []:
        if not row.get("kept"):
            continue
        try:
            before = float(row.get("holdout_before") or 0.0)
            after = float(row.get("holdout_after") or 0.0)
        except (TypeError, ValueError):
            continue
        if after > before + 1e-12:
            return True
    return False


def watch_symbols_for(sleeves: tuple[str, ...] | list[str]) -> list[str]:
    symbols: list[str] = []
    for sid in sleeves or ():
        for name in watchlist_for(str(sid)):
            if name not in symbols:
                symbols.append(name)
    return symbols


def paper_legs_for_mix(paper: list[Any], sleeve_id: str) -> list[str]:
    ids: list[str] = []
    for row in paper or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("sleeve_id") or "") != sleeve_id:
            continue
        fid = str(row.get("factor_id") or "")
        if not fid or fid in {BASELINE_ID, "noise_control"}:
            continue
        if fid not in ids:
            ids.append(fid)
        if len(ids) >= 3:
            break
    return ids
