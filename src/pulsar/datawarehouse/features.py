"""高信噪比结构化特征数仓：严格因果、PIT 对齐、零伪造、与公共舆情物理隔离。

仅存放客观市场结构与量价衍生特征（funding_rate / open_interest / basis_bps /
market_breadth / rel_strength / realized_vol_20），缺失时不填 0 伪造。
公共舆情继续留在 sputnik_intel 笔记层，绝不进入 market_features。
"""

from __future__ import annotations

import math
import time
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import numpy as np

from pulsar.backtest.engine import periods_for_sleeve
from pulsar.db import Database
from pulsar.markets.remote import binance_get_json, fetch_binance_klines, parse_binance_klines
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.picking import list_local_research_symbols
from pulsar.research.second_sandbox import as_of_upper_bound, bar_ts, parse_ts
from pulsar.research.universe.store import known_members
from pulsar.sleeves import SCREEN, SLEEVE_BY_ID, quote_timeframe

FEATURE_NAMES: tuple[str, ...] = (
    "funding_rate",
    "open_interest",
    "basis_bps",
    "market_breadth",
    "rel_strength",
    "realized_vol_20",
)

BINANCE_FAPI_BASE = "https://fapi.binance.com"

_BENCHMARK_SYMBOL_BY_SLEEVE: dict[str, str] = {
    "us_equity": "SPY",
    "crypto_spot": "BTCUSDT",
    "us_future": "MES",
}


def _ms_to_iso(ms: Any) -> str | None:
    try:
        ts_val = int(ms)
    except (TypeError, ValueError):
        return None
    if ts_val <= 0:
        return None
    return datetime.fromtimestamp(ts_val / 1000.0, tz=timezone.utc).isoformat()


def parse_binance_funding_history(
    rows: Sequence[Mapping[str, Any]],
    symbol: str,
    *,
    sleeve_id: str = "crypto_spot",
    source: str = "binance_fapi_funding",
) -> list[dict[str, Any]]:
    """解析 Binance `/fapi/v1/fundingRate` 响应：published_at 严格取 fundingTime。"""
    sym = str(symbol or "").strip().upper()
    out: list[dict[str, Any]] = []
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        iso = _ms_to_iso(row.get("fundingTime"))
        if not iso:
            continue
        try:
            val = float(row.get("fundingRate"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not math.isfinite(val):
            continue
        out.append(
            {
                "sleeve_id": sleeve_id,
                "symbol": sym,
                "ts": iso,
                "feature_name": "funding_rate",
                "value": val,
                "published_at": iso,
                "source": source,
            }
        )
    return out


def parse_binance_oi_history(
    rows: Sequence[Mapping[str, Any]],
    symbol: str,
    *,
    sleeve_id: str = "crypto_spot",
    source: str = "binance_fapi_oi",
) -> list[dict[str, Any]]:
    """解析 Binance `/futures/data/openInterestHist` 响应：published_at 严格取 timestamp。"""
    sym = str(symbol or "").strip().upper()
    out: list[dict[str, Any]] = []
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        iso = _ms_to_iso(row.get("timestamp"))
        if not iso:
            continue
        raw_val = row.get("sumOpenInterestValue")
        if raw_val is None or raw_val == "":
            raw_val = row.get("sumOpenInterest")
        try:
            val = float(raw_val)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not math.isfinite(val):
            continue
        out.append(
            {
                "sleeve_id": sleeve_id,
                "symbol": sym,
                "ts": iso,
                "feature_name": "open_interest",
                "value": val,
                "published_at": iso,
                "source": source,
            }
        )
    return out


def compute_basis_bps_rows(
    spot_bars: Sequence[Bar],
    perp_bars: Sequence[Bar],
    symbol: str,
    *,
    sleeve_id: str = "crypto_spot",
    source: str = "binance_perp_basis",
) -> list[dict[str, Any]]:
    """仅匹配同一时间戳计算永续相对现货基差（bps），published_at = bar.ts。"""
    sym = str(symbol or "").strip().upper()
    spot_map: dict[str, float] = {}
    for b in spot_bars or ():
        px = float(b.close)
        if math.isfinite(px) and px > 0.0:
            spot_map[bar_ts(b).isoformat()] = px
    out: list[dict[str, Any]] = []
    for pb in perp_bars or ():
        iso = bar_ts(pb).isoformat()
        spot_px = spot_map.get(iso)
        perp_px = float(pb.close)
        if spot_px is None or not math.isfinite(perp_px) or perp_px <= 0.0:
            continue
        bps = (perp_px - spot_px) / spot_px * 10000.0
        if not math.isfinite(bps):
            continue
        out.append(
            {
                "sleeve_id": sleeve_id,
                "symbol": sym,
                "ts": iso,
                "feature_name": "basis_bps",
                "value": bps,
                "published_at": iso,
                "source": source,
            }
        )
    return out


def compute_and_store_local_features(
    db: Database,
    sleeve_id: str,
    bars_by_symbol: Mapping[str, Sequence[Bar]],
    *,
    as_of: str | None = None,
    membership_mask_by_ts: Mapping[str, set[str] | frozenset[str] | Sequence[str]] | None = None,
    source: str = "local_ohlcv",
    window: int = 20,
) -> dict[str, Any]:
    """纯本地严格因果计算 market_breadth / realized_vol_20 / rel_strength 并写入特征表。"""
    sid = str(sleeve_id or "").strip()
    if not sid or not bars_by_symbol:
        return {"ok": True, "sleeve_id": sid, "written": 0, "symbols_n": 0, "timestamps_n": 0}

    edge = as_of_upper_bound(as_of)
    filtered: dict[str, list[Bar]] = {}
    all_ts: set[datetime] = set()
    for raw_sym, raw_bars in bars_by_symbol.items():
        sym = str(raw_sym or "").strip().upper()
        if not sym or not raw_bars:
            continue
        bars = [b for b in raw_bars if edge is None or bar_ts(b) <= edge]
        bars.sort(key=bar_ts)
        if not bars:
            continue
        filtered[sym] = bars
        for b in bars:
            all_ts.add(bar_ts(b))

    if not filtered or not all_ts:
        return {"ok": True, "sleeve_id": sid, "written": 0, "symbols_n": 0, "timestamps_n": 0}

    symbols = sorted(filtered.keys())
    ts_list = sorted(all_ts)
    ts_isos = [dt.isoformat() for dt in ts_list]
    ts_days = [dt.date().isoformat() for dt in ts_list]
    ts_index = {dt: i for i, dt in enumerate(ts_list)}

    t_len = len(ts_list)
    n_sym = len(symbols)
    close = np.full((t_len, n_sym), np.nan, dtype=float)
    for j, sym in enumerate(symbols):
        for b in filtered[sym]:
            idx = ts_index[bar_ts(b)]
            px = float(b.close)
            if math.isfinite(px) and px > 0.0:
                close[idx, j] = px

    active_mask = np.isfinite(close) & (close > 0.0)
    if membership_mask_by_ts:
        norm_members: dict[str, set[str]] = {
            str(k): {str(s).strip().upper() for s in v if str(s).strip()}
            for k, v in membership_mask_by_ts.items()
        }
        for i in range(t_len):
            allowed = norm_members.get(ts_isos[i])
            if allowed is None:
                allowed = norm_members.get(ts_days[i])
            if allowed is not None:
                for j, sym in enumerate(symbols):
                    if sym not in allowed:
                        active_mask[i, j] = False

    w = max(2, int(window))
    ppy = periods_for_sleeve(sid)
    sqrt_ppy = math.sqrt(ppy)

    # 1) 严格因果 20 期均值（用于 market_breadth）
    ma_w = np.full((t_len, n_sym), np.nan, dtype=float)
    if t_len >= w:
        views_c = np.lib.stride_tricks.sliding_window_view(close, w, axis=0)
        ma_w[w - 1 :] = np.mean(views_c, axis=-1)

    # 2) 严格因果简单收益率与 20 期年化实现波动率
    ret1 = np.full((t_len, n_sym), np.nan, dtype=float)
    if t_len > 1:
        prev_c = close[:-1]
        curr_c = close[1:]
        valid_r = np.isfinite(prev_c) & np.isfinite(curr_c) & (prev_c > 0.0)
        safe_prev = np.where(valid_r, prev_c, 1.0)
        ret1[1:] = np.where(valid_r, (curr_c - prev_c) / safe_prev, np.nan)

    rvol_w = np.full((t_len, n_sym), np.nan, dtype=float)
    if t_len >= w + 1:
        views_r = np.lib.stride_tricks.sliding_window_view(ret1[1:], w, axis=0)
        rvol_w[w:] = np.std(views_r, axis=-1, ddof=1) * sqrt_ppy

    # 3) 严格因果 20 期累计收益与同线相对强弱（rel_strength）
    ret_w = np.full((t_len, n_sym), np.nan, dtype=float)
    if t_len > w:
        base_c = close[:-w]
        curr_c = close[w:]
        valid_w = np.isfinite(base_c) & np.isfinite(curr_c) & (base_c > 0.0)
        safe_base = np.where(valid_w, base_c, 1.0)
        ret_w[w:] = np.where(valid_w, (curr_c - base_c) / safe_base, np.nan)

    bench_sym = _BENCHMARK_SYMBOL_BY_SLEEVE.get(sid)
    bench_idx = symbols.index(bench_sym) if (bench_sym and bench_sym in symbols) else None

    rows: list[dict[str, Any]] = []
    for i in range(t_len):
        iso = ts_isos[i]
        act_i = active_mask[i]
        if not np.any(act_i):
            continue

        # market_breadth：截至本柱活跃有效标的中收盘高于 20 期均线的比例
        breadth_mask = act_i & np.isfinite(ma_w[i])
        breadth_val: float | None = None
        if np.any(breadth_mask):
            breadth_val = float(np.mean(close[i, breadth_mask] > ma_w[i, breadth_mask]))

        # rel_strength 基准收益：优先取本线主基准（SPY / BTCUSDT / MES），无则取当日活跃池均值
        bench_ret: float | None = None
        if bench_idx is not None and math.isfinite(ret_w[i, bench_idx]):
            bench_ret = float(ret_w[i, bench_idx])
        else:
            rw_mask = act_i & np.isfinite(ret_w[i])
            if np.any(rw_mask):
                bench_ret = float(np.mean(ret_w[i, rw_mask]))

        for j in np.flatnonzero(act_i):
            sym = symbols[int(j)]
            if breadth_val is not None:
                rows.append(
                    {
                        "sleeve_id": sid,
                        "symbol": sym,
                        "ts": iso,
                        "feature_name": "market_breadth",
                        "value": breadth_val,
                        "published_at": iso,
                        "source": source,
                    }
                )
            rv = float(rvol_w[i, j])
            if math.isfinite(rv):
                rows.append(
                    {
                        "sleeve_id": sid,
                        "symbol": sym,
                        "ts": iso,
                        "feature_name": "realized_vol_20",
                        "value": rv,
                        "published_at": iso,
                        "source": source,
                    }
                )
            rw_j = float(ret_w[i, j])
            if bench_ret is not None and math.isfinite(rw_j):
                rows.append(
                    {
                        "sleeve_id": sid,
                        "symbol": sym,
                        "ts": iso,
                        "feature_name": "rel_strength",
                        "value": rw_j - bench_ret,
                        "published_at": iso,
                        "source": source,
                    }
                )

    written = db.upsert_market_features(rows)
    return {
        "ok": True,
        "sleeve_id": sid,
        "written": written,
        "symbols_n": n_sym,
        "timestamps_n": t_len,
        "features": ["market_breadth", "realized_vol_20", "rel_strength"],
    }


def build_pit_membership_map(
    sleeve_id: str,
    symbols: Sequence[str],
    days: Sequence[str],
    *,
    data_dir: Path | str | None = None,
) -> dict[str, set[str]] | None:
    """一次性加载 PIT 成员表并在内存中为指定日期与标的生成当日可交易集合（O(1) 无重复读盘）。"""
    sid = str(sleeve_id or "").strip()
    if sid != "us_equity" or data_dir is None:
        return None
    sym_set = {str(s).strip().upper() for s in symbols if str(s).strip()}
    if not sym_set or not days:
        return None
    members = known_members(sleeve_id="us_equity", data_dir=Path(data_dir))
    if not members:
        return None

    # 为当前面板中出现在成员表里的标的提取所有 (listed_from, delisted_at, t_start, t_end) 窗口
    windows_by_sym: dict[str, list[tuple[str | None, str | None, str | None, str | None]]] = {}
    for row in members:
        listed = str(row.get("listed_from") or "")[:10] or None
        delisted = str(row.get("delisted_at") or "")[:10] or None
        for tk in row.get("tickers") or []:
            sym = str(tk.get("symbol") or "").strip().upper()
            if sym not in sym_set:
                continue
            t_start = str(tk.get("start") or "")[:10] or None
            t_end = str(tk.get("end") or "")[:10] or None
            windows_by_sym.setdefault(sym, []).append((listed, delisted, t_start, t_end))

    if not windows_by_sym:
        return None

    pit_map: dict[str, set[str]] = {}
    for raw_day in sorted(set(str(d)[:10] for d in days if d)):
        allowed: set[str] = set()
        for sym, wlist in windows_by_sym.items():
            for listed, delisted, t_start, t_end in wlist:
                if listed and raw_day < listed:
                    continue
                if delisted and raw_day >= delisted:
                    continue
                if t_start and raw_day < t_start:
                    continue
                if t_end and raw_day > t_end:
                    continue
                allowed.add(sym)
                break
        pit_map[raw_day] = allowed
    return pit_map


def refresh_sleeve_local_features(
    db: Database,
    data_dir: Path | str,
    sleeve_id: str,
    *,
    as_of: str | None = None,
    symbols: Sequence[str] | None = None,
) -> dict[str, Any]:
    """基于本地 TapeStore 离线计算并更新指定资产线的本地衍生特征，0 网络依赖。"""
    sid = str(sleeve_id or "").strip()
    sleeve = SLEEVE_BY_ID.get(sid)
    if sleeve is None:
        return {"ok": False, "reason": "unknown_sleeve", "sleeve_id": sid, "written": 0}
    root = Path(data_dir)
    tf = quote_timeframe(sid)
    store = TapeStore(root, sleeve.market_id)

    target_syms = (
        [str(s).strip().upper() for s in symbols if str(s).strip()]
        if symbols
        else list_local_research_symbols(root, sleeve.market_id, tf)
    )
    if not target_syms and store.root is not None and store.root.is_dir():
        suffix = f"_{tf}.json"
        for path in sorted(store.root.glob(f"*{suffix}")):
            stem = path.stem[: -len(f"_{tf}")].strip().upper()
            if stem and stem not in target_syms:
                target_syms.append(stem)
    if not target_syms:
        target_syms = [sleeve.symbol]

    bars_by_symbol: dict[str, list[Bar]] = {}
    for sym in target_syms:
        loaded = store.load(sym, tf)
        if loaded and loaded.get("bars"):
            bars_by_symbol[sym] = list(loaded["bars"])

    membership_mask_by_ts: dict[str, set[str]] | None = None
    if sid == "us_equity" and bars_by_symbol:
        all_days = sorted({bar_ts(b).date().isoformat() for blist in bars_by_symbol.values() for b in blist})
        membership_mask_by_ts = build_pit_membership_map(
            "us_equity",
            list(bars_by_symbol.keys()),
            all_days,
            data_dir=root,
        )

    return compute_and_store_local_features(
        db,
        sid,
        bars_by_symbol,
        as_of=as_of,
        membership_mask_by_ts=membership_mask_by_ts,
        source="local_tape_ohlcv",
    )


def sync_crypto_universe_and_features(
    db: Database,
    data_dir: Path | str,
    *,
    symbols: Sequence[str] | None = None,
    limit: int = 500,
    timeout: float = 6.0,
    sleep_seconds: float = 0.15,
) -> dict[str, Any]:
    """限速同步加密多币小时线与免费永续资金费率/OI/基差特征，断网安全回退不编造。"""
    root = Path(data_dir)
    store = TapeStore(root, "binance_spot")
    targets = (
        [str(s).strip().upper() for s in symbols if str(s).strip()]
        if symbols
        else list(SCREEN.get("crypto_spot") or ("BTCUSDT",))
    )
    errors: list[dict[str, str]] = []
    spot_bars_by_symbol: dict[str, list[Bar]] = {}
    written_remote = 0
    cap = max(20, min(1000, int(limit)))

    for idx, sym in enumerate(targets):
        if idx > 0 and sleep_seconds > 0:
            time.sleep(float(sleep_seconds))

        # 1) 现货 1h K 线
        spot_bars: list[Bar] = []
        try:
            pulled = fetch_binance_klines(sym, "1h", limit=cap, timeout=timeout)
            if pulled:
                saved = store.save(sym, "1h", pulled, tape="binance_public")
                spot_bars = list(saved or pulled)
        except Exception as exc:  # noqa: BLE001
            errors.append({"symbol": sym, "step": "spot_klines", "error": str(exc)[:160]})
        if not spot_bars:
            loaded = store.load(sym, "1h")
            if loaded and loaded.get("bars"):
                spot_bars = list(loaded["bars"])
        if spot_bars:
            spot_bars_by_symbol[sym] = spot_bars

        # 2) 历史资金费率 /fapi/v1/fundingRate
        try:
            qs = urlencode({"symbol": sym, "limit": min(cap, 1000)})
            code, payload = binance_get_json(f"{BINANCE_FAPI_BASE}/fapi/v1/fundingRate?{qs}", timeout=timeout)
            if code == 200 and isinstance(payload, list):
                written_remote += db.upsert_market_features(parse_binance_funding_history(payload, sym))
            else:
                errors.append({"symbol": sym, "step": "funding_rate", "error": f"http_{code}"})
        except Exception as exc:  # noqa: BLE001
            errors.append({"symbol": sym, "step": "funding_rate", "error": str(exc)[:160]})

        # 3) 历史持仓量 /futures/data/openInterestHist
        try:
            qs = urlencode({"symbol": sym, "period": "1h", "limit": min(cap, 500)})
            code, payload = binance_get_json(
                f"{BINANCE_FAPI_BASE}/futures/data/openInterestHist?{qs}", timeout=timeout
            )
            if code == 200 and isinstance(payload, list):
                written_remote += db.upsert_market_features(parse_binance_oi_history(payload, sym))
            else:
                errors.append({"symbol": sym, "step": "open_interest", "error": f"http_{code}"})
        except Exception as exc:  # noqa: BLE001
            errors.append({"symbol": sym, "step": "open_interest", "error": str(exc)[:160]})

        # 4) 永续 1h K 线 -> 基差 bps
        if spot_bars:
            try:
                qs = urlencode({"symbol": sym, "interval": "1h", "limit": min(cap, 1000)})
                code, payload = binance_get_json(f"{BINANCE_FAPI_BASE}/fapi/v1/klines?{qs}", timeout=timeout)
                if code == 200 and isinstance(payload, list):
                    perp_bars = parse_binance_klines(payload)
                    written_remote += db.upsert_market_features(
                        compute_basis_bps_rows(spot_bars, perp_bars, sym)
                    )
                else:
                    errors.append({"symbol": sym, "step": "basis_bps", "error": f"http_{code}"})
            except Exception as exc:  # noqa: BLE001
                errors.append({"symbol": sym, "step": "basis_bps", "error": str(exc)[:160]})

    local_out = compute_and_store_local_features(
        db,
        "crypto_spot",
        spot_bars_by_symbol,
        source="binance_local_ohlcv",
    )
    return {
        "ok": True,
        "sleeve_id": "crypto_spot",
        "symbols_requested": len(targets),
        "symbols_with_bars": len(spot_bars_by_symbol),
        "written_remote_features": written_remote,
        "written_local_features": int(local_out.get("written") or 0),
        "errors": errors,
        "coverage": db.feature_coverage("crypto_spot"),
    }


def align_features_to_panel(
    db: Database,
    sleeve_id: str,
    symbols: Sequence[str],
    timestamps: Sequence[datetime | str],
    *,
    as_of: str | None = None,
    feature_names: Sequence[str] | None = None,
) -> dict[str, np.ndarray]:
    """按严格因果 PIT（published_at <= bar.ts 且 <= as_of）把特征表对齐到 (T, N) 面板。

    某特征在库里没有任何有效数据时，不加入返回字典，绝不填 0 伪造。
    """
    syms = [str(s).strip().upper() for s in symbols if str(s).strip()]
    ts_dts: list[datetime] = []
    for raw_t in timestamps:
        dt = raw_t if isinstance(raw_t, datetime) else parse_ts(raw_t)
        if dt is None:
            raise ValueError(f"invalid timestamp: {raw_t!r}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ts_dts.append(dt)

    t_len = len(ts_dts)
    n_sym = len(syms)
    if t_len == 0 or n_sym == 0:
        return {}

    as_of_bound = as_of_upper_bound(as_of)
    names = tuple(feature_names) if feature_names else FEATURE_NAMES
    out: dict[str, np.ndarray] = {}

    for fname in names:
        rows = db.list_market_features(
            sleeve_id,
            symbols=syms,
            feature_name=fname,
            as_of=as_of,
            limit=max(50000, t_len * n_sym * 2),
        )
        if not rows:
            continue

        by_sym: dict[str, list[tuple[datetime, datetime, float]]] = {}
        for r in rows:
            sym = str(r.get("symbol") or "").strip().upper()
            pub_dt = parse_ts(r.get("published_at"))
            row_ts = parse_ts(r.get("ts"))
            if pub_dt is None or row_ts is None:
                continue
            if as_of_bound is not None and (pub_dt > as_of_bound or row_ts > as_of_bound):
                continue
            val = float(r["value"])
            if not math.isfinite(val):
                continue
            by_sym.setdefault(sym, []).append((pub_dt, row_ts, val))

        if not by_sym:
            continue

        mat = np.full((t_len, n_sym), np.nan, dtype=float)
        for j, sym in enumerate(syms):
            recs = by_sym.get(sym)
            if not recs:
                continue
            recs.sort(key=lambda item: (item[0], item[1]))
            p = -1
            m = len(recs)
            for i, bar_dt in enumerate(ts_dts):
                if as_of_bound is not None and bar_dt > as_of_bound:
                    continue
                while p + 1 < m and recs[p + 1][0] <= bar_dt:
                    p += 1
                if p >= 0:
                    mat[i, j] = recs[p][2]

        if np.any(np.isfinite(mat)):
            out[fname] = mat

    return out
