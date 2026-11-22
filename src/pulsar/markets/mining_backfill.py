"""Batch-backfill current mining-universe US equity daily bars via TWS.

History only. Does not place orders or open mainnet. One name failing
does not throw away the archive. Delisted TWS gaps are recorded; bars
are not invented. Short pulls merge into longer local tapes.
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from pulsar.markets.offline_daily import EQUITY_VENUE, _pull_one, existing_equity_daily_symbols
from pulsar.markets.remote import ping_ibkr
from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.markets.tapes import TapeStore
from pulsar.research.history_gate import CHANNEL_FIVE_YEAR, classify_history
from pulsar.research.universe.store import (
    UNIVERSE_DIR,
    equity_quote_specs,
    load_gaps,
    mining_universe_as_of,
    record_tws_gap,
    tape_symbols_for,
    tradable_as_of,
)
from pulsar.research.universe.tws_status import tws_abandonment, tws_qualify_blocked

PROGRESS_NAME = "backfill_progress.json"


def _common_share_symbol(symbol: str) -> bool:
    """Prefer ordinary tickers. Five-letter stubs (warrants, rights, units) go last."""

    name = str(symbol or "").strip().upper()
    if not name or len(name) > 5:
        return False
    if len(name) == 5 and name.endswith(("W", "R", "U", "V", "P", "Q")):
        return False
    return True


def prioritize_backfill_members(members: list[dict[str, Any]], today: datetime | date | str) -> list[dict[str, Any]]:
    """Long-listed ordinary names first; 1–5 year listings (OKLO/CRWV class) next; brand-new last."""

    from pulsar.research.history_gate import US_EQUITY_YEARS, add_natural_years
    from pulsar.research.universe.store import parse_as_of
    from pulsar.sleeves import SCREEN

    day = today.date() if isinstance(today, datetime) else parse_as_of(today)
    five = add_natural_years(day, -US_EQUITY_YEARS)
    one = add_natural_years(day, -1)
    screen = {str(name).upper() for name in (SCREEN.get("us_equity") or ())}
    established: list[dict[str, Any]] = []
    seasoned: list[dict[str, Any]] = []
    brand_new: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for member in members:
        symbol = str(member.get("symbol") or "").strip().upper()
        raw = member.get("listed_from")
        listed = parse_as_of(raw) if raw else None
        common = _common_share_symbol(symbol)
        if listed is not None and listed <= five and common:
            established.append(member)
        elif listed is not None and listed <= one and common:
            seasoned.append(member)
        elif listed is not None and common:
            brand_new.append(member)
        else:
            other.append(member)

    def established_key(member: dict[str, Any]) -> tuple[int, int, int, str]:
        symbol = str(member.get("symbol") or "").strip().upper()
        listed = parse_as_of(member.get("listed_from"))
        return (
            0 if symbol in screen else 1,
            0 if len(symbol) <= 4 else 1,
            listed.toordinal() if listed else 0,
            symbol,
        )

    def new_key(member: dict[str, Any]) -> tuple[int, int, str]:
        symbol = str(member.get("symbol") or "").strip().upper()
        listed = parse_as_of(member.get("listed_from"))
        days = (day - listed).days if listed is not None else 0
        return (-days, 0 if len(symbol) <= 4 else 1, symbol)

    established.sort(key=established_key)
    seasoned.sort(key=new_key)
    brand_new.sort(key=new_key)
    other.sort(key=lambda member: str(member.get("symbol") or ""))
    out: list[dict[str, Any]] = []
    old_i = 0
    new_i = 0
    while old_i < len(established) or new_i < len(seasoned):
        for _ in range(2):
            if old_i < len(established):
                out.append(established[old_i])
                old_i += 1
        if new_i < len(seasoned):
            out.append(seasoned[new_i])
            new_i += 1
    out.extend(brand_new)
    out.extend(other)
    return out


def _progress_path(data_dir: Path) -> Path:
    return Path(data_dir).joinpath(*UNIVERSE_DIR) / PROGRESS_NAME


def load_progress(data_dir: Path) -> dict[str, Any]:
    path = _progress_path(data_dir)
    if not path.is_file():
        return {"done": [], "failed": [], "skipped": [], "rows": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"done": [], "failed": [], "skipped": [], "rows": []}
    if not isinstance(payload, dict):
        return {"done": [], "failed": [], "skipped": [], "rows": []}
    payload.setdefault("done", [])
    payload.setdefault("failed", [])
    payload.setdefault("skipped", [])
    payload.setdefault("rows", [])
    return payload


def save_progress(data_dir: Path, payload: dict[str, Any]) -> None:
    path = _progress_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload["updated"] = datetime.now(timezone.utc).isoformat()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _already_five_year(store: TapeStore, symbol: str) -> dict[str, Any] | None:
    loaded = store.load(symbol, "1d")
    if not loaded:
        return None
    bars = list(loaded.get("bars") or [])
    verdict = classify_history(
        "us_equity",
        symbol,
        bars,
        tape=str(loaded.get("tape") or "ibkr_stored"),
        pull_limit=research_bar_limit("us_equity"),
    )
    # Local 5-year span is enough to skip a repeat pull. A short cache is not.
    if verdict.channel == CHANNEL_FIVE_YEAR:
        return {
            "symbol": symbol,
            "n": len(bars),
            "calendar_days": verdict.calendar_days,
            "history_channel": verdict.channel,
            "skipped": "already_five_year",
        }
    return None


def run_mining_universe_backfill(
    data_dir: Path,
    *,
    host: str,
    port: int,
    client_id: int,
    pause_s: float = 0.4,
    limit: int | None = None,
) -> dict[str, Any]:
    """Pull daily history for currently tradable mining names. Stop only if TWS is down."""

    ping = ping_ibkr(host, port, client_id, timeout=6.0)
    if not ping.get("ok"):
        return {
            "ok": False,
            "reason": "tws_unavailable",
            "ping": ping,
            "done_n": 0,
            "failed_n": 0,
            "rows": [],
            "failed": [],
        }
    today = datetime.now(timezone.utc).date()
    mining = mining_universe_as_of("us_equity", today, data_dir=data_dir)
    pull_budget = None if limit is None else max(0, int(limit))
    pulled = 0
    store = TapeStore(data_dir, EQUITY_VENUE)
    equity_limit = research_bar_limit("us_equity")
    progress = load_progress(data_dir)
    done = {str(item).upper() for item in (progress.get("done") or [])}
    rows = list(progress.get("rows") or [])
    failed = list(progress.get("failed") or [])
    skipped = list(progress.get("skipped") or [])
    local_names = {str(name).upper() for name in existing_equity_daily_symbols(data_dir)}
    waiting: list[dict[str, Any]] = []
    for member in list(mining.get("members") or []):
        symbol = str(member.get("symbol") or "").strip().upper()
        if not symbol or symbol in done:
            continue
        if symbol in local_names:
            already = None
            for alias in tape_symbols_for(symbol, data_dir=data_dir):
                already = _already_five_year(store, alias)
                if already:
                    break
            if already:
                continue
        waiting.append(member)
    members = prioritize_backfill_members(waiting, today)
    known_delisted = [
        row
        for row in tradable_as_of("2018-06-01", data_dir=data_dir)
        if row.get("delisted_at")
    ]
    disconnect_n = 0
    seen_gaps = {
        (str(row.get("instrument_id")), str(row.get("reason")))
        for row in load_gaps(data_dir)
    }
    # Currently tradable backfill does not pretend to complete delisted TWS history.
    for stale in known_members_delisted(data_dir):
        iid = str(stale.get("instrument_id") or "")
        if tws_abandonment(iid):
            continue
        key = (iid, "tws_delisted_history_incomplete")
        if not iid or key in seen_gaps:
            continue
        tickers = stale.get("tickers") or [{}]
        symbol = str(tickers[-1].get("symbol") or iid)
        record_tws_gap(
            data_dir,
            instrument_id=iid,
            symbol=symbol,
            reason="tws_delisted_history_incomplete",
            as_of=today,
            detail="TWS 对已退市股票的历史往往不完整。名单仍保留，不编 K 线。",
        )
        seen_gaps.add(key)

    for member in members:
        symbol = str(member.get("symbol") or "").strip().upper()
        if not symbol or symbol in done:
            continue
        blocked = tws_qualify_blocked(member.get("instrument_id"), symbol)
        if blocked:
            iid = str(member.get("instrument_id") or "")
            gap_key = (iid, blocked["reason"])
            if iid and gap_key not in seen_gaps:
                record_tws_gap(
                    data_dir,
                    instrument_id=iid,
                    symbol=symbol,
                    reason=blocked["reason"],
                    as_of=today,
                    detail=blocked["detail"],
                )
                seen_gaps.add(gap_key)
            skipped.append(
                {
                    "symbol": symbol,
                    "instrument_id": member.get("instrument_id"),
                    "reason": blocked["reason"],
                    "history_complete": False,
                    "used_for_backfill": False,
                }
            )
            done.add(symbol)
            progress.update({"done": sorted(done), "failed": failed, "skipped": skipped, "rows": rows})
            save_progress(data_dir, progress)
            continue
        aliases = tape_symbols_for(symbol, data_dir=data_dir)
        already = None
        for alias in aliases:
            already = _already_five_year(store, alias)
            if already:
                already["symbol"] = symbol
                already["instrument_id"] = member.get("instrument_id")
                already["tape_symbol"] = alias
                break
        if already:
            skipped.append(already)
            rows.append(already)
            done.add(symbol)
            progress.update({"done": sorted(done), "failed": failed, "skipped": skipped, "rows": rows})
            save_progress(data_dir, progress)
            continue
        if pull_budget is not None and pulled >= pull_budget:
            break
        pulled += 1
        specs = equity_quote_specs(symbol, as_of=today, data_dir=data_dir)
        row, err = _pull_one(
            store,
            symbol,
            sleeve_id="us_equity",
            asset="us_equity",
            host=host,
            port=port,
            client_id=client_id,
            limit=equity_limit,
            qualify_specs=specs,
            data_dir=data_dir,
            as_of=today,
        )
        if err:
            text = str(err.get("error") or err.get("reason") or "")
            if "pacing" in text.lower():
                time.sleep(12)
                row, err = _pull_one(
                    store,
                    symbol,
                    sleeve_id="us_equity",
                    asset="us_equity",
                    host=host,
                    port=port,
                    client_id=client_id,
                    limit=equity_limit,
                    qualify_specs=specs,
                    data_dir=data_dir,
                    as_of=today,
                )
            if err:
                text = str(err.get("error") or err.get("reason") or "")
                fail = {
                    "symbol": symbol,
                    "instrument_id": member.get("instrument_id"),
                    "reason": err.get("reason") or "backfill_failed",
                    "error": text[:180],
                }
                failed.append(fail)
                progress.update({"done": sorted(done), "failed": failed, "skipped": skipped, "rows": rows})
                save_progress(data_dir, progress)
                lowered = text.lower()
                if "cannot qualify" in lowered:
                    gap_key = (str(member.get("instrument_id") or ""), "tws_cannot_qualify")
                    if gap_key not in seen_gaps:
                        record_tws_gap(
                            data_dir,
                            instrument_id=str(member.get("instrument_id") or ""),
                            symbol=symbol,
                            reason="tws_cannot_qualify",
                            as_of=today,
                            detail="TWS 无法识别该合约。名单仍保留。已按当时代码和同一标的的历史代码试过。不确定的映射不编造。",
                        )
                        seen_gaps.add(gap_key)
                if any(word in lowered for word in ("timeout", "disconnect", "unreachable", "not connected", "tws")):
                    disconnect_n += 1
                    if disconnect_n >= 3:
                        return {
                            "ok": False,
                            "reason": "tws_unavailable",
                            "ping": ping,
                            "as_of": today.isoformat(),
                            "mining_n": int(mining.get("n") or 0),
                            "selection_n": int(mining.get("selection_n") or 0),
                            "done_n": len(done),
                            "failed_n": len(failed),
                            "rows": rows,
                            "failed": failed,
                            "progress_path": str(_progress_path(data_dir)),
                            "archive_path": str(Path(data_dir).joinpath(*UNIVERSE_DIR)),
                        }
                else:
                    disconnect_n = 0
                time.sleep(max(pause_s, 0.4))
                continue
            disconnect_n = 0
        if row:
            loaded = store.load(symbol, "1d")
            bars = list((loaded or {}).get("bars") or [])
            verdict = classify_history(
                "us_equity",
                symbol,
                bars,
                tape="ibkr",
                pull_limit=equity_limit,
                listed_from=member.get("listed_from"),
                as_of=today,
            )
            row["instrument_id"] = member.get("instrument_id")
            row["history_channel"] = verdict.channel
            row["history_reason"] = verdict.reason
            row["five_year_backtest"] = verdict.five_year_backtest
            row["coverage_complete"] = verdict.coverage_complete
            row["calendar_days"] = verdict.calendar_days
            rows.append(row)
            done.add(symbol)
            progress.update({"done": sorted(done), "failed": failed, "skipped": skipped, "rows": rows})
            save_progress(data_dir, progress)
        time.sleep(max(pause_s, 0.0))
    return {
        "ok": True,
        "reason": "ok",
        "ping": ping,
        "as_of": today.isoformat(),
        "mining_n": int(mining.get("n") or 0),
        "selection_n": int(mining.get("selection_n") or 0),
        "done_n": len(done),
        "failed_n": len(failed),
        "skipped_n": len(skipped),
        "rows": rows,
        "failed": failed,
        "skipped": skipped,
        "gaps_n": len(load_gaps(data_dir)),
        "progress_path": str(_progress_path(data_dir)),
        "archive_path": str(Path(data_dir).joinpath(*UNIVERSE_DIR)),
        "known_delisted_in_2018": len(known_delisted),
    }


def known_members_delisted(data_dir: Path | None) -> list[dict[str, Any]]:
    from pulsar.research.universe.store import known_members

    rows = []
    for member in known_members(sleeve_id="us_equity", data_dir=data_dir):
        if member.get("delisted_at"):
            rows.append(member)
    return rows
