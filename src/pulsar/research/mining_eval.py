"""Wire the US equity mining universe into research name-fetch.

Factor estimation reads mining_universe_as_of at the window's exact day.
Selection, promotion, and the 12-name display walk stay on the watchlist.
Local daily tapes only. No live whole-market pull. RSI here means
Recursive Self-Improvement. The seed momentum indicator is RS Index(14).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pulsar.backtest.planet import evaluate_planet
from pulsar.markets.qualify import read_research_archive
from pulsar.markets.tapes import TapeStore, is_research_tape
from pulsar.research.history_gate import (
    CHANNEL_EXCLUDE,
    CHANNEL_FIVE_YEAR,
    CHANNEL_OBSERVE,
    CHANNEL_SHORT_PAPER,
    US_EQUITY_YEARS,
    bar_day,
    classify_history,
    spans_natural_years,
)
from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.research.universe.membership import membership_stats
from pulsar.research.universe.store import (
    known_members,
    load_gaps,
    mining_universe_as_of,
    parse_as_of,
    resolve_data_dir,
    selection_symbols,
)
from pulsar.research.universe.tws_status import tws_contract_refused, tws_qualify_blocked
from pulsar.research.universe.us_equity_seed import seed_members
from pulsar.sleeves import WATCHLISTS

EQUITY_VENUE = "ibkr_equity"
EQUITY_TIMEFRAME = "1d"

# Coverage ended after 2021-11-01 in the homemade membership table.
# last_bar_date is the tape end, not an official delist stamp.
RECENT_COVERAGE_END_EXAMPLES = (
    ("XLNX", "2022-02-11"),
    ("TWTR", "2022-10-27"),
    ("SIVB", "2023-03-09"),
    ("FRC", "2023-04-28"),
    ("ATVI", "2023-10-20"),
    ("RAD", "2023-11-06"),
)

CHANNEL_ZH = {
    CHANNEL_FIVE_YEAR: "五年",
    CHANNEL_SHORT_PAPER: "隔离纸面",
    CHANNEL_OBSERVE: "观察",
    CHANNEL_EXCLUDE: "排除",
    "no_local_tape": "本机无日线",
    "tws_gap": "退市缺口",
    "tws_qualify_abandoned": "TWS 资格已废弃",
    "tws_history_unavailable": "TWS 历史不可用",
    "tws_wrong_contract": "TWS 合同不对",
}

# Page buttons only. research_mining_names stays the full as_of roster.
MINING_DISPLAY_LIMIT = 200
TWS_SKIP_REASONS = frozenset(
    {
        "tws_qualify_abandoned",
        "tws_history_unavailable",
        "tws_wrong_contract",
    }
)


def window_as_of(bars: list[Any] | None, end: date | datetime | str | None = None) -> date:
    """Exact calendar day of the research or backtest window. No fuzzy search."""

    if end is not None:
        return parse_as_of(end)
    if bars:
        day = bar_day(bars[-1])
        if day is not None:
            return day
    return parse_as_of(None)


def bars_as_of(bars: list[Any] | None, as_of: date) -> list[Any]:
    """Keep bars on or before the window day. Do not peek past as_of."""

    out: list[Any] = []
    for bar in bars or []:
        day = bar_day(bar)
        if day is not None and day <= as_of:
            out.append(bar)
    return out


def research_mining_names(
    sleeve_id: str,
    as_of: date | datetime | str | None = None,
    *,
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """US equity research name-fetch. Not SCREEN, not today's survivors, not the watchlist."""

    if sleeve_id != "us_equity":
        return []
    packed = mining_universe_as_of(sleeve_id, as_of, data_dir=data_dir)
    return [dict(row) for row in (packed.get("members") or [])]


def stamp_mining_fetch(
    metrics: dict[str, Any],
    *,
    sleeve_id: str,
    as_of: date | datetime | str | None,
    data_dir: Path | None = None,
    estimate: dict[str, Any] | None = None,
    members: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Record the mining roster used for this window. Does not promote anyone."""

    day = parse_as_of(as_of)
    selection = list(selection_symbols(sleeve_id))
    metrics["selection_universe"] = selection
    metrics["selection_universe_n"] = len(selection)
    if sleeve_id != "us_equity":
        packed = mining_universe_as_of(sleeve_id, day, data_dir=data_dir)
        metrics["mining_universe_as_of"] = packed.get("as_of")
        metrics["mining_universe_n"] = packed.get("n")
        metrics["mining_source"] = "not_us_equity_mining"
        _stamp_estimate(metrics, estimate)
        return metrics
    rows = members if members is not None else research_mining_names(sleeve_id, day, data_dir=data_dir)
    metrics["mining_universe_as_of"] = day.isoformat()
    metrics["mining_universe_n"] = len(rows)
    metrics["mining_source"] = "mining_universe_as_of"
    metrics["mining_capped"] = False
    _stamp_estimate(metrics, estimate)
    return metrics


def _stamp_estimate(metrics: dict[str, Any], estimate: dict[str, Any] | None) -> None:
    if estimate is None:
        return
    metrics["mining_estimate"] = compact_mining_estimate(estimate)
    detail = mining_estimate_detail(estimate)
    if detail:
        metrics["mining_estimate_detail"] = detail


def load_local_equity_daily(
    data_dir: Path | None,
    symbol: str,
    *,
    cache: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, Any] | None:
    name = str(symbol or "").strip().upper()
    if data_dir is None or not name:
        return None
    if cache is not None and name in cache:
        return cache[name]
    archive = read_research_archive(data_dir, EQUITY_VENUE, name, EQUITY_TIMEFRAME)
    packed = None
    if archive["state"] == "unqualified":
        packed = {
            "bars": [],
            "tape": archive.get("tape"),
            "as_of": archive.get("as_of"),
            "n": archive.get("n"),
            "qualified": False,
            "reasons": list(archive.get("reasons") or []),
        }
    elif archive["state"] == "ok" and is_research_tape(archive.get("tape")):
        packed = {
            "bars": list(archive["bars"]),
            "tape": archive.get("tape"),
            "as_of": archive.get("as_of"),
            "n": archive.get("n"),
        }
    if cache is not None:
        cache[name] = packed
    return packed


def member_symbol_lookups(member: dict[str, Any]) -> tuple[str, list[str]]:
    symbol = str(member.get("symbol") or "").strip().upper()
    lookup: list[str] = []
    for item in member.get("aliases") or ():
        name = str(item or "").strip().upper()
        if name and name not in lookup:
            lookup.append(name)
    extra = str(member.get("ibkr_symbol") or "").strip().upper()
    if extra and extra not in lookup:
        lookup.append(extra)
    if symbol and symbol not in lookup:
        lookup.insert(0, symbol)
    return symbol, lookup


def resolve_member_daily(
    member: dict[str, Any],
    data_dir: Path | None,
    cache: dict[str, dict[str, Any] | None] | None = None,
) -> tuple[str, dict[str, Any] | None]:
    symbol, lookup = member_symbol_lookups(member)
    packed = None
    for name in lookup:
        packed = load_local_equity_daily(data_dir, name, cache=cache)
        if packed is not None:
            break
    return symbol, packed


def local_tape_digest(data_dir: Path | None, symbol: str) -> dict[str, Any] | None:
    """Fingerprint one on-disk daily file. Does not load bars into the estimate."""

    name = str(symbol or "").strip().upper()
    if data_dir is None or not name:
        return None
    store = TapeStore(data_dir, EQUITY_VENUE)
    if store.root is None:
        return None
    path = store.root / f"{name}_{EQUITY_TIMEFRAME}.json"
    if not path.is_file():
        return None
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest()[:24], "n_bytes": len(raw)}


def collect_mining_tape_digests(
    data_dir: Path | None,
    as_of: date | datetime | str | None,
    *,
    cache: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Fingerprints of local daily tapes actually loaded for this as_of roster."""

    members = research_mining_names("us_equity", as_of, data_dir=data_dir)
    cache = cache if cache is not None else {}
    out: dict[str, dict[str, Any]] = {}
    for member in members:
        symbol, packed = resolve_member_daily(member, data_dir, cache)
        if not symbol or packed is None or packed.get("qualified") is False:
            continue
        digest = local_tape_digest(data_dir, symbol)
        if digest is None:
            for name in member_symbol_lookups(member)[1]:
                digest = local_tape_digest(data_dir, name)
                if digest is not None:
                    break
        if digest is not None:
            out[symbol] = digest
    return out


def _skip_reason(member: dict[str, Any], packed: dict[str, Any] | None) -> str | None:
    """Skip abandoned / wrong-contract names even if a local tape file exists."""

    blocked = tws_qualify_blocked(member.get("instrument_id"), member.get("symbol"))
    if blocked:
        return blocked["reason"]
    status = str(member.get("tws_history") or "")
    if status in TWS_SKIP_REASONS:
        return status
    refused = tws_contract_refused(
        packed.get("symbol") if packed else member.get("symbol"),
        (packed or {}).get("exchange") or (packed or {}).get("primary_exchange"),
        (packed or {}).get("con_id"),
    )
    if refused:
        return refused
    if packed is not None and packed.get("qualified") is False:
        notes = [
            str(item.get("note") or item.get("code") or "")
            for item in (packed.get("reasons") or [])
            if isinstance(item, dict) and (item.get("note") or item.get("code"))
        ]
        return "；".join(notes) if notes else "研究档案不合格"
    if packed is None:
        if status == "gap":
            return "tws_gap"
        return "local_tape_missing"
    return None


def estimate_factor_on_mining(
    factor_ids: list[str],
    *,
    sleeve_id: str,
    as_of: date | datetime | str | None,
    data_dir: Path | None,
    fee_bps: float,
    style: str = "conservative",
    evaluate: bool = True,
    tape_cache: dict[str, dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Estimate one factor on the as-of mining roster using local daily tapes.

    One name failing is skipped with a reason. The known member stays.
    The whole estimate is not thrown away. Never live-pulls the tape.
    Reuse tape_cache across factors in one research cycle.
    """

    day = parse_as_of(as_of)
    selection = list(selection_symbols(sleeve_id))
    ids = [str(item) for item in (factor_ids or []) if item]
    if sleeve_id != "us_equity":
        return {
            "kind": "factor_mining_estimate",
            "sleeve_id": sleeve_id,
            "factor_ids": ids,
            "as_of": day.isoformat(),
            "n": 0,
            "capped": False,
            "source": "not_us_equity_mining",
            "live_pull": False,
            "fetched": [],
            "fetched_n": 0,
            "estimated": [],
            "estimated_n": 0,
            "skipped": [],
            "skipped_n": 0,
            "skipped_by_reason": {},
            "channels": {},
            "by_channel": {},
            "selection": selection,
            "selection_n": len(selection),
        }
    members = research_mining_names(sleeve_id, day, data_dir=data_dir)
    fetched: list[str] = []
    estimated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    channels: Counter[str] = Counter()
    pull_limit = research_bar_limit("us_equity")
    cache = tape_cache if tape_cache is not None else {}
    roster_n = 0
    for member in members:
        symbol, packed = resolve_member_daily(member, data_dir, cache)
        if not symbol:
            continue
        roster_n += 1
        if packed is not None and packed.get("qualified") is not False:
            fetched.append(symbol)
        reason = _skip_reason(member, packed)
        if reason is not None:
            skipped.append({"symbol": symbol, "reason": reason, "kept_in_archive": True})
            if reason in TWS_SKIP_REASONS or reason == "tws_gap":
                channel = reason
            elif reason == "local_tape_missing":
                channel = "no_local_tape"
            else:
                channel = reason
            channels[channel] += 1
            continue
        bars = bars_as_of(list((packed or {}).get("bars") or []), day)
        tape = str((packed or {}).get("tape") or "ibkr_stored")
        listed = member.get("listed_from")
        listed_day = None
        if listed not in (None, ""):
            listed_day = parse_as_of(listed)
        coverage = None
        if listed_day is not None and not spans_natural_years(listed_day, day, US_EQUITY_YEARS):
            # 上市本身还不满 5 年：本机日线是它自己的短历史，不是长历史被截短。
            coverage = True
        verdict = classify_history(
            "us_equity",
            symbol,
            bars,
            tape=tape,
            pull_limit=pull_limit,
            listed_from=listed,
            coverage_complete=coverage,
            as_of=day,
        )
        channels[verdict.channel] += 1
        if not verdict.admit_eval:
            skipped.append(
                {
                    "symbol": symbol,
                    "reason": verdict.reason,
                    "history_channel": verdict.channel,
                    "kept_in_archive": True,
                }
            )
            continue
        if not evaluate:
            estimated.append(
                {
                    "symbol": symbol,
                    "history_channel": verdict.channel,
                    "five_year_backtest": bool(verdict.five_year_backtest),
                    "bar_count": len(bars),
                    "evaluated": False,
                }
            )
            continue
        try:
            report = evaluate_planet(
                ids,
                bars,
                fee_bps,
                style,
                symbol=symbol,
                sleeve_id="us_equity",
                timeframe=EQUITY_TIMEFRAME,
                tape=tape,
                primary=False,
                include_legs=False,
            )
        except Exception as exc:  # noqa: BLE001
            skipped.append(
                {
                    "symbol": symbol,
                    "reason": "evaluate_failed",
                    "detail": str(exc)[:160],
                    "kept_in_archive": True,
                }
            )
            continue
        if "insufficient_bars" in (report.reasons or []):
            skipped.append(
                {
                    "symbol": symbol,
                    "reason": "insufficient_bars",
                    "history_channel": verdict.channel,
                    "kept_in_archive": True,
                }
            )
            continue
        metrics = report.metrics or {}
        estimated.append(
            {
                "symbol": symbol,
                "history_channel": verdict.channel,
                "five_year_backtest": bool(verdict.five_year_backtest),
                "sharpe": metrics.get("sharpe"),
                "total_return": metrics.get("total_return"),
                "max_drawdown": metrics.get("max_drawdown"),
                "win_rate": metrics.get("win_rate"),
                "bar_count": metrics.get("bar_count") or len(bars),
                "passed": report.passed,
                "evaluated": True,
            }
        )
    skipped_by_reason: Counter[str] = Counter()
    for row in skipped:
        skipped_by_reason[str(row.get("reason") or "skipped")] += 1
    payload = {
        "kind": "factor_mining_estimate",
        "sleeve_id": sleeve_id,
        "factor_ids": ids,
        "as_of": day.isoformat(),
        "n": roster_n,
        "capped": False,
        "source": "mining_universe_as_of",
        "live_pull": False,
        "fetched": fetched,
        "fetched_n": len(fetched),
        "estimated": estimated,
        "estimated_n": len(estimated),
        "skipped": skipped,
        "skipped_n": len(skipped),
        "skipped_by_reason": dict(skipped_by_reason),
        "channels": dict(channels),
        "by_channel": _channel_stats(estimated),
        "selection": selection,
        "selection_n": len(selection),
    }
    payload["summary"] = mining_estimate_summary(payload)
    return payload


def _mean(values: list[float]) -> float | None:
    return (sum(values) / len(values)) if values else None


def _channel_stats(estimated: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for row in estimated:
        channel = str(row.get("history_channel") or "unknown")
        bucket = buckets.setdefault(
            channel,
            {"estimated_n": 0, "sharpes": [], "returns": [], "drawdowns": []},
        )
        bucket["estimated_n"] += 1
        if isinstance(row.get("sharpe"), (int, float)):
            bucket["sharpes"].append(float(row["sharpe"]))
        if isinstance(row.get("total_return"), (int, float)):
            bucket["returns"].append(float(row["total_return"]))
        if isinstance(row.get("max_drawdown"), (int, float)):
            bucket["drawdowns"].append(float(row["max_drawdown"]))
    out: dict[str, dict[str, Any]] = {}
    for channel, bucket in buckets.items():
        five_year = channel == CHANNEL_FIVE_YEAR
        out[channel] = {
            "estimated_n": int(bucket["estimated_n"]),
            "five_year_backtest": five_year,
            "mean_sharpe": _mean(bucket["sharpes"]),
            "mean_total_return": _mean(bucket["returns"]),
            "mean_drawdown": _mean(bucket["drawdowns"]),
            "mean_win_rate": None,
            "zh": CHANNEL_ZH.get(channel, channel),
        }
    return out


def mining_estimate_summary(estimate: dict[str, Any] | None) -> dict[str, Any] | None:
    """Human/read-only digest. No thousands of names."""

    if not estimate:
        return None
    estimated = list(estimate.get("estimated") or [])
    by_channel = dict(estimate.get("by_channel") or _channel_stats(estimated))
    source = str(estimate.get("source") or "mining_universe_as_of")
    fetched_n = estimate.get("fetched_n")
    if fetched_n is None:
        fetched_n = len(estimate.get("fetched") or [])
    return {
        "kind": "mining_estimate_summary",
        "source": source,
        "live_pull": False,
        "as_of": estimate.get("as_of"),
        "n": int(estimate.get("n") or 0),
        "fetched_n": int(fetched_n or 0),
        "estimated_n": int(estimate.get("estimated_n") or 0),
        "skipped_n": int(estimate.get("skipped_n") or 0),
        "skipped_by_reason": dict(estimate.get("skipped_by_reason") or {}),
        "channels": dict(estimate.get("channels") or {}),
        "by_channel": by_channel,
        "selection_n": int(estimate.get("selection_n") or 0),
        "factor_ids": list(estimate.get("factor_ids") or []),
        "universe_kind": "factor_mining" if source == "mining_universe_as_of" else source,
        "note": "挖因子宽样本估计，不是关注名单。短样本不得标成五年回测。",
    }


def mining_estimate_detail(estimate: dict[str, Any] | None) -> dict[str, Any] | None:
    """Full estimated/skipped rows for later retrieval. Not the human summary."""

    if not estimate:
        return None
    return {
        "kind": "mining_estimate_detail",
        "source": estimate.get("source") or "mining_universe_as_of",
        "as_of": estimate.get("as_of"),
        "sleeve_id": estimate.get("sleeve_id"),
        "factor_ids": list(estimate.get("factor_ids") or []),
        "fetched": list(estimate.get("fetched") or []),
        "estimated": list(estimate.get("estimated") or []),
        "skipped": list(estimate.get("skipped") or []),
        "note": "完整估计明细，给人看的摘要和 compact 报告不带这些名单。",
    }


def compact_mining_estimate(estimate: dict[str, Any]) -> dict[str, Any]:
    """Digest only. Full estimated/skipped rows live in the sidecar detail."""

    skipped_by_reason = dict(estimate.get("skipped_by_reason") or {})
    estimated = list(estimate.get("estimated") or [])
    by_channel = dict(estimate.get("by_channel") or _channel_stats(estimated))
    fetched_n = estimate.get("fetched_n")
    if fetched_n is None:
        fetched_n = len(estimate.get("fetched") or [])
    compact = {
        "kind": estimate.get("kind") or "factor_mining_estimate",
        "sleeve_id": estimate.get("sleeve_id"),
        "factor_ids": list(estimate.get("factor_ids") or []),
        "as_of": estimate.get("as_of"),
        "n": int(estimate.get("n") or 0),
        "capped": False,
        "source": estimate.get("source") or "mining_universe_as_of",
        "live_pull": False,
        "fetched_n": int(fetched_n or 0),
        "estimated_n": int(estimate.get("estimated_n") or 0),
        "skipped_n": int(estimate.get("skipped_n") or 0),
        "skipped_by_reason": skipped_by_reason,
        "channels": dict(estimate.get("channels") or {}),
        "by_channel": by_channel,
        "selection_n": int(estimate.get("selection_n") or 0),
    }
    compact["summary"] = (
        dict(estimate["summary"])
        if isinstance(estimate.get("summary"), dict)
        else mining_estimate_summary(estimate)
    )
    compact.pop("fetched", None)
    compact.pop("estimated", None)
    compact.pop("skipped", None)
    return compact


def persistable_research_metrics(metrics: dict[str, Any] | None) -> dict[str, Any]:
    """Counts only. Full mining lists and chart arrays stay out of evaluation/overview rows."""

    packed = dict(metrics or {})
    packed.pop("mining_symbols", None)
    packed.pop("mining_estimate_detail", None)
    packed.pop("bars", None)
    packed.pop("overlays", None)
    packed.pop("indicators", None)
    mining = packed.get("mining_estimate")
    if isinstance(mining, dict):
        packed["mining_estimate"] = compact_mining_estimate(mining)
    return packed


def universe_display(
    sleeve_id: str = "us_equity",
    as_of: date | datetime | str | None = None,
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Read-only Spinning payload. Exact as_of. No RAG. No live pull."""

    day = parse_as_of(as_of)
    packed = mining_universe_as_of(sleeve_id, day, data_dir=data_dir)
    selection = list(selection_symbols(sleeve_id))
    members = [dict(row) for row in (packed.get("members") or [])]
    progress = _load_progress(data_dir) if sleeve_id == "us_equity" else {}
    channel_by_symbol = {
        str(row.get("symbol") or "").upper(): str(row.get("history_channel") or "")
        for row in (progress.get("rows") or [])
        if isinstance(row, dict) and row.get("symbol")
    }
    channel_by_instrument = {
        str(row.get("instrument_id") or ""): str(row.get("history_channel") or "")
        for row in (progress.get("rows") or [])
        if isinstance(row, dict) and row.get("instrument_id") and row.get("history_channel")
    }
    channels: Counter[str] = Counter()
    view_members: list[dict[str, Any]] = []
    for row in members:
        symbol = str(row.get("symbol") or "").upper()
        iid = str(row.get("instrument_id") or "")
        aliases = [str(item).upper() for item in (row.get("aliases") or []) if item]
        channel = channel_by_symbol.get(symbol) or channel_by_instrument.get(iid) or ""
        if not channel:
            for alias in aliases:
                channel = channel_by_symbol.get(alias) or ""
                if channel:
                    break
        if not channel:
            status = str(row.get("tws_history") or "")
            if status in {"tws_qualify_abandoned", "tws_history_unavailable", "tws_wrong_contract"}:
                channel = status
            elif status == "gap":
                channel = "tws_gap"
            elif sleeve_id == "us_equity":
                channel = "no_local_tape"
        if channel:
            channels[channel] += 1
        view_members.append(
            {
                "instrument_id": row.get("instrument_id"),
                "symbol": symbol,
                "aliases": aliases or [symbol],
                "listed_from": row.get("listed_from"),
                "delisted_at": row.get("delisted_at"),
                "ibkr_symbol": row.get("ibkr_symbol") or symbol,
                "tws_history": row.get("tws_history"),
                "history_channel": channel or None,
                "history_channel_zh": CHANNEL_ZH.get(channel, channel or None),
            }
        )
    gaps = load_gaps(data_dir) if sleeve_id == "us_equity" else []
    events = load_events(data_dir) if sleeve_id == "us_equity" else []
    known = known_members(sleeve_id=sleeve_id, data_dir=data_dir) if sleeve_id == "us_equity" else []
    archive_known_n = sum(1 for row in known if str(row.get("listed_from") or "") == "1996-01-02")
    delisted_n = sum(1 for row in known if row.get("delisted_at"))
    stats = membership_stats(data_dir) if sleeve_id == "us_equity" else {}
    seed_n = len(seed_members()) if sleeve_id == "us_equity" else 0
    failed = [row for row in (progress.get("failed") or []) if isinstance(row, dict)]
    return {
        "kind": "universe_display",
        "sleeve_id": sleeve_id,
        "as_of": day.isoformat(),
        "live_pull": False,
        "source": "members_from_source",
        "mining": {
            "kind": "factor_mining",
            "as_of": day.isoformat(),
            "n": len(view_members),
            "capped": False,
            "display_limit": MINING_DISPLAY_LIMIT,
            "display_n": min(len(view_members), MINING_DISPLAY_LIMIT),
            "members": view_members,
            "channels": dict(channels),
            "channels_zh": {
                key: CHANNEL_ZH.get(key, key) for key in channels
            },
            "note": "历史成员表按研究时点点名。不能加入关注，不能出票，不能拿来比谁赢。",
        },
        "selection": {
            "kind": "selection",
            "n": len(selection),
            "members": selection,
            "watchlist": list(WATCHLISTS.get(sleeve_id) or selection),
            "primary": "SPY" if sleeve_id == "us_equity" else (selection[0] if selection else None),
            "note": "这是关注名单，用来盯盘。历史成员表是另一套只读花名册。",
        },
        "gaps": {
            "n": len(gaps),
            "rows": [
                {
                    "instrument_id": row.get("instrument_id"),
                    "symbol": row.get("symbol"),
                    "reason": row.get("reason"),
                    "detail": row.get("detail"),
                }
                for row in gaps
                if isinstance(row, dict)
            ],
        },
        "backfill_failed": {
            "n": len(failed),
            "rows": failed,
        },
        "incomplete": {
            "membership_source_n": stats.get("source_n"),
            "membership_instrument_n": stats.get("instrument_n"),
            "excluded_share_classes_n": stats.get("excluded_share_classes_n"),
            "dataset_start_listed_from_1996": archive_known_n,
            "delisted_known_n": delisted_n,
            "events_n": len(events),
            "seed_reference_n": seed_n,
            "ticker_changes_csv_complete": False,
            "delistings_csv_complete": False,
            "hyphen_included_n": stats.get("hyphen_included_n"),
            "verified_instrument_n": stats.get("verified_instrument_n"),
            "note": "历史成员表取名单读自制成员表，核对窗口和退市日覆盖冲突的代码。last_bar_date 是数据覆盖终点，不是正式退市。2026-10-14 不是集体退市。原来的 BBBY 和后来的 NXH 不是同一家。StockAnalysis 的 ticker_changes.csv / delistings.csv 不完整，不当成齐全档案。508 只种子名单只作参考。连字符普通股留下，权证、单位、优先股、权利、测试代码排除。",
        },
        "separate": True,
    }


def load_events(data_dir: Path | None) -> list[dict[str, Any]]:
    from pulsar.research.universe.store import EVENTS_NAME, UNIVERSE_DIR

    root = resolve_data_dir(data_dir)
    if root is None:
        return []
    path = root.joinpath(*UNIVERSE_DIR) / EVENTS_NAME
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    except (OSError, ValueError):
        return rows
    return rows


def _load_progress(data_dir: Path | None) -> dict[str, Any]:
    root = resolve_data_dir(data_dir)
    if root is None:
        return {}
    try:
        from pulsar.markets.mining_backfill import load_progress

        return load_progress(root)
    except (OSError, ImportError):
        return {}
