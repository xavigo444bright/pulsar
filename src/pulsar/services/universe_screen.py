"""全池确定性分层抽样与单标的批量 Alpha DSL 离线初筛服务。

严守边界：
- 纯本地离线沙箱计算，绝不下单、绝不开主网、绝不改第二沙箱；
- 严格按 as_of 截断历史 K 线并应用美股 PIT 成员表，杜绝前视泄露与幸存者偏差；
- 批量初筛不把全池每只标的塞进失败记忆，仅汇总整次筛选的分布与分组统计。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from pulsar.backtest.engine import periods_for_sleeve
from pulsar.backtest.gates import evaluate_factor
from pulsar.datawarehouse.features import build_pit_membership_map
from pulsar.markets.research_snapshot import load_research_bars
from pulsar.markets.synthetic import bars_to_arrays, vwap_coverage_summary, vwap_source_for_counts
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.research.hybrid_memory import clamp_as_of
from pulsar.research.picking import list_local_research_symbols
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import as_of_upper_bound, bar_ts
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe, watchlist_for

_BUCKETS: tuple[str, ...] = ("low", "mid", "high")
_CELL_ORDER: tuple[tuple[str, str], ...] = (
    ("high", "low"),
    ("high", "mid"),
    ("high", "high"),
    ("mid", "low"),
    ("mid", "mid"),
    ("mid", "high"),
    ("low", "low"),
    ("low", "mid"),
    ("low", "high"),
)


def _vwap_stats_from_bars(bars: Sequence[Any] | None) -> dict[str, Any]:
    """复用 synthetic.vwap_coverage_summary 返回原生 VWAP 占比与来源口径。"""
    summary = vwap_coverage_summary(bars or ())
    return {
        "vwap_native_ratio": summary["vwap_native_ratio"],
        "vwap_source": summary["vwap_source"],
    }


def _vwap_stats_from_panel(
    panel: Any,
    *,
    source_panel: Any = None,
    bars_by_symbol: Mapping[str, Sequence[Any]] | None = None,
) -> dict[str, Any]:
    """安全读取横截面面板的原生 VWAP 口径，统一与 synthetic 一致的 4 位小数与口径定义。"""
    for obj in (panel, source_panel):
        if obj is None:
            continue
        raw_ratio = getattr(obj, "vwap_native_ratio", None)
        if raw_ratio is None or isinstance(raw_ratio, bool):
            continue
        try:
            ratio = float(raw_ratio)
        except (TypeError, ValueError):
            continue
        if math.isfinite(ratio):
            clamped = min(1.0, max(0.0, ratio))
            raw_source = str(getattr(obj, "vwap_source", "") or "").strip()
            if raw_source in {"native", "mixed", "typical_price_fallback"}:
                source = raw_source
            elif clamped <= 0.0:
                _, source = vwap_source_for_counts(1, 0)
            elif clamped >= 1.0:
                _, source = vwap_source_for_counts(1, 1)
            else:
                _, source = vwap_source_for_counts(2, 1)
            return {"vwap_native_ratio": round(clamped, 4), "vwap_source": source}

    if bars_by_symbol:
        flat_bars = [bar for seq in bars_by_symbol.values() for bar in (seq or ())]
        if flat_bars:
            return _vwap_stats_from_bars(flat_bars)

    return {"vwap_native_ratio": 0.0, "vwap_source": "typical_price_fallback"}


def _watchlist_symbols(runtime: Any, sleeve_id: str) -> set[str]:
    if runtime is not None and hasattr(runtime, "_display_watchlist"):
        try:
            return {
                str(sym).strip().upper()
                for sym in runtime._display_watchlist(sleeve_id)
                if str(sym).strip()
            }
        except Exception:  # noqa: BLE001
            pass
    return {str(sym).strip().upper() for sym in watchlist_for(sleeve_id) if str(sym).strip()}


def _incumbent_for_sleeve(runtime: Any, sleeve_id: str) -> FactorSpec:
    champ_id = runtime.db.champion_factor(sleeve_id) or BASELINE_ID
    spec = spec_by_id(champ_id)
    if spec is None:
        spec = spec_by_id(BASELINE_ID)
    assert spec is not None
    return spec


def _discover_local_symbols(
    data_dir: Path | str | None,
    sleeve_id: str,
    market_id: str,
    timeframe: str,
) -> list[str]:
    """发现本地全部可用研究档案（覆盖 tapes 主档与 warehouse/side 旁路磁带）。"""
    if data_dir is None:
        return []
    root = Path(data_dir)
    found: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        sym = str(raw or "").strip().upper()
        if sym and sym not in seen:
            seen.add(sym)
            found.append(sym)

    for sym in list_local_research_symbols(root, market_id, timeframe):
        _add(sym)

    store = TapeStore(root, market_id)
    suffix = f"_{timeframe}.json"
    if store.root is not None and store.root.is_dir():
        for path in sorted(store.root.glob(f"*{suffix}")):
            stem = path.stem
            token = f"_{timeframe}"
            if stem.endswith(token):
                _add(stem[: -len(token)])

    side_dir = root / "warehouse" / "side" / sleeve_id
    side_token = f"_{timeframe}_"
    if side_dir.is_dir():
        for path in sorted(side_dir.glob(f"*{side_token}*.json")):
            stem = path.stem
            idx = stem.find(side_token)
            if idx > 0:
                _add(stem[:idx])

    return sorted(found)


def _symbol_profile(bars: Sequence[Bar], *, window: int = 60) -> tuple[float, float]:
    """基于截至 as_of 的近窗真实 K 线计算中位成交额与收益波动率。"""
    tail = list(bars[-max(2, int(window)) :])
    dollar_vols: list[float] = []
    closes: list[float] = []
    for bar in tail:
        close_px = float(bar.close)
        vol = float(bar.volume)
        if math.isfinite(close_px) and close_px > 0.0:
            closes.append(close_px)
            if math.isfinite(vol) and vol >= 0.0:
                dollar_vols.append(close_px * vol)
    liquidity = float(np.median(dollar_vols)) if dollar_vols else 0.0
    if len(closes) >= 2:
        close_arr = np.asarray(closes, dtype=float)
        rets = np.diff(close_arr) / close_arr[:-1]
        finite_rets = rets[np.isfinite(rets)]
        volatility = float(np.std(finite_rets, ddof=0)) if len(finite_rets) > 0 else 0.0
    else:
        volatility = 0.0
    return liquidity, volatility


def _assign_tertile_buckets(values_by_sym: Mapping[str, float]) -> dict[str, str]:
    """按确定性三分位把标的映射到 low / mid / high 桶。"""
    ordered = sorted(values_by_sym.keys(), key=lambda sym: (float(values_by_sym[sym]), sym))
    n = len(ordered)
    if n == 0:
        return {}
    if n == 1:
        return {ordered[0]: "mid"}
    if n == 2:
        return {ordered[0]: "low", ordered[1]: "high"}
    cut1 = n / 3.0
    cut2 = 2.0 * n / 3.0
    buckets: dict[str, str] = {}
    for idx, sym in enumerate(ordered):
        if idx < cut1:
            buckets[sym] = "low"
        elif idx < cut2:
            buckets[sym] = "mid"
        else:
            buckets[sym] = "high"
    return buckets


def _truncate_bars(raw_bars: Sequence[Bar], edge: Any) -> list[Bar]:
    kept = [bar for bar in raw_bars if edge is None or bar_ts(bar) <= edge]
    kept.sort(key=bar_ts)
    return kept


def sample_sleeve_symbols(
    runtime: Any,
    sleeve_id: str,
    *,
    as_of: str | None = None,
    sample_size: int = 15,
    mode: str = "stratified",
    symbols: Sequence[str] | None = None,
    exclude_watchlist: bool = False,
    min_bars: int = 120,
    bars_by_symbol: Mapping[str, Sequence[Bar]] | None = None,
    max_all: int = 200,
) -> dict[str, Any]:
    """从单条资产线的本地研究池按确定性规则抽样（默认 3x3 流动性×波动率分层）。"""
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return {
            "ok": False,
            "reason": "unknown_sleeve",
            "detail": f"未知资产线：{sid}",
            "sleeve_id": sid,
            "symbols": [],
            "items": [],
            "bars_by_symbol": {},
        }

    mode_clean = str(mode or "stratified").strip().lower()
    if mode_clean not in {"stratified", "symbols", "all"}:
        return {
            "ok": False,
            "reason": "invalid_mode",
            "detail": f"不支持的抽样模式：{mode}（仅支持 stratified / symbols / all）。",
            "sleeve_id": sid,
            "symbols": [],
            "items": [],
            "bars_by_symbol": {},
        }

    target_n = max(1, int(sample_size))
    min_bars_req = max(2, int(min_bars))
    all_cap = max(1, int(max_all))
    locked_cutoff = runtime.locked_as_of() if (runtime is not None and hasattr(runtime, "locked_as_of")) else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)
    edge = as_of_upper_bound(eff_as_of)

    requested_symbols: list[str] = []
    if symbols:
        seen_req: set[str] = set()
        for raw_sym in symbols:
            norm = str(raw_sym or "").strip().upper()
            if norm and norm not in seen_req:
                seen_req.add(norm)
                requested_symbols.append(norm)

    sleeve = SLEEVE_BY_ID[sid]
    tf = quote_timeframe(sid)
    raw_bars_map: dict[str, list[Bar]] = {}
    tape_by_symbol: dict[str, str] = {}
    using_local_disk = bars_by_symbol is None

    if bars_by_symbol is not None:
        default_tape = "binance_public" if sid == "crypto_spot" else "ibkr"
        for raw_sym, seq in bars_by_symbol.items():
            sym = str(raw_sym or "").strip().upper()
            if not sym or not seq:
                continue
            clipped = _truncate_bars(seq, edge)
            if clipped:
                raw_bars_map[sym] = clipped
                tape_by_symbol[sym] = default_tape
    else:
        data_dir = runtime.settings.pulsar_data_dir
        store = TapeStore(data_dir, sleeve.market_id)
        if mode_clean == "symbols" and requested_symbols:
            candidates = list(requested_symbols)
        else:
            candidates = _discover_local_symbols(data_dir, sid, sleeve.market_id, tf)
        for sym in candidates:
            loaded = store.load(sym, tf)
            bars_found: list[Bar] = []
            tape_name = ""
            if loaded and loaded.get("bars"):
                bars_found = list(loaded["bars"])
                tape_name = str(loaded.get("tape") or loaded.get("stored_tape") or "stored_tape")
            elif mode_clean == "symbols":
                packed = load_research_bars(data_dir, None, sym, sleeve_id=sid)
                if packed.get("bars"):
                    bars_found = list(packed["bars"])
                    tape_name = str(packed.get("tape") or "stored_tape")
            if not bars_found:
                continue
            clipped = _truncate_bars(bars_found, edge)
            if clipped:
                raw_bars_map[sym] = clipped
                tape_by_symbol[sym] = tape_name or "stored_tape"

    pit_filtered_n = 0
    if using_local_disk and sid == "us_equity" and raw_bars_map:
        pit_day = (
            edge.date().isoformat()
            if edge is not None
            else max(bar_ts(seq[-1]).date().isoformat() for seq in raw_bars_map.values() if seq)
        )
        pit_map = build_pit_membership_map(
            "us_equity",
            list(raw_bars_map.keys()),
            [pit_day],
            data_dir=runtime.settings.pulsar_data_dir,
        )
        if pit_map and pit_day in pit_map:
            allowed = pit_map[pit_day]
            before_n = len(raw_bars_map)
            raw_bars_map = {sym: seq for sym, seq in raw_bars_map.items() if sym in allowed}
            pit_filtered_n = before_n - len(raw_bars_map)

    eligible_bars: dict[str, list[Bar]] = {
        sym: seq for sym, seq in raw_bars_map.items() if len(seq) >= min_bars_req
    }
    universe_total_n = len(eligible_bars)

    if not eligible_bars:
        return {
            "ok": False,
            "reason": "no_eligible_symbols",
            "detail": f"{sid} 在 as_of={eff_as_of or '最新'} 下没有达到 {min_bars_req} 根 K 线的可用标的。",
            "sleeve_id": sid,
            "mode": mode_clean,
            "as_of": eff_as_of,
            "sample_size": target_n,
            "min_bars": min_bars_req,
            "exclude_watchlist": bool(exclude_watchlist),
            "watchlist_fallback": False,
            "truncated": False,
            "max_all": all_cap,
            "pit_filtered_n": pit_filtered_n,
            "universe_total_n": 0,
            "eligible_pool_n": 0,
            "selected_n": 0,
            "watchlist_n": 0,
            "non_watchlist_n": 0,
            "symbols": [],
            "items": [],
            "bars_by_symbol": {},
            "vwap_source": "typical_price_fallback",
            "vwap_native_ratio": 0.0,
        }

    wl_set = _watchlist_symbols(runtime, sid)
    watchlist_fallback = False
    if exclude_watchlist:
        non_wl = {sym: seq for sym, seq in eligible_bars.items() if sym not in wl_set}
        if non_wl:
            pool_bars = non_wl
        else:
            pool_bars = dict(eligible_bars)
            watchlist_fallback = True
    else:
        pool_bars = dict(eligible_bars)

    liq_by_sym: dict[str, float] = {}
    vol_by_sym: dict[str, float] = {}
    for sym in sorted(pool_bars.keys()):
        liq, vol = _symbol_profile(pool_bars[sym], window=60)
        liq_by_sym[sym] = liq
        vol_by_sym[sym] = vol

    liq_buckets = _assign_tertile_buckets(liq_by_sym)
    vol_buckets = _assign_tertile_buckets(vol_by_sym)

    truncated = False
    if mode_clean == "symbols":
        selected_syms = [sym for sym in requested_symbols if sym in pool_bars]
    elif mode_clean == "all":
        all_sorted = sorted(pool_bars.keys())
        if len(all_sorted) > all_cap:
            selected_syms = all_sorted[:all_cap]
            truncated = True
        else:
            selected_syms = all_sorted
    else:
        cells: dict[tuple[str, str], list[str]] = {cell: [] for cell in _CELL_ORDER}
        for sym in sorted(pool_bars.keys()):
            cell_key = (liq_buckets[sym], vol_buckets[sym])
            cells[cell_key].append(sym)
        for cell_key in cells:
            cells[cell_key].sort(key=lambda sym: (-liq_by_sym[sym], sym))

        desired = min(target_n, len(pool_bars))
        selected_syms = []
        round_idx = 0
        while len(selected_syms) < desired:
            added_any = False
            for cell_key in _CELL_ORDER:
                bucket_syms = cells[cell_key]
                if round_idx < len(bucket_syms):
                    selected_syms.append(bucket_syms[round_idx])
                    added_any = True
                    if len(selected_syms) >= desired:
                        break
            if not added_any:
                break
            round_idx += 1

    if not selected_syms:
        return {
            "ok": False,
            "reason": "no_eligible_symbols",
            "detail": f"{sid} 按模式 {mode_clean} 未匹配到合格标的。",
            "sleeve_id": sid,
            "mode": mode_clean,
            "as_of": eff_as_of,
            "sample_size": target_n,
            "min_bars": min_bars_req,
            "exclude_watchlist": bool(exclude_watchlist),
            "watchlist_fallback": watchlist_fallback,
            "truncated": False,
            "max_all": all_cap,
            "pit_filtered_n": pit_filtered_n,
            "universe_total_n": universe_total_n,
            "eligible_pool_n": len(pool_bars),
            "selected_n": 0,
            "watchlist_n": 0,
            "non_watchlist_n": 0,
            "symbols": [],
            "items": [],
            "bars_by_symbol": {},
            "vwap_source": "typical_price_fallback",
            "vwap_native_ratio": 0.0,
        }

    selected_bars = {sym: pool_bars[sym] for sym in selected_syms}
    items = [
        {
            "symbol": sym,
            "bars_n": len(selected_bars[sym]),
            "liquidity": round(float(liq_by_sym[sym]), 4),
            "volatility": round(float(vol_by_sym[sym]), 6),
            "liq_bucket": liq_buckets[sym],
            "vol_bucket": vol_buckets[sym],
            "in_watchlist": sym in wl_set,
            "tape": tape_by_symbol.get(sym, "stored_tape"),
        }
        for sym in selected_syms
    ]
    flat_bars = [bar for sym in selected_syms for bar in selected_bars[sym]]
    vwap_stats = _vwap_stats_from_bars(flat_bars)

    return {
        "ok": True,
        "sleeve_id": sid,
        "mode": mode_clean,
        "as_of": eff_as_of,
        "sample_size": target_n,
        "min_bars": min_bars_req,
        "exclude_watchlist": bool(exclude_watchlist),
        "watchlist_fallback": watchlist_fallback,
        "truncated": truncated,
        "max_all": all_cap,
        "pit_filtered_n": pit_filtered_n,
        "universe_total_n": universe_total_n,
        "eligible_pool_n": len(pool_bars),
        "selected_n": len(selected_syms),
        "watchlist_n": sum(1 for item in items if item["in_watchlist"]),
        "non_watchlist_n": sum(1 for item in items if not item["in_watchlist"]),
        "symbols": selected_syms,
        "items": items,
        "bars_by_symbol": selected_bars,
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
    }


def _group_bucket_stats(rows: list[dict[str, Any]], bucket_key: str) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for bucket in _BUCKETS:
        sub = [row for row in rows if row.get(bucket_key) == bucket]
        if not sub:
            grouped[bucket] = {
                "n": 0,
                "median_sharpe": None,
                "positive_sharpe_ratio": 0.0,
                "beat_incumbent_ratio": 0.0,
            }
            continue
        sharpes = [float(row["sharpe"]) for row in sub]
        pos_n = sum(1 for val in sharpes if val > 0.0)
        beat_n = sum(1 for row in sub if row.get("beat_incumbent"))
        grouped[bucket] = {
            "n": len(sub),
            "median_sharpe": round(float(np.median(sharpes)), 4),
            "positive_sharpe_ratio": round(pos_n / float(len(sub)), 4),
            "beat_incumbent_ratio": round(beat_n / float(len(sub)), 4),
        }
    return grouped


def _rank_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row["symbol"],
        "sharpe": row["sharpe"],
        "net_return": row["net_return"],
        "max_drawdown": row["max_drawdown"],
        "trades": row["trades"],
        "beat_incumbent": row["beat_incumbent"],
        "in_watchlist": row["in_watchlist"],
        "vol_bucket": row["vol_bucket"],
        "liq_bucket": row["liq_bucket"],
    }


def screen_universe_alpha(
    runtime: Any,
    *,
    sleeve_id: str,
    expr: str,
    hypothesis: str = "",
    sample_size: int = 15,
    mode: str = "stratified",
    symbols: Sequence[str] | None = None,
    exclude_watchlist: bool = False,
    entry: float = 0.5,
    exit: float = 0.0,
    zscore_window: int = 60,
    hold: bool = True,
    as_of: str | None = None,
    dsr_min: float = 0.95,
    bars_by_symbol: Mapping[str, Sequence[Bar]] | None = None,
) -> dict[str, Any]:
    """在本地离线沙箱中对全池代表样本批量运行单标的 Alpha DSL 初筛，绝不下单。"""
    sid = str(sleeve_id or "").strip()
    live_enabled = bool(runtime.settings.live_enabled()) if runtime is not None else False
    if sid not in SLEEVE_BY_ID:
        return {
            "ok": False,
            "reason": "unknown_sleeve",
            "detail": f"未知资产线：{sid}",
            "sleeve_id": sid,
            "placed_fills": False,
            "live_enabled": live_enabled,
        }

    try:
        compiled = compile_alpha_dsl(expr)
    except AlphaDslError as exc:
        return {
            "ok": False,
            "reason": exc.code,
            "detail": exc.message,
            "sleeve_id": sid,
            "expr": expr,
            "placed_fills": False,
            "live_enabled": live_enabled,
        }

    if compiled.uses_cross_section:
        return {
            "ok": False,
            "reason": "cs_requires_panel",
            "detail": "单标的批量筛选不支持横截面算子 cs_*，请改用时序算子 ts_* 或横截面探索。",
            "sleeve_id": sid,
            "expr": expr,
            "placed_fills": False,
            "live_enabled": live_enabled,
        }

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)

    sampled = sample_sleeve_symbols(
        runtime,
        sid,
        as_of=eff_as_of,
        sample_size=sample_size,
        mode=mode,
        symbols=symbols,
        exclude_watchlist=exclude_watchlist,
        min_bars=200,
        bars_by_symbol=bars_by_symbol,
    )
    if not sampled.get("ok"):
        return {
            "ok": False,
            "reason": str(sampled.get("reason") or "no_eligible_symbols"),
            "detail": str(sampled.get("detail") or f"{sid} 无可用标的进行批量筛选。"),
            "sleeve_id": sid,
            "expr": compiled.expr,
            "canonical_expr": compiled.canonical_expr,
            "hypothesis": hypothesis.strip(),
            "mode": str(mode or "stratified").strip().lower(),
            "as_of": eff_as_of,
            "universe_total_n": int(sampled.get("universe_total_n") or 0),
            "tested_n": 0,
            "failed_n": 0,
            "watchlist_n": 0,
            "non_watchlist_n": 0,
            "vwap_source": "typical_price_fallback",
            "vwap_native_ratio": 0.0,
            "placed_fills": False,
            "live_enabled": live_enabled,
        }

    sleeve = SLEEVE_BY_ID[sid]
    tf = quote_timeframe(sid)
    periods = periods_for_sleeve(sid, tf)
    baseline = _incumbent_for_sleeve(runtime, sid)
    n_trials = max(1, int(runtime.db.get_trial_counter(sid) or 1))
    params = {
        "expr": compiled.canonical_expr,
        "entry": float(entry),
        "exit": float(exit),
        "zscore_window": max(0, int(zscore_window)),
        "hold": bool(hold),
    }
    spec = FactorSpec(
        id=f"dsl_{compiled.ast_hash[:12]}",
        name=(hypothesis.strip()[:60] or f"DSL {compiled.ast_hash[:8]}"),
        family="dsl",
        kind="alpha_dsl",
        params=params,
        description=hypothesis.strip() or compiled.canonical_expr,
        complexity=compiled.complexity,
        source="Alpha DSL 全池批量筛选",
    )

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    tested_bars: list[Bar] = []

    for item in sampled["items"]:
        sym = str(item["symbol"])
        bar_list = list(sampled["bars_by_symbol"][sym])
        try:
            raw_score = compiled.evaluate(bars_to_arrays(bar_list))
        except AlphaDslError as exc:
            errors.append({"symbol": sym, "reason": exc.code, "detail": exc.message})
            continue
        except Exception as exc:  # noqa: BLE001
            errors.append({"symbol": sym, "reason": "eval_error", "detail": str(exc)[:160]})
            continue

        report = evaluate_factor(
            spec,
            bar_list,
            sleeve.fee_bps,
            baseline,
            sleeve_id=sid,
            periods_per_year=periods,
            n_trials=n_trials,
            score=raw_score,
            strict_dsr=True,
            dsr_min=float(dsr_min),
        )
        m = report.metrics
        if "sharpe" not in m:
            errors.append(
                {
                    "symbol": sym,
                    "reason": str(report.reasons[0] if report.reasons else "eval_failed"),
                    "detail": f"{sym} 回测未产出有效指标。",
                }
            )
            continue

        sharpe = float(m.get("sharpe") or 0.0)
        baseline_sharpe = float(m.get("baseline_sharpe") or 0.0)
        excess_sharpe = float(m.get("excess_sharpe") if m.get("excess_sharpe") is not None else (sharpe - baseline_sharpe))
        net_return = float(m.get("total_return") or 0.0)
        max_drawdown = float(m.get("max_drawdown") or 0.0)
        trades = int(m.get("trades") or 0)
        validation = dict(m.get("validation") or {})
        dsr = float(validation.get("dsr") or 0.0)
        rank_ic_oos = float(validation.get("rank_ic_oos") or 0.0)
        beat_incumbent = bool(excess_sharpe > 0.0)

        tested_bars.extend(bar_list)
        results.append(
            {
                "symbol": sym,
                "bars_n": len(bar_list),
                "sharpe": round(sharpe, 4),
                "baseline_sharpe": round(baseline_sharpe, 4),
                "excess_sharpe": round(excess_sharpe, 4),
                "net_return": round(net_return, 6),
                "max_drawdown": round(max_drawdown, 6),
                "trades": trades,
                "dsr": round(dsr, 4),
                "rank_ic_oos": round(rank_ic_oos, 4),
                "beat_incumbent": beat_incumbent,
                "passed_gate": bool(report.passed),
                "in_watchlist": bool(item["in_watchlist"]),
                "vol_bucket": str(item["vol_bucket"]),
                "liq_bucket": str(item["liq_bucket"]),
                "tape": str(item["tape"]),
            }
        )

    tested_n = len(results)
    failed_n = len(errors)
    if tested_n == 0:
        return {
            "ok": False,
            "reason": "all_symbols_failed",
            "detail": f"{sid} 本次筛选全部 {failed_n} 只标的均未能完成回测。",
            "sleeve_id": sid,
            "expr": compiled.expr,
            "canonical_expr": compiled.canonical_expr,
            "hypothesis": hypothesis.strip(),
            "mode": str(sampled["mode"]),
            "as_of": eff_as_of,
            "universe_total_n": int(sampled["universe_total_n"]),
            "tested_n": 0,
            "failed_n": failed_n,
            "watchlist_n": 0,
            "non_watchlist_n": 0,
            "vwap_source": "typical_price_fallback",
            "vwap_native_ratio": 0.0,
            "errors": errors,
            "placed_fills": False,
            "live_enabled": live_enabled,
        }

    sharpes = np.asarray([row["sharpe"] for row in results], dtype=float)
    net_returns = np.asarray([row["net_return"] for row in results], dtype=float)
    drawdowns = np.asarray([row["max_drawdown"] for row in results], dtype=float)
    positive_sharpe_n = sum(1 for row in results if row["sharpe"] > 0.0)
    beat_incumbent_n = sum(1 for row in results if row["beat_incumbent"])

    summary = {
        "positive_sharpe_n": positive_sharpe_n,
        "positive_sharpe_ratio": round(positive_sharpe_n / float(tested_n), 4),
        "beat_incumbent_n": beat_incumbent_n,
        "beat_incumbent_ratio": round(beat_incumbent_n / float(tested_n), 4),
        "median_sharpe": round(float(np.median(sharpes)), 4),
        "p25_sharpe": round(float(np.percentile(sharpes, 25)), 4),
        "p75_sharpe": round(float(np.percentile(sharpes, 75)), 4),
        "median_net_return": round(float(np.median(net_returns)), 6),
        "median_max_drawdown": round(float(np.median(drawdowns)), 6),
    }

    by_volatility = _group_bucket_stats(results, "vol_bucket")
    by_liquidity = _group_bucket_stats(results, "liq_bucket")

    ranked_desc = sorted(results, key=lambda row: (-row["sharpe"], row["symbol"]))
    ranked_asc = sorted(results, key=lambda row: (row["sharpe"], row["symbol"]))
    top_symbols = [_rank_row(row) for row in ranked_desc[:5]]
    bottom_symbols = [_rank_row(row) for row in ranked_asc[:5]]
    vwap_stats = _vwap_stats_from_bars(tested_bars)

    return {
        "ok": True,
        "placed_fills": False,
        "live_enabled": live_enabled,
        "sleeve_id": sid,
        "expr": compiled.expr,
        "canonical_expr": compiled.canonical_expr,
        "ast_hash": compiled.ast_hash,
        "hypothesis": hypothesis.strip(),
        "incumbent_id": baseline.id,
        "mode": str(sampled["mode"]),
        "as_of": eff_as_of,
        "exclude_watchlist": bool(exclude_watchlist),
        "watchlist_fallback": bool(sampled["watchlist_fallback"]),
        "truncated": bool(sampled["truncated"]),
        "universe_total_n": int(sampled["universe_total_n"]),
        "tested_n": tested_n,
        "failed_n": failed_n,
        "watchlist_n": sum(1 for row in results if row["in_watchlist"]),
        "non_watchlist_n": sum(1 for row in results if not row["in_watchlist"]),
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
        "summary": summary,
        "by_volatility": by_volatility,
        "by_liquidity": by_liquidity,
        "top_symbols": top_symbols,
        "bottom_symbols": bottom_symbols,
        "results": ranked_desc,
        "errors": errors,
    }
