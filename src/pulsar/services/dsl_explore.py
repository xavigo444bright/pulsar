"""Alpha DSL 沙箱自由探索与人审出口服务。

严守边界：
- 所有探索均在本地离线沙箱回测，绝不下模拟或实盘成交、绝不开主网、绝不改第二沙箱；
- 命中 experiment_cache 直接返回缓存，不重复回测也不重复递增试错计数；
- 未过审实验自动淘汰并记入失败记忆（promotion_eligible=False）；
- 仅过审实验可通过 propose_dsl_freeze 报备为待人审目录马（status="proposed"），须人明确准许后才进目录。
"""

from __future__ import annotations

import hashlib
import math
import statistics
import uuid
from typing import Any

from pulsar.backtest.cross_sectional import MarketPanel, build_panel, run_cross_sectional
from pulsar.backtest.engine import periods_for_sleeve
from pulsar.backtest.gates import evaluate_factor
from pulsar.datawarehouse.features import align_features_to_panel
from pulsar.markets.qualify import qualify_research_bars
from pulsar.markets.research_snapshot import load_research_bars
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.markets.tapes import TapeStore, is_research_tape
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.research.failures import record_failure
from pulsar.research.honesty import audit_metrics
from pulsar.research.hybrid_memory import clamp_as_of
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import as_of_upper_bound, bar_ts
from pulsar.services.universe_screen import _vwap_stats_from_bars, _vwap_stats_from_panel
from pulsar.sleeves import SCREEN, SLEEVE_BY_ID, quote_timeframe, symbol_fits_sleeve

COST_MODEL_VERSION = "v1"


def _load_bars_for_explore(
    runtime: Any,
    sleeve_id: str,
    symbol: str,
    *,
    as_of: str | None = None,
    bars_override: list[Bar] | None = None,
    tape_override: str | None = None,
) -> tuple[list[Bar], str]:
    sleeve = SLEEVE_BY_ID[sleeve_id]
    tf = quote_timeframe(sleeve_id)
    if bars_override is not None:
        bars = list(bars_override)
        tape = str(tape_override or "binance_public" if sleeve_id == "crypto_spot" else (tape_override or "ibkr"))
    else:
        market = runtime.markets.get(sleeve.market_id)
        packed = load_research_bars(
            runtime.settings.pulsar_data_dir,
            market,
            symbol,
            sleeve_id=sleeve_id,
        )
        bars = list(packed.get("bars") or [])
        tape = str(packed.get("tape") or "")
        if not bars:
            store = TapeStore(runtime.settings.pulsar_data_dir, sleeve.market_id)
            loaded = store.load(symbol, tf)
            if loaded and loaded.get("bars"):
                bars = list(loaded["bars"])
                tape = str(loaded.get("tape") or loaded.get("stored_tape") or "stored_tape")
        if not bars and market is not None:
            try:
                bars = list(market.candles(symbol, timeframe=tf, limit=1000) or [])
            except Exception:  # noqa: BLE001
                bars = []
            tape = str(
                getattr(market, "tape_source", None)
                or getattr(market, "_last_tape", None)
                or "synthetic"
            )

    edge = as_of_upper_bound(as_of)
    if edge is not None and bars:
        bars = [bar for bar in bars if bar_ts(bar) <= edge]
    return bars, (tape or "synthetic")


def _incumbent_for_sleeve(runtime: Any, sleeve_id: str) -> FactorSpec:
    champ_id = runtime.db.champion_factor(sleeve_id) or BASELINE_ID
    spec = spec_by_id(champ_id)
    if spec is None:
        spec = spec_by_id(BASELINE_ID)
    assert spec is not None
    return spec


def _make_cache_key(
    *,
    ast_hash: str,
    sleeve_id: str,
    symbol: str,
    as_of: str | None,
    bars: list[Bar],
    entry: float,
    exit_thr: float,
    zscore_window: int,
    hold: bool,
    dsr_min: float,
) -> str:
    bars_fp = (
        f"{len(bars)}:{bar_ts(bars[0]).isoformat()}:{bar_ts(bars[-1]).isoformat()}:{bars[-1].close:.6f}"
        if bars
        else "empty"
    )
    raw = "|".join(
        [
            ast_hash,
            sleeve_id,
            symbol,
            str(as_of or ""),
            bars_fp,
            f"{entry:.6f}",
            f"{exit_thr:.6f}",
            str(zscore_window),
            "1" if hold else "0",
            f"{dsr_min:.4f}",
            COST_MODEL_VERSION,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def explore_alpha_dsl(
    runtime: Any,
    *,
    sleeve_id: str,
    expr: str,
    hypothesis: str = "",
    symbol: str | None = None,
    entry: float = 0.5,
    exit: float = 0.0,
    zscore_window: int = 60,
    hold: bool = True,
    as_of: str | None = None,
    dsr_min: float = 0.95,
    bars: list[Bar] | None = None,
    tape: str | None = None,
) -> dict[str, Any]:
    """在本地隔离沙箱中编译、去重、回测并严格统计审计一条 Alpha DSL 表达式。"""
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sid}"}
    sleeve = SLEEVE_BY_ID[sid]
    sym = str(symbol or "").strip().upper() or sleeve.symbol
    if not symbol_fits_sleeve(sid, sym):
        return {
            "ok": False,
            "reason": "symbol_sleeve_mismatch",
            "detail": f"{sym} 不属于 {sid}，禁止跨资产线探索。",
        }

    try:
        compiled = compile_alpha_dsl(expr)
    except AlphaDslError as exc:
        return {"ok": False, "reason": exc.code, "detail": exc.message}

    if compiled.uses_cross_section:
        return {
            "ok": False,
            "reason": "cs_requires_panel",
            "detail": "单标的沙箱探索不支持横截面算子 cs_*，请改用时序算子 ts_*。",
        }

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)

    bar_list, tape_name = _load_bars_for_explore(
        runtime,
        sid,
        sym,
        as_of=eff_as_of,
        bars_override=bars,
        tape_override=tape,
    )
    if len(bar_list) < 200:
        return {
            "ok": False,
            "reason": "insufficient_bars",
            "detail": f"{sym} 可用 K 线仅 {len(bar_list)} 根（至少需要 200 根）。",
            "sleeve_id": sid,
            "symbol": sym,
            "as_of": eff_as_of,
            "bars": len(bar_list),
            "tape": tape_name,
        }

    ent = float(entry)
    ext = float(exit)
    zw = max(0, int(zscore_window))
    hold_flag = bool(hold)
    dsr_floor = float(dsr_min)
    vwap_stats = _vwap_stats_from_bars(bar_list)

    cache_key = _make_cache_key(
        ast_hash=compiled.ast_hash,
        sleeve_id=sid,
        symbol=sym,
        as_of=eff_as_of,
        bars=bar_list,
        entry=ent,
        exit_thr=ext,
        zscore_window=zw,
        hold=hold_flag,
        dsr_min=dsr_floor,
    )
    cached = runtime.db.get_experiment_cache(cache_key)
    if cached is not None:
        metrics = dict(cached.get("metrics") or {})
        validation = dict(cached.get("validation") or {})
        passed = bool(cached.get("passed"))
        honesty = audit_metrics(metrics, sleeve_id=sid, symbol=sym)
        vwap_src = str(metrics.get("vwap_source") or vwap_stats["vwap_source"])
        vwap_ratio = float(
            metrics["vwap_native_ratio"]
            if metrics.get("vwap_native_ratio") is not None
            else vwap_stats["vwap_native_ratio"]
        )
        return {
            "ok": True,
            "cache_hit": True,
            "experiment_id": cached["experiment_id"],
            "sleeve_id": sid,
            "symbol": sym,
            "expr": cached["expr_text"],
            "canonical_expr": compiled.canonical_expr,
            "ast_hash": compiled.ast_hash,
            "hypothesis": cached.get("hypothesis") or hypothesis,
            "as_of": cached.get("as_of"),
            "passed": passed,
            "can_propose_freeze": passed,
            "critique_code": cached.get("critique_code") or validation.get("critique_code"),
            "critique_zh": validation.get("critique_zh") or "",
            "vwap_source": vwap_src,
            "vwap_native_ratio": vwap_ratio,
            "metrics": metrics,
            "validation": validation,
            "honesty": honesty,
            "n_trials": runtime.db.get_trial_counter(sid),
            "placed_fills": False,
        }

    try:
        raw_score = compiled.evaluate(bars_to_arrays(bar_list))
    except AlphaDslError as exc:
        return {"ok": False, "reason": exc.code, "detail": exc.message}

    n_trials = runtime.db.increment_trial_counter(sid)
    params = {
        "expr": compiled.canonical_expr,
        "entry": ent,
        "exit": ext,
        "zscore_window": zw,
        "hold": hold_flag,
    }
    spec = FactorSpec(
        id=f"dsl_{compiled.ast_hash[:12]}",
        name=(hypothesis.strip()[:60] or f"DSL {compiled.ast_hash[:8]}"),
        family="dsl",
        kind="alpha_dsl",
        params=params,
        description=hypothesis.strip() or compiled.canonical_expr,
        complexity=compiled.complexity,
        source="Alpha DSL 沙箱探索",
    )
    baseline = _incumbent_for_sleeve(runtime, sid)
    tf = quote_timeframe(sid)
    periods = periods_for_sleeve(sid, tf)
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
        dsr_min=dsr_floor,
    )
    metrics = dict(report.metrics)
    metrics["tape"] = tape_name
    metrics["sleeve_id"] = sid
    metrics["symbol"] = sym
    metrics["sentiment_used"] = False
    metrics["look_ahead"] = False
    metrics["execution_clock"] = {
        "backtest": "next_bar_close",
        "paper": "next_bar_open_plus_costs",
    }
    metrics["as_of"] = eff_as_of
    metrics["n_trials"] = n_trials
    metrics["vwap_source"] = vwap_stats["vwap_source"]
    metrics["vwap_native_ratio"] = vwap_stats["vwap_native_ratio"]

    honesty = audit_metrics(metrics, sleeve_id=sid, symbol=sym)
    reasons = list(report.reasons)
    passed = bool(report.passed and honesty["ok"])
    validation = dict(metrics.get("validation") or {})
    if not honesty["ok"]:
        if "honesty_audit_failed" not in reasons:
            reasons.append("honesty_audit_failed")
        gap_text = "；".join(str(g) for g in (honesty.get("gaps") or []) if g)
        critique_code = "honesty_audit_failed"
        critique_zh = (
            f"诚实审计未通过：{gap_text}"
            if gap_text
            else "诚实审计未通过，不得作为有效研究结果。"
        )
        validation["critique_code"] = critique_code
        validation["critique_zh"] = critique_zh
        metrics["validation"] = validation
        metrics["critique_code"] = critique_code
        metrics["critique_zh"] = critique_zh
    else:
        critique_code = str(metrics.get("critique_code") or ("passed" if passed else "did_not_beat_incumbent"))
        critique_zh = str(metrics.get("critique_zh") or "")

    experiment_id = f"exp_{uuid.uuid4().hex[:12]}"
    runtime.db.put_experiment_cache(
        cache_key=cache_key,
        experiment_id=experiment_id,
        sleeve_id=sid,
        symbol=sym,
        ast_hash=compiled.ast_hash,
        expr_text=compiled.canonical_expr,
        hypothesis=hypothesis.strip(),
        as_of=eff_as_of,
        params=params,
        metrics=metrics,
        validation=validation,
        critique_code=critique_code,
        passed=passed,
    )

    if not passed:
        record_failure(
            runtime.db,
            spec,
            sid,
            critique_code,
            conditions={
                "symbol": sym,
                "experiment_id": experiment_id,
                "expr": compiled.canonical_expr,
                "dsr": validation.get("dsr"),
                "critique_zh": critique_zh,
                "as_of": eff_as_of,
            },
        )
        if hasattr(runtime, "memory_index") and runtime.memory_index is not None:
            try:
                runtime.memory_index.upsert_doc(
                    source_table="memories",
                    source_id=experiment_id,
                    sleeve_id=sid,
                    symbol=sym,
                    kind="failure_memory",
                    title=f"DSL 淘汰 · {compiled.canonical_expr[:80]}",
                    body=f"原因：{critique_code}（{critique_zh}）；DSR={float(validation.get('dsr') or 0.0):.3f}",
                    published_at=eff_as_of or bar_ts(bar_list[-1]).isoformat(),
                    champion_id=baseline.id,
                )
            except Exception:  # noqa: BLE001
                pass

    return {
        "ok": True,
        "cache_hit": False,
        "experiment_id": experiment_id,
        "sleeve_id": sid,
        "symbol": sym,
        "expr": compiled.expr,
        "canonical_expr": compiled.canonical_expr,
        "ast_hash": compiled.ast_hash,
        "hypothesis": hypothesis.strip(),
        "as_of": eff_as_of,
        "passed": passed,
        "can_propose_freeze": passed,
        "reasons": reasons,
        "critique_code": critique_code,
        "critique_zh": critique_zh,
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
        "metrics": metrics,
        "validation": validation,
        "honesty": honesty,
        "n_trials": n_trials,
        "placed_fills": False,
    }


def propose_dsl_freeze(
    runtime: Any,
    *,
    experiment_id: str,
    name: str = "",
    hypothesis: str = "",
) -> dict[str, Any]:
    """仅允许已过审的 Alpha DSL 沙箱实验报备为待人审目录马，绝不自动准许或下单。"""
    exp_id = str(experiment_id or "").strip()
    if not exp_id:
        return {"ok": False, "reason": "missing_experiment_id", "detail": "请提供 experiment_id。"}
    row = runtime.db.get_experiment_by_id(exp_id)
    if row is None:
        return {"ok": False, "reason": "unknown_experiment", "detail": f"未找到沙箱实验：{exp_id}"}
    if not row.get("passed"):
        return {
            "ok": False,
            "reason": "experiment_not_passed",
            "detail": f"实验 {exp_id} 未通过严苛统计审核（{row.get('critique_code')}），禁止报备冻结。",
            "experiment_id": exp_id,
            "critique_code": row.get("critique_code"),
        }

    sleeve_id = str(row.get("sleeve_id") or "")
    expr = str(row.get("expr_text") or "")
    params = dict(row.get("params") or {})
    is_ml = bool(params.get("model_type") or str(params.get("eval_mode") or "").startswith("ml_"))
    validation = dict(row.get("validation") or {})
    dsr = float(validation.get("dsr") or 0.0)
    if is_ml:
        model_type = str(params.get("model_type") or "ridge")
        feat_list = [str(item) for item in (params.get("feature_exprs") or []) if item]
        summary_expr = expr or f"ML({model_type}): " + " ; ".join(feat_list[:6])
        label = " ".join(str(name or "").split()) or f"ML({model_type}) {exp_id[-6:]}"
        note_text = (
            " ".join(str(hypothesis or "").split())
            or str(row.get("hypothesis") or "").strip()
            or f"滚动隔离 ML 沙箱实验 {exp_id}（{model_type}，特征：{', '.join(feat_list[:4])}）已过审，待人审准许后安排后续流程。"
        )
        source = f"滚动 ML 沙箱验证 ({exp_id}, {model_type}, DSR={dsr:.3f})"
        proposed = runtime.propose_horse(
            name=label,
            kind="ml_rolling",
            params=params,
            source=source,
            note=note_text,
            formula_text=summary_expr,
            sleeve_id=sleeve_id or None,
        )
    else:
        params["expr"] = expr
        label = " ".join(str(name or "").split()) or f"DSL {exp_id[-6:]}"
        note_text = (
            " ".join(str(hypothesis or "").split())
            or str(row.get("hypothesis") or "").strip()
            or f"Alpha DSL 沙箱实验 {exp_id} 已过审，待人审准许进入目录与第二沙箱实测。"
        )
        source = f"Alpha DSL 沙箱验证 ({exp_id}, DSR={dsr:.3f})"

        proposed = runtime.propose_horse(
            name=label,
            kind="alpha_dsl",
            params=params,
            source=source,
            note=note_text,
            formula_text=expr,
            sleeve_id=sleeve_id or None,
        )
    return {
        **proposed,
        "experiment_id": exp_id,
        "sleeve_id": sleeve_id,
        "awaiting_human_grant": True,
        "placed_fills": False,
    }


def _slice_panel_as_of(panel: MarketPanel, as_of: str | None) -> MarketPanel:
    edge = as_of_upper_bound(as_of)
    if edge is None or not panel.timestamps:
        return panel
    keep = [i for i, dt in enumerate(panel.timestamps) if dt <= edge]
    if len(keep) == len(panel.timestamps):
        return panel
    idx = keep
    return MarketPanel(
        timestamps=tuple(panel.timestamps[i] for i in idx),
        symbols=panel.symbols,
        arrays={k: v[idx] for k, v in panel.arrays.items()},
        tradable_mask=panel.tradable_mask[idx],
        sleeve_id=panel.sleeve_id,
        timeframe=panel.timeframe,
        periods_per_year=panel.periods_per_year,
        as_of=str(as_of),
        vwap_native_ratio=panel.vwap_native_ratio,
        vwap_source=panel.vwap_source,
    )


def normalize_max_symbols(raw: Any) -> int | None:
    """规整可选标的上限：非法值、布尔值或非正整数回退 None（全池），正整数下限为 2。"""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    return max(2, val)


def _bar_dollar_volume(bar: Bar) -> float:
    close = float(bar.close) if bar.close is not None else math.nan
    vol = float(bar.volume) if bar.volume is not None else math.nan
    if not (math.isfinite(close) and close > 0.0 and math.isfinite(vol) and vol > 0.0):
        return 0.0
    return close * vol


def _select_top_liquid_symbols(
    loaded_map: dict[str, list[Bar]],
    *,
    max_symbols: Any,
    as_of: str | None = None,
    lookback: int = 60,
) -> dict[str, list[Bar]]:
    """按截至 as_of 的近 60 根 K 线中位成交额降序选取流动性最强的标的（同值按代码升序）。"""
    cap = normalize_max_symbols(max_symbols)
    if cap is None or len(loaded_map) <= cap:
        return loaded_map

    edge = as_of_upper_bound(as_of)
    window = max(1, int(lookback))
    scored: list[tuple[int, float, str]] = []
    for sym, bars in loaded_map.items():
        if edge is not None:
            eligible = [b for b in bars if bar_ts(b) <= edge]
        else:
            eligible = list(bars)
        if not eligible:
            scored.append((1, 0.0, sym))
            continue
        eligible.sort(key=bar_ts)
        tail = eligible[-window:]
        median_dv = float(statistics.median(_bar_dollar_volume(b) for b in tail))
        scored.append((0, -median_dv, sym))

    scored.sort()
    chosen = [sym for _, _, sym in scored[:cap]]
    return {sym: loaded_map[sym] for sym in chosen}


def _panel_fingerprint(panel: MarketPanel) -> str:
    """生成含标的规模与完整标的清单哈希的面板指纹，防止不同标的池缓存误命中。"""
    symbols_hash = hashlib.sha256(",".join(panel.symbols).encode("utf-8")).hexdigest()[:16]
    return (
        f"{len(panel.timestamps)}:{len(panel.symbols)}:{symbols_hash}:"
        f"{panel.timestamps[0].isoformat()}:{panel.timestamps[-1].isoformat()}"
    )


def _make_cs_cache_key(
    *,
    ast_hash: str,
    sleeve_id: str,
    as_of: str | None,
    panel: MarketPanel,
    rebalance_every: int,
    top_q: float,
    hold_q: float,
    weight_mode: str,
    dsr_min: float,
) -> str:
    panel_fp = _panel_fingerprint(panel)
    raw_key = "|".join(
        [
            "cross_sectional",
            ast_hash,
            sleeve_id,
            str(as_of or ""),
            panel_fp,
            str(rebalance_every),
            f"{float(top_q):.4f}",
            f"{float(hold_q):.4f}",
            str(weight_mode),
            f"{float(dsr_min):.4f}",
            COST_MODEL_VERSION,
        ]
    )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _load_local_tape_map(
    store: TapeStore,
    sleeve_id: str,
    timeframe: str,
    symbols: list[str] | tuple[str, ...] | None,
) -> tuple[dict[str, list[Bar]], str]:
    """单次读盘加载本地研究标的 K 线，避免扫描目录与回测重复读 JSON 两次。"""
    loaded_map: dict[str, list[Bar]] = {}
    tape_label = ""

    if symbols:
        seen: set[str] = set()
        for raw_sym in symbols:
            sym = str(raw_sym).strip().upper()
            if not sym or sym in seen:
                continue
            seen.add(sym)
            packed = store.load(sym, timeframe)
            if packed and packed.get("bars"):
                loaded_map[sym] = list(packed["bars"])
                if not tape_label:
                    tape_label = str(packed.get("tape") or "")
        if not tape_label:
            tape_label = "stored_tape" if loaded_map else "synthetic"
        return loaded_map, tape_label

    qualified_map: dict[str, list[Bar]] = {}
    qualified_tape = ""
    fallback_map: dict[str, list[Bar]] = {}
    fallback_tape = ""
    token = f"_{timeframe}"
    suffix = f"{token}.json"

    if store.root is not None and store.root.is_dir():
        seen_files: set[str] = set()
        for path in sorted(store.root.glob(f"*{suffix}")):
            stem = path.stem
            if not stem.endswith(token):
                continue
            sym = stem[: -len(token)].strip().upper()
            if not sym or sym in seen_files:
                continue
            seen_files.add(sym)
            packed = store.load(sym, timeframe)
            if not packed or not packed.get("bars"):
                continue
            bars = list(packed["bars"])
            cur_tape = str(packed.get("tape") or "")
            if is_research_tape(cur_tape) and qualify_research_bars(bars, timeframe=timeframe)["ok"]:
                qualified_map[sym] = bars
                if not qualified_tape:
                    qualified_tape = cur_tape
            else:
                fallback_map[sym] = bars
                if not fallback_tape:
                    fallback_tape = cur_tape

    if qualified_map:
        loaded_map = qualified_map
        tape_label = qualified_tape
    elif sleeve_id == "crypto_spot":
        for raw_sym in SCREEN.get("crypto_spot") or ("BTCUSDT",):
            sym = str(raw_sym).strip().upper()
            if not sym or sym in loaded_map:
                continue
            packed = store.load(sym, timeframe)
            if packed and packed.get("bars"):
                loaded_map[sym] = list(packed["bars"])
                if not tape_label:
                    tape_label = str(packed.get("tape") or "")
        if not loaded_map and fallback_map:
            loaded_map = fallback_map
            tape_label = fallback_tape
    elif fallback_map:
        loaded_map = fallback_map
        tape_label = fallback_tape

    if not tape_label:
        tape_label = "stored_tape" if loaded_map else "synthetic"
    return loaded_map, tape_label


def load_sleeve_panel(
    runtime: Any,
    sleeve_id: str,
    *,
    as_of: str | None = None,
    symbols: list[str] | tuple[str, ...] | None = None,
    bars_by_symbol: dict[str, list[Bar]] | None = None,
    max_symbols: int | None = None,
) -> tuple[MarketPanel | None, str]:
    """从本地 TapeStore 或给定 K 线字典加载 (T, N) 面板并按 PIT 对齐特征表。

    默认 max_symbols=None 加载本地全部可用研究标的；
    显式传入正整数 max_symbols 且标的数超出时，按截至 as_of 的近 60 根 K 线中位成交额降序截取。
    """
    sid = str(sleeve_id or "").strip()
    sleeve = SLEEVE_BY_ID.get(sid)
    if sleeve is None:
        return None, "unknown_sleeve"
    tf = quote_timeframe(sid)
    data_dir = runtime.settings.pulsar_data_dir

    if bars_by_symbol is not None:
        loaded_map = {
            str(sym).strip().upper(): list(blist)
            for sym, blist in bars_by_symbol.items()
            if str(sym).strip() and blist
        }
        tape_label = "binance_public" if sid == "crypto_spot" else "ibkr"
    else:
        store = TapeStore(data_dir, sleeve.market_id)
        loaded_map, tape_label = _load_local_tape_map(store, sid, tf, symbols)

    cap = normalize_max_symbols(max_symbols)
    if cap is not None:
        loaded_map = _select_top_liquid_symbols(
            loaded_map,
            max_symbols=cap,
            as_of=as_of,
        )

    if len(loaded_map) < 2:
        return None, tape_label or "missing"

    base_panel = build_panel(
        loaded_map,
        sleeve_id=sid,
        timeframe=tf,
        as_of=as_of,
        data_dir=data_dir if bars_by_symbol is None else None,
    )
    if not base_panel.timestamps:
        return None, tape_label
    feats = align_features_to_panel(
        runtime.db,
        sid,
        base_panel.symbols,
        base_panel.timestamps,
        as_of=as_of,
    )
    if feats:
        panel = MarketPanel(
            timestamps=base_panel.timestamps,
            symbols=base_panel.symbols,
            arrays={**base_panel.arrays, **feats},
            tradable_mask=base_panel.tradable_mask,
            sleeve_id=base_panel.sleeve_id,
            timeframe=base_panel.timeframe,
            periods_per_year=base_panel.periods_per_year,
            as_of=base_panel.as_of,
            vwap_native_ratio=base_panel.vwap_native_ratio,
            vwap_source=base_panel.vwap_source,
        )
    else:
        panel = base_panel
    return panel, tape_label


def explore_cross_sectional_dsl(
    runtime: Any,
    *,
    sleeve_id: str,
    expr: str,
    hypothesis: str = "",
    as_of: str | None = None,
    rebalance_every: int | None = None,
    top_q: float = 0.20,
    hold_q: float = 0.35,
    min_names: int = 2,
    max_names: int = 30,
    weight_mode: str = "equal",
    dsr_min: float = 0.95,
    panel: MarketPanel | None = None,
    bars_by_symbol: dict[str, list[Bar]] | None = None,
    symbols: list[str] | tuple[str, ...] | None = None,
    max_symbols: int | None = None,
    tape: str | None = None,
) -> dict[str, Any]:
    """在 2D 横截面面板上沙箱试算一条 Alpha DSL 表达式（幂等缓存 + 严苛审计，绝不下单）。"""
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return {"ok": False, "reason": "unknown_sleeve", "detail": f"未知资产线：{sid}"}
    try:
        compiled = compile_alpha_dsl(expr)
    except AlphaDslError as exc:
        return {"ok": False, "reason": exc.code, "detail": exc.message}

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)

    if panel is not None:
        active_panel = _slice_panel_as_of(panel, eff_as_of)
        tape_name = str(tape or ("binance_public" if sid == "crypto_spot" else "ibkr"))
    else:
        active_panel, loaded_tape = load_sleeve_panel(
            runtime,
            sid,
            as_of=eff_as_of,
            symbols=symbols,
            bars_by_symbol=bars_by_symbol,
            max_symbols=max_symbols,
        )
        tape_name = str(tape or loaded_tape)
        if active_panel is None:
            return {
                "ok": False,
                "reason": "insufficient_symbols",
                "detail": f"{sid} 本地可用标的不足 2 只，暂无法跑横截面回测。",
                "sleeve_id": sid,
                "as_of": eff_as_of,
                "tape": tape_name,
            }

    if len(active_panel.timestamps) < 60 or len(active_panel.symbols) < max(2, int(min_names)):
        return {
            "ok": False,
            "reason": "insufficient_bars",
            "detail": f"{sid} 横截面面板有效长度不足（{len(active_panel.timestamps)} 期 × {len(active_panel.symbols)} 只）。",
            "sleeve_id": sid,
            "as_of": eff_as_of,
            "bars": len(active_panel.timestamps),
            "symbols_n": len(active_panel.symbols),
            "tape": tape_name,
        }

    vwap_stats = _vwap_stats_from_panel(
        active_panel,
        source_panel=panel,
        bars_by_symbol=bars_by_symbol,
    )
    rebal = (
        max(1, int(rebalance_every))
        if rebalance_every is not None
        else (24 if active_panel.timeframe.startswith("1h") else 5)
    )
    cache_key = _make_cs_cache_key(
        ast_hash=compiled.ast_hash,
        sleeve_id=sid,
        as_of=eff_as_of,
        panel=active_panel,
        rebalance_every=rebal,
        top_q=float(top_q),
        hold_q=float(hold_q),
        weight_mode=str(weight_mode),
        dsr_min=float(dsr_min),
    )
    cached = runtime.db.get_experiment_cache(cache_key)
    if cached is not None:
        metrics = dict(cached.get("metrics") or {})
        validation = dict(cached.get("validation") or {})
        passed = bool(cached.get("passed"))
        honesty = audit_metrics(metrics, sleeve_id=sid)
        vwap_src = str(metrics.get("vwap_source") or vwap_stats["vwap_source"])
        vwap_ratio = float(
            metrics["vwap_native_ratio"]
            if metrics.get("vwap_native_ratio") is not None
            else vwap_stats["vwap_native_ratio"]
        )
        return {
            "ok": True,
            "cache_hit": True,
            "eval_mode": "cross_sectional",
            "experiment_id": cached["experiment_id"],
            "sleeve_id": sid,
            "symbols_n": len(active_panel.symbols),
            "expr": cached["expr_text"],
            "canonical_expr": compiled.canonical_expr,
            "ast_hash": compiled.ast_hash,
            "hypothesis": cached.get("hypothesis") or hypothesis,
            "as_of": cached.get("as_of"),
            "passed": passed,
            "can_propose_freeze": passed,
            "critique_code": cached.get("critique_code") or validation.get("critique_code"),
            "critique_zh": validation.get("critique_zh") or "",
            "vwap_source": vwap_src,
            "vwap_native_ratio": vwap_ratio,
            "metrics": metrics,
            "validation": validation,
            "honesty": honesty,
            "n_trials": runtime.db.get_trial_counter(sid),
            "returns": list(metrics.get("returns_tail") or []),
            "placed_fills": False,
        }

    try:
        pre_score = compiled.evaluate(active_panel.arrays)
    except AlphaDslError as exc:
        return {"ok": False, "reason": exc.code, "detail": exc.message}

    n_trials = runtime.db.increment_trial_counter(sid)
    report = run_cross_sectional(
        active_panel,
        compiled=compiled,
        score=pre_score,
        rebalance_every=rebal,
        top_q=float(top_q),
        hold_q=float(hold_q),
        min_names=int(min_names),
        max_names=int(max_names),
        weight_mode=str(weight_mode),
        n_trials=n_trials,
        strict_dsr=True,
        dsr_min=float(dsr_min),
    )
    metrics = dict(report.metrics)
    metrics["tape"] = tape_name
    metrics["as_of"] = eff_as_of
    metrics["n_trials"] = n_trials
    metrics["vwap_source"] = vwap_stats["vwap_source"]
    metrics["vwap_native_ratio"] = vwap_stats["vwap_native_ratio"]
    # 保存净收益序列供组合经理相关性测算（最多保留 600 期以控表体积）
    ret_list = [float(x) for x in report.returns[-600:]]
    metrics["returns_tail"] = ret_list

    honesty = audit_metrics(metrics, sleeve_id=sid)
    reasons = list(report.reasons)
    passed = bool(report.passed and honesty["ok"])
    validation = dict(metrics.get("validation") or {})
    if not honesty["ok"]:
        if "honesty_audit_failed" not in reasons:
            reasons.append("honesty_audit_failed")
        gap_text = "；".join(str(g) for g in (honesty.get("gaps") or []) if g)
        critique_code = "honesty_audit_failed"
        critique_zh = (
            f"诚实审计未通过：{gap_text}" if gap_text else "诚实审计未通过，不得作为有效研究结果。"
        )
        validation["critique_code"] = critique_code
        validation["critique_zh"] = critique_zh
        metrics["validation"] = validation
        metrics["critique_code"] = critique_code
        metrics["critique_zh"] = critique_zh
    else:
        critique_code = report.critique_code
        critique_zh = report.critique_zh

    params = {
        "expr": compiled.canonical_expr,
        "eval_mode": "cross_sectional",
        "rebalance_every": rebal,
        "top_q": float(top_q),
        "hold_q": float(hold_q),
        "weight_mode": str(weight_mode),
    }
    experiment_id = f"exp_{uuid.uuid4().hex[:12]}"
    runtime.db.put_experiment_cache(
        cache_key=cache_key,
        experiment_id=experiment_id,
        sleeve_id=sid,
        symbol=f"PANEL({len(active_panel.symbols)})",
        ast_hash=compiled.ast_hash,
        expr_text=compiled.canonical_expr,
        hypothesis=hypothesis.strip(),
        as_of=eff_as_of,
        params=params,
        metrics=metrics,
        validation=validation,
        critique_code=critique_code,
        passed=passed,
    )

    if not passed:
        spec = FactorSpec(
            id=f"cs_{compiled.ast_hash[:12]}",
            name=(hypothesis.strip()[:60] or f"CS {compiled.ast_hash[:8]}"),
            family="dsl",
            kind="alpha_dsl",
            params=params,
            description=hypothesis.strip() or compiled.canonical_expr,
            complexity=compiled.complexity,
            source="Alpha DSL 横截面沙箱探索",
        )
        record_failure(
            runtime.db,
            spec,
            sid,
            critique_code,
            conditions={
                "eval_mode": "cross_sectional",
                "symbols_n": len(active_panel.symbols),
                "experiment_id": experiment_id,
                "expr": compiled.canonical_expr,
                "dsr": validation.get("dsr"),
                "critique_zh": critique_zh,
                "as_of": eff_as_of,
            },
        )
        if hasattr(runtime, "memory_index") and runtime.memory_index is not None:
            try:
                runtime.memory_index.upsert_doc(
                    source_table="memories",
                    source_id=experiment_id,
                    sleeve_id=sid,
                    symbol=None,
                    kind="failure_memory",
                    title=f"横截面 DSL 淘汰 · {compiled.canonical_expr[:72]}",
                    body=f"原因：{critique_code}（{critique_zh}）；DSR={float(validation.get('dsr') or 0.0):.3f}",
                    published_at=eff_as_of or active_panel.timestamps[-1].isoformat(),
                )
            except Exception:  # noqa: BLE001
                pass

    return {
        "ok": True,
        "cache_hit": False,
        "eval_mode": "cross_sectional",
        "experiment_id": experiment_id,
        "sleeve_id": sid,
        "symbols_n": len(active_panel.symbols),
        "expr": compiled.expr,
        "canonical_expr": compiled.canonical_expr,
        "ast_hash": compiled.ast_hash,
        "hypothesis": hypothesis.strip(),
        "as_of": eff_as_of,
        "passed": passed,
        "can_propose_freeze": passed,
        "reasons": reasons,
        "critique_code": critique_code,
        "critique_zh": critique_zh,
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
        "metrics": metrics,
        "validation": validation,
        "honesty": honesty,
        "n_trials": n_trials,
        "returns": ret_list,
        "placed_fills": False,
    }
