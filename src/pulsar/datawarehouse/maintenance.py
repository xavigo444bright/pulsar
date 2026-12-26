"""只读数仓巡检、overlay 状态核对与离线行情续写。

只整理本地研究档覆盖日期和 overlay.json 成员状态；绝不修改只追加的
gaps.jsonl 与 extend_gaps.jsonl 原文，不开主网，不下单，不触发策略晋升。
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from pulsar.config import get_settings
from pulsar.datawarehouse.facade import (
    _gap_log,
    _is_iso_day,
    _overlay_states,
    _symbol_latest_days,
    sleeve_vwap_coverage,
    tape_coverage,
)
from pulsar.datawarehouse.side import SIDE_ROOT, is_deprecated_archive
from pulsar.markets.qualify import read_research_archive
from pulsar.markets.remote import (
    fetch_binance_klines,
    fetch_ibkr_bars,
    ibkr_pull_timeout,
    ping_binance,
    ping_ibkr,
)
from pulsar.markets.synthetic import positive_finite_float, vwap_coverage_summary
from pulsar.markets.tapes import TapeStore, merge_bars
from pulsar.ports.market import Bar
from pulsar.research.history_gate import bar_day
from pulsar.research.second_sandbox import as_of_upper_bound, bar_ts
from pulsar.research.universe.store import (
    OVERLAY_NAME,
    _load_overlay,
    _write_overlay,
    known_members,
    resolve_data_dir,
    settle_overlay_status,
)
from pulsar.research.universe.tws_status import TWS_ABANDONED
from pulsar.sleeves import SLEEVES, SLEEVE_BY_ID, quote_timeframe

_VALID_SYNC_SLEEVES = frozenset({"all", "crypto_spot", "us_equity", "us_future"})


def _candidate_symbols_for_member(
    instrument_id: str,
    row: dict[str, Any],
    known_member: dict[str, Any] | None,
    gap_symbols_by_id: dict[str, list[str]],
) -> list[str]:
    candidates: list[str] = []

    def _add(raw: object) -> None:
        sym = str(raw or "").strip().upper()
        if sym and sym not in candidates:
            candidates.append(sym)

    if known_member is not None:
        _add(known_member.get("current_symbol"))
        for ticker in known_member.get("tickers") or ():
            if isinstance(ticker, dict):
                _add(ticker.get("symbol"))
                _add(ticker.get("ibkr_symbol"))
    _add(row.get("symbol"))
    _add(row.get("ibkr_symbol"))
    for sym in gap_symbols_by_id.get(instrument_id, ()):
        _add(sym)
    if instrument_id.startswith("us."):
        _add(instrument_id[3:])
    return candidates


def _has_valid_research_daily(
    root: Path,
    symbol: str,
    latest_day: str,
    sym_days: dict[str, str],
) -> bool:
    day = sym_days.get(symbol)
    if not day or day < latest_day:
        return False
    archive = read_research_archive(root, "ibkr_equity", symbol, "1d")
    if archive.get("state") != "ok":
        return False
    as_of_day = str(archive.get("as_of") or "")[:10]
    return bool(_is_iso_day(as_of_day) and as_of_day >= latest_day)


def _reconcile_us_equity_overlay(
    root: Path,
    gap_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """核对 overlay.json：只把本地已有最新有效日线的 gap 成员改为 ok，不改 gaps.jsonl。"""

    overlay_path = root / "universe" / "us_equity" / OVERLAY_NAME
    if not overlay_path.is_file():
        return {
            "ran": False,
            "settled_dropped": 0,
            "settled_rewritten": False,
            "updated_n": 0,
            "updated_ids": [],
            "updated": [],
        }
    settled = settle_overlay_status(root)
    sym_days, latest_day = _symbol_latest_days("us_equity", root)
    updated: list[dict[str, str]] = []
    if latest_day is not None:
        overlay = _load_overlay(root)
        members = list(overlay.get("members") or [])
        known_by_id = {
            str(item.get("instrument_id") or "").strip(): item
            for item in known_members(sleeve_id="us_equity", data_dir=root)
            if isinstance(item, dict) and item.get("instrument_id")
        }
        gap_symbols_by_id: dict[str, list[str]] = {}
        for item in gap_rows:
            iid = str(item.get("instrument_id") or "").strip()
            sym = str(item.get("symbol") or "").strip().upper()
            if iid and sym:
                bucket = gap_symbols_by_id.setdefault(iid, [])
                if sym not in bucket:
                    bucket.append(sym)
        changed = False
        for row in members:
            if not isinstance(row, dict):
                continue
            iid = str(row.get("instrument_id") or "").strip()
            if not iid or iid in TWS_ABANDONED:
                continue
            status = str(row.get("tws_history") or "").strip()
            if status != "gap" and not status.endswith("_gap"):
                continue
            candidates = _candidate_symbols_for_member(
                iid,
                row,
                known_by_id.get(iid),
                gap_symbols_by_id,
            )
            matched = next(
                (sym for sym in candidates if _has_valid_research_daily(root, sym, latest_day, sym_days)),
                None,
            )
            if matched is None:
                continue
            row["tws_history"] = "ok"
            changed = True
            updated.append({"instrument_id": iid, "symbol": matched, "as_of": sym_days[matched]})
        if changed:
            overlay["members"] = members
            _write_overlay(root, overlay)
    return {
        "ran": True,
        "settled_dropped": int(settled.get("dropped") or 0),
        "settled_rewritten": bool(settled.get("rewritten")),
        "updated_n": len(updated),
        "updated_ids": [item["instrument_id"] for item in updated],
        "updated": updated,
    }


def _last_gap_day(gap_rows: list[dict[str, Any]]) -> str | None:
    latest: str | None = None
    for row in gap_rows:
        stamp = str(row.get("as_of") or "")[:10]
        if _is_iso_day(stamp) and (latest is None or stamp > latest):
            latest = stamp
    return latest


def _overlay_status_counts(
    sleeve_id: str,
    root: Path | None,
    overlay_list: list[dict[str, Any]],
) -> dict[str, Any]:
    by_state = {str(item["state"]): int(item["n"]) for item in overlay_list if item.get("state")}
    if sleeve_id != "us_equity":
        return {
            "total": 0,
            "ok": 0,
            "gap": 0,
            "abandoned": 0,
            "unavailable": 0,
            "by_status": {},
            "by_state": by_state,
        }
    by_id: dict[str, str] = {}
    if root is not None:
        overlay_path = root / "universe" / "us_equity" / OVERLAY_NAME
        if overlay_path.is_file():
            for row in _load_overlay(root).get("members") or []:
                if not isinstance(row, dict):
                    continue
                iid = str(row.get("instrument_id") or "").strip()
                status = str(row.get("tws_history") or "").strip()
                if iid and status:
                    by_id[iid] = status
    for iid, info in TWS_ABANDONED.items():
        status = str(info.get("tws_history") or "").strip()
        if status:
            by_id[iid] = status
    by_status: dict[str, int] = {}
    for status in by_id.values():
        by_status[status] = by_status.get(status, 0) + 1
    return {
        "total": len(by_id),
        "ok": by_status.get("ok", 0),
        "gap": sum(n for key, n in by_status.items() if key == "gap" or key.endswith("_gap")),
        "abandoned": sum(n for key, n in by_status.items() if "abandon" in key),
        "unavailable": sum(
            n
            for key, n in by_status.items()
            if key in {"tws_history_unavailable", "tws_wrong_contract"} or "unavailable" in key
        ),
        "by_status": by_status,
        "by_state": by_state,
    }


def audit_warehouse(
    data_dir: Path | None = None,
    *,
    reconcile_overlay: bool = False,
) -> dict[str, Any]:
    """扫描三条资产线本地研究档最新日期、缺口日志、overlay 计数与人工排除合约。"""

    root = resolve_data_dir(data_dir)
    reconcile: dict[str, Any] = {
        "ran": False,
        "settled_dropped": 0,
        "settled_rewritten": False,
        "updated_n": 0,
        "updated_ids": [],
        "updated": [],
    }
    if reconcile_overlay and root is not None:
        reconcile = _reconcile_us_equity_overlay(root, _gap_log("us_equity", root))

    sleeves_out: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        cov = tape_coverage(sleeve.id, data_dir=root, live_pull=False)
        _, sleeve_latest = _symbol_latest_days(sleeve.id, root)
        gap_rows = _gap_log(sleeve.id, root)
        overlay_list = _overlay_states(sleeve.id, root)
        vwap_cov = cov.get("vwap_coverage") or sleeve_vwap_coverage(root, sleeve.id)
        total_vwap_bars = int(vwap_cov.get("total_bars") or 0)
        native_vwap_bars = int(vwap_cov.get("native_bars") or 0)
        vwap_needs_backfill = bool(total_vwap_bars > 0 and native_vwap_bars < total_vwap_bars)
        vwap_status = (
            "empty"
            if total_vwap_bars == 0
            else ("needs_backfill" if vwap_needs_backfill else "complete")
        )
        sleeves_out.append(
            {
                "sleeve_id": sleeve.id,
                "label": sleeve.label_zh,
                "timeframe": quote_timeframe(sleeve.id),
                "covered_n": int(cov.get("covered_n") or 0),
                "data_latest_as_of": sleeve_latest,
                "last_gap_as_of": _last_gap_day(gap_rows),
                "gap_log_n": len(gap_rows),
                "overlay": overlay_list,
                "overlay_counts": _overlay_status_counts(sleeve.id, root, overlay_list),
                "vwap_coverage": vwap_cov,
                "vwap_needs_backfill": vwap_needs_backfill,
                "vwap_status": vwap_status,
            }
        )

    abandoned = [
        {
            "instrument_id": iid,
            "symbol": str(info.get("symbol") or ""),
            "reason": str(info.get("reason") or ""),
            "tws_history": str(info.get("tws_history") or ""),
            "detail": str(info.get("detail") or ""),
        }
        for iid, info in sorted(TWS_ABANDONED.items())
    ]
    parts = [
        f"{row['label']} {row['covered_n']} 只（数据最新到 {row['data_latest_as_of'] or '—'}）"
        for row in sleeves_out
    ]
    return {
        "ok": True,
        "kind": "warehouse_audit",
        "data_dir": str(root) if root is not None else None,
        "live_enabled": False,
        "reconcile_overlay": bool(reconcile_overlay),
        "reconcile": reconcile,
        "sleeves": sleeves_out,
        "vwap_needs_backfill_sleeves": [
            row["sleeve_id"] for row in sleeves_out if row["vwap_needs_backfill"]
        ],
        "abandoned_contracts": abandoned,
        "abandoned_n": len(abandoned),
        "reply": "数仓巡检：" + "；".join(parts) + "。",
    }


def sync_warehouse(
    settings: Any = None,
    *,
    sleeve: str = "all",
    limit: int | None = None,
    reconcile_overlay: bool = True,
) -> dict[str, Any]:
    """离线调用现有增量续写流程，不打开主网、不下单、不触发策略晋升。"""

    cfg = settings if settings is not None else get_settings()
    root = resolve_data_dir(getattr(cfg, "pulsar_data_dir", None))
    target = str(sleeve or "all").strip().lower()
    if target not in _VALID_SYNC_SLEEVES:
        return {
            "ok": False,
            "kind": "warehouse_sync",
            "reason": "unknown_sleeve",
            "sleeve": target,
            "limit": limit,
            "reconcile_overlay": bool(reconcile_overlay),
            "data_dir": str(root) if root is not None else None,
            "live_enabled": False,
            "promoted": False,
            "paper_fills": [],
            "results": {},
            "audit": None,
            "reply": f"未知资产线：{target}。可选 all、crypto_spot、us_equity、us_future。",
        }

    eff_limit = int(limit) if limit is not None and int(limit) > 0 else None
    host = str(getattr(cfg, "ibkr_host", "127.0.0.1"))
    port = int(getattr(cfg, "ibkr_port", 7497))
    client_id = int(getattr(cfg, "ibkr_client_id", 1))

    from pulsar.markets.equity_daily_extend import extend_us_equity_daily
    from pulsar.markets.sleeve_tape_extend import extend_btcusdt_hourly, extend_mes_daily

    results: dict[str, dict[str, Any]] = {}
    if target in {"all", "crypto_spot"}:
        results["crypto_spot"] = extend_btcusdt_hourly(root, freeze=True)
    if target in {"all", "us_equity"}:
        results["us_equity"] = extend_us_equity_daily(
            root,
            host=host,
            port=port,
            client_id=client_id,
            limit=eff_limit,
            freeze=True,
        )
    if target in {"all", "us_future"}:
        results["us_future"] = extend_mes_daily(
            root,
            host=host,
            port=port,
            client_id=client_id + 1,
            freeze=True,
        )

    audit = audit_warehouse(root, reconcile_overlay=reconcile_overlay)
    return {
        "ok": all(bool(item.get("ok")) for item in results.values()),
        "kind": "warehouse_sync",
        "sleeve": target,
        "limit": eff_limit,
        "reconcile_overlay": bool(reconcile_overlay),
        "data_dir": str(root) if root is not None else None,
        "live_enabled": False,
        "promoted": False,
        "paper_fills": [],
        "results": results,
        "audit": audit,
        "reply": audit["reply"],
    }


def _normalize_symbols_arg(symbols: Sequence[str] | str | None) -> list[str]:
    if symbols is None:
        return []
    raw_items: list[str]
    if isinstance(symbols, str):
        raw_items = symbols.split(",")
    else:
        raw_items = [str(item) for item in symbols]
    out: list[str] = []
    for raw in raw_items:
        name = str(raw or "").strip().upper()
        if name and name not in out:
            out.append(name)
    return out


def _discover_local_symbols(root: Path, sleeve_id: str, timeframe: str) -> list[str]:
    sleeve = SLEEVE_BY_ID[sleeve_id]
    cov = tape_coverage(sleeve_id, data_dir=root, live_pull=False)
    names = list(cov.get("names") or [])
    ordered: list[str] = []
    primary = str(sleeve.symbol or "").strip().upper()
    if primary in names:
        ordered.append(primary)
    for sym in names:
        if sym not in ordered:
            ordered.append(sym)
    side_dir = root.joinpath(*SIDE_ROOT) / sleeve_id
    if side_dir.is_dir() and not is_deprecated_archive(side_dir):
        token = f"_{timeframe}_"
        for path in sorted(side_dir.glob("*.json")):
            if not path.is_file() or is_deprecated_archive(path):
                continue
            stem = path.stem
            if token in stem:
                sym = stem.split(token, 1)[0].strip().upper()
                if sym and sym not in ordered:
                    ordered.append(sym)
    return ordered


def _append_backfill_gap(
    root: Path,
    sleeve_id: str,
    symbol: str,
    reason: str,
    detail: str,
    as_of: str,
) -> None:
    folder = root / "universe" / sleeve_id
    folder.mkdir(parents=True, exist_ok=True)
    filename = "gaps.jsonl" if sleeve_id == "us_equity" else "extend_gaps.jsonl"
    row = {
        "symbol": symbol,
        "reason": reason,
        "detail": (detail or "")[:240],
        "as_of": as_of,
    }
    with (folder / filename).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _invoke_injected_fetch(
    fetch_bars: Any,
    *,
    sleeve_id: str,
    asset: str,
    symbol: str,
    timeframe: str,
    since: date | datetime,
    end: date | datetime,
    limit: int,
    host: str,
    port: int,
    client_id: int,
    data_dir: Path,
    as_of: datetime | None,
) -> list[Bar]:
    sig = inspect.signature(fetch_bars)
    params = sig.parameters
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    all_kwargs: dict[str, Any] = {
        "symbol": symbol,
        "sleeve_id": sleeve_id,
        "asset": asset,
        "timeframe": timeframe,
        "since": since,
        "end": end,
        "start": since,
        "limit": limit,
        "host": host,
        "port": port,
        "client_id": client_id,
        "data_dir": data_dir,
        "as_of": as_of,
    }
    if has_var_kw:
        return list(fetch_bars(**all_kwargs) or [])
    bound_kwargs = {k: v for k, v in all_kwargs.items() if k in params}
    if bound_kwargs:
        return list(fetch_bars(**bound_kwargs) or [])
    return list(fetch_bars(symbol, timeframe, since, end) or [])


def _fetch_binance_window(
    symbol: str,
    timeframe: str,
    since: datetime,
    end: datetime,
    limit: int,
) -> list[Bar]:
    collected: list[Bar] = []
    cursor = since
    for _ in range(16):
        batch = fetch_binance_klines(
            symbol,
            timeframe=timeframe,
            limit=min(1000, max(limit, 1)),
            since=cursor,
            end=end,
        )
        if not batch:
            break
        if collected:
            last_seen = bar_ts(collected[-1])
            batch = [bar for bar in batch if bar_ts(bar) > last_seen]
        if not batch:
            break
        collected.extend(batch)
        next_cursor = bar_ts(batch[-1])
        if next_cursor >= end or len(batch) < 1000:
            break
        cursor = next_cursor
    return collected


def _align_incoming_vwap(
    scope: list[Bar],
    incoming: list[Bar],
    *,
    is_daily: bool,
) -> list[Bar]:
    by_utc: dict[datetime, Bar] = {bar_ts(bar): bar for bar in scope}
    by_day: dict[date, Bar] = {}
    if is_daily:
        for bar in scope:
            day = bar_day(bar)
            if day is not None:
                by_day[day] = bar
    aligned: list[Bar] = []
    for bar in incoming:
        target = by_utc.get(bar_ts(bar))
        if target is None and is_daily:
            day = bar_day(bar)
            if day is not None:
                target = by_day.get(day)
        if target is None:
            continue
        inc_vwap = positive_finite_float(getattr(bar, "vwap", None))
        inc_turnover = positive_finite_float(getattr(bar, "turnover", None))
        if inc_vwap is None and inc_turnover is None:
            continue
        aligned.append(
            target.model_copy(
                update={
                    "vwap": inc_vwap,
                    "turnover": inc_turnover,
                }
            )
        )
    return aligned


def backfill_vwap(
    data_dir: Path | str | None,
    settings: Any = None,
    *,
    sleeve_id: str,
    symbols: Sequence[str] | str | None = None,
    limit_symbols: int = 20,
    fetch_bars: Any | None = None,
    as_of: date | datetime | str | None = None,
) -> dict[str, Any]:
    """纯行情通道离线回补本地研究档缺失的原生 VWAP / 成交额。

    绝不修改既有 OHLCV、绝不编造价格、绝不下订单、绝不开主网、绝不触发策略晋升。
    """

    sid = str(sleeve_id or "").strip()
    sleeve = SLEEVE_BY_ID.get(sid)
    if sleeve is None:
        return {
            "ok": False,
            "kind": "vwap_backfill",
            "reason": "unknown_sleeve",
            "sleeve_id": sid,
            "live_enabled": False,
            "promoted": False,
            "paper_fills": [],
            "updated": [],
            "skipped_complete": [],
            "skipped_missing": [],
            "errors": [{"symbol": None, "reason": "unknown_sleeve", "error": f"未知资产线：{sid}"}],
            "reply": f"未知资产线：{sid}。可选 crypto_spot、us_equity、us_future。",
        }

    cfg = settings if settings is not None else get_settings()
    root = resolve_data_dir(
        Path(data_dir) if data_dir is not None else getattr(cfg, "pulsar_data_dir", None)
    )
    if root is None:
        return {
            "ok": False,
            "kind": "vwap_backfill",
            "reason": "missing_data_dir",
            "sleeve_id": sleeve.id,
            "live_enabled": False,
            "promoted": False,
            "paper_fills": [],
            "updated": [],
            "skipped_complete": [],
            "skipped_missing": [],
            "errors": [{"symbol": None, "reason": "missing_data_dir", "error": "缺少数据目录"}],
            "reply": "缺少本机数据目录，无法执行原生 VWAP 回补。",
        }

    timeframe = quote_timeframe(sleeve.id)
    is_daily = timeframe == "1d"
    live_tape = "binance_public" if sleeve.id == "crypto_spot" else "ibkr"
    host = str(getattr(cfg, "ibkr_host", "127.0.0.1"))
    port = int(getattr(cfg, "ibkr_port", 7497))
    client_id = int(getattr(cfg, "ibkr_client_id", 1))
    as_of_bound = as_of_upper_bound(as_of)

    explicit = _normalize_symbols_arg(symbols)
    target_symbols = explicit if explicit else _discover_local_symbols(root, sleeve.id, timeframe)
    if limit_symbols is not None:
        cap = max(1, int(limit_symbols))
        target_symbols = target_symbols[:cap]

    before_sleeve_cov = sleeve_vwap_coverage(root, sleeve.id)
    store = TapeStore(root, sleeve.market_id)

    channel_checked = False
    channel_ok = True
    channel_down_reason = "binance_unavailable" if sleeve.id == "crypto_spot" else "tws_unavailable"
    channel_down_error = ""

    updated: list[dict[str, Any]] = []
    skipped_complete: list[str] = []
    skipped_missing: list[str] = []
    errors: list[dict[str, Any]] = []

    for sym in target_symbols:
        loaded = store.load(sym, timeframe)
        if not loaded or not loaded.get("bars"):
            skipped_missing.append(sym)
            continue
        existing = list(loaded["bars"])
        scope = (
            [b for b in existing if bar_ts(b) <= as_of_bound]
            if as_of_bound is not None
            else list(existing)
        )
        if not scope:
            skipped_missing.append(sym)
            continue
        before_scope_cov = vwap_coverage_summary(scope)
        if (
            before_scope_cov["total_bars"] > 0
            and before_scope_cov["native_bars"] >= before_scope_cov["total_bars"]
        ):
            skipped_complete.append(sym)
            continue

        missing_bars = [b for b in scope if positive_finite_float(b.vwap) is None]
        span_start = bar_ts(missing_bars[0])
        span_end = bar_ts(missing_bars[-1])
        as_of_tag = span_end.date().isoformat()

        if fetch_bars is None and not channel_checked:
            channel_checked = True
            try:
                probe = (
                    ping_binance()
                    if sleeve.id == "crypto_spot"
                    else ping_ibkr(host, port, client_id, timeout=6.0)
                )
                channel_ok = bool(probe.get("ok"))
                if not channel_ok:
                    channel_down_error = str(probe.get("error") or channel_down_reason)[:180]
            except Exception as exc:  # noqa: BLE001
                channel_ok = False
                channel_down_error = str(exc)[:180]

        if fetch_bars is None and not channel_ok:
            _append_backfill_gap(
                root,
                sleeve.id,
                sym,
                channel_down_reason,
                channel_down_error or channel_down_reason,
                as_of_tag,
            )
            errors.append(
                {
                    "symbol": sym,
                    "reason": channel_down_reason,
                    "error": channel_down_error or channel_down_reason,
                }
            )
            continue

        if is_daily:
            first_day = bar_day(missing_bars[0]) or span_start.date()
            last_day = bar_day(missing_bars[-1]) or span_end.date()
            fetch_since: date | datetime = first_day - timedelta(days=1)
            fetch_end: date | datetime = last_day
            fetch_limit = max(len(scope), 1) + 10
        else:
            fetch_since = span_start - timedelta(hours=1)
            fetch_end = span_end
            fetch_limit = max(len(scope), 1) + 2

        try:
            if fetch_bars is not None:
                incoming = _invoke_injected_fetch(
                    fetch_bars,
                    sleeve_id=sleeve.id,
                    asset=sleeve.asset_class,
                    symbol=sym,
                    timeframe=timeframe,
                    since=fetch_since,
                    end=fetch_end,
                    limit=fetch_limit,
                    host=host,
                    port=port,
                    client_id=client_id,
                    data_dir=root,
                    as_of=as_of_bound,
                )
            elif sleeve.id == "crypto_spot":
                assert isinstance(fetch_since, datetime) and isinstance(fetch_end, datetime)
                incoming = _fetch_binance_window(sym, timeframe, fetch_since, fetch_end, fetch_limit)
            else:
                incoming = fetch_ibkr_bars(
                    sym,
                    sleeve.asset_class,
                    host,
                    port,
                    client_id,
                    timeframe=timeframe,
                    limit=fetch_limit,
                    timeout=max(ibkr_pull_timeout(fetch_limit), 20.0),
                    data_dir=root,
                    as_of=as_of_bound,
                    since=fetch_since,
                    end=fetch_end,
                )
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc)[:180]
            _append_backfill_gap(root, sleeve.id, sym, "vwap_backfill_failed", err_msg, as_of_tag)
            errors.append({"symbol": sym, "reason": "vwap_backfill_failed", "error": err_msg})
            continue

        if not incoming:
            _append_backfill_gap(
                root,
                sleeve.id,
                sym,
                "vwap_backfill_empty",
                "empty_fetch",
                as_of_tag,
            )
            errors.append({"symbol": sym, "reason": "vwap_backfill_empty", "error": "empty_fetch"})
            continue

        aligned = _align_incoming_vwap(scope, incoming, is_daily=is_daily)
        before_all_cov = vwap_coverage_summary(existing)
        before_turnover_n = sum(
            1 for b in existing if positive_finite_float(getattr(b, "turnover", None)) is not None
        )
        merged = merge_bars(existing, aligned)
        after_all_cov = vwap_coverage_summary(merged)
        after_turnover_n = sum(
            1 for b in merged if positive_finite_float(getattr(b, "turnover", None)) is not None
        )
        changed = (
            after_all_cov["native_bars"] > before_all_cov["native_bars"]
            or after_turnover_n > before_turnover_n
        )
        if changed:
            saved = store.save(sym, timeframe, aligned, live_tape)
            if saved is None:
                errors.append(
                    {
                        "symbol": sym,
                        "reason": "research_archive_protected",
                        "error": "research_archive_protected",
                    }
                )
                continue
        updated.append(
            {
                "symbol": sym,
                "before_native_bars": before_all_cov["native_bars"],
                "after_native_bars": after_all_cov["native_bars"],
                "total_bars": after_all_cov["total_bars"],
                "filled_bars": after_all_cov["native_bars"] - before_all_cov["native_bars"],
                "before_ratio": before_all_cov["vwap_native_ratio"],
                "after_ratio": after_all_cov["vwap_native_ratio"],
                "vwap_source": after_all_cov["vwap_source"],
                "written": changed,
            }
        )

    after_sleeve_cov = sleeve_vwap_coverage(root, sleeve.id)
    ok = len(errors) == 0
    reply = (
        f"{sleeve.label_zh} 原生 VWAP 回补完成：处理 {len(target_symbols)} 只，"
        f"更新 {len(updated)} 只，跳过已满 {len(skipped_complete)} 只，"
        f"缺失档案 {len(skipped_missing)} 只，失败 {len(errors)} 只；"
        f"覆盖率 {before_sleeve_cov['vwap_native_ratio']:.4f} -> {after_sleeve_cov['vwap_native_ratio']:.4f}。"
    )
    return {
        "ok": ok,
        "kind": "vwap_backfill",
        "sleeve_id": sleeve.id,
        "timeframe": timeframe,
        "data_dir": str(root),
        "live_enabled": False,
        "promoted": False,
        "paper_fills": [],
        "before_coverage": before_sleeve_cov,
        "after_coverage": after_sleeve_cov,
        "inspected_n": len(target_symbols),
        "updated_n": len(updated),
        "skipped_complete_n": len(skipped_complete),
        "skipped_missing_n": len(skipped_missing),
        "error_n": len(errors),
        "updated": updated,
        "skipped_complete": skipped_complete,
        "skipped_missing": skipped_missing,
        "errors": errors,
        "reply": reply,
    }
