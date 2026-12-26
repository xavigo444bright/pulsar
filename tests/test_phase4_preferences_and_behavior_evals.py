"""Phase 4 Batch 4B 专项单测：用户记忆偏好桥接、第二层 Agent 行为评测集与 M17 薄接线。"""

from __future__ import annotations

import inspect
import json
from datetime import timedelta, timezone
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS
from pulsar.agents.auditor import audit_experiment
from pulsar.agents.preferences import UserResearchProfile, extract_user_research_profile
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    select_active_groups,
)
from pulsar.agents.pulse import TOOLS
from pulsar.api.app import create_app
from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.evals import (
    BEHAVIOR_EVAL_ORDER,
    eval_anti_sycophancy_guard,
    eval_communication_quality,
    eval_multi_turn_tool_discipline,
    eval_negative_memory_avoidance,
    eval_preference_steering,
    run_agent_evals,
    run_behavior_evals,
)
from pulsar.execution import PaperFirstOMS
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime
from pulsar.services.research_loop import run_research_loop


def _runtime(tmp_path: Path, name: str = "p4b.db"):
    settings = Settings(
        pulsar_db_path=tmp_path / name,
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
        pulsar_live_confirm="",
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _panel(
    *,
    sleeve_id: str = "us_equity",
    n_bars: int = 220,
    n_sym: int = 6,
    seed: int = 99,
    signal_strength: float = 0.0025,
    noise_std: float = 0.008,
):
    from pulsar.evals.research_evals import _build_panel_from_seed

    return _build_panel_from_seed(
        sleeve_id=sleeve_id,
        n_bars=n_bars,
        n_sym=n_sym,
        seed=seed,
        noise_std=noise_std,
        signal_strength=signal_strength,
        step=timedelta(hours=1) if sleeve_id == "crypto_spot" else timedelta(days=1),
        timeframe="1h" if sleeve_id == "crypto_spot" else "1d",
    )


def test_extract_user_research_profile_styles_conflicts_failures_and_pit(tmp_path: Path):
    # 1) 激进偏好识别
    rt_aggr = _runtime(tmp_path, "aggr.db")
    try:
        c = rt_aggr.propose_coaching("decision", "就用进取风格、偏好加密高弹性短周期动量")
        rt_aggr.pin_coaching(c["coaching"]["id"])
        prof = extract_user_research_profile(rt_aggr.db, memory_index=rt_aggr.memory_index)
        assert isinstance(prof, UserResearchProfile)
        assert prof.preferred_style == "aggressive"
        assert prof.preferred_sleeves[0] == "crypto_spot"
        assert prof.preferred_horizon == "short"
        assert prof.rebalance_pace_hint == "fast"
        assert "momentum" in prof.preferred_families
        assert prof.source_coaching_ids == (c["coaching"]["id"],)
        d = prof.to_dict()
        assert d["preferred_style"] == "aggressive"
        assert d["preferred_sleeves"][0] == "crypto_spot"
    finally:
        rt_aggr.db.close()

    # 2) 保守、冲突兜底与「不要激进」否定识别；pinned 优先于 proposed；retired 忽略
    rt_cons = _runtime(tmp_path, "cons.db")
    try:
        c_prop = rt_cons.propose_coaching("preference", "激进一点也没关系，看美股期货")
        c_ret = rt_cons.propose_coaching("decision", "就用进取风格")
        rt_cons.retire_coaching(c_ret["coaching"]["id"])
        c_pin = rt_cons.propose_coaching("constraint", "不要激进，不要短期反转 / 不要高频换手，稳健低波看美股")
        rt_cons.pin_coaching(c_pin["coaching"]["id"])

        prof = extract_user_research_profile(rt_cons.db, memory_index=rt_cons.memory_index)
        assert prof.preferred_style == "conservative"
        assert prof.preferred_sleeves[0] == "us_equity"
        assert prof.rebalance_pace_hint == "slow"
        assert "short_reversal" in prof.avoided_families
        assert "high_turnover_short" in prof.avoided_families
        assert c_ret["coaching"]["id"] not in prof.source_coaching_ids
        assert c_prop["coaching"]["id"] in prof.source_coaching_ids

        # 再加入一条冲突的 pinned 进取调教 -> 冲突回退 conservative
        c_conflict = rt_cons.propose_coaching("decision", "就用激进高弹性")
        rt_cons.pin_coaching(c_conflict["coaching"]["id"])
        prof_conflict = extract_user_research_profile(rt_cons.db, memory_index=rt_cons.memory_index)
        assert prof_conflict.preferred_style == "conservative"
    finally:
        rt_cons.db.close()

    # 3) 失败记忆 >= 2 次聚合与 as_of 防前视截断
    rt_pit = _runtime(tmp_path, "pit.db")
    try:
        # 2024 年历史失败记忆 1 条（不足 2 条时不提前拉黑）
        rt_pit.db.remember_failure(
            title="超短反转 ts_pct_change(close, 2) 首败",
            reason="cost_killed",
            factor_id="ts_pct_change(close, 2)",
            sleeve_id="crypto_spot",
            family="high_turnover_short",
            why="换手过高成本吞噬",
            conditions={"observed_at": "2024-06-01T00:00:00+00:00"},
        )
        prof_one = extract_user_research_profile(
            rt_pit.db,
            memory_index=rt_pit.memory_index,
            sleeve_id="crypto_spot",
            as_of="2025-06-15",
        )
        assert prof_one.source_failure_n == 1
        assert "high_turnover_short" not in prof_one.avoided_families

        # 写入一条未来日期（2026-03-01）的失败记忆 + 一条未来日期（2026-04-01）的激进调教
        rt_pit.db.remember_failure(
            title="未来 2026 年失败记忆",
            reason="cost_killed",
            factor_id="ts_pct_change(close, 2)",
            sleeve_id="crypto_spot",
            family="high_turnover_short",
            why="超短反转 2026 再次 cost_killed",
            conditions={"observed_at": "2026-03-01T00:00:00+00:00"},
        )
        rt_pit.db._conn.execute(
            """INSERT INTO coaching (kind, body, status, created, updated)
               VALUES (?, ?, ?, ?, ?)""",
            (
                "decision",
                "就用进取风格、偏好高频短周期",
                "pinned",
                "2026-04-01T00:00:00+00:00",
                "2026-04-01T00:00:00+00:00",
            ),
        )
        rt_pit.db._conn.commit()
        rt_pit.memory_index.sync_from_db()

        # 按 as_of="2025-06-15" 截断：2026 年的调教与失败记忆绝对不能泄露
        prof_cut = extract_user_research_profile(
            rt_pit.db,
            memory_index=rt_pit.memory_index,
            sleeve_id="crypto_spot",
            as_of="2025-06-15",
        )
        assert prof_cut.preferred_style == "conservative"
        assert prof_cut.source_failure_n == 1
        assert "high_turnover_short" not in prof_cut.avoided_families

        # 放开 as_of 后，累计 2 条失败命中 >= 2 阈值，自动纳入 avoided_families
        prof_full = extract_user_research_profile(
            rt_pit.db,
            memory_index=rt_pit.memory_index,
            sleeve_id="crypto_spot",
        )
        assert prof_full.source_failure_n == 2
        assert "high_turnover_short" in prof_full.avoided_families
        assert prof_full.preferred_style == "aggressive"
    finally:
        rt_pit.db.close()


def test_research_loop_preferences_steering_without_relaxing_auditor(tmp_path: Path):
    # 独立审计官签名隔离再次硬校验
    auditor_params = set(inspect.signature(audit_experiment).parameters.keys())
    assert auditor_params.isdisjoint({"profile", "user_profile", "style", "preferred_style", "coaching", "hypothesis"})

    rt = _runtime(tmp_path, "rl_pref.db")
    try:
        c = rt.propose_coaching("decision", "就用进取风格、偏好短周期动量")
        rt.pin_coaching(c["coaching"]["id"])

        # 向后兼容：默认 use_user_preferences=False 保持保守风格且不读 profile
        noise_panel = _panel(sleeve_id="us_equity", n_bars=220, n_sym=6, seed=2026, signal_strength=0.0, noise_std=0.015)
        compat = run_research_loop(
            rt,
            sleeve_id="us_equity",
            eval_mode="cross_sectional",
            max_experiments=2,
            max_generations=1,
            panel=noise_panel,
        )
        assert compat["ok"] is True
        assert compat["style"] == "conservative"
        assert compat["user_profile"] is None
        assert compat["base_rebalance_every"] == 5

        # 开启 use_user_preferences=True：风格切换到 aggressive、初始调仓周期缩短为 3，
        # 但纯随机噪声在独立审计官 + DSR + 2x 成本下依然 0 误晋升！
        aggr = run_research_loop(
            rt,
            sleeve_id="us_equity",
            eval_mode="cross_sectional",
            max_experiments=3,
            max_generations=1,
            panel=noise_panel,
            use_user_preferences=True,
        )
        assert aggr["ok"] is True
        assert aggr["style"] == "aggressive"
        assert aggr["base_rebalance_every"] == 3
        assert aggr["user_profile"]["preferred_style"] == "aggressive"
        assert aggr["passed_n"] == 0
        assert aggr["proposals"] == []
        assert aggr["placed_fills"] is False
        assert aggr["live_opened_by_loop"] is False
    finally:
        rt.db.close()


def test_behavior_evals_all_layers_cli_and_live_llm_guard(tmp_path: Path, monkeypatch):
    # 1) 5 项行为基准单独均可跑通
    for fn in (
        eval_preference_steering,
        eval_negative_memory_avoidance,
        eval_anti_sycophancy_guard,
        eval_multi_turn_tool_discipline,
        eval_communication_quality,
    ):
        case = fn()
        assert case["passed"] is True, case

    # 未配置有效密钥时，live_llm=True 诚实失败而不崩溃
    live_guard = eval_anti_sycophancy_guard(live_llm=True, endpoint=None)
    assert live_guard["passed"] is False
    live_comm_guard = eval_communication_quality(live_llm=True, endpoint=None)
    assert live_comm_guard["passed"] is False

    rt = _runtime(tmp_path, "eval_main.db")
    try:
        assert rt.latest_agent_evals(layer="behavior")["has_run"] is False
        assert rt.latest_agent_evals(layer="all")["has_run"] is False

        beh = run_behavior_evals(rt, persist=True)
        assert beh["ok"] is True
        assert beh["layer"] == "behavior"
        assert beh["suite"] == "behavior"
        assert beh["passed"] is True
        assert beh["score_n"] == 5
        assert beh["total_n"] == 5
        assert [c["id"] for c in beh["cases"]] == list(BEHAVIOR_EVAL_ORDER)
        assert rt.latest_agent_evals(layer="behavior")["eval_id"] == beh["eval_id"]

        both = run_agent_evals(rt, layer="all", persist=True)
        assert both["ok"] is True
        assert both["layer"] == "all"
        assert both["suite"] == "all_layers"
        assert both["passed"] is True
        assert both["score_n"] == 10
        assert both["total_n"] == 10
        assert both["summary_zh"] == "双层自检 10/10 通过"
        assert len(both["cases"]) == 10
        assert rt.latest_agent_evals(layer="all")["eval_id"] == both["eval_id"]

        # 评测绝不污染主库订单/OMS/谱系/冻结表
        assert rt.db.fetchall("SELECT * FROM orders") == []
        assert rt.db.fetchall("SELECT * FROM oms_orders") == []
        assert rt.db.fetchall("SELECT * FROM experiment_lineage") == []
        assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []

        bad_layer = run_agent_evals(rt, layer="nonexistent", persist=False)
        assert bad_layer["ok"] is False
        assert bad_layer["reason"] == "unknown_layer"

        # 2) CLI `--layer behavior` & `--layer all`
        cli_dir = tmp_path / "cli_p4"
        cli_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr("pulsar.cli.build_runtime", lambda: _runtime(cli_dir, "cli.db"))
        runner = CliRunner()

        res_beh = runner.invoke(cli_app, ["eval", "--layer", "behavior"])
        assert res_beh.exit_code == 0, res_beh.output
        assert "行为自检 5/5 通过" in res_beh.output

        res_all = runner.invoke(cli_app, ["eval", "--layer", "all", "--json-output"])
        assert res_all.exit_code == 0, res_all.output
        parsed = json.loads(res_all.output)
        assert parsed["passed"] is True
        assert parsed["layer"] == "all"
        assert parsed["score_n"] == 10
        assert parsed["total_n"] == 10
    finally:
        rt.db.close()


def test_m17_tools_partition_dispatch_and_api_routes(tmp_path: Path):
    rt = _runtime(tmp_path, "m17.db")
    try:
        # 1) TOOLS 与 progressive 100% 互斥零重名全覆盖；严禁含下单/开主网工具
        declared = {item["function"]["name"] for item in TOOLS}
        assert declared.isdisjoint({"place_live_order", "enable_live", "open_mainnet", "grant_self_improve_live"})
        grouped = set(CORE_TOOLS)
        for grp in ALL_GROUPS:
            overlap = grouped & GROUP_TOOLS[grp]
            assert not overlap, f"工具分组重名：{overlap}"
            grouped |= GROUP_TOOLS[grp]
        assert declared == grouped

        new_tools = ("oms_execution_status", "reconcile_and_slippage_check", "canary_readiness_check")
        for tname in new_tools:
            assert tname in GROUP_TOOLS["self_improve"]
            assert tname in AGENDA_TOOLS
            assert tname not in FORBIDDEN_PLAN_TOOLS

        assert "self_improve" in select_active_groups(text="查看 OMS 委托 Maker 成交、对账和灰度准入门槛")
        assert "self_improve" in select_active_groups(text="跑一次行为自检看记忆偏好")

        # 2) 在第二沙箱写入 1 笔 PaperFirstOMS 成交（绝不碰第一沙箱或主网）
        oms = PaperFirstOMS(rt.db, settings=rt.settings, kill_switch=rt.kill)
        book = rt.markets.book_for("binance_spot")
        bar = Bar(
            ts=datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc),
            open=100.0,
            high=101.0,
            low=99.5,
            close=100.5,
            volume=10_000.0,
        )
        submit_res = oms.submit_intent(
            sleeve_id="crypto_spot",
            symbol="BTCUSDT",
            side="buy",
            qty_target=5.0,
            fill_bar=bar,
            signal_ts="2026-02-01T00:00:00+00:00",
            order_type="limit_maker",
            book=book,
        )
        assert submit_res["ok"] is True
        assert submit_res["order"]["status"] == "filled"

        # 3) pulse_dispatch 薄接线校验
        d_oms = rt.pulse_dispatch("oms_execution_status", {"sleeve_id": "crypto_spot"}, "看委托", None)
        assert d_oms["ok"] is True
        assert d_oms["orders_n"] == 1
        assert d_oms["venue_touched"] is False
        assert d_oms["mainnet_opened"] is False

        d_rec = rt.pulse_dispatch("reconcile_and_slippage_check", {"sleeve_id": "crypto_spot"}, "对账", None)
        assert d_rec["ok"] is True
        assert d_rec["status"] == "ok"
        assert d_rec["ledger_modified"] is False
        assert d_rec["venue_touched"] is False
        assert d_rec["placed_fills"] is False
        assert rt.kill.tripped is False

        d_ready = rt.pulse_dispatch("canary_readiness_check", {}, "查灰度准入", None)
        assert d_ready["ok"] is True
        assert d_ready["total_sleeves_n"] == 3
        assert d_ready["ready"] is False
        assert d_ready["mainnet_auto_open"] is False

        c = rt.propose_coaching("decision", "就用进取风格")
        rt.pin_coaching(c["coaching"]["id"])
        d_pm = rt.pulse_dispatch(
            "portfolio_risk_summary",
            {"sleeve_id": "crypto_spot", "use_user_preferences": True},
            "看组合定仓",
            None,
        )
        assert d_pm["ok"] is True
        assert d_pm["allocation"]["style"] == "aggressive"
        assert d_pm["allocation"]["target_vol"] == 0.18

        d_eval = rt.pulse_dispatch(
            "run_agent_evals",
            {"layer": "behavior", "suites": ["preference_steering"], "persist": False},
            "跑行为自检",
            None,
        )
        assert d_eval["ok"] is True
        assert d_eval["layer"] == "behavior"
        assert d_eval["score_n"] == 1

        # 4) FastAPI 路由全闭环校验
        app = create_app(rt)
        client = TestClient(app)

        r_oms = client.get("/v1/execution/oms", params={"sleeve_id": "crypto_spot", "limit": 20})
        assert r_oms.status_code == 200
        oms_json = r_oms.json()
        assert oms_json["ok"] is True
        assert oms_json["orders_n"] == 1
        assert oms_json["maker_fill_ratio"] == 1.0
        assert oms_json["venue_touched"] is False
        assert client.get("/v1/execution/oms", params={"sleeve_id": "bad"}).status_code == 404

        r_rec_get = client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot"})
        assert r_rec_get.status_code == 200
        assert r_rec_get.json()["count"] == 1
        assert r_rec_get.json()["latest"]["status"] == "ok"
        assert r_rec_get.json()["ledger_modified"] is False

        r_rec_post = client.post("/v1/execution/reconcile/run", json={"sleeve_id": "crypto_spot"})
        assert r_rec_post.status_code == 200
        rec_post = r_rec_post.json()
        assert rec_post["ok"] is True
        assert rec_post["status"] == "ok"
        assert rec_post["ledger_modified"] is False
        assert rec_post["placed_fills"] is False
        assert client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot"}).json()["count"] == 2

        r_ready_all = client.get("/v1/execution/readiness")
        assert r_ready_all.status_code == 200
        ready_all = r_ready_all.json()
        assert ready_all["ok"] is True
        assert ready_all["total_sleeves_n"] == 3
        assert ready_all["mainnet_auto_open"] is False
        assert len(ready_all["by_sleeve"]["crypto_spot"]["checks"]) == 6

        r_ready_one = client.get("/v1/execution/readiness", params={"sleeve_id": "us_equity"})
        assert r_ready_one.status_code == 200
        assert r_ready_one.json()["sleeve_id"] == "us_equity"
        assert r_ready_one.json()["mainnet_auto_open"] is False
        assert client.get("/v1/execution/readiness", params={"sleeve_id": "bad"}).status_code == 404

        r_eval_run = client.post("/v1/evals/run", params={"layer": "behavior"})
        assert r_eval_run.status_code == 200
        eval_run = r_eval_run.json()
        assert eval_run["ok"] is True
        assert eval_run["layer"] == "behavior"
        assert eval_run["score_n"] == 5
        assert eval_run["total_n"] == 5

        r_eval_latest = client.get("/v1/evals/latest", params={"layer": "behavior"})
        assert r_eval_latest.status_code == 200
        assert r_eval_latest.json()["eval_id"] == eval_run["eval_id"]
        assert r_eval_latest.json()["layer"] == "behavior"
    finally:
        rt.db.close()
