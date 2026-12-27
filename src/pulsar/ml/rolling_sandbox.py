"""严格时间滚动隔离 ML/DL 沙箱（M10）。

硬防线：
1. 所有特征列必须通过 Alpha DSL 编译（天然因果、白名单算子、缺失特征诚实拒算）；
2. 强制 purge_bars >= label_horizon 且 embargo_bars >= 1，训练集终点严格早于测试折起点，杜绝未来标签重叠；
3. 每折仅用当前折训练集拟合 CausalScaler 与模型，绝对不触碰测试折任何统计量；
4. 纯样本外预测拼接后直接复用既有单标/横截面回测、DSR、PM 相关性与独立审计官；
5. 仅产待人审摘要提案，绝不下模拟或实盘成交、绝不自动写第二沙箱、绝不开主网。
"""

from __future__ import annotations

import hashlib
import math
import time
import uuid
from collections.abc import Sequence
from typing import Any

import numpy as np

from pulsar.agents.auditor import audit_experiment
from pulsar.backtest.cross_sectional import MarketPanel, run_cross_sectional
from pulsar.backtest.engine import periods_for_sleeve, run_signal, sleeve_allows_short
from pulsar.backtest.gates import evaluate_factor
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ml.models import CausalScaler, RollingGBDT, RollingRidge, _module_available
from pulsar.ml.torch_models import (
    MIN_DL_FEATURES,
    MIN_DL_SAMPLES,
    RollingTorchModel,
    TorchModelError,
    check_dl_preconditions,
)
from pulsar.portfolio.manager import check_correlation_budget
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, CompiledAlpha, compile_alpha_dsl, score_to_signal
from pulsar.research.failures import record_failure
from pulsar.research.honesty import audit_metrics
from pulsar.research.hybrid_memory import clamp_as_of
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.second_sandbox import bar_ts
from pulsar.services.dsl_explore import (
    COST_MODEL_VERSION,
    _incumbent_for_sleeve,
    _load_bars_for_explore,
    _panel_fingerprint,
    _slice_panel_as_of,
    load_sleeve_panel,
)
from pulsar.services.research_loop import _collect_active_returns
from pulsar.services.universe_screen import (
    _vwap_stats_from_bars,
    _vwap_stats_from_panel,
    sample_sleeve_symbols,
)
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe, symbol_fits_sleeve

SUPPORTED_MODELS = frozenset({"ridge", "gbdt", "torch_conv1d", "torch_gru"})
DL_MODELS = frozenset({"torch_conv1d", "torch_gru"})
MAX_ML_FEATURES = 12
MAX_SINGLE_BATCH_SYMBOLS = 12


def _fail(reason: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "reason": reason, "detail": detail, "placed_fills": False, **extra}


def build_rolling_folds(
    total_bars: int,
    *,
    min_train_bars: int,
    test_bars: int,
    step_bars: int | None = None,
    purge_bars: int,
    embargo_bars: int = 1,
    mode: str = "expanding",
    max_train_bars: int | None = None,
) -> list[tuple[int, int, int, int]]:
    """构造严格时间隔离滚动折列表 [(train_start, train_end, test_start, test_end), ...]。"""
    total = int(total_bars)
    min_train = int(min_train_bars)
    test_len = int(test_bars)
    purge = int(purge_bars)
    embargo = int(embargo_bars)
    step = int(step_bars) if step_bars is not None else test_len
    mode_clean = str(mode or "expanding").strip().lower()

    if purge < 1 or embargo < 1:
        raise ValueError(f"必须满足 purge_bars ({purge}) >= 1 且 embargo_bars ({embargo}) >= 1。")
    if min_train < 1 or test_len < 1 or step < 1:
        raise ValueError("min_train_bars、test_bars 与 step_bars 必须均为正整数。")
    if mode_clean not in {"expanding", "rolling"}:
        raise ValueError(f"不支持的滚动窗口模式：{mode}（仅支持 expanding / rolling）。")

    rolling_cap = max(min_train, int(max_train_bars)) if max_train_bars is not None else min_train
    folds: list[tuple[int, int, int, int]] = []
    test_start = min_train + purge + embargo
    while test_start < total:
        test_end = min(total, test_start + test_len)
        train_end = test_start - purge - embargo
        train_start = max(0, train_end - rolling_cap) if mode_clean == "rolling" else 0
        if (
            train_end - train_start >= min_train
            and train_end <= test_start - purge - embargo
            and test_end > test_start
        ):
            folds.append((train_start, train_end, test_start, test_end))
        test_start += step
    return folds


def _build_single_targets(close: np.ndarray, horizon: int) -> np.ndarray:
    t_len = len(close)
    out = np.full(t_len, np.nan, dtype=float)
    if t_len <= horizon:
        return out
    c0, c1 = close[: t_len - horizon], close[horizon:]
    valid = np.isfinite(c0) & np.isfinite(c1) & (c0 > 0.0) & (c1 > 0.0)
    out[: t_len - horizon] = np.where(valid, (c1 - c0) / np.where(valid, c0, 1.0), np.nan)
    return out


def _build_cs_targets(
    close_m: np.ndarray,
    tradable_mask: np.ndarray,
    horizon: int,
) -> np.ndarray:
    t_len, n_sym = close_m.shape
    out = np.full((t_len, n_sym), np.nan, dtype=float)
    for t in range(max(0, t_len - horizon)):
        m = (
            tradable_mask[t]
            & tradable_mask[t + horizon]
            & np.isfinite(close_m[t])
            & np.isfinite(close_m[t + horizon])
            & (close_m[t] > 0.0)
            & (close_m[t + horizon] > 0.0)
        )
        if int(np.sum(m)) < 2:
            continue
        fwd = (close_m[t + horizon, m] - close_m[t, m]) / close_m[t, m]
        mu = float(np.mean(fwd))
        sd = float(np.std(fwd, ddof=0))
        out[t, m] = np.clip((fwd - mu) / sd, -5.0, 5.0) if (math.isfinite(sd) and sd > 1e-8) else (fwd - mu)
    return out


def _encode_score_json(arr: np.ndarray) -> list[Any]:
    if arr.ndim == 1:
        return [float(v) if math.isfinite(float(v)) else None for v in arr]
    return [[float(v) if math.isfinite(float(v)) else None for v in row] for row in arr]


def _default_fold_sizes(total_bars: int) -> tuple[int, int]:
    # 对 >=160 根使用固定折大小，确保截断至任意 T_0 >= 160 时折边界完全一致
    if total_bars >= 160:
        return 120, 30
    return max(30, total_bars // 2), max(10, total_bars // 6)


def _ml_complexity(model_type: str, feature_count: int) -> int:
    base = (max(1, feature_count) + 1) // 2
    offset = 0 if model_type == "ridge" else (1 if model_type == "gbdt" else 2)
    return min(6, max(2 + offset, base + offset))


def _resolve_backend_key(model_type: str) -> str:
    if model_type == "ridge":
        return "numpy_ridge"
    if model_type == "gbdt":
        return "lightgbm" if _module_available("lightgbm") else "numpy_gbdt"
    return model_type


def _make_ml_cache_key(**parts: Any) -> str:
    raw = "|".join(
        [
            "ml_rolling",
            str(parts["model_type"]),
            str(parts["backend_key"]),
            str(parts["eval_mode"]),
            str(parts["sleeve_id"]),
            str(parts["target_fp"]),
            ",".join(parts["feature_hashes"]),
            str(parts["as_of"] or ""),
            str(parts["horizon"]),
            str(parts["purge_bars"]),
            str(parts["embargo_bars"]),
            str(parts["min_train_bars"]),
            str(parts["test_bars"]),
            str(parts["rolling_mode"]),
            str(parts["max_train_bars"] or ""),
            f"{float(parts['top_q']):.4f}",
            f"{float(parts['hold_q']):.4f}",
            str(parts["rebal"]),
            str(parts["weight_mode"]),
            f"{float(parts['entry']):.4f}",
            f"{float(parts['exit_thr']):.4f}",
            str(int(parts["zscore_window"])),
            f"{float(parts['dsr_min']):.4f}",
            str(int(parts["seed"])),
            COST_MODEL_VERSION,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _validate_ml_spec(
    sleeve_id: str,
    feature_exprs: Sequence[str],
    model_type: str,
) -> tuple[str, str, list[CompiledAlpha]] | dict[str, Any]:
    sid = str(sleeve_id or "").strip()
    if sid not in SLEEVE_BY_ID:
        return _fail("unknown_sleeve", f"未知资产线：{sid}")
    mtype = str(model_type or "").strip().lower()
    if mtype not in SUPPORTED_MODELS:
        return _fail(
            "unknown_model_type",
            f"未知模型类型：{model_type}（仅支持 ridge / gbdt / torch_conv1d / torch_gru）。",
            sleeve_id=sid,
        )
    if isinstance(feature_exprs, (str, bytes)) or not isinstance(feature_exprs, Sequence):
        return _fail("invalid_features", "feature_exprs 必须为 Alpha DSL 表达式列表。", sleeve_id=sid, model_type=mtype)
    raw_exprs = [str(x or "").strip() for x in feature_exprs]
    if not raw_exprs:
        return _fail("empty_features", "至少需要提供 1 条 Alpha DSL 特征表达式。", sleeve_id=sid, model_type=mtype)
    if len(raw_exprs) > MAX_ML_FEATURES:
        return _fail("too_many_features", f"特征数 {len(raw_exprs)} 超过上限 {MAX_ML_FEATURES}。", sleeve_id=sid, model_type=mtype)

    compiled_features: list[CompiledAlpha] = []
    for raw_ex in raw_exprs:
        try:
            compiled_features.append(compile_alpha_dsl(raw_ex))
        except AlphaDslError as exc:
            return _fail(exc.code, exc.message, feature_expr=raw_ex, sleeve_id=sid, model_type=mtype)

    if mtype in DL_MODELS:
        try:
            check_dl_preconditions(mtype)
        except TorchModelError as exc:
            return _fail(exc.code, exc.message, hint_zh=exc.message, sleeve_id=sid, model_type=mtype)
    return sid, mtype, compiled_features


def _resolve_data_context(
    runtime: Any,
    *,
    sid: str,
    eval_mode: str,
    symbol: str | None,
    eff_as_of: str | None,
    compiled_features: list[CompiledAlpha],
    panel: MarketPanel | None,
    bars: list[Bar] | None,
    bars_by_symbol: dict[str, list[Bar]] | None,
    symbols: Sequence[str] | None,
    max_symbols: int | None,
    tape: str | None,
    rebalance_every: int | None,
    label_horizon: int | None,
) -> dict[str, Any]:
    sleeve = SLEEVE_BY_ID[sid]
    mode_req = str(eval_mode or "auto").strip().lower()
    active_panel: MarketPanel | None = None
    tape_name = ""
    sym = str(symbol or "").strip().upper() or sleeve.symbol

    if mode_req == "auto":
        if panel is not None or bars_by_symbol is not None:
            resolved_mode = "cross_sectional"
        elif bars is not None or symbol is not None:
            resolved_mode = "single"
        else:
            loaded_panel, loaded_tape = load_sleeve_panel(
                runtime,
                sid,
                as_of=eff_as_of,
                symbols=list(symbols) if symbols else None,
                max_symbols=max_symbols,
            )
            if loaded_panel is not None and len(loaded_panel.timestamps) >= 60 and len(loaded_panel.symbols) >= 2:
                active_panel, tape_name, resolved_mode = loaded_panel, str(tape or loaded_tape), "cross_sectional"
            else:
                resolved_mode = "single"
    elif mode_req in {"single", "ml_single"}:
        resolved_mode = "single"
    elif mode_req in {"cross_sectional", "ml_cross_sectional"}:
        resolved_mode = "cross_sectional"
    else:
        return _fail("invalid_eval_mode", f"不支持的 eval_mode：{eval_mode}")

    if resolved_mode == "single":
        if not symbol_fits_sleeve(sid, sym):
            return _fail("symbol_sleeve_mismatch", f"{sym} 不属于 {sid}，禁止跨资产线探索。")
        for c in compiled_features:
            if c.uses_cross_section:
                return _fail("cs_requires_panel", f"单标的模式不支持横截面算子 cs_*：{c.expr}")
        bar_list, tape_name = _load_bars_for_explore(
            runtime, sid, sym, as_of=eff_as_of, bars_override=bars, tape_override=tape
        )
        if len(bar_list) < 200:
            return _fail(
                "insufficient_bars",
                f"{sym} 可用 K 线仅 {len(bar_list)} 根（至少需要 200 根）。",
                sleeve_id=sid,
                symbol=sym,
                as_of=eff_as_of,
                bars=len(bar_list),
                tape=tape_name,
            )
        tf = quote_timeframe(sid)
        h = 1 if label_horizon is None else int(label_horizon)
        target_fp = (
            f"single:{sym}:{len(bar_list)}:{bar_ts(bar_list[0]).isoformat()}:"
            f"{bar_ts(bar_list[-1]).isoformat()}:{bar_list[-1].close:.6f}"
        )
        return {
            "ok": True,
            "resolved_mode": "single",
            "sym": sym,
            "bar_list": bar_list,
            "active_panel": None,
            "tape_name": tape_name,
            "tf": tf,
            "total_bars": len(bar_list),
            "rebal": 1,
            "horizon": h,
            "target_fp": target_fp,
            "vwap_stats": _vwap_stats_from_bars(bar_list),
        }

    if active_panel is None:
        if panel is not None:
            active_panel = _slice_panel_as_of(panel, eff_as_of)
            tape_name = str(tape or ("binance_public" if sid == "crypto_spot" else "ibkr"))
        else:
            active_panel, loaded_tape = load_sleeve_panel(
                runtime,
                sid,
                as_of=eff_as_of,
                symbols=list(symbols) if symbols else None,
                bars_by_symbol=bars_by_symbol,
                max_symbols=max_symbols,
            )
            tape_name = str(tape or loaded_tape)
            if active_panel is None:
                return _fail(
                    "insufficient_symbols",
                    f"{sid} 本地可用标的不足 2 只，无法运行横截面滚动训练。",
                    sleeve_id=sid,
                    as_of=eff_as_of,
                    tape=tape_name,
                )
    if len(active_panel.timestamps) < 60 or len(active_panel.symbols) < 2:
        return _fail(
            "insufficient_bars",
            f"{sid} 横截面面板有效长度不足（{len(active_panel.timestamps)} 期 × {len(active_panel.symbols)} 只）。",
            sleeve_id=sid,
            as_of=eff_as_of,
            bars=len(active_panel.timestamps),
            symbols_n=len(active_panel.symbols),
            tape=tape_name,
        )
    tf = active_panel.timeframe
    rebal = (
        max(1, int(rebalance_every))
        if rebalance_every is not None
        else (24 if tf.startswith("1h") else 5)
    )
    h = rebal if label_horizon is None else int(label_horizon)
    close_tail_sum = float(np.nansum(active_panel.arrays["close"][-1]))
    target_fp = f"cs:{_panel_fingerprint(active_panel)}:{close_tail_sum:.6f}"
    return {
        "ok": True,
        "resolved_mode": "cross_sectional",
        "sym": sym,
        "bar_list": None,
        "active_panel": active_panel,
        "tape_name": tape_name,
        "tf": tf,
        "total_bars": len(active_panel.timestamps),
        "rebal": rebal,
        "horizon": h,
        "target_fp": target_fp,
        "vwap_stats": _vwap_stats_from_panel(
            active_panel,
            source_panel=panel,
            bars_by_symbol=bars_by_symbol,
        ),
    }


def _evaluate_features_and_targets(
    ctx: dict[str, Any],
    compiled_features: list[CompiledAlpha],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None] | dict[str, Any]:
    h = int(ctx["horizon"])
    total_bars = int(ctx["total_bars"])
    if ctx["resolved_mode"] == "single":
        arrays = bars_to_arrays(ctx["bar_list"])
        tradable_mask = np.isfinite(arrays["close"])[:, None] & (arrays["close"][:, None] > 0.0)
        x_3d = np.empty((total_bars, 1, len(compiled_features)), dtype=float)
        for f_i, comp in enumerate(compiled_features):
            try:
                x_3d[:, 0, f_i] = np.asarray(comp.evaluate(arrays), dtype=float).ravel()
            except AlphaDslError as exc:
                return _fail(exc.code, exc.message)
        y_2d = _build_single_targets(arrays["close"], h)[:, None]
        return x_3d, y_2d, tradable_mask, arrays["close"]

    panel: MarketPanel = ctx["active_panel"]
    n_sym = len(panel.symbols)
    tradable_mask = panel.tradable_mask
    x_3d = np.empty((total_bars, n_sym, len(compiled_features)), dtype=float)
    for f_i, comp in enumerate(compiled_features):
        try:
            x_3d[:, :, f_i] = np.asarray(comp.evaluate(panel.arrays), dtype=float)
        except AlphaDslError as exc:
            return _fail(exc.code, exc.message)
    y_2d = _build_cs_targets(panel.arrays["close"], tradable_mask, h)
    return x_3d, y_2d, tradable_mask, None


def _train_rolling_folds(
    *,
    sid: str,
    mtype: str,
    backend_key: str,
    folds: list[tuple[int, int, int, int]],
    x_3d: np.ndarray,
    y_2d: np.ndarray,
    tradable_mask: np.ndarray,
    eff_purge: int,
    max_train_seconds: float,
    seed: int,
) -> dict[str, Any]:
    total_bars, n_sym, n_feat = x_3d.shape
    any_feat_finite = np.any(np.isfinite(x_3d), axis=2)
    valid_supervised = tradable_mask & np.isfinite(y_2d) & any_feat_finite

    if mtype in DL_MODELS:
        max_fold_samples = max((int(np.sum(valid_supervised[tr0:tr1])) for tr0, tr1, _, _ in folds), default=0)
        total_supervised = int(np.sum(valid_supervised))
        try:
            check_dl_preconditions(
                mtype,
                train_samples=min(max_fold_samples, total_supervised),
                n_features=n_feat,
            )
        except TorchModelError as exc:
            return _fail(
                exc.code,
                exc.message,
                sleeve_id=sid,
                model_type=mtype,
                hint_zh=exc.message,
                train_samples=max_fold_samples,
                n_features=n_feat,
                min_dl_samples=MIN_DL_SAMPLES,
                min_dl_features=MIN_DL_FEATURES,
            )

    started_mono = time.monotonic()
    time_cap = max(1.0, float(max_train_seconds))
    oos_score_2d = np.full((total_bars, n_sym), np.nan, dtype=float)
    fold_importances: list[np.ndarray] = []
    folds_meta: list[dict[str, Any]] = []
    backend_used = backend_key
    min_req_samples = max(12, n_feat + 2)

    for fold_idx, (tr0, tr1, te0, te1) in enumerate(folds):
        if (time.monotonic() - started_mono) > time_cap:
            return _fail(
                "train_timeout",
                f"滚动 ML 训练总耗时超过上限 {time_cap:.1f} 秒，已中止。",
                sleeve_id=sid,
                model_type=mtype,
                elapsed_seconds=round(time.monotonic() - started_mono, 3),
            )
        tr_rel_t, tr_j = np.nonzero(valid_supervised[tr0:tr1])
        te_rel_t, te_j = np.nonzero(tradable_mask[te0:te1] & any_feat_finite[te0:te1])
        if len(tr_rel_t) < min_req_samples or len(te_rel_t) == 0:
            continue
        tr_t, te_t = tr_rel_t + tr0, te_rel_t + te0

        scaler = CausalScaler()
        x_train_scaled = scaler.fit_transform(x_3d[tr_t, tr_j, :])
        y_train = y_2d[tr_t, tr_j]

        if mtype == "ridge":
            model = RollingRidge().fit(x_train_scaled, y_train, time_index=tr_t, purge_bars=eff_purge)
            preds = model.predict(scaler.transform(x_3d[te_t, te_j, :]))
            backend_used, imp = model.backend, model.feature_importances_
        elif mtype == "gbdt":
            model_g = RollingGBDT(seed=int(seed) + fold_idx).fit(x_train_scaled, y_train)
            preds = model_g.predict(scaler.transform(x_3d[te_t, te_j, :]))
            backend_used, imp = model_g.backend, model_g.feature_importances_
        else:
            x_prefix_scaled = scaler.transform(x_3d[:te1].reshape(-1, n_feat)).reshape(te1, n_sym, n_feat)
            dl_model = RollingTorchModel(
                mtype,
                max_seconds=min(time_cap - (time.monotonic() - started_mono), 60.0),
                seed=int(seed) + fold_idx,
            )
            try:
                dl_model.fit_fold(
                    x_prefix_scaled,
                    y_2d,
                    np.column_stack((tr_t, tr_j)),
                    purge_bars=eff_purge,
                    started_at=started_mono,
                )
            except TorchModelError as exc:
                return _fail(
                    exc.code,
                    exc.message,
                    sleeve_id=sid,
                    model_type=mtype,
                    hint_zh=exc.message,
                )
            preds = dl_model.predict_indices(x_prefix_scaled, np.column_stack((te_t, te_j)))
            backend_used, imp = dl_model.backend, dl_model.feature_importances_

        oos_score_2d[te_t, te_j] = np.where(np.isfinite(preds), preds, np.nan)
        fold_importances.append(np.asarray(imp, dtype=float))
        folds_meta.append(
            {
                "fold": fold_idx,
                "train_start": int(tr0),
                "train_end": int(tr1),
                "test_start": int(te0),
                "test_end": int(te1),
                "train_samples": int(len(tr_t)),
                "test_samples": int(len(te_t)),
            }
        )

    return {
        "ok": True,
        "oos_score_2d": oos_score_2d,
        "fold_importances": fold_importances,
        "folds_meta": folds_meta,
        "backend_used": backend_used,
        "train_seconds": time.monotonic() - started_mono,
    }


def _cache_hit_response(
    runtime: Any,
    cached: dict[str, Any],
    *,
    sid: str,
    sym: str,
    resolved_mode: str,
    ml_eval_mode: str,
    mtype: str,
    backend_key: str,
    feat_canon: list[str],
    eff_purge: int,
    eff_embargo: int,
    h: int,
    mode_clean: str,
    hypothesis: str,
    vwap_stats: dict[str, Any],
) -> dict[str, Any]:
    metrics = dict(cached.get("metrics") or {})
    validation = dict(cached.get("validation") or {})
    passed = bool(cached.get("passed"))
    ml_meta = dict(metrics.get("ml_meta") or {})
    honesty = audit_metrics(metrics, sleeve_id=sid, symbol=sym if resolved_mode == "single" else None)
    crit_code = str(cached.get("critique_code") or validation.get("critique_code") or "")
    crit_zh = str(validation.get("critique_zh") or "")
    rec_branch = str(ml_meta.get("recommended_branch") or "")
    vwap_src = str(metrics.get("vwap_source") or vwap_stats["vwap_source"])
    vwap_ratio = float(
        metrics["vwap_native_ratio"]
        if metrics.get("vwap_native_ratio") is not None
        else vwap_stats["vwap_native_ratio"]
    )
    return {
        "ok": True,
        "cache_hit": True,
        "eval_mode": ml_eval_mode,
        "experiment_id": cached["experiment_id"],
        "run_id": ml_meta.get("run_id") or "",
        "sleeve_id": sid,
        "symbol": cached.get("symbol"),
        "symbols_n": int(metrics.get("symbols_n") or 1),
        "model_type": mtype,
        "backend": ml_meta.get("backend") or backend_key,
        "expr": cached["expr_text"],
        "canonical_expr": cached["expr_text"],
        "ast_hash": cached.get("ast_hash") or "",
        "hypothesis": cached.get("hypothesis") or hypothesis,
        "as_of": cached.get("as_of"),
        "vwap_source": vwap_src,
        "vwap_native_ratio": vwap_ratio,
        "folds_n": int(ml_meta.get("folds_n") or metrics.get("folds_n") or 0),
        "oos_bars": int(ml_meta.get("oos_bars") or validation.get("oos_bars") or 0),
        "first_oos_idx": int(ml_meta.get("first_oos_idx") or 0),
        "purge_bars": int(ml_meta.get("purge_bars") or eff_purge),
        "embargo_bars": int(ml_meta.get("embargo_bars") or eff_embargo),
        "label_horizon": int(ml_meta.get("label_horizon") or h),
        "rolling_mode": mode_clean,
        "feature_exprs": list(ml_meta.get("feature_exprs") or feat_canon),
        "feature_importances": dict(ml_meta.get("feature_importances") or {}),
        "train_seconds": float(ml_meta.get("train_seconds") or 0.0),
        "passed": passed,
        "can_propose_freeze": passed,
        "critique_code": crit_code,
        "critique_zh": crit_zh,
        "recommended_branch": rec_branch,
        "dsr": float(validation.get("dsr") or 0.0),
        "rank_ic_oos": float(validation.get("rank_ic_oos") or 0.0),
        "stress_2x_sharpe": float(validation.get("stress_2x_sharpe") or 0.0),
        "verdict": {
            "passed": passed,
            "critique_code": crit_code,
            "critique_zh": crit_zh,
            "recommended_branch": rec_branch,
            "ast_hash": cached.get("ast_hash") or "",
        },
        "honesty": honesty,
        "metrics": metrics,
        "validation": validation,
        "ml_meta": ml_meta,
        "oos_score": metrics.get("oos_score"),
        "returns": list(metrics.get("returns_tail") or []),
        "n_trials": runtime.db.get_trial_counter(sid),
        "placed_fills": False,
        "live_opened_by_loop": False,
        "live_enabled": bool(runtime.settings.live_enabled()),
    }


def _build_ml_spec(
    *,
    ml_spec_hash: str,
    mtype: str,
    hypothesis: str,
    params: dict[str, Any],
    summary_expr: str,
    ml_complexity: int,
) -> FactorSpec:
    hyp_clean = hypothesis.strip()
    return FactorSpec(
        id=f"ml_{ml_spec_hash[:12]}",
        name=(hyp_clean[:60] or f"ML({mtype}) {ml_spec_hash[:8]}"),
        family="ml",
        kind="ml_rolling",
        params=params,
        description=hyp_clean or summary_expr,
        complexity=ml_complexity,
        source=f"滚动隔离 ML 沙箱 ({mtype})",
    )


def _run_single_batch_ml_sandbox(
    runtime: Any,
    *,
    sid: str,
    mtype: str,
    compiled_features: list[CompiledAlpha],
    feature_exprs: Sequence[str],
    hypothesis: str,
    eff_as_of: str | None,
    label_horizon: int | None,
    purge_bars: int | None,
    embargo_bars: int,
    min_train_bars: int | None,
    test_bars: int | None,
    rolling_mode: str,
    max_train_bars: int | None,
    entry: float,
    exit_thr: float,
    zscore_window: int,
    dsr_min: float,
    max_train_seconds: float,
    seed: int,
    bars_by_symbol: dict[str, list[Bar]] | None,
    symbols: list[str],
    sample_size: int | None,
    sample_mode: str,
    exclude_watchlist: bool,
) -> dict[str, Any]:
    """在单标的模式下批量抽取多只代表标的，逐只跑严格 walk-forward purged/embargoed 滚动 ML。"""
    for comp in compiled_features:
        if comp.uses_cross_section:
            return _fail(
                "cs_requires_panel",
                f"单标的批量模式不支持横截面算子 cs_*：{comp.expr}",
                sleeve_id=sid,
                model_type=mtype,
                eval_mode="single_batch",
            )

    h = 1 if label_horizon is None else int(label_horizon)
    if h < 1:
        return _fail(
            "invalid_purge_or_embargo",
            f"label_horizon ({h}) 必须为 >= 1 的正整数。",
            sleeve_id=sid,
            model_type=mtype,
            eval_mode="single_batch",
        )
    eff_purge = max(1, h) if purge_bars is None else int(purge_bars)
    eff_embargo = 1 if embargo_bars is None else int(embargo_bars)
    if eff_purge < h or eff_purge < 1 or eff_embargo < 1:
        return _fail(
            "invalid_purge_or_embargo",
            f"标签隔离违规：必须满足 purge_bars ({eff_purge}) >= label_horizon ({h}) 且 embargo_bars ({eff_embargo}) >= 1。",
            sleeve_id=sid,
            model_type=mtype,
            eval_mode="single_batch",
        )
    mode_clean = str(rolling_mode or "expanding").strip().lower()
    if mode_clean not in {"expanding", "rolling"}:
        return _fail(
            "invalid_rolling_mode",
            f"不支持的 rolling_mode：{rolling_mode}（仅支持 expanding / rolling）。",
            sleeve_id=sid,
            model_type=mtype,
            eval_mode="single_batch",
        )

    if len(symbols) >= 2:
        cap = (
            min(MAX_SINGLE_BATCH_SYMBOLS, max(2, int(sample_size)))
            if (sample_size is not None and int(sample_size) >= 2)
            else MAX_SINGLE_BATCH_SYMBOLS
        )
        chosen_syms = symbols[:cap]
        sampled = sample_sleeve_symbols(
            runtime,
            sid,
            as_of=eff_as_of,
            sample_size=len(chosen_syms),
            mode="symbols",
            symbols=chosen_syms,
            exclude_watchlist=exclude_watchlist,
            min_bars=200,
            bars_by_symbol=bars_by_symbol,
        )
    else:
        cap = (
            min(MAX_SINGLE_BATCH_SYMBOLS, max(2, int(sample_size)))
            if (sample_size is not None and int(sample_size) >= 2)
            else 6
        )
        eff_sample_mode = str(sample_mode or "stratified").strip().lower()
        if eff_sample_mode not in {"stratified", "all"}:
            eff_sample_mode = "stratified"
        sampled = sample_sleeve_symbols(
            runtime,
            sid,
            as_of=eff_as_of,
            sample_size=cap,
            mode=eff_sample_mode,
            exclude_watchlist=exclude_watchlist,
            min_bars=200,
            bars_by_symbol=bars_by_symbol,
            max_all=cap,
        )

    if not sampled.get("ok"):
        return _fail(
            str(sampled.get("reason") or "no_eligible_symbols"),
            str(sampled.get("detail") or f"{sid} 无可用标的运行批量单标的滚动 ML。"),
            sleeve_id=sid,
            model_type=mtype,
            eval_mode="single_batch",
        )

    started_batch = time.monotonic()
    total_cap = max(1.0, float(max_train_seconds))
    per_symbol: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    tested_bars: list[Bar] = []
    backend_used = _resolve_backend_key(mtype)
    feat_canon = [c.canonical_expr for c in compiled_features]

    for item in sampled["items"]:
        elapsed = time.monotonic() - started_batch
        remaining = total_cap - elapsed
        sym = str(item["symbol"])
        if remaining <= 0.0:
            errors.append(
                {
                    "symbol": sym,
                    "reason": "train_timeout",
                    "detail": f"批量滚动 ML 总耗时已达上限 {total_cap:.1f} 秒。",
                }
            )
            continue
        sym_bars = list(sampled["bars_by_symbol"][sym])
        single_res = run_rolling_ml_sandbox(
            runtime,
            sid,
            feature_exprs=feature_exprs,
            model_type=mtype,
            eval_mode="single",
            hypothesis=hypothesis,
            symbol=sym,
            as_of=eff_as_of,
            label_horizon=h,
            purge_bars=eff_purge,
            embargo_bars=eff_embargo,
            min_train_bars=min_train_bars,
            test_bars=test_bars,
            rolling_mode=mode_clean,
            max_train_bars=max_train_bars,
            entry=entry,
            exit_thr=exit_thr,
            zscore_window=zscore_window,
            dsr_min=dsr_min,
            max_train_seconds=max(1.0, remaining),
            seed=seed,
            bars=sym_bars,
            tape=str(item.get("tape") or ""),
        )
        if not single_res.get("ok"):
            errors.append(
                {
                    "symbol": sym,
                    "reason": str(single_res.get("reason") or "single_failed"),
                    "detail": str(single_res.get("detail") or f"{sym} 滚动 ML 失败。"),
                }
            )
            continue

        metrics = dict(single_res.get("metrics") or {})
        validation = dict(single_res.get("validation") or {})
        backend_used = str(single_res.get("backend") or backend_used)
        tested_bars.extend(sym_bars)
        per_symbol.append(
            {
                "symbol": sym,
                "ok": True,
                "experiment_id": str(single_res.get("experiment_id") or ""),
                "sharpe": round(float(metrics.get("sharpe") or 0.0), 4),
                "net_return": round(float(metrics.get("total_return") or 0.0), 6),
                "max_drawdown": round(float(metrics.get("max_drawdown") or 0.0), 6),
                "rank_ic_oos": round(float(single_res.get("rank_ic_oos") or validation.get("rank_ic_oos") or 0.0), 4),
                "dsr": round(float(single_res.get("dsr") or validation.get("dsr") or 0.0), 4),
                "stress_2x_sharpe": round(
                    float(single_res.get("stress_2x_sharpe") or validation.get("stress_2x_sharpe") or 0.0),
                    4,
                ),
                "stress_passed": bool(validation.get("stress_passed")),
                "passed": bool(single_res.get("passed")),
                "folds_n": int(single_res.get("folds_n") or 0),
                "oos_bars": int(single_res.get("oos_bars") or 0),
                "critique_code": str(single_res.get("critique_code") or ""),
                "in_watchlist": bool(item["in_watchlist"]),
                "vol_bucket": str(item["vol_bucket"]),
                "liq_bucket": str(item["liq_bucket"]),
                "vwap_source": str(single_res.get("vwap_source") or "typical_price_fallback"),
                "vwap_native_ratio": float(single_res.get("vwap_native_ratio") or 0.0),
            }
        )

    tested_n = len(per_symbol)
    failed_n = len(errors)
    if tested_n == 0:
        return _fail(
            "all_symbols_failed",
            f"{sid} 批量单标的滚动 ML 全部 {failed_n} 只标的均未能完成评估。",
            sleeve_id=sid,
            model_type=mtype,
            eval_mode="single_batch",
            errors=errors,
        )

    sharpes = np.asarray([row["sharpe"] for row in per_symbol], dtype=float)
    net_returns = np.asarray([row["net_return"] for row in per_symbol], dtype=float)
    drawdowns = np.asarray([row["max_drawdown"] for row in per_symbol], dtype=float)
    rank_ics = np.asarray([row["rank_ic_oos"] for row in per_symbol], dtype=float)
    dsrs = np.asarray([row["dsr"] for row in per_symbol], dtype=float)
    pos_sharpe_n = sum(1 for row in per_symbol if row["sharpe"] > 0.0)
    stress_2x_passed_n = sum(1 for row in per_symbol if row["stress_passed"])
    passed_n = sum(1 for row in per_symbol if row["passed"])

    summary = {
        "median_sharpe": round(float(np.median(sharpes)), 4),
        "p25_sharpe": round(float(np.percentile(sharpes, 25)), 4),
        "p75_sharpe": round(float(np.percentile(sharpes, 75)), 4),
        "positive_sharpe_n": pos_sharpe_n,
        "positive_sharpe_ratio": round(pos_sharpe_n / float(tested_n), 4),
        "median_net_return": round(float(np.median(net_returns)), 6),
        "median_max_drawdown": round(float(np.median(drawdowns)), 6),
        "median_rank_ic_oos": round(float(np.median(rank_ics)), 4),
        "median_dsr": round(float(np.median(dsrs)), 4),
        "stress_2x_passed_n": stress_2x_passed_n,
        "stress_2x_passed_ratio": round(stress_2x_passed_n / float(tested_n), 4),
        "passed_n": passed_n,
        "passed_ratio": round(passed_n / float(tested_n), 4),
    }

    ranked = sorted(per_symbol, key=lambda row: (-row["sharpe"], row["symbol"]))
    vwap_stats = _vwap_stats_from_bars(tested_bars)
    return {
        "ok": True,
        "eval_mode": "single_batch",
        "sleeve_id": sid,
        "model_type": mtype,
        "backend": backend_used,
        "feature_exprs": feat_canon,
        "hypothesis": hypothesis.strip(),
        "as_of": eff_as_of,
        "sample_mode": str(sampled["mode"]),
        "exclude_watchlist": bool(exclude_watchlist),
        "watchlist_fallback": bool(sampled["watchlist_fallback"]),
        "universe_total_n": int(sampled["universe_total_n"]),
        "tested_n": tested_n,
        "failed_n": failed_n,
        "watchlist_n": sum(1 for row in per_symbol if row["in_watchlist"]),
        "non_watchlist_n": sum(1 for row in per_symbol if not row["in_watchlist"]),
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
        "purge_bars": eff_purge,
        "embargo_bars": eff_embargo,
        "label_horizon": h,
        "rolling_mode": mode_clean,
        "train_seconds": round(time.monotonic() - started_batch, 4),
        "summary": summary,
        "per_symbol": ranked,
        "top_symbols": ranked[:5],
        "errors": errors,
        "placed_fills": False,
        "live_opened_by_loop": False,
        "live_enabled": bool(runtime.settings.live_enabled()),
    }


def run_rolling_ml_sandbox(
    runtime: Any,
    sleeve_id: str,
    feature_exprs: Sequence[str],
    model_type: str = "ridge",
    eval_mode: str = "auto",
    hypothesis: str = "",
    symbol: str | None = None,
    as_of: str | None = None,
    label_horizon: int | None = None,
    purge_bars: int | None = None,
    embargo_bars: int = 1,
    min_train_bars: int | None = None,
    test_bars: int | None = None,
    rolling_mode: str = "expanding",
    max_train_bars: int | None = None,
    top_q: float = 0.20,
    hold_q: float = 0.35,
    rebalance_every: int | None = None,
    weight_mode: str = "equal",
    entry: float = 0.5,
    exit_thr: float = 0.0,
    zscore_window: int = 60,
    dsr_min: float = 0.95,
    max_train_seconds: float = 30.0,
    seed: int = 42,
    panel: MarketPanel | None = None,
    bars: list[Bar] | None = None,
    bars_by_symbol: dict[str, list[Bar]] | None = None,
    symbols: Sequence[str] | None = None,
    max_symbols: int | None = None,
    tape: str | None = None,
    sample_size: int | None = None,
    sample_mode: str = "stratified",
    exclude_watchlist: bool = False,
) -> dict[str, Any]:
    """在严格时间滚动隔离沙箱中训练并验证 ML/DL 模型，绝不泄露未来且绝不下单。"""
    spec_res = _validate_ml_spec(sleeve_id, feature_exprs, model_type)
    if isinstance(spec_res, dict):
        return spec_res
    sid, mtype, compiled_features = spec_res
    sleeve = SLEEVE_BY_ID[sid]

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)

    mode_req = str(eval_mode or "auto").strip().lower()
    sym_list = [str(s).strip().upper() for s in (symbols or ()) if str(s).strip()]
    sym_lower = str(symbol or "").strip().lower()
    if mode_req in {"single", "ml_single"} and (
        len(sym_list) >= 2
        or (sample_size is not None and int(sample_size) >= 2)
        or sym_lower == "auto_sample"
    ):
        return _run_single_batch_ml_sandbox(
            runtime,
            sid=sid,
            mtype=mtype,
            compiled_features=compiled_features,
            feature_exprs=feature_exprs,
            hypothesis=hypothesis,
            eff_as_of=eff_as_of,
            label_horizon=label_horizon,
            purge_bars=purge_bars,
            embargo_bars=embargo_bars,
            min_train_bars=min_train_bars,
            test_bars=test_bars,
            rolling_mode=rolling_mode,
            max_train_bars=max_train_bars,
            entry=entry,
            exit_thr=exit_thr,
            zscore_window=zscore_window,
            dsr_min=dsr_min,
            max_train_seconds=max_train_seconds,
            seed=seed,
            bars_by_symbol=bars_by_symbol,
            symbols=sym_list,
            sample_size=sample_size,
            sample_mode=sample_mode,
            exclude_watchlist=exclude_watchlist,
        )

    ctx = _resolve_data_context(
        runtime,
        sid=sid,
        eval_mode=eval_mode,
        symbol=symbol,
        eff_as_of=eff_as_of,
        compiled_features=compiled_features,
        panel=panel,
        bars=bars,
        bars_by_symbol=bars_by_symbol,
        symbols=symbols,
        max_symbols=max_symbols,
        tape=tape,
        rebalance_every=rebalance_every,
        label_horizon=label_horizon,
    )
    if not ctx.get("ok"):
        return {"sleeve_id": sid, "model_type": mtype, **ctx}

    h = int(ctx["horizon"])
    if h < 1:
        return _fail(
            "invalid_purge_or_embargo",
            f"label_horizon ({h}) 必须为 >= 1 的正整数。",
            sleeve_id=sid,
            model_type=mtype,
        )
    eff_purge = max(1, h) if purge_bars is None else int(purge_bars)
    eff_embargo = 1 if embargo_bars is None else int(embargo_bars)
    if eff_purge < h or eff_purge < 1 or eff_embargo < 1:
        return _fail(
            "invalid_purge_or_embargo",
            f"标签隔离违规：必须满足 purge_bars ({eff_purge}) >= label_horizon ({h}) 且 embargo_bars ({eff_embargo}) >= 1。",
            sleeve_id=sid,
            model_type=mtype,
        )

    total_bars = int(ctx["total_bars"])
    def_min_train, def_test_bars = _default_fold_sizes(total_bars)
    eff_min_train = def_min_train if min_train_bars is None else max(10, int(min_train_bars))
    eff_test_bars = def_test_bars if test_bars is None else max(5, int(test_bars))
    mode_clean = str(rolling_mode or "expanding").strip().lower()
    if mode_clean not in {"expanding", "rolling"}:
        return _fail(
            "invalid_rolling_mode",
            f"不支持的 rolling_mode：{rolling_mode}（仅支持 expanding / rolling）。",
            sleeve_id=sid,
            model_type=mtype,
        )

    folds = build_rolling_folds(
        total_bars,
        min_train_bars=eff_min_train,
        test_bars=eff_test_bars,
        step_bars=eff_test_bars,
        purge_bars=eff_purge,
        embargo_bars=eff_embargo,
        mode=mode_clean,
        max_train_bars=max_train_bars,
    )
    if not folds:
        return _fail(
            "insufficient_bars",
            f"有效样本 {total_bars} 根不足以划分至少 1 个严格隔离滚动测试折。",
            sleeve_id=sid,
            model_type=mtype,
        )

    resolved_mode = str(ctx["resolved_mode"])
    ml_eval_mode = "ml_cross_sectional" if resolved_mode == "cross_sectional" else "ml_single"
    backend_key = _resolve_backend_key(mtype)
    feat_hashes = [c.ast_hash for c in compiled_features]
    feat_canon = [c.canonical_expr for c in compiled_features]
    rebal = int(ctx["rebal"])
    sym = str(ctx["sym"])

    cache_key = _make_ml_cache_key(
        model_type=mtype,
        backend_key=backend_key,
        eval_mode=ml_eval_mode,
        sleeve_id=sid,
        target_fp=ctx["target_fp"],
        feature_hashes=feat_hashes,
        as_of=eff_as_of,
        horizon=h,
        purge_bars=eff_purge,
        embargo_bars=eff_embargo,
        min_train_bars=eff_min_train,
        test_bars=eff_test_bars,
        rolling_mode=mode_clean,
        max_train_bars=max_train_bars,
        top_q=top_q,
        hold_q=hold_q,
        rebal=rebal,
        weight_mode=weight_mode,
        entry=entry,
        exit_thr=exit_thr,
        zscore_window=zscore_window,
        dsr_min=dsr_min,
        seed=seed,
    )
    vwap_stats = dict(ctx.get("vwap_stats") or {"vwap_source": "typical_price_fallback", "vwap_native_ratio": 0.0})
    cached = runtime.db.get_experiment_cache(cache_key)
    if cached is not None:
        return _cache_hit_response(
            runtime,
            cached,
            sid=sid,
            sym=sym,
            resolved_mode=resolved_mode,
            ml_eval_mode=ml_eval_mode,
            mtype=mtype,
            backend_key=backend_key,
            feat_canon=feat_canon,
            eff_purge=eff_purge,
            eff_embargo=eff_embargo,
            h=h,
            mode_clean=mode_clean,
            hypothesis=hypothesis,
            vwap_stats=vwap_stats,
        )

    feat_res = _evaluate_features_and_targets(ctx, compiled_features)
    if isinstance(feat_res, dict):
        return {"sleeve_id": sid, "model_type": mtype, **feat_res}
    x_3d, y_2d, tradable_mask, single_close = feat_res

    train_res = _train_rolling_folds(
        sid=sid,
        mtype=mtype,
        backend_key=backend_key,
        folds=folds,
        x_3d=x_3d,
        y_2d=y_2d,
        tradable_mask=tradable_mask,
        eff_purge=eff_purge,
        max_train_seconds=max_train_seconds,
        seed=seed,
    )
    if not train_res.get("ok"):
        return train_res

    oos_score_2d: np.ndarray = train_res["oos_score_2d"]
    folds_meta: list[dict[str, Any]] = train_res["folds_meta"]
    if not folds_meta or not np.any(np.isfinite(oos_score_2d)):
        return _fail(
            "insufficient_train_samples",
            "各滚动训练折有效监督样本均不足，无法产出样本外预测。",
            sleeve_id=sid,
            model_type=mtype,
        )

    first_oos_idx = int(folds_meta[0]["test_start"])
    oos_valid_bars = int(np.sum(np.any(np.isfinite(oos_score_2d), axis=1)))
    mean_imp = np.mean(np.vstack(train_res["fold_importances"]), axis=0)
    imp_sum = float(np.sum(mean_imp))
    if imp_sum > 0.0:
        mean_imp = mean_imp / imp_sum
    avg_importances = {feat_canon[i]: round(float(mean_imp[i]), 6) for i in range(len(feat_canon))}

    ml_spec_hash = hashlib.sha256(
        "|".join([mtype, resolved_mode, ",".join(feat_hashes), str(h), str(eff_purge), str(eff_embargo), mode_clean]).encode(
            "utf-8"
        )
    ).hexdigest()
    ml_complexity = _ml_complexity(mtype, len(compiled_features))
    summary_expr = f"ML({mtype}): " + " ; ".join(feat_canon[:4]) + (
        f" (+{len(feat_canon) - 4})" if len(feat_canon) > 4 else ""
    )

    n_trials = runtime.db.increment_trial_counter(sid)
    periods = periods_for_sleeve(sid, str(ctx["tf"]))
    backend_used = str(train_res["backend_used"])
    train_seconds = float(train_res["train_seconds"])
    params = {
        "eval_mode": ml_eval_mode,
        "model_type": mtype,
        "backend": backend_used,
        "feature_exprs": feat_canon,
        "feature_hashes": feat_hashes,
        "label_horizon": h,
        "purge_bars": eff_purge,
        "embargo_bars": eff_embargo,
        "min_train_bars": eff_min_train,
        "test_bars": eff_test_bars,
        "rolling_mode": mode_clean,
        "max_train_bars": int(max_train_bars) if max_train_bars is not None else None,
        "top_q": float(top_q),
        "hold_q": float(hold_q),
        "rebalance_every": rebal if resolved_mode == "cross_sectional" else None,
        "weight_mode": str(weight_mode),
        "entry": float(entry),
        "exit": float(exit_thr),
        "zscore_window": int(zscore_window),
        "seed": int(seed),
    }

    ml_spec: FactorSpec | None = None
    if resolved_mode == "cross_sectional":
        active_panel: MarketPanel = ctx["active_panel"]
        oos_score_out = oos_score_2d
        cs_report = run_cross_sectional(
            active_panel,
            score=oos_score_out,
            warmup=first_oos_idx,
            rebalance_every=rebal,
            top_q=float(top_q),
            hold_q=float(hold_q),
            weight_mode=str(weight_mode),
            n_trials=n_trials,
            strict_dsr=True,
            dsr_min=float(dsr_min),
        )
        metrics, cand_rets, reasons = dict(cs_report.metrics), cs_report.returns, list(cs_report.reasons)
        sym_label = f"PANEL({len(active_panel.symbols)})"
        symbols_n = len(active_panel.symbols)
        last_ts_iso = active_panel.timestamps[-1].isoformat()
    else:
        assert single_close is not None
        bar_list: list[Bar] = ctx["bar_list"]
        oos_score_out = oos_score_2d[:, 0]
        oos_signal = score_to_signal(
            oos_score_out,
            entry=float(entry),
            exit=float(exit_thr),
            zscore_window=int(zscore_window),
            hold=True,
        )
        ml_spec = _build_ml_spec(
            ml_spec_hash=ml_spec_hash,
            mtype=mtype,
            hypothesis=hypothesis,
            params=params,
            summary_expr=summary_expr,
            ml_complexity=ml_complexity,
        )
        s_report = evaluate_factor(
            ml_spec,
            bar_list,
            sleeve.fee_bps,
            _incumbent_for_sleeve(runtime, sid),
            sleeve_id=sid,
            periods_per_year=periods,
            n_trials=n_trials,
            score=oos_score_out,
            signal_override=oos_signal,
            warmup_override=first_oos_idx,
            strict_dsr=True,
            dsr_min=float(dsr_min),
        )
        metrics = dict(s_report.metrics)
        cand_rets = run_signal(
            single_close,
            oos_signal,
            sleeve.fee_bps,
            periods_per_year=periods,
            allow_short=sleeve_allows_short(sid),
        ).returns
        reasons = list(s_report.reasons)
        sym_label, symbols_n = sym, 1
        last_ts_iso = bar_ts(bar_list[-1]).isoformat()

    ml_run_id = f"ml_{sid}_{uuid.uuid4().hex[:10]}"
    ret_list = [float(x) for x in cand_rets[-600:]]
    ml_meta: dict[str, Any] = {
        "eval_mode": ml_eval_mode,
        "run_id": ml_run_id,
        "model_type": mtype,
        "backend": backend_used,
        "folds_n": len(folds_meta),
        "oos_bars": oos_valid_bars,
        "first_oos_idx": first_oos_idx,
        "purge_bars": eff_purge,
        "embargo_bars": eff_embargo,
        "label_horizon": h,
        "rolling_mode": mode_clean,
        "feature_exprs": feat_canon,
        "feature_importances": avg_importances,
        "train_seconds": round(train_seconds, 4),
    }

    metrics.update(
        {
            "eval_mode": ml_eval_mode,
            "ml_meta": ml_meta,
            "model_type": mtype,
            "backend": backend_used,
            "folds_n": len(folds_meta),
            "purge_bars": eff_purge,
            "embargo_bars": eff_embargo,
            "label_horizon": h,
            "feature_importances": avg_importances,
            "train_seconds": round(train_seconds, 4),
            "complexity": ml_complexity,
            "ast_hash": ml_spec_hash,
            "tape": ctx["tape_name"],
            "vwap_source": vwap_stats["vwap_source"],
            "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
            "sleeve_id": sid,
            "symbols_n": symbols_n,
            "as_of": eff_as_of,
            "n_trials": n_trials,
            "look_ahead": False,
            "sentiment_used": False,
            "execution_clock": {
                "backtest": "next_bar_close",
                "paper": "next_bar_open_plus_costs",
            },
            "returns_tail": ret_list,
        }
    )
    if resolved_mode == "single":
        metrics["symbol"] = sym
    else:
        metrics.pop("symbol", None)

    honesty = audit_metrics(metrics, sleeve_id=sid, symbol=sym if resolved_mode == "single" else None)
    corr_report = check_correlation_budget(cand_rets, _collect_active_returns(runtime, sid))

    # 独立审计官严格隔离：绝不传入 hypothesis 自由文本
    verdict = audit_experiment(
        canonical_expr=summary_expr,
        ast_meta={
            "ast_hash": ml_spec_hash,
            "complexity": ml_complexity,
            "feature_count": len(compiled_features),
            "model_type": mtype,
        },
        eval_metrics=metrics,
        corr_report=corr_report,
        honesty=honesty,
        strict_dsr=True,
        dsr_min=float(dsr_min),
    )

    passed = bool(verdict.passed)
    critique_code, critique_zh = verdict.critique_code, verdict.critique_zh
    if not passed and critique_code not in reasons:
        reasons.append(critique_code)

    validation = dict(metrics.get("validation") or {})
    validation["critique_code"] = critique_code
    validation["critique_zh"] = critique_zh
    ml_meta["recommended_branch"] = verdict.recommended_branch
    metrics.update(
        {
            "validation": validation,
            "critique_code": critique_code,
            "critique_zh": critique_zh,
            "ml_meta": ml_meta,
        }
    )

    oos_score_json = _encode_score_json(oos_score_out)
    lineage_metrics = dict(metrics)
    cache_metrics = dict(metrics)
    if oos_score_out.size <= 20_000:
        cache_metrics["oos_score"] = oos_score_json

    experiment_id = f"exp_{uuid.uuid4().hex[:12]}"
    runtime.db.put_experiment_cache(
        cache_key=cache_key,
        experiment_id=experiment_id,
        sleeve_id=sid,
        symbol=sym_label,
        ast_hash=ml_spec_hash,
        expr_text=summary_expr,
        hypothesis=hypothesis.strip(),
        as_of=eff_as_of,
        params=params,
        metrics=cache_metrics,
        validation=validation,
        critique_code=critique_code,
        passed=passed,
    )
    runtime.db.add_experiment_lineage(
        experiment_id=experiment_id,
        parent_experiment_id=None,
        run_id=ml_run_id,
        hypothesis_id=f"ml_hyp_{ml_spec_hash[:12]}",
        sleeve_id=sid,
        eval_mode=ml_eval_mode,
        expr_text=summary_expr,
        canonical_expr=summary_expr,
        ast_hash=ml_spec_hash,
        mutation_kind=f"ml_{mtype}",
        generation=0,
        metrics=lineage_metrics,
        validation=validation,
        critique_code=critique_code,
        critique_zh=critique_zh,
        max_corr=corr_report["max_abs_corr"],
        passed=passed,
    )

    if not passed:
        fail_spec = ml_spec or _build_ml_spec(
            ml_spec_hash=ml_spec_hash,
            mtype=mtype,
            hypothesis=hypothesis,
            params=params,
            summary_expr=summary_expr,
            ml_complexity=ml_complexity,
        )
        record_failure(
            runtime.db,
            fail_spec,
            sid,
            critique_code,
            conditions={
                "eval_mode": ml_eval_mode,
                "model_type": mtype,
                "backend": backend_used,
                "symbol": sym_label,
                "experiment_id": experiment_id,
                "feature_exprs": feat_canon,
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
                    symbol=sym if resolved_mode == "single" else None,
                    kind="failure_memory",
                    title=f"滚动 ML 淘汰 · {summary_expr[:72]}",
                    body=f"模型：{mtype}（{backend_used}）；原因：{critique_code}（{critique_zh}）；DSR={float(validation.get('dsr') or 0.0):.3f}",
                    published_at=eff_as_of or last_ts_iso,
                )
            except Exception:  # noqa: BLE001
                pass

    return {
        "ok": True,
        "cache_hit": False,
        "eval_mode": ml_eval_mode,
        "experiment_id": experiment_id,
        "run_id": ml_run_id,
        "sleeve_id": sid,
        "symbol": sym_label,
        "symbols_n": symbols_n,
        "model_type": mtype,
        "backend": backend_used,
        "expr": summary_expr,
        "canonical_expr": summary_expr,
        "ast_hash": ml_spec_hash,
        "hypothesis": hypothesis.strip(),
        "as_of": eff_as_of,
        "vwap_source": vwap_stats["vwap_source"],
        "vwap_native_ratio": vwap_stats["vwap_native_ratio"],
        "folds_n": len(folds_meta),
        "oos_bars": oos_valid_bars,
        "first_oos_idx": first_oos_idx,
        "purge_bars": eff_purge,
        "embargo_bars": eff_embargo,
        "label_horizon": h,
        "rolling_mode": mode_clean,
        "feature_exprs": feat_canon,
        "feature_importances": avg_importances,
        "train_seconds": round(train_seconds, 4),
        "passed": passed,
        "can_propose_freeze": verdict.passed,
        "reasons": reasons,
        "critique_code": critique_code,
        "critique_zh": critique_zh,
        "recommended_branch": verdict.recommended_branch,
        "dsr": float(validation.get("dsr") or 0.0),
        "rank_ic_oos": float(validation.get("rank_ic_oos") or 0.0),
        "stress_2x_sharpe": float(validation.get("stress_2x_sharpe") or 0.0),
        "verdict": {
            "passed": verdict.passed,
            "critique_code": verdict.critique_code,
            "critique_zh": verdict.critique_zh,
            "recommended_branch": verdict.recommended_branch,
            "ast_hash": verdict.ast_hash,
            "metrics_snapshot": verdict.metrics_snapshot,
        },
        "corr_report": corr_report,
        "honesty": honesty,
        "metrics": metrics,
        "validation": validation,
        "ml_meta": ml_meta,
        "oos_score": oos_score_json,
        "returns": ret_list,
        "n_trials": n_trials,
        "placed_fills": False,
        "live_opened_by_loop": False,
        "live_enabled": bool(runtime.settings.live_enabled()),
    }
