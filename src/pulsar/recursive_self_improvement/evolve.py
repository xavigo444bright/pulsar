"""Diagnose workbench / data / selection / memory / glue. Drive the next outer loop.

The granted quant steps still run. Evolution is: name the bottleneck toward
paper profit, act with existing tools, persist lessons the next wake must read.
Never bump memory_topk as theater. Live stays off.
"""

from __future__ import annotations

from typing import Any

from pulsar.markets.tapes import RESEARCH_TAPES, STORED_TAPES
from pulsar.recursive_self_improvement.stage import GOAL
from pulsar.research.gaps import data_gaps, gap_notes
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.sleeves import SLEEVE_BY_ID, symbol_fits_sleeve, watchlist_for

REAL_TAPES = RESEARCH_TAPES

DO_NOT = (
    "不把拧 memory_topk 当成进化",
    "不编造舆情",
    "不打开主网",
    "目录外公式须人准许后才进赛",
)


def extract_tags(lessons: list[dict[str, Any]] | None) -> set[str]:
    tags: set[str] = set()
    for row in lessons or []:
        for token in str(row.get("lesson") or "").split():
            if token.startswith("LESSON:"):
                tags.add(token)
    return tags


def parse_focus(lessons: list[dict[str, Any]] | None) -> list[tuple[str, str]]:
    return _parse_pairs(lessons, "LESSON:focus:")


def parse_acted(lessons: list[dict[str, Any]] | None) -> set[tuple[str, str]]:
    return set(_parse_pairs(lessons, "LESSON:acted:focus:"))


def extract_did(lessons: list[dict[str, Any]] | None) -> set[str]:
    did: set[str] = set()
    alias = {
        "LESSON:research_ignores_watch": "glue_watch_to_research",
        "LESSON:plan_written": "plan_missing",
        "LESSON:failures_logged": "memory_failures",
        "LESSON:topk_noop": "topk_theater",
        "LESSON:sentiment_ready": "sentiment_feed",
    }
    for row in lessons or []:
        for token in str(row.get("lesson") or "").split():
            if token.startswith("LESSON:did:"):
                did.add(token[len("LESSON:did:") :])
            mapped = alias.get(token)
            if mapped:
                did.add(mapped)
    return did


def _parse_pairs(lessons: list[dict[str, Any]] | None, prefix: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for row in lessons or []:
        for token in str(row.get("lesson") or "").split():
            if not token.startswith(prefix):
                continue
            rest = token[len(prefix) :]
            parts = rest.split(":")
            if len(parts) < 2:
                continue
            pair = (parts[0], parts[1])
            if pair in seen or not pair[0] or not pair[1]:
                continue
            seen.add(pair)
            out.append(pair)
    return out


def rank_watch_symbols(
    watch_rows: list[dict[str, Any]] | None,
    sleeves: tuple[str, ...] | list[str],
    preferred: list[tuple[str, str]] | None = None,
) -> list[str]:
    wanted = set(sleeves or ())
    ranked: list[tuple[float, str]] = []
    seen: set[str] = set()
    for sleeve_id, symbol in preferred or []:
        if sleeve_id not in wanted or not symbol_fits_sleeve(sleeve_id, symbol):
            continue
        if symbol not in seen:
            seen.add(symbol)
            ranked.append((10_000.0, symbol))
    for row in watch_rows or []:
        sid = str(row.get("sleeve_id") or "")
        if sid not in wanted:
            continue
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in seen or not symbol_fits_sleeve(sid, symbol):
            continue
        seen.add(symbol)
        change = abs(float(row.get("change_pct") or 0.0))
        rsi = row.get("rsi14")
        extreme = 0.0
        if isinstance(rsi, (int, float)):
            extreme = max(0.0, rsi - 70.0, 30.0 - rsi)
        ranked.append((change + extreme, symbol))
    ranked.sort(key=lambda item: item[0], reverse=True)
    symbols = [name for _, name in ranked]
    if symbols:
        return symbols
    fallback: list[str] = []
    for sid in sleeves:
        for name in watchlist_for(str(sid)):
            if name not in fallback:
                fallback.append(name)
    return fallback


def _rsi_drawdown_input(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drawdown reports as Recursive Self-Improvement input. Never a hard stop."""

    out: list[dict[str, Any]] = []
    for row in rows:
        verdict = row.get("rsi_verdict") or row.get("verdict")
        label = row.get("rsi_label") or row.get("label")
        if isinstance(verdict, dict):
            label = verdict.get("label") or label
            verdict = verdict.get("verdict")
        name = str(verdict or "")
        if name not in {"parameter_aging", "factor_failure", "stop"}:
            continue
        out.append(
            {
                "strategy_id": row.get("strategy_id"),
                "verdict": name,
                "label": label or name,
                "drawdown": row.get("drawdown"),
                "hard_stop": False,
            }
        )
    return out


def diagnose(
    *,
    sleeves: tuple[str, ...] | list[str],
    sleeve_tapes: dict[str, str] | None = None,
    kill: bool = False,
    live_enabled: bool = False,
    lessons: list[dict[str, Any]] | None = None,
    pulse_memories: list[dict[str, Any]] | None = None,
    custom_watches: list[dict[str, Any]] | None = None,
    paper_factors: list[dict[str, Any]] | None = None,
    rejected_factors: list[dict[str, Any]] | None = None,
    mixes: list[dict[str, Any]] | None = None,
    harness_notes: dict[str, str] | None = None,
    watch_rows: list[dict[str, Any]] | None = None,
    sentiment_ready: bool = False,
    drawdown_reports: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Pick one bottleneck toward simulated / granted-fill profit."""
    tapes = sleeve_tapes or {}
    tags = extract_tags(lessons)
    custom_watches = [
        row
        for row in (custom_watches or [])
        if symbol_fits_sleeve(str(row.get("sleeve_id") or ""), str(row.get("symbol") or ""))
    ]
    watch_rows = [
        row
        for row in (watch_rows or [])
        if symbol_fits_sleeve(str(row.get("sleeve_id") or ""), str(row.get("symbol") or ""))
    ]
    focus, skipped = _focus_sleeves(sleeves, tapes)
    gaps: list[str] = []
    for note in gap_notes(data_gaps(tapes, sentiment_ready=sentiment_ready)):
        gaps.append(note)
    if kill:
        gaps.append("停机已触发，本阶段不会下成交")
    for item in skipped:
        gaps.append(item["reason"])
    _ = live_enabled

    next_human: list[str] = []
    if not sentiment_ready:
        next_human.append("公共舆情源接不上时才需要付费资讯或推特钥匙")
    us_tapes = [tapes.get(sid) for sid in ("us_equity", "us_future") if sid in set(sleeves) | set(focus)]
    if any(tape in STORED_TAPES for tape in us_tapes):
        next_human.append("美股/期货通道断了。本阶段用本地已存真K线，不是此刻成交价。")
    elif any(tape not in RESEARCH_TAPES for tape in us_tapes):
        next_human.append("美股/期货要真K线，需要本机 TWS 接通。接通后会把真K线存下来，以后断了也能离线对照。")

    bottleneck = _pick_bottleneck(
        kill=kill,
        sleeves=list(sleeves),
        tapes=tapes,
        focus=focus,
        tags=tags,
        lessons=lessons or [],
        pulse_memories=pulse_memories or [],
        custom_watches=custom_watches or [],
        paper_factors=paper_factors or [],
        mixes=mixes or [],
        harness_notes=harness_notes or {},
        rejected_factors=rejected_factors or [],
        sentiment_ready=sentiment_ready,
    )
    if bottleneck["id"] == "glue_watch_to_research":
        gaps.append("研究循环的晋升仍只吃资产线主标的，选股关注还没接到研究")
    next_agent = [bottleneck.get("action") or bottleneck.get("why") or bottleneck.get("label") or bottleneck.get("id")]

    preferred = [
        (sid, sym) for sid, sym in parse_focus(lessons) if symbol_fits_sleeve(sid, sym)
    ]
    ranked = rank_watch_symbols(watch_rows, focus, preferred)
    rsi_drawdown = _rsi_drawdown_input(drawdown_reports or [])
    for item in rsi_drawdown:
        next_human.append(
            f"{item.get('strategy_id') or '该策略'}：{item.get('label')}。回撤已写入报告并报备，须人准许。"
        )
    return {
        "goal": GOAL,
        "bottleneck": bottleneck,
        "gaps": gaps,
        "next_agent": next_agent,
        "next_human": next_human,
        "focus_sleeves": focus,
        "skip_sleeves": skipped,
        "do_not": list(DO_NOT),
        "read_lessons": len(lessons or []),
        "ranked_symbols": ranked,
        "preferred_focus": [{"sleeve_id": sid, "symbol": sym} for sid, sym in preferred],
        "did_ids": sorted(extract_did(lessons)),
        "sentiment_ready": bool(sentiment_ready),
        "rsi_drawdown": rsi_drawdown,
    }


def format_plan_notes(
    diagnosis: dict[str, Any],
    did: list[str] | None = None,
    findings: list[str] | None = None,
) -> str:
    bottleneck = diagnosis.get("bottleneck") or {}
    lines = [
        f"目标：{diagnosis.get('goal') or GOAL}",
        f"瓶颈：{bottleneck.get('id') or ''} — {bottleneck.get('why') or bottleneck.get('label') or ''}",
        "本阶段做了：" + ("；".join(did) if did else "尚未开工"),
    ]
    if findings:
        lines.append("发现：" + "；".join(str(item) for item in findings if item))
    if diagnosis.get("next_agent"):
        lines.append("Agent下一阶段：" + "；".join(str(item) for item in diagnosis["next_agent"]))
    if diagnosis.get("next_human"):
        lines.append("需要人补：" + "；".join(str(item) for item in diagnosis["next_human"]))
    lines.append("禁止：" + "；".join(str(item) for item in (diagnosis.get("do_not") or DO_NOT)))
    return "\n".join(lines)[:1500]


def continuation_decision(
    *,
    granted: set[str] | list[str],
    rounds_done: int,
    max_rounds: int,
    killed: bool,
    next_bottleneck_id: str,
    lessons_written: int,
    live_changed: bool,
) -> tuple[bool, str]:
    """One extra research round inside the same grant. Never a second grant, never live."""
    if live_changed:
        return False, "live_moved"
    if "research" not in set(granted):
        return False, "research_not_granted"
    if killed or next_bottleneck_id == "kill":
        return False, "kill"
    if next_bottleneck_id == "human_gap":
        return False, "human_gap"
    if lessons_written < 1:
        return False, "no_lesson"
    if int(max_rounds) < 2 or int(rounds_done) >= int(max_rounds):
        return False, "max_rounds"
    if int(rounds_done) >= 2:
        return False, "one_continuation"
    return True, "read_lessons"


def advance_bottleneck(previous_id: str, nxt: dict[str, Any]) -> dict[str, Any]:
    """If the next diagnosis repeats the one we just acted on, hand the gap to a person."""
    bottleneck = dict(nxt.get("bottleneck") or {})
    if bottleneck.get("id") == previous_id:
        human = "；".join(str(item) for item in (nxt.get("next_human") or [])[:3])
        return {
            "id": "human_gap",
            "label": "等人补缺口",
            "why": "这一阶段能补的已经补过，下一阶段不会重复同一诊断。" + (human or ""),
            "action": human or "等人补舆情或接通 TWS。",
        }
    return bottleneck


def merge_gaps(*groups: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group or []:
            text = str(item or "").strip()
            if not text or text in seen:
                continue
            seen.add(text)
            out.append(text)
    return out


def paper_ids(rows: list[dict[str, Any]] | None) -> list[str]:
    ids: list[str] = []
    for row in rows or []:
        fid = str(row.get("factor_id") or "")
        if not fid or fid in {BASELINE_ID, "noise_control"}:
            continue
        if fid not in ids:
            ids.append(fid)
    return ids


def _focus_sleeves(
    sleeves: tuple[str, ...] | list[str],
    tapes: dict[str, str],
) -> tuple[list[str], list[dict[str, str]]]:
    ordered = [sid for sid in sleeves if sid in SLEEVE_BY_ID]
    real = [sid for sid in ordered if tapes.get(sid) in REAL_TAPES]
    skipped: list[dict[str, str]] = []
    if real:
        for sid in ordered:
            if sid in real:
                continue
            tape = tapes.get(sid) or "synthetic"
            skipped.append(
                {
                    "sleeve_id": sid,
                    "reason": f"{sid} 走 {tape}，本阶段跳过，不假装真盘，也不用上一屏报价当K线",
                }
            )
        return real, skipped
    return ordered, skipped


def _bn(id_: str, label: str, why: str, action: str | None = None) -> dict[str, str]:
    row = {"id": id_, "label": label, "why": why}
    if action:
        row["action"] = action
    else:
        row["action"] = why
    return row


def _pick_bottleneck(
    *,
    kill: bool,
    sleeves: list[str],
    tapes: dict[str, str],
    focus: list[str],
    tags: set[str],
    lessons: list[dict[str, Any]],
    pulse_memories: list[dict[str, Any]],
    custom_watches: list[dict[str, Any]],
    paper_factors: list[dict[str, Any]],
    mixes: list[dict[str, Any]],
    harness_notes: dict[str, str],
    rejected_factors: list[dict[str, Any]],
    sentiment_ready: bool = False,
) -> dict[str, str]:
    del tags
    did = extract_did(lessons)
    if kill:
        return _bn("kill", "停机", "停机已触发，本阶段不能成交，先复位再谈收益。")
    if not any(tapes.get(sid) in REAL_TAPES for sid in focus or sleeves) and "no_real_tape" not in did:
        return _bn(
            "no_real_tape",
            "没有真K线",
            "本阶段资产线都没有真K线。仍可跑研究，但优势不能当成实盘证据。",
        )
    if "glue_watch_to_research" not in did:
        return _bn(
            "glue_watch_to_research",
            "选股没接到研究",
            "关注列表没有驱动晋升：研究循环仍只吃资产线主标的。本阶段用扫描、回测宇宙和说明书把这个缺口钉住。",
        )
    if not sentiment_ready and "sentiment_feed" not in did:
        return _bn(
            "sentiment_feed",
            "舆情源",
            "公共恐惧贪婪、资金费率、多空比和公开标题还没拉进工作台。本阶段去接，不编造、不扩因子族。",
        )
    ids = paper_ids(paper_factors)
    if len(ids) >= 2 and not mixes and "mix_uncomposed" not in did:
        return _bn(
            "mix_uncomposed",
            "入选模拟盘的因子未组合",
            "同资产线已有两只入选模拟盘的因子，还没有组合行星。组合比再拧说明书旋钮更接近模拟收益。",
        )
    if not lessons and not pulse_memories and "memory_empty" not in did:
        return _bn(
            "memory_empty",
            "记忆是空的",
            "脉冲记忆和阶段教训都是空的，下一唤醒无法自我改进。",
        )
    scoped_custom = [row for row in custom_watches if str(row.get("sleeve_id") or "") in set(focus)]
    if not scoped_custom and "selection_defaults" not in did:
        return _bn(
            "selection_defaults",
            "选股还是默认种子",
            "关注列表还是默认种子。本阶段按盘面排序焦点，不编造新币。",
        )
    if not any(str(harness_notes.get(sid) or "").strip() for sid in focus) and "plan_missing" not in did:
        return _bn(
            "plan_missing",
            "说明书没有经营计划",
            "说明书 notes 是空的，研究循环读不到上一阶段的决定。",
        )
    if rejected_factors and "memory_failures" not in did:
        return _bn(
            "memory_failures",
            "拒绝没有进下一轮",
            "已有拒绝因子，要把失败写进记忆，避免下一轮重复同样假设。",
        )
    acted = parse_acted(lessons)
    wanted = set(focus) | set(sleeves)
    for sleeve_id, symbol in parse_focus(lessons):
        if sleeve_id not in wanted or not symbol_fits_sleeve(sleeve_id, symbol):
            continue
        sleeve = SLEEVE_BY_ID.get(sleeve_id)
        primary = sleeve.symbol if sleeve else ""
        if not symbol or symbol == primary or (sleeve_id, symbol) in acted:
            continue
        return _bn(
            "paper_focus",
            f"焦点 {symbol}",
            f"扫描或回测显示 {symbol} 优于主标的 {primary or '本线'}。"
            f"本阶段把 {symbol} 当选股焦点做组合回测，记下和主标的的差，不再重复「默认关注」诊断。",
            action=f"以 {symbol} 为焦点回测同资产线组合，对比 {primary or '主标的'}。",
        )
    if mixes and "mix_universe" not in did:
        return _bn(
            "mix_universe",
            "组合要对关注宇宙",
            "组合已在主标的上测过。本阶段用关注列表宇宙对照，看选股有没有超额。",
        )
    if any(tapes.get(sid) not in REAL_TAPES for sid in ("us_equity", "us_future") if sid in SLEEVE_BY_ID) and "us_tape" not in did:
        return _bn(
            "us_tape",
            "美股仍是合成",
            "加密真盘已经走过选股缺口。美股/期货仍是合成盘口，本阶段不把它们当实盘证据。",
        )
    human = "TWS 仍需人手接通。" if sentiment_ready else "公共舆情源、TWS 仍需人手。"
    return _bn("human_gap", "等人补缺口", human, action=human)
