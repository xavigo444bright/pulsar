"""斯普特尼克只读门面：L2 市场环境、L3 基本面声明、L4 投研笔记与统一上下文。

严格只读；不触发 live_pull，不编造 K 线，不进策略晋升。
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np

from pulsar.datawarehouse.side import is_research_primary
from pulsar.markets.tapes import (
    TapeStore,
    is_live_tape,
    is_research_tape,
    is_stored_tape,
    tape_label_zh,
)
from pulsar.research.hybrid_memory import (
    default_valid_until,
    evaluate_card_warnings,
    normalize_as_of_bound,
    normalize_doc_ts,
    utcnow_iso,
)
from pulsar.research.rsi.indicators import ema
from pulsar.research.universe.store import parse_as_of, resolve_data_dir
from pulsar.sleeves import SLEEVES, SLEEVE_BY_ID, quote_timeframe

INTEL_KINDS = frozenset({"research_report", "forecast", "sentiment"})
INTEL_NOTE = "仅作研究笔记 · 不作晋升依据"
FUNDAMENTALS_NOTICE = "尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。"


def fundamentals_notice() -> dict[str, Any]:
    """L3 基本面快照（PIT 预留）。"""

    return {
        "pit_available": False,
        "notice": FUNDAMENTALS_NOTICE,
        "current_snapshot": [],
    }


def _cutoff_filter(bars: Sequence[Any], as_of: date | datetime | str | None) -> list[Any]:
    if as_of is None or as_of == "":
        return list(bars)
    if isinstance(as_of, datetime):
        cutoff_day = as_of.date()
    else:
        try:
            cutoff_day = parse_as_of(as_of)
        except ValueError:
            return list(bars)
    kept: list[Any] = []
    for bar in bars:
        ts = getattr(bar, "ts", None)
        if ts is None:
            continue
        day = ts.date() if hasattr(ts, "date") else None
        if day is not None and day <= cutoff_day:
            kept.append(bar)
    return kept


def _iso(ts: Any) -> str | None:
    if ts is None:
        return None
    fn = getattr(ts, "isoformat", None)
    return fn() if callable(fn) else str(ts)


def _trend_label(close: np.ndarray) -> str | None:
    n = len(close)
    if n < 2:
        return None
    if n >= 20:
        fast_v = float(ema(close, 12)[-1])
        slow_v = float(ema(close, 26)[-1])
        spread = (fast_v - slow_v) / slow_v if slow_v > 0 else 0.0
        if spread > 0.005 and float(close[-1]) >= slow_v:
            return "偏多"
        if spread < -0.005 and float(close[-1]) <= slow_v:
            return "偏空"
        return "震荡"
    base = float(close[0])
    if base <= 0:
        return "震荡"
    ret = float(close[-1]) / base - 1.0
    if ret > 0.01:
        return "偏多"
    if ret < -0.01:
        return "偏空"
    return "震荡"


def _vol_stats(close: np.ndarray) -> tuple[float | None, str | None]:
    n = len(close)
    if n < 6:
        return None, None
    denom = np.where(close[:-1] == 0, 1.0, close[:-1])
    rets = np.diff(close) / denom
    win = min(20, max(3, len(rets) // 2))
    vols = [float(np.std(rets[k - win + 1 : k + 1])) for k in range(win - 1, len(rets))]
    if len(vols) < 2:
        return None, None
    cur = vols[-1]
    pct = round(100.0 * sum(1 for val in vols if val <= cur) / len(vols), 1)
    if pct < 33.4:
        level = "低"
    elif pct <= 66.7:
        level = "中"
    else:
        level = "高"
    return pct, level


def split_regime(
    bars: Sequence[Any] | None = None,
    *,
    sleeve_id: str = "",
    symbol: str = "",
    timeframe: str = "",
    tape: str | None = None,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
    covered_n: int | None = None,
) -> dict[str, Any]:
    """纯只读计算单条资产线/标的的市场环境状态。缺真 K 线时不编数。"""

    sleeve = SLEEVE_BY_ID.get(str(sleeve_id or "").strip())
    sid = sleeve.id if sleeve else str(sleeve_id or "").strip()
    sym = str(symbol or (sleeve.symbol if sleeve else "")).strip().upper()
    tf = str(timeframe or (quote_timeframe(sid) if sleeve else "1d")).strip()
    label = sleeve.label_zh if sleeve else (sid or "未知资产线")

    used_bars: list[Any] = []
    used_tape = "unavailable"

    if bars is not None:
        raw_tape = str(tape or "stored")
        if is_research_tape(raw_tape) or raw_tape == "stored":
            used_bars = list(bars)
            used_tape = raw_tape if is_research_tape(raw_tape) else "binance_stored" if sid == "crypto_spot" else "ibkr_stored"
    else:
        root = Path(data_dir) if data_dir is not None else resolve_data_dir(None)
        if root is not None and sleeve is not None and sym:
            packed = TapeStore(root, sleeve.market_id).load(sym, tf)
            if packed and packed.get("bars"):
                loaded_tape = str(packed.get("tape") or "")
                if is_research_tape(loaded_tape):
                    used_bars = list(packed["bars"])
                    used_tape = loaded_tape

    if used_bars:
        used_bars = _cutoff_filter(used_bars, as_of)

    if not used_bars:
        return {
            "sleeve_id": sid,
            "label": label,
            "symbol": sym,
            "timeframe": tf,
            "tape": "unavailable",
            "tape_zh": tape_label_zh("unavailable"),
            "stale": False,
            "last_bar_at": None,
            "bar_count": 0,
            "trend_zh": None,
            "vol_percentile": None,
            "vol_level_zh": None,
            "breadth_zh": None,
        }

    close = np.asarray([float(bar.close) for bar in used_bars], dtype=float)
    trend_zh = _trend_label(close)
    vol_pct, vol_level = _vol_stats(close)
    last_bar_at = _iso(getattr(used_bars[-1], "ts", None))
    count = len(used_bars)
    if covered_n is not None and covered_n > 1:
        breadth_zh = f"{covered_n} 只真K线 · {sym} {count} 根"
    else:
        breadth_zh = f"{sym} {count} 根真K线"

    return {
        "sleeve_id": sid,
        "label": label,
        "symbol": sym,
        "timeframe": tf,
        "tape": used_tape,
        "tape_zh": tape_label_zh(used_tape),
        "stale": is_stored_tape(used_tape),
        "last_bar_at": last_bar_at,
        "bar_count": count,
        "trend_zh": trend_zh,
        "vol_percentile": vol_pct,
        "vol_level_zh": vol_level,
        "breadth_zh": breadth_zh,
    }


def _covered_primary_count(sleeve_id: str, data_dir: Path | None) -> int:
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if sleeve is None:
        return 0
    root = Path(data_dir) if data_dir is not None else resolve_data_dir(None)
    if root is None:
        return 0
    folder = root / "tapes" / sleeve.market_id
    if not folder.is_dir():
        return 0
    tf = quote_timeframe(sleeve.id)
    suffix = f"_{tf}.json"
    count = 0
    for path in folder.glob(f"*{suffix}"):
        sym = path.name[: -len(suffix)].strip().upper()
        if sym and is_research_primary(sleeve.id, sym, tf):
            count += 1
    return count


def sputnik_regimes(
    *,
    data_dir: Path | None = None,
    bars_by_key: dict[tuple[str, str], Sequence[Any]] | None = None,
    tape_by_key: dict[tuple[str, str], str] | None = None,
    as_of: date | datetime | str | None = None,
) -> list[dict[str, Any]]:
    """三条资产线（crypto_spot / us_equity / us_future）只读市场环境列表。"""

    rows: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        key = (sleeve.id, sleeve.symbol)
        mem_bars = (bars_by_key or {}).get(key)
        mem_tape = (tape_by_key or {}).get(key)
        covered_n = _covered_primary_count(sleeve.id, data_dir)
        use_mem = bool(mem_bars) and is_research_tape(mem_tape)
        if use_mem and not is_live_tape(mem_tape):
            # 若磁盘已有研究档则以磁盘覆盖为准，内存已存同样可用
            root = Path(data_dir) if data_dir is not None else resolve_data_dir(None)
            if root is not None and TapeStore(root, sleeve.market_id).load(sleeve.symbol, quote_timeframe(sleeve.id)):
                use_mem = False
        rows.append(
            split_regime(
                mem_bars if use_mem else None,
                sleeve_id=sleeve.id,
                symbol=sleeve.symbol,
                timeframe=quote_timeframe(sleeve.id),
                tape=mem_tape if use_mem else None,
                data_dir=data_dir,
                as_of=as_of,
                covered_n=covered_n,
            )
        )
    return rows


def _sentiment_as_intel(
    db: Any,
    *,
    sleeve_id: str | None = None,
    symbol: str | None = None,
    kind: str | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    if db is None or (kind and kind != "sentiment"):
        return []
    rows = db.fetchall(
        "SELECT id, created, payload FROM sentiment_snapshots ORDER BY id DESC LIMIT ?",
        (max(1, min(10, int(limit))),),
    )
    out: list[dict[str, Any]] = []
    sym_upper = str(symbol or "").strip().upper()
    for row in rows:
        raw = row.get("payload")
        try:
            payload = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        note_body = str(payload.get("note") or "").strip()
        if not note_body:
            continue
        if sleeve_id and sleeve_id == "us_future":
            continue
        if sym_upper and sym_upper not in note_body.upper() and sym_upper not in {"BTCUSDT", "SPY"}:
            continue
        if sleeve_id == "crypto_spot" and "BTC" not in note_body.upper() and "恐惧" not in note_body:
            continue
        if sleeve_id == "us_equity" and "SPY" not in note_body.upper() and "标题" not in note_body:
            continue
        out.append(
            {
                "id": f"sentiment_{row.get('id')}",
                "sleeve_id": sleeve_id,
                "symbol": sym_upper or None,
                "kind": "sentiment",
                "title": "公共舆情快照",
                "body": note_body,
                "source": "sentiment_snapshots",
                "published_at": payload.get("as_of") or row.get("created"),
                "created_at": row.get("created"),
                "promotion_eligible": False,
                "note": INTEL_NOTE,
            }
        )
    return out


def format_regime_tag(regime: dict[str, Any] | None) -> str | None:
    """将斯普特尼克市场环境字典格式化为简短标签（如 偏多/低波）。"""
    if not isinstance(regime, dict):
        return None
    trend = str(regime.get("trend_zh") or "").strip()
    if not trend:
        return None
    vol = str(regime.get("vol_level_zh") or "").strip()
    if vol:
        return f"{trend}/{vol}波"
    return trend


def _memory_doc_meta(db: Any, doc_ids: list[str]) -> dict[str, dict[str, Any]]:
    if db is None or not doc_ids:
        return {}
    placeholders = ",".join("?" for _ in doc_ids)
    try:
        rows = db.fetchall(
            f"SELECT doc_id, subkind, status, valid_until, window_end, regime_tag, champion_id "
            f"FROM memory_docs WHERE doc_id IN ({placeholders})",
            tuple(doc_ids),
        )
    except Exception:  # noqa: BLE001
        return {}
    return {str(row["doc_id"]): row for row in rows}


def sputnik_intel_list(
    db: Any,
    *,
    sleeve_id: str | None = None,
    symbol: str | None = None,
    kind: str | None = None,
    limit: int = 40,
    as_of: date | datetime | str | None = None,
    include_expired: bool = False,
    current_regime: str | None = None,
    current_champion_id: str | None = None,
) -> list[dict[str, Any]]:
    """汇总 L4 投研情报与公共舆情快照；支持 as_of 防前视、防过期与漂移告警，严禁进入晋升。"""

    cap = max(1, min(100, int(limit)))
    sid = str(sleeve_id or "").strip() or None
    sym = str(symbol or "").strip().upper() or None
    k = str(kind or "").strip() or None
    cutoff = normalize_as_of_bound(as_of)
    ref_iso = cutoff or utcnow_iso()
    items: list[dict[str, Any]] = []
    if db is not None:
        raw_rows = db.list_sputnik_intel(sleeve_id=sid, symbol=sym, kind=k, limit=min(200, max(cap * 3, 60)))
        meta_map = _memory_doc_meta(db, [f"sputnik_intel:{row['id']}" for row in raw_rows if row.get("id") is not None])
        for row in raw_rows:
            item = dict(row)
            meta = meta_map.get(f"sputnik_intel:{row.get('id')}") or {}
            pub_iso = normalize_doc_ts(item.get("published_at"), fallback=str(item.get("created_at") or ""))
            win_end = str(meta.get("window_end") or "").strip() or None
            if cutoff and (pub_iso > cutoff or (win_end and win_end > cutoff)):
                continue
            status = str(meta.get("status") or "active").strip().lower()
            if cutoff and status == "superseded":
                newer = db.fetchone(
                    """SELECT 1 AS hit FROM memory_docs
                       WHERE source_table = 'sputnik_intel'
                         AND sleeve_id IS ? AND symbol IS ? AND subkind IS ?
                         AND doc_id != ? AND published_at > ? AND published_at <= ?
                       LIMIT 1""",
                    (
                        item.get("sleeve_id"),
                        item.get("symbol"),
                        meta.get("subkind"),
                        f"sputnik_intel:{row.get('id')}",
                        pub_iso,
                        cutoff,
                    ),
                )
                if newer is None:
                    status = "active"
            valid_until = (
                str(meta.get("valid_until") or "").strip()
                or default_valid_until(pub_iso, "sputnik_intel", item.get("kind"))
            )
            expired = status == "expired" or (valid_until is not None and valid_until < ref_iso)
            if not include_expired and expired:
                continue
            doc_view = {
                "status": status,
                "valid_until": valid_until,
                "regime_tag": meta.get("regime_tag"),
                "champion_id": meta.get("champion_id"),
            }
            stale_tags, drift_warnings = evaluate_card_warnings(
                doc_view,
                ref_iso=ref_iso,
                current_regime=current_regime,
                current_champion_id=current_champion_id,
            )
            item["status"] = status
            item["valid_until"] = valid_until
            item["regime_tag"] = meta.get("regime_tag")
            item["champion_id"] = meta.get("champion_id")
            item["stale_tags"] = stale_tags
            item["drift_warnings"] = drift_warnings
            item["promotion_eligible"] = False
            item["note"] = INTEL_NOTE
            items.append(item)

        for sent in _sentiment_as_intel(db, sleeve_id=sid, symbol=sym, kind=k, limit=min(5, cap)):
            pub_iso = normalize_doc_ts(sent.get("published_at"), fallback=str(sent.get("created_at") or ""))
            if cutoff and pub_iso > cutoff:
                continue
            valid_until = default_valid_until(pub_iso, "sputnik_intel", "sentiment")
            if not include_expired and valid_until is not None and valid_until < ref_iso:
                continue
            stale_tags, drift_warnings = evaluate_card_warnings(
                {"status": "active", "valid_until": valid_until},
                ref_iso=ref_iso,
                current_regime=current_regime,
                current_champion_id=current_champion_id,
            )
            sent["status"] = "active"
            sent["valid_until"] = valid_until
            sent["stale_tags"] = stale_tags
            sent["drift_warnings"] = drift_warnings
            items.append(sent)
    items.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return items[:cap]


def sputnik_context(
    sleeve_id: str = "us_equity",
    symbol: str | None = None,
    as_of: date | datetime | str | None = None,
    *,
    db: Any = None,
    data_dir: Path | None = None,
    bars_by_key: dict[tuple[str, str], Sequence[Any]] | None = None,
    tape_by_key: dict[tuple[str, str], str] | None = None,
    limit: int = 6,
    live_pull: bool = False,
) -> dict[str, Any]:
    """全 Agent 统一只读门面：成员、覆盖、缺口、环境、投研笔记一次读全。"""

    from pulsar.datawarehouse.facade import (
        gaps_tail,
        membership_as_of,
        refuse_write,
        tape_coverage,
    )

    if live_pull:
        return refuse_write()
    sleeve = SLEEVE_BY_ID.get(str(sleeve_id or "").strip())
    if sleeve is None:
        return {
            "ok": False,
            "kind": "sputnik_context",
            "live_pull": False,
            "promotion_eligible": False,
            "reason": "unknown_sleeve",
            "note": INTEL_NOTE,
            "reply": "没有这条资产线。只读门面不拉全量，不开主网。",
        }
    sym = str(symbol or sleeve.symbol).strip().upper()
    membership = membership_as_of(sleeve.id, as_of, data_dir=data_dir, live_pull=False)
    coverage = tape_coverage(sleeve.id, data_dir=data_dir, live_pull=False)
    gaps = gaps_tail(sleeve.id, limit, data_dir=data_dir, live_pull=False)
    key = (sleeve.id, sym)
    mem_bars = (bars_by_key or {}).get(key)
    mem_tape = (tape_by_key or {}).get(key)
    use_mem = bool(mem_bars) and is_research_tape(mem_tape)
    regime = split_regime(
        mem_bars if use_mem else None,
        sleeve_id=sleeve.id,
        symbol=sym,
        timeframe=quote_timeframe(sleeve.id),
        tape=mem_tape if use_mem else None,
        data_dir=data_dir,
        as_of=as_of,
        covered_n=int(coverage.get("covered_n") or 0),
    )
    regime_tag = format_regime_tag(regime)
    intel = sputnik_intel_list(
        db,
        sleeve_id=sleeve.id,
        symbol=sym if symbol else None,
        limit=limit,
        as_of=as_of,
        current_regime=regime_tag,
    )
    trend_txt = regime.get("trend_zh") or "无真K线"
    vol_txt = (
        f"{regime['vol_level_zh']}({regime['vol_percentile']}%)"
        if regime.get("vol_percentile") is not None
        else "—"
    )
    reply = (
        f"{sleeve.label_zh}({sym})：盘源 {regime['tape_zh']} · 趋势 {trend_txt} · 波动 {vol_txt}；"
        f"研究档 {coverage.get('covered_n') or 0} 只（到 {coverage.get('last_as_of') or '—'}）；"
        f"情报笔记 {len(intel)} 条（仅作研究笔记，不作晋升依据）。"
    )
    return {
        "ok": True,
        "kind": "sputnik_context",
        "live_pull": False,
        "promotion_eligible": False,
        "sleeve_id": sleeve.id,
        "sleeve_zh": sleeve.label_zh,
        "symbol": sym,
        "as_of": membership.get("as_of") or "—",
        "membership": membership,
        "coverage": coverage,
        "gaps": gaps,
        "regime": regime,
        "intel": intel,
        "fundamentals": fundamentals_notice(),
        "note": INTEL_NOTE,
        "reply": reply,
    }
