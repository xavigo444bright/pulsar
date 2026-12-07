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
    fetch_public_equity_daily,
    ibkr_looks_disconnected,
    ibkr_pull_timeout,
    parse_bar_day,
    ping_ibkr,
)
from pulsar.markets.research_snapshot import freeze_mining_inputs, freeze_research_bars
from pulsar.markets.tape_extend_log import record_tape_extend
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


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """当月第 n 个 weekday（0=周一）。n 为负表示从月末倒数。"""

    if n > 0:
        first = date(year, month, 1)
        shift = (weekday - first.weekday()) % 7
        return first + timedelta(days=shift + 7 * (n - 1))
    last = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    shift = (last.weekday() - weekday) % 7
    return last - timedelta(days=shift + 7 * (abs(n) - 1))


def _observed_fixed(day: date) -> date:
    """周六提前到周五，周日顺延到周一。"""

    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def _easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm。"""

    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = ((h + el - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def us_equity_holidays(year: int) -> set[date]:
    """美股全日休市（不含周末）。可跳过要约，不记失败。"""

    days = {
        _observed_fixed(date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),  # 马丁路德金日
        _nth_weekday(year, 2, 0, 3),  # 总统日
        _easter_sunday(year) - timedelta(days=2),  # 耶稣受难日
        _nth_weekday(year, 5, 0, -1),  # 阵亡将士纪念日
        _observed_fixed(date(year, 6, 19)),  # 六月节
        _observed_fixed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),  # 劳动节
        _nth_weekday(year, 11, 3, 4),  # 感恩节
        _observed_fixed(date(year, 12, 25)),
    }
    return {day for day in days if day.year == year}


def is_us_equity_holiday(day: date) -> bool:
    return day in us_equity_holidays(day.year)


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
    fetch_public_bars: Any | None = fetch_public_equity_daily,
) -> dict[str, Any]:
    """Append local US equity dailies. Does not place orders or promote."""

    if data_dir is None:
        return {"ok": False, "reason": "missing_data_dir", "extended_n": 0, "promoted": False}
    root = Path(data_dir)
    needed_through = parse_bar_day(end) or last_completed_us_equity_session(now)
    roster_day = parse_bar_day(as_of) or _spy_last_day(root) or needed_through
    spy_before = load_local_equity_daily(root, "SPY")
    spy_prev_bars = list((spy_before or {}).get("bars") or [])
    spy_prev_ts = spy_prev_bars[-1].ts if spy_prev_bars else None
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
        if packed is not None and packed.get("qualified") is False:
            _skip("unqualified")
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

    probe = ping if ping is not None else ping_ibkr(host, port, client_id, timeout=6.0)
    public_pull = fetch_public_bars
    if not probe.get("ok") and public_pull is None:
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
            "not_reached": [
                str(row["symbol"])
                for row in (stale[: max(0, int(limit))] if limit is not None else stale)
            ],
            "snapshot_id": None,
            "mining_snapshot_id": None,
            "promoted": False,
            "paper_fills": [],
            "web_used_n": 0,
        }

    pull = fetch_bars or fetch_ibkr_bars
    use_tws = bool(probe.get("ok"))
    tws_strikes = 0
    prefetched: dict[str, list[Any]] = {}
    probe_incoming: list[Any] | None = None
    if use_tws:
        spy_packed = load_local_equity_daily(root, "SPY")
        spy_existing = list((spy_packed or {}).get("bars") or [])
        spy_last = bar_day(spy_existing[-1]) if spy_existing else needed_through
        try:
            probe_incoming = pull(
                "SPY",
                "us_equity",
                host,
                port,
                client_id,
                timeframe=EQUITY_TIMEFRAME,
                limit=80,
                timeout=8.0,
                qualify_specs=equity_quote_specs("SPY", as_of=roster_day, data_dir=root),
                data_dir=root,
                as_of=roster_day,
                since=spy_last,
                end=needed_through,
            )
        except Exception as exc:  # noqa: BLE001
            if ibkr_looks_disconnected(exc):
                use_tws = False

    if limit is not None:
        stale = stale[: max(0, int(limit))]
    pending = list(stale)
    spy_first = [row for row in pending if str(row["symbol"]).upper() == "SPY"]
    if spy_first:
        pending = spy_first + [row for row in pending if str(row["symbol"]).upper() != "SPY"]
    if use_tws and probe_incoming is not None:
        spy_row = next((row for row in pending if str(row["symbol"]).upper() == "SPY"), None)
        if spy_row is not None:
            extra = _new_bars(probe_incoming, list(spy_row["packed"].get("bars") or []), needed_through)
            if extra:
                prefetched["SPY"] = extra

    extended: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    not_reached: list[str] = []
    interrupted = False
    while pending:
        row = pending.pop(0)
        symbol = row["symbol"]
        member = row["member"]
        last = row["last"]
        packed = row["packed"]
        existing = list(packed.get("bars") or [])
        listed = member.get("listed_from")
        extra: list[Any] = []
        source = "ibkr"
        error = ""
        if symbol in prefetched:
            extra = prefetched.pop(symbol)
        elif use_tws:
            try:
                incoming = pull(
                    symbol,
                    "us_equity",
                    host,
                    port,
                    client_id,
                    timeframe=EQUITY_TIMEFRAME,
                    limit=80,
                    timeout=max(ibkr_pull_timeout(80), 12.0),
                    qualify_specs=equity_quote_specs(symbol, as_of=roster_day, data_dir=root),
                    data_dir=root,
                    as_of=roster_day,
                    since=last,
                    end=needed_through,
                )
                extra = _new_bars(incoming, existing, needed_through)
                tws_strikes = 0
            except Exception as exc:  # noqa: BLE001
                error = str(exc)[:180]
                extra = []
                if ibkr_looks_disconnected(exc):
                    tws_strikes += 1
                    again = ping_ibkr(host, port, client_id, timeout=6.0)
                    if not again.get("ok") or tws_strikes >= 2:
                        use_tws = False
                        if public_pull is None:
                            failed.append(
                                {"symbol": symbol, "reason": "extend_failed", "error": error, "source": "ibkr"}
                            )
                            record_tws_gap(
                                root,
                                instrument_id=str(member.get("instrument_id") or ""),
                                symbol=symbol,
                                reason="extend_failed",
                                as_of=roster_day,
                                detail="续日线失败，名单仍保留，不编 K 线。",
                            )
                            not_reached = [str(item["symbol"]) for item in pending]
                            interrupted = True
                            break
        if not extra and public_pull is not None:
            try:
                public_since = last - timedelta(days=45) if last is not None else needed_through
                incoming = public_pull(
                    symbol,
                    since=public_since,
                    end=needed_through,
                    data_dir=root,
                    as_of=roster_day,
                )
                extra = _new_bars(incoming, existing, needed_through)
                if extra:
                    source = "nasdaq_public"
                    error = ""
            except Exception as exc:  # noqa: BLE001
                extra = []
                if not error:
                    error = str(exc)[:180]
        if not extra:
            failed.append(
                {
                    "symbol": symbol,
                    "reason": "extend_incomplete" if not error else "extend_failed",
                    "error": error or "empty_append",
                    "source": source,
                }
            )
            record_tws_gap(
                root,
                instrument_id=str(member.get("instrument_id") or ""),
                symbol=symbol,
                reason="extend_incomplete" if not error else "extend_failed",
                as_of=roster_day,
                detail="这次没补上增量，长历史仍留在本机，不编 K 线。",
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
                "source": source,
            }
        )
        wait = 0.15 if source == "nasdaq_public" else pause_s
        if wait > 0:
            time.sleep(wait)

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
    if spy_prev_ts is not None and spy_bars:
        record_tape_extend(
            root,
            venue=EQUITY_VENUE,
            symbol="SPY",
            timeframe=EQUITY_TIMEFRAME,
            previous_as_of=spy_prev_ts,
            new_as_of=spy_bars[-1].ts,
            appended=max(0, len(spy_bars) - len(spy_prev_bars)),
        )

    web_used_n = sum(1 for row in extended if row.get("source") == "nasdaq_public")
    reason = "tws_interrupted" if interrupted else "ok"
    ok = not interrupted
    if not extended and not probe.get("ok"):
        ok = False
        reason = "tws_unavailable"
    return {
        "ok": ok,
        "reason": reason,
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
        "web_used_n": web_used_n,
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


def _new_bars(incoming: Any, existing: list[Any], needed_through: date) -> list[Any]:
    have = {bar_day(bar) for bar in existing if bar_day(bar) is not None}
    extra: list[Any] = []
    for bar in incoming or []:
        day = bar_day(bar)
        if day is None or day > needed_through or day in have:
            continue
        extra.append(bar)
        have.add(day)
    return extra


def _coverage_for(listed_from: Any, as_of: date) -> bool | None:
    listed = parse_bar_day(listed_from)
    if listed is None:
        return None
    if not spans_natural_years(listed, as_of, 5):
        return True
    return None
