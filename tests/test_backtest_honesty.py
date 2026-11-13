from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from pulsar.backtest.engine import monthly_returns, run_signal, walk_forward
from pulsar.backtest.planet import evaluate_planet
from pulsar.markets.synthetic import bars_to_arrays, generate_bars
from pulsar.research.rsi.family import signal_from_spec, warmup_bars
from pulsar.research.rsi.formula import public_factor
from pulsar.research.rsi.miner import candidate_universe


def test_gross_exceeds_net_when_fees_and_turnover():
    close = np.linspace(100.0, 120.0, 80)
    signal = np.array([1.0 if i % 2 == 0 else -1.0 for i in range(80)])
    result = run_signal(close, signal, fee_bps=10.0, next_bar=True)
    assert result.equity_gross[-1] > result.equity[-1]
    assert result.cost_drag > 0
    assert result.sharpe_gross != result.sharpe or result.fee_paid > 0


def test_walk_forward_skips_warmup_and_embargo():
    close = np.linspace(100.0, 110.0, 300)
    signal = np.ones(300)
    folds = walk_forward(close, signal, 0.0, folds=3, warmup_bars=20, embargo_bars=1, min_bars=50)
    assert len(folds) == 3
    start0, end0 = folds[0][1], folds[0][2]
    assert start0 == 20
    assert end0 == 100 - 1
    start1 = folds[1][1]
    assert start1 == 100 + 1


def test_volume_signal_is_causal():
    spec = next(s for s in candidate_universe() if s.kind == "rsi_volume")
    bars = generate_bars("BTCUSDT", n=260)
    arrays = bars_to_arrays(bars)
    fn = signal_from_spec(spec)
    first = fn(arrays)
    tweaked = dict(arrays)
    vol = np.asarray(arrays["volume"], dtype=float).copy()
    vol[-1] *= 50.0
    tweaked["volume"] = vol
    second = fn(tweaked)
    np.testing.assert_allclose(first[:-1], second[:-1])


def test_display_python_matches_causal_volume():
    spec = next(s for s in candidate_universe() if s.kind == "rsi_volume")
    pub = public_factor(spec)
    assert "convolve same" not in pub["formula"]
    assert "过去 20 根均量" in pub["rule"]
    assert "moving_average_same" not in pub["python"]
    assert "def moving_average(" in pub["python"]


def test_evaluate_planet_stamps_honesty_and_packet():
    bars = generate_bars("BTCUSDT", n=400)
    report = evaluate_planet(
        ["rsi2_mr"],
        bars,
        5.0,
        "conservative",
        symbol="BTCUSDT",
        sleeve_id="crypto_spot",
        tape="binance_public",
    )
    m = report.metrics
    assert m["wf_kind"] == "slice_diagnostics"
    assert m["holdout_kind"] == "later_period"
    assert m["execution_clock"]["backtest"] == "next_bar_close"
    assert m["execution_clock"]["paper"] == "next_bar_open_plus_costs"
    assert m["look_ahead"] is False
    assert m["signal_causal"] is True
    assert m["purge_bars"] == 14
    assert m["embargo_bars"] == 1
    assert "total_return_gross" in m
    assert "cost_drag" in m
    assert m["monthly_returns"]
    assert m["monthly_net"]
    assert m["gross_return"] == m["total_return_gross"]
    packet = m["packet"]
    assert packet["schema"] == "pulsar.backtest.v1"
    assert packet["live"] is False
    assert packet["placed_fills"] is False
    assert packet["fold_rows"]
    assert packet["monthly_returns"]
    assert "python" not in (packet["factor_legs"][0] if packet["factor_legs"] else {})
    honesty = m["honesty"]
    assert honesty["ok"] is True
    assert honesty["tape"] == "binance_public"
    assert honesty["synthetic"] is False


def test_monthly_returns_group_by_calendar_month():
    start = datetime(2026, 1, 31, tzinfo=timezone.utc)
    stamps = [start + timedelta(days=i) for i in range(5)]
    rets = np.array([0.01, 0.01, 0.0, 0.0, 0.02])
    rows = monthly_returns(stamps, rets)
    months = {row["month"]: row["total_return"] for row in rows}
    assert "2026-01" in months and "2026-02" in months
    assert months["2026-01"] == pytest.approx(0.01)
    assert months["2026-02"] == pytest.approx((1.01 * 1.0 * 1.0 * 1.02) - 1.0)


def test_warmup_volume_and_stoch():
    vol = next(s for s in candidate_universe() if s.kind == "rsi_volume")
    stoch = next(s for s in candidate_universe() if s.kind == "stoch_rsi")
    assert warmup_bars(vol) == 20
    assert warmup_bars(stoch) == 28
