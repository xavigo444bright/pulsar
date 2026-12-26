"""模块 C：斯普特尼克原生 VWAP / 成交额字段扩展与数据自检回补能力测试。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from typer.testing import CliRunner

from pulsar.backtest.cross_sectional import build_panel
from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.datawarehouse.facade import sleeve_vwap_coverage, tape_coverage, warehouse_page
from pulsar.datawarehouse.maintenance import audit_warehouse, backfill_vwap
from pulsar.markets.quote_stream import _ibkr_bar, parse_binance_kline_event
from pulsar.markets.remote import _parse_ibkr_ts, fetch_ibkr_bars, parse_binance_klines
from pulsar.markets.synthetic import bars_to_arrays, positive_finite_float, vwap_coverage_summary
from pulsar.markets.tapes import TapeStore, merge_bars
from pulsar.ports.market import Bar


def _hourly_bars(
    start: datetime,
    n: int,
    *,
    base: float = 100.0,
    with_vwap: bool = False,
    vwap_offset: float = 0.25,
) -> list[Bar]:
    out: list[Bar] = []
    for i in range(n):
        px = base + i
        vol = 10.0 + i
        vwap = (px + vwap_offset) if with_vwap else None
        turnover = (vwap * vol) if vwap is not None else None
        out.append(
            Bar(
                ts=start + timedelta(hours=i),
                open=px,
                high=px + 2.0,
                low=px - 1.0,
                close=px + 0.5,
                volume=vol,
                vwap=vwap,
                turnover=turnover,
            )
        )
    return out


def _daily_bars(
    start: date,
    n: int,
    *,
    base: float = 500.0,
    with_vwap: bool = False,
    vwap_offset: float = 0.4,
) -> list[Bar]:
    out: list[Bar] = []
    cur = start
    idx = 0
    while len(out) < n:
        if cur.weekday() < 5:
            px = base + idx
            vol = 1000.0 + idx * 10.0
            vwap = (px + vwap_offset) if with_vwap else None
            turnover = (vwap * vol) if vwap is not None else None
            out.append(
                Bar(
                    ts=datetime(cur.year, cur.month, cur.day, tzinfo=timezone.utc),
                    open=px,
                    high=px + 3.0,
                    low=px - 2.0,
                    close=px + 1.0,
                    volume=vol,
                    vwap=vwap,
                    turnover=turnover,
                )
            )
            idx += 1
        cur += timedelta(days=1)
    return out


def test_bar_schema_compat_and_extractors(tmp_path: Path):
    # 0) 单一权威正有限浮点校验：严格排除 bool / None / 非正 / 非有限
    assert positive_finite_float(12.5) == pytest.approx(12.5)
    assert positive_finite_float("3.14") == pytest.approx(3.14)
    for bad in (None, True, False, 0, 0.0, -5.0, float("nan"), float("inf"), float("-inf"), "abc"):
        assert positive_finite_float(bad) is None

    # 1) 旧版 6 字段 JSON 与新版 8 字段 JSON 双向兼容
    ts_str = "2026-12-01T00:00:00+00:00"
    old_bar = Bar.model_validate(
        {
            "ts": ts_str,
            "open": 100.0,
            "high": 105.0,
            "low": 98.0,
            "close": 102.0,
            "volume": 50.0,
        }
    )
    assert old_bar.vwap is None
    assert old_bar.turnover is None

    new_bar = Bar.model_validate(
        {
            "ts": ts_str,
            "open": 100.0,
            "high": 105.0,
            "low": 98.0,
            "close": 102.0,
            "volume": 50.0,
            "vwap": 101.5,
            "turnover": 5075.0,
        }
    )
    assert new_bar.vwap == pytest.approx(101.5)
    assert new_bar.turnover == pytest.approx(5075.0)

    # TapeStore.save 缺省时不输出多余 None 键，有值时完整落盘
    store = TapeStore(tmp_path, "binance_spot")
    store.save("BTCUSDT", "1h", [old_bar], "binance_public")
    raw_old = json.loads((tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1h.json").read_text(encoding="utf-8"))
    assert "vwap" not in raw_old["bars"][0]
    assert "turnover" not in raw_old["bars"][0]

    store.save("BTCUSDT", "1h", [new_bar], "binance_public")
    raw_new = json.loads((tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1h.json").read_text(encoding="utf-8"))
    assert raw_new["bars"][0]["vwap"] == pytest.approx(101.5)
    assert raw_new["bars"][0]["turnover"] == pytest.approx(5075.0)

    # 2) parse_binance_klines 正常提取、零成交量防护、缺少 row[7] 防护
    t0_ms = int(datetime(2026, 12, 1, 0, tzinfo=timezone.utc).timestamp() * 1000)
    rows = [
        [t0_ms, "100", "105", "98", "102", "20", t0_ms + 3599_000, "2050.0"],
        [t0_ms + 3600_000, "102", "104", "101", "103", "0", t0_ms + 7199_000, "500.0"],
        [t0_ms + 7200_000, "103", "106", "100", "105", "10"],  # 无 row[7]
        [t0_ms + 10800_000, "105", "107", "104", "106", "10", t0_ms + 14399_000, "-100.0"],
    ]
    parsed = parse_binance_klines(rows)
    assert len(parsed) == 4
    assert parsed[0].turnover == pytest.approx(2050.0)
    assert parsed[0].vwap == pytest.approx(102.5)
    assert parsed[1].turnover == pytest.approx(500.0)
    assert parsed[1].vwap is None  # 零成交量绝不编价
    assert parsed[2].turnover is None and parsed[2].vwap is None
    assert parsed[3].turnover is None and parsed[3].vwap is None

    # Binance WebSocket 事件同样安全提取 q -> turnover / vwap
    ws_ev = {
        "k": {
            "x": True,
            "s": "BTCUSDT",
            "t": t0_ms,
            "o": "100",
            "h": "105",
            "l": "98",
            "c": "102",
            "v": "20",
            "q": "2040.0",
        }
    }
    parsed_ws = parse_binance_kline_event(ws_ev)
    assert parsed_ws is not None
    assert parsed_ws[1].vwap == pytest.approx(102.0)
    assert parsed_ws[1].turnover == pytest.approx(2040.0)

    # 3) fetch_ibkr_bars 与 quote_stream._ibkr_bar 提取 item.average（含缺 average / 零成交量防护）
    class FakeIB:
        def qualifyContracts(self, contract):
            return [SimpleNamespace(symbol="SPY", primaryExchange="ARCA", conId=756733)]

        def reqHistoricalData(self, *_args, **_kwargs):
            return [
                SimpleNamespace(
                    date="20261201",
                    open=500.0,
                    high=505.0,
                    low=498.0,
                    close=502.0,
                    volume=1000.0,
                    average=501.25,
                ),
                SimpleNamespace(
                    date="20261202",
                    open=502.0,
                    high=506.0,
                    low=500.0,
                    close=504.0,
                    volume=0.0,
                    average=503.5,
                ),
                SimpleNamespace(
                    date="20261203",
                    open=504.0,
                    high=508.0,
                    low=501.0,
                    close=506.0,
                    volume=500.0,
                    # 刻意不带 average 属性
                ),
                SimpleNamespace(
                    date="20261204",
                    open=506.0,
                    high=509.0,
                    low=503.0,
                    close=507.0,
                    volume=800.0,
                    average=0.0,
                ),
            ]

        def disconnect(self):
            pass

    ib_bars = fetch_ibkr_bars(
        "SPY",
        "us_equity",
        "127.0.0.1",
        7497,
        1,
        timeframe="1d",
        limit=10,
        ib=FakeIB(),
    )
    assert len(ib_bars) == 4
    assert ib_bars[0].vwap == pytest.approx(501.25)
    assert ib_bars[0].turnover == pytest.approx(501_250.0)
    assert ib_bars[1].vwap == pytest.approx(503.5)
    assert ib_bars[1].turnover is None  # volume=0 时不编成交额
    assert ib_bars[2].vwap is None and ib_bars[2].turnover is None
    assert ib_bars[3].vwap is None and ib_bars[3].turnover is None

    # quote_stream._ibkr_bar 兼容带 average 与不带 average 的对象
    dummy_util = SimpleNamespace(parseIBDatetime=lambda s: datetime.strptime(s, "%Y%m%d"))
    stream_with_avg = _ibkr_bar(
        SimpleNamespace(date="20261201", open=10, high=12, low=9, close=11, volume=20, average=10.8),
        dummy_util,
        _parse_ibkr_ts,
    )
    assert stream_with_avg.vwap == pytest.approx(10.8)
    assert stream_with_avg.turnover == pytest.approx(216.0)
    stream_no_avg = _ibkr_bar(
        SimpleNamespace(date="20261202", open=11, high=13, low=10, close=12, volume=20),
        dummy_util,
        _parse_ibkr_ts,
    )
    assert stream_no_avg.vwap is None and stream_no_avg.turnover is None


def test_merge_bars_heals_missing_vwap_without_mutating_ohlcv_or_overwriting_native():
    t0 = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(hours=1)
    t2 = t0 + timedelta(hours=2)

    existing = [
        # 缺 vwap 和 turnover
        Bar(ts=t0, open=100.0, high=105.0, low=99.0, close=102.0, volume=10.0),
        # 已有原生 vwap，缺 turnover
        Bar(ts=t1, open=102.0, high=106.0, low=101.0, close=104.0, volume=20.0, vwap=103.3),
    ]
    incoming = [
        # OHLCV 刻意不同，用来验证 merge_bars 绝不篡改已有 OHLCV
        Bar(ts=t0, open=999.0, high=999.0, low=1.0, close=999.0, volume=999.0, vwap=101.7, turnover=1017.0),
        # 试图覆盖已有 vwap=103.3，应被拒绝；仅补齐缺失的 turnover
        Bar(ts=t1, open=888.0, high=888.0, low=1.0, close=888.0, volume=888.0, vwap=777.0, turnover=2066.0),
        # 新时间戳直接追加
        Bar(ts=t2, open=104.0, high=108.0, low=103.0, close=107.0, volume=30.0, vwap=105.5, turnover=3165.0),
    ]

    merged = merge_bars(existing, incoming)
    assert len(merged) == 3

    # t0：保留旧 OHLCV，补全 vwap 和 turnover
    assert merged[0].open == 100.0
    assert merged[0].high == 105.0
    assert merged[0].low == 99.0
    assert merged[0].close == 102.0
    assert merged[0].volume == 10.0
    assert merged[0].vwap == pytest.approx(101.7)
    assert merged[0].turnover == pytest.approx(1017.0)

    # t1：保留旧 OHLCV 和已有原生 vwap=103.3，仅补全缺失的 turnover
    assert merged[1].open == 102.0
    assert merged[1].close == 104.0
    assert merged[1].vwap == pytest.approx(103.3)
    assert merged[1].turnover == pytest.approx(2066.0)

    # t2：新追加完整保留
    assert merged[2].vwap == pytest.approx(105.5)
    assert merged[2].turnover == pytest.approx(3165.0)


def test_bars_to_arrays_and_build_panel_vwap_priority_and_coverage():
    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
    bars_mixed = [
        Bar(ts=t0, open=10.0, high=12.0, low=9.0, close=11.0, volume=100.0, vwap=11.75),
        Bar(ts=t0 + timedelta(days=1), open=11.0, high=15.0, low=9.0, close=12.0, volume=100.0, vwap=None),
        Bar(ts=t0 + timedelta(days=2), open=12.0, high=18.0, low=12.0, close=15.0, volume=100.0, vwap=-1.0),
        Bar(ts=t0 + timedelta(days=3), open=15.0, high=20.0, low=14.0, close=17.0, volume=100.0, vwap=float("nan")),
    ]
    cov_mixed = vwap_coverage_summary(bars_mixed)
    assert cov_mixed == {
        "total_bars": 4,
        "native_bars": 1,
        "vwap_native_ratio": 0.25,
        "vwap_source": "mixed",
    }
    assert vwap_coverage_summary([]) == {
        "total_bars": 0,
        "native_bars": 0,
        "vwap_native_ratio": 0.0,
        "vwap_source": "typical_price_fallback",
    }

    arrs = bars_to_arrays(bars_mixed)
    assert "vwap" in arrs
    assert np.all(np.isfinite(arrs["vwap"]))
    assert arrs["vwap"][0] == pytest.approx(11.75)  # 原生优先
    assert arrs["vwap"][1] == pytest.approx((15.0 + 9.0 + 12.0) / 3.0)  # None 回退
    assert arrs["vwap"][2] == pytest.approx((18.0 + 12.0 + 15.0) / 3.0)  # 非正回退
    assert arrs["vwap"][3] == pytest.approx((20.0 + 14.0 + 17.0) / 3.0)  # NaN 回退

    # build_panel：全原生、混合、全回退三种场景
    a_native = [
        Bar(ts=t0 + timedelta(days=i), open=100.0, high=106.0, low=98.0, close=102.0, volume=10.0, vwap=103.2)
        for i in range(4)
    ]
    b_fallback = [
        Bar(ts=t0 + timedelta(days=i), open=200.0, high=210.0, low=195.0, close=204.0, volume=10.0)
        for i in range(4)
    ]

    panel_native = build_panel({"AAA": a_native}, sleeve_id="us_equity", timeframe="1d")
    assert panel_native.vwap_native_ratio == 1.0
    assert panel_native.vwap_source == "native"
    np.testing.assert_allclose(panel_native.arrays["vwap"][:, 0], 103.2)

    panel_fallback = build_panel({"BBB": b_fallback}, sleeve_id="us_equity", timeframe="1d")
    assert panel_fallback.vwap_native_ratio == 0.0
    assert panel_fallback.vwap_source == "typical_price_fallback"
    np.testing.assert_allclose(panel_fallback.arrays["vwap"][:, 0], (210.0 + 195.0 + 204.0) / 3.0)

    panel_mixed = build_panel({"AAA": a_native, "BBB": b_fallback}, sleeve_id="us_equity", timeframe="1d")
    assert panel_mixed.vwap_native_ratio == 0.5
    assert panel_mixed.vwap_source == "mixed"
    np.testing.assert_allclose(panel_mixed.arrays["vwap"][:, 0], 103.2)
    np.testing.assert_allclose(panel_mixed.arrays["vwap"][:, 1], (210.0 + 195.0 + 204.0) / 3.0)

    # tradable_symbols_by_ts 屏蔽掉 BBB 后，仅剩可交易的 AAA -> 覆盖率应为 1.0 / native
    tradable_only_a = {(t0 + timedelta(days=i)).date().isoformat(): {"AAA"} for i in range(4)}
    panel_pit = build_panel(
        {"AAA": a_native, "BBB": b_fallback},
        sleeve_id="us_equity",
        timeframe="1d",
        tradable_symbols_by_ts=tradable_only_a,
    )
    assert panel_pit.vwap_native_ratio == 1.0
    assert panel_pit.vwap_source == "native"


def test_facade_and_audit_expose_vwap_coverage(tmp_path: Path):
    # BTCUSDT：全原生 VWAP；SPY + AAPL：一半原生一半缺失 -> mixed；MES：全缺失 -> fallback
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hourly_bars(datetime(2026, 12, 1, 0, tzinfo=timezone.utc), 5, with_vwap=True),
        "binance_public",
    )
    eq_store = TapeStore(tmp_path, "ibkr_equity")
    eq_store.save("SPY", "1d", _daily_bars(date(2026, 12, 1), 4, with_vwap=True), "ibkr")
    eq_store.save("AAPL", "1d", _daily_bars(date(2026, 12, 1), 4, with_vwap=False), "ibkr")
    TapeStore(tmp_path, "ibkr_futures").save(
        "MES",
        "1d",
        _daily_bars(date(2026, 12, 1), 3, with_vwap=False),
        "ibkr",
    )

    btc_cov = sleeve_vwap_coverage(tmp_path, "crypto_spot")
    assert btc_cov == {
        "sleeve_id": "crypto_spot",
        "inspected_symbols": 1,
        "total_bars": 5,
        "native_bars": 5,
        "vwap_native_ratio": 1.0,
        "vwap_source": "native",
    }

    eq_cov = sleeve_vwap_coverage(tmp_path, "us_equity")
    assert eq_cov["inspected_symbols"] == 2
    assert eq_cov["total_bars"] == 8
    assert eq_cov["native_bars"] == 4
    assert eq_cov["vwap_native_ratio"] == 0.5
    assert eq_cov["vwap_source"] == "mixed"

    # sample_limit=1 时优先包含主品种 SPY，避免慢 IO
    eq_sampled = sleeve_vwap_coverage(tmp_path, "us_equity", sample_limit=1)
    assert eq_sampled["inspected_symbols"] == 1
    assert eq_sampled["vwap_source"] == "native"

    tc = tape_coverage("us_equity", data_dir=tmp_path)
    assert tc["vwap_coverage"] == eq_cov

    page = warehouse_page(data_dir=tmp_path)
    page_by_sleeve = {row["sleeve_id"]: row for row in page["sleeves"]}
    assert page_by_sleeve["crypto_spot"]["vwap_coverage"]["vwap_source"] == "native"
    assert page_by_sleeve["us_equity"]["vwap_coverage"]["vwap_source"] == "mixed"
    assert page_by_sleeve["us_future"]["vwap_coverage"]["vwap_source"] == "typical_price_fallback"

    audit = audit_warehouse(tmp_path)
    audit_by_sleeve = {row["sleeve_id"]: row for row in audit["sleeves"]}
    assert audit_by_sleeve["crypto_spot"]["vwap_needs_backfill"] is False
    assert audit_by_sleeve["crypto_spot"]["vwap_status"] == "complete"
    assert audit_by_sleeve["us_equity"]["vwap_needs_backfill"] is True
    assert audit_by_sleeve["us_equity"]["vwap_status"] == "needs_backfill"
    assert audit_by_sleeve["us_future"]["vwap_needs_backfill"] is True
    assert set(audit["vwap_needs_backfill_sleeves"]) == {"us_equity", "us_future"}


def test_backfill_vwap_crypto_equity_skip_complete_and_graceful_errors(tmp_path: Path, monkeypatch):
    t0 = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    btc_raw = _hourly_bars(t0, 4, base=90_000.0, with_vwap=False)
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", btc_raw, "binance_public")

    spy_raw = _daily_bars(date(2026, 12, 1), 4, base=600.0, with_vwap=False)
    qqq_complete = _daily_bars(date(2026, 12, 1), 4, base=500.0, with_vwap=True)
    msft_fail = _daily_bars(date(2026, 12, 1), 4, base=420.0, with_vwap=False)
    eq_store = TapeStore(tmp_path, "ibkr_equity")
    eq_store.save("SPY", "1d", spy_raw, "ibkr")
    eq_store.save("QQQ", "1d", qqq_complete, "ibkr")
    eq_store.save("MSFT", "1d", msft_fail, "ibkr")

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_live=False,
        ibkr_enabled=False,
        pulsar_remote_tape=False,
    )

    # 1) 回补 crypto_spot（BTCUSDT）：仅补全原生 VWAP / 成交额，不改 OHLCV
    fetched_crypto: list[str] = []

    def fake_crypto_fetch(symbol, **kwargs):
        fetched_crypto.append(symbol)
        # 故意把 OHLCV 写错，校验不会覆盖本地已有 OHLCV
        return [
            Bar(
                ts=b.ts,
                open=1.0,
                high=2.0,
                low=0.5,
                close=1.5,
                volume=1.0,
                vwap=b.close + 0.11,
                turnover=(b.close + 0.11) * b.volume,
            )
            for b in btc_raw
        ]

    btc_res = backfill_vwap(
        tmp_path,
        settings,
        sleeve_id="crypto_spot",
        fetch_bars=fake_crypto_fetch,
    )
    assert btc_res["ok"] is True
    assert btc_res["live_enabled"] is False
    assert btc_res["promoted"] is False
    assert btc_res["paper_fills"] == []
    assert fetched_crypto == ["BTCUSDT"]
    assert btc_res["before_coverage"]["vwap_native_ratio"] == 0.0
    assert btc_res["after_coverage"]["vwap_native_ratio"] == 1.0
    assert btc_res["after_coverage"]["vwap_source"] == "native"
    assert btc_res["updated_n"] == 1
    assert btc_res["updated"][0]["filled_bars"] == 4

    reloaded_btc = TapeStore(tmp_path, "binance_spot").load("BTCUSDT", "1h")["bars"]
    for orig, after in zip(btc_raw, reloaded_btc, strict=True):
        assert after.open == orig.open
        assert after.high == orig.high
        assert after.low == orig.low
        assert after.close == orig.close
        assert after.volume == orig.volume
        assert after.vwap == pytest.approx(orig.close + 0.11)
        assert after.turnover == pytest.approx((orig.close + 0.11) * orig.volume)

    # 2) 回补 us_equity：SPY 成功补全、QQQ 已满 100% 自动跳过不拉取、MSFT 通道报错优雅记入缺口日志且不编价
    fetched_eq: list[str] = []

    def fake_eq_fetch(symbol, **kwargs):
        fetched_eq.append(symbol)
        if symbol == "MSFT":
            raise ConnectionError("tws_disconnected")
        return [
            Bar(
                ts=b.ts,
                open=b.open,
                high=b.high,
                low=b.low,
                close=b.close,
                volume=b.volume,
                vwap=b.close + 0.33,
                turnover=(b.close + 0.33) * b.volume,
            )
            for b in spy_raw
        ]

    eq_res = backfill_vwap(
        tmp_path,
        settings,
        sleeve_id="us_equity",
        symbols=["SPY", "QQQ", "MSFT"],
        fetch_bars=fake_eq_fetch,
    )
    assert eq_res["ok"] is False  # MSFT 失败如实反映
    assert "QQQ" not in fetched_eq
    assert eq_res["skipped_complete"] == ["QQQ"]
    assert eq_res["updated_n"] == 1
    assert eq_res["updated"][0]["symbol"] == "SPY"
    assert eq_res["updated"][0]["after_ratio"] == 1.0
    assert eq_res["error_n"] == 1
    assert eq_res["errors"][0]["symbol"] == "MSFT"
    assert "tws_disconnected" in eq_res["errors"][0]["error"]

    # MSFT 绝不编价，且缺口日志已追加记录
    reloaded_msft = eq_store.load("MSFT", "1d")["bars"]
    assert all(b.vwap is None for b in reloaded_msft)
    gaps_file = tmp_path / "universe" / "us_equity" / "gaps.jsonl"
    assert gaps_file.is_file()
    gap_lines = [json.loads(line) for line in gaps_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(row["symbol"] == "MSFT" and row["reason"] == "vwap_backfill_failed" for row in gap_lines)

    # 3) CLI 命令测试：pulsar warehouse backfill-vwap
    monkeypatch.setattr("pulsar.cli.get_settings", lambda: settings)
    runner = CliRunner()
    # BTCUSDT 已 100% 覆盖，CLI 运行直接跳过，不触网
    cli_ok = runner.invoke(
        cli_app,
        ["warehouse", "backfill-vwap", "--sleeve", "crypto_spot", "--symbols", "BTCUSDT", "--limit", "5"],
    )
    assert cli_ok.exit_code == 0
    cli_payload = json.loads(cli_ok.stdout)
    assert cli_payload["ok"] is True
    assert cli_payload["skipped_complete"] == ["BTCUSDT"]
    assert cli_payload["live_enabled"] is False

    cli_bad = runner.invoke(cli_app, ["warehouse", "backfill-vwap", "--sleeve", "unknown_sleeve"])
    assert cli_bad.exit_code == 1
    assert json.loads(cli_bad.stdout)["reason"] == "unknown_sleeve"

    # 4) limit_symbols=0 必须夹紧为 1，不得跳过上限截断
    clamped = backfill_vwap(
        tmp_path,
        settings,
        sleeve_id="us_equity",
        symbols=["QQQ", "MSFT"],
        limit_symbols=0,
        fetch_bars=fake_eq_fetch,
    )
    assert clamped["inspected_n"] == 1
    assert clamped["skipped_complete"] == ["QQQ"]
    assert clamped["error_n"] == 0
