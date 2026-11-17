"""Explicit US equity daily extend. Pulse/Runtime call this; research does not.

History only. Append after the local last bar. Do not rewrite research
archives, membership last_bar, or official delist tables. Abandoned
names are skipped without another qualify. RSI here means Recursive
Self-Improvement.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from pulsar.markets.remote import (
    fetch_ibkr_bars,
    ibkr_looks_disconnected,
    ibkr_pull_timeout,
    parse_bar_day,
    ping_ibkr,
)
from pulsar.markets.research_snapshot import freeze_mining_inputs, freeze_research_bars
from pulsar.markets.tapes import TapeStore
from pulsar.research.history_gate import bar_day, classify_history, spans_natural_years
from pulsar.research.mining_eval import (
    collect_mining_tape_digests,
    load_local_equity_daily,
    research_mining_names,
    resolve_member_daily,
    window_as_of,
)
from pulsar.research.universe.store import equity_quote_specs, record_tws_gap
from pulsar.research.universe.tws_status import tws_qualify_blocked

EQUITY_VENUE = "ibkr_equity"
EQUITY_TIMEFRAME = "1d"
NYSE_TZ = ZoneInfo("America/New_York")
NYSE_REGULAR_CLOSE_HOUR = 16


def last_completed_us_equity_session(now: datetime | None = None) -> date:
    """Most recent finished US cash session. Not operator 'today'."""

    moment = now.astimezone(NYSE_TZ) if now is not None else datetime.now(NYSE_TZ)
    day = moment.date()
    close = moment.replace(hour=NYSE_REGULAR_CLOSE_HOUR, minute=0, second=0, microsecond=0)
    if moment < close:
        day = day - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def extend_us_equity_daily(
    data_dir: Path | None,
    *,
    host: str,
    port: int,
    client_id: int,
    as_of: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
    limit: int | None = None,
    freeze: bool = True,
    now: datetime | None = None,
    pause_s: float = 0.4,
    ping: dict[str, Any] | None = None,
    fetch_bars: Any | None = None,
) -> dict[str, Any]:
    """Append local US equity dailies. Does not place orders or promote."""

    if data_dir is None:
        return {"ok": False, "reason": "missing_data_dir", "extended_n": 0, "promoted": False}
    root = Path(data_dir)
    needed_through = parse_bar_day(end) or last_completed_us_equity_session(now)
    roster_day = parse_bar_day(as_of) or _spy_last_day(root) or needed_through
    members = research_mining_names("us_equity", roster_day, data_dir=root)
    store = TapeStore(root, EQUITY_VENUE)
    cache: dict[str, dict[str, Any] | None] = {}
    skipped_by_reason: dict[str, int] = {}
    stale: list[dict[str, Any]] = []
    skipped_n = 0

    def _skip(reason: str) -> None:
        nonlocal skipped_n
        skipped_n += 1
        skipped_by_reason[reason] = skipped_by_reason.get(reason, 0) + 1

    for member in members:
        symbol, packed = resolve_member_daily(member, root, cache)
        if not symbol:
            continue
        blocked = tws_qualify_blocked(member.get("instrument_id"), symbol)
        if blocked:
            _skip(str(blocked.get("reason") or "tws_qualify_abandoned"))
            continue
        if packed is None or not packed.get("bars"):
            _skip("no_local_tape")
            continue
        last = bar_day(packed["bars"][-1])
        if last is None:
            _skip("no_local_tape")
            continue
        if last >= needed_through:
            _skip("up_to_date")
            continue
        stale.append(
            {
                "member": member,
                "symbol": symbol,
                "packed": packed,
                "last": last,
            }
        )
    stale_n = len(stale)
    if limit is not None:
        stale = stale[: max(0, int(limit))]

    probe = ping if ping is not None else ping_ibkr(host, port, client_id, timeout=6.0)
    if not probe.get("ok"):
        return {
            "ok": False,
            "reason": "tws_unavailable",
            "ping": probe,
            "as_of": roster_day.isoformat(),
            "needed_through": needed_through.isoformat(),
            "stale_n": stale_n,
            "extended_n": 0,
            "failed_n": 0,
            "skipped_n": skipped_n,
            "skipped_by_reason": skipped_by_reason,
            "extended": [],
            "failed": [],
            "not_reached": [str(row["symbol"]) for row in stale],
            "snapshot_id": None,
            "mining_snapshot_id": None,
            "promoted": False,
            "paper_fills": [],
        }

    pull = fetch_bars or fetch_ibkr_bars
    extended: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    not_reached: list[str] = []
    pending = list(stale)
    interrupted = False
    while pending:
        row = pending.pop(0)
        symbol = row["symbol"]
        member = row["member"]
        last = row["last"]
        packed = row["packed"]
        existing = list(packed.get("bars") or [])
        listed = member.get("listed_from")
        try:
            incoming = pull(
                symbol,
                "us_equity",
                host,
                port,
                client_id,
                timeframe=EQUITY_TIMEFRAME,
                limit=80,
                timeout=ibkr_pull_timeout(80),
                qualify_specs=equity_quote_specs(symbol, as_of=roster_day, data_dir=root),
                data_dir=root,
                as_of=roster_day,
                since=last,
                end=needed_through,
            )
        except Exception as exc:  # noqa: BLE001
            failed.append({"symbol": symbol, "reason": "extend_failed", "error": str(exc)[:180]})
            record_tws_gap(
                root,
                instrument_id=str(member.get("instrument_id") or ""),
                symbol=symbol,
                reason="extend_failed",
                as_of=roster_day,
                detail="续日线失败，名单仍保留，不编 K 线。",
            )
            if ibkr_looks_disconnected(exc):
                again = ping_ibkr(host, port, client_id, timeout=6.0)
                if not again.get("ok"):
                    not_reached = [str(item["symbol"]) for item in pending]
                    interrupted = True
                    break
            continue
        extra = [bar for bar in (incoming or []) if _after(bar, last, needed_through)]
        if not extra:
            failed.append({"symbol": symbol, "reason": "extend_incomplete", "error": "empty_append"})
            record_tws_gap(
                root,
                instrument_id=str(member.get("instrument_id") or ""),
                symbol=symbol,
                reason="extend_incomplete",
                as_of=roster_day,
                detail="这次只拉到空的增量，长历史仍留在本机，不送进隔离纸面。",
            )
            continue
        written = store.save(symbol, EQUITY_TIMEFRAME, extra, "ibkr")
        if written is None:
            _skip("research_archive_protected")
            continue
        cache.pop(symbol, None)
        merged = list((store.load(symbol, EQUITY_TIMEFRAME) or {}).get("bars") or written)
        verdict = classify_history(
            "us_equity",
            symbol,
            merged,
            tape="ibkr_stored",
            listed_from=listed,
            as_of=window_as_of(merged),
            coverage_complete=_coverage_for(listed, window_as_of(merged)),
        )
        new_last = bar_day(merged[-1]) if merged else last
        extended.append(
            {
                "symbol": symbol,
                "appended": max(0, len(merged) - len(existing)),
                "last": new_last.isoformat() if new_last else None,
                "history_channel": verdict.channel,
                "five_year_backtest": bool(verdict.five_year_backtest),
            }
        )
        if pause_s > 0:
            time.sleep(pause_s)

    spy = load_local_equity_daily(root, "SPY")
    spy_bars = list((spy or {}).get("bars") or [])
    as_of_day = window_as_of(spy_bars) if spy_bars else roster_day
    snapshot_id = None
    mining_snapshot_id = None
    if freeze and extended and spy_bars:
        conclusion_id = "extend_" + uuid4().hex[:12]
        packed = freeze_research_bars(
            root,
            symbol="SPY",
            timeframe=EQUITY_TIMEFRAME,
            venue=EQUITY_VENUE,
            bars=spy_bars,
            tape=str((spy or {}).get("tape") or "ibkr_stored"),
            conclusion_id=conclusion_id,
        )
        snapshot_id = packed.get("snapshot_id")
        frozen_in = freeze_mining_inputs(
            root,
            as_of=as_of_day.isoformat(),
            primary_snapshot_id=str(snapshot_id or ""),
            tape_digests=collect_mining_tape_digests(root, as_of_day),
            factor_ids=[],
        )
        mining_snapshot_id = frozen_in.get("snapshot_id")

    return {
        "ok": not interrupted,
        "reason": "tws_interrupted" if interrupted else "ok",
        "ping": probe,
        "as_of": as_of_day.isoformat() if hasattr(as_of_day, "isoformat") else str(as_of_day),
        "needed_through": needed_through.isoformat(),
        "roster_as_of": roster_day.isoformat(),
        "stale_n": stale_n,
        "extended_n": len(extended),
        "failed_n": len(failed),
        "skipped_n": skipped_n,
        "skipped_by_reason": skipped_by_reason,
        "extended": extended,
        "failed": failed,
        "not_reached": not_reached,
        "snapshot_id": snapshot_id,
        "mining_snapshot_id": mining_snapshot_id,
        "promoted": False,
        "paper_fills": [],
    }


def _spy_last_day(data_dir: Path) -> date | None:
    packed = load_local_equity_daily(data_dir, "SPY")
    bars = list((packed or {}).get("bars") or [])
    if not bars:
        return None
    return window_as_of(bars)


def _after(bar: Any, last: date, needed_through: date) -> bool:
    day = bar_day(bar)
    return day is not None and last < day <= needed_through


def _coverage_for(listed_from: Any, as_of: date) -> bool | None:
    listed = parse_bar_day(listed_from)
    if listed is None:
        return None
    if not spans_natural_years(listed, as_of, 5):
        return True
    return None
