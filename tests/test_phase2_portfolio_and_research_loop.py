"""Phase 2 Batch 2B 回归测试：M7 组合经理层 + M8 六态科研自进化机、实验谱系与独立审计官。"""

from __future__ import annotations

import inspect
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS
from pulsar.agents.auditor import (
    BRANCH_ABANDON,
    BRANCH_ORTHOGONALIZE,
    BRANCH_PROMOTE_GATE,
    BRANCH_REGIME_FILTER,
    BRANCH_SIMPLIFY_EXPR,
    BRANCH_SMOOTH_OR_SLOW,
    audit_experiment,
)
from pulsar.agents.progressive import ALL_GROUPS, CORE_TOOLS, GROUP_TOOLS
from pulsar.agents.pulse import TOOLS
from pulsar.api.app import create_app
from pulsar.backtest.cross_sectional import build_panel
from pulsar.config import Settings
from pulsar.portfolio.manager import (
    MAX_STRATEGY_WEIGHT,
    MAX_SYMBOL_WEIGHT,
    check_correlation_budget,
    evaluate_marginal_contribution,
    volatility_target_weights,
)
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p2b.db",
        pulsar_data_dir=tmp_path,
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
) -> list[Bar]:
    t0 = start or datetime(2022, 1, 1, tzinfo=timezone.utc)
    return [
        Bar(
            ts=t0 + step * i,
            open=float(px),
            high=float(px * 1.004),
            low=float(px * 0.996),
            close=float(px),
            volume=1000.0,
        )
        for i, px in enumerate(closes)
    ]


def _build_alpha_panel(sleeve_id: str = "us_equity", *, n_bars: int = 300, n_sym: int = 12):
    rng = np.random.default_rng(77)
    step = timedelta(hours=1) if sleeve_id == "crypto_spot" else timedelta(days=1)
    tf = "1h" if sleeve_id == "crypto_spot" else "1d"
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    mkt_wave = 0.004 * np.sin(np.arange(n_bars, dtype=float) / 25.0)
    bars_map: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        alpha_drift = 0.0038 if j < 3 else (-0.0012 if j >= 9 else 0.0002)
        r = mkt_wave + alpha_drift + rng.normal(0.0, 0.003, size=n_bars)
        c = 100.0 * np.cumprod(1.0 + r)
        sym = f"COIN{j:02d}USDT" if sleeve_id == "crypto_spot" else f"EQ{j:02d}"
        bars_map[sym] = _make_bars(c, start=start, step=step)
    return build_panel(bars_map, sleeve_id=sleeve_id, timeframe=tf)


def test_portfolio_manager_corr_vol_targeting_caps_and_marginal_contribution():
    rng = np.random.default_rng(12)
    n = 160
    r_a = rng.normal(0.0012, 0.008, size=n)
    # 高度相关冗余信号 (|r| > 0.70)
    r_dup = r_a * 0.95 + rng.normal(0.0, 0.002, size=n)
    # 低相关正夏普增量信号（且波动率更高）
    r_low_corr = rng.normal(0.0045, 0.018, size=n)

    # 1) 相关性去重检测
    dup_chk = check_correlation_budget(r_dup, {"strat_a": r_a})
    assert dup_chk["high_corr"] is True
    assert dup_chk["max_abs_corr"] > 0.70
    assert dup_chk["most_correlated_id"] == "strat_a"

    fresh_chk = check_correlation_budget(r_low_corr, {"strat_a": r_a})
    assert fresh_chk["high_corr"] is False
    assert fresh_chk["max_abs_corr"] < 0.70

    # 极短样本 (< 15) 不产生 NaN
    short_chk = check_correlation_budget(r_a[:5], {"strat_a": r_a[:5]})
    assert short_chk["max_abs_corr"] == 0.0

    # 2) 严格因果 Vol Targeting：高波策略权重严格低于低波策略，且三道硬帽绝不越界
    alloc = volatility_target_weights(
        {"low_vol": r_a, "high_vol": r_low_corr},
        sleeve_id="us_equity",
        periods_per_year=252.0,
        style="conservative",
        symbol_exposures_by_id={
            "low_vol": {"AAPL": 1.0},
            "high_vol": {"AAPL": 1.0},
        },
    )
    assert alloc["weights"]["high_vol"] < alloc["weights"]["low_vol"]
    assert all(w <= MAX_STRATEGY_WEIGHT + 1e-9 for w in alloc["weights"].values())
    assert alloc["symbol_exposures"]["AAPL"] <= MAX_SYMBOL_WEIGHT + 1e-9
    assert alloc["gross_exposure"] <= 1.0 + 1e-9
    assert "max_symbol_weight" in alloc["caps_applied"]

    # 3) 边际贡献测算：加入低相关正夏普候选后组合夏普提升
    marginal = evaluate_marginal_contribution(
        "cand_fresh",
        r_low_corr,
        {"strat_a": r_a},
        sleeve_id="us_equity",
        periods_per_year=252.0,
        style="conservative",
    )
    assert marginal["correlation"]["high_corr"] is False
    assert marginal["delta_sharpe"] > 0.0
    assert 0.0 < marginal["candidate_weight"] <= MAX_STRATEGY_WEIGHT + 1e-9
    assert "报请人审冻结" in marginal["recommendation_zh"]

    marginal_dup = evaluate_marginal_contribution(
        "cand_dup",
        r_dup,
        {"strat_a": r_a},
        sleeve_id="us_equity",
        periods_per_year=252.0,
    )
    assert marginal_dup["correlation"]["high_corr"] is True
    assert "冗余" in marginal_dup["recommendation_zh"]


def test_isolated_auditor_signature_and_deterministic_branching():
    # 硬性隔离检查：audit_experiment 函数签名严禁包含任何假设/说辞文本参数
    params = set(inspect.signature(audit_experiment).parameters.keys())
    forbidden = {"hypothesis", "rationale", "novelty_note", "description", "prompt", "narrative"}
    assert params.isdisjoint(forbidden), f"审计官签名泄漏假设参数：{params & forbidden}"

    base_metrics = {
        "eval_mode": "cross_sectional",
        "bar_count": 300,
        "sharpe": 2.1,
        "excess_sharpe": 0.9,
        "test_sharpe": 1.8,
        "benchmark_test_sharpe": 0.5,
        "dsr": 0.99,
        "rank_ic_oos": 0.15,
        "oos_bars": 60,
        "stress_passed": True,
        "regime_narrow": False,
        "turnover": 0.12,
        "max_drawdown": 0.08,
    }
    ast_meta = {"ast_hash": "h123", "complexity": 2}

    # 1) 全项过关 -> promote_gate
    ok_v = audit_experiment(
        canonical_expr="cs_rank(ts_pct_change(close, 10))",
        ast_meta=ast_meta,
        eval_metrics=base_metrics,
        corr_report={"high_corr": False, "max_abs_corr": 0.2},
        honesty={"ok": True, "gaps": []},
    )
    assert ok_v.passed is True
    assert ok_v.critique_code == "passed"
    assert ok_v.recommended_branch == BRANCH_PROMOTE_GATE

    # 2) 诚实审计失败一票否决
    hon_v = audit_experiment(
        canonical_expr="cs_rank(close)",
        ast_meta=ast_meta,
        eval_metrics=base_metrics,
        honesty={"ok": False, "gaps": ["缺少盘口来源"]},
    )
    assert hon_v.passed is False
    assert hon_v.critique_code == "honesty_audit_failed"
    assert hon_v.recommended_branch == BRANCH_ABANDON

    # 3) 高相关冗余 -> orthogonalize
    corr_v = audit_experiment(
        canonical_expr="cs_rank(close)",
        ast_meta=ast_meta,
        eval_metrics=base_metrics,
        corr_report={"high_corr": True, "max_abs_corr": 0.88, "most_correlated_id": "exp_old"},
        honesty={"ok": True, "gaps": []},
    )
    assert corr_v.passed is False
    assert corr_v.critique_code == "high_corr"
    assert corr_v.recommended_branch == BRANCH_ORTHOGONALIZE

    # 4) 各类统计缺陷映射到精确分叉
    for patch, exp_code, exp_branch in (
        ({"stress_passed": False}, "cost_killed", BRANCH_SMOOTH_OR_SLOW),
        ({"regime_narrow": True}, "regime_narrow", BRANCH_REGIME_FILTER),
        ({"dsr": 0.40}, "overfit_dsr", BRANCH_SIMPLIFY_EXPR),
        ({"rank_ic_oos": -0.05}, "no_ic", BRANCH_ABANDON),
    ):
        v = audit_experiment(
            canonical_expr="cs_rank(close)",
            ast_meta=ast_meta,
            eval_metrics={**base_metrics, **patch},
            honesty={"ok": True, "gaps": []},
        )
        assert v.passed is False
        assert v.critique_code == exp_code
        assert v.recommended_branch == exp_branch


def test_research_loop_schema_branching_promote_gate_and_no_ic_abandon(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    panel_eq = _build_alpha_panel("us_equity")

    # 模拟第 0 代因高频摩擦触发 cost_killed，定向变异（smooth_or_slow）后的第 1 代顺利过审！
    orig_explore_cs = __import__(
        "pulsar.services.dsl_explore", fromlist=["explore_cross_sectional_dsl"]
    ).explore_cross_sectional_dsl
    eval_calls: list[dict[str, Any]] = []

    def _controlled_explore_cs(runtime, **kwargs):
        res = orig_explore_cs(runtime, **kwargs)
        eval_calls.append({"expr": kwargs.get("expr"), "rebalance_every": kwargs.get("rebalance_every")})
        # 仅对第 0 代（尚未经 decay_linear 平滑）模拟 cost_killed，保留其余强统计指标
        if res.get("ok") and "decay_linear" not in str(kwargs.get("expr") or "") and "ts_delta" not in str(kwargs.get("expr") or ""):
            m = dict(res["metrics"])
            m["stress_passed"] = False
            m["critique_code"] = "cost_killed"
            v = dict(res["validation"])
            v["stress_passed"] = False
            v["critique_code"] = "cost_killed"
            return {
                **res,
                "passed": False,
                "can_propose_freeze": False,
                "critique_code": "cost_killed",
                "metrics": m,
                "validation": v,
            }
        return res

    monkeypatch.setattr("pulsar.services.research_loop.explore_cross_sectional_dsl", _controlled_explore_cs)

    def _proposer(ctx: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            # 1) 缺少经济机制说明 -> 必须在 HYPOTHESIZE 阶段拦截，绝不进入评估
            {
                "rationale": "太短",
                "holding_horizon": "5d",
                "failure_condition": "反转失效",
                "expr": "cs_rank(ts_pct_change(close, 5))",
            },
            # 2) 合法假设：第 0 代触发 cost_killed -> BRANCH smooth_or_slow 派生第 1 代过审！
            {
                "rationale": "中期价格动量在分化美股池中持续领先，通过线性平滑降换手。",
                "holding_horizon": "5d",
                "failure_condition": "风格急转或动量崩溃时失效。",
                "expr": "cs_rank(ts_pct_change(close, 10))",
            },
        ]

    out = rt.run_research_loop(
        sleeve_id="us_equity",
        eval_mode="cross_sectional",
        max_experiments=5,
        max_generations=3,
        proposer_fn=_proposer,
        panel=panel_eq,
        rebalance_every=2,
        top_q=0.25,
        hold_q=0.35,
    )
    assert out["ok"] is True
    assert out["rejected_hypotheses_n"] == 1
    assert out["passed_n"] == 1
    assert out["placed_fills"] is False
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False

    # 校验实验谱系：第 0 代 cost_killed -> 第 1 代 generation=1, mutation_kind="smooth_or_slow", parent 准确关联
    exps = out["experiments"]
    assert len(exps) == 2
    gen0, gen1 = exps[0], exps[1]
    assert gen0["generation"] == 0
    assert gen0["critique_code"] == "cost_killed"
    assert gen1["generation"] == 1
    assert gen1["parent_experiment_id"] == gen0["experiment_id"]
    assert gen1["mutation_kind"] == BRANCH_SMOOTH_OR_SLOW
    assert gen1["passed"] is True

    # PROMOTE_GATE：输出 PM 边际贡献与待人审提案（status="proposed"），绝不自动下单或写第二沙箱
    assert len(out["proposals"]) == 1
    prop_pack = out["proposals"][0]
    assert prop_pack["awaiting_human_grant"] is True
    assert prop_pack["marginal_contribution"]["candidate_weight"] > 0.0
    assert prop_pack["proposal"]["ok"] is True
    assert prop_pack["proposal"]["horse"]["status"] == "proposed"
    assert rt.db.fetchall("SELECT * FROM orders") == []
    assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []

    # 校验 no_ic 终止分枝并写入失败记忆
    rng = np.random.default_rng(999)
    noise_bars = {
        f"N{j:02d}": _make_bars(100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.015, size=240)))
        for j in range(10)
    }
    noise_panel = build_panel(noise_bars, sleeve_id="us_equity", timeframe="1d")
    monkeypatch.setattr("pulsar.services.research_loop.explore_cross_sectional_dsl", orig_explore_cs)
    out_noise = rt.run_research_loop(
        sleeve_id="us_equity",
        eval_mode="cross_sectional",
        max_experiments=4,
        max_generations=3,
        max_consecutive_no_ic=1,
        proposer_fn=lambda ctx: [
            {
                "rationale": "噪声反指测试，预期在随机游走上缺乏样本外预测力。",
                "holding_horizon": "5d",
                "failure_condition": "随机游走无自相关时失效。",
                "expr": "cs_rank(-ts_delta(close, 2))",
            },
            {
                "rationale": "第二条假设在连续 no_ic 达到上限后应自动停机。",
                "holding_horizon": "5d",
                "failure_condition": "随机游走无自相关时失效。",
                "expr": "cs_rank(ts_delta(close, 4))",
            },
        ],
        panel=noise_panel,
    )
    assert out_noise["ok"] is True
    assert out_noise["passed_n"] == 0
    assert rt.db.list_experiment_lineage(sleeve_id="us_equity", limit=20)
    assert rt.db.fetchall("SELECT * FROM memories WHERE sleeve_id = 'us_equity'")


def test_research_loop_durable_resume_zero_recompute_dual_sleeve_and_apis(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    panel_crypto = _build_alpha_panel("crypto_spot", n_bars=320, n_sym=12)

    # 1) 在第 1 代中途注入瞬断 -> 中断后用 resume=True 恢复，第 0 代严格 0 次重跑！
    orig_explore_cs = __import__(
        "pulsar.services.dsl_explore", fromlist=["explore_cross_sectional_dsl"]
    ).explore_cross_sectional_dsl
    call_counts: dict[str, int] = {}
    drop_gen1 = {"on": True}

    def _flaky_explore_cs(runtime, **kwargs):
        expr = str(kwargs.get("expr") or "")
        call_counts[expr] = call_counts.get(expr, 0) + 1
        # 第 1 代（含 decay_linear）首次遇 ConnectError
        if "decay_linear" in expr and drop_gen1["on"]:
            raise httpx.ConnectError("crypto api blip")
        res = orig_explore_cs(runtime, **kwargs)
        # 让第 0 代（无 decay_linear）触发 cost_killed 以强制进入第 1 代
        if res.get("ok") and "decay_linear" not in expr:
            m = dict(res["metrics"])
            m["stress_passed"] = False
            m["critique_code"] = "cost_killed"
            v = dict(res["validation"])
            v["stress_passed"] = False
            v["critique_code"] = "cost_killed"
            return {
                **res,
                "passed": False,
                "can_propose_freeze": False,
                "critique_code": "cost_killed",
                "metrics": m,
                "validation": v,
            }
        return res

    monkeypatch.setattr("pulsar.services.research_loop.explore_cross_sectional_dsl", _flaky_explore_cs)

    seed_prop = lambda ctx: [
        {
            "rationale": "加密多币种小时线动量排序，先测短周期再平滑控换手。",
            "holding_horizon": "24h",
            "failure_condition": "全市场系统性闪崩时失效。",
            "expr": "cs_rank(ts_pct_change(close, 10))",
        }
    ]
    run_id = "rl_crypto_resume_test"
    first = rt.run_research_loop(
        sleeve_id="crypto_spot",
        eval_mode="cross_sectional",
        max_experiments=4,
        max_generations=2,
        run_id=run_id,
        retry_backoff_base=0.0,
        proposer_fn=seed_prop,
        panel=panel_crypto,
        rebalance_every=12,
        top_q=0.25,
        hold_q=0.35,
    )
    assert first["ok"] is False
    assert first["interrupted"] is True
    assert first["reason"] == "transient_network"
    gen0_expr = first["experiments"][0]["expr"]
    assert call_counts[gen0_expr] == 1

    # 网络恢复后从断点续跑：第 0 代严格 0 重复计算！
    drop_gen1["on"] = False
    resumed = rt.run_research_loop(
        sleeve_id="crypto_spot",
        eval_mode="cross_sectional",
        max_experiments=4,
        max_generations=2,
        run_id=run_id,
        resume=True,
        retry_backoff_base=0.0,
        proposer_fn=seed_prop,
        panel=panel_crypto,
        rebalance_every=12,
        top_q=0.25,
        hold_q=0.35,
    )
    assert resumed["ok"] is True
    assert call_counts[gen0_expr] == 1  # 第 0 代严格 0 次重跑！
    assert resumed["passed_n"] == 1
    assert rt.db.get_agent_run(run_id)["status"] == "done"
    # 资产线物理隔离：crypto_spot 谱系不混入 us_equity
    assert len(rt.db.list_experiment_lineage(sleeve_id="crypto_spot")) >= 2
    assert rt.db.list_experiment_lineage(sleeve_id="us_equity") == []

    # 2) locked_as_of 硬锁夹紧 pulse_dispatch("explore_cross_sectional") 与 pulse_dispatch("run_research_loop")
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.db.set_chat_goal(
        sid,
        {
            "text": "蒙眼重放防前视",
            "status": "running",
            "checkpoint": {"cutoff_ts": "2023-03-01"},
            "checklist": [],
            "resources": {},
            "updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    dispatched_cs = rt.pulse_dispatch(
        "explore_cross_sectional",
        {"sleeve_id": "us_equity", "expr": "cs_rank(close)", "as_of": "2026-12-31"},
        "横截面测试",
        None,
    )
    assert str(dispatched_cs.get("as_of") or "").startswith("2023-03-01")

    # 3) 只读 API 端点正常响应且主网保持关闭
    app = create_app(rt)
    client = TestClient(app)

    lin_resp = client.get("/v1/research/lineage?sleeve_id=crypto_spot&limit=20")
    assert lin_resp.status_code == 200
    assert lin_resp.json()["count"] >= 2

    pm_resp = client.get("/v1/portfolio/crypto_spot")
    assert pm_resp.status_code == 200
    assert pm_resp.json()["sleeve_id"] == "crypto_spot"
    assert pm_resp.json()["live_enabled"] is False
    assert client.get("/v1/portfolio/unknown_sleeve").status_code == 404

    feat_resp = client.get("/v1/datawarehouse/features?sleeve_id=crypto_spot")
    assert feat_resp.status_code == 200
    assert feat_resp.json()["ok"] is True
    assert client.get("/v1/datawarehouse/features").status_code == 200
    assert client.get("/v1/datawarehouse/features?sleeve_id=bad_sleeve").status_code == 404


def test_phase2_tools_stay_mutually_exclusive_and_complete():
    declared = {item["function"]["name"] for item in TOOLS}
    grouped = set(CORE_TOOLS)
    for g in ALL_GROUPS:
        overlap = grouped & GROUP_TOOLS[g]
        assert not overlap, f"工具分组重叠：{overlap}"
        grouped |= GROUP_TOOLS[g]
    assert declared == grouped, f"差异：仅在 TOOLS={declared - grouped}，仅在分组={grouped - declared}"
    assert "explore_cross_sectional" in GROUP_TOOLS["factor_season"]
    assert "portfolio_risk_summary" in GROUP_TOOLS["factor_season"]
    assert "run_research_loop" in GROUP_TOOLS["self_improve"]
    for t in ("explore_cross_sectional", "portfolio_risk_summary", "run_research_loop"):
        assert t in AGENDA_TOOLS
        assert t not in FORBIDDEN_PLAN_TOOLS


def test_rules_routing_risk_status_does_not_trip_kill():
    """回归：点击「停机和限额」只读查询必须路由到 risk_status，不能误触 kill；单独「停机」仍路由到 kill。"""
    from pulsar.decision.rules import RuleDecisionPort
    from pulsar.ports.decision import DecisionRequest, Question

    port = RuleDecisionPort()
    opts = {
        "overview": "总览",
        "risk_status": "查看停机和限额状态",
        "kill": "紧急停机",
        "list_asteroids": "列出小行星",
    }

    for readonly_text in ("停机和限额", "查看停机和限额", "停机状态", "限额是多少", "有没有停机"):
        req = DecisionRequest(
            state={"intent": readonly_text},
            questions={"tool": Question(type="choice", instructions="选择工具", options=opts)},
        )
        ans = port.decide(req).answers["tool"]
        assert ans.selected == "risk_status", f"{readonly_text!r} 误路由到 {ans.selected!r}"

    for kill_text in ("停机", "kill", "立即 halt"):
        req = DecisionRequest(
            state={"intent": kill_text},
            questions={"tool": Question(type="choice", instructions="选择工具", options=opts)},
        )
        ans = port.decide(req).answers["tool"]
        assert ans.selected == "kill", f"{kill_text!r} 未路由到 kill，而是 {ans.selected!r}"


def test_phase2_review_regressions_gross_cap_missing_feature_auditor_and_loop_guards(tmp_path: Path):
    """覆盖 Phase 2 复核 4 项回归：gross_cap、单标缺特征防护、审计官口径一致、同轮相关性拦截与防自环停枝。"""
    # 1) us_future 空与非空均返回 gross_cap == 1.5
    empty_fut = volatility_target_weights({}, sleeve_id="us_future")
    assert empty_fut["gross_cap"] == pytest.approx(1.5)
    rng = np.random.default_rng(7)
    nonempty_fut = volatility_target_weights(
        {f"f{i}": rng.normal(0.001, 0.005, size=60) for i in range(6)},
        sleeve_id="us_future",
        style="aggressive",
    )
    assert nonempty_fut["gross_cap"] == pytest.approx(1.5)
    assert volatility_target_weights({}, sleeve_id="crypto_spot")["gross_cap"] == pytest.approx(1.0)

    # 2) 单标的 explore_alpha_dsl 引用缺失特征列 -> 优雅返回 missing_feature 且不递增 trial_counters
    rt = _runtime(tmp_path)
    bars_btc = _make_bars(
        100.0 * np.cumprod(1.0 + rng.normal(0.0005, 0.01, size=240)),
        step=timedelta(hours=1),
    )
    before_trials = rt.db.get_trial_counter("crypto_spot")
    miss = rt.explore_alpha_dsl(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        expr="ts_zscore(market_breadth, 20)",
        bars=bars_btc,
    )
    assert miss["ok"] is False
    assert miss["reason"] == "missing_feature"
    assert rt.db.get_trial_counter("crypto_spot") == before_trials

    # 3) 独立审计官精准拦截 walk_forward_majority_failed 与 complexity > 6
    good_metrics = {
        "eval_mode": "single",
        "bar_count": 300,
        "sharpe": 1.8,
        "excess_sharpe": 0.9,
        "test_sharpe": 1.4,
        "baseline_test_sharpe": 0.5,
        "folds": 3,
        "fold_wins": 2,
        "dsr": 0.99,
        "rank_ic_oos": 0.12,
        "oos_bars": 60,
        "stress_passed": True,
        "regime_narrow": False,
        "turnover": 0.15,
        "max_drawdown": 0.12,
    }
    wf_fail = audit_experiment(
        canonical_expr="ts_zscore(close, 20)",
        ast_meta={"ast_hash": "wf_h", "complexity": 2},
        eval_metrics={**good_metrics, "folds": 3, "fold_wins": 1},
        honesty={"ok": True, "gaps": []},
    )
    assert wf_fail.passed is False
    assert wf_fail.critique_code == "walk_forward_majority_failed"

    cplx_fail = audit_experiment(
        canonical_expr="ts_zscore(close, 20)",
        ast_meta={"ast_hash": "cx_h", "complexity": 7},
        eval_metrics=good_metrics,
        honesty={"ok": True, "gaps": []},
    )
    assert cplx_fail.passed is False
    assert cplx_fail.critique_code == "too_complex"
    assert cplx_fail.recommended_branch == BRANCH_SIMPLIFY_EXPR

    # 4) 同轮科研循环中两个高相关过审假设串联提出 -> 第二个立刻被 high_corr 拦截
    panel_eq = _build_alpha_panel("us_equity", n_bars=320, n_sym=12)
    out_corr = rt.run_research_loop(
        sleeve_id="us_equity",
        eval_mode="cross_sectional",
        max_experiments=6,
        max_generations=1,
        proposer_fn=lambda ctx: [
            {
                "rationale": "第一条中期横截面动量假设，应在分化股票池率先通过审计。",
                "holding_horizon": "5d",
                "failure_condition": "动量反转时失效。",
                "expr": "cs_rank(ts_pct_change(close, 10))",
            },
            {
                "rationale": "第二条极近窗口动量假设，与第一条高度相关，应在同轮立刻被相关性预算拦截。",
                "holding_horizon": "5d",
                "failure_condition": "动量反转时失效。",
                "expr": "cs_rank(ts_pct_change(close, 11))",
            },
        ],
        panel=panel_eq,
        rebalance_every=5,
        top_q=0.25,
        hold_q=0.35,
    )
    assert out_corr["ok"] is True
    assert len(out_corr["experiments"]) == 2
    assert out_corr["experiments"][0]["passed"] is True
    assert out_corr["experiments"][1]["passed"] is False
    assert out_corr["experiments"][1]["critique_code"] == "high_corr"

    # 5) 同假设链变异返回重复 ast_hash 时干净停枝，绝不自环或覆盖父节点（确保真正触发 mutator_fn）
    rt2 = _runtime(tmp_path / "loop_guard")
    orig_explore_cs = __import__(
        "pulsar.services.dsl_explore", fromlist=["explore_cross_sectional_dsl"]
    ).explore_cross_sectional_dsl
    mutator_called = {"n": 0}

    def _force_cost_killed(runtime, **kwargs):
        res = orig_explore_cs(runtime, **kwargs)
        m = dict(res["metrics"])
        m["stress_passed"] = False
        m["critique_code"] = "cost_killed"
        v = dict(res["validation"])
        v["stress_passed"] = False
        v["critique_code"] = "cost_killed"
        return {**res, "passed": False, "critique_code": "cost_killed", "metrics": m, "validation": v}

    import pulsar.services.research_loop as rl_mod

    saved_fn = rl_mod.explore_cross_sectional_dsl
    rl_mod.explore_cross_sectional_dsl = _force_cost_killed
    try:
        def _echo_mutator(ctx: dict[str, Any]):
            mutator_called["n"] += 1
            return (ctx["expr"], {})

        out_guard = rt2.run_research_loop(
            sleeve_id="us_equity",
            eval_mode="cross_sectional",
            max_experiments=5,
            max_generations=3,
            proposer_fn=lambda ctx: [
                {
                    "rationale": "测试原地变异重复表达式防自环保护，不得生成自我指向谱系。",
                    "holding_horizon": "5d",
                    "failure_condition": "无统计边际时淘汰。",
                    "expr": "cs_rank(ts_pct_change(close, 10))",
                }
            ],
            mutator_fn=_echo_mutator,
            panel=panel_eq,
            rebalance_every=5,
            top_q=0.25,
            hold_q=0.35,
        )
    finally:
        rl_mod.explore_cross_sectional_dsl = saved_fn

    assert out_guard["ok"] is True
    assert mutator_called["n"] == 1
    assert len(out_guard["experiments"]) == 1
    lineage_rows = rt2.db.list_experiment_lineage(sleeve_id="us_equity", limit=10)
    assert len(lineage_rows) == 1
    assert lineage_rows[0]["parent_experiment_id"] is None
    assert lineage_rows[0]["parent_experiment_id"] != lineage_rows[0]["experiment_id"]
