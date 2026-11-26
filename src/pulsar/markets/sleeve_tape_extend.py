"""Incremental MES daily and BTCUSDT hourly extend. Pulse/Runtime only.

History only. Append after the local last bar. Research, proposals, and
promotion do not call this. Short-sample relaxation is US equity only.
MES never splices ES. BTCUSDT only extends the local 1h tape.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from pulsar.markets.equity_daily_extend import last_completed_us_equity_session
from pulsar.markets.remote import (
    fetch_binance_klines,
    fetch_ibkr_bars,
    ibkr_history_roots,
    ibkr_looks_disconnected,
    ibkr_pull_timeout,
    parse_bar_day,
    parse_bar_ts,
    ping_binance,
    ping_ibkr,
)
from pulsar.markets.research_snapshot import freeze_research_bars
from pulsar.markets.tape_extend_log import record_tape_extend
from pulsar.markets.tapes import TapeStore
from pulsar.research.history_gate import bar_day, classify_history
from pulsar.research.mining_eval import window_as_of

MES_SYMBOL = "MES"
MES_VENUE = "ibkr_futures"
MES_TIMEFRAME = "1d"
MES_ASSET = "us_future"
BTC_SYMBOL = "BTCUSDT"
BTC_VENUE = "binance_spot"
BTC_TIMEFRAME = "1h"


def last_completed_crypto_hour(now: datetime | None = None) -> datetime:
    """Last fully closed UTC hour. Not wall-clock now, not load-finish time."""

    moment = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    floored = moment.replace(minute=0, second=0, microsecond=0)
    return floored - timedelta(hours=1)


def extend_mes_daily(
    data_dir: Path | None,
    *,
    host: str,
    port: int,
    client_id: int,
    as_of: datetime | str | None = None,
    end: datetime | str | None = None,
    freeze: bool = True,
    now: datetime | None = None,
    ping: dict[str, Any] | None = None,
    fetch_bars: Any | None = None,
) -> dict[str, Any]:
    """Append local MES daily bars. Pure MES. Does not place orders or promote."""

    roots = ibkr_history_roots(MES_SYMBOL, MES_ASSET)
    if roots != (MES_SYMBOL,) or "ES" in roots or "MNQ" in roots:
        return {
            "ok": False,
            "reason": "mes_must_not_splice",
            "extended_n": 0,
            "promoted": False,
            "paper_fills": [],
        }
    if data_dir is None:
        return {"ok": False, "reason": "missing_data_dir", "extended_n": 0, "promoted": False}
    root = Path(data_dir)
    needed_through = parse_bar_day(end) or last_completed_us_equity_session(now)
    store = TapeStore(root, MES_VENUE)
    from pulsar.markets.qualify import read_research_archive

    archive = read_research_archive(root, MES_VENUE, MES_SYMBOL, MES_TIMEFRAME)
    if archive["state"] == "unqualified":
        return _done(
            ok=True,
            reason="unqualified",
            as_of=needed_through.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"unqualified": 1},
            skipped_n=1,
            reasons=list(archive.get("reasons") or []),
            symbol=MES_SYMBOL,
            sleeve_id="us_future",
        )
    if archive["state"] != "ok" or not archive.get("bars"):
        return _done(
            ok=True,
            reason="no_local_tape",
            as_of=needed_through.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"no_local_tape": 1},
            skipped_n=1,
        )
    packed = {"bars": list(archive["bars"]), "tape": archive.get("tape")}
    existing = list(packed.get("bars") or [])
    last = bar_day(existing[-1])
    as_of_day = parse_bar_day(as_of) or last or needed_through
    if last is None:
        return _done(
            ok=True,
            reason="no_local_tape",
            as_of=as_of_day.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"no_local_tape": 1},
            skipped_n=1,
        )
    if last >= needed_through:
        return _done(
            ok=True,
            reason="up_to_date",
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"up_to_date": 1},
            skipped_n=1,
        )
    probe = ping if ping is not None else ping_ibkr(host, port, client_id, timeout=6.0)
    if not probe.get("ok"):
        return _done(
            ok=False,
            reason="tws_unavailable",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            not_reached=[MES_SYMBOL],
        )
    pull = fetch_bars or fetch_ibkr_bars
    try:
        incoming = pull(
            MES_SYMBOL,
            MES_ASSET,
            host,
            port,
            client_id,
            timeframe=MES_TIMEFRAME,
            limit=80,
            timeout=max(ibkr_pull_timeout(80), 20.0),
            since=last,
            end=needed_through,
        )
    except Exception as exc:  # noqa: BLE001
        _record_gap(root, "us_future", MES_SYMBOL, "extend_failed", str(exc), last.isoformat())
        reason = "extend_failed"
        again = probe
        if ibkr_looks_disconnected(exc):
            again = ping_ibkr(host, port, client_id, timeout=6.0)
            if not again.get("ok"):
                reason = "tws_interrupted"
        return _done(
            ok=False,
            reason=reason,
            ping=again if isinstance(again, dict) else probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            failed=[{"symbol": MES_SYMBOL, "reason": "extend_failed", "error": str(exc)[:180]}],
            failed_n=1,
        )
    extra = [bar for bar in (incoming or []) if _after_day(bar, last, needed_through)]
    if not extra:
        _record_gap(root, "us_future", MES_SYMBOL, "extend_incomplete", "empty_append", last.isoformat())
        hist = classify_history("us_future", MES_SYMBOL, existing, tape="ibkr_stored", as_of=last)
        return _done(
            ok=False,
            reason="extend_incomplete",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            failed=[{"symbol": MES_SYMBOL, "reason": "extend_incomplete", "error": "empty_append"}],
            failed_n=1,
            history_channel=hist.channel,
        )
    written = store.save(MES_SYMBOL, MES_TIMEFRAME, extra, "ibkr")
    if written is None:
        return _done(
            ok=True,
            reason="research_archive_protected",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"research_archive_protected": 1},
            skipped_n=1,
        )
    merged = list((store.load(MES_SYMBOL, MES_TIMEFRAME) or {}).get("bars") or written)
    new_last = bar_day(merged[-1]) if merged else last
    as_of_out = window_as_of(merged)
    hist = classify_history("us_future", MES_SYMBOL, merged, tape="ibkr_stored", as_of=as_of_out)
    snapshot_id = None
    if freeze:
        packed_snap = freeze_research_bars(
            root,
            symbol=MES_SYMBOL,
            timeframe=MES_TIMEFRAME,
            venue=MES_VENUE,
            bars=merged,
            tape=str(packed.get("tape") or "ibkr_stored"),
            conclusion_id="extend_mes_" + uuid4().hex[:12],
        )
        snapshot_id = packed_snap.get("snapshot_id")
    record_tape_extend(
        root,
        venue=MES_VENUE,
        symbol=MES_SYMBOL,
        timeframe=MES_TIMEFRAME,
        previous_as_of=existing[-1].ts,
        new_as_of=merged[-1].ts,
        appended=max(0, len(merged) - len(existing)),
    )
    return _done(
        ok=True,
        reason="ok",
        ping=probe,
        as_of=as_of_out.isoformat(),
        needed_through=needed_through.isoformat(),
        stale_n=1,
        extended_n=1,
        extended=[
            {
                "symbol": MES_SYMBOL,
                "appended": max(0, len(merged) - len(existing)),
                "last": new_last.isoformat() if new_last else None,
                "history_channel": hist.channel,
                "roots": list(roots),
            }
        ],
        snapshot_id=snapshot_id,
        history_channel=hist.channel,
    )


def extend_btcusdt_hourly(
    data_dir: Path | None,
    *,
    as_of: datetime | str | None = None,
    end: datetime | str | None = None,
    freeze: bool = True,
    now: datetime | None = None,
    ping: dict[str, Any] | None = None,
    fetch_bars: Any | None = None,
) -> dict[str, Any]:
    """Append local BTCUSDT hourly bars from Binance public klines."""

    if data_dir is None:
        return {"ok": False, "reason": "missing_data_dir", "extended_n": 0, "promoted": False}
    root = Path(data_dir)
    needed_through = parse_bar_ts(end) or last_completed_crypto_hour(now)
    store = TapeStore(root, BTC_VENUE)
    from pulsar.markets.qualify import read_research_archive

    archive = read_research_archive(root, BTC_VENUE, BTC_SYMBOL, BTC_TIMEFRAME)
    if archive["state"] == "unqualified":
        return _done(
            ok=True,
            reason="unqualified",
            as_of=needed_through.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"unqualified": 1},
            skipped_n=1,
            timeframe=BTC_TIMEFRAME,
            reasons=list(archive.get("reasons") or []),
            symbol=BTC_SYMBOL,
            sleeve_id="crypto_spot",
        )
    if archive["state"] != "ok" or not archive.get("bars"):
        return _done(
            ok=True,
            reason="no_local_tape",
            as_of=needed_through.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"no_local_tape": 1},
            skipped_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    packed = {"bars": list(archive["bars"]), "tape": archive.get("tape")}
    existing = list(packed.get("bars") or [])
    last = _bar_ts(existing[-1])
    as_of_ts = parse_bar_ts(as_of) or last or needed_through
    if last is None:
        return _done(
            ok=True,
            reason="no_local_tape",
            as_of=as_of_ts.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"no_local_tape": 1},
            skipped_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    if last >= needed_through:
        return _done(
            ok=True,
            reason="up_to_date",
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"up_to_date": 1},
            skipped_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    probe = ping if ping is not None else ping_binance()
    if not probe.get("ok"):
        return _done(
            ok=False,
            reason="binance_unavailable",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            not_reached=[BTC_SYMBOL],
            timeframe=BTC_TIMEFRAME,
        )
    pull = fetch_bars or fetch_binance_klines
    try:
        incoming = pull(
            BTC_SYMBOL,
            timeframe=BTC_TIMEFRAME,
            limit=1000,
            since=last,
            end=needed_through,
        )
    except Exception as exc:  # noqa: BLE001
        _record_gap(root, "crypto_spot", BTC_SYMBOL, "extend_failed", str(exc), last.isoformat())
        return _done(
            ok=False,
            reason="extend_failed",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            failed=[{"symbol": BTC_SYMBOL, "reason": "extend_failed", "error": str(exc)[:180]}],
            failed_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    extra = [bar for bar in (incoming or []) if _after_hour(bar, last, needed_through)]
    if not extra:
        _record_gap(root, "crypto_spot", BTC_SYMBOL, "extend_incomplete", "empty_append", last.isoformat())
        return _done(
            ok=False,
            reason="extend_incomplete",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            stale_n=1,
            failed=[{"symbol": BTC_SYMBOL, "reason": "extend_incomplete", "error": "empty_append"}],
            failed_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    written = store.save(BTC_SYMBOL, BTC_TIMEFRAME, extra, "binance_public")
    if written is None:
        return _done(
            ok=True,
            reason="research_archive_protected",
            ping=probe,
            as_of=last.isoformat(),
            needed_through=needed_through.isoformat(),
            skipped_by_reason={"research_archive_protected": 1},
            skipped_n=1,
            timeframe=BTC_TIMEFRAME,
        )
    merged = list((store.load(BTC_SYMBOL, BTC_TIMEFRAME) or {}).get("bars") or written)
    new_last = _bar_ts(merged[-1]) if merged else last
    as_of_out = new_last or last
    hist = classify_history("crypto_spot", BTC_SYMBOL, merged, tape="binance_stored", as_of=as_of_out)
    snapshot_id = None
    if freeze:
        packed_snap = freeze_research_bars(
            root,
            symbol=BTC_SYMBOL,
            timeframe=BTC_TIMEFRAME,
            venue=BTC_VENUE,
            bars=merged,
            tape=str(packed.get("tape") or "binance_stored"),
            conclusion_id="extend_btc_" + uuid4().hex[:12],
        )
        snapshot_id = packed_snap.get("snapshot_id")
    record_tape_extend(
        root,
        venue=BTC_VENUE,
        symbol=BTC_SYMBOL,
        timeframe=BTC_TIMEFRAME,
        previous_as_of=existing[-1].ts,
        new_as_of=merged[-1].ts,
        appended=max(0, len(merged) - len(existing)),
    )
    return _done(
        ok=True,
        reason="ok",
        ping=probe,
        as_of=as_of_out.isoformat(),
        needed_through=needed_through.isoformat(),
        stale_n=1,
        extended_n=1,
        extended=[
            {
                "symbol": BTC_SYMBOL,
                "appended": max(0, len(merged) - len(existing)),
                "last": new_last.isoformat() if new_last else None,
                "timeframe": BTC_TIMEFRAME,
                "history_channel": hist.channel,
            }
        ],
        snapshot_id=snapshot_id,
        timeframe=BTC_TIMEFRAME,
        history_channel=hist.channel,
    )


def _done(
    *,
    ok: bool,
    reason: str,
    as_of: str,
    needed_through: str,
    ping: dict[str, Any] | None = None,
    stale_n: int = 0,
    extended_n: int = 0,
    failed_n: int = 0,
    skipped_n: int = 0,
    skipped_by_reason: dict[str, int] | None = None,
    extended: list[dict[str, Any]] | None = None,
    failed: list[dict[str, Any]] | None = None,
    not_reached: list[str] | None = None,
    snapshot_id: str | None = None,
    timeframe: str | None = None,
    history_channel: str | None = None,
    reasons: list[Any] | None = None,
    symbol: str | None = None,
    sleeve_id: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "ok": ok,
        "reason": reason,
        "ping": ping or {},
        "as_of": as_of,
        "needed_through": needed_through,
        "stale_n": stale_n,
        "extended_n": extended_n,
        "failed_n": failed_n,
        "skipped_n": skipped_n,
        "skipped_by_reason": skipped_by_reason or {},
        "extended": extended or [],
        "failed": failed or [],
        "not_reached": not_reached or [],
        "snapshot_id": snapshot_id,
        "promoted": False,
        "paper_fills": [],
    }
    if timeframe:
        out["timeframe"] = timeframe
    if history_channel:
        out["history_channel"] = history_channel
    if reasons is not None:
        out["reasons"] = list(reasons)
    if symbol:
        out["symbol"] = symbol
    if sleeve_id:
        out["sleeve_id"] = sleeve_id
    return out


def _record_gap(data_dir: Path, sleeve_id: str, symbol: str, reason: str, detail: str, as_of: str) -> None:
    folder = Path(data_dir) / "universe" / sleeve_id
    folder.mkdir(parents=True, exist_ok=True)
    row = {
        "symbol": symbol,
        "reason": reason,
        "detail": (detail or "")[:240],
        "as_of": as_of,
    }
    with (folder / "extend_gaps.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _after_day(bar: Any, last: Any, needed_through: Any) -> bool:
    day = bar_day(bar)
    return day is not None and last < day <= needed_through


def _after_hour(bar: Any, last: datetime, needed_through: datetime) -> bool:
    ts = _bar_ts(bar)
    return ts is not None and last < ts <= needed_through


def _bar_ts(bar: Any) -> datetime | None:
    raw = getattr(bar, "ts", None)
    if isinstance(raw, datetime):
        ts = raw if raw.tzinfo is not None else raw.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    return parse_bar_ts(raw)
