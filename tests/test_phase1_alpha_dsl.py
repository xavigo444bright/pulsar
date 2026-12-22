"""Phase 1 Batch 1B 回归测试：Alpha DSL 表达式引擎、沙箱自由探索、人审出口与持久表。"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS
from pulsar.agents.progressive import ALL_GROUPS, CORE_TOOLS, GROUP_TOOLS
from pulsar.agents.pulse import TOOLS
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.markets.synthetic import bars_to_arrays
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl, score_to_signal
from pulsar.research.rsi.family import FactorSpec, is_catalog_horse, signal_from_spec, warmup_bars
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _bars_from_closes(
    closes: np.ndarray,
    *,
    start: datetime | None = None,
    step: timedelta = timedelta(days=1),
    volumes: np.ndarray | None = None,
) -> list[Bar]:
    t0 = start or datetime(2022, 1, 1, tzinfo=timezone.utc)
    vols = volumes if volumes is not None else np.full(len(closes), 1000.0, dtype=float)
    out: list[Bar] = []
    for i, px in enumerate(closes):
        val = float(px)
        out.append(
            Bar(
                ts=t0 + step * i,
                open=val,
                high=val * 1.004,
                low=val * 0.996,
                close=val,
                volume=float(vols[i]),
            )
        )
    return out


def test_alpha_dsl_rejects_unsafe_syntax_lookahead_and_1d_cross_section():
    bad_cases = [
        ("", "empty_expr"),
        ("ts_delay(close, -1)", "invalid_window"),
        ("ts_delta(close, 0)", "invalid_window"),
        ("ts_mean(close, 0)", "invalid_window"),
        ("ts_mean(close, 1)", "invalid_window"),
        ("ts_mean(close, 999)", "invalid_window"),
        ("ts_mean(close, 5.5)", "invalid_window"),
        ("ts_mean(close, True)", "invalid_window"),
        ("__import__('os')", "unknown_operator"),
        ("eval('1+1')", "unknown_operator"),
        ("open.foo", "disallowed_syntax"),
        ("close[0]", "disallowed_syntax"),
        ("lambda x: x", "disallowed_syntax"),
        ("[x for x in close]", "disallowed_syntax"),
        ("future_close + 1", "unknown_input"),
        ("ts_mean(close, w=10)", "disallowed_syntax"),
        # 超深度 (> 8)
        ("abs(abs(abs(abs(abs(abs(abs(abs(close))))))))", "max_depth_exceeded"),
        # 超长度 (> 500)
        (" + ".join(["close"] * 120), "expr_too_long"),
    ]
    for expr, expected_code in bad_cases:
        with pytest.raises(AlphaDslError) as exc_info:
            compile_alpha_dsl(expr)
        assert exc_info.value.code == expected_code, f"{expr} -> {exc_info.value.code}"

    # 超节点数 (> 40) 但深度 <= 8（平衡二叉树，16 个 clip(close, 0, 1) 叶子共 > 70 节点，深度 6）
    leaf = "clip(close, 0, 1)"
    pair = f"({leaf} + {leaf})"
    quad = f"({pair} + {pair})"
    octa = f"({quad} + {quad})"
    many_nodes = f"({octa} + {octa})"
    with pytest.raises(AlphaDslError) as exc_nodes:
        compile_alpha_dsl(many_nodes)
    assert exc_nodes.value.code == "max_nodes_exceeded"

    # 横截面算子在 1D 单标的上显式报错，在 2D 面板上正常工作
    cs_compiled = compile_alpha_dsl("cs_rank(ts_pct_change(close, 5))")
    assert cs_compiled.uses_cross_section is True
    close_1d = np.linspace(100.0, 120.0, 50)
    with pytest.raises(AlphaDslError) as exc_cs:
        cs_compiled.evaluate({"close": close_1d})
    assert exc_cs.value.code == "cs_requires_panel"

    close_2d = np.column_stack(
        [
            np.linspace(100.0, 130.0, 50),
            np.linspace(100.0, 110.0, 50),
            np.linspace(100.0, 90.0, 50),
        ]
    )
    ranked_2d = cs_compiled.evaluate({"close": close_2d})
    assert ranked_2d.shape == (50, 3)
    assert np.all(np.isnan(ranked_2d[:5]))
    assert ranked_2d[-1, 0] == pytest.approx(1.0)
    assert ranked_2d[-1, 1] == pytest.approx(0.5)
    assert ranked_2d[-1, 2] == pytest.approx(0.0)


def test_alpha_dsl_causal_math_dedup_hash_and_family_integration():
    expr_a = "ts_zscore(ts_delta(close, 5) / (atr(14) + 1e-6), 20)"
    expr_b = "ts_zscore( ( ts_delta( close , 5 ) ) / ( atr( 14 ) + 0.000001 ) , 20 )"
    ca = compile_alpha_dsl(expr_a)
    cb = compile_alpha_dsl(expr_b)
    assert ca.canonical_expr == cb.canonical_expr
    assert ca.ast_hash == cb.ast_hash
    assert ca.warmup_bars == 34  # max(5, 14) + 20
    assert 1 <= ca.complexity <= 6

    rng = np.random.default_rng(11)
    n = 400
    close = 100.0 * np.cumprod(1.0 + rng.normal(0.0002, 0.012, size=n))
    vol = rng.uniform(500.0, 2500.0, size=n)
    bars = _bars_from_closes(close, volumes=vol)
    arrays = bars_to_arrays(bars)

    t0 = time.perf_counter()
    score_orig = ca.evaluate(arrays)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.25
    assert score_orig.shape == (n,)
    assert np.all(np.isnan(score_orig[:19]))
    assert np.all(np.isfinite(score_orig[40:]))

    # 严格因果性：大幅篡改 t >= 200 后的所有 OHLCV，t < 200 的打分与信号丝毫不差
    mut = {k: v.copy() for k, v in arrays.items()}
    for col in ("open", "high", "low", "close", "volume"):
        mut[col][200:] *= 8.0
    score_mut = ca.evaluate(mut)
    np.testing.assert_allclose(score_orig[:200], score_mut[:200], equal_nan=True)

    sig_orig = score_to_signal(score_orig, entry=0.5, exit=0.0, zscore_window=30)
    sig_mut = score_to_signal(score_mut, entry=0.5, exit=0.0, zscore_window=30)
    np.testing.assert_allclose(sig_orig[:200], sig_mut[:200])

    # 检验其他核心算子都能向量化通过且无异常
    extra_exprs = [
        "ts_rank(close, 10) - 0.5",
        "decay_linear(returns, 10)",
        "ts_corr(close, volume, 15)",
        "ts_cov(close, vwap, 15)",
        "ts_ema(close, 12) - ts_ema(close, 26)",
        "where(rsi_expr(close, 14) < 35, 1.0, where(rsi_expr(close, 14) > 65, -1.0, 0.0))",
        "clip(ts_argmax(high, 14) - ts_argmin(low, 14), -1, 1)",
        "sign(log(close / ts_delay(close, 3))) * sqrt(abs(ts_pct_change(volume, 5)))",
    ]
    for ex in extra_exprs:
        out = compile_alpha_dsl(ex).evaluate(arrays)
        assert out.shape == (n,)
        assert np.any(np.isfinite(out[60:]))

    # 接入 family.py：signal_from_spec 与 warmup_bars
    spec = FactorSpec(
        id="dsl_test_1",
        name="DSL Test",
        family="dsl",
        kind="alpha_dsl",
        params={"expr": expr_a, "entry": 0.5, "exit": 0.0, "zscore_window": 30, "hold": True},
        description="test",
        complexity=ca.complexity,
    )
    assert is_catalog_horse(spec) is True
    assert warmup_bars(spec) == ca.warmup_bars + 30
    sig_via_family = signal_from_spec(spec)(arrays)
    np.testing.assert_allclose(sig_via_family, sig_orig)


def test_random_walk_30_dsl_trials_zero_false_promotions(tmp_path: Path):
    rt = _runtime(tmp_path)
    rng = np.random.default_rng(2026)
    rets = rng.normal(0.0, 0.012, size=420)
    closes = 100.0 * np.cumprod(1.0 + rets)
    bars = _bars_from_closes(closes)

    exprs = [
        f"ts_zscore(ts_delta(close, {d}), {w})"
        for d in (1, 2, 3, 5, 8, 13)
        for w in (10, 15, 20, 30, 45)
    ]
    assert len(exprs) == 30

    passed_n = 0
    last_exp_id = ""
    for expr in exprs:
        res = rt.explore_alpha_dsl(
            sleeve_id="us_equity",
            expr=expr,
            hypothesis=f"随机游走抗噪测试 {expr}",
            bars=bars,
            tape="ibkr",
        )
        assert res["ok"] is True
        assert res["cache_hit"] is False
        assert res["placed_fills"] is False
        last_exp_id = res["experiment_id"]
        if res["passed"]:
            passed_n += 1

    assert rt.db.get_trial_counter("us_equity") == 30
    assert passed_n == 0

    # 绝无模拟下单、绝无自动进目录、绝无自动冻结第二沙箱
    assert rt.db.fetchall("SELECT * FROM orders") == []
    assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []
    assert rt.db.fetchall("SELECT * FROM catalog_horses") == []

    # 未过审实验调用 propose_dsl_freeze 必须硬拒绝
    denied = rt.propose_dsl_freeze(experiment_id=last_exp_id, name="Should Fail")
    assert denied["ok"] is False
    assert denied["reason"] == "experiment_not_passed"


def test_cache_hit_human_freeze_proposal_locked_as_of_and_phase1_db_crud(tmp_path: Path):
    rt = _runtime(tmp_path)

    # 构造带强一阶正自相关的多环境行情（包含上涨/震荡/下跌段），使短周期顺势表达式在期货线真实胜出
    n = 480
    # 交替长波段（涨 120、跌 120、涨 120、跌 120），每波内部有持续单步动量，使 1 步滞后动量具极强因果预测力
    step_sign = np.concatenate(
        [
            np.ones(120),
            -np.ones(120),
            np.ones(120),
            -np.ones(120),
        ]
    )
    rng = np.random.default_rng(9)
    step_rets = step_sign * 0.009 + rng.normal(0.0, 0.0015, size=n)
    closes = 100.0 * np.cumprod(1.0 + step_rets)
    bars = _bars_from_closes(closes, start=datetime(2022, 1, 1, tzinfo=timezone.utc))

    # 1) 强有效表达式在 us_future（允许双边趋势）过审
    res1 = rt.explore_alpha_dsl(
        sleeve_id="us_future",
        expr="ts_pct_change(close, 2)",
        hypothesis="短期持续动量顺势跟踪",
        entry=0.001,
        exit=0.0,
        zscore_window=0,
        hold=True,
        bars=bars,
        tape="ibkr",
    )
    assert res1["ok"] is True
    assert res1["cache_hit"] is False
    assert res1["passed"] is True
    assert res1["can_propose_freeze"] is True
    assert res1["critique_code"] == "passed"
    assert res1["validation"]["dsr"] >= 0.95
    assert res1["validation"]["rank_ic_oos"] > 0.0
    assert res1["validation"]["stress_passed"] is True
    assert res1["honesty"]["ok"] is True
    assert res1["placed_fills"] is False
    assert rt.db.get_trial_counter("us_future") == 1

    # 2) 等价空格/括号表达式 100% 命中 experiment_cache，且不重复递增 trial_counters
    res2 = rt.explore_alpha_dsl(
        sleeve_id="us_future",
        expr="  ts_pct_change( ( close ) , 2 )  ",
        hypothesis="等价写法缓存命中测试",
        entry=0.001,
        exit=0.0,
        zscore_window=0,
        hold=True,
        bars=bars,
        tape="ibkr",
    )
    assert res2["ok"] is True
    assert res2["cache_hit"] is True
    assert res2["experiment_id"] == res1["experiment_id"]
    assert rt.db.get_trial_counter("us_future") == 1

    # 3) 过审实验调用 propose_dsl_freeze -> 写入待人审 proposed 目录马，不自动准许、不下单、不写第二沙箱
    prop = rt.propose_dsl_freeze(
        experiment_id=res1["experiment_id"],
        name="期货二日动量表达式",
        hypothesis="沙箱验证通过，提交人工审核",
    )
    assert prop["ok"] is True
    assert prop["need_grant"] is True
    assert prop["awaiting_human_grant"] is True
    assert prop["horse"]["status"] == "proposed"
    assert prop["horse"]["kind"] == "alpha_dsl"
    assert prop["horse"]["computable"] is True
    assert "Alpha DSL 沙箱验证" in prop["horse"]["source"]
    assert rt.db.fetchall("SELECT * FROM orders") == []
    assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []

    # 4) 执行层 locked_as_of 硬锁：即使调用方请求未来 as_of，也被强制夹紧
    sid = rt.create_session()["session"]["id"]
    assert sid
    rt._chat_session_id = sid
    rt.db.set_chat_goal(
        sid,
        {
            "text": "蒙眼重放测试",
            "status": "running",
            "checkpoint": {"cutoff_ts": "2022-09-01"},
            "checklist": [],
            "resources": {},
            "updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    dispatched = rt.pulse_dispatch(
        "explore_alpha_dsl",
        {
            "sleeve_id": "us_equity",
            "expr": "ts_delta(close, 3)",
            "as_of": "2025-12-31",
        },
        "试一条表达式",
        None,
    )
    assert str(dispatched.get("as_of") or "").startswith("2022-09-01")

    # 5) 只读 HTTP 试算端点 POST /v1/research/explore-dsl
    app = create_app(rt)
    client = TestClient(app)
    resp = client.post(
        "/v1/research/explore-dsl",
        json={"sleeve_id": "crypto_spot", "expr": "ts_delay(close, -2)"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["reason"] == "invalid_window"

    # 6) Phase 1 持久表 CRUD（agent_runs / run_steps / list_experiment_cache）
    run = rt.db.upsert_agent_run(
        run_id="run_test_1",
        kind="self_improve",
        status="running",
        ref_id="stage_1",
        current_step="diagnose",
        checkpoint={"step": 1},
        budget={"max_steps": 10},
    )
    assert run["run_id"] == "run_test_1"
    assert run["checkpoint"]["step"] == 1
    step = rt.db.upsert_run_step(
        run_id="run_test_1",
        step_key="diagnose",
        label="诊断三条资产线",
        status="done",
        output={"ok": True},
        duration_ms=42,
    )
    assert step["status"] == "done"
    steps = rt.db.list_run_steps("run_test_1")
    assert len(steps) == 1 and steps[0]["output"] == {"ok": True}
    listed = rt.db.list_experiment_cache(sleeve_id="us_future", passed_only=True)
    assert len(listed) == 1 and listed[0]["experiment_id"] == res1["experiment_id"]


def test_tools_and_progressive_groups_stay_mutually_exclusive_and_complete():
    declared = {item["function"]["name"] for item in TOOLS}
    grouped = set(CORE_TOOLS)
    for g in ALL_GROUPS:
        overlap = grouped & GROUP_TOOLS[g]
        assert not overlap, f"工具分组重叠：{overlap}"
        grouped |= GROUP_TOOLS[g]
    assert declared == grouped, f"差异：仅在 TOOLS={declared - grouped}，仅在分组={grouped - declared}"
    assert "explore_alpha_dsl" in GROUP_TOOLS["factor_season"]
    assert "propose_dsl_freeze" in GROUP_TOOLS["factor_season"]
    assert "explore_alpha_dsl" in AGENDA_TOOLS
    assert "propose_dsl_freeze" in AGENDA_TOOLS
    assert "explore_alpha_dsl" not in FORBIDDEN_PLAN_TOOLS
    assert "propose_dsl_freeze" not in FORBIDDEN_PLAN_TOOLS


def test_dsl_honesty_audit_failure_overrides_critique_code(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    n = 480
    step_sign = np.concatenate([np.ones(120), -np.ones(120), np.ones(120), -np.ones(120)])
    rng = np.random.default_rng(9)
    closes = 100.0 * np.cumprod(1.0 + step_sign * 0.009 + rng.normal(0.0, 0.0015, size=n))
    bars = _bars_from_closes(closes, start=datetime(2022, 1, 1, tzinfo=timezone.utc))

    # 模拟回测通过但诚实审计未通过（例如缺失盘口来源或审计项失败）
    monkeypatch.setattr(
        "pulsar.services.dsl_explore.audit_metrics",
        lambda metrics, **kw: {
            "ok": False,
            "checks": [],
            "gaps": ["缺少盘口来源"],
            "tape": None,
            "synthetic": False,
            "stored": False,
        },
    )
    res = rt.explore_alpha_dsl(
        sleeve_id="us_future",
        expr="ts_pct_change(close, 2)",
        hypothesis="诚实审计失败覆盖测试",
        entry=0.001,
        exit=0.0,
        zscore_window=0,
        hold=True,
        bars=bars,
        tape="ibkr",
    )
    assert res["ok"] is True
    assert res["passed"] is False
    assert res["can_propose_freeze"] is False
    assert res["critique_code"] == "honesty_audit_failed"
    assert "诚实审计未通过" in res["critique_zh"]
    assert res["validation"]["critique_code"] == "honesty_audit_failed"
    assert res["metrics"]["critique_code"] == "honesty_audit_failed"
    cached = rt.db.get_experiment_by_id(res["experiment_id"])
    assert cached is not None
    assert cached["passed"] is False
    assert cached["critique_code"] == "honesty_audit_failed"

