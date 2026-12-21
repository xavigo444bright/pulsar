"""List search over research archives. Not a vector store.

Cards only: failure rows, walk-forward summaries, run counts, mining notes.
The walk-forward packet (equity, monthly path, fold curves) stays in the table.
"""

from __future__ import annotations

import json
from typing import Any

from pulsar.research.hybrid_memory import (
    HybridMemoryIndex,
    normalize_as_of_bound,
    normalize_doc_ts,
)
from pulsar.research.planet import parse_legs

REASON_ZH = {
    "did_not_beat_rsi14_baseline": "未击败 RSI(14)",
    "did_not_beat_incumbent": "未击败现任冠军",
    "holdout_did_not_beat_baseline": "时段留出未击败 RSI(14)",
    "holdout_did_not_beat_incumbent": "时段留出未击败现任冠军",
    "walk_forward_majority_failed": "切片诊断多数未过",
    "turnover_too_high": "换手过高",
    "drawdown_too_high": "回撤过大",
    "insufficient_bars": "K线不足",
    "no_legs": "没有因子腿",
    "baseline_reference": "这是 RSI(14) 种子冠军",
    "champion_reference": "这是现任冠军",
    "too_complex": "结构过复杂",
    "not_rsi_family": "不在赛季目录",
    "not_catalog_horse": "不在赛季目录",
    "rejected_by_decisionport_not_catalog": "决策口判定不在目录",
    "rejected_family_or_noise": "噪声或目录外",
    "kin_of_failed_horse": "和已经失败的太像，不再试",
}

WALK_FIELDS = (
    "symbol",
    "timeframe",
    "tape",
    "sharpe",
    "baseline_sharpe",
    "excess_sharpe",
    "total_return",
    "total_return_gross",
    "cost_drag",
    "max_drawdown",
    "window_id",
    "window_label",
    "holdout_label",
    "holdout_window",
    "wf_label",
    "fold_wins",
    "folds",
    "bar_count",
    "stop_loss_pct",
    "take_profit_pct",
    "style",
)

PACKET_KEYS = {
    "packet",
    "equity",
    "equity_curve",
    "sparkline",
    "monthly_returns",
    "monthly_net",
    "fold_rows",
    "fold_sharpes",
    "closes",
    "bars",
}


def reason_needles(text: str | None) -> list[str]:
    raw = " ".join(str(text or "").split())
    if not raw:
        return []
    exact = [(code, label) for code, label in REASON_ZH.items() if raw in {code, label}]
    found = {raw}
    pairs = exact or [
        (code, label)
        for code, label in REASON_ZH.items()
        if raw in label or raw in code
    ]
    for code, label in pairs:
        found.add(code)
        found.add(label)
    return [item for item in found if item]


def reason_from_text(text: str | None) -> str | None:
    blob = str(text or "")
    labels = sorted(REASON_ZH.items(), key=lambda item: len(item[1]), reverse=True)
    for code, label in labels:
        if label in blob:
            return label
    for code in REASON_ZH:
        if code in blob:
            return code
    return None


def reason_label(reason: str | None) -> str:
    parts = [part.strip() for part in str(reason or "").split(",") if part.strip()]
    if not parts:
        return ""
    return "；".join(REASON_ZH.get(part, part) for part in parts)


def memories_for_research(
    db: Any,
    sleeve_id: str,
    topk: int,
    factor_ids: list[str] | None,
) -> list[dict[str, Any]]:
    """Latest failure per requested factor first, then recent sleeve rows to fill top-k."""
    limit = max(0, int(topk))
    if limit == 0:
        return []
    wanted = list(dict.fromkeys(factor_ids or []))
    picked: list[dict[str, Any]] = []
    seen: set[int] = set()
    if wanted:
        rows = db.search_failure_memories(
            sleeve_id=sleeve_id,
            factor_ids=wanted,
            limit=max(200, limit),
        )
        first: dict[str, dict[str, Any]] = {}
        for row in rows:
            fid = str(row.get("factor_id") or "")
            if fid and fid not in first:
                first[fid] = row
        for fid in wanted:
            row = first.get(fid)
            if row is None:
                continue
            item = dict(row)
            item["retrieved"] = True
            picked.append(item)
            if item.get("id") is not None:
                seen.add(int(item["id"]))
            if len(picked) >= limit:
                return picked[:limit]
    for row in db.recent_memories(sleeve_id, limit):
        mid = row.get("id")
        if mid is not None and int(mid) in seen:
            continue
        item = dict(row)
        item["retrieved"] = False
        picked.append(item)
        if mid is not None:
            seen.add(int(mid))
        if len(picked) >= limit:
            break
    return picked


def walk_card(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    metrics = _obj(row.get("metrics"))
    reasons = row.get("reasons")
    if reasons is None:
        reasons = metrics.get("reasons") or []
    reason_list = _str_list(reasons)
    card: dict[str, Any] = {
        "id": row.get("id"),
        "asteroid_id": row.get("asteroid_id") or metrics.get("asteroid_id"),
        "sleeve_id": row.get("sleeve_id") or metrics.get("sleeve_id"),
        "factor_ids": _str_list(row.get("factor_ids") if row.get("factor_ids") is not None else metrics.get("factor_ids")),
        "passed": bool(row.get("passed")) if "passed" in row else bool(metrics.get("passed")),
        "reasons": reason_list[:6],
        "reasons_zh": [REASON_ZH.get(item, item) for item in reason_list[:6]],
        "created": row.get("created"),
    }
    for key in WALK_FIELDS:
        if key in metrics and card.get(key) is None:
            card[key] = metrics.get(key)
    return {key: value for key, value in card.items() if value is not None}


def failure_card(row: dict[str, Any]) -> dict[str, Any]:
    reason = str(row.get("reason") or "")
    why = str(row.get("why") or "") or reason_label(reason)
    conditions = row.get("conditions")
    if isinstance(conditions, str) and conditions:
        try:
            conditions = json.loads(conditions)
        except json.JSONDecodeError:
            conditions = {}
    if not isinstance(conditions, dict):
        conditions = {}
    return {
        "id": row.get("id"),
        "factor_id": row.get("factor_id"),
        "sleeve_id": row.get("sleeve_id"),
        "title": row.get("title"),
        "reason": reason,
        "kind": row.get("kind"),
        "family": row.get("family"),
        "params": row.get("params"),
        "why": why,
        "market_state": row.get("market_state") or conditions.get("market_state") or "unknown",
        "applicability": conditions,
        "reasons_zh": [part for part in (why or reason_label(reason)).split("。") if part],
        "created": row.get("created"),
    }


def run_card(row: dict[str, Any]) -> dict[str, Any]:
    summary = _obj(row.get("summary"))
    rejected = [item for item in (summary.get("rejected") or []) if isinstance(item, dict)]
    paper = summary.get("paper") or []
    return {
        "id": row.get("id"),
        "created": row.get("created"),
        "asteroid_id": summary.get("asteroid_id"),
        "paper": len(paper) if isinstance(paper, list) else 0,
        "rejected": len(rejected),
        "rejected_factors": [str(item.get("factor_id")) for item in rejected[:8] if item.get("factor_id")],
        "tape": summary.get("tape") or {},
    }


def mining_card(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    evidence = _obj(row.get("evidence"))
    mining = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else {}
    chain = []
    for item in (mining.get("chain") or [])[:6]:
        if not isinstance(item, dict):
            continue
        chain.append({key: value for key, value in item.items() if key not in PACKET_KEYS})
    hypothesis = str(row.get("hypothesis") or "").strip()
    narrative = str(mining.get("narrative") or "").strip()
    if not hypothesis and not narrative and not mining:
        return None
    return {
        "asteroid_id": row.get("id"),
        "sleeve_id": row.get("sleeve_id"),
        "factor_id": row.get("factor_id"),
        "hypothesis": hypothesis[:240],
        "hypothesis_locked": bool(row.get("hypothesis_locked")),
        "next_action": mining.get("next_action"),
        "narrative": narrative[:400],
        "chain": chain,
    }


def query_archive(
    db: Any,
    *,
    asteroid_id: str | None = None,
    factor_id: str | None = None,
    sleeve_id: str | None = None,
    reason: str | None = None,
    backtest_id: str | None = None,
    q: str | None = None,
    limit: int = 8,
    as_of: str | None = None,
    symbol: str | None = None,
    current_regime: str | None = None,
    current_champion_id: str | None = None,
    include_expired: bool = False,
    memory_index: Any = None,
) -> dict[str, Any]:
    cap = max(1, min(int(limit or 8), 20))
    asteroid_id = (asteroid_id or "").strip() or None
    factor_id = (factor_id or "").strip() or None
    sleeve_id = (sleeve_id or "").strip() or None
    backtest_id = (backtest_id or "").strip() or None
    sym = str(symbol or "").strip().upper() or None
    cutoff = normalize_as_of_bound(as_of)
    query = " ".join(str(q or "").split())
    needles = reason_needles(reason)
    if query:
        needles = list(dict.fromkeys([*needles, query]))
    if not any((asteroid_id, factor_id, sleeve_id, needles, backtest_id, query, sym)):
        return _empty("empty_query")

    if backtest_id and db.get_asteroid_backtest(backtest_id) is None:
        return _empty("unknown_backtest")

    factor_ids = [factor_id] if factor_id else []
    pinned = None
    if asteroid_id:
        pinned = db.get_asteroid(asteroid_id)
        if pinned is None:
            return _empty("unknown_asteroid")
        sleeve_id = sleeve_id or str(pinned.get("sleeve_id") or "") or None
        if not factor_ids:
            factor_ids = parse_legs(pinned)

    failures = (
        _failures(db, sleeve_id, factor_ids, needles, cap, cutoff=cutoff)
        if (asteroid_id or factor_id or sleeve_id or needles)
        else []
    )
    walks = (
        _walks(db, asteroid_id, sleeve_id, backtest_id, needles, cap, cutoff=cutoff)
        if (asteroid_id or sleeve_id or backtest_id or needles)
        else []
    )
    runs = (
        _runs(db, asteroid_id, factor_id, sleeve_id, needles, cap, cutoff=cutoff)
        if (asteroid_id or factor_id or sleeve_id or needles)
        else []
    )
    notes = (
        _notes(db, pinned, asteroid_id, factor_id, sleeve_id, needles, cap, cutoff=cutoff)
        if (pinned or factor_id or sleeve_id or needles)
        else []
    )
    coaching = _coaching(db, query or (reason or ""), cap, cutoff=cutoff) if query or reason else []
    sessions = _sessions(db, query, cap, cutoff=cutoff) if query else []
    hybrid = _hybrid_cards(
        db,
        memory_index=memory_index,
        query=query or (reason or ""),
        sleeve_id=sleeve_id,
        symbol=sym,
        as_of=as_of,
        limit=cap,
        include_expired=include_expired,
        current_regime=current_regime,
        current_champion_id=current_champion_id,
    )
    return {
        "ok": True,
        "query": {
            "asteroid_id": asteroid_id,
            "factor_id": factor_id,
            "sleeve_id": sleeve_id,
            "symbol": sym,
            "as_of": str(as_of).strip() if as_of not in (None, "") else None,
            "reason": (reason or "").strip() or None,
            "backtest_id": backtest_id,
            "q": query or None,
        },
        "failures": failures,
        "walks": walks,
        "runs": runs,
        "notes": notes,
        "coaching": coaching,
        "sessions": sessions,
        "hybrid": hybrid,
        "experiments": [],
        "reports": [],
    }


def _hybrid_cards(
    db: Any,
    *,
    memory_index: Any,
    query: str,
    sleeve_id: str | None,
    symbol: str | None,
    as_of: str | None,
    limit: int,
    include_expired: bool,
    current_regime: str | None,
    current_champion_id: str | None,
) -> list[dict[str, Any]]:
    idx = memory_index
    if idx is None and db is not None and hasattr(db, "fetchall"):
        try:
            idx = HybridMemoryIndex(db)
        except Exception:  # noqa: BLE001
            idx = None
    if idx is None:
        return []
    try:
        idx.sync_from_db()
        return idx.search(
            query=query,
            sleeve_id=sleeve_id,
            symbol=symbol,
            as_of=as_of,
            limit=limit,
            include_expired=include_expired,
            current_regime=current_regime,
            current_champion_id=current_champion_id,
        )
    except Exception:  # noqa: BLE001
        return []


def _within_cutoff(ts_val: Any, cutoff: str | None) -> bool:
    if not cutoff or ts_val in (None, ""):
        return True
    return normalize_doc_ts(ts_val) <= cutoff


def _failures(
    db: Any,
    sleeve_id: str | None,
    factor_ids: list[str],
    needles: list[str],
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    window = 400 if needles and not factor_ids else max(cap, 80)
    rows = db.search_failure_memories(
        sleeve_id=sleeve_id,
        factor_ids=factor_ids or None,
        limit=window,
    )
    if cutoff:
        kept_rows: list[dict[str, Any]] = []
        for row in rows:
            cond = _obj(row.get("conditions"))
            pub_ts = cond.get("observed_at") or row.get("created")
            win_end = cond.get("window_end")
            if not _within_cutoff(pub_ts, cutoff):
                continue
            if win_end and not _within_cutoff(win_end, cutoff):
                continue
            kept_rows.append(row)
        rows = kept_rows
    if needles:
        rows = [row for row in rows if _blob_hit(_failure_blob(row), needles)]
    return [failure_card(row) for row in rows[:cap]]


def _walks(
    db: Any,
    asteroid_id: str | None,
    sleeve_id: str | None,
    backtest_id: str | None,
    needles: list[str],
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    if backtest_id:
        row = db.get_asteroid_backtest(backtest_id)
        cards = [walk_card(row)] if row else []
    else:
        rows = db.list_asteroid_backtests(asteroid_id=asteroid_id, sleeve_id=sleeve_id, limit=80)
        cards = [walk_card(row) for row in rows]
    if cutoff:
        cards = [
            card
            for card in cards
            if _within_cutoff(card.get("created"), cutoff)
            and _within_cutoff(card.get("last_ts"), cutoff)
        ]
    if needles:
        cards = [card for card in cards if _blob_hit(_walk_blob(card), needles)]
    if asteroid_id:
        cards = [card for card in cards if card.get("asteroid_id") in {None, asteroid_id}]
    return cards[:cap]


def _runs(
    db: Any,
    asteroid_id: str | None,
    factor_id: str | None,
    sleeve_id: str | None,
    needles: list[str],
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    cards = []
    for row in db.list_research_runs(40):
        card = run_card(row)
        if cutoff and not _within_cutoff(card.get("created"), cutoff):
            continue
        summary = _obj(row.get("summary"))
        blob = json.dumps(summary, ensure_ascii=False, default=str)
        if asteroid_id and asteroid_id not in blob and card.get("asteroid_id") != asteroid_id:
            continue
        if factor_id and factor_id not in blob:
            continue
        if sleeve_id and sleeve_id not in blob and not asteroid_id and not factor_id:
            continue
        if needles and not _blob_hit(blob, needles):
            continue
        if not asteroid_id and not factor_id and not sleeve_id and not needles:
            continue
        cards.append(card)
    return cards[:cap]


def _row_within_cutoff(row: dict[str, Any], cutoff: str | None) -> bool:
    """严格防前视：若存在 cutoff，要求 created 与 updated（或 mining 节点时间）均不晚于 cutoff。"""
    if not cutoff:
        return True
    updated = row.get("updated")
    created = row.get("created")
    eff_ts = updated or created
    if eff_ts and not _within_cutoff(eff_ts, cutoff):
        return False
    if created and not _within_cutoff(created, cutoff):
        return False
    return True


def _note_within_cutoff(row: dict[str, Any], cutoff: str | None) -> bool:
    if not cutoff:
        return True
    if not _row_within_cutoff(row, cutoff):
        return False
    evidence = _obj(row.get("evidence"))
    mining = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else {}
    for key in ("updated", "created", "as_of", "last_ts"):
        if mining.get(key) and not _within_cutoff(mining.get(key), cutoff):
            return False
    return True


def _notes(
    db: Any,
    pinned: dict[str, Any] | None,
    asteroid_id: str | None,
    factor_id: str | None,
    sleeve_id: str | None,
    needles: list[str],
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    if pinned is not None:
        if not _note_within_cutoff(pinned, cutoff):
            return []
        card = mining_card(pinned)
        return [card] if card else []
    found: list[dict[str, Any]] = []
    if not needles and not factor_id and not sleeve_id:
        return found
    for row in db.list_asteroids():
        if not _note_within_cutoff(row, cutoff):
            continue
        if factor_id and str(row.get("factor_id") or "") != factor_id:
            continue
        if sleeve_id and str(row.get("sleeve_id") or "") != sleeve_id:
            continue
        blob = f"{row.get('hypothesis') or ''}\n{row.get('evidence') or ''}"
        if needles and not _blob_hit(blob, needles):
            continue
        if not needles and not factor_id:
            continue
        card = mining_card(row)
        if card:
            found.append(card)
        if len(found) >= cap:
            break
    return found


def _failure_blob(row: dict[str, Any]) -> str:
    reason = str(row.get("reason") or "")
    return " ".join(
        (
            reason,
            reason_label(reason),
            str(row.get("title") or ""),
            str(row.get("kind") or ""),
            str(row.get("params") or ""),
            str(row.get("why") or ""),
        )
    )


def _walk_blob(card: dict[str, Any]) -> str:
    parts = [str(card.get("id") or "")]
    parts.extend(str(item) for item in card.get("reasons") or [])
    parts.extend(str(item) for item in card.get("reasons_zh") or [])
    return " ".join(parts)


def _blob_hit(blob: str, needles: list[str]) -> bool:
    return any(needle and needle in blob for needle in needles)


def _empty(reason: str) -> dict[str, Any]:
    return {
        "ok": False,
        "reason": reason,
        "query": {},
        "failures": [],
        "walks": [],
        "runs": [],
        "notes": [],
        "coaching": [],
        "sessions": [],
        "hybrid": [],
        "experiments": [],
        "reports": [],
    }


def _coaching(
    db: Any,
    needle: str,
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    text = str(needle or "").strip()
    if not text or not hasattr(db, "search_coaching"):
        return []
    from pulsar.agents.coaching import public_row as coaching_public

    fetch_n = max(cap * 6, 80) if cutoff else cap
    rows = db.search_coaching(text, fetch_n)
    if cutoff:
        rows = [row for row in rows if _row_within_cutoff(row, cutoff)]
    return [coaching_public(row) for row in rows[:cap]]


def _sessions(
    db: Any,
    needle: str,
    cap: int,
    *,
    cutoff: str | None = None,
) -> list[dict[str, Any]]:
    text = str(needle or "").strip()
    if not text or not hasattr(db, "search_chat_sessions"):
        return []
    fetch_n = max(cap * 6, 80) if cutoff else cap
    rows = db.search_chat_sessions(text, fetch_n)
    if cutoff:
        rows = [row for row in rows if _row_within_cutoff(row, cutoff)]
    return [
        {
            "id": row.get("id"),
            "title": row.get("title"),
            "summary": str(row.get("summary") or "")[:240],
            "updated": row.get("updated"),
        }
        for row in rows[:cap]
    ]


def _obj(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _str_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw if item not in (None, "")]
    if isinstance(raw, str) and raw:
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return [part.strip() for part in raw.split(",") if part.strip()]
        if isinstance(loaded, list):
            return [str(item) for item in loaded if item not in (None, "")]
    return []
