"""模块 B 回归测试：单标的全池分层抽样、离线批量 Alpha 初筛与滚动 ML 批量单标评估。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from pulsar.backtest.cross_sectional import build_panel
from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.ml.rolling_sandbox import run_rolling_ml_sandbox
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime
from pulsar.services.dsl_explore import explore_alpha_dsl, explore_cross_sectional_dsl
from pulsar.services.universe_screen import (
    _vwap_stats_from_bars,
    sample_sleeve_symbols,
    screen_universe_alpha,
)


class _VwapBar(Bar):
    """测试用带可选原生 vwap 字段的 Bar 子类（兼容 Bar 暂未或已有 vwap 属性）。"""

    vwap: float | None = None


def _runtime(tmp_path: Path, name: str = "screen.db"):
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
    volume_level: float = 1_000_000.0,
    with_vwap: str = "none",  # "none" | "native" | "mixed"
) -> list[Bar]:
    t0 = start or datetime(2023, 1, 1, tzinfo=timezone.utc)
    out: list[Bar] = []
    for i, px in enumerate(closes):
        v = float(px)
        h = v * 1.006
        lo = v * 0.994
        vol = float(volume_level) * (1.0 + 0.05 * np.sin(i / 7.0))
        if with_vwap == "native":
            out.append(
                _VwapBar(
                    ts=t0 + step * i,
                    open=v,
                    high=h,
                    low=lo,
                    close=v,
                    volume=vol,
                    vwap=v * 1.0005,
                )
            )
        elif with_vwap == "mixed":
            out.append(
                _VwapBar(
                    ts=t0 + step * i,
                    open=v,
                    high=h,
                    low=lo,
                    close=v,
                    volume=vol,
                    vwap=(v * 1.0005 if i % 2 == 0 else None),
                )
            )
        else:
            out.append(
                Bar(
                    ts=t0 + step * i,
                    open=v,
                    high=h,
                    low=lo,
                    close=v,
                    volume=vol,
                )
            )
    return out


def _build_diverse_universe(
    n_bars: int = 260,
    *,
    seed: int = 2026,
    with_vwap: str = "none",
) -> dict[str, list[Bar]]:
    """构造 18 只特征迥异的美股标的（3x3 流动性×波动率全覆盖，含 3 只关注股 + 15 只非关注股）。"""
    rng = np.random.default_rng(seed)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    # 3x3 = 9 个格子，每格放 2 只标的；仅 SPY / AAPL / NVDA 属于默认美股关注列表
    specs = [
        # (symbol, vol_scale, dollar_vol_level, wave_amp, drift)
        ("SPY", 0.004, 8e8, 0.003, 0.0004),
        ("JNJ", 0.005, 6e8, 0.004, 0.0003),
        ("AAPL", 0.012, 9e8, 0.009, 0.0006),
        ("AMZN", 0.014, 7e8, 0.010, 0.0005),
        ("NVDA", 0.028, 9.5e8, 0.018, 0.0010),
        ("AMD", 0.030, 5.5e8, 0.019, 0.0008),
        ("KO", 0.0045, 9e7, 0.004, 0.0002),
        ("PG", 0.0052, 8e7, 0.004, 0.0002),
        ("JPM", 0.013, 1.1e8, 0.009, 0.0004),
        ("WMT", 0.015, 7.5e7, 0.010, 0.0004),
        ("META", 0.027, 1.2e8, 0.016, 0.0007),
        ("ORCL", 0.031, 6.5e7, 0.017, 0.0006),
        ("CLX", 0.0042, 8e6, 0.003, 0.0001),
        ("GIS", 0.0055, 6e6, 0.004, 0.0001),
        ("XOM", 0.0125, 1.0e7, 0.008, 0.0003),
        ("CVX", 0.0145, 7.0e6, 0.009, 0.0003),
        ("MSTR", 0.029, 1.1e7, 0.018, 0.0005),
        ("COIN", 0.033, 5.5e6, 0.020, 0.0004),
    ]
    t = np.arange(n_bars, dtype=float)
    bars_map: dict[str, list[Bar]] = {}
    for idx, (sym, vol_scale, dollar_vol, wave_amp, drift) in enumerate(specs):
        phase = idx * 0.45
        rets = drift + wave_amp * np.sin(t / 11.0 + phase) + rng.normal(0.0, vol_scale, size=n_bars)
        closes = 100.0 * np.cumprod(1.0 + np.clip(rets, -0.25, 0.25))
        vol_level = dollar_vol / 100.0
        bars_map[sym] = _make_bars(closes, start=start, volume_level=vol_level, with_vwap=with_vwap)
    return bars_map


def test_vwap_stats_helper_and_dsl_explore_vwap_transparency(tmp_path: Path):
    rt = _runtime(tmp_path, "vwap_explore.db")
    t = np.arange(260, dtype=float)
    closes = 100.0 * np.cumprod(1.0 + 0.006 * np.sin(t / 10.0) + 0.0005)

    plain_bars = _make_bars(closes, with_vwap="none")
    native_bars = _make_bars(closes, with_vwap="native")
    mixed_bars = _make_bars(closes, with_vwap="mixed")

    assert _vwap_stats_from_bars(plain_bars) == {
        "vwap_native_ratio": 0.0,
        "vwap_source": "typical_price_fallback",
    }
    assert _vwap_stats_from_bars(native_bars) == {
        "vwap_native_ratio": 1.0,
        "vwap_source": "native",
    }
    mixed_stats = _vwap_stats_from_bars(mixed_bars)
    assert mixed_stats["vwap_source"] == "mixed"
    assert mixed_stats["vwap_native_ratio"] == pytest.approx(0.5)

    # explore_alpha_dsl：首次 + 缓存命中均透出 vwap_source 与 vwap_native_ratio
    res_plain = explore_alpha_dsl(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(close, 20)",
        symbol="AMZN",
        bars=plain_bars,
    )
    assert res_plain["ok"] is True
    assert res_plain["vwap_source"] == "typical_price_fallback"
    assert res_plain["vwap_native_ratio"] == 0.0
    assert res_plain["placed_fills"] is False

    res_plain_hit = explore_alpha_dsl(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(close, 20)",
        symbol="AMZN",
        bars=plain_bars,
    )
    assert res_plain_hit["ok"] is True and res_plain_hit["cache_hit"] is True
    assert res_plain_hit["vwap_source"] == "typical_price_fallback"
    assert res_plain_hit["vwap_native_ratio"] == 0.0

    res_native = explore_alpha_dsl(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(vwap, 20)",
        symbol="JPM",
        bars=native_bars,
    )
    assert res_native["ok"] is True
    assert res_native["vwap_source"] == "native"
    assert res_native["vwap_native_ratio"] == 1.0

    # explore_cross_sectional_dsl：透出 vwap_source 与 vwap_native_ratio（兼容面板自带字段与 bars_by_symbol）
    uni_native = {k: v for k, v in list(_build_diverse_universe(160, with_vwap="native").items())[:6]}
    cs_res = explore_cross_sectional_dsl(
        rt,
        sleeve_id="us_equity",
        expr="cs_rank(ts_pct_change(vwap, 10))",
        bars_by_symbol=uni_native,
    )
    assert cs_res["ok"] is True
    assert cs_res["vwap_source"] == "native"
    assert cs_res["vwap_native_ratio"] == 1.0

    cs_hit = explore_cross_sectional_dsl(
        rt,
        sleeve_id="us_equity",
        expr="cs_rank(ts_pct_change(vwap, 10))",
        bars_by_symbol=uni_native,
    )
    assert cs_hit["ok"] is True and cs_hit["cache_hit"] is True
    assert cs_hit["vwap_source"] == "native"
    assert cs_hit["vwap_native_ratio"] == 1.0

    # 若 MarketPanel 带 vwap_native_ratio 属性也能直接识别
    base_panel = build_panel(uni_native, sleeve_id="us_equity", timeframe="1d")
    wrapped_panel = SimpleNamespace(
        timestamps=base_panel.timestamps,
        symbols=base_panel.symbols,
        arrays=base_panel.arrays,
        tradable_mask=base_panel.tradable_mask,
        sleeve_id=base_panel.sleeve_id,
        timeframe=base_panel.timeframe,
        periods_per_year=base_panel.periods_per_year,
        as_of=base_panel.as_of,
        vwap_native_ratio=0.75,
        vwap_source="mixed",
    )
    cs_panel_res = explore_cross_sectional_dsl(
        rt,
        sleeve_id="us_equity",
        expr="cs_rank(ts_pct_change(close, 5))",
        panel=wrapped_panel,  # type: ignore[arg-type]
    )
    assert cs_panel_res["ok"] is True
    assert cs_panel_res["vwap_source"] == "mixed"
    assert cs_panel_res["vwap_native_ratio"] == pytest.approx(0.75)


def test_sample_sleeve_symbols_stratified_deterministic_watchlist_and_as_of(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    rt = _runtime(tmp_path, "sample.db")
    bars_map = _build_diverse_universe(n_bars=260, seed=11)
    # 加一只历史过短的标的，验证 min_bars 过滤
    bars_map["SHORT"] = bars_map["AMZN"][:80]

    # 1) 确定性 3x3 分层抽样：相同输入 100% 一致，覆盖所有 3 个波动率桶与 3 个流动性桶，包含大量非关注股
    s1 = sample_sleeve_symbols(rt, "us_equity", sample_size=9, mode="stratified", bars_by_symbol=bars_map)
    s2 = sample_sleeve_symbols(rt, "us_equity", sample_size=9, mode="stratified", bars_by_symbol=bars_map)
    assert s1["ok"] is True
    assert s1["universe_total_n"] == 18  # SHORT 被 min_bars=120 过滤
    assert s1["selected_n"] == 9
    assert s1["symbols"] == s2["symbols"]
    assert s1["items"] == s2["items"]
    assert "SHORT" not in s1["symbols"]
    assert s1["non_watchlist_n"] >= 6
    assert {item["vol_bucket"] for item in s1["items"]} == {"low", "mid", "high"}
    assert {item["liq_bucket"] for item in s1["items"]} == {"low", "mid", "high"}

    # 2) exclude_watchlist=True 彻底剔除关注股
    s_no_wl = sample_sleeve_symbols(
        rt,
        "us_equity",
        sample_size=12,
        mode="stratified",
        exclude_watchlist=True,
        bars_by_symbol=bars_map,
    )
    assert s_no_wl["ok"] is True
    assert s_no_wl["watchlist_fallback"] is False
    assert s_no_wl["watchlist_n"] == 0
    assert s_no_wl["non_watchlist_n"] == 12
    assert all(not item["in_watchlist"] for item in s_no_wl["items"])
    assert not ({"SPY", "AAPL", "NVDA"} & set(s_no_wl["symbols"]))

    # 若池子里只有关注股，exclude_watchlist=True 优雅回落并标记 watchlist_fallback=True
    wl_only = {k: bars_map[k] for k in ("SPY", "AAPL", "NVDA")}
    s_fb = sample_sleeve_symbols(
        rt,
        "us_equity",
        sample_size=3,
        exclude_watchlist=True,
        bars_by_symbol=wl_only,
    )
    assert s_fb["ok"] is True
    assert s_fb["watchlist_fallback"] is True
    assert s_fb["selected_n"] == 3

    # 3) mode="symbols" 去重保序，mode="all" 尊重 max_all 并标注 truncated
    s_syms = sample_sleeve_symbols(
        rt,
        "us_equity",
        mode="symbols",
        symbols=["jpm", "AMZN", "JPM", "KO", "MISSING"],
        bars_by_symbol=bars_map,
    )
    assert s_syms["ok"] is True
    assert s_syms["symbols"] == ["JPM", "AMZN", "KO"]

    s_all_cap = sample_sleeve_symbols(
        rt,
        "us_equity",
        mode="all",
        max_all=10,
        bars_by_symbol=bars_map,
    )
    assert s_all_cap["ok"] is True
    assert s_all_cap["selected_n"] == 10
    assert s_all_cap["truncated"] is True

    # 4) as_of 严格截断无前视泄露：篡改 as_of 之后所有 K 线对抽样与分桶零影响
    cutoff_dt = bars_map["AMZN"][179].ts
    cutoff_iso = cutoff_dt.date().isoformat()
    mutated: dict[str, list[Bar]] = {}
    for sym, seq in bars_map.items():
        if sym == "SHORT":
            continue
        out_seq: list[Bar] = []
        for bar in seq:
            if bar.ts > cutoff_dt:
                out_seq.append(
                    Bar(
                        ts=bar.ts,
                        open=bar.open * 99.0,
                        high=bar.high * 120.0,
                        low=bar.low * 50.0,
                        close=bar.close * 99.0,
                        volume=bar.volume * 500.0,
                    )
                )
            else:
                out_seq.append(bar)
        mutated[sym] = out_seq

    a_orig = sample_sleeve_symbols(rt, "us_equity", as_of=cutoff_iso, sample_size=12, bars_by_symbol=bars_map)
    a_mut = sample_sleeve_symbols(rt, "us_equity", as_of=cutoff_iso, sample_size=12, bars_by_symbol=mutated)
    assert a_orig["ok"] is True and a_mut["ok"] is True
    assert a_orig["symbols"] == a_mut["symbols"]
    assert a_orig["items"] == a_mut["items"]
    for sym, seq in a_orig["bars_by_symbol"].items():
        assert all(bar.ts <= cutoff_dt.replace(hour=23, minute=59, second=59) for bar in seq)
        assert len(seq) == 180

    # 5) 本地 TapeStore + us_equity PIT 成员表过滤（剔除在 as_of 当日不在成员池中的标的）
    store = TapeStore(tmp_path, "ibkr_equity")
    for sym in ("SPY", "AMZN", "JPM", "XOM"):
        store.save(sym, "1d", bars_map[sym], tape="ibkr")

    monkeypatch.setattr(
        "pulsar.services.universe_screen.build_pit_membership_map",
        lambda sleeve_id, symbols, days, data_dir=None: {days[0]: {"SPY", "AMZN", "JPM"}},
    )
    pit_res = sample_sleeve_symbols(rt, "us_equity", as_of=cutoff_iso, sample_size=10)
    assert pit_res["ok"] is True
    assert pit_res["pit_filtered_n"] == 1
    assert "XOM" not in pit_res["symbols"]
    assert set(pit_res["symbols"]) == {"SPY", "AMZN", "JPM"}


def test_screen_universe_alpha_batch_metrics_buckets_vwap_and_guardrails(tmp_path: Path):
    rt = _runtime(tmp_path, "universe_alpha.db")
    bars_plain = _build_diverse_universe(n_bars=260, seed=42, with_vwap="none")
    bars_native = _build_diverse_universe(n_bars=260, seed=42, with_vwap="native")

    # 1) 完整离线批量单标的初筛
    before_failures = len(rt.db.recent_memories("us_equity", 500))
    res = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(ts_pct_change(close, 5), 20)",
        hypothesis="短期动量标准化在多波动率与多流动性美股中的普适性检验",
        sample_size=12,
        mode="stratified",
        exclude_watchlist=False,
        bars_by_symbol=bars_plain,
    )
    assert res["ok"] is True
    assert res["placed_fills"] is False
    assert res["live_enabled"] is False
    assert res["sleeve_id"] == "us_equity"
    assert res["universe_total_n"] == 18
    assert res["tested_n"] == 12
    assert res["failed_n"] == 0
    assert res["watchlist_n"] + res["non_watchlist_n"] == 12
    assert res["non_watchlist_n"] >= 9
    assert res["vwap_source"] == "typical_price_fallback"
    assert res["vwap_native_ratio"] == 0.0

    # 不逐只污染失败记忆表
    after_failures = len(rt.db.recent_memories("us_equity", 500))
    assert after_failures == before_failures

    # 分布指标完整且分位数单调
    summary = res["summary"]
    for key in (
        "positive_sharpe_n",
        "positive_sharpe_ratio",
        "beat_incumbent_n",
        "beat_incumbent_ratio",
        "median_sharpe",
        "p25_sharpe",
        "p75_sharpe",
        "median_net_return",
        "median_max_drawdown",
    ):
        assert key in summary
    assert summary["p25_sharpe"] <= summary["median_sharpe"] <= summary["p75_sharpe"]
    assert 0.0 <= summary["positive_sharpe_ratio"] <= 1.0
    assert 0.0 <= summary["beat_incumbent_ratio"] <= 1.0

    # 按波动率与流动性分组完整，计数总和等于 tested_n
    for group_key in ("by_volatility", "by_liquidity"):
        grp = res[group_key]
        assert set(grp.keys()) == {"low", "mid", "high"}
        assert sum(grp[b]["n"] for b in ("low", "mid", "high")) == 12
        for b in ("low", "mid", "high"):
            assert grp[b]["n"] > 0
            assert grp[b]["median_sharpe"] is not None
            assert 0.0 <= grp[b]["positive_sharpe_ratio"] <= 1.0

    # Top 5 / Bottom 5 榜单结构与排序正确
    top = res["top_symbols"]
    bottom = res["bottom_symbols"]
    assert len(top) == 5 and len(bottom) == 5
    assert [r["sharpe"] for r in top] == sorted([r["sharpe"] for r in top], reverse=True)
    assert [r["sharpe"] for r in bottom] == sorted([r["sharpe"] for r in bottom])
    assert top[0]["sharpe"] >= bottom[0]["sharpe"]
    for row in top + bottom:
        for col in (
            "symbol",
            "sharpe",
            "net_return",
            "max_drawdown",
            "trades",
            "beat_incumbent",
            "in_watchlist",
            "vol_bucket",
            "liq_bucket",
        ):
            assert col in row

    # 2) 原生 VWAP 口径报告为 native (1.0)
    res_native = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(vwap / close - 1.0, 20)",
        sample_size=9,
        exclude_watchlist=True,
        bars_by_symbol=bars_native,
    )
    assert res_native["ok"] is True
    assert res_native["watchlist_n"] == 0
    assert res_native["non_watchlist_n"] == 9
    assert res_native["vwap_source"] == "native"
    assert res_native["vwap_native_ratio"] == 1.0

    # 3) 非法未来函数 / 未知算子 / 横截面算子均被拒绝且绝不下单
    bad_future = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="ts_delay(close, -1)",
        bars_by_symbol=bars_plain,
    )
    assert bad_future["ok"] is False
    assert bad_future["placed_fills"] is False

    bad_func = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="future_return(close, 5)",
        bars_by_symbol=bars_plain,
    )
    assert bad_func["ok"] is False
    assert bad_func["placed_fills"] is False

    bad_cs = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="cs_rank(close)",
        bars_by_symbol=bars_plain,
    )
    assert bad_cs["ok"] is False
    assert bad_cs["reason"] == "cs_requires_panel"
    assert bad_cs["placed_fills"] is False


def test_rolling_ml_single_batch_and_backward_compatibility(tmp_path: Path):
    rt = _runtime(tmp_path, "ml_batch.db")
    bars_map = _build_diverse_universe(n_bars=260, seed=99, with_vwap="native")
    features = [
        "ts_pct_change(close, 5)",
        "ts_zscore(close, 20)",
        "ts_std(ts_pct_change(close, 1), 15)",
    ]

    # 1) eval_mode="single" + sample_size=6 + exclude_watchlist=True -> single_batch 跳出关注股
    batch_res = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=features,
        model_type="ridge",
        eval_mode="single",
        hypothesis="多只非关注股单标的滚动 Ridge 泛化检验",
        sample_size=6,
        exclude_watchlist=True,
        bars_by_symbol=bars_map,
    )
    assert batch_res["ok"] is True
    assert batch_res["eval_mode"] == "single_batch"
    assert batch_res["tested_n"] == 6
    assert batch_res["failed_n"] == 0
    assert batch_res["watchlist_n"] == 0
    assert batch_res["non_watchlist_n"] == 6
    assert batch_res["vwap_source"] == "native"
    assert batch_res["vwap_native_ratio"] == 1.0
    assert batch_res["placed_fills"] is False
    assert batch_res["live_enabled"] is False
    assert len(batch_res["per_symbol"]) == 6
    assert len(batch_res["top_symbols"]) == 5
    for key in (
        "median_sharpe",
        "median_net_return",
        "median_rank_ic_oos",
        "stress_2x_passed_n",
    ):
        assert key in batch_res["summary"]

    # 2) eval_mode="single" + symbols=[...] 指定多只非关注标的
    target_syms = ["AMZN", "JPM", "XOM", "KO"]
    sym_batch = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=features,
        model_type="ridge",
        eval_mode="single",
        symbols=target_syms,
        bars_by_symbol=bars_map,
    )
    assert sym_batch["ok"] is True
    assert sym_batch["eval_mode"] == "single_batch"
    assert sym_batch["tested_n"] == 4
    assert {row["symbol"] for row in sym_batch["per_symbol"]} == set(target_syms)
    assert sym_batch["non_watchlist_n"] == 4

    # 3) symbol="auto_sample" 且 sample_size 超过 12 时上限夹紧到 12
    clamped = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=features,
        model_type="ridge",
        eval_mode="single",
        symbol="auto_sample",
        sample_size=25,
        bars_by_symbol=bars_map,
    )
    assert clamped["ok"] is True
    assert clamped["eval_mode"] == "single_batch"
    assert clamped["tested_n"] == 12

    # 4) 原有单只 symbol 与 cross_sectional 行为 100% 向后兼容并透出 vwap 口径
    single_res = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=features,
        model_type="ridge",
        eval_mode="single",
        symbol="AMZN",
        bars=bars_map["AMZN"],
    )
    assert single_res["ok"] is True
    assert single_res["eval_mode"] == "ml_single"
    assert single_res["symbol"] == "AMZN"
    assert single_res["vwap_source"] == "native"
    assert single_res["vwap_native_ratio"] == 1.0
    assert single_res["placed_fills"] is False

    # 单标缓存命中同样透出 vwap 口径
    single_hit = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=features,
        model_type="ridge",
        eval_mode="single",
        symbol="AMZN",
        bars=bars_map["AMZN"],
    )
    assert single_hit["ok"] is True and single_hit["cache_hit"] is True
    assert single_hit["vwap_source"] == "native"
    assert single_hit["vwap_native_ratio"] == 1.0

    # 横截面模式 100% 保持兼容并透出 vwap 口径
    cs_bars = {k: bars_map[k] for k in ("SPY", "AMZN", "JPM", "XOM", "WMT", "KO")}
    cs_ml = run_rolling_ml_sandbox(
        rt,
        sleeve_id="us_equity",
        feature_exprs=["cs_rank(ts_pct_change(close, 5))", "cs_rank(ts_zscore(close, 20))"],
        model_type="ridge",
        eval_mode="cross_sectional",
        bars_by_symbol=cs_bars,
    )
    assert cs_ml["ok"] is True
    assert cs_ml["eval_mode"] == "ml_cross_sectional"
    assert cs_ml["vwap_source"] == "native"
    assert cs_ml["vwap_native_ratio"] == 1.0
    assert cs_ml["placed_fills"] is False
