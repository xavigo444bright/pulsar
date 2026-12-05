"""初筛名单，以及这份名单上已经收完的 1 分钟 K 线。

名单按 (因子, 资产线) 分开，用研究档案上的选股算出来。
分钟 K 线只追加进现有短缓存。缺的分钟只记缺口。不成交。
不改关注名单的小时订阅。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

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
_LOCK = threading.Lock()
MinuteFetch = Callable[..., list[Bar] | None]


def last_closed_minute(now: datetime | None = None) -> datetime:
    """已经走完的最后一分钟。这一分钟的起点还在走，不能写入。"""

    moment = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    floored = moment.replace(second=0, microsecond=0)
    return floored - timedelta(minutes=1)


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
    host: str = "127.0.0.1",
    port: int = 7497,
    client_id: int = 1,
) -> dict[str, Any]:
    """只为这份初筛名单追加已经收完的 1 分钟。还在走的不写。缺的记缺口。"""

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
    cutoff = last_closed_minute(moment)
    parsed_since = parse_ts(since)
    floor = _minute(parsed_since) if parsed_since is not None else None
    cache = RealtimeCache(root)
    caller = fetch if fetch is not None else _remote_fetch(sleeve, root, host, port, client_id)
    appended: dict[str, int] = {}
    gaps: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for symbol in names:
        previous = cache.last_ts(sleeve.market_id, symbol, MINUTE_TIMEFRAME)
        fetch_since = previous
        if floor is not None and (fetch_since is None or _minute(fetch_since) < floor):
            fetch_since = floor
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
        stamps: list[datetime] = []
        anchor = previous
        if floor is not None and (anchor is None or _minute(anchor) < floor):
            anchor = floor
        if anchor is not None:
            stamps.append(anchor)
        stamps.extend(bar_ts(bar) for bar in closed)
        gaps.extend(_gap_rows(symbol, stamps))
        fresh = _after(closed, previous)
        if not fresh:
            continue
        written = cache.append(sleeve.market_id, symbol, MINUTE_TIMEFRAME, fresh, _tape(sleeve))
        if written is not None:
            appended[symbol] = len(fresh)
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
) -> MinuteFetch:
    def _fetch(symbol: str, *, timeframe: str, since: datetime | None, end: datetime) -> list[Bar]:
        if sleeve.id == "crypto_spot":
            from pulsar.markets.remote import fetch_binance_klines

            return fetch_binance_klines(
                symbol,
                timeframe=timeframe,
                since=since,
                end=end,
                limit=1000,
            )
        from pulsar.markets.remote import fetch_ibkr_bars

        asset = "us_future" if sleeve.id == "us_future" else "us_equity"
        return fetch_ibkr_bars(
            symbol,
            asset,
            host,
            port,
            client_id,
            timeframe=timeframe,
            since=since,
            end=end,
            limit=500,
            data_dir=data_dir,
        )

    return _fetch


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
    out: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        name = "".join(ch for ch in str(raw or "").upper() if ch.isalnum())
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


def _fail_reason(exc: BaseException) -> str:
    text = str(exc).strip()
    return text[:180] or "通道没拉到"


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
