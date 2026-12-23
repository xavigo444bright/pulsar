"""Phase 3 Batch 3A 回归测试：M10 严格时间滚动隔离 ML/DL 沙箱。"""

from __future__ import annotations

import json
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from pulsar.backtest.cross_sectional import build_panel
from pulsar.backtest.gates import evaluate_factor
from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.ml import (
    CausalScaler,
    available_ml_backends,
    build_rolling_folds,
    run_rolling_ml_sandbox,
)
from pulsar.ml.models import NumpyGBDT, RollingGBDT, RollingRidge
from pulsar.ml.torch_models import (
    MAX_DL_PARAMS,
    MIN_DL_FEATURES,
    MIN_DL_SAMPLES,
    TorchModelError,
    build_causal_sequences,
    check_dl_preconditions,
)
from pulsar.ports.market import Bar
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.user_horses import specs_from_rows
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, name: str = "ml.db"):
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
    for i, px in enumerate(closes):
        if not np.isfinite(px):
            continue
        v = float(px)
        out.append(
            Bar(
                ts=t0 + step * i,
                open=v,
                high=v * 1.004,
                low=v * 0.996,
                close=v,
                volume=float(vols[i]),
            )
        )
    return out


def _build_planted_panel(n_bars: int = 360, n_sym: int = 12, *, seed: int = 77):
    rng = np.random.default_rng(seed)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    mkt_wave = 0.003 * np.sin(np.arange(n_bars, dtype=float) / 25.0)
    bars_map: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        alpha_drift = 0.0035 if j < 3 else (-0.0015 if j >= 9 else 0.0002)
        r = mkt_wave + alpha_drift + rng.normal(0.0, 0.004, size=n_bars)
        c = 100.0 * np.cumprod(1.0 + r)
        bars_map[f"EQ{j:02d}"] = _make_bars(c, start=start)
    return build_panel(bars_map, sleeve_id="us_equity", timeframe="1d"), bars_map


def _build_planted_single_bars(n_bars: int = 360, *, seed: int = 41) -> list[Bar]:
    rng = np.random.default_rng(seed)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    t = np.arange(n_bars, dtype=float)
    r = 0.008 * np.sin(t / 12.0) + rng.normal(0.0, 0.002, size=n_bars)
    c = 100.0 * np.cumprod(1.0 + r)
    return _make_bars(c, start=start)


def test_anti_lookahead_future_tampering_and_causal_scaler_invariance(tmp_path: Path):
    # 1) CausalScaler 单元测试：绝不触碰测试折任何统计量，极值/全 NaN/常量列安全兜底
    x_train = np.array(
        [
            [1.0, 5.0, np.nan],
            [2.0, 5.0, np.nan],
            [3.0, 5.0, np.nan],
            [4.0, 5.0, np.nan],
            [5.0, 5.0, np.nan],
        ],
        dtype=float,
    )
    scaler = CausalScaler().fit(x_train)
    snap_means = scaler.means_.copy()
    snap_stds = scaler.stds_.copy()

    x_test_a = np.array([[2.5, 5.0, 10.0], [3.5, 5.0, -5.0]], dtype=float)
    x_test_b = np.array([[2.5, 5.0, 10.0], [1e9, 1e9, 1e9], [-1e9, np.nan, np.inf]], dtype=float)
    out_a = scaler.transform(x_test_a)
    out_b = scaler.transform(x_test_b)
    np.testing.assert_allclose(out_a[0], out_b[0], atol=1e-12)
    np.testing.assert_allclose(scaler.means_, snap_means)
    np.testing.assert_allclose(scaler.stds_, snap_stds)
    assert np.all(np.isfinite(out_b))
    assert np.all(np.abs(out_b) <= 8.0 + 1e-12)
    # 全 NaN 训练列测试时安全归 0
    np.testing.assert_allclose(out_b[:, 2], 0.0)

    # 2) 横截面 360 期数据防前视铁律（T_0=250 落在折中段，篡改 t > T_0 暴涨 100 倍）
    panel_orig, bars_map_orig = _build_planted_panel(n_bars=360, n_sym=12)
    t0 = 250
    cutoff_iso = panel_orig.timestamps[t0].isoformat()

    tampered_bars_map: dict[str, list[Bar]] = {}
    for sym, blist in bars_map_orig.items():
        mut: list[Bar] = []
        for idx, b in enumerate(blist):
            if idx > t0:
                mut.append(
                    Bar(
                        ts=b.ts,
                        open=b.open * 100.0,
                        high=b.high * 100.0,
                        low=b.low * 100.0,
                        close=b.close * 100.0,
                        volume=b.volume * 100.0,
                    )
                )
            else:
                mut.append(b)
        tampered_bars_map[sym] = mut
    panel_tampered = build_panel(tampered_bars_map, sleeve_id="us_equity", timeframe="1d")

    cs_feats = [
        "cs_rank(ts_pct_change(close, 10))",
        "cs_rank(ts_pct_change(close, 20))",
        "cs_zscore(ts_std(returns, 20))",
    ]
    for mtype in ("ridge", "gbdt"):
        rt_cut = _runtime(tmp_path, f"cut_{mtype}.db")
        rt_full = _runtime(tmp_path, f"full_{mtype}.db")
        res_cut = run_rolling_ml_sandbox(
            rt_cut,
            "us_equity",
            cs_feats,
            model_type=mtype,
            as_of=cutoff_iso,
            panel=panel_orig,
            min_train_bars=120,
            test_bars=30,
            label_horizon=5,
            purge_bars=5,
            embargo_bars=1,
        )
        res_full_tampered = run_rolling_ml_sandbox(
            rt_full,
            "us_equity",
            cs_feats,
            model_type=mtype,
            as_of=None,
            panel=panel_tampered,
            min_train_bars=120,
            test_bars=30,
            label_horizon=5,
            purge_bars=5,
            embargo_bars=1,
        )
        assert res_cut["ok"] is True and res_full_tampered["ok"] is True
        sc_cut = np.asarray(res_cut["oos_score"], dtype=float)
        sc_full = np.asarray(res_full_tampered["oos_score"], dtype=float)[: t0 + 1]
        assert sc_cut.shape == sc_full.shape == (t0 + 1, 12)
        np.testing.assert_array_equal(np.isnan(sc_cut), np.isnan(sc_full))
        valid = np.isfinite(sc_cut)
        assert np.any(valid)
        assert float(np.max(np.abs(sc_cut[valid] - sc_full[valid]))) <= 1e-12
        # 收益曲线在 <= T_0 上同样逐期严格一致
        ret_cut = np.asarray(res_cut["returns"], dtype=float)
        ret_full = np.asarray(res_full_tampered["returns"], dtype=float)[: t0 + 1]
        assert float(np.max(np.abs(ret_cut - ret_full))) <= 1e-12

    # 3) 单标的 360 期数据防前视铁律 + rolling_mode="rolling" 验证
    s_bars_orig = _build_planted_single_bars(360)
    s_bars_tampered = [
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
        for idx, b in enumerate(s_bars_orig)
    ]
    s_feats = ["ts_pct_change(close, 3)", "ts_pct_change(close, 5)", "ts_ema(returns, 4)"]
    for mtype in ("ridge", "gbdt"):
        rt_sc = _runtime(tmp_path, f"scut_{mtype}.db")
        rt_sf = _runtime(tmp_path, f"sfull_{mtype}.db")
        s_cut = run_rolling_ml_sandbox(
            rt_sc,
            "us_future",
            s_feats,
            model_type=mtype,
            eval_mode="single",
            symbol="MES",
            as_of=s_bars_orig[t0].ts.isoformat(),
            bars=s_bars_orig,
            rolling_mode="rolling",
            max_train_bars=120,
            min_train_bars=120,
            test_bars=30,
            zscore_window=20,
        )
        s_full = run_rolling_ml_sandbox(
            rt_sf,
            "us_future",
            s_feats,
            model_type=mtype,
            eval_mode="single",
            symbol="MES",
            as_of=None,
            bars=s_bars_tampered,
            rolling_mode="rolling",
            max_train_bars=120,
            min_train_bars=120,
            test_bars=30,
            zscore_window=20,
        )
        assert s_cut["ok"] is True and s_full["ok"] is True
        arr_cut = np.asarray(s_cut["oos_score"], dtype=float)
        arr_full = np.asarray(s_full["oos_score"], dtype=float)[: t0 + 1]
        np.testing.assert_array_equal(np.isnan(arr_cut), np.isnan(arr_full))
        fin = np.isfinite(arr_cut)
        assert np.any(fin)
        assert float(np.max(np.abs(arr_cut[fin] - arr_full[fin]))) <= 1e-12

    # 4) 因果序列窗口构造器同样只看 <= t
    x_3d = np.arange(40 * 2 * 4, dtype=float).reshape(40, 2, 4)
    x_3d_mut = x_3d.copy()
    x_3d_mut[21:] *= 999.0
    seq_a = build_causal_sequences(x_3d, np.array([[20, 0], [20, 1]]), seq_len=16)
    seq_b = build_causal_sequences(x_3d_mut, np.array([[20, 0], [20, 1]]), seq_len=16)
    np.testing.assert_allclose(seq_a, seq_b, atol=1e-12)


def test_purge_embargo_and_dsl_feature_compilation_gates(tmp_path: Path):
    rt = _runtime(tmp_path, "gates.db")
    panel, _ = _build_planted_panel(n_bars=260, n_sym=6)

    # 1) build_rolling_folds 严格验证隔离下限与折间距公式
    folds = build_rolling_folds(
        300,
        min_train_bars=100,
        test_bars=40,
        purge_bars=5,
        embargo_bars=2,
        mode="expanding",
    )
    assert len(folds) >= 4
    for tr0, tr1, te0, te1 in folds:
        assert tr0 == 0
        assert tr1 <= te0 - 5 - 2
        assert te1 > te0

    with pytest.raises(ValueError):
        build_rolling_folds(300, min_train_bars=100, test_bars=40, purge_bars=0, embargo_bars=1)
    with pytest.raises(ValueError):
        build_rolling_folds(300, min_train_bars=100, test_bars=40, purge_bars=5, embargo_bars=0)

    # 2) purge_bars < label_horizon 或 embargo_bars < 1 必须拒收，且不增加试错计数
    bad_purge = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["cs_rank(ts_pct_change(close, 5))"],
        panel=panel,
        label_horizon=5,
        purge_bars=3,
        embargo_bars=1,
    )
    assert bad_purge["ok"] is False
    assert bad_purge["reason"] == "invalid_purge_or_embargo"
    assert bad_purge["placed_fills"] is False

    bad_embargo = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["cs_rank(ts_pct_change(close, 5))"],
        panel=panel,
        label_horizon=5,
        purge_bars=5,
        embargo_bars=0,
    )
    assert bad_embargo["ok"] is False
    assert bad_embargo["reason"] == "invalid_purge_or_embargo"

    # 3) 越界特征表达式（负滞后/未知列/超限特征数/跨资产线）在编译期 100% 拦截且不计数
    lookahead_expr = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["cs_rank(ts_delay(close, -1))"],
        panel=panel,
    )
    assert lookahead_expr["ok"] is False
    assert lookahead_expr["reason"] == "invalid_window"
    assert lookahead_expr["sleeve_id"] == "us_equity"
    assert lookahead_expr["model_type"] == "ridge"

    bad_col = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["cs_rank(future_close)"],
        panel=panel,
    )
    assert bad_col["ok"] is False
    assert bad_col["reason"] == "unknown_input"
    assert bad_col["sleeve_id"] == "us_equity"
    assert bad_col["model_type"] == "ridge"

    too_many = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        [f"ts_pct_change(close, {k + 2})" for k in range(13)],
        panel=panel,
    )
    assert too_many["ok"] is False
    assert too_many["reason"] == "too_many_features"
    assert too_many["sleeve_id"] == "us_equity"
    assert too_many["model_type"] == "ridge"

    cross_sleeve = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["ts_pct_change(close, 5)"],
        eval_mode="single",
        symbol="BTCUSDT",
    )
    assert cross_sleeve["ok"] is False
    assert cross_sleeve["reason"] == "symbol_sleeve_mismatch"

    unknown_m = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        ["ts_pct_change(close, 5)"],
        model_type="xgboost_fake",
        panel=panel,
    )
    assert unknown_m["ok"] is False
    assert unknown_m["reason"] == "unknown_model_type"
    assert rt.db.get_trial_counter("us_equity") == 0

    # 4) evaluate_factor 拒绝无 signal_override 的 ml_rolling，禁止混入目录赛马
    ml_spec = FactorSpec(
        id="ml_bad",
        name="ML bad",
        family="ml",
        kind="ml_rolling",
        params={},
        description="no override",
        complexity=3,
    )
    s_bars = _build_planted_single_bars(240)
    base_spec = spec_by_id("rsi14_mr")
    assert base_spec is not None
    rep_no_ov = evaluate_factor(ml_spec, s_bars, 1.0, base_spec, sleeve_id="us_equity")
    assert rep_no_ov.passed is False
    assert "not_catalog_horse" in rep_no_ov.reasons


def test_zero_dep_ridge_gbdt_cache_lineage_freeze_and_local_real_us_equity(tmp_path: Path):
    backends = available_ml_backends()
    assert backends["ok"] is True
    assert backends["numpy"]["available"] is True
    assert backends["lightgbm"]["available"] is False
    assert backends["torch"]["available"] is False
    assert backends["thresholds"]["min_dl_samples"] == MIN_DL_SAMPLES

    # 1) Ridge 与 GBDT 各自跑通植入有效信号的 360 期面板 + 缓存命中 + 谱系 + 报备冻结
    panel, _ = _build_planted_panel(n_bars=360, n_sym=12)
    cs_feats = [
        "cs_rank(ts_pct_change(close, 10))",
        "cs_rank(ts_pct_change(close, 20))",
        "cs_zscore(ts_std(returns, 20))",
    ]
    for mtype, expected_backend in (("ridge", "numpy_ridge"), ("gbdt", "numpy_gbdt")):
        rt = _runtime(tmp_path, f"run_{mtype}.db")
        res1 = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            cs_feats,
            model_type=mtype,
            hypothesis="中期横截面动量与波动率交互信号",
            panel=panel,
            top_q=0.25,
            hold_q=0.35,
        )
        assert res1["ok"] is True
        assert res1["cache_hit"] is False
        assert res1["eval_mode"] == "ml_cross_sectional"
        assert res1["backend"] == expected_backend
        assert res1["folds_n"] >= 6
        assert len(res1["feature_importances"]) == len(cs_feats)
        assert sum(res1["feature_importances"].values()) == pytest.approx(1.0, abs=1e-4)
        assert res1["dsr"] >= 0.95
        assert res1["rank_ic_oos"] > 0.0
        assert res1["stress_2x_sharpe"] > 0.0
        assert res1["verdict"]["passed"] is True
        assert res1["passed"] is True
        assert res1["can_propose_freeze"] is True
        assert res1["placed_fills"] is False
        assert res1["live_opened_by_loop"] is False
        assert rt.settings.live_enabled() is False

        # 落库 experiment_cache 与 experiment_lineage
        assert res1["n_trials"] == 1
        cached_row = rt.db.get_experiment_by_id(res1["experiment_id"])
        assert cached_row is not None and cached_row["passed"] is True
        lin_row = rt.db.get_experiment_lineage(res1["experiment_id"])
        assert lin_row is not None
        assert lin_row["run_id"] == res1["run_id"]
        assert lin_row["ast_hash"] == res1["ast_hash"]
        assert lin_row["eval_mode"] == "ml_cross_sectional"

        # 第二次同参调用：100% cache_hit=True 且 n_trials 不重复递增，且全程严格符合 JSON 规范
        json.dumps(res1, allow_nan=False)
        res2 = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            cs_feats,
            model_type=mtype,
            hypothesis="中期横截面动量与波动率交互信号",
            panel=panel,
            top_q=0.25,
            hold_q=0.35,
        )
        assert res2["ok"] is True
        assert res2["cache_hit"] is True
        assert res2["experiment_id"] == res1["experiment_id"]
        assert res2["n_trials"] == 1
        assert res2["placed_fills"] is False
        json.dumps(res2, allow_nan=False)

        # 过审 ML 实验可通过 propose_dsl_freeze 报备待人审（不自动准许，不混入赛马）
        prop = rt.propose_dsl_freeze(experiment_id=res1["experiment_id"], name=f"ML {mtype} 策略")
        assert prop["ok"] is True
        assert prop["awaiting_human_grant"] is True
        assert prop["placed_fills"] is False
        horse = prop["horse"]
        assert horse["status"] == "proposed"
        assert horse["kind"] == "ml_rolling"
        assert horse["computable"] is False
        assert horse["formula_text"]
        assert specs_from_rows([horse]) == []
        assert rt.db.fetchall("SELECT * FROM orders") == []
        assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []

    # 2) 单标的模式（us_future）跑通并校验锁定 as_of
    rt_s = _runtime(tmp_path, "single_ml.db")
    s_bars = _build_planted_single_bars(360)
    res_s = run_rolling_ml_sandbox(
        rt_s,
        "us_future",
        ["ts_pct_change(close, 3)", "ts_pct_change(close, 5)", "ts_ema(returns, 4)"],
        model_type="ridge",
        eval_mode="single",
        symbol="MES",
        bars=s_bars,
        zscore_window=20,
    )
    assert res_s["ok"] is True
    assert res_s["eval_mode"] == "ml_single"
    assert res_s["passed"] is True
    assert res_s["placed_fills"] is False

    # 3) 若本地存在真实美股样本（>=200根），只读加载小面板验证端到端跑通
    data_tapes = Path(__file__).resolve().parents[1] / "data"
    if (data_tapes / "tapes" / "ibkr_equity").is_dir():
        store = TapeStore(data_tapes, "ibkr_equity")
        real_map: dict[str, list[Bar]] = {}
        for sym in ("SPY", "AAPL", "MSFT", "NVDA", "AMZN", "META"):
            loaded = store.load(sym, "1d")
            if loaded and len(loaded.get("bars") or []) >= 200:
                real_map[sym] = list(loaded["bars"])[-360:]
        if len(real_map) >= 2:
            real_panel = build_panel(real_map, sleeve_id="us_equity", timeframe="1d")
            rt_real = _runtime(tmp_path, "real_eq.db")
            for mtype in ("ridge", "gbdt"):
                r_real = run_rolling_ml_sandbox(
                    rt_real,
                    "us_equity",
                    cs_feats,
                    model_type=mtype,
                    panel=real_panel,
                    tape="ibkr_stored",
                )
                assert r_real["ok"] is True
                assert r_real["folds_n"] >= 1
                assert len(r_real["feature_importances"]) == len(cs_feats)
                assert r_real["placed_fills"] is False


def test_dl_honest_degradation_without_torch_or_insufficient_samples(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, "dl.db")
    panel, _ = _build_planted_panel(n_bars=260, n_sym=6)
    feats_4 = [
        "cs_rank(ts_pct_change(close, 5))",
        "cs_rank(ts_pct_change(close, 10))",
        "cs_rank(ts_pct_change(close, 20))",
        "cs_zscore(ts_std(returns, 20))",
    ]

    # 1) 本机无 torch -> 诚实返回 torch_unavailable，绝不伪造预测或递增试错次数
    for dl_type in ("torch_gru", "torch_conv1d"):
        res_no_torch = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feats_4,
            model_type=dl_type,
            panel=panel,
        )
        assert res_no_torch["ok"] is False
        assert res_no_torch["reason"] == "torch_unavailable"
        assert res_no_torch["sleeve_id"] == "us_equity"
        assert res_no_torch["model_type"] == dl_type
        assert res_no_torch["placed_fills"] is False

    # 2) 模拟 torch 存在，但最大训练折监督样本 < 1500 -> 诚实返回 insufficient_samples_for_dl
    fake_torch = types.SimpleNamespace(__version__="2.5.0-mock")
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    assert available_ml_backends()["torch"]["available"] is True

    for dl_type in ("torch_gru", "torch_conv1d"):
        res_small = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feats_4,
            model_type=dl_type,
            panel=panel,  # 最大训练折约 200*6 = 1200 < 1500
        )
        assert res_small["ok"] is False
        assert res_small["reason"] == "insufficient_samples_for_dl"
        assert res_small["sleeve_id"] == "us_equity"
        assert res_small["model_type"] == dl_type
        assert res_small["placed_fills"] is False

    # 3) 模拟特征数 < 4 且样本 >= 1500 -> 同样诚实拒收 insufficient_samples_for_dl（含端到端沙箱校验）
    with pytest.raises(TorchModelError) as exc_info:
        check_dl_preconditions(
            "torch_gru",
            train_samples=MIN_DL_SAMPLES + 100,
            n_features=MIN_DL_FEATURES - 1,
        )
    assert exc_info.value.code == "insufficient_samples_for_dl"
    assert MAX_DL_PARAMS == 32_000

    large_panel, _ = _build_planted_panel(n_bars=300, n_sym=12, seed=91)
    feats_2 = [
        "cs_rank(ts_pct_change(close, 10))",
        "cs_rank(ts_pct_change(close, 20))",
    ]
    res_few_feats = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        feats_2,
        model_type="torch_gru",
        panel=large_panel,
    )
    assert res_few_feats["ok"] is False
    assert res_few_feats["reason"] == "insufficient_samples_for_dl"
    assert res_few_feats["sleeve_id"] == "us_equity"
    assert res_few_feats["model_type"] == "torch_gru"
    assert res_few_feats["train_samples"] >= MIN_DL_SAMPLES
    assert res_few_feats["n_features"] == 2
    assert res_few_feats["placed_fills"] is False
    assert rt.db.get_trial_counter("us_equity") == 0


def test_random_walk_noise_rejected_and_recorded_in_failure_memory(tmp_path: Path):
    rng = np.random.default_rng(1234)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    noise_map = {
        f"RW{j:02d}": _make_bars(
            100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.015, size=360)),
            start=start,
        )
        for j in range(10)
    }
    noise_panel = build_panel(noise_map, sleeve_id="us_equity", timeframe="1d")
    feats = [
        "cs_rank(ts_pct_change(close, 5))",
        "cs_rank(ts_pct_change(close, 15))",
        "cs_zscore(ts_std(returns, 20))",
    ]

    for mtype in ("ridge", "gbdt"):
        rt = _runtime(tmp_path, f"noise_{mtype}.db")
        res = run_rolling_ml_sandbox(
            rt,
            "us_equity",
            feats,
            model_type=mtype,
            panel=noise_panel,
        )
        assert res["ok"] is True
        assert res["passed"] is False
        assert res["verdict"]["passed"] is False
        assert res["can_propose_freeze"] is False
        assert res["placed_fills"] is False
        assert res["critique_code"] in {"no_ic", "overfit_dsr", "cost_killed", "did_not_beat_incumbent", "holdout_failed"}

        # 记入失败记忆与实验谱系
        mem_rows = rt.db.fetchall("SELECT * FROM memories WHERE sleeve_id = 'us_equity'")
        assert len(mem_rows) == 1
        assert mem_rows[0]["kind"] == "ml_rolling"
        lin_rows = rt.db.list_experiment_lineage(sleeve_id="us_equity", limit=10)
        assert len(lin_rows) == 1
        assert lin_rows[0]["passed"] is False

        # 未过审实验调用 propose_dsl_freeze 必须硬拒绝
        denied = rt.propose_dsl_freeze(experiment_id=res["experiment_id"])
        assert denied["ok"] is False
        assert denied["reason"] == "experiment_not_passed"


def test_models_standalone_ridge_and_numpy_gbdt_behavior():
    rng = np.random.default_rng(7)
    x = rng.normal(0.0, 1.0, size=(300, 4))
    y = 2.0 * x[:, 0] - 0.5 * x[:, 1] + rng.normal(0.0, 0.2, size=300)

    ridge = RollingRidge().fit(x[:240], y[:240], purge_bars=2)
    pred_r = ridge.predict(x[240:])
    assert pred_r.shape == (60,)
    assert float(np.corrcoef(pred_r, y[240:])[0, 1]) > 0.90
    assert ridge.feature_importances_[0] > ridge.feature_importances_[2]

    gbdt_np = NumpyGBDT(seed=42).fit(x[:240], y[:240])
    pred_g = gbdt_np.predict(x[240:])
    assert pred_g.shape == (60,)
    assert float(np.corrcoef(pred_g, y[240:])[0, 1]) > 0.80
    assert gbdt_np.feature_importances_[0] > gbdt_np.feature_importances_[2]

    rg = RollingGBDT(seed=42, force_numpy=True).fit(x[:240], y[:240])
    assert rg.backend == "numpy_gbdt"
    np.testing.assert_allclose(rg.predict(x[240:]), pred_g)


def test_locked_as_of_timeout_and_lightgbm_dispatch_contract(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, "lock.db")
    panel, _ = _build_planted_panel(n_bars=360, n_sym=6)
    feats = ["cs_rank(ts_pct_change(close, 10))", "cs_rank(ts_pct_change(close, 20))"]

    # 1) locked_as_of 硬锁自动夹紧 run_rolling_ml_sandbox 的 as_of 请求
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    rt.db.set_chat_goal(
        sid,
        {
            "text": "锁时研究",
            "status": "running",
            "checkpoint": {"cutoff_ts": "2023-08-15"},
            "checklist": [],
            "resources": {},
            "updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    res_locked = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        feats,
        model_type="ridge",
        as_of="2026-12-31",
        panel=panel,
    )
    assert res_locked["ok"] is True
    assert str(res_locked["as_of"]).startswith("2023-08-15")

    # 2) max_train_seconds 超时保护诚实返回 train_timeout
    clock_calls = {"n": 0}

    def _fake_monotonic() -> float:
        clock_calls["n"] += 1
        return 100.0 if clock_calls["n"] == 1 else 200.0

    monkeypatch.setattr("pulsar.ml.rolling_sandbox.time.monotonic", _fake_monotonic)
    res_to = run_rolling_ml_sandbox(
        rt,
        "us_equity",
        feats,
        model_type="ridge",
        as_of="2023-08-10",
        panel=panel,
        max_train_seconds=5.0,
    )
    assert res_to["ok"] is False
    assert res_to["reason"] == "train_timeout"
    assert res_to["sleeve_id"] == "us_equity"
    assert res_to["model_type"] == "ridge"
    assert res_to["placed_fills"] is False

    # 3) 模拟 lightgbm 可用时 RollingGBDT 走 lightgbm 后端并归一化特征重要度
    class _FakeLGBMRegressor:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.feature_importances_ = np.array([3.0, 1.0, 0.0, 0.0])

        def fit(self, x_tr, y_tr):
            self._mean = float(np.mean(y_tr))
            return self

        def predict(self, x_te):
            return np.full(len(x_te), self._mean, dtype=float)

    fake_lgb = types.SimpleNamespace(__version__="4.5.0-mock", LGBMRegressor=_FakeLGBMRegressor)
    monkeypatch.setitem(sys.modules, "lightgbm", fake_lgb)
    assert available_ml_backends()["lightgbm"]["available"] is True
    x_dummy = np.ones((60, 4), dtype=float)
    y_dummy = np.zeros(60, dtype=float)
    rg_lgb = RollingGBDT(seed=42).fit(x_dummy, y_dummy)
    assert rg_lgb.backend == "lightgbm"
    assert list(rg_lgb.feature_importances_) == pytest.approx([0.75, 0.25, 0.0, 0.0])

    # 4) evaluate_factor 传入长度不匹配的 signal_override 显式报错
    s_bars = _build_planted_single_bars(220)
    base_spec = spec_by_id("rsi14_mr")
    assert base_spec is not None
    ml_spec = FactorSpec(
        id="ml_len_err",
        name="ML len err",
        family="ml",
        kind="ml_rolling",
        params={},
        description="bad len",
        complexity=2,
    )
    with pytest.raises(ValueError):
        evaluate_factor(
            ml_spec,
            s_bars,
            1.0,
            base_spec,
            sleeve_id="us_equity",
            signal_override=np.zeros(10, dtype=float),
        )
