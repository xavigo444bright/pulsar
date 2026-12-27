"""横截面全池面板升级（流动性排序、无前视、单次读盘、防缓存碰撞）与 MCP 载荷精简单元测试。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from pulsar.agents.pulse import TOOLS as PULSE_TOOLS
from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.mcp_server import TOOLS as MCP_TOOLS
from pulsar.mcp_server import _trim_mcp_research_result, mcp_call, mcp_json_tools
from pulsar.ml.rolling_sandbox import run_rolling_ml_sandbox
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import compile_alpha_dsl
from pulsar.runtime import build_runtime
from pulsar.services.dsl_explore import (
    _make_cs_cache_key,
    _select_top_liquid_symbols,
    explore_cross_sectional_dsl,
    load_sleeve_panel,
    normalize_max_symbols,
)


def _make_runtime(tmp_path: Path, name: str = "full_pool.db"):
    settings = Settings(
        pulsar_db_path=tmp_path / name,
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _trading_days(n_bars: int, start: date = date(2023, 1, 2)) -> list[datetime]:
    days: list[datetime] = []
    cur = start
    while len(days) < n_bars:
        if cur.weekday() < 5:
            days.append(datetime(cur.year, cur.month, cur.day, tzinfo=timezone.utc))
        cur += timedelta(days=1)
    return days


def _seed_synthetic_full_pool(
    data_dir: Path,
    *,
    n_bars: int = 210,
    spike_after_idx: int | None = None,
) -> dict[str, Any]:
    """构造 110 只跨越 A–Z 的合成本地美股日线研究档。

    - A01–A80：低流动性（基础成交量 1e4）
    - M01–M10：中等流动性（基础成交量 2e5）
    - Z01–Z20：高流动性龙头（基础成交量 5e6，且刻意放在字母表末尾 Z）
    当 spike_after_idx 非空时，让 A01–A10 在 idx > spike_after_idx 后成交量暴增 10000 倍，
    用于检验截至 as_of 的流动性排序严格无前视。
    """
    rng = np.random.default_rng(20261226)
    store = TapeStore(data_dir, "ibkr_equity")
    days = _trading_days(n_bars)

    low_syms = [f"A{i:02d}" for i in range(1, 81)]
    mid_syms = [f"M{i:02d}" for i in range(1, 11)]
    high_syms = [f"Z{i:02d}" for i in range(1, 21)]
    all_syms = low_syms + mid_syms + high_syms

    for idx, sym in enumerate(all_syms):
        if sym.startswith("Z"):
            base_px = 120.0 + (idx % 20) * 2.0
            base_vol = 5_000_000.0 + (20 - int(sym[1:])) * 100_000.0
            drift = 0.0008
        elif sym.startswith("M"):
            base_px = 80.0 + (idx % 10) * 1.5
            base_vol = 200_000.0
            drift = 0.0003
        else:
            base_px = 40.0 + (idx % 15) * 0.8
            base_vol = 10_000.0
            drift = 0.0001

        rets = drift + rng.normal(0.0, 0.012, size=n_bars)
        closes = base_px * np.cumprod(1.0 + rets)
        bars: list[Bar] = []
        is_future_spiker = sym in low_syms[:10]
        for t, dt in enumerate(days):
            px = float(max(2.0, closes[t]))
            vol = base_vol
            if spike_after_idx is not None and is_future_spiker and t > spike_after_idx:
                # 截止日之后的极端放量：严禁泄露到 as_of 之前的流动性排序中
                vol = 200_000_000.0
            bars.append(
                Bar(
                    ts=dt,
                    open=px * 0.999,
                    high=px * 1.006,
                    low=px * 0.994,
                    close=px,
                    volume=vol,
                    vwap=px * 1.0001,
                    turnover=px * vol,
                )
            )
        store.save(sym, "1d", bars, "ibkr")

    return {
        "days": days,
        "low_syms": low_syms,
        "mid_syms": mid_syms,
        "high_syms": high_syms,
        "all_syms": all_syms,
    }


def test_full_pool_loading_single_pass_io_and_pit_liquidity_ranking(tmp_path: Path, monkeypatch):
    rt = _make_runtime(tmp_path, "pool_io.db")
    try:
        cutoff_idx = 130
        seeded = _seed_synthetic_full_pool(
            rt.settings.pulsar_data_dir,
            n_bars=210,
            spike_after_idx=cutoff_idx,
        )
        cutoff_as_of = seeded["days"][cutoff_idx].date().isoformat()

        # 统计 TapeStore.load 读盘次数：110 只标的应当严格只读 110 次，绝不重复读盘两次
        load_calls = 0
        orig_load = TapeStore.load

        def _counting_load(self: TapeStore, symbol: str, timeframe: str):
            nonlocal load_calls
            load_calls += 1
            return orig_load(self, symbol, timeframe)

        monkeypatch.setattr(TapeStore, "load", _counting_load)

        # 1) 默认 max_symbols=None 加载全部 110 只（消除硬截前 80 只短板）
        full_panel, tape_name = load_sleeve_panel(rt, "us_equity", max_symbols=None)
        assert full_panel is not None
        assert tape_name
        assert len(full_panel.symbols) == 110
        assert set(full_panel.symbols) == set(seeded["all_syms"])
        assert load_calls == 110

        # 2) 显式 max_symbols=20 + as_of：按截至 as_of 的近 60 根中位成交额选出 Z01–Z20
        # 绝不按字母选 A01–A20，且 cutoff 之后 A01–A10 的放量暴增严禁泄露
        liq_panel_pit, _ = load_sleeve_panel(
            rt,
            "us_equity",
            as_of=cutoff_as_of,
            max_symbols=20,
        )
        assert liq_panel_pit is not None
        assert len(liq_panel_pit.symbols) == 20
        assert set(liq_panel_pit.symbols) == set(seeded["high_syms"])
        assert not any(sym.startswith("A") for sym in liq_panel_pit.symbols)

        # 3) 不设 as_of（看到末端 60 根放量期）时，A01–A10 因真实放量才进入前 20
        liq_panel_end, _ = load_sleeve_panel(rt, "us_equity", max_symbols=20)
        assert liq_panel_end is not None
        assert len(liq_panel_end.symbols) == 20
        assert set(seeded["low_syms"][:10]).issubset(set(liq_panel_end.symbols))

        # 4) 缺成交量回退 0 + 同值按标的代码升序打破平局
        tie_days = _trading_days(10)
        tie_bars: dict[str, list[Bar]] = {}
        for sym in ("Z_TIE", "B_TIE", "A_TIE", "M_ZERO"):
            tie_bars[sym] = [
                Bar(
                    ts=dt,
                    open=10.0,
                    high=10.5,
                    low=9.5,
                    close=10.0,
                    volume=0.0 if sym == "M_ZERO" else 100.0,
                )
                for dt in tie_days
            ]
        tie_panel, _ = load_sleeve_panel(
            rt,
            "us_equity",
            bars_by_symbol=tie_bars,
            max_symbols=2,
        )
        assert tie_panel is not None
        assert tie_panel.symbols == ("A_TIE", "B_TIE")
    finally:
        rt.db.close()


def test_cross_sectional_and_ml_cache_keys_do_not_collide_across_pool_sizes(tmp_path: Path):
    rt = _make_runtime(tmp_path, "cache_key.db")
    try:
        seeded = _seed_synthetic_full_pool(rt.settings.pulsar_data_dir, n_bars=180)
        expr = "cs_rank(ts_pct_change(close, 5))"
        compiled = compile_alpha_dsl(expr)

        panel_80, _ = load_sleeve_panel(rt, "us_equity", max_symbols=80)
        panel_full, _ = load_sleeve_panel(rt, "us_equity", max_symbols=None)
        panel_20_alpha, _ = load_sleeve_panel(rt, "us_equity", symbols=seeded["low_syms"][:20])
        panel_20_liq, _ = load_sleeve_panel(rt, "us_equity", symbols=seeded["high_syms"])
        assert panel_80 is not None and panel_full is not None
        assert panel_20_alpha is not None and panel_20_liq is not None

        key_80 = _make_cs_cache_key(
            ast_hash=compiled.ast_hash,
            sleeve_id="us_equity",
            as_of=None,
            panel=panel_80,
            rebalance_every=5,
            top_q=0.20,
            hold_q=0.35,
            weight_mode="equal",
            dsr_min=0.95,
        )
        key_full = _make_cs_cache_key(
            ast_hash=compiled.ast_hash,
            sleeve_id="us_equity",
            as_of=None,
            panel=panel_full,
            rebalance_every=5,
            top_q=0.20,
            hold_q=0.35,
            weight_mode="equal",
            dsr_min=0.95,
        )
        key_20_alpha = _make_cs_cache_key(
            ast_hash=compiled.ast_hash,
            sleeve_id="us_equity",
            as_of=None,
            panel=panel_20_alpha,
            rebalance_every=5,
            top_q=0.20,
            hold_q=0.35,
            weight_mode="equal",
            dsr_min=0.95,
        )
        key_20_liq = _make_cs_cache_key(
            ast_hash=compiled.ast_hash,
            sleeve_id="us_equity",
            as_of=None,
            panel=panel_20_liq,
            rebalance_every=5,
            top_q=0.20,
            hold_q=0.35,
            weight_mode="equal",
            dsr_min=0.95,
        )
        assert len({key_80, key_full, key_20_alpha, key_20_liq}) == 4

        # 横截面 DSL：先跑 PANEL(80) 再跑全池 PANEL(110)，绝不误命中缓存
        res_80 = explore_cross_sectional_dsl(
            rt,
            sleeve_id="us_equity",
            expr=expr,
            max_symbols=80,
        )
        assert res_80["ok"] is True
        assert res_80["cache_hit"] is False
        assert res_80["symbols_n"] == 80

        res_full = explore_cross_sectional_dsl(
            rt,
            sleeve_id="us_equity",
            expr=expr,
            max_symbols=None,
        )
        assert res_full["ok"] is True
        assert res_full["cache_hit"] is False
        assert res_full["symbols_n"] == 110
        assert res_full["experiment_id"] != res_80["experiment_id"]

        res_full_again = explore_cross_sectional_dsl(
            rt,
            sleeve_id="us_equity",
            expr=expr,
            max_symbols=None,
        )
        assert res_full_again["ok"] is True
        assert res_full_again["cache_hit"] is True
        assert res_full_again["experiment_id"] == res_full["experiment_id"]

        # 滚动 ML 横截面：不同 max_symbols 缓存键也不碰撞
        ml_20 = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feature_exprs=["cs_rank(ts_pct_change(close, 5))"],
            model_type="ridge",
            eval_mode="cross_sectional",
            min_train_bars=80,
            test_bars=30,
            label_horizon=5,
            purge_bars=5,
            embargo_bars=1,
            max_symbols=20,
        )
        assert ml_20["ok"] is True
        assert ml_20["cache_hit"] is False
        assert ml_20["symbols_n"] == 20

        ml_40 = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feature_exprs=["cs_rank(ts_pct_change(close, 5))"],
            model_type="ridge",
            eval_mode="cross_sectional",
            min_train_bars=80,
            test_bars=30,
            label_horizon=5,
            purge_bars=5,
            embargo_bars=1,
            max_symbols=40,
        )
        assert ml_40["ok"] is True
        assert ml_40["cache_hit"] is False
        assert ml_40["symbols_n"] == 40
        assert ml_40["experiment_id"] != ml_20["experiment_id"]
    finally:
        rt.db.close()


def test_mcp_trims_oos_score_matrix_preserves_metrics_and_forwards_max_symbols(tmp_path: Path):
    # 工具总数严格不变：Pulse 104 / MCP 33
    assert len(PULSE_TOOLS) == 104
    assert len(MCP_TOOLS) == 33

    schema_map = {t["name"]: t["inputSchema"]["properties"] for t in mcp_json_tools()}
    assert schema_map["explore_cross_sectional"]["max_symbols"]["type"] == "integer"
    assert schema_map["train_rolling_model"]["max_symbols"]["type"] == "integer"

    # 纯函数校验 _trim_mcp_research_result
    fake_payload = {
        "ok": True,
        "oos_score": [[0.1, 0.2, 0.3] for _ in range(100)],
        "metrics": {
            "sharpe": 1.25,
            "oos_score": [[0.1, 0.2, 0.3] for _ in range(100)],
            "equity_curve": [1.0, 1.02, 1.05],
            "returns_tail": [0.0, 0.02, 0.03],
            "regime_breakdown": {"bull": {"sharpe": 1.4}},
        },
        "validation": {"dsr": 0.96},
        "feature_importances": {"f1": 1.0},
        "verdict": {"passed": True},
        "honesty": {"ok": True},
        "vwap_source": "native_vwap",
        "vwap_native_ratio": 1.0,
    }
    trimmed = _trim_mcp_research_result(fake_payload)
    assert "oos_score" not in trimmed
    assert "oos_score" not in trimmed["metrics"]
    assert trimmed["oos_score_shape"] == [100, 3]
    assert trimmed["metrics"]["sharpe"] == 1.25
    assert trimmed["metrics"]["equity_curve"] == [1.0, 1.02, 1.05]
    assert trimmed["metrics"]["returns_tail"] == [0.0, 0.02, 0.03]
    assert trimmed["metrics"]["regime_breakdown"] == {"bull": {"sharpe": 1.4}}
    assert trimmed["validation"] == {"dsr": 0.96}
    assert trimmed["feature_importances"] == {"f1": 1.0}
    assert trimmed["verdict"] == {"passed": True}
    assert trimmed["honesty"] == {"ok": True}
    assert trimmed["vwap_source"] == "native_vwap"
    assert trimmed["vwap_native_ratio"] == 1.0
    # 原对象未被就地篡改
    assert "oos_score" in fake_payload
    assert "oos_score" in fake_payload["metrics"]

    rt = _make_runtime(tmp_path, "mcp_trim.db")
    try:
        _seed_synthetic_full_pool(rt.settings.pulsar_data_dir, n_bars=180)

        # 1) MCP explore_cross_sectional：默认全池 110 只 vs max_symbols=20
        cs_full = mcp_call(
            rt,
            "explore_cross_sectional",
            {
                "sleeve_id": "us_equity",
                "expr": "cs_rank(ts_pct_change(close, 5))",
                "hypothesis": "全池横截面 MCP 验证",
            },
        )
        assert cs_full["ok"] is True
        assert cs_full["symbols_n"] == 110
        assert "oos_score" not in cs_full
        assert "oos_score" not in (cs_full.get("metrics") or {})
        assert "validation" in cs_full and "honesty" in cs_full
        assert "vwap_source" in cs_full and "vwap_native_ratio" in cs_full
        assert "returns_tail" in (cs_full.get("metrics") or {})
        assert "equity_curve" in (cs_full.get("metrics") or {})

        cs_cap = mcp_call(
            rt,
            "explore_cross_sectional",
            {
                "sleeve_id": "us_equity",
                "expr": "cs_rank(ts_pct_change(close, 5))",
                "max_symbols": 20,
            },
        )
        assert cs_cap["ok"] is True
        assert cs_cap["symbols_n"] == 20
        assert "oos_score" not in cs_cap

        # 2) MCP train_rolling_model（横截面）：剔除巨型 oos_score，保留 oos_score_shape 与全部核心指标
        ml_res = mcp_call(
            rt,
            "train_rolling_model",
            {
                "sleeve_id": "us_equity",
                "feature_exprs": ["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_zscore(volume, 20))"],
                "model_type": "ridge",
                "eval_mode": "cross_sectional",
                "max_symbols": 25,
                "min_train_bars": 80,
                "test_bars": 30,
                "label_horizon": 5,
                "purge_bars": 5,
                "embargo_bars": 1,
            },
        )
        assert ml_res["ok"] is True
        assert ml_res["symbols_n"] == 25
        assert "oos_score" not in ml_res
        assert "oos_score" not in (ml_res.get("metrics") or {})
        assert ml_res["oos_score_shape"] == [180, 25]
        for key in (
            "metrics",
            "validation",
            "feature_importances",
            "verdict",
            "honesty",
            "vwap_source",
            "vwap_native_ratio",
        ):
            assert key in ml_res
        assert "returns_tail" in ml_res["metrics"]
        assert "equity_curve" in ml_res["metrics"]
        assert "regime_breakdown" in ml_res["metrics"]

        # 验证 JSON 体积大幅精简（对比未精简的直接调用）
        trimmed_bytes = len(json.dumps(ml_res, ensure_ascii=False).encode("utf-8"))
        # 同一参数再次通过 MCP 走缓存命中，同样不含 oos_score 且体积紧凑
        ml_cached = mcp_call(
            rt,
            "train_rolling_model",
            {
                "sleeve_id": "us_equity",
                "feature_exprs": ["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_zscore(volume, 20))"],
                "model_type": "ridge",
                "eval_mode": "cross_sectional",
                "max_symbols": 25,
                "min_train_bars": 80,
                "test_bars": 30,
                "label_horizon": 5,
                "purge_bars": 5,
                "embargo_bars": 1,
            },
        )
        assert ml_cached["cache_hit"] is True
        assert "oos_score" not in ml_cached
        assert "oos_score" not in (ml_cached.get("metrics") or {})
        assert ml_cached["oos_score_shape"] == [180, 25]
        # 未精简的直接调用含 180*25 浮点矩阵（> 40KB），MCP 精简后应远小于此
        raw_direct = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feature_exprs=["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_zscore(volume, 20))"],
            model_type="ridge",
            eval_mode="cross_sectional",
            max_symbols=25,
            min_train_bars=80,
            test_bars=30,
            label_horizon=5,
            purge_bars=5,
            embargo_bars=1,
        )
        raw_bytes = len(json.dumps(raw_direct, ensure_ascii=False).encode("utf-8"))
        assert trimmed_bytes < raw_bytes * 0.5

        # 3) pulse_dispatch 透传 max_symbols
        disp_cs = rt.pulse_dispatch(
            "explore_cross_sectional",
            {
                "sleeve_id": "us_equity",
                "expr": "cs_rank(ts_pct_change(close, 5))",
                "max_symbols": 18,
            },
            "横截面流动性截断验证",
            None,
        )
        assert disp_cs["ok"] is True
        assert disp_cs["symbols_n"] == 18

        disp_ml = rt.pulse_dispatch(
            "train_rolling_model",
            {
                "sleeve_id": "us_equity",
                "feature_exprs": ["cs_rank(ts_pct_change(close, 5))"],
                "model_type": "ridge",
                "eval_mode": "cross_sectional",
                "max_symbols": 18,
                "min_train_bars": 80,
                "test_bars": 30,
                "label_horizon": 5,
                "purge_bars": 5,
                "embargo_bars": 1,
            },
            "滚动 ML 流动性截断验证",
            None,
        )
        assert disp_ml["ok"] is True
        assert disp_ml["symbols_n"] == 18
    finally:
        rt.db.close()


def test_normalize_max_symbols_boundary_values_and_unsorted_bars(tmp_path: Path):
    invalid_inputs: list[Any] = [None, 0, -5, "", "abc", True, False]
    for raw in invalid_inputs:
        assert normalize_max_symbols(raw) is None
    assert normalize_max_symbols(1) == 2
    assert normalize_max_symbols("1") == 2
    assert normalize_max_symbols("20") == 20
    assert normalize_max_symbols(50) == 50

    # 局部乱序 K 线（首尾有序但中间乱序）：仍能正确按时间顺序取最后 60 根算中位成交额
    days = _trading_days(80)
    low_bars = [
        Bar(ts=dt, open=10.0, high=10.5, low=9.5, close=10.0, volume=100.0)
        for dt in days
    ]
    # 前 20 根极高成交量、后 60 根极低成交量，然后把中间乱序打乱（首尾仍保持升序）
    deceptive_bars = [
        Bar(
            ts=dt,
            open=10.0,
            high=10.5,
            low=9.5,
            close=10.0,
            volume=1_000_000.0 if i < 20 else 10.0,
        )
        for i, dt in enumerate(days)
    ]
    middle = deceptive_bars[1:-1]
    middle.reverse()
    unsorted_deceptive = [deceptive_bars[0], *middle, deceptive_bars[-1]]

    high_bars = [
        Bar(ts=dt, open=10.0, high=10.5, low=9.5, close=10.0, volume=500.0)
        for dt in days
    ]
    bar_map = {"A_DECEPTIVE": unsorted_deceptive, "B_LOW": low_bars, "C_HIGH": high_bars}
    picked = _select_top_liquid_symbols(bar_map, max_symbols=2)
    assert set(picked.keys()) == {"B_LOW", "C_HIGH"}

    # _select_top_liquid_symbols 对全部非法/布尔/非正值均安全回退全池不截断
    for raw in invalid_inputs:
        kept = _select_top_liquid_symbols(bar_map, max_symbols=raw)
        assert set(kept.keys()) == set(bar_map.keys())

    # 端到端验证 load_sleeve_panel / pulse_dispatch / mcp_call 对 0, -5, "", "abc", True, False 均回退全池不崩溃
    rt = _make_runtime(tmp_path, "max_sym_edge.db")
    try:
        # 构造 6 只美股日线（足够快且能明显区分全池 6 只 vs 截断 2 只）
        rng = np.random.default_rng(99)
        store = TapeStore(rt.settings.pulsar_data_dir, "ibkr_equity")
        pool_days = _trading_days(150)
        syms = ["A01", "A02", "A03", "Z01", "Z02", "Z03"]
        for idx, sym in enumerate(syms):
            closes = (50.0 + idx * 10.0) * np.cumprod(1.0 + rng.normal(0.0004, 0.01, size=len(pool_days)))
            vol = 5_000_000.0 if sym.startswith("Z") else 10_000.0
            bars = [
                Bar(
                    ts=dt,
                    open=float(px) * 0.999,
                    high=float(px) * 1.005,
                    low=float(px) * 0.995,
                    close=float(px),
                    volume=vol,
                )
                for dt, px in zip(pool_days, closes, strict=True)
            ]
            store.save(sym, "1d", bars, "ibkr")

        for bad_val in (0, -5, "", "abc", True, False):
            panel, _ = load_sleeve_panel(rt, "us_equity", max_symbols=bad_val)
            assert panel is not None
            assert len(panel.symbols) == 6

            disp_cs = rt.pulse_dispatch(
                "explore_cross_sectional",
                {
                    "sleeve_id": "us_equity",
                    "expr": "cs_rank(ts_pct_change(close, 5))",
                    "max_symbols": bad_val,
                },
                "边界值全池回退校验",
                None,
            )
            assert disp_cs["ok"] is True
            assert disp_cs["symbols_n"] == 6

            disp_ml = rt.pulse_dispatch(
                "train_rolling_model",
                {
                    "sleeve_id": "us_equity",
                    "feature_exprs": ["cs_rank(ts_pct_change(close, 5))"],
                    "model_type": "ridge",
                    "eval_mode": "cross_sectional",
                    "max_symbols": bad_val,
                    "min_train_bars": 70,
                    "test_bars": 25,
                    "label_horizon": 5,
                    "purge_bars": 5,
                    "embargo_bars": 1,
                },
                "ML 边界值全池回退校验",
                None,
            )
            assert disp_ml["ok"] is True
            assert disp_ml["symbols_n"] == 6

            mcp_cs = mcp_call(
                rt,
                "explore_cross_sectional",
                {
                    "sleeve_id": "us_equity",
                    "expr": "cs_rank(ts_pct_change(close, 5))",
                    "max_symbols": bad_val,
                },
            )
            assert mcp_cs["ok"] is True
            assert mcp_cs["symbols_n"] == 6
            assert "oos_score" not in mcp_cs

            mcp_ml = mcp_call(
                rt,
                "train_rolling_model",
                {
                    "sleeve_id": "us_equity",
                    "feature_exprs": ["cs_rank(ts_pct_change(close, 5))"],
                    "model_type": "ridge",
                    "eval_mode": "cross_sectional",
                    "max_symbols": bad_val,
                    "min_train_bars": 70,
                    "test_bars": 25,
                    "label_horizon": 5,
                    "purge_bars": 5,
                    "embargo_bars": 1,
                },
            )
            assert mcp_ml["ok"] is True
            assert mcp_ml["symbols_n"] == 6
            assert "oos_score" not in mcp_ml
    finally:
        rt.db.close()
