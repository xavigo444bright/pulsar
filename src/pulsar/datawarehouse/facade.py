"""只读门面。背后调用现有成员表、研究档、缺口和冻结说明。"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pulsar.datawarehouse.side import is_deprecated_archive, is_research_primary, side_summary
from pulsar.markets.synthetic import positive_finite_float, vwap_source_for_counts
from pulsar.markets.tapes import RESEARCH_TAPES, STORED_TAPES
from pulsar.research.universe.store import parse_as_of, resolve_data_dir
from pulsar.sleeves import SLEEVES, SLEEVE_BY_ID, quote_timeframe

_HEADER = re.compile(r'"(as_of|tape|stored_tape|symbol|n)"\s*:\s*("(?:\\.|[^"\\])*"|-?\d+)')
_REFUSE = "历史成员表只读。不会从这里拉全量，不会开主网，不会改停机和限额。"
_FOOT = "不能加入关注，不能出票，不能拿来比谁赢。"
_REASON_ZH = {
    "tws_qualify_abandoned": "资格已放弃，不编价格",
    "tws_history_unavailable": "历史不可用",
    "tws_wrong_contract": "合同对不上，不能拿来补历史",
    "tws_delisted_history_incomplete": "退市后的历史不完整",
    "tws_cannot_qualify": "对不上合同",
    "extend_failed": "这次没续上",
    "extend_incomplete": "续写没写完",
    "gap": "记下缺口",
    "no_local_tape": "本机没有这份研究档",
    "tws_unavailable": "盈透通道不可用",
    "binance_unavailable": "币安通道不可用",
    "unqualified": "这份 K 线不合格",
}
_STATE_ORDER = ("缺口", "放弃", "不可用")


def refuse_write() -> dict[str, Any]:
    return {
        "ok": False,
        "kind": "historical_membership",
        "live_pull": False,
        "as_of": "—",
        "n": None,
        "coverage": "—",
        "gaps": "—",
        "reply": _REFUSE,
    }


def _sleeve(sleeve_id: str):
    return SLEEVE_BY_ID.get(str(sleeve_id or "").strip())


def _day(value: date | datetime | str | None) -> str:
    try:
        return parse_as_of(value).isoformat()
    except ValueError:
        return "—"


def _card(
    *,
    ok: bool,
    sleeve_id: str,
    sleeve_zh: str,
    as_of: str,
    n: int | None,
    coverage: str,
    gaps: str,
    reply: str,
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ok": ok,
        "kind": "historical_membership",
        "sleeve_id": sleeve_id,
        "sleeve_zh": sleeve_zh,
        "as_of": as_of or "—",
        "n": n,
        "coverage": coverage or "—",
        "gaps": gaps or "—",
        "live_pull": False,
        "reply": reply,
    }
    payload.update(extra)
    return payload


def _thin_dir(sleeve_id: str, data_dir: Path | None, *, allow_repo: bool) -> Path | None:
    candidates: list[Path] = []
    if data_dir is not None:
        root = Path(data_dir)
        candidates.append(root / "universe" / sleeve_id / "membership")
        candidates.append(root / "data" / "universe" / sleeve_id / "membership")
    if allow_repo:
        here = Path(__file__).resolve()
        for parent in here.parents:
            candidates.append(parent / "data" / "universe" / sleeve_id / "membership")
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key in seen or is_deprecated_archive(path):
            continue
        seen.add(key)
        if (path / "members.csv").is_file():
            return path
    return None


def _read_thin(folder: Path | None) -> list[dict[str, str]]:
    if folder is None:
        return []
    path = folder / "members.csv"
    if not path.is_file() or is_deprecated_archive(path):
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle) if isinstance(row, dict)]


def membership_as_of(
    sleeve_id: str,
    as_of: date | datetime | str | None = None,
    *,
    data_dir: Path | None = None,
    allow_repo: bool = True,
    live_pull: bool = False,
) -> dict[str, Any]:
    """某日历史成员。美股走现有成员表；加密和期货走薄表。不返回整份花名册。"""

    if live_pull:
        return refuse_write()
    sleeve = _sleeve(sleeve_id)
    if sleeve is None:
        return _card(
            ok=False,
            sleeve_id=str(sleeve_id or ""),
            sleeve_zh="这条资产线",
            as_of="—",
            n=None,
            coverage="—",
            gaps="—",
            reply=_REFUSE,
            has_table=False,
            reason="unknown_sleeve",
        )
    day = _day(as_of)
    label = sleeve.label_zh
    if sleeve.id == "us_equity":
        from pulsar.research.universe.store import mining_universe_as_of

        packed = mining_universe_as_of(sleeve.id, as_of, data_dir=data_dir)
        n = int(packed.get("n") or 0)
        stamp = str(packed.get("as_of") or day)
        reply = (
            f"{label} 历史成员表：研究时点 {stamp} 共 {n} 只。"
            f"这是花名册，不是关注名单。{_FOOT}"
        )
        return _card(
            ok=True,
            sleeve_id=sleeve.id,
            sleeve_zh=label,
            as_of=stamp,
            n=n,
            coverage="—",
            gaps="—",
            reply=reply,
            has_table=True,
            source="membership",
            not_stock_roster=False,
        )
    rows = _read_thin(_thin_dir(sleeve.id, data_dir, allow_repo=allow_repo))
    primary = str(sleeve.symbol)
    if not rows:
        reply = f"{label}：还没有历史成员表。研究主品种是 {primary}。这不是股票花名册。"
        return _card(
            ok=True,
            sleeve_id=sleeve.id,
            sleeve_zh=label,
            as_of=day,
            n=0,
            coverage="—",
            gaps="—",
            reply=reply,
            has_table=False,
            source="thin_membership",
            primary=primary,
            not_stock_roster=True,
        )
    symbols = [str(row.get("symbol") or "").strip().upper() for row in rows if row.get("symbol")]
    n = len(symbols)
    head = symbols[0] if symbols else primary
    reply = (
        f"{label} 历史成员表：研究时点 {day} 共 {n} 只。"
        f"这是花名册，不是关注名单。这不是股票花名册。{_FOOT}"
    )
    return _card(
        ok=True,
        sleeve_id=sleeve.id,
        sleeve_zh=label,
        as_of=day,
        n=n,
        coverage="—",
        gaps="—",
        reply=reply,
        has_table=True,
        source="thin_membership",
        primary=head,
        symbols=symbols,
        not_stock_roster=True,
    )


def _data_root(data_dir: Path | None) -> Path | None:
    if data_dir is not None:
        return Path(data_dir)
    return resolve_data_dir(None)


def _peek_header(path: Path) -> dict[str, Any]:
    if is_deprecated_archive(path):
        return {}
    try:
        blob = path.read_bytes()[:1200].decode("utf-8", errors="ignore")
    except OSError:
        return {}
    found: dict[str, Any] = {}
    for key, raw in _HEADER.findall(blob):
        if raw.startswith('"'):
            found[key] = raw[1:-1]
        else:
            try:
                found[key] = int(raw)
            except ValueError:
                found[key] = raw
    return found


def _research_header(header: dict[str, Any]) -> bool:
    tape = str(header.get("tape") or "")
    stored = str(header.get("stored_tape") or "")
    return tape in RESEARCH_TAPES or stored in STORED_TAPES


def _is_iso_day(value: str) -> bool:
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _scan_primary_tapes(
    sleeve_id: str,
    data_dir: Path | None = None,
) -> tuple[list[str], dict[str, str], str | None]:
    sleeve = _sleeve(sleeve_id)
    if sleeve is None:
        return [], {}, None
    timeframe = quote_timeframe(sleeve.id)
    root = _data_root(data_dir)
    folder = (root / "tapes" / sleeve.market_id) if root is not None else None
    names: list[str] = []
    sym_days: dict[str, str] = {}
    sleeve_latest: str | None = None
    if folder is not None and folder.is_dir() and not is_deprecated_archive(folder):
        suffix = f"_{timeframe}.json"
        for path in sorted(folder.glob(f"*{suffix}")):
            if is_deprecated_archive(path) or not path.name.endswith(suffix):
                continue
            header = _peek_header(path)
            if not _research_header(header):
                continue
            symbol = str(header.get("symbol") or path.name[: -len(suffix)]).strip().upper()
            if not symbol or not is_research_primary(sleeve.id, symbol, timeframe):
                continue
            if symbol not in names:
                names.append(symbol)
            stamp = str(header.get("as_of") or "")[:10]
            if _is_iso_day(stamp):
                prev = sym_days.get(symbol)
                if prev is None or stamp > prev:
                    sym_days[symbol] = stamp
                if sleeve_latest is None or stamp > sleeve_latest:
                    sleeve_latest = stamp
    return names, sym_days, sleeve_latest


def _primary_tape_entries(
    sleeve_id: str,
    data_dir: Path | None = None,
) -> list[tuple[str, Path]]:
    sleeve = _sleeve(sleeve_id)
    if sleeve is None:
        return []
    timeframe = quote_timeframe(sleeve.id)
    root = _data_root(data_dir)
    folder = (root / "tapes" / sleeve.market_id) if root is not None else None
    if folder is None or not folder.is_dir() or is_deprecated_archive(folder):
        return []
    suffix = f"_{timeframe}.json"
    entries: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for path in sorted(folder.glob(f"*{suffix}")):
        if is_deprecated_archive(path) or not path.name.endswith(suffix):
            continue
        header = _peek_header(path)
        if not _research_header(header):
            continue
        symbol = str(header.get("symbol") or path.name[: -len(suffix)]).strip().upper()
        if not symbol or symbol in seen or not is_research_primary(sleeve.id, symbol, timeframe):
            continue
        seen.add(symbol)
        entries.append((symbol, path))
    return entries


def _sample_tape_entries(
    entries: list[tuple[str, Path]],
    primary_symbol: str,
    sample_limit: int,
) -> list[tuple[str, Path]]:
    cap = max(1, int(sample_limit))
    if len(entries) <= cap:
        return entries
    chosen: list[tuple[str, Path]] = []
    rest: list[tuple[str, Path]] = []
    primary = str(primary_symbol or "").strip().upper()
    for item in entries:
        if item[0] == primary and not chosen:
            chosen.append(item)
        else:
            rest.append(item)
    need = cap - len(chosen)
    if need <= 0:
        return chosen[:cap]
    if need >= len(rest):
        return chosen + rest
    step = len(rest) / float(need)
    for idx in range(need):
        chosen.append(rest[int(idx * step)])
    return chosen


def sleeve_vwap_coverage(
    data_dir: Path | None,
    sleeve_id: str,
    sample_limit: int = 60,
) -> dict[str, Any]:
    """只读统计单条资产线本地研究档的原生 VWAP 覆盖率（支持抽样以控 IO）。"""

    sleeve = _sleeve(sleeve_id)
    sid = sleeve.id if sleeve is not None else str(sleeve_id or "").strip()
    if sleeve is None:
        return {
            "sleeve_id": sid,
            "inspected_symbols": 0,
            "total_bars": 0,
            "native_bars": 0,
            "vwap_native_ratio": 0.0,
            "vwap_source": "typical_price_fallback",
        }
    entries = _primary_tape_entries(sleeve.id, data_dir)
    sampled = _sample_tape_entries(entries, sleeve.symbol, sample_limit)
    inspected = 0
    total_bars = 0
    native_bars = 0
    for _sym, path in sampled:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        raw_bars = payload.get("bars")
        if not isinstance(raw_bars, list):
            continue
        inspected += 1
        for row in raw_bars:
            if not isinstance(row, dict):
                continue
            total_bars += 1
            if positive_finite_float(row.get("vwap")) is not None:
                native_bars += 1
    ratio, source = vwap_source_for_counts(total_bars, native_bars)
    return {
        "sleeve_id": sleeve.id,
        "inspected_symbols": inspected,
        "total_bars": total_bars,
        "native_bars": native_bars,
        "vwap_native_ratio": ratio,
        "vwap_source": source,
    }


def _symbol_latest_days(
    sleeve_id: str,
    data_dir: Path | None = None,
) -> tuple[dict[str, str], str | None]:
    """读取本机研究档里每个标的最新的 YYYY-MM-DD 日期，以及整条资产线最新日期。"""

    _, sym_days, sleeve_latest = _scan_primary_tapes(sleeve_id, data_dir)
    return sym_days, sleeve_latest


def tape_coverage(
    sleeve_id: str,
    *,
    data_dir: Path | None = None,
    live_pull: bool = False,
) -> dict[str, Any]:
    """本机研究档有哪些名字、最后一根是哪天。不返回 K 线。"""

    if live_pull:
        return refuse_write()
    sleeve = _sleeve(sleeve_id)
    if sleeve is None:
        refused = refuse_write()
        refused["reason"] = "unknown_sleeve"
        return refused
    timeframe = quote_timeframe(sleeve.id)
    names, _, last = _scan_primary_tapes(sleeve.id, data_dir)
    vwap_cov = sleeve_vwap_coverage(data_dir, sleeve.id)
    covered = len(names)
    last_txt = last or "—"
    reply = f"{sleeve.label_zh} 本机研究档已有 {covered} 只有真 K 线，覆盖到 {last_txt}。"
    return _card(
        ok=True,
        sleeve_id=sleeve.id,
        sleeve_zh=sleeve.label_zh,
        as_of=last_txt,
        n=covered,
        coverage=reply,
        gaps="—",
        reply=reply,
        covered_n=covered,
        last_as_of=last_txt,
        names=names,
        timeframe=timeframe,
        vwap_coverage=vwap_cov,
    )


def _has_han(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _why(row: dict[str, Any]) -> str:
    detail = str(row.get("detail") or "").strip()
    if detail and _has_han(detail):
        return detail
    return _REASON_ZH.get(str(row.get("reason") or ""), "记下缺口")


def _status_zh(status: object) -> str:
    text = str(status or "")
    if "abandon" in text:
        return "放弃"
    if text in {"tws_history_unavailable", "tws_wrong_contract"} or "unavailable" in text:
        return "不可用"
    if text == "gap" or text.endswith("_gap"):
        return "缺口"
    return ""


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file() or is_deprecated_archive(path):
        return []
    rows: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def _gap_log(sleeve_id: str, data_dir: Path | None) -> list[dict[str, Any]]:
    """追加日志的原文。不读 overlay 里抄过的那一份。"""

    root = _data_root(data_dir)
    if root is None:
        return []
    if sleeve_id == "us_equity":
        path = root / "universe" / "us_equity" / "gaps.jsonl"
    else:
        path = root / "universe" / sleeve_id / "extend_gaps.jsonl"
    return _read_jsonl(path)


def _overlay_states(sleeve_id: str, data_dir: Path | None) -> list[dict[str, Any]]:
    """这只现在是缺口、放弃还是不可用。不返回整份日志。"""

    if sleeve_id != "us_equity":
        return []
    root = _data_root(data_dir)
    members: list[Any] = []
    if root is not None:
        path = root / "universe" / "us_equity" / "overlay.json"
        if path.is_file() and not is_deprecated_archive(path):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                payload = {}
            if isinstance(payload, dict):
                raw = payload.get("members") or []
                if isinstance(raw, list):
                    members = raw
    from pulsar.research.universe.tws_status import TWS_ABANDONED

    by_id: dict[str, str] = {}
    for row in members:
        if not isinstance(row, dict):
            continue
        iid = str(row.get("instrument_id") or "").strip()
        label = _status_zh(row.get("tws_history"))
        if iid and label:
            by_id[iid] = label
    for iid, status in TWS_ABANDONED.items():
        label = _status_zh(status.get("tws_history"))
        if label:
            by_id[iid] = label
    counts: dict[str, int] = {}
    for label in by_id.values():
        counts[label] = counts.get(label, 0) + 1
    return [{"state": name, "n": counts[name]} for name in _STATE_ORDER if counts.get(name)]


def gaps_tail(
    sleeve_id: str,
    limit: int = 6,
    *,
    data_dir: Path | None = None,
    live_pull: bool = False,
) -> dict[str, Any]:
    """最近的缺口。不并进成员事实，不编 K 线。"""

    if live_pull:
        return refuse_write()
    sleeve = _sleeve(sleeve_id)
    if sleeve is None:
        refused = refuse_write()
        refused["reason"] = "unknown_sleeve"
        return refused
    try:
        cap = max(1, min(20, int(limit)))
    except (TypeError, ValueError):
        cap = 6
    sym_days, sleeve_latest = _symbol_latest_days(sleeve.id, data_dir)
    rows = _gap_log(sleeve.id, data_dir)
    tail = rows[-cap:]
    named: list[str] = []
    for row in tail:
        symbol = str(row.get("symbol") or "").strip().upper()
        if symbol and symbol not in named:
            named.append(symbol)
        if len(named) >= 6:
            break
    summary = "、".join(named) if named else "没有记下的缺口"
    latest_note = f"；数据最新到 {sleeve_latest}" if sleeve_latest else ""
    reply = f"{sleeve.label_zh} 缺口尾巴（最近 {cap} 条）：{summary}{latest_note}。"
    public = [
        {
            "symbol": row.get("symbol"),
            "reason": row.get("reason"),
            "why": _why(row),
            "as_of": row.get("as_of"),
            "data_latest_as_of": sym_days.get(str(row.get("symbol") or "").strip().upper()),
        }
        for row in tail
    ]
    return _card(
        ok=True,
        sleeve_id=sleeve.id,
        sleeve_zh=sleeve.label_zh,
        as_of="—",
        n=None,
        coverage="—",
        gaps=reply,
        reply=reply,
        limit=cap,
        tail_n=len(tail),
        data_latest_as_of=sleeve_latest,
        rows=public,
        overlay=_overlay_states(sleeve.id, data_dir),
    )


def snapshot_get(
    snapshot_id: str,
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """按编号取冻结说明。不要 K 线时不回放。"""

    sid = str(snapshot_id or "").strip()
    root = _data_root(data_dir)
    if not sid or root is None:
        return {
            "ok": False,
            "kind": "research_snapshot",
            "snapshot_id": sid,
            "live_pull": False,
            "reply": "没有这份冻结说明。要 K 线时按编号回放，这里不带整段 K 线。",
        }
    from pulsar.markets.research_snapshot import ResearchSnapshotStore

    try:
        spec = ResearchSnapshotStore(root).get(sid)
    except KeyError:
        return {
            "ok": False,
            "kind": "research_snapshot",
            "snapshot_id": sid,
            "live_pull": False,
            "reply": "没有这份冻结说明。要 K 线时按编号回放，这里不带整段 K 线。",
        }
    packed = dict(spec)
    packed.pop("bars", None)
    packed["ok"] = True
    packed["live_pull"] = False
    packed["reply"] = (
        f"冻结说明 {packed.get('snapshot_id') or sid}："
        f"{packed.get('symbol') or '—'} · {packed.get('timeframe') or '—'} · "
        f"截止 {packed.get('as_of') or '—'}。"
        "这里只说明冻结，不带整段 K 线。"
    )
    return packed


def _clip_limit(limit: int) -> int:
    try:
        return max(1, min(20, int(limit)))
    except (TypeError, ValueError):
        return 8


def warehouse_page(
    *,
    as_of: date | datetime | str | None = None,
    limit: int = 8,
    data_dir: Path | None = None,
    live_pull: bool = False,
    db: Any = None,
    watchlist: list[dict[str, Any]] | None = None,
    bars_by_key: dict[tuple[str, str], Any] | None = None,
    tape_by_key: dict[tuple[str, str], str] | None = None,
) -> dict[str, Any]:
    """运维整页一次只读。不拉全量，不开主网，不带 K 线。"""

    if live_pull:
        return refuse_write()
    from pulsar.datawarehouse.sputnik import (
        fundamentals_notice,
        sputnik_intel_list,
        sputnik_regimes,
    )

    cap = _clip_limit(limit)
    sleeves: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        member = membership_as_of(sleeve.id, as_of, data_dir=data_dir, live_pull=False)
        coverage = tape_coverage(sleeve.id, data_dir=data_dir, live_pull=False)
        gaps = gaps_tail(sleeve.id, cap, data_dir=data_dir, live_pull=False)
        sleeves.append(
            {
                "sleeve_id": sleeve.id,
                "label": sleeve.label_zh,
                "membership": {
                    "as_of": member.get("as_of") or "—",
                    "n": member.get("n"),
                    "has_table": bool(member.get("has_table")),
                    "primary": member.get("primary") or sleeve.symbol,
                    "not_stock_roster": bool(member.get("not_stock_roster")),
                },
                "coverage": {
                    "covered_n": coverage.get("covered_n"),
                    "last_as_of": coverage.get("last_as_of") or "—",
                },
                "vwap_coverage": coverage.get("vwap_coverage"),
                "gaps": {
                    "rows": gaps.get("rows") or [],
                    "overlay": gaps.get("overlay") or [],
                    "tail_n": gaps.get("tail_n"),
                    "data_latest_as_of": gaps.get("data_latest_as_of") or coverage.get("last_as_of") or "—",
                },
            }
        )
    side = side_summary(data_dir)
    regimes = sputnik_regimes(
        data_dir=data_dir,
        bars_by_key=bars_by_key,
        tape_by_key=tape_by_key,
        as_of=as_of,
    )
    intel = sputnik_intel_list(db, limit=cap) if db is not None else []
    return {
        "ok": True,
        "kind": "datawarehouse",
        "live_pull": False,
        "limit": cap,
        "sleeves": sleeves,
        "side": {"n": side.get("n") or 0, "summary": side.get("summary") or "—"},
        "sputnik": {
            "regimes": regimes,
            "watchlist": list(watchlist) if watchlist is not None else [],
            "intel": intel,
            "fundamentals": fundamentals_notice(),
        },
    }
