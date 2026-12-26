"""数仓离线巡检、overlay 状态核对与 CLI 命令测试。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from typer.testing import CliRunner

from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.datawarehouse import audit_warehouse, sync_warehouse
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.universe.tws_status import TWS_ABANDONED


def _daily_bars(start: date, end: date, *, close: float = 100.0) -> list[Bar]:
    bars: list[Bar] = []
    cur = start
    idx = 0
    while cur <= end:
        if cur.weekday() < 5:
            ts = datetime(cur.year, cur.month, cur.day, tzinfo=timezone.utc)
            px = close + (idx % 5) * 0.25
            bars.append(Bar(ts=ts, open=px, high=px + 1.0, low=px - 1.0, close=px, volume=100.0))
            idx += 1
        cur += timedelta(days=1)
    return bars


def _hourly_bars(start: datetime, hours: int, *, close: float = 90_000.0) -> list[Bar]:
    return [
        Bar(
            ts=start + timedelta(hours=i),
            open=close,
            high=close + 10.0,
            low=close - 10.0,
            close=close + i,
            volume=5.0,
        )
        for i in range(hours)
    ]


def _seed_maintenance_dir(root: Path) -> tuple[Path, Path, Path]:
    equity_store = TapeStore(root, "ibkr_equity")
    equity_store.save("SPY", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 24)), "ibkr")
    equity_store.save("AAPL", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 24)), "ibkr")
    equity_store.save("MSFT", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 4)), "ibkr")
    # 结构不合格的研究档（高价低于低价），绝不能把 gap 改写为 ok
    bad_ts = datetime(2026, 12, 24, tzinfo=timezone.utc)
    equity_store.save(
        "BAD",
        "1d",
        [Bar(ts=bad_ts, open=10.0, high=5.0, low=12.0, close=10.0, volume=1.0)],
        "ibkr",
    )
    # 人工放弃合约即便存在文件，也绝不改成 ok
    equity_store.save("CTRA", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 24)), "ibkr")

    TapeStore(root, "binance_spot").save(
        "BTCUSDT",
        "1h",
        _hourly_bars(datetime(2026, 12, 25, 0, tzinfo=timezone.utc), 4),
        "binance_public",
    )
    TapeStore(root, "ibkr_futures").save(
        "MES",
        "1d",
        _daily_bars(date(2026, 12, 1), date(2026, 12, 23), close=6000.0),
        "ibkr",
    )

    us_uni = root / "universe" / "us_equity"
    us_uni.mkdir(parents=True, exist_ok=True)
    gaps_path = us_uni / "gaps.jsonl"
    gaps_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "instrument_id": "us.aapl",
                        "symbol": "AAPL",
                        "reason": "extend_failed",
                        "as_of": "2026-12-23",
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "instrument_id": "us.msft",
                        "symbol": "MSFT",
                        "reason": "extend_failed",
                        "as_of": "2026-12-24",
                    },
                    ensure_ascii=False,
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    overlay_path = us_uni / "overlay.json"
    overlay_path.write_text(
        json.dumps(
            {
                "members": [
                    {"instrument_id": "us.aapl", "tws_history": "gap"},
                    {"instrument_id": "us.msft", "tws_history": "gap"},
                    {"instrument_id": "us.bad", "tws_history": "gap"},
                    {"instrument_id": "us.missing", "tws_history": "gap"},
                    {"instrument_id": "us.ctra", "tws_history": "tws_qualify_abandoned"},
                ],
                "events": [{"kind": "note", "symbol": "AAPL"}],
                "gaps": [{"instrument_id": "us.legacy", "symbol": "OLD", "reason": "gap", "as_of": "2020-01-01"}],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    fut_uni = root / "universe" / "us_future"
    fut_uni.mkdir(parents=True, exist_ok=True)
    fut_gaps_path = fut_uni / "extend_gaps.jsonl"
    fut_gaps_path.write_text(
        json.dumps({"symbol": "MES", "reason": "extend_incomplete", "as_of": "2026-12-24"}) + "\n",
        encoding="utf-8",
    )
    return gaps_path, overlay_path, fut_gaps_path


def test_audit_warehouse_scans_sleeves_and_abandoned_without_mutating(tmp_path: Path):
    _, overlay_path, _ = _seed_maintenance_dir(tmp_path)
    before_overlay = overlay_path.read_bytes()

    report = audit_warehouse(tmp_path, reconcile_overlay=False)
    assert report["ok"] is True
    assert report["live_enabled"] is False
    assert report["reconcile"]["ran"] is False
    assert overlay_path.read_bytes() == before_overlay

    by_sleeve = {row["sleeve_id"]: row for row in report["sleeves"]}
    assert set(by_sleeve) == {"crypto_spot", "us_equity", "us_future"}

    assert by_sleeve["crypto_spot"]["covered_n"] == 1
    assert by_sleeve["crypto_spot"]["data_latest_as_of"] == "2026-12-25"
    assert by_sleeve["crypto_spot"]["last_gap_as_of"] is None

    assert by_sleeve["us_equity"]["covered_n"] == 5
    assert by_sleeve["us_equity"]["data_latest_as_of"] == "2026-12-24"
    assert by_sleeve["us_equity"]["last_gap_as_of"] == "2026-12-24"
    assert by_sleeve["us_equity"]["overlay_counts"]["gap"] == 4
    assert by_sleeve["us_equity"]["overlay_counts"]["ok"] == 0
    assert {item["state"]: item["n"] for item in by_sleeve["us_equity"]["overlay"]}["缺口"] == 4

    assert by_sleeve["us_future"]["covered_n"] == 1
    assert by_sleeve["us_future"]["data_latest_as_of"] == "2026-12-23"
    assert by_sleeve["us_future"]["last_gap_as_of"] == "2026-12-24"

    assert report["abandoned_n"] == len(TWS_ABANDONED)
    assert {row["instrument_id"] for row in report["abandoned_contracts"]} == set(TWS_ABANDONED)
    for forbidden in ("未追平", "已追平", "已核销", "过门", "真宇宙", "风控"):
        assert forbidden not in report["reply"]


def test_audit_warehouse_reconcile_overlay_preserves_append_only_logs(tmp_path: Path):
    gaps_path, overlay_path, fut_gaps_path = _seed_maintenance_dir(tmp_path)
    gaps_before = gaps_path.read_bytes()
    fut_gaps_before = fut_gaps_path.read_bytes()

    report = audit_warehouse(tmp_path, reconcile_overlay=True)
    assert report["reconcile"]["ran"] is True
    assert report["reconcile"]["settled_dropped"] == 1
    assert report["reconcile"]["settled_rewritten"] is True
    assert report["reconcile"]["updated_ids"] == ["us.aapl"]
    assert report["reconcile"]["updated_n"] == 1

    # gaps.jsonl 与 extend_gaps.jsonl 原文一字不改
    assert gaps_path.read_bytes() == gaps_before
    assert fut_gaps_path.read_bytes() == fut_gaps_before

    updated_overlay = json.loads(overlay_path.read_text(encoding="utf-8"))
    assert "gaps" not in updated_overlay
    assert updated_overlay["events"] == [{"kind": "note", "symbol": "AAPL"}]
    by_id = {row["instrument_id"]: row["tws_history"] for row in updated_overlay["members"]}
    assert by_id["us.aapl"] == "ok"
    assert by_id["us.msft"] == "gap"
    assert by_id["us.bad"] == "gap"
    assert by_id["us.missing"] == "gap"
    assert by_id["us.ctra"] == "tws_qualify_abandoned"

    us_audit = next(row for row in report["sleeves"] if row["sleeve_id"] == "us_equity")
    assert us_audit["overlay_counts"]["ok"] == 1
    assert us_audit["overlay_counts"]["gap"] == 3


def test_audit_warehouse_reconcile_rejects_header_only_empty_bars(tmp_path: Path):
    equity = tmp_path / "tapes" / "ibkr_equity"
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 24)), "ibkr"
    )
    (equity / "FAKE_1d.json").write_text(
        json.dumps(
            {
                "symbol": "FAKE",
                "tape": "ibkr_stored",
                "n": 200,
                "as_of": "2026-12-24",
                "bars": [],
            }
        ),
        encoding="utf-8",
    )

    us_uni = tmp_path / "universe" / "us_equity"
    us_uni.mkdir(parents=True, exist_ok=True)
    gaps_path = us_uni / "gaps.jsonl"
    gaps_path.write_text(
        json.dumps({"instrument_id": "us.fake", "symbol": "FAKE", "reason": "extend_failed", "as_of": "2026-12-24"})
        + "\n",
        encoding="utf-8",
    )
    gaps_before = gaps_path.read_bytes()
    overlay_path = us_uni / "overlay.json"
    overlay_path.write_text(
        json.dumps({"members": [{"instrument_id": "us.fake", "tws_history": "gap"}], "events": []}),
        encoding="utf-8",
    )

    report = audit_warehouse(tmp_path, reconcile_overlay=True)
    assert report["reconcile"]["ran"] is True
    assert report["reconcile"]["updated_ids"] == []
    assert report["reconcile"]["updated_n"] == 0
    assert gaps_path.read_bytes() == gaps_before
    overlay = json.loads(overlay_path.read_text(encoding="utf-8"))
    assert overlay["members"] == [{"instrument_id": "us.fake", "tws_history": "gap"}]


def test_sync_warehouse_offline_stubs_never_open_mainnet_or_place_orders(tmp_path: Path, monkeypatch):
    _seed_maintenance_dir(tmp_path)
    calls: list[tuple[str, dict]] = []

    def fake_btc(data_dir, *, freeze=True, **_kwargs):
        calls.append(("crypto_spot", {"data_dir": data_dir, "freeze": freeze}))
        return {"ok": True, "reason": "up_to_date", "promoted": False, "paper_fills": []}

    def fake_equity(data_dir, *, host, port, client_id, limit=None, freeze=True, **_kwargs):
        calls.append(
            (
                "us_equity",
                {"data_dir": data_dir, "host": host, "port": port, "client_id": client_id, "limit": limit, "freeze": freeze},
            )
        )
        # 模拟离线续写把 MSFT 补齐到 2026-12-24
        TapeStore(data_dir, "ibkr_equity").save(
            "MSFT", "1d", _daily_bars(date(2026, 12, 1), date(2026, 12, 24)), "ibkr"
        )
        return {"ok": True, "reason": "ok", "extended_n": 1, "promoted": False, "paper_fills": []}

    def fake_mes(data_dir, *, host, port, client_id, freeze=True, **_kwargs):
        calls.append(
            (
                "us_future",
                {"data_dir": data_dir, "host": host, "port": port, "client_id": client_id, "freeze": freeze},
            )
        )
        return {"ok": True, "reason": "up_to_date", "promoted": False, "paper_fills": []}

    def forbid_order(*_args, **_kwargs):
        raise AssertionError("数仓离线同步不得触碰下单或研究晋升")

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_btcusdt_hourly", fake_btc)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.extend_us_equity_daily", fake_equity)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_mes_daily", fake_mes)
    monkeypatch.setattr("pulsar.markets.paper.PaperBook.fill", forbid_order)
    monkeypatch.setattr("pulsar.runtime.build_runtime", forbid_order)

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_live=False,
        ibkr_enabled=False,
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_host="127.0.0.1",
        ibkr_port=7497,
        ibkr_client_id=3,
    )

    out = sync_warehouse(settings, sleeve="all", limit=12, reconcile_overlay=True)
    assert out["ok"] is True
    assert out["live_enabled"] is False
    assert out["promoted"] is False
    assert out["paper_fills"] == []
    assert not settings.live_enabled()
    assert [name for name, _ in calls] == ["crypto_spot", "us_equity", "us_future"]
    assert calls[1][1]["limit"] == 12
    assert calls[1][1]["client_id"] == 3
    assert calls[2][1]["client_id"] == 4
    assert set(out["audit"]["reconcile"]["updated_ids"]) == {"us.aapl", "us.msft"}

    calls.clear()
    single = sync_warehouse(settings, sleeve="us_equity", limit=0, reconcile_overlay=False)
    assert single["ok"] is True
    assert single["limit"] is None
    assert [name for name, _ in calls] == ["us_equity"]
    assert calls[0][1]["limit"] is None
    assert single["audit"]["reconcile"]["ran"] is False

    bad = sync_warehouse(settings, sleeve="bad_sleeve")
    assert bad["ok"] is False
    assert bad["reason"] == "unknown_sleeve"


def test_warehouse_cli_audit_and_sync(tmp_path: Path, monkeypatch):
    gaps_path, overlay_path, _ = _seed_maintenance_dir(tmp_path)
    gaps_before = gaps_path.read_bytes()
    seen_limits: list[int | None] = []

    def fake_btc(data_dir, **_kwargs):
        return {"ok": True, "reason": "up_to_date"}

    def fake_equity(data_dir, *, limit=None, **_kwargs):
        seen_limits.append(limit)
        return {"ok": True, "reason": "ok", "extended_n": 0}

    def fake_mes(data_dir, **_kwargs):
        return {"ok": True, "reason": "up_to_date"}

    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_btcusdt_hourly", fake_btc)
    monkeypatch.setattr("pulsar.markets.equity_daily_extend.extend_us_equity_daily", fake_equity)
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.extend_mes_daily", fake_mes)
    monkeypatch.setattr(
        "pulsar.cli.get_settings",
        lambda: Settings(
            pulsar_db_path=tmp_path / "p.db",
            pulsar_data_dir=tmp_path,
            pulsar_live=False,
            ibkr_enabled=False,
            pulsar_remote_tape=False,
        ),
    )

    runner = CliRunner()
    top_help = runner.invoke(cli_app, ["--help"])
    assert top_help.exit_code == 0
    assert "warehouse" in top_help.stdout

    audit_res = runner.invoke(cli_app, ["warehouse", "audit"])
    assert audit_res.exit_code == 0
    audit_payload = json.loads(audit_res.stdout)
    assert audit_payload["ok"] is True
    assert audit_payload["reconcile_overlay"] is False
    assert audit_payload["abandoned_n"] == len(TWS_ABANDONED)

    reconcile_res = runner.invoke(cli_app, ["warehouse", "audit", "--reconcile-overlay"])
    assert reconcile_res.exit_code == 0
    reconcile_payload = json.loads(reconcile_res.stdout)
    assert reconcile_payload["reconcile"]["updated_ids"] == ["us.aapl"]
    assert gaps_path.read_bytes() == gaps_before
    assert json.loads(overlay_path.read_text(encoding="utf-8"))["members"][0]["tws_history"] == "ok"

    sync_all = runner.invoke(cli_app, ["warehouse", "sync", "--sleeve", "all", "--limit", "0"])
    assert sync_all.exit_code == 0
    sync_payload = json.loads(sync_all.stdout)
    assert sync_payload["ok"] is True
    assert sync_payload["live_enabled"] is False
    assert sync_payload["promoted"] is False
    assert sync_payload["paper_fills"] == []
    assert seen_limits == [None]

    sync_eq = runner.invoke(cli_app, ["warehouse", "sync", "--sleeve", "us_equity", "--limit", "5"])
    assert sync_eq.exit_code == 0
    assert seen_limits == [None, 5]

    bad = runner.invoke(cli_app, ["warehouse", "sync", "--sleeve", "unknown"])
    assert bad.exit_code == 1
    assert json.loads(bad.stdout)["reason"] == "unknown_sleeve"
