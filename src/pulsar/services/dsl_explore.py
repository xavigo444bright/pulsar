"""Alpha DSL 沙箱自由探索与人审出口服务。

严守边界：
- 所有探索均在本地离线沙箱回测，绝不下模拟或实盘成交、绝不开主网、绝不改第二沙箱；
- 命中 experiment_cache 直接返回缓存，不重复回测也不重复递增试错计数；
- 未过审实验自动淘汰并记入失败记忆（promotion_eligible=False）；
- 仅过审实验可通过 propose_dsl_freeze 报备为待人审目录马（status="proposed"），须人明确准许后才进目录。
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from pulsar.backtest.engine import periods_for_sleeve
from pulsar.backtest.gates import evaluate_factor
from pulsar.markets.research_snapshot import load_research_bars
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.research.failures import record_failure
from pulsar.research.honesty import audit_metrics
from pulsar.research.hybrid_memory import clamp_as_of
from pulsar.research.rsi.family import BASELINE_ID, FactorSpec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import bar_ts, parse_ts
from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe, symbol_fits_sleeve

COST_MODEL_VERSION = "v1"


def _as_of_upper_bound(as_of: str | None) -> datetime | None:
    text = str(as_of or "").strip()
    if not text:
        return None
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            year, month, day = (int(part) for part in text.split("-"))
            return datetime(year, month, day, 23, 59, 59, 999999, tzinfo=timezone.utc)
        except ValueError:
            return None
    return parse_ts(text)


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
            if loaded:
                bars = list(loaded)
                tape = store.tape_label(symbol, tf) or "stored_tape"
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

    edge = _as_of_upper_bound(as_of)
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
            "metrics": metrics,
            "validation": validation,
            "honesty": honesty,
            "n_trials": runtime.db.get_trial_counter(sid),
            "placed_fills": False,
        }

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
    raw_score = compiled.evaluate(bars_to_arrays(bar_list))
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
    params["expr"] = expr
    validation = dict(row.get("validation") or {})
    dsr = float(validation.get("dsr") or 0.0)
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
