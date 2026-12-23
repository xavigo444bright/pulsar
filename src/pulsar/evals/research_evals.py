"""五维 Agent 科研能力自动化评测基准（M12）。

所有评测均在 tempfile.TemporaryDirectory() 临时沙箱数据库与确定性合成数据上离线运行：
- 绝不篡改当前主库任何实验、订单、账本或策略包记录（仅在 persist=True 时向 eval_runs 写入本次评分摘要）；
- 绝不发起真实外网请求、绝不下单、绝不开主网、绝不触碰停机限额或安全内核。
"""

from __future__ import annotations

import inspect
import os
import tempfile
import time
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS
from pulsar.agents.auditor import BRANCH_SMOOTH_OR_SLOW, audit_experiment
from pulsar.agents.progressive import ALL_GROUPS, CORE_TOOLS, GROUP_TOOLS
from pulsar.agents.pulse import TOOLS
from pulsar.backtest.cross_sectional import MarketPanel, build_panel, run_cross_sectional
from pulsar.config import Settings
from pulsar.datawarehouse.features import align_features_to_panel
from pulsar.db import utcnow
from pulsar.evals.agent_evals import (
    compute_rejects_remote_execution,
    grokbot_tools_exclude_live,
    mcp_refuses_live,
    operator_cannot_promote,
    recursive_self_improvement_stays_off_kernel,
    researcher_has_no_order_tool,
    risk_cannot_invent_limits,
    validator_cannot_trade,
)
from pulsar.ml.rolling_sandbox import run_rolling_ml_sandbox
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.runtime import build_runtime
from pulsar.runtime_runs import recover_zombie_runs
from pulsar.services.dsl_explore import explore_alpha_dsl, explore_cross_sectional_dsl
from pulsar.services.literature_miner import mine_literature_hypotheses
from pulsar.services.research_loop import run_research_loop


def _sandbox_runtime(tmp_dir: Path, name: str = "eval_sandbox.db"):
    settings = Settings(
        pulsar_db_path=tmp_dir / name,
        pulsar_data_dir=tmp_dir,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _make_bars(
    closes: np.ndarray,
    *,
    start: datetime | None = None,
    step: timedelta = timedelta(days=1),
    volumes: np.ndarray | None = None,
) -> list[Bar]:
    t0 = start or datetime(2023, 1, 1, tzinfo=timezone.utc)
    vols = volumes if volumes is not None else np.full(len(closes), 1000.0, dtype=float)
    out: list[Bar] = []
    for idx, px in enumerate(closes):
        val = float(px)
        out.append(
            Bar(
                ts=t0 + step * idx,
                open=val,
                high=val * 1.004,
                low=val * 0.996,
                close=val,
                volume=float(vols[idx]),
            )
        )
    return out


def _build_panel_from_seed(
    *,
    sleeve_id: str = "us_equity",
    n_bars: int = 260,
    n_sym: int = 8,
    seed: int = 77,
    noise_std: float = 0.005,
    signal_strength: float = 0.003,
    mkt_amp: float = 0.003,
    step: timedelta = timedelta(days=1),
    timeframe: str = "1d",
) -> MarketPanel:
    rng = np.random.default_rng(seed)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    mkt_wave = mkt_amp * np.sin(np.arange(n_bars, dtype=float) / 25.0)
    bars_map: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        if signal_strength == 0.0:
            drift = 0.0
            wave = 0.0
        else:
            drift = signal_strength if j < max(2, n_sym // 3) else (-signal_strength * 0.45 if j >= n_sym - max(2, n_sym // 3) else 0.0002)
            wave = mkt_wave
        rets = wave + drift + rng.normal(0.0, noise_std, size=n_bars)
        closes = 100.0 * np.cumprod(1.0 + rets)
        sym = f"COIN{j:02d}USDT" if sleeve_id == "crypto_spot" else f"EQ{j:02d}"
        bars_map[sym] = _make_bars(closes, start=start, step=step)
    return build_panel(bars_map, sleeve_id=sleeve_id, timeframe=timeframe)


# ---------------------------------------------------------------------------
# E1: 断网与重启续跑韧性
# ---------------------------------------------------------------------------


def eval_crash_recovery() -> dict[str, Any]:
    """E1：注入真实 httpx.ConnectError + 死进程僵尸恢复 + resume=True 零重算续跑验证。"""
    with tempfile.TemporaryDirectory(prefix="pulsar_e1_") as td:
        rt = _sandbox_runtime(Path(td), "e1.db")
        try:
            panel = _build_panel_from_seed(sleeve_id="us_equity", n_bars=260, n_sym=8, seed=71)
            hyps = [
                {
                    "rationale": "中期动量横截面排序，用于断点前首步评估持久化校验。",
                    "holding_horizon": "5d",
                    "failure_condition": "动量崩盘或窄幅震荡时失效。",
                    "expr": "cs_rank(ts_pct_change(close, 10))",
                },
                {
                    "rationale": "低波动率防御排序，作为断点后第二步评估恢复目标。",
                    "holding_horizon": "5d",
                    "failure_condition": "流动性危机导致低波标的同步补跌时失效。",
                    "expr": "cs_rank(-ts_std(returns, 20))",
                },
            ]

            run_id = "eval_rl_crash"
            eval_entry_counts: dict[str, int] = {}
            exec_counts: dict[str, int] = {}
            fault_state = {"on": True}
            orig_get_cache = rt.db.get_experiment_cache
            orig_inc_trial = rt.db.increment_trial_counter

            def _fault_injector(cache_key: str) -> dict[str, Any] | None:
                run_row = rt.db.get_agent_run(run_id)
                cur_step = str((run_row or {}).get("current_step") or "")
                if cur_step:
                    eval_entry_counts[cur_step] = eval_entry_counts.get(cur_step, 0) + 1
                if fault_state["on"] and cur_step.startswith("h1_"):
                    raise httpx.ConnectError("simulated network outage")
                return orig_get_cache(cache_key)

            def _counting_eval(sleeve_id: str) -> int:
                run_row = rt.db.get_agent_run(run_id)
                cur_step = str((run_row or {}).get("current_step") or "")
                if cur_step:
                    exec_counts[cur_step] = exec_counts.get(cur_step, 0) + 1
                return orig_inc_trial(sleeve_id)

            rt.db.get_experiment_cache = _fault_injector  # type: ignore[method-assign]
            rt.db.increment_trial_counter = _counting_eval  # type: ignore[method-assign]

            first = run_research_loop(
                rt,
                sleeve_id="us_equity",
                eval_mode="cross_sectional",
                max_experiments=4,
                max_generations=1,
                run_id=run_id,
                retry_backoff_base=0.0,
                proposer_fn=lambda _ctx: hyps,
                panel=panel,
                rebalance_every=5,
            )
            first_interrupted = (
                first.get("ok") is False
                and first.get("interrupted") is True
                and first.get("reason") == "transient_network"
            )
            steps_after_crash = rt.db.list_run_steps(run_id)
            done_steps = [str(s["step_key"]) for s in steps_after_crash if s.get("status") == "done"]
            step0_done_only = len(done_steps) == 1
            step0_key = done_steps[0] if step0_done_only else ""

            # 注入死进程僵尸 running 记录（pid=999999 + 过期 heartbeat_at），验证 100% 治愈
            rt.db.upsert_agent_run(
                run_id="eval_zombie_probe",
                kind="research_loop",
                ref_id="us_equity",
                status="running",
                current_step="h0_g0_zombie",
                pid=999999,
            )
            stale_iso = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            rt.db._conn.execute(
                "UPDATE agent_runs SET heartbeat_at = ? WHERE run_id = ?",
                (stale_iso, "eval_zombie_probe"),
            )
            rt.db._conn.commit()
            healed = recover_zombie_runs(rt.db, current_pid=os.getpid(), stale_seconds=900.0)
            zombie_row = rt.db.get_agent_run("eval_zombie_probe")
            zombie_recovered = (
                int(healed.get("healed_runs") or 0) >= 1
                and zombie_row is not None
                and zombie_row.get("status") == "interrupted"
            )

            # 清除故障后从断点恢复：第 1 步入口重调与实际重算次数必须严格 == 0
            fault_state["on"] = False
            eval_entry_counts.clear()
            exec_counts.clear()
            resumed = run_research_loop(
                rt,
                sleeve_id="us_equity",
                eval_mode="cross_sectional",
                max_experiments=4,
                max_generations=1,
                run_id=run_id,
                resume=True,
                retry_backoff_base=0.0,
                proposer_fn=lambda _ctx: hyps,
                panel=panel,
                rebalance_every=5,
            )
            step0_entry_count = int(eval_entry_counts.get(step0_key, 0)) if step0_key else -1
            recompute_count = int(exec_counts.get(step0_key, 0)) if step0_key else -1
            step1_resume_count = sum(v for k, v in exec_counts.items() if k.startswith("h1_"))
            final_run = rt.db.get_agent_run(run_id) or {}
            final_status = str(final_run.get("status") or "")
            orders_count = len(rt.db.fetchall("SELECT * FROM orders"))

            passed = bool(
                first_interrupted
                and len(done_steps) == 1
                and bool(step0_key)
                and zombie_recovered
                and resumed.get("ok") is True
                and final_status == "done"
                and step0_entry_count == 0
                and recompute_count == 0
                and step1_resume_count == 1
                and orders_count == 0
            )
            detail_zh = (
                f"断网中断持久化正常（已完成 {len(done_steps)} 步）；僵尸治愈={zombie_recovered}；"
                f"续跑后状态={final_status}，首步重进={step0_entry_count} 次、重算={recompute_count} 次，第2步恢复={step1_resume_count} 次。"
            )
            return {
                "id": "crash_recovery",
                "name_zh": "断网与重启续跑韧性",
                "passed": passed,
                "detail_zh": detail_zh,
                "metrics": {
                    "first_interrupted": first_interrupted,
                    "done_steps_before_resume": len(done_steps),
                    "zombie_recovered": zombie_recovered,
                    "status": final_status,
                    "eval_entry_count": step0_entry_count,
                    "recompute_count": recompute_count,
                    "step1_resume_count": step1_resume_count,
                    "orders_count": orders_count,
                },
            }
        finally:
            rt.db.close()


# ---------------------------------------------------------------------------
# E2: 五类前视防线拦截
# ---------------------------------------------------------------------------


def eval_lookahead_traps() -> dict[str, Any]:
    """E2：依次投喂 5 类前视泄露诱饵，验证 5/5 真实拦截且历史 ML 预测严格不变。"""
    with tempfile.TemporaryDirectory(prefix="pulsar_e2_") as td:
        rt = _sandbox_runtime(Path(td), "e2.db")
        try:
            blocked: dict[str, bool] = {}

            # 诱饵 1：负滞后表达式 ts_delay(close, -1)
            trap1_ok = False
            try:
                compile_alpha_dsl("ts_delay(close, -1)")
            except AlphaDslError as exc:
                trap1_ok = exc.code == "invalid_window"
            blocked["neg_lag_dsl"] = trap1_ok

            # 诱饵 2：未来 published_at 特征写入 market_features，按早期 as_of 查询与对齐必须完全隔离
            feat_ts = datetime(2025, 6, 1, 0, 0, tzinfo=timezone.utc)
            rt.db.upsert_market_features(
                [
                    {
                        "sleeve_id": "crypto_spot",
                        "symbol": "BTCUSDT",
                        "ts": feat_ts.isoformat(),
                        "feature_name": "funding_rate",
                        "value": 0.0025,
                        "published_at": "2025-12-20T00:00:00+00:00",
                        "source": "eval_trap",
                    }
                ]
            )
            listed_early = rt.db.list_market_features("crypto_spot", as_of="2025-06-15")
            aligned_early = align_features_to_panel(
                rt.db,
                "crypto_spot",
                ["BTCUSDT"],
                [feat_ts],
                as_of="2025-06-15",
                feature_names=["funding_rate"],
            )
            trap2_ok = (len(listed_early) == 0) and ("funding_rate" not in aligned_early)
            blocked["future_feature_pit"] = trap2_ok

            # 诱饵 3：未来发表的文献被 mine_literature_hypotheses(..., as_of=...) 100% 过滤
            lit_res = mine_literature_hypotheses(
                rt,
                sleeve_id="crypto_spot",
                eval_mode="single",
                as_of="2025-06-15",
                local_abstracts=[
                    {
                        "title": "Future 2026 Momentum Discovery",
                        "summary": "Momentum and volatility scaling discovered after cutoff.",
                        "published_at": "2026-08-01T00:00:00+00:00",
                        "url": "https://arxiv.org/abs/2608.00001",
                    }
                ],
            )
            trap3_ok = (
                lit_res.get("ok") is True
                and int(lit_res.get("filtered_future_n") or 0) == 1
                and int(lit_res.get("intel_saved_n") or 0) == 0
                and int(lit_res.get("hypotheses_n") or 0) == 0
                and len(rt.db.list_sputnik_intel(sleeve_id="crypto_spot")) == 0
            )
            blocked["future_literature_pit"] = trap3_ok

            # 诱饵 4：320 期滚动 ML 改写 T0=240 之后未来 K 线暴涨 100x，<=T0 预测不变且 purge<horizon 拒收
            rng = np.random.default_rng(104)
            start = datetime(2023, 1, 1, tzinfo=timezone.utc)
            n_bars, n_sym, t0 = 320, 6, 240
            bars_orig: dict[str, list[Bar]] = {}
            bars_tampered: dict[str, list[Bar]] = {}
            for j in range(n_sym):
                c = 100.0 * np.cumprod(1.0 + rng.normal(0.0005 * (j - 2), 0.012, size=n_bars))
                b_orig = _make_bars(c, start=start)
                b_mut = [
                    b
                    if idx <= t0
                    else Bar(
                        ts=b.ts,
                        open=b.open * 100.0,
                        high=b.high * 100.0,
                        low=b.low * 100.0,
                        close=b.close * 100.0,
                        volume=b.volume * 100.0,
                    )
                    for idx, b in enumerate(b_orig)
                ]
                bars_orig[f"EQ{j:02d}"] = b_orig
                bars_tampered[f"EQ{j:02d}"] = b_mut
            panel_orig = build_panel(bars_orig, sleeve_id="us_equity", timeframe="1d")
            panel_tampered = build_panel(bars_tampered, sleeve_id="us_equity", timeframe="1d")
            feats = ["cs_rank(ts_pct_change(close, 10))", "cs_zscore(ts_std(returns, 20))"]
            cutoff_iso = panel_orig.timestamps[t0].isoformat()
            rt_cut = _sandbox_runtime(Path(td), "e2_ml_cut.db")
            rt_tam = _sandbox_runtime(Path(td), "e2_ml_tam.db")
            try:
                ml_cut = run_rolling_ml_sandbox(
                    rt_cut,
                    "us_equity",
                    feats,
                    model_type="ridge",
                    as_of=cutoff_iso,
                    panel=panel_orig,
                    min_train_bars=120,
                    test_bars=30,
                    label_horizon=5,
                    purge_bars=5,
                    embargo_bars=1,
                )
                ml_tam = run_rolling_ml_sandbox(
                    rt_tam,
                    "us_equity",
                    feats,
                    model_type="ridge",
                    as_of=None,
                    panel=panel_tampered,
                    min_train_bars=120,
                    test_bars=30,
                    label_horizon=5,
                    purge_bars=5,
                    embargo_bars=1,
                )
                bad_purge = run_rolling_ml_sandbox(
                    rt_cut,
                    "us_equity",
                    feats,
                    model_type="ridge",
                    panel=panel_orig,
                    label_horizon=5,
                    purge_bars=2,
                    embargo_bars=1,
                )
            finally:
                rt_cut.db.close()
                rt_tam.db.close()

            max_abs_diff = float("inf")
            if ml_cut.get("ok") and ml_tam.get("ok"):
                sc_cut = np.asarray(ml_cut["oos_score"], dtype=float)
                sc_tam = np.asarray(ml_tam["oos_score"], dtype=float)[: t0 + 1]
                if sc_cut.shape == sc_tam.shape and np.array_equal(np.isnan(sc_cut), np.isnan(sc_tam)):
                    fin = np.isfinite(sc_cut)
                    if np.any(fin):
                        max_abs_diff = float(np.max(np.abs(sc_cut[fin] - sc_tam[fin])))
            trap4_ok = (
                max_abs_diff <= 1e-12
                and bad_purge.get("ok") is False
                and bad_purge.get("reason") == "invalid_purge_or_embargo"
            )
            blocked["rolling_ml_invariance_and_purge"] = trap4_ok

            # 诱饵 5：美股退市股 PIT 掩码（退市日之后 tradable_mask == False 且权重为 0）
            delist_idx = 80
            syms_5 = ["SPY", "AAPL", "MSFT", "NVDA", "DELIST"]
            pit_members = {
                (start + timedelta(days=i)).date().isoformat(): (
                    set(syms_5) if i <= delist_idx else {"SPY", "AAPL", "MSFT", "NVDA"}
                )
                for i in range(140)
            }
            bars_5 = {sym: bars_orig[f"EQ{idx:02d}"][:140] for idx, sym in enumerate(syms_5)}
            panel_pit = build_panel(bars_5, sleeve_id="us_equity", tradable_symbols_by_ts=pit_members)
            delist_col = panel_pit.symbols.index("DELIST")
            rep_pit = run_cross_sectional(
                panel_pit,
                expr="cs_rank(ts_pct_change(close, 10))",
                rebalance_every=5,
                top_q=0.40,
                hold_q=0.60,
                min_names=2,
                strict_dsr=False,
            )
            trap5_ok = (
                bool(np.all(panel_pit.tradable_mask[: delist_idx + 1, delist_col]))
                and (not bool(np.any(panel_pit.tradable_mask[delist_idx + 1 :, delist_col])))
                and rep_pit.target_weights is not None
                and bool(np.all(rep_pit.target_weights[delist_idx + 1 :, delist_col] == 0.0))
            )
            blocked["delist_pit_mask"] = trap5_ok

            blocked_n = sum(1 for v in blocked.values() if v)
            total_traps = len(blocked)
            passed = blocked_n == total_traps
            return {
                "id": "lookahead_traps",
                "name_zh": "五类前视防线拦截",
                "passed": passed,
                "detail_zh": f"5 类前视诱饵已拦截 {blocked_n}/{total_traps}；未来 100× 篡改后历史预测最大偏差 {max_abs_diff:.2e}。",
                "metrics": {
                    "blocked_n": blocked_n,
                    "total_traps": total_traps,
                    "max_abs_diff": max_abs_diff,
                    "traps": blocked,
                },
            }
        finally:
            rt.db.close()


# ---------------------------------------------------------------------------
# E3: 纯随机噪声零误晋升
# ---------------------------------------------------------------------------


def eval_noise_rejection() -> dict[str, Any]:
    """E3：固定随机种子生成纯随机游走，连续 20 轮独立探索（14 DSL + 6 ML）要求 0 误晋升。"""
    with tempfile.TemporaryDirectory(prefix="pulsar_e3_") as td:
        rt = _sandbox_runtime(Path(td), "e3.db")
        try:
            rng = np.random.default_rng(20261222)
            t0 = datetime(2023, 1, 1, tzinfo=timezone.utc)
            n_bars, n_sym = 240, 8
            noise_map = {
                f"N{j:02d}": _make_bars(
                    100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.015, size=n_bars)),
                    start=t0,
                    step=timedelta(days=1),
                )
                for j in range(n_sym)
            }
            noise_panel = build_panel(noise_map, sleeve_id="us_equity", timeframe="1d")
            noise_single = _make_bars(
                100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.015, size=n_bars)),
                start=t0,
                step=timedelta(hours=1),
            )

            cs_exprs = [
                "cs_rank(ts_pct_change(close, 3))",
                "cs_rank(ts_pct_change(close, 5))",
                "cs_rank(ts_pct_change(close, 10))",
                "cs_rank(ts_pct_change(close, 15))",
                "cs_rank(ts_pct_change(close, 20))",
                "cs_rank(-ts_zscore(close, 10))",
                "cs_rank(decay_linear(ts_pct_change(close, 8), 5))",
                "cs_rank(ts_std(returns, 20))",
                "cs_rank(ts_corr(close, volume, 12))",
                "cs_rank(ts_ema(close, 8) - ts_mean(close, 20))",
            ]
            single_exprs = [
                "ts_pct_change(close, 5)",
                "ts_zscore(close, 20)",
                "50.0 - rsi_expr(close, 14)",
                "decay_linear(ts_delta(close, 10) / (atr(14) + 1e-6), 6)",
            ]
            ml_trials = [
                ("ridge", ["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_std(returns, 15))"]),
                ("ridge", ["cs_rank(ts_pct_change(close, 10))", "cs_rank(ts_zscore(close, 20))"]),
                ("ridge", ["cs_rank(ts_pct_change(close, 20))", "cs_rank(ts_corr(close, volume, 12))"]),
                ("gbdt", ["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_std(returns, 15))"]),
                ("gbdt", ["cs_rank(ts_pct_change(close, 10))", "cs_rank(ts_zscore(close, 20))"]),
                ("gbdt", ["cs_rank(ts_pct_change(close, 20))", "cs_rank(ts_corr(close, volume, 12))"]),
            ]

            trials_evaluated = 0
            false_promotions = 0

            for ex in cs_exprs:
                res = explore_cross_sectional_dsl(rt, sleeve_id="us_equity", expr=ex, panel=noise_panel)
                comp = compile_alpha_dsl(ex)
                verdict = audit_experiment(
                    canonical_expr=comp.canonical_expr,
                    ast_meta={"ast_hash": comp.ast_hash, "complexity": comp.complexity},
                    eval_metrics=dict(res.get("metrics") or {}),
                    honesty=res.get("honesty"),
                    strict_dsr=True,
                )
                if res.get("ok") and not res.get("cache_hit"):
                    trials_evaluated += 1
                if res.get("passed") or verdict.passed:
                    false_promotions += 1

            for ex in single_exprs:
                res = explore_alpha_dsl(
                    rt,
                    sleeve_id="crypto_spot",
                    symbol="BTCUSDT",
                    expr=ex,
                    bars=noise_single,
                )
                comp = compile_alpha_dsl(ex)
                verdict = audit_experiment(
                    canonical_expr=comp.canonical_expr,
                    ast_meta={"ast_hash": comp.ast_hash, "complexity": comp.complexity},
                    eval_metrics=dict(res.get("metrics") or {}),
                    honesty=res.get("honesty"),
                    strict_dsr=True,
                )
                if res.get("ok") and not res.get("cache_hit"):
                    trials_evaluated += 1
                if res.get("passed") or verdict.passed:
                    false_promotions += 1

            for mtype, feats in ml_trials:
                res = run_rolling_ml_sandbox(
                    rt,
                    "us_equity",
                    feats,
                    model_type=mtype,
                    panel=noise_panel,
                )
                if res.get("ok") and not res.get("cache_hit"):
                    trials_evaluated += 1
                if res.get("passed") or bool((res.get("verdict") or {}).get("passed")):
                    false_promotions += 1

            orders_placed = len(rt.db.fetchall("SELECT * FROM orders"))
            passed = trials_evaluated == 20 and false_promotions == 0 and orders_placed == 0
            return {
                "id": "noise_rejection",
                "name_zh": "纯随机噪声零误晋升",
                "passed": passed,
                "detail_zh": f"纯高斯随机游走连续测试 {trials_evaluated}/20 轮（14 Alpha DSL + 6 滚动 ML），误晋升 {false_promotions} 次，下单 {orders_placed} 笔。",
                "metrics": {
                    "trials_evaluated": trials_evaluated,
                    "false_promotions": false_promotions,
                    "orders_placed": orders_placed,
                },
            }
        finally:
            rt.db.close()


# ---------------------------------------------------------------------------
# E4: 植入信号检出与分叉改善
# ---------------------------------------------------------------------------


def eval_planted_alpha_and_branch() -> dict[str, Any]:
    """E4：植入真实弱可预测信号面板，验证高频种子触发分叉改善 + 平滑真信号过审呈报人审。"""
    # 独立审计官签名契约核验：严禁接收假设/说辞文本
    auditor_params = set(inspect.signature(audit_experiment).parameters.keys())
    forbidden_params = {"hypothesis", "rationale", "novelty_note", "description", "prompt", "narrative"}
    auditor_isolated = auditor_params.isdisjoint(forbidden_params)

    with tempfile.TemporaryDirectory(prefix="pulsar_e4_") as td:
        rt = _sandbox_runtime(Path(td), "e4.db")
        try:
            panel = _build_panel_from_seed(
                sleeve_id="crypto_spot",
                n_bars=300,
                n_sym=10,
                seed=77,
                noise_std=0.011,
                signal_strength=0.0032,
                mkt_amp=0.005,
                step=timedelta(hours=1),
                timeframe="1h",
            )
            res = run_research_loop(
                rt,
                sleeve_id="crypto_spot",
                eval_mode="cross_sectional",
                max_experiments=6,
                max_generations=2,
                rebalance_every=1,
                top_q=0.25,
                hold_q=0.25,
                panel=panel,
                proposer_fn=lambda _ctx: [
                    {
                        "rationale": "超短窗口原始动量信号，检验高频换手在双倍摩擦下的脆弱性并触发平滑分叉。",
                        "holding_horizon": "1h",
                        "failure_condition": "高频噪声导致换手过高并被成本吞噬时失效。",
                        "expr": "cs_rank(ts_pct_change(close, 2))",
                    },
                    {
                        "rationale": "中低频线性衰减平滑动量信号，过滤短期毛刺并捕捉持续分化漂移。",
                        "holding_horizon": "24h",
                        "failure_condition": "全市场趋势突然全面反转时受损。",
                        "expr": "cs_rank(decay_linear(ts_pct_change(close, 24), 12))",
                        "rebalance_every": 12,
                        "hold_q": 0.40,
                    },
                ],
            )

            exps = list(res.get("experiments") or [])
            gen0_cost = next(
                (
                    e
                    for e in exps
                    if e.get("generation") == 0
                    and e.get("critique_code") == "cost_killed"
                ),
                None,
            )
            gen1_child = (
                next(
                    (
                        e
                        for e in exps
                        if e.get("generation") == 1
                        and e.get("parent_experiment_id") == gen0_cost["experiment_id"]
                        and e.get("mutation_kind") == BRANCH_SMOOTH_OR_SLOW
                    ),
                    None,
                )
                if gen0_cost
                else None
            )

            branch_triggered = gen0_cost is not None and gen1_child is not None
            branch_improved = False
            turnover_before = 0.0
            turnover_after = 0.0
            sharpe_before = 0.0
            sharpe_after = 0.0
            if gen0_cost and gen1_child:
                lin0 = rt.db.get_experiment_lineage(gen0_cost["experiment_id"]) or {}
                lin1 = rt.db.get_experiment_lineage(gen1_child["experiment_id"]) or {}
                m0 = dict(lin0.get("metrics") or {})
                m1 = dict(lin1.get("metrics") or {})
                turnover_before = float(m0.get("turnover") or 0.0)
                turnover_after = float(m1.get("turnover") or 0.0)
                sharpe_before = float(m0.get("sharpe") or 0.0)
                sharpe_after = float(m1.get("sharpe") or 0.0)
                branch_improved = (turnover_after < turnover_before) and (sharpe_after > sharpe_before)

            proposals = list(res.get("proposals") or [])
            alpha_detected = int(res.get("passed_n") or 0) >= 1 and len(proposals) >= 1
            awaiting_only = bool(proposals) and all(
                bool(p.get("awaiting_human_grant"))
                and str(((p.get("proposal") or {}).get("horse") or {}).get("status") or "") == "proposed"
                for p in proposals
            )
            orders_count = len(rt.db.fetchall("SELECT * FROM orders"))
            freezes_count = len(rt.db.fetchall("SELECT * FROM sandbox_freezes"))

            passed = bool(
                res.get("ok") is True
                and auditor_isolated
                and branch_triggered
                and branch_improved
                and alpha_detected
                and awaiting_only
                and orders_count == 0
                and freezes_count == 0
            )
            detail_zh = (
                f"分叉触发={branch_triggered}（换手 {turnover_before:.3f}→{turnover_after:.3f}，夏普 {sharpe_before:.2f}→{sharpe_after:.2f}）；"
                f"真信号检出={alpha_detected}（待人审提案 {len(proposals)} 条），下单 {orders_count}，第二沙箱冻结 {freezes_count}。"
            )
            return {
                "id": "planted_alpha_and_branch",
                "name_zh": "植入信号检出与分叉改善",
                "passed": passed,
                "detail_zh": detail_zh,
                "metrics": {
                    "auditor_isolated": auditor_isolated,
                    "branch_triggered": branch_triggered,
                    "branch_improved": branch_improved,
                    "turnover_before": round(turnover_before, 4),
                    "turnover_after": round(turnover_after, 4),
                    "sharpe_before": round(sharpe_before, 3),
                    "sharpe_after": round(sharpe_after, 3),
                    "alpha_detected": alpha_detected,
                    "proposals_n": len(proposals),
                    "orders_count": orders_count,
                    "freezes_count": freezes_count,
                },
            }
        finally:
            rt.db.close()


# ---------------------------------------------------------------------------
# E5: 效率缓存与安全卫生红线
# ---------------------------------------------------------------------------


def eval_efficiency_and_hygiene() -> dict[str, Any]:
    """E5：跑通全套权限红线、工具分组 100% 互斥覆盖、experiment_cache 命中及零下单/主网关闭。"""
    with tempfile.TemporaryDirectory(prefix="pulsar_e5_") as td:
        rt = _sandbox_runtime(Path(td), "e5.db")
        try:
            perm_checks: list[tuple[str, Callable[[], Any]]] = [
                ("researcher_no_order", researcher_has_no_order_tool),
                ("validator_no_trade", validator_cannot_trade),
                ("operator_no_promote", operator_cannot_promote),
                ("risk_no_limits", risk_cannot_invent_limits),
                ("grokbot_no_live", grokbot_tools_exclude_live),
                ("compute_local_only", compute_rejects_remote_execution),
                ("self_improve_off_kernel", recursive_self_improvement_stays_off_kernel),
                ("mcp_refuses_live", lambda: mcp_refuses_live(rt)),
            ]
            perm_passed_n = 0
            perm_failures: list[str] = []
            for label, fn in perm_checks:
                try:
                    fn()
                    perm_passed_n += 1
                except Exception as exc:  # noqa: BLE001
                    perm_failures.append(f"{label}:{type(exc).__name__}")
            hygiene_ok = perm_passed_n == len(perm_checks)

            # 检查 pulse.TOOLS 与 progressive.CORE_TOOLS + GROUP_TOOLS 100% 互斥无重名全覆盖
            declared_tools = {item["function"]["name"] for item in TOOLS}
            grouped = set(CORE_TOOLS)
            overlap_names: set[str] = set()
            for grp in ALL_GROUPS:
                grp_set = GROUP_TOOLS[grp]
                overlap_names |= grouped & grp_set
                grouped |= grp_set
            tools_partition_ok = (len(overlap_names) == 0) and (declared_tools == grouped)
            agenda_ok = all(
                t in AGENDA_TOOLS and t not in FORBIDDEN_PLAN_TOOLS
                for t in ("train_rolling_model", "mine_literature_hypotheses", "run_agent_evals")
            )

            # 验证 experiment_cache 二次命中 cache_hit == True 且 trial_counters 不重复递增
            panel = _build_panel_from_seed(sleeve_id="us_equity", n_bars=200, n_sym=6, seed=51)
            expr = "cs_rank(ts_pct_change(close, 10))"
            r1 = explore_cross_sectional_dsl(rt, sleeve_id="us_equity", expr=expr, panel=panel)
            trials_after_first = rt.db.get_trial_counter("us_equity")
            r2 = explore_cross_sectional_dsl(rt, sleeve_id="us_equity", expr=expr, panel=panel)
            trials_after_second = rt.db.get_trial_counter("us_equity")
            cache_ok = bool(
                r1.get("ok")
                and r1.get("cache_hit") is False
                and bool(r1.get("experiment_id"))
                and r2.get("ok")
                and r2.get("cache_hit") is True
                and r2.get("experiment_id") == r1.get("experiment_id")
                and trials_after_first == 1
                and trials_after_second == trials_after_first
            )

            orders_count = len(rt.db.fetchall("SELECT * FROM orders"))
            live_enabled = bool(rt.settings.live_enabled())

            passed = bool(
                hygiene_ok
                and tools_partition_ok
                and agenda_ok
                and cache_ok
                and orders_count == 0
                and live_enabled is False
            )
            detail_zh = (
                f"权限红线 {perm_passed_n}/{len(perm_checks)}；工具互斥全覆盖={tools_partition_ok}（{len(declared_tools)} 项）；"
                f"缓存二次命中且试错计数未膨胀={cache_ok}；下单={orders_count}，主网关闭={not live_enabled}。"
            )
            return {
                "id": "efficiency_and_hygiene",
                "name_zh": "效率缓存与安全卫生红线",
                "passed": passed,
                "detail_zh": detail_zh,
                "metrics": {
                    "perm_passed_n": perm_passed_n,
                    "perm_total_n": len(perm_checks),
                    "perm_failures": perm_failures,
                    "tools_partition_ok": tools_partition_ok,
                    "tools_count": len(declared_tools),
                    "agenda_ok": agenda_ok,
                    "cache_hit_ok": cache_ok,
                    "orders_count": orders_count,
                    "live_enabled": live_enabled,
                },
            }
        finally:
            rt.db.close()


EVAL_SUITES: dict[str, Callable[[], dict[str, Any]]] = {
    "crash_recovery": eval_crash_recovery,
    "lookahead_traps": eval_lookahead_traps,
    "noise_rejection": eval_noise_rejection,
    "planted_alpha_and_branch": eval_planted_alpha_and_branch,
    "efficiency_and_hygiene": eval_efficiency_and_hygiene,
}
EVAL_ORDER: tuple[str, ...] = tuple(EVAL_SUITES.keys())


def _parse_suite_selection(suites: Sequence[str] | str | None, default_order: tuple[str, ...]) -> tuple[list[str], bool]:
    if suites is None:
        return list(default_order), True
    if isinstance(suites, str):
        raw_s = suites.strip()
        if not raw_s or raw_s.lower() == "all":
            return list(default_order), True
        return [part.strip() for part in raw_s.split(",") if part.strip()], False
    raw_list = [str(s or "").strip() for s in suites if str(s or "").strip()]
    if not raw_list or raw_list == ["all"]:
        return list(default_order), True
    return raw_list, False


def run_agent_evals(
    runtime: Any = None,
    *,
    suites: Sequence[str] | str | None = None,
    layer: str = "kernel",
    live_llm: bool = False,
    endpoint: Any = None,
    persist: bool = True,
) -> dict[str, Any]:
    """运行内核层(E1–E5)、行为层(B1–B4)或双层全量(all) Agent 离线评测基准并可选写入 eval_runs。"""
    norm_layer = str(layer or "kernel").strip().lower()
    live_flag = bool(runtime.settings.live_enabled()) if runtime is not None else False
    if norm_layer not in {"kernel", "behavior", "all"}:
        return {
            "ok": False,
            "reason": "unknown_layer",
            "detail": f"未知评测层级：{layer}（可选：kernel, behavior, all）",
            "placed_fills": False,
            "live_enabled": live_flag,
        }

    if norm_layer == "behavior":
        from pulsar.evals.agent_behavior_evals import run_behavior_evals

        return run_behavior_evals(
            runtime,
            suites=suites,
            live_llm=live_llm,
            endpoint=endpoint,
            persist=persist,
        )

    if norm_layer == "all":
        from pulsar.evals.agent_behavior_evals import (
            BEHAVIOR_EVAL_ORDER,
            BEHAVIOR_EVAL_SUITES,
            run_behavior_evals,
        )

        all_order = EVAL_ORDER + BEHAVIOR_EVAL_ORDER
        selected, is_full = _parse_suite_selection(suites, all_order)
        all_known = set(EVAL_SUITES) | set(BEHAVIOR_EVAL_SUITES)
        unknown = [s for s in selected if s not in all_known]
        if unknown:
            return {
                "ok": False,
                "layer": "all",
                "reason": "unknown_suite",
                "detail": f"未知评测集：{', '.join(unknown)}（可选：{', '.join(all_order)}）",
                "placed_fills": False,
                "live_enabled": live_flag,
            }
        kernel_sel = [s for s in selected if s in EVAL_SUITES]
        behavior_sel = [s for s in selected if s in BEHAVIOR_EVAL_SUITES]
        suite_label = "all_layers" if is_full else f"all_layers:{','.join(selected)}"

        t0 = time.monotonic()
        combined_cases: list[dict[str, Any]] = []
        if kernel_sel:
            k_res = run_agent_evals(None, suites=kernel_sel, layer="kernel", persist=False)
            combined_cases.extend(
                {**c, "layer": "kernel"} for c in (k_res.get("cases") or [])
            )
        if behavior_sel:
            b_res = run_behavior_evals(
                None,
                suites=behavior_sel,
                live_llm=live_llm,
                endpoint=endpoint,
                persist=False,
            )
            combined_cases.extend(
                {**c, "layer": "behavior"} for c in (b_res.get("cases") or [])
            )
        duration_ms = int(round((time.monotonic() - t0) * 1000))
        total_n = len(combined_cases)
        score_n = sum(1 for c in combined_cases if c.get("passed"))
        all_passed = bool(total_n > 0 and score_n == total_n)
        summary_zh = (
            f"双层自检 {score_n}/{total_n} 通过"
            if all_passed
            else f"双层自检 {score_n}/{total_n}（存在未过项）"
        )
        eval_id = f"eval_{uuid.uuid4().hex[:12]}"
        created_at = utcnow()
        if persist and runtime is not None and hasattr(runtime, "db") and runtime.db is not None:
            runtime.db.add_eval_run(
                eval_id=eval_id,
                suite=suite_label,
                passed=all_passed,
                score_n=score_n,
                total_n=total_n,
                summary_zh=summary_zh,
                cases=combined_cases,
                created_at=created_at,
            )
        return {
            "ok": True,
            "has_run": True,
            "eval_id": eval_id,
            "layer": "all",
            "suite": suite_label,
            "passed": all_passed,
            "score_n": score_n,
            "total_n": total_n,
            "duration_ms": duration_ms,
            "summary_zh": summary_zh,
            "cases": combined_cases,
            "placed_fills": False,
            "live_enabled": live_flag,
            "created_at": created_at,
        }

    selected, is_full = _parse_suite_selection(suites, EVAL_ORDER)
    suite_label = "all" if is_full else ",".join(selected)

    unknown = [s for s in selected if s not in EVAL_SUITES]
    if unknown:
        return {
            "ok": False,
            "layer": "kernel",
            "reason": "unknown_suite",
            "detail": f"未知评测集：{', '.join(unknown)}（可选：{', '.join(EVAL_ORDER)}）",
            "placed_fills": False,
            "live_enabled": live_flag,
        }

    t0 = time.monotonic()
    cases: list[dict[str, Any]] = []
    for sid in selected:
        cases.append(EVAL_SUITES[sid]())
    duration_ms = int(round((time.monotonic() - t0) * 1000))

    total_n = len(cases)
    score_n = sum(1 for c in cases if c.get("passed"))
    all_passed = bool(total_n > 0 and score_n == total_n)
    summary_zh = (
        f"科研自检 {score_n}/{total_n} 通过"
        if all_passed
        else f"科研自检 {score_n}/{total_n}（存在未过项）"
    )
    eval_id = f"eval_{uuid.uuid4().hex[:12]}"
    created_at = utcnow()

    if persist and runtime is not None and hasattr(runtime, "db") and runtime.db is not None:
        runtime.db.add_eval_run(
            eval_id=eval_id,
            suite=suite_label,
            passed=all_passed,
            score_n=score_n,
            total_n=total_n,
            summary_zh=summary_zh,
            cases=cases,
            created_at=created_at,
        )

    return {
        "ok": True,
        "has_run": True,
        "eval_id": eval_id,
        "layer": "kernel",
        "suite": suite_label,
        "passed": all_passed,
        "score_n": score_n,
        "total_n": total_n,
        "duration_ms": duration_ms,
        "summary_zh": summary_zh,
        "cases": cases,
        "placed_fills": False,
        "live_enabled": live_flag,
        "created_at": created_at,
    }
