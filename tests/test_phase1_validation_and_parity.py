"""Phase 1 Batch 1A 回归测试：回测口径校准（禁空一致、年化与费用拖累）+ 科学统计验证包。"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from pulsar.backtest.engine import periods_for_sleeve, run_signal, sleeve_allows_short
from pulsar.backtest.gates import evaluate_factor, evaluate_factor_on_names
from pulsar.backtest.planet import evaluate_planet
from pulsar.markets.sandbox import costs_for
from pulsar.ports.market import Bar
from pulsar.research.honesty import audit_metrics
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.validation import (
    _norm_cdf,
    _norm_ppf,
    causal_regime_attribution,
    causal_regime_labels,
    classify_critique,
    cost_stress_2x,
    deflated_sharpe_ratio,
    oos_information_coefficient,
    validate_strategy,
)
from pulsar.sleeves import SLEEVE_BY_ID


def _make_bars(
    closes: np.ndarray,
    *,
    start: datetime | None = None,
    step: timedelta = timedelta(days=1),
) -> list[Bar]:
    t0 = start or datetime(2022, 1, 1, tzinfo=timezone.utc)
    bars: list[Bar] = []
    for i, px in enumerate(closes):
        val = float(px)
        bars.append(
            Bar(
                ts=t0 + step * i,
                open=val,
                high=val * 1.005,
                low=val * 0.995,
                close=val,
                volume=1000.0,
            )
        )
    return bars


def _oscillating_daily_bars(n: int = 320, *, phase: float = 0.0, base: float = 100.0) -> list[Bar]:
    idx = np.arange(n, dtype=float)
    # 明确周期震荡 + 轻微上行漂移，使 RSI(14) 频繁触发买卖
    closes = base * np.exp(0.0003 * idx + 0.08 * np.sin(idx / 6.0 + phase))
    return _make_bars(closes, start=datetime(2021, 1, 1, tzinfo=timezone.utc), step=timedelta(days=1))


def test_sleeve_short_parity_and_annualization_helpers():
    assert sleeve_allows_short("crypto_spot") is False
    assert sleeve_allows_short("us_equity") is False
    assert sleeve_allows_short("us_future") is True
    assert sleeve_allows_short(None) is True
    assert sleeve_allows_short("") is True

    assert periods_for_sleeve("crypto_spot") == 8760.0
    assert periods_for_sleeve("us_equity") == 252.0
    assert periods_for_sleeve("us_future") == 252.0
    assert periods_for_sleeve("crypto_spot", "1d") == 252.0
    assert periods_for_sleeve("us_equity", "1h") == 8760.0


def test_downtrend_no_virtual_short_on_spot_and_equity_but_allowed_on_future():
    # 持续单边下跌：均线死叉（sma_20_50）持续发出负信号 (-1)
    closes = 200.0 * (0.996 ** np.arange(260, dtype=float))
    bars_daily = _make_bars(closes, step=timedelta(days=1))
    bars_hourly = _make_bars(closes, step=timedelta(hours=1))
    trend_spec = spec_by_id("sma_20_50")
    base_spec = spec_by_id(BASELINE_ID)
    assert trend_spec is not None and base_spec is not None

    # 1) 底层引擎：allow_short=False 负信号仓位严格为 0
    neg_sig = -np.ones(len(closes), dtype=float)
    res_no_short = run_signal(closes, neg_sig, fee_bps=5.0, allow_short=False)
    res_short = run_signal(closes, neg_sig, fee_bps=5.0, allow_short=True)
    assert np.all(res_no_short.pos == 0.0)
    assert float(res_no_short.equity[-1] - 1.0) == pytest.approx(0.0)
    assert np.any(res_short.pos < 0.0)
    assert float(res_short.equity[-1] - 1.0) > 0.5

    # 2) evaluate_factor：crypto_spot 与 us_equity 零虚拟做空收益，us_future 允许做空盈利
    spot_rep = evaluate_factor(trend_spec, bars_hourly, 5.0, base_spec, sleeve_id="crypto_spot")
    eq_rep = evaluate_factor(trend_spec, bars_daily, 1.0, base_spec, sleeve_id="us_equity")
    fut_rep = evaluate_factor(trend_spec, bars_daily, 2.0, base_spec, sleeve_id="us_future")
    assert spot_rep.metrics["allow_short"] is False
    assert eq_rep.metrics["allow_short"] is False
    assert fut_rep.metrics["allow_short"] is True
    assert spot_rep.metrics["total_return"] == pytest.approx(0.0)
    assert eq_rep.metrics["total_return"] == pytest.approx(0.0)
    assert fut_rep.metrics["total_return"] > 0.3

    # 3) evaluate_planet：同样遵循资产线禁空口径
    pl_spot = evaluate_planet(
        ["sma_20_50"],
        bars_hourly,
        5.0,
        symbol="BTCUSDT",
        sleeve_id="crypto_spot",
        timeframe="1h",
        tape="binance_public",
    )
    pl_eq = evaluate_planet(
        ["sma_20_50"],
        bars_daily,
        1.0,
        symbol="SPY",
        sleeve_id="us_equity",
        timeframe="1d",
        tape="ibkr",
    )
    pl_fut = evaluate_planet(
        ["sma_20_50"],
        bars_daily,
        2.0,
        symbol="MES",
        sleeve_id="us_future",
        timeframe="1d",
        tape="ibkr",
    )
    assert pl_spot.metrics["allow_short"] is False
    assert pl_eq.metrics["allow_short"] is False
    assert pl_fut.metrics["allow_short"] is True
    assert pl_spot.metrics["total_return"] == pytest.approx(0.0)
    assert pl_spot.metrics["trades"] == 0
    assert pl_eq.metrics["total_return"] == pytest.approx(0.0)
    assert pl_eq.metrics["trades"] == 0
    assert pl_fut.metrics["trades"] > 0
    assert pl_fut.metrics["total_return"] > 0.0
    assert pl_spot.metrics["honesty"]["ok"] is True
    assert pl_eq.metrics["honesty"]["ok"] is True
    assert pl_fut.metrics["honesty"]["ok"] is True

    # 4) evaluate_factor_on_names：多标的篮子同样禁空一致
    basket_eq = evaluate_factor_on_names(
        trend_spec,
        {"SPY": bars_daily, "QQQ": bars_daily},
        1.0,
        base_spec,
        sleeve_id="us_equity",
    )
    basket_fut = evaluate_factor_on_names(
        trend_spec,
        {"MES": bars_daily, "MNQ": bars_daily},
        2.0,
        base_spec,
        sleeve_id="us_future",
    )
    assert basket_eq.metrics["allow_short"] is False
    assert basket_eq.metrics["total_return"] == pytest.approx(0.0)
    assert basket_fut.metrics["allow_short"] is True
    assert basket_fut.metrics["total_return"] > 0.3


def test_honesty_audit_flags_illegal_short_on_spot_and_equity():
    base_metrics = {
        "cost_drag": 0.01,
        "total_return_gross": 0.12,
        "execution_clock": {"backtest": "next_bar_close"},
        "look_ahead": False,
        "purge_bars": 14,
        "embargo_bars": 1,
        "tape": "binance_public",
        "sentiment_used": False,
    }
    bad_spot = audit_metrics(base_metrics | {"allow_short": True}, sleeve_id="crypto_spot", symbol="BTCUSDT")
    assert bad_spot["ok"] is False
    check = next(row for row in bad_spot["checks"] if row["id"] == "short_parity")
    assert check["ok"] is False
    assert "现货与美股回测不得做空" in check["gap"]

    good_spot = audit_metrics(base_metrics | {"allow_short": False}, sleeve_id="crypto_spot", symbol="BTCUSDT")
    assert good_spot["ok"] is True

    bad_eq = audit_metrics(
        base_metrics | {"tape": "ibkr", "allow_short": True},
        sleeve_id="us_equity",
        symbol="SPY",
    )
    assert bad_eq["ok"] is False

    good_fut = audit_metrics(
        base_metrics | {"tape": "ibkr", "allow_short": True},
        sleeve_id="us_future",
        symbol="MES",
    )
    assert good_fut["ok"] is True


def test_evaluate_factor_on_names_daily_annualization_and_real_cost_drag():
    spec = spec_by_id("rsi2_mr")
    base = spec_by_id(BASELINE_ID)
    assert spec is not None and base is not None

    bars_a = _oscillating_daily_bars(320, phase=0.0, base=100.0)
    bars_b = _oscillating_daily_bars(320, phase=1.1, base=80.0)
    rep = evaluate_factor_on_names(
        spec,
        {"SPY": bars_a, "QQQ": bars_b},
        fee_bps=15.0,
        baseline_spec=base,
        sleeve_id="us_equity",
    )
    m = rep.metrics
    assert m["periods_per_year"] == pytest.approx(252.0)
    assert m["allow_short"] is False
    assert m["cost_drag"] == pytest.approx(m["total_return_gross"] - m["total_return"])
    assert m["cost_drag"] > 0.0
    assert m["total_return_gross"] > m["total_return"]
    assert m["sharpe_gross"] > m["sharpe"]

    # 与显式按 8760 年化相比，252 年化夏普缩小 sqrt(8760/252) 倍
    rep_8760 = evaluate_factor_on_names(
        spec,
        {"SPY": bars_a, "QQQ": bars_b},
        fee_bps=15.0,
        baseline_spec=base,
        sleeve_id="us_equity",
        periods_per_year=8760.0,
    )
    if abs(m["sharpe"]) > 1e-6:
        ratio = rep_8760.metrics["sharpe"] / m["sharpe"]
        assert ratio == pytest.approx(math.sqrt(8760.0 / 252.0), rel=1e-6)

    # 体检字段齐全且数值有限
    for key in ("dsr", "ic_oos", "rank_ic_oos", "icir_oos", "stress_2x_sharpe", "stress_2x_return"):
        assert math.isfinite(float(m[key]))
    assert isinstance(m["validation"], dict)
    assert m["critique_code"]
    assert m["critique_zh"]


def test_norm_ppf_precision_and_roundtrip():
    reference = {
        0.5: 0.0,
        0.95: 1.6448536269514722,
        0.975: 1.959963984540054,
        0.99: 2.3263478740408408,
        0.05: -1.6448536269514722,
        0.025: -1.959963984540054,
        0.01: -2.3263478740408408,
    }
    for prob, expected in reference.items():
        got = _norm_ppf(prob)
        assert abs(got - expected) < 1e-8
        assert abs(_norm_cdf(got) - prob) < 1e-8


def test_deflated_sharpe_ratio_penalizes_multiple_trials_and_guards_edges():
    rng = np.random.default_rng(7)
    rets = rng.normal(loc=0.0012, scale=0.01, size=300)

    d1 = deflated_sharpe_ratio(rets, n_trials=1, periods_per_year=252.0)
    d10 = deflated_sharpe_ratio(rets, n_trials=10, periods_per_year=252.0)
    d100 = deflated_sharpe_ratio(rets, n_trials=100, periods_per_year=252.0)

    assert d1["sr_threshold"] == pytest.approx(0.0)
    assert 0.0 < d10["sr_threshold"] < d100["sr_threshold"]
    assert 0.0 <= d100["dsr"] < d10["dsr"] < d1["dsr"] <= 1.0

    # 全零、常数、极短序列安全保护，不产生 NaN/inf
    for bad in (np.zeros(200), np.full(100, 0.001), np.array([0.01, -0.01, 0.02])):
        out = deflated_sharpe_ratio(bad, n_trials=20)
        assert out["dsr"] == 0.0
        assert all(math.isfinite(float(v)) for v in out.values())


def test_oos_information_coefficient_strictly_causal():
    rng = np.random.default_rng(42)
    rets = rng.normal(0.0, 0.015, size=240)
    close = 100.0 * np.cumprod(1.0 + rets)

    # 完美前向预测信号：score[t] = (close[t+1] - close[t]) / close[t]
    oracle_score = np.zeros_like(close)
    oracle_score[:-1] = (close[1:] - close[:-1]) / close[:-1]
    oracle_score[-1] = -999.0  # 最后一根无 t+1 收益，改写不应影响 IC

    ic_good = oos_information_coefficient(oracle_score, close, warmup=20)
    assert ic_good["oos_bars"] >= 40
    assert ic_good["ic_oos"] > 0.999
    assert ic_good["rank_ic_oos"] > 0.999

    oracle_score_mut = oracle_score.copy()
    oracle_score_mut[-1] = 123456.0
    ic_mut = oos_information_coefficient(oracle_score_mut, close, warmup=20)
    assert ic_mut["ic_oos"] == pytest.approx(ic_good["ic_oos"])
    assert ic_mut["rank_ic_oos"] == pytest.approx(ic_good["rank_ic_oos"])

    # 反向信号应给出负 RankIC
    ic_neg = oos_information_coefficient(-oracle_score, close, warmup=20)
    assert ic_neg["rank_ic_oos"] < -0.999


def test_cost_stress_2x_kills_high_churn_pseudo_factor():
    n = 300
    # 构造微弱交替毛收益：每次换手毛赚 4 bps，但在双倍现货摩擦（>18 bps）下彻底亏损
    close = np.empty(n, dtype=float)
    close[0] = 100.0
    signal = np.array([1.0 if i % 2 == 0 else -1.0 for i in range(n)], dtype=float)
    for t in range(1, n):
        # run_signal(next_bar=True) 在 t 持仓为 signal[t-1]
        step_ret = 0.0004 if signal[t - 1] > 0 else -0.0004
        close[t] = close[t - 1] * (1.0 + step_ret)

    # 零费率或极低费率下看起来盈利
    low_fee = run_signal(close, signal, fee_bps=0.5, periods_per_year=252.0, allow_short=True)
    assert low_fee.sharpe > 0.0
    assert float(low_fee.equity[-1] - 1.0) > 0.0

    # 双倍真实摩擦压力测试直接判死
    stress = cost_stress_2x(
        close,
        signal,
        fee_bps=5.0,
        sleeve_id="crypto_spot",
        periods_per_year=252.0,
        allow_short=True,
    )
    expected_costs = costs_for(SLEEVE_BY_ID["crypto_spot"])
    expected_stress_fee = 2.0 * (5.0 + expected_costs.spread_bps / 2.0 + expected_costs.slippage_bps)
    assert stress["stress_fee_bps"] == pytest.approx(expected_stress_fee)
    assert stress["stress_passed"] is False
    assert stress["stress_2x_return"] < -0.05

    val = validate_strategy(
        close,
        signal,
        low_fee.returns,
        fee_bps=5.0,
        sleeve_id="crypto_spot",
        periods_per_year=252.0,
        allow_short=True,
        strict_dsr=True,
    )
    assert val["stress_passed"] is False
    assert val["critique_code"] == "cost_killed"


def test_causal_regime_attribution_is_strictly_causal_and_detects_narrow():
    # 先涨 100 根（bull），再震荡 80 根（chop），再大跌 100 根（bear）
    rng = np.random.default_rng(123)
    r_bull = rng.normal(0.006, 0.004, size=100)
    r_chop = rng.normal(0.0, 0.004, size=80)
    r_bear = rng.normal(-0.006, 0.004, size=100)
    px_rets = np.concatenate([r_bull, r_chop, r_bear])
    close = 100.0 * np.cumprod(1.0 + px_rets)

    # 1) 严格因果性：修改 t >= 150 的未来收盘价，t < 150 的环境标签必须丝毫不差
    labels_orig = causal_regime_labels(close, lookback=40)
    close_future_shock = close.copy()
    close_future_shock[150:] *= 3.5
    labels_shock = causal_regime_labels(close_future_shock, lookback=40)
    assert labels_orig[:150] == labels_shock[:150]

    # 2) 单一环境偏科检测：只在 bull 大赚，在 bear 稳定大亏，总体仍为正
    strat_rets = np.zeros_like(px_rets)
    for i, tag in enumerate(labels_orig):
        if tag == "bull":
            strat_rets[i] = 0.008
        elif tag == "bear":
            strat_rets[i] = -0.0015 + (0.0005 if i % 2 == 0 else -0.0005)
        else:
            strat_rets[i] = 0.0
    attr = causal_regime_attribution(close, strat_rets, lookback=40, periods_per_year=252.0)
    assert attr["bull"]["bars"] >= 20
    assert attr["bear"]["bars"] >= 20
    assert attr["bear"]["sharpe"] < -0.5
    assert attr["regime_narrow"] is True


def test_evaluate_factor_strict_dsr_enforces_scientific_gates():
    spec = spec_by_id("rsi2_mr")
    base = spec_by_id(BASELINE_ID)
    assert spec is not None and base is not None
    bars = _oscillating_daily_bars(260)

    loose = evaluate_factor(
        spec,
        bars,
        fee_bps=2.0,
        baseline_spec=base,
        sleeve_id="us_equity",
        n_trials=200,
        strict_dsr=False,
    )
    strict = evaluate_factor(
        spec,
        bars,
        fee_bps=2.0,
        baseline_spec=base,
        sleeve_id="us_equity",
        n_trials=200,
        strict_dsr=True,
        dsr_min=0.99,
    )
    # 无论 strict 开关如何，诊断字段都完整存在
    assert "validation" in loose.metrics
    assert "dsr" in loose.metrics
    assert loose.metrics["periods_per_year"] == pytest.approx(252.0)
    assert loose.metrics["allow_short"] is False
    # 严苛模式下附加了统计验证拒绝原因
    if strict.metrics["dsr"] < 0.99:
        assert "overfit_dsr" in strict.reasons
        assert strict.passed is False

    # critique 优先级确定性检查
    c = classify_critique(
        passed=False,
        reasons=["overfit_dsr", "cost_killed", "did_not_beat_incumbent"],
        bars=260,
        strict_dsr=True,
    )
    assert c["critique_code"] == "cost_killed"
    assert "双倍" in c["critique_zh"]
