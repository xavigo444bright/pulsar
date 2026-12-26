"""只读数仓巡检、overlay 状态核对与离线行情续写。

只整理本地研究档覆盖日期和 overlay.json 成员状态；绝不修改只追加的
gaps.jsonl 与 extend_gaps.jsonl 原文，不开主网，不下单，不触发策略晋升。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pulsar.config import get_settings
from pulsar.datawarehouse.facade import (
    _gap_log,
    _is_iso_day,
    _overlay_states,
    _symbol_latest_days,
    tape_coverage,
)
from pulsar.markets.qualify import read_research_archive
from pulsar.research.universe.store import (
    OVERLAY_NAME,
    _load_overlay,
    _write_overlay,
    known_members,
    resolve_data_dir,
    settle_overlay_status,
)
from pulsar.research.universe.tws_status import TWS_ABANDONED
from pulsar.sleeves import SLEEVES, quote_timeframe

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
