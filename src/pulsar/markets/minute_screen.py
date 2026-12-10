"""初筛名单，以及这份名单上已经收完的 1 分钟 K 线。

名单按 (因子, 资产线) 分开，用研究档案上的选股算出来。
分钟 K 线只追加进现有短缓存。缺的分钟只记缺口。不成交。
不改关注名单的小时订阅。
"""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from pulsar.markets.equity_daily_extend import NYSE_TZ, is_us_equity_holiday
from pulsar.markets.qualify import read_research_archive
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.ports.market import Bar
from pulsar.research.fills import net_qty_by_symbol
from pulsar.research.picking import bars_for_picking
from pulsar.research.picks import TOP_N, pick_rows
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import bar_ts, parse_ts
from pulsar.sleeves import SLEEVE_BY_ID, Sleeve, quote_timeframe, resolve_sleeve

MINUTE_TIMEFRAME = "1m"
_DAY_PULL_PAUSE_S = 0.4
_LOCK = threading.Lock()
MinuteFetch = Callable[..., list[Bar] | None]
ProgressFn = Callable[[str], None]


def last_closed_minute(now: datetime | None = None) -> datetime:
    """已经走完的最后一分钟。这一分钟的起点还在走，不能写入。"""

    moment = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    floored = moment.replace(second=0, microsecond=0)
    return floored - timedelta(minutes=1)


def last_closed_session_minute(sleeve_id: str, now: datetime | None = None) -> datetime:
    """这条资产线上上一根已收完、可写入的分钟。

    美股按美东常规时段收口：未开盘 / 周末 / 已知休市收到上一交易日收盘附近。
    加密与期货仍用墙钟上一分钟。
    """

    moment = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    wall = last_closed_minute(moment)
    if sleeve_id not in {"us_equity", "us_equity_short"}:
        return wall
    local = moment.astimezone(NYSE_TZ)
    day = local.date()
    open_dt = datetime(day.year, day.month, day.day, 9, 30, tzinfo=NYSE_TZ)
    close_dt = datetime(day.year, day.month, day.day, 16, 0, tzinfo=NYSE_TZ)
    if day.weekday() >= 5 or is_us_equity_holiday(day) or local < open_dt + timedelta(minutes=1):
        return _prior_rth_close_minute(day - timedelta(days=1))
    if local >= close_dt:
        return datetime(day.year, day.month, day.day, 15, 59, tzinfo=NYSE_TZ)
    closed_local = wall.astimezone(NYSE_TZ)
    if closed_local < open_dt:
        return _prior_rth_close_minute(day - timedelta(days=1))
    return wall


def _prior_rth_close_minute(day: date) -> datetime:
    """不晚于 day 的最近一个美股交易日，收盘前最后一根已收完分钟（15:59 美东）。"""

    cur = day
    for _ in range(14):
        if cur.weekday() < 5 and not is_us_equity_holiday(cur):
            return datetime(cur.year, cur.month, cur.day, 15, 59, tzinfo=NYSE_TZ)
        cur -= timedelta(days=1)
    return datetime(day.year, day.month, day.day, 15, 59, tzinfo=NYSE_TZ)


def record_minute_screen(
    factor_id: str,
    sleeve_id: str,
    data_dir: Path | str | None,
    *,
    as_of: datetime | str | None = None,
) -> dict[str, Any]:
    """记下这个因子在这条资产线上的初筛名单。不拉行情，不成交。

    as_of 给出时，只用当时已经能看见的研究 K 线。更晚的日线不参加选股。
    """

    root = Path(data_dir) if data_dir is not None else None
    sleeve = _sleeve(sleeve_id)
    if root is None:
        return _fail("missing_data_dir", factor_id, sleeve_id)
    if sleeve is None:
        return _fail("unknown_sleeve", factor_id, sleeve_id)
    spec = spec_by_id(factor_id)
    if spec is None:
        return _fail("unknown_factor", factor_id, sleeve.id)
    quotes, bars_map = _research_inputs(sleeve, root)
    as_of_text = None
    if as_of is not None:
        edge = parse_ts(as_of)
        if edge is None:
            return _fail("bad_cutoff", factor_id, sleeve.id)
        quotes, bars_map = _visible_at(quotes, bars_map, edge)
        as_of_text = edge.astimezone(timezone.utc).isoformat()
    symbols = [
        str(row.get("symbol") or "")
        for row in pick_rows(spec, quotes, bars_map, top_n=TOP_N)
        if row.get("symbol")
    ]
    with _LOCK:
        prior = _read_record(root, sleeve.id, spec.id) or {}
        payload = {
            "factor_id": spec.id,
            "sleeve_id": sleeve.id,
            "timeframe": MINUTE_TIMEFRAME,
            "symbols": symbols,
            "gaps": list(prior.get("gaps") or []),
            "failed": list(prior.get("failed") or []),
        }
        if as_of_text is not None:
            payload["as_of"] = as_of_text
        _write_record(root, payload)
    return {"ok": True, **payload}


def load_minute_screen(
    data_dir: Path | str | None,
    sleeve_id: str,
    factor_id: str,
) -> dict[str, Any] | None:
    root = Path(data_dir) if data_dir is not None else None
    if root is None:
        return None
    sleeve = _sleeve(sleeve_id)
    key = sleeve.id if sleeve is not None else str(sleeve_id)
    with _LOCK:
        return _read_record(root, key, factor_id)


def pull_closed_minute_bars(
    factor_id: str,
    sleeve_id: str,
    data_dir: Path | str | None,
    *,
    now: datetime | None = None,
    since: datetime | str | None = None,
    orders: list[dict[str, Any]] | None = None,
    fetch: MinuteFetch | None = None,
    on_progress: ProgressFn | None = None,
    host: str = "127.0.0.1",
    port: int = 7497,
    client_id: int = 1,
) -> dict[str, Any]:
    """只为这份初筛名单追加已经收完的 1 分钟。还在走的不写。缺的记缺口。

    美股/期货按缺口交易日分段要约一天的 1 分钟；已有短缓存的日子跳过。
    """

    root = Path(data_dir) if data_dir is not None else None
    sleeve = _sleeve(sleeve_id)
    if root is None:
        return _fail("missing_data_dir", factor_id, sleeve_id)
    if sleeve is None:
        return _fail("unknown_sleeve", factor_id, sleeve_id)
    if spec_by_id(factor_id) is None:
        return _fail("unknown_factor", factor_id, sleeve.id)
    recorded = load_minute_screen(root, sleeve.id, factor_id)
    if recorded is None:
        recorded = record_minute_screen(factor_id, sleeve.id, root)
        if not recorded.get("ok"):
            return recorded
    picked = list(recorded.get("symbols") or [])
    names = _pull_names(picked, orders, factor_id, sleeve.id)
    moment = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    cutoff = last_closed_session_minute(sleeve.id, moment)
    parsed_since = parse_ts(since)
    floor = _minute(parsed_since) if parsed_since is not None else None
    cache = RealtimeCache(root)
    closer: Callable[[], None] | None = None
    if fetch is not None:
        caller = fetch
    else:
        caller, closer = _remote_fetch(sleeve, root, host, port, client_id)
    appended: dict[str, int] = {}
    gaps: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    by_day = sleeve.id != "crypto_spot"
    try:
        for symbol in names:
            previous = cache.last_ts(sleeve.market_id, symbol, MINUTE_TIMEFRAME)
            fetch_since = previous
            if floor is not None and (fetch_since is None or _minute(fetch_since) < floor):
                fetch_since = floor
            if by_day:
                got, day_gaps, day_failed = _pull_symbol_by_day(
                    symbol,
                    sleeve=sleeve,
                    cache=cache,
                    caller=caller,
                    cutoff=cutoff,
                    floor=floor,
                    previous=previous,
                    on_progress=on_progress,
                )
                gaps.extend(day_gaps)
                failed.extend(day_failed)
                if got:
                    appended[symbol] = got
                continue
            try:
                raw = caller(symbol, timeframe=MINUTE_TIMEFRAME, since=fetch_since, end=cutoff)
            except Exception as exc:  # noqa: BLE001
                failed.append({"symbol": symbol, "reason": _fail_reason(exc)})
                continue
            if raw is None:
                failed.append({"symbol": symbol, "reason": "通道没拉到"})
                continue
            closed = _closed_bars(list(raw), cutoff)
            if floor is not None:
                closed = _after(closed, floor)
            gaps.extend(_symbol_gaps(symbol, closed, previous=previous, floor=floor))
            fresh = _after(closed, previous)
            if not fresh:
                continue
            written = cache.append(sleeve.market_id, symbol, MINUTE_TIMEFRAME, fresh, _tape(sleeve))
            if written is not None:
                appended[symbol] = len(fresh)
    finally:
        if closer is not None:
            closer()
    with _LOCK:
        prior = _read_record(root, sleeve.id, factor_id) or {}
        payload = {
            "factor_id": factor_id,
            "sleeve_id": sleeve.id,
            "timeframe": MINUTE_TIMEFRAME,
            "symbols": picked,
            "gaps": _merge_gaps(list(prior.get("gaps") or []), gaps),
            "failed": failed,
        }
        if prior.get("as_of"):
            payload["as_of"] = prior.get("as_of")
        _write_record(root, payload)
    return {
        "ok": not failed,
        "factor_id": factor_id,
        "sleeve_id": sleeve.id,
        "timeframe": MINUTE_TIMEFRAME,
        "symbols": payload["symbols"],
        "appended": appended,
        "gaps": payload["gaps"],
        "failed": failed,
        "orders": False,
        "wrote_research": False,
    }


def _pull_symbol_by_day(
    symbol: str,
    *,
    sleeve: Sleeve,
    cache: RealtimeCache,
    caller: MinuteFetch,
    cutoff: datetime,
    floor: datetime | None,
    previous: datetime | None,
    on_progress: ProgressFn | None,
) -> tuple[int, list[dict[str, Any]], list[dict[str, str]]]:
    """按缺口交易日向盈透要约一天的 1 分钟。已有缓存的日子跳过。"""

    have = _cached_session_days(cache, sleeve.market_id, symbol, sleeve.id)
    start = _range_start_day(floor, previous, cutoff, sleeve.id)
    stop = _session_day(cutoff, sleeve.id)
    gaps: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    fresh_all: list[Bar] = []
    for day in _weekday_range(start, stop):
        if not _session_day_ready(day, cutoff, sleeve.id):
            # 未开盘当日 / 周末 / 已知休市：跳过，不记失败。
            continue
        day_end = _day_pull_end(day, cutoff, sleeve.id)
        if day in have and day < stop:
            # 已经拉过的历史交易日不再重复要约。
            continue
        if day in have and day == stop and previous is not None and _minute(previous) >= cutoff:
            continue
        tip_catchup = day == stop and day in have and previous is not None
        if tip_catchup:
            # 截止日当天还没收完的一截：从短缓存上一根接着补。
            day_since = previous
            if floor is not None and _minute(day_since) < floor:
                day_since = floor
        else:
            # 历史缺口日：用该日会话起点（或 floor），不要用短缓存最新 tip。
            day_since = _session_day_start(day, sleeve.id)
            if floor is not None and _minute(day_since) < _minute(floor):
                day_since = floor
        _progress(on_progress, f"{symbol} 补 {day.month}-{day.day:02d}")
        try:
            raw = caller(symbol, timeframe=MINUTE_TIMEFRAME, since=day_since, end=day_end)
        except Exception as exc:  # noqa: BLE001
            failed.append(_day_fail_row(symbol, day, _fail_reason(exc, day=day)))
            gaps.append(_day_gap_row(symbol, day, day_end))
            continue
        if raw is None:
            failed.append(_day_fail_row(symbol, day, f"通道没拉到（{day.isoformat()}）"))
            gaps.append(_day_gap_row(symbol, day, day_end))
            continue
        raw_list = list(raw)
        if not raw_list:
            # 交易日要约返回空：记 failed+日，禁止当假期静默跳过。
            failed.append(_day_fail_row(symbol, day, f"盈透返回空历史（{day.isoformat()}）"))
            gaps.append(_day_gap_row(symbol, day, day_end))
            continue
        closed = _closed_bars(raw_list, min(cutoff, day_end))
        if floor is not None:
            closed = _after(closed, floor)
        closed = [bar for bar in closed if _session_day(bar_ts(bar), sleeve.id) == day]
        if not closed:
            # 有返回但裁完不是这天：交易日按失败记，不装成假期。
            failed.append(
                _day_fail_row(symbol, day, f"短缓存补历史分钟没补上（{day.isoformat()}）")
            )
            gaps.append(_day_gap_row(symbol, day, day_end))
            continue
        fresh_all.extend(closed)
        have.add(day)
    packed = cache.load(sleeve.market_id, symbol, MINUTE_TIMEFRAME) or {}
    existing = list(packed.get("bars") or [])
    merged_view = existing + fresh_all
    # 有 floor 时从重放起点量缺口；不要用更晚的 tip 当起点，否则早日空洞量不到。
    gap_previous = previous
    if floor is not None and (gap_previous is None or _minute(gap_previous) > _minute(floor)):
        gap_previous = floor
    gaps.extend(_symbol_gaps(symbol, merged_view, previous=gap_previous, floor=floor))
    # 历史日可能早于 tip：按时间戳合并进短缓存，不能用 tip 裁掉。
    have_ts = {_minute(bar_ts(bar)) for bar in existing}
    fresh = [bar for bar in fresh_all if _minute(bar_ts(bar)) not in have_ts]
    if not fresh:
        return 0, gaps, failed
    written = cache.append(sleeve.market_id, symbol, MINUTE_TIMEFRAME, fresh, _tape(sleeve))
    return (len(fresh) if written is not None else 0), gaps, failed


def _symbol_gaps(
    symbol: str,
    bars: list[Bar],
    *,
    previous: datetime | None,
    floor: datetime | None,
) -> list[dict[str, Any]]:
    stamps: list[datetime] = []
    anchor = previous
    if floor is not None and (anchor is None or _minute(anchor) < floor):
        anchor = floor
    if anchor is not None:
        stamps.append(anchor)
    stamps.extend(bar_ts(bar) for bar in bars)
    return _gap_rows(symbol, stamps)


def _progress(on_progress: ProgressFn | None, text: str) -> None:
    if on_progress is None:
        return
    detail = str(text or "").strip()
    if detail:
        on_progress(detail)


def _cached_session_days(
    cache: RealtimeCache,
    market_id: str,
    symbol: str,
    sleeve_id: str,
) -> set[date]:
    packed = cache.load(market_id, symbol, MINUTE_TIMEFRAME) or {}
    days: set[date] = set()
    for bar in packed.get("bars") or []:
        days.add(_session_day(bar_ts(bar), sleeve_id))
    return days


def _range_start_day(
    floor: datetime | None,
    previous: datetime | None,
    cutoff: datetime,
    sleeve_id: str,
) -> date:
    if floor is not None:
        return _session_day(floor, sleeve_id)
    if previous is not None:
        return _session_day(previous, sleeve_id)
    return _session_day(cutoff, sleeve_id)


def _weekday_range(start: date, stop: date) -> list[date]:
    if stop < start:
        return []
    out: list[date] = []
    cur = start
    while cur <= stop:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def _session_day_ready(day: date, cutoff: datetime, sleeve_id: str) -> bool:
    """这一天是否该有已收完的分钟可要约。未开盘当日、休市不要约。"""

    if day.weekday() >= 5:
        return False
    if sleeve_id in {"us_equity", "us_equity_short"} and is_us_equity_holiday(day):
        return False
    stop = _session_day(cutoff, sleeve_id)
    if day > stop:
        return False
    if day < stop:
        return True
    # 截止日当天：至少开盘后第一根已收完，才要约这一天。
    session_start = _session_day_start(day, sleeve_id)
    return _minute(cutoff) >= _minute(session_start)


def _session_day(ts: datetime, sleeve_id: str) -> date:
    moment = _minute(ts)
    if sleeve_id == "crypto_spot":
        return moment.date()
    return moment.astimezone(NYSE_TZ).date()


def _session_day_start(day: date, sleeve_id: str) -> datetime:
    """该交易日要约窗口的下限。美股/期货用美东开盘；加密用 UTC 零点。"""

    if sleeve_id == "crypto_spot":
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return datetime(day.year, day.month, day.day, 9, 30, tzinfo=NYSE_TZ)


def _day_pull_end(day: date, cutoff: datetime, sleeve_id: str) -> datetime:
    if day < _session_day(cutoff, sleeve_id):
        return datetime(day.year, day.month, day.day, 16, 0, tzinfo=NYSE_TZ)
    return cutoff


def _day_gap_row(symbol: str, day: date, day_end: datetime) -> dict[str, Any]:
    first = datetime(day.year, day.month, day.day, 0, 0, tzinfo=NYSE_TZ).astimezone(timezone.utc)
    last = _minute(day_end)
    span = max(1, int((last - first).total_seconds() // 60))
    return {
        "symbol": symbol,
        "ts": first.isoformat(),
        "through": last.isoformat(),
        "n": span,
    }


def _day_fail_row(symbol: str, day: date, reason: str) -> dict[str, str]:
    return {"symbol": symbol, "reason": reason, "day": day.isoformat()}


def _visible_at(
    quotes: list[dict[str, Any]],
    bars_map: dict[str, list[Bar]],
    edge: datetime,
) -> tuple[list[dict[str, Any]], dict[str, list[Bar]]]:
    """只留下不晚于 edge 的研究 K 线。更晚的一根不参加选股。"""

    tapes = {str(row.get("symbol") or ""): str(row.get("tape") or "") for row in quotes}
    kept: dict[str, list[Bar]] = {}
    rebuilt: list[dict[str, Any]] = []
    for symbol, bars in bars_map.items():
        visible = [bar for bar in bars if bar_ts(bar) <= edge]
        if not visible:
            continue
        kept[symbol] = visible
        rebuilt.append(
            {
                "symbol": symbol,
                "last": float(visible[-1].close),
                "tape": tapes.get(symbol, ""),
                "change_pct": 0.0,
            }
        )
    return rebuilt, kept


def _research_inputs(
    sleeve: Sleeve,
    data_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, list[Bar]]]:
    """这个因子在这条资产线上的研究档案。不是默认关注，也不是挖因子宽样本。"""

    timeframe = quote_timeframe(sleeve.id)
    if sleeve.id == "us_equity":
        cache: dict[str, dict[str, Any] | None] = {}
        bars_map = bars_for_picking(sleeve.id, data_dir, primary=sleeve.symbol, tape_cache=cache)
        tapes = {symbol: str((cache.get(symbol) or {}).get("tape") or "") for symbol in bars_map}
    else:
        archive = read_research_archive(data_dir, sleeve.market_id, sleeve.symbol, timeframe)
        primary = list(archive.get("bars") or []) if archive.get("state") == "ok" else None
        bars_map = bars_for_picking(
            sleeve.id,
            data_dir,
            primary=sleeve.symbol,
            primary_bars=primary,
        )
        tapes = {sleeve.symbol: str(archive.get("tape") or "")}
    quotes: list[dict[str, Any]] = []
    for symbol, bars in bars_map.items():
        if not bars:
            continue
        quotes.append(
            {
                "symbol": symbol,
                "last": float(bars[-1].close),
                "tape": tapes.get(symbol) or "",
                "change_pct": 0.0,
            }
        )
    return quotes, {symbol: list(bars) for symbol, bars in bars_map.items() if bars}


def _closed_bars(bars: list[Bar], cutoff: datetime) -> list[Bar]:
    kept: list[Bar] = []
    seen: set[str] = set()
    for bar in sorted(bars, key=bar_ts):
        ts = bar_ts(bar).astimezone(timezone.utc)
        if ts > cutoff:
            continue
        key = ts.isoformat()
        if key in seen:
            continue
        seen.add(key)
        kept.append(bar)
    return kept


def _after(bars: list[Bar], previous: datetime | None) -> list[Bar]:
    if previous is None:
        return list(bars)
    if previous.tzinfo is None:
        edge = previous.replace(tzinfo=timezone.utc)
    else:
        edge = previous.astimezone(timezone.utc)
    return [bar for bar in bars if bar_ts(bar).astimezone(timezone.utc) > edge]


def _gap_rows(symbol: str, stamps: list[datetime]) -> list[dict[str, Any]]:
    marks = sorted({_minute(ts) for ts in stamps})
    rows: list[dict[str, Any]] = []
    for left, right in zip(marks, marks[1:]):
        missing_n = int((right - left).total_seconds() // 60) - 1
        if missing_n <= 0:
            continue
        first = left + timedelta(minutes=1)
        if missing_n > 24 * 60:
            last = right - timedelta(minutes=1)
            rows.append(
                {
                    "symbol": symbol,
                    "ts": first.isoformat(),
                    "through": last.isoformat(),
                    "n": missing_n,
                }
            )
            continue
        for offset in range(missing_n):
            rows.append({"symbol": symbol, "ts": (first + timedelta(minutes=offset)).isoformat()})
    return rows


def _remote_fetch(
    sleeve: Sleeve,
    data_dir: Path,
    host: str,
    port: int,
    client_id: int,
) -> tuple[MinuteFetch, Callable[[], None]]:
    if sleeve.id == "crypto_spot":
        from pulsar.markets.remote import fetch_binance_klines

        def _crypto(symbol: str, *, timeframe: str, since: datetime | None, end: datetime) -> list[Bar]:
            return fetch_binance_klines(
                symbol,
                timeframe=timeframe,
                since=since,
                end=end,
                limit=1000,
            )

        return _crypto, lambda: None

    from pulsar.markets import remote as remote_mod

    asset = "us_future" if sleeve.id == "us_future" else "us_equity"
    # 分钟历史默认 8s 太短会 worker timed out；同一任务内优先复用连接。
    timeout = max(remote_mod.ibkr_pull_timeout(500), 45.0)
    client_box: dict[str, Any] = {"client": None, "skip": False, "n": 0}

    def _close() -> None:
        client = client_box.get("client")
        client_box["client"] = None
        if client is not None:
            client.close()

    def _fetch(symbol: str, *, timeframe: str, since: datetime | None, end: datetime) -> list[Bar]:
        # 测试若替换了 fetch_ibkr_bars，走替换后的函数，不要先去连 TWS。
        pull = remote_mod.fetch_ibkr_bars
        if getattr(pull, "__name__", "") != "fetch_ibkr_bars":
            return pull(
                symbol,
                asset,
                host,
                port,
                client_id,
                timeframe=timeframe,
                since=since,
                end=end,
                limit=500,
                timeout=timeout,
                data_dir=data_dir,
            )
        if client_box["client"] is None and not client_box["skip"]:
            try:
                client_box["client"] = remote_mod.IbkrHistoryClient(
                    host,
                    port,
                    client_id,
                    timeout=timeout,
                    pause_s=_DAY_PULL_PAUSE_S,
                ).__enter__()
            except Exception:  # noqa: BLE001
                client_box["skip"] = True
        client = client_box.get("client")
        if client is not None:
            return client.fetch(
                symbol,
                asset,
                timeframe=timeframe,
                since=since,
                end=end,
                limit=500,
                data_dir=data_dir,
            )
        if client_box["n"] > 0:
            time.sleep(_DAY_PULL_PAUSE_S)
        client_box["n"] += 1
        return pull(
            symbol,
            asset,
            host,
            port,
            client_id,
            timeframe=timeframe,
            since=since,
            end=end,
            limit=500,
            timeout=timeout,
            data_dir=data_dir,
        )

    return _fetch, _close


def _merge_gaps(prior: list[Any], extra: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in list(prior) + list(extra):
        if not isinstance(row, dict):
            continue
        item = {
            "symbol": str(row.get("symbol") or ""),
            "ts": str(row.get("ts") or ""),
        }
        if row.get("through"):
            item["through"] = str(row.get("through"))
        if row.get("n"):
            item["n"] = int(row["n"])
        key = (item["symbol"], item["ts"], str(item.get("through") or ""))
        if not item["symbol"] or not item["ts"] or key in seen:
            continue
        seen.add(key)
        merged.append(item)
    return merged


def _sleeve(sleeve_id: str) -> Sleeve | None:
    return SLEEVE_BY_ID.get(sleeve_id) or resolve_sleeve(sleeve_id)


def _pull_names(
    picked: list[str],
    orders: list[dict[str, Any]] | None,
    factor_id: str,
    sleeve_id: str,
) -> list[str]:
    """选中的继续拉。没选中但这个因子在这条资产线上还有仓的，也拉到平完。"""

    names = _names(picked)
    have = set(names)
    for name in _held_names(orders, factor_id, sleeve_id):
        if name in have:
            continue
        names.append(name)
        have.add(name)
    return names


def _held_names(
    orders: list[dict[str, Any]] | None,
    factor_id: str,
    sleeve_id: str,
) -> list[str]:
    wanted_factor = str(factor_id or "")
    wanted_sleeve = str(sleeve_id or "")
    mine = [
        row
        for row in orders or []
        if isinstance(row, dict)
        and str(row.get("factor_id") or "") == wanted_factor
        and str(row.get("sleeve_id") or "") == wanted_sleeve
    ]
    nets = net_qty_by_symbol(mine)
    still_open = [symbol for symbol, qty in nets.items() if abs(float(qty)) >= 1e-12]
    return _names(still_open)


def _names(symbols: list[str]) -> list[str]:
    """名单符号。连字符类股保留 BRK-B；BRKB 收成 BRK-B，和短缓存、研究档案对齐。"""

    from pulsar.research.universe.membership import listing_symbol_for

    out: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        name = listing_symbol_for(str(raw or ""))
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def _tape(sleeve: Sleeve) -> str:
    if sleeve.id == "crypto_spot":
        return "binance_public"
    return "ibkr"


def _minute(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        moment = ts.replace(tzinfo=timezone.utc)
    else:
        moment = ts.astimezone(timezone.utc)
    return moment.replace(second=0, microsecond=0)


def _fail(reason: str, factor_id: str, sleeve_id: str) -> dict[str, Any]:
    return {
        "ok": False,
        "reason": reason,
        "factor_id": factor_id,
        "sleeve_id": sleeve_id,
        "timeframe": MINUTE_TIMEFRAME,
        "symbols": [],
        "gaps": [],
        "failed": [],
        "orders": False,
        "wrote_research": False,
    }


def _fail_reason(exc: BaseException, *, day: date | None = None) -> str:
    raw = str(exc).strip()
    lowered = raw.lower()
    if "pacing" in lowered:
        tip = "盈透限流"
    elif "timed out" in lowered or "timeout" in lowered:
        tip = "盈透要约超时"
    elif "empty history" in lowered:
        tip = "盈透返回空历史"
    else:
        tip = raw[:120] or "通道没拉到"
    if day is not None:
        return f"{tip}（{day.isoformat()}）"
    return tip


def _screen_path(data_dir: Path, sleeve_id: str, factor_id: str) -> Path:
    return data_dir / "realtime" / "minute_screens" / _safe(sleeve_id) / f"{_safe(factor_id)}.json"


def _safe(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(text or ""))
    return cleaned or "_"


def _read_record(data_dir: Path, sleeve_id: str, factor_id: str) -> dict[str, Any] | None:
    path = _screen_path(data_dir, sleeve_id, factor_id)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("timeframe") != MINUTE_TIMEFRAME:
        return None
    return payload


def _write_record(data_dir: Path, payload: dict[str, Any]) -> None:
    path = _screen_path(data_dir, str(payload["sleeve_id"]), str(payload["factor_id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
