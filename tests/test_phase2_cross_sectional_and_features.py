"""Phase 2 Batch 2A 回归测试：M5 双线横截面引擎 + M6 高信噪比结构化特征数仓。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from pulsar.backtest.cross_sectional import build_panel, run_cross_sectional
from pulsar.datawarehouse.features import (
    align_features_to_panel,
    compute_and_store_local_features,
    compute_basis_bps_rows,
    parse_binance_funding_history,
    parse_binance_oi_history,
    refresh_sleeve_local_features,
)
from pulsar.db import Database
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl, rank_score_to_long_short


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
        val = float(px)
        out.append(
            Bar(
                ts=t0 + step * i,
                open=val,
                high=val * 1.005,
                low=val * 0.995,
                close=val,
                volume=float(vols[i]),
            )
        )
    return out


def test_alpha_dsl_2d_panel_nan_boundaries_causality_and_missing_feature():
    rng = np.random.default_rng(7)
    t_len, n_sym = 120, 5
    close = np.empty((t_len, n_sym), dtype=float)
    for j in range(n_sym):
        close[:, j] = 100.0 * np.cumprod(1.0 + rng.normal(0.0005 * (j - 2), 0.015, size=t_len))
    # 模拟晚上市（前 30 根为 NaN）与提前退市（后 30 根为 NaN）
    close[:30, 1] = np.nan
    close[90:, 4] = np.nan
    high = close * 1.01
    low = close * 0.99
    vol = np.where(np.isfinite(close), rng.uniform(500.0, 2000.0, size=(t_len, n_sym)), np.nan)
    arrays = {"open": close, "high": high, "low": low, "close": close, "volume": vol}

    exprs = [
        "cs_rank(ts_pct_change(close, 5))",
        "cs_zscore(ts_zscore(close, 15) / (atr(10) + 1e-6))",
        "cs_demean(decay_linear(returns, 10) + ts_rank(volume, 10))",
        "cs_rank(ts_ema(close, 8) - ts_mean(close, 20))",
        "cs_rank(ts_corr(close, volume, 12) + rsi_expr(close, 14) / 100.0)",
    ]
    for ex in exprs:
        compiled = compile_alpha_dsl(ex)
        out = compiled.evaluate(arrays)
        assert out.shape == (t_len, n_sym)
        # 晚上市股票在前 30 根必须严格为 NaN，退市股票在后 30 根必须严格为 NaN
        assert np.all(np.isnan(out[:30, 1]))
        assert np.all(np.isnan(out[90:, 4]))
        assert np.any(np.isfinite(out[60:85, 1]))
        assert np.any(np.isfinite(out[40:80, 4]))

        # 严格因果：修改 t >= 70 的全部未来数据，t < 70 的 2D 打分丝毫不差
        mut = {k: v.copy() for k, v in arrays.items()}
        for col in ("open", "high", "low", "close", "volume"):
            mut[col][70:] = mut[col][70:] * 6.0
        out_mut = compiled.evaluate(mut)
        np.testing.assert_allclose(out[:70], out_mut[:70], equal_nan=True)

    # 引用未注入的特征列 -> 诚实报错 missing_feature，绝不填 0 伪造
    feat_compiled = compile_alpha_dsl("cs_rank(-funding_rate) + cs_rank(rel_strength)")
    with pytest.raises(AlphaDslError) as exc_info:
        feat_compiled.evaluate(arrays)
    assert exc_info.value.code == "missing_feature"

    # 仅传全 NaN 特征列同样拒绝伪造
    with pytest.raises(AlphaDslError) as exc_nan:
        feat_compiled.evaluate(
            {**arrays, "funding_rate": np.full_like(close, np.nan), "rel_strength": np.full_like(close, np.nan)}
        )
    assert exc_nan.value.code == "missing_feature"

    # 真实传入特征列后正常计算
    arrays_with_feat = {
        **arrays,
        "funding_rate": np.where(np.isfinite(close), rng.normal(0.0001, 0.0002, size=(t_len, n_sym)), np.nan),
        "rel_strength": np.where(np.isfinite(close), rng.normal(0.0, 0.02, size=(t_len, n_sym)), np.nan),
    }
    feat_out = feat_compiled.evaluate(arrays_with_feat)
    assert feat_out.shape == (t_len, n_sym)
    assert np.any(np.isfinite(feat_out[40:80]))

    # rank_score_to_long_short 方向约束
    w_long = rank_score_to_long_short(feat_out, top_q=0.4, allow_short=False, min_names=2)
    w_ls = rank_score_to_long_short(feat_out, top_q=0.4, allow_short=True, min_names=2)
    assert np.all(w_long >= 0.0)
    assert np.any(w_ls < 0.0)


def test_market_features_pit_alignment_offline_causality_and_fundamental_pit(tmp_path: Path):
    db = Database(tmp_path / "p2.db")
    base_dt = datetime(2025, 6, 1, 0, 0, tzinfo=timezone.utc)

    # 1) Binance 资金费率（8h 结算：08:00 与 16:00）、OI、基差解析与入库
    t_08 = int((base_dt + timedelta(hours=8)).timestamp() * 1000)
    t_16 = int((base_dt + timedelta(hours=16)).timestamp() * 1000)
    funding_rows = parse_binance_funding_history(
        [
            {"fundingTime": t_08, "fundingRate": "0.00010"},
            {"fundingTime": t_16, "fundingRate": "0.00035"},
        ],
        "BTCUSDT",
    )
    oi_rows = parse_binance_oi_history(
        [{"timestamp": t_08, "sumOpenInterestValue": "12345678.5"}],
        "BTCUSDT",
    )
    spot_b = [Bar(ts=base_dt + timedelta(hours=8), open=100.0, high=101.0, low=99.0, close=100.0, volume=10.0)]
    perp_b = [Bar(ts=base_dt + timedelta(hours=8), open=100.2, high=101.2, low=99.2, close=100.2, volume=10.0)]
    basis_rows = compute_basis_bps_rows(spot_b, perp_b, "BTCUSDT")
    assert basis_rows[0]["value"] == pytest.approx(20.0)

    written = db.upsert_market_features(funding_rows + oi_rows + basis_rows)
    assert written == 4
    cov = {row["feature_name"]: row for row in db.feature_coverage("crypto_spot")}
    assert cov["funding_rate"]["rows_n"] == 2
    assert cov["basis_bps"]["rows_n"] == 1

    # 对齐到 06:00..19:00 共 14 根 1h K 线：严格前向对齐，绝不提前泄露
    hourly_ts = [base_dt + timedelta(hours=h) for h in range(6, 20)]
    aligned = align_features_to_panel(
        db,
        "crypto_spot",
        ["BTCUSDT", "ETHUSDT"],
        hourly_ts,
        feature_names=["funding_rate", "market_breadth"],
    )
    assert "funding_rate" in aligned
    assert "market_breadth" not in aligned  # 缺失特征不进入字典，绝不填 0
    fr_btc = aligned["funding_rate"][:, 0]
    fr_eth = aligned["funding_rate"][:, 1]
    # 06:00 (idx 0) 和 07:00 (idx 1) 在 08:00 之前，必须严格为 NaN
    assert np.isnan(fr_btc[0]) and np.isnan(fr_btc[1])
    # 08:00..15:00 (idx 2..9) 看到 0.00010
    np.testing.assert_allclose(fr_btc[2:10], 0.00010)
    # 16:00..19:00 (idx 10..13) 看到 0.00035
    np.testing.assert_allclose(fr_btc[10:14], 0.00035)
    # ETHUSDT 无资金费率记录 -> 全列 NaN
    assert np.all(np.isnan(fr_eth))

    # 带 as_of="2025-06-01T12:00:00+00:00" 时，16:00 发布的费率完全不可见
    aligned_cut = align_features_to_panel(
        db,
        "crypto_spot",
        ["BTCUSDT"],
        hourly_ts,
        as_of="2025-06-01T12:00:00+00:00",
        feature_names=["funding_rate"],
    )
    assert np.all(np.isnan(aligned_cut["funding_rate"][7:, 0]))  # > 12:00 均不填充
    np.testing.assert_allclose(aligned_cut["funding_rate"][2:7, 0], 0.00010)

    # 2) 纯本地离线衍生特征：严格因果 + 退市股不污染 market_breadth
    rng = np.random.default_rng(19)
    n = 60
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    spy_c = 400.0 * np.cumprod(1.0 + rng.normal(0.001, 0.01, size=n))
    aaa_c = 100.0 * np.cumprod(1.0 + rng.normal(0.003, 0.012, size=n))
    bbb_c = 50.0 * np.cumprod(1.0 + rng.normal(-0.002, 0.012, size=n))
    bars_map = {
        "SPY": _make_bars(spy_c, start=start),
        "AAA": _make_bars(aaa_c, start=start),
        "BBB": _make_bars(bbb_c, start=start),
    }
    res_orig = compute_and_store_local_features(db, "us_equity", bars_map)
    assert res_orig["written"] > 0
    cut_iso = (start + timedelta(days=35)).isoformat()
    orig_rows = db.list_market_features("us_equity", as_of=cut_iso, limit=5000)

    # 篡改 day >= 36 的未来收盘价，重新计算，<= day 35 的全部历史特征值必须丝毫不差
    db2 = Database(tmp_path / "p2_mut.db")
    spy_mut = spy_c.copy()
    aaa_mut = aaa_c.copy()
    bbb_mut = bbb_c.copy()
    spy_mut[36:] *= 9.0
    aaa_mut[36:] *= 0.1
    bbb_mut[36:] *= 5.0
    compute_and_store_local_features(
        db2,
        "us_equity",
        {
            "SPY": _make_bars(spy_mut, start=start),
            "AAA": _make_bars(aaa_mut, start=start),
            "BBB": _make_bars(bbb_mut, start=start),
        },
    )
    mut_rows = db2.list_market_features("us_equity", as_of=cut_iso, limit=5000)
    assert len(orig_rows) == len(mut_rows)
    for a, b in zip(orig_rows, mut_rows, strict=True):
        assert a["symbol"] == b["symbol"] and a["ts"] == b["ts"] and a["feature_name"] == b["feature_name"]
        assert a["value"] == pytest.approx(b["value"], rel=1e-12, abs=1e-12)

    # TapeStore 离线一键刷新 refresh_sleeve_local_features
    store = TapeStore(tmp_path, "ibkr_equity")
    for sym, blist in bars_map.items():
        store.save(sym, "1d", blist, tape="ibkr")
    db3 = Database(tmp_path / "p2_tape.db")
    refreshed = refresh_sleeve_local_features(db3, tmp_path, "us_equity")
    assert refreshed["ok"] is True and refreshed["written"] > 0

    # 3) fundamental_pit 严格按 filing_date 公告日对齐
    db.upsert_fundamental_pit(
        [
            {
                "symbol": "AAPL",
                "metric": "eps_ttm",
                "period_end": "2025-03-31",
                "filing_date": "2025-05-10",
                "value": 6.42,
                "source": "sec_10q",
            }
        ]
    )
    assert db.list_fundamental_pit(symbol="AAPL", as_of="2025-04-30") == []
    vis = db.list_fundamental_pit(symbol="AAPL", as_of="2025-05-10")
    assert len(vis) == 1 and vis[0]["value"] == pytest.approx(6.42)


def test_pit_membership_mask_and_strict_no_lookahead_in_cross_sectional():
    rng = np.random.default_rng(101)
    t_len = 160
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    symbols = ["SPY", "AAPL", "MSFT", "NVDA", "DELIST"]
    bars_map: dict[str, list[Bar]] = {}
    for idx, sym in enumerate(symbols):
        c = 100.0 * np.cumprod(1.0 + rng.normal(0.0006 * (idx - 1), 0.014, size=t_len))
        bars_map[sym] = _make_bars(c, start=start)

    # 设定 DELIST 在第 80 天之后退市（不在当日 PIT 成员列表中）
    delist_day_idx = 80
    pit_members: dict[str, set[str]] = {}
    for i in range(t_len):
        day = (start + timedelta(days=i)).date().isoformat()
        pit_members[day] = set(symbols) if i <= delist_day_idx else {"SPY", "AAPL", "MSFT", "NVDA"}

    panel = build_panel(
        bars_map,
        sleeve_id="us_equity",
        tradable_symbols_by_ts=pit_members,
    )
    delist_col = panel.symbols.index("DELIST")
    assert np.all(panel.tradable_mask[: delist_day_idx + 1, delist_col])
    assert not np.any(panel.tradable_mask[delist_day_idx + 1 :, delist_col])

    expr = "cs_rank(ts_pct_change(close, 10))"
    rep_orig = run_cross_sectional(
        panel,
        expr=expr,
        rebalance_every=5,
        top_q=0.40,
        hold_q=0.60,
        min_names=2,
        strict_dsr=False,
    )
    assert rep_orig.target_weights is not None
    # 退市日之后 DELIST 权重严格为 0
    assert np.all(rep_orig.target_weights[delist_day_idx + 1 :, delist_col] == 0.0)
    # 美股严格纯多头
    assert rep_orig.metrics["allow_short"] is False
    assert np.all(rep_orig.target_weights >= 0.0)

    # 严格防前视：把 t > 100 的未来价格暴涨 10 倍，<= 100 的全部目标权重与收益序列必须完全不变
    t_cut = 100
    bars_mut: dict[str, list[Bar]] = {}
    for sym, blist in bars_map.items():
        mut_list: list[Bar] = []
        for i, b in enumerate(blist):
            mult = 10.0 if i > t_cut else 1.0
            mut_list.append(
                Bar(
                    ts=b.ts,
                    open=b.open * mult,
                    high=b.high * mult,
                    low=b.low * mult,
                    close=b.close * mult,
                    volume=b.volume,
                )
            )
        bars_mut[sym] = mut_list
    panel_mut = build_panel(bars_mut, sleeve_id="us_equity", tradable_symbols_by_ts=pit_members)
    rep_mut = run_cross_sectional(
        panel_mut,
        expr=expr,
        rebalance_every=5,
        top_q=0.40,
        hold_q=0.60,
        min_names=2,
        strict_dsr=False,
    )
    assert rep_mut.target_weights is not None
    np.testing.assert_allclose(rep_orig.target_weights[: t_cut + 1], rep_mut.target_weights[: t_cut + 1])
    np.testing.assert_allclose(rep_orig.returns[: t_cut + 1], rep_mut.returns[: t_cut + 1])


def test_buffer_zone_reduces_turnover_and_sleeve_short_constraints():
    rng = np.random.default_rng(55)
    t_len, n_sym = 200, 15
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    bars_map: dict[str, list[Bar]] = {}
    # 构造接近边界的打分，加上微小噪声使无缓冲带频繁在排名第 3/4 间反复换仓
    base_rank = np.linspace(1.0, 0.0, n_sym)
    score = np.empty((t_len, n_sym), dtype=float)
    for t in range(t_len):
        score[t] = base_rank + rng.normal(0.0, 0.12, size=n_sym)
    for j in range(n_sym):
        c = 100.0 * np.cumprod(1.0 + rng.normal(0.0005, 0.015, size=t_len))
        bars_map[f"SYM{j:02d}"] = _make_bars(c, start=start)

    panel_spot = build_panel(bars_map, sleeve_id="crypto_spot", timeframe="1h")
    panel_fut = build_panel(bars_map, sleeve_id="us_future", timeframe="1d")

    no_buf = run_cross_sectional(
        panel_spot,
        score=score,
        rebalance_every=1,
        top_q=0.20,
        hold_q=0.20,
        min_names=2,
        fee_bps=10.0,
        strict_dsr=False,
    )
    with_buf = run_cross_sectional(
        panel_spot,
        score=score,
        rebalance_every=1,
        top_q=0.20,
        hold_q=0.45,
        min_names=2,
        fee_bps=10.0,
        strict_dsr=False,
    )
    assert with_buf.metrics["turnover"] < no_buf.metrics["turnover"] * 0.7
    assert with_buf.metrics["cost_drag"] < no_buf.metrics["cost_drag"]
    assert with_buf.metrics["allow_short"] is False
    assert np.all(with_buf.target_weights >= 0.0)

    # inv_vol 权重模式下，总权重不超过 1.0 且不出现负权重
    inv_vol_rep = run_cross_sectional(
        panel_spot,
        score=score,
        rebalance_every=5,
        top_q=0.20,
        hold_q=0.35,
        weight_mode="inv_vol",
        strict_dsr=False,
    )
    assert np.all(inv_vol_rep.target_weights >= 0.0)
    assert np.all(np.sum(inv_vol_rep.target_weights, axis=1) <= 1.0 + 1e-9)

    # us_future 开放多空
    fut_rep = run_cross_sectional(
        panel_fut,
        score=score,
        rebalance_every=5,
        top_q=0.20,
        hold_q=0.35,
        strict_dsr=False,
    )
    assert fut_rep.metrics["allow_short"] is True
    assert np.any(fut_rep.target_weights < 0.0)


def test_cross_sectional_statistical_validation_rejects_noise_and_passes_real_alpha():
    rng = np.random.default_rng(77)
    t_len, n_sym = 320, 12
    start = datetime(2022, 1, 1, tzinfo=timezone.utc)

    # 1) 纯随机游走 + 噪声因子 -> 严苛统计审计必然拒收
    noise_bars: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        c = 100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.015, size=t_len))
        noise_bars[f"N{j:02d}"] = _make_bars(c, start=start)
    noise_panel = build_panel(noise_bars, sleeve_id="us_equity", timeframe="1d")
    noise_rep = run_cross_sectional(
        noise_panel,
        expr="cs_rank(ts_delta(close, 3))",
        rebalance_every=5,
        top_q=0.25,
        hold_q=0.40,
        n_trials=20,
        strict_dsr=True,
    )
    assert noise_rep.passed is False
    assert noise_rep.critique_code != "passed"

    # 2) 构造稳定横截面动量分化池：包含上涨/震荡/下跌共同大盘周期 + 强标的持续跑赢弱标的
    mkt_wave = 0.004 * np.sin(np.arange(t_len, dtype=float) / 25.0)
    alpha_bars: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        # 强者恒强漂移梯度，使 10 日横截面动量排序持续捕捉领先组
        alpha_drift = 0.0038 if j < 3 else (-0.0012 if j >= 9 else 0.0002)
        r = mkt_wave + alpha_drift + rng.normal(0.0, 0.003, size=t_len)
        c = 100.0 * np.cumprod(1.0 + r)
        alpha_bars[f"A{j:02d}"] = _make_bars(c, start=start)

    alpha_panel = build_panel(alpha_bars, sleeve_id="us_equity", timeframe="1d")
    alpha_rep = run_cross_sectional(
        alpha_panel,
        expr="cs_rank(ts_pct_change(close, 10))",
        rebalance_every=5,
        top_q=0.25,
        hold_q=0.35,
        n_trials=1,
        strict_dsr=True,
        dsr_min=0.95,
    )
    assert alpha_rep.passed is True
    assert alpha_rep.critique_code == "passed"
    assert alpha_rep.metrics["rank_ic_oos"] > 0.2
    assert alpha_rep.metrics["dsr"] >= 0.95
    assert alpha_rep.metrics["stress_passed"] is True
    assert alpha_rep.metrics["excess_sharpe"] > 0.0
    assert alpha_rep.metrics["allow_short"] is False
    assert alpha_rep.metrics["periods_per_year"] == pytest.approx(252.0)


def test_cross_sectional_icir_oos_uses_strictly_out_of_sample_slice():
    """样本内强正相关、样本外（末 1/5）持续负相关时，icir_oos 必须严格为负。"""
    t_len, n_sym = 200, 10
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    rng = np.random.default_rng(123)
    # 构造带清晰截面前向收益梯度的 K 线：前 160 天正相关，最后 40 天（末 1/5）反相持续负相关
    split = int(t_len * 0.8)
    asset_ret = np.zeros((t_len, n_sym), dtype=float)
    score = np.zeros((t_len, n_sym), dtype=float)
    rank_base = np.linspace(-1.0, 1.0, n_sym)
    for t in range(t_len - 1):
        # 每日给打分加少量扰动，避免标准差为 0
        sc = rank_base + rng.normal(0.0, 0.08, size=n_sym)
        score[t] = sc
        if t < split:
            # 样本内：高分次日涨、低分次日跌（强正相关）
            asset_ret[t + 1] = 0.015 * sc + rng.normal(0.0, 0.002, size=n_sym)
        else:
            # 样本外：高分次日跌、低分次日涨（持续负相关，带微小噪声以产生有限标准差）
            asset_ret[t + 1] = -0.015 * sc + rng.normal(0.0, 0.003, size=n_sym)

    bars: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        closes = 100.0 * np.cumprod(1.0 + asset_ret[:, j])
        bars[f"S{j:02d}"] = _make_bars(closes, start=start)

    panel = build_panel(bars, sleeve_id="us_equity", timeframe="1d")
    rep = run_cross_sectional(
        panel,
        score=score,
        rebalance_every=5,
        top_q=0.25,
        hold_q=0.35,
        strict_dsr=False,
    )
    assert rep.metrics["rank_ic_oos"] < -0.5
    assert rep.metrics["icir_oos"] < 0.0
