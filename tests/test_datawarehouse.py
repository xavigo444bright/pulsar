"""数仓只读门面、薄成员表、旁路同键、界面契约。"""

import json
from datetime import datetime, timezone
from pathlib import Path

from pulsar.datawarehouse import (
    claim_side,
    gaps_tail,
    is_deprecated_archive,
    membership_as_of,
    snapshot_get,
    tape_coverage,
    warehouse_page,
)
from pulsar.datawarehouse.side import relocate_non_primary, side_file, side_key
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.research_snapshot import ResearchSnapshotStore
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.mining_eval import research_mining_names
from pulsar.runtime import build_runtime
from pulsar.config import Settings


def _bar(close: float, hour: int = 0) -> Bar:
    return Bar(
        ts=datetime(2026, 1, 2, hour, tzinfo=timezone.utc),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


def _header(path: Path, *, symbol: str, timeframe: str, as_of: str, tape: str = "ibkr") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "{"
        f'"tape":"{tape}","stored_tape":"ibkr_stored","symbol":"{symbol}",'
        f'"timeframe":"{timeframe}","as_of":"{as_of}","n":1,"bars":[]'
        "}",
        encoding="utf-8",
    )


def test_membership_forwards_us_equity_without_dumping_roster():
    day = "2021-11-01"
    packed = membership_as_of("us_equity", day, allow_repo=True)
    names = research_mining_names("us_equity", day)
    assert packed["live_pull"] is False
    assert packed["has_table"] is True
    assert packed["source"] == "membership"
    assert packed["n"] == len(names)
    assert packed["n"] > 12
    assert "members" not in packed
    assert "历史成员表" in packed["reply"]
    assert "不能加入关注" in packed["reply"]
    assert "trial_run" not in packed["reply"]


def test_thin_tables_are_readable_and_not_a_stock_roster():
    crypto = membership_as_of("crypto_spot", "2024-06-01")
    future = membership_as_of("us_future", "2024-06-01")
    assert crypto["has_table"] is True
    assert crypto["n"] == 1
    assert crypto["symbols"] == ["BTCUSDT"]
    assert crypto["not_stock_roster"] is True
    assert "这不是股票花名册" in crypto["reply"]
    assert future["symbols"] == ["MES"]
    assert "这不是股票花名册" in (Path("data/universe/us_future/membership/README.md").read_text())
    assert "这不是股票花名册" in (Path("data/universe/crypto_spot/membership/README.md").read_text())


def test_missing_thin_table_says_so(tmp_path: Path):
    packed = membership_as_of("crypto_spot", "2024-06-01", data_dir=tmp_path, allow_repo=False)
    assert packed["has_table"] is False
    assert packed["n"] == 0
    assert "还没有历史成员表" in packed["reply"]
    assert "BTCUSDT" in packed["reply"]
    assert packed["live_pull"] is False


def test_tape_coverage_counts_research_primary_only(tmp_path: Path):
    equity = tmp_path / "tapes" / "ibkr_equity"
    _header(equity / "AAA_1d.json", symbol="AAA", timeframe="1d", as_of="2024-01-02T00:00:00-05:00")
    _header(equity / "BBB_1d.json", symbol="BBB", timeframe="1d", as_of="2024-06-03T00:00:00-05:00")
    _header(equity / "AAA_1h.json", symbol="AAA", timeframe="1h", as_of="2024-12-01T00:00:00-05:00")
    futures = tmp_path / "tapes" / "ibkr_futures"
    _header(futures / "MES_1d.json", symbol="MES", timeframe="1d", as_of="2024-05-01T00:00:00-05:00")
    _header(futures / "MNQ_1d.json", symbol="MNQ", timeframe="1d", as_of="2024-12-01T00:00:00-05:00")
    spot = tmp_path / "tapes" / "binance_spot"
    _header(
        spot / "BTCUSDT_1h.json",
        symbol="BTCUSDT",
        timeframe="1h",
        as_of="2024-03-01T00:00:00+00:00",
        tape="binance_public",
    )
    _header(
        spot / "ETHUSDT_1h.json",
        symbol="ETHUSDT",
        timeframe="1h",
        as_of="2024-12-01T00:00:00+00:00",
        tape="binance_public",
    )
    decoy = tmp_path / "universe" / "us_equity" / "research_mining_trial_run" / "tapes" / "ibkr_equity"
    _header(decoy / "ZZZ_1d.json", symbol="ZZZ", timeframe="1d", as_of="2025-01-01T00:00:00-05:00")

    equity_cov = tape_coverage("us_equity", data_dir=tmp_path)
    assert equity_cov["covered_n"] == 2
    assert equity_cov["names"] == ["AAA", "BBB"]
    assert equity_cov["last_as_of"] == "2024-06-03"
    assert "bars" not in equity_cov
    assert "真 K 线" in equity_cov["reply"]
    assert "没有日线的名字不能挑来买卖" not in equity_cov["reply"]

    future_cov = tape_coverage("us_future", data_dir=tmp_path)
    assert future_cov["names"] == ["MES"]
    crypto_cov = tape_coverage("crypto_spot", data_dir=tmp_path)
    assert crypto_cov["names"] == ["BTCUSDT"]


def test_gaps_tail_is_the_newest_rows_only(tmp_path: Path):
    folder = tmp_path / "universe" / "us_equity"
    folder.mkdir(parents=True)
    lines = [
        '{"symbol":"AAA","reason":"gap","as_of":"2020-01-01"}',
        '{"symbol":"BBB","reason":"gap","as_of":"2021-01-01"}',
        '{"symbol":"CCC","reason":"gap","as_of":"2022-01-01"}',
    ]
    (folder / "gaps.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    packed = gaps_tail("us_equity", 2, data_dir=tmp_path)
    assert [row["symbol"] for row in packed["rows"]] == ["BBB", "CCC"]
    assert packed["data_latest_as_of"] is None
    assert all(row["data_latest_as_of"] is None for row in packed["rows"])
    assert "BBB" in packed["reply"] and "CCC" in packed["reply"]
    assert "AAA" not in packed["reply"]
    assert "缺价写缺口，不编 K 线" not in packed["reply"]
    assert packed["n"] is None
    crypto = gaps_tail("crypto_spot", 6, data_dir=tmp_path)
    assert crypto["rows"] == []
    assert crypto["data_latest_as_of"] is None
    assert "没有记下的缺口" in crypto["reply"]


def test_gaps_tail_and_warehouse_page_expose_data_latest_as_of(tmp_path: Path):
    equity = tmp_path / "tapes" / "ibkr_equity"
    _header(equity / "BBB_1d.json", symbol="BBB", timeframe="1d", as_of="2026-12-04T00:00:00-05:00")
    _header(equity / "SPY_1d.json", symbol="SPY", timeframe="1d", as_of="2026-12-24T00:00:00-05:00")
    spot = tmp_path / "tapes" / "binance_spot"
    _header(
        spot / "BTCUSDT_1h.json",
        symbol="BTCUSDT",
        timeframe="1h",
        as_of="2026-12-25T10:00:00+00:00",
        tape="binance_public",
    )

    folder = tmp_path / "universe" / "us_equity"
    folder.mkdir(parents=True)
    lines = [
        '{"symbol":"BBB","reason":"extend_failed","as_of":"2026-12-04"}',
        '{"symbol":"MISSING","reason":"extend_failed","as_of":"2026-12-24"}',
    ]
    (folder / "gaps.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    packed = gaps_tail("us_equity", 6, data_dir=tmp_path)
    assert packed["data_latest_as_of"] == "2026-12-24"
    by_sym = {row["symbol"]: row for row in packed["rows"]}
    assert by_sym["BBB"]["data_latest_as_of"] == "2026-12-04"
    assert by_sym["MISSING"]["data_latest_as_of"] is None
    assert "数据最新到 2026-12-24" in packed["reply"]
    assert "缺价写缺口" not in packed["reply"]
    for forbidden in ("未追平", "已追平", "已核销", "过门", "真宇宙", "风控"):
        assert forbidden not in packed["reply"]

    page = warehouse_page(data_dir=tmp_path, limit=6)
    by_sleeve = {row["sleeve_id"]: row for row in page["sleeves"]}
    assert by_sleeve["us_equity"]["gaps"]["data_latest_as_of"] == "2026-12-24"
    assert by_sleeve["crypto_spot"]["gaps"]["data_latest_as_of"] == "2026-12-25"
    assert by_sleeve["us_future"]["gaps"]["data_latest_as_of"] == "—"
    page_rows = {row["symbol"]: row for row in by_sleeve["us_equity"]["gaps"]["rows"]}
    assert page_rows["BBB"]["data_latest_as_of"] == "2026-12-04"
    assert page_rows["MISSING"]["data_latest_as_of"] is None


def test_snapshot_get_has_no_bars(tmp_path: Path):
    store = ResearchSnapshotStore(tmp_path)
    frozen = store.freeze(
        symbol="BTCUSDT",
        timeframe="1h",
        venue="binance_spot",
        bars=[_bar(10), _bar(11, 1)],
        as_of="2026-01-02T01:00:00+00:00",
        tape="binance_public",
    )
    packed = snapshot_get(frozen["snapshot_id"], data_dir=tmp_path)
    assert packed["ok"] is True
    assert "bars" not in packed
    assert packed["symbol"] == "BTCUSDT"
    missing = snapshot_get("snap_missing", data_dir=tmp_path)
    assert missing["ok"] is False


def test_side_reuses_same_key_without_copy(tmp_path: Path):
    legacy = tmp_path / "tapes" / "ibkr_equity" / "QQQ_1h.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("{}", encoding="utf-8")
    found = claim_side(tmp_path, "us_equity", "QQQ", "1h")
    assert found["reused"] is True
    assert found["source"] == "tape_alias"
    assert found["read_as_side"] is True
    assert found["copied"] is False
    assert found["key"] == side_key("us_equity", "QQQ", "1h")
    assert not list((tmp_path / "warehouse" / "side").glob("**/*.json"))

    store = TapeStore(tmp_path, "binance_spot")
    assert store.save("ETHUSDT", "1h", [_bar(1), _bar(2, 1)], "binance_public")
    side_files = list((tmp_path / "warehouse" / "side").rglob("*.json"))
    assert len(side_files) == 1
    assert not (tmp_path / "tapes" / "binance_spot" / "ETHUSDT_1h.json").exists()
    again = store.save("ETHUSDT", "1h", [_bar(3, 2)], "binance_public")
    assert again is not None
    assert list((tmp_path / "warehouse" / "side").rglob("*.json")) == side_files
    loaded = store.load("ETHUSDT", "1h")
    assert loaded is not None
    assert loaded["n"] == 3

    primary = TapeStore(tmp_path, "binance_spot")
    assert primary.save("BTCUSDT", "1h", [_bar(8), _bar(9, 1)], "binance_public")
    assert (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1h.json").is_file()
    assert len(list((tmp_path / "warehouse" / "side").rglob("*.json"))) == 1

    RealtimeCache(tmp_path).append("ibkr_equity", "SPY", "1h", [_bar(4)], "ibkr")
    short = claim_side(tmp_path, "us_equity", "SPY", "1h", partition="short_cache")
    assert short["reused"] is True
    assert short["source"] == "realtime"
    blocked = TapeStore(tmp_path, "ibkr_equity").save("SPY", "1h", [_bar(5), _bar(6, 1)], "ibkr")
    assert blocked is None
    assert not (tmp_path / "tapes" / "ibkr_equity" / "SPY_1h.json").exists()
    assert len(list((tmp_path / "realtime" / "ibkr_equity").glob("SPY_1h.json"))) == 1


def test_deprecated_trial_is_not_a_warehouse_source():
    path = Path("data/universe/us_equity/research_mining_trial_run/tapes/x.json")
    assert is_deprecated_archive(path) is True
    note = Path("data/universe/us_equity/research_mining_trial_run/README.md").read_text(encoding="utf-8")
    assert "废弃" in note
    assert "不进数仓读路径" in note


def test_side_readme_stays_tracked_in_gitignore():
    # 旁路 JSON 忽略；README 例外可跟踪（同 trial_run 写法）。
    readme = Path("data/warehouse/side/README.md")
    assert readme.is_file()
    assert "旁路根" in readme.read_text(encoding="utf-8")
    ignore = Path(".gitignore").read_text(encoding="utf-8")
    assert "data/warehouse/side/*" in ignore
    assert "!data/warehouse/side/README.md" in ignore


def test_ui_contract_hides_mining_board():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")
    assert 'id="mod-mining-universe"' not in html
    assert "grid-area: mining" not in html
    assert 'id="mod-tape"' not in html
    assert "<h2>市场环境与关注名单</h2>" in html
    assert 'aria-label="关注名单"' in html
    assert "加入关注" in html
    assert 'id="pulse-membership"' not in html
    assert 'id="fact-membership"' in html
    assert "历史成员表" in html
    assert "挖因子宇宙" not in html
    assert "选股宇宙" not in html
    assert "trial_run" not in html
    assert 'id="sputnik-quote-stream"' in html
    assert 'id="sputnik-quote-detail"' in html
    assert 'id="chrome-datawarehouse"' in html
    assert 'data-surface="sputnik"' in html
    assert "斯普特尼克" in html
    assert 'id="page-datawarehouse"' in html
    assert 'id="datawarehouse-close"' not in html
    assert "回到自转" not in html
    assert "回到脉冲" not in html
    assert 'id="sputnik-market-watch"' in html
    assert 'id="sputnik-archive"' in html
    assert 'id="sputnik-intel"' in html
    assert 'id="sputnik-fundamentals"' in html
    assert 'id="dw-membership"' in html
    assert 'id="dw-coverage"' in html
    assert 'id="dw-gaps"' in html
    assert 'id="dw-side"' in html
    assert 'id="dw-side-summary"' in html
    assert 'id="dw-as-of-us_equity"' in html
    assert 'id="dw-n-crypto_spot"' in html
    assert 'id="dw-covered-us_future"' in html
    assert 'id="dw-last-us_equity"' in html
    assert 'id="dw-gaps-list-us_future"' in html
    assert "dw-gap-row" in html
    assert "dw-overlay-state" in html
    assert 'pulsar.ui.view' in html
    assert "/v1/datawarehouse" in html
    assert 'html[data-mode="pulse"] #chrome-datawarehouse {' not in html
    assert 'html[data-view="datawarehouse"] #chrome-datawarehouse' in html
    assert 'html[data-view="datawarehouse"] #chrome-datawarehouse .sputnik-entry-label' in html
    assert 'html[data-mode="pulse"] #page-datawarehouse { display: none !important; }' in html
    assert "市场环境、关注名单、档案覆盖与投研留痕（只读）" in html
    assert "旁路归档与研究主档隔离存放" in html
    assert "这是关注名单，用来盯盘" not in html
    assert 'id="dw-backfill"' not in html
    assert 'id="dw-pull-all"' not in html
    assert 'id="dw-live"' not in html
    assert "一键回补" not in html


def test_pulse_membership_tools_stay_read_only(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    refused = rt.pulse_dispatch(
        "membership_as_of",
        {"sleeve_id": "us_equity", "live_pull": True},
        "拉全量",
        None,
    )
    assert refused["live_pull"] is False
    assert "不会从这里拉全量" in refused["reply"]
    events = list(rt._rule_chat_events("美股缺口尾巴最近几条？", None))
    done = next(row for row in events if row.get("type") == "done")
    assert done["result"]["tool"] == "gaps_tail"
    assert "缺口尾巴" in done["result"]["reply"]
    assert "trial_run" not in done["result"]["reply"]


def test_relocate_moves_non_primary_and_reuses_existing_side_key(tmp_path: Path):
    equity = tmp_path / "tapes" / "ibkr_equity"
    _header(equity / "AAA_1d.json", symbol="AAA", timeframe="1d", as_of="2024-01-02T00:00:00-05:00")
    legacy = equity / "QQQ_1h.json"
    legacy.write_text("{}", encoding="utf-8")
    assert TapeStore(tmp_path, "ibkr_equity").save("QQQ", "1h", [_bar(1), _bar(2, 1)], "ibkr")
    _header(equity / "SPY_1h.json", symbol="SPY", timeframe="1h", as_of="2024-02-01T00:00:00-05:00")

    spot = TapeStore(tmp_path, "binance_spot")
    assert spot.save("ETHUSDT", "1h", [_bar(3), _bar(4, 1)], "binance_public")
    assert spot.save("BTCUSDT", "1h", [_bar(8), _bar(9, 1)], "binance_public")
    duplicate = tmp_path / "tapes" / "binance_spot" / "ETHUSDT_1h.json"
    duplicate.parent.mkdir(parents=True, exist_ok=True)
    duplicate.write_text("{}", encoding="utf-8")
    _header(
        tmp_path / "tapes" / "binance_spot" / "SOLUSDT_1h.json",
        symbol="SOLUSDT",
        timeframe="1h",
        as_of="2024-03-01T00:00:00+00:00",
        tape="binance_public",
    )
    assert spot.load("ETHUSDT", "1h")["n"] == 2

    futures = tmp_path / "tapes" / "ibkr_futures"
    _header(futures / "MES_1d.json", symbol="MES", timeframe="1d", as_of="2024-05-01T00:00:00-05:00")
    _header(futures / "MES_1h.json", symbol="MES", timeframe="1h", as_of="2024-05-01T00:00:00-05:00")
    _header(futures / "MNQ_1d.json", symbol="MNQ", timeframe="1d", as_of="2024-05-01T00:00:00-05:00")

    report = relocate_non_primary(tmp_path)
    by_key = {row["key"]: row for row in report}
    assert all(row["copied"] is False for row in report)
    assert by_key[side_key("us_equity", "QQQ", "1h")]["moved"] is True
    assert by_key[side_key("crypto_spot", "ETHUSDT", "1h")]["reused"] is True
    assert by_key[side_key("crypto_spot", "ETHUSDT", "1h")]["moved"] is False
    assert not legacy.exists()
    assert not duplicate.exists()
    assert not (equity / "SPY_1h.json").exists()
    assert not (futures / "MES_1h.json").exists()
    assert not (futures / "MNQ_1d.json").exists()
    assert (equity / "AAA_1d.json").is_file()
    assert (tmp_path / "tapes" / "binance_spot" / "BTCUSDT_1h.json").is_file()
    assert (futures / "MES_1d.json").is_file()
    assert TapeStore(tmp_path, "ibkr_equity").load("QQQ", "1h")["n"] == 2
    assert spot.load("ETHUSDT", "1h")["n"] == 2
    assert spot.load("BTCUSDT", "1h")["n"] == 2
    eth_side = side_file(tmp_path, "crypto_spot", "ETHUSDT", "1h")
    assert eth_side.is_file()
    assert relocate_non_primary(tmp_path) == []
    summary = warehouse_page(data_dir=tmp_path, limit=8)["side"]
    assert summary["summary"].startswith("约 ")
    assert summary["n"] == len(list((tmp_path / "warehouse" / "side").rglob("*.json")))


def test_overlay_keeps_status_and_log_stays_append_only(tmp_path: Path):
    from pulsar.research.universe.store import load_gaps, record_tws_gap, settle_overlay_status

    record_tws_gap(
        tmp_path,
        instrument_id="us.fake",
        symbol="FAKE",
        reason="extend_failed",
        as_of="2024-01-02",
        detail="这次没补上。",
    )
    record_tws_gap(
        tmp_path,
        instrument_id="us.fake",
        symbol="FAKE",
        reason="extend_failed",
        as_of="2024-01-03",
        detail="这次没补上。",
    )
    root = tmp_path / "universe" / "us_equity"
    log = (root / "gaps.jsonl").read_text(encoding="utf-8")
    assert log.count("FAKE") == 2
    overlay = json.loads((root / "overlay.json").read_text(encoding="utf-8"))
    assert "gaps" not in overlay
    assert overlay["members"] == [{"instrument_id": "us.fake", "tws_history": "gap"}]
    overlay["gaps"] = [
        {"instrument_id": "us.zzz", "symbol": "ZZZ", "reason": "gap", "as_of": "1999-01-01"}
    ]
    overlay["members"].append({"instrument_id": "us.fi", "tws_history": "gap"})
    (root / "overlay.json").write_text(json.dumps(overlay), encoding="utf-8")
    assert all(row.get("symbol") != "ZZZ" for row in load_gaps(tmp_path))
    packed = gaps_tail("us_equity", 8, data_dir=tmp_path)
    assert [row["symbol"] for row in packed["rows"]] == ["FAKE", "FAKE"]
    assert packed["rows"][0]["why"] == "这次没补上。"
    assert all(row["state"] in {"缺口", "放弃", "不可用"} for row in packed["overlay"])
    assert any(row["state"] == "缺口" and row["n"] >= 1 for row in packed["overlay"])
    before = (root / "gaps.jsonl").read_text(encoding="utf-8")
    settled = settle_overlay_status(tmp_path)
    assert settled["rewritten"] is True
    assert settled["dropped"] == 1
    assert (root / "gaps.jsonl").read_text(encoding="utf-8") == before
    kept = json.loads((root / "overlay.json").read_text(encoding="utf-8"))
    assert "gaps" not in kept
    assert {"instrument_id": "us.fi", "tws_history": "gap"} in kept["members"]


def test_extend_gap_tail_is_readable_without_overlay_log(tmp_path: Path):
    folder = tmp_path / "universe" / "crypto_spot"
    folder.mkdir(parents=True)
    (folder / "extend_gaps.jsonl").write_text(
        '{"symbol":"ETHUSDT","reason":"extend_failed","detail":"binance curl: timeout","as_of":"2024-02-01"}\n',
        encoding="utf-8",
    )
    packed = gaps_tail("crypto_spot", 8, data_dir=tmp_path)
    assert packed["rows"][0]["symbol"] == "ETHUSDT"
    assert packed["rows"][0]["why"] == "这次没续上"
    assert packed["overlay"] == []


def test_datawarehouse_route_refuses_live_pull(tmp_path: Path):
    from fastapi.testclient import TestClient

    from pulsar.api.app import create_app

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    client = TestClient(create_app(build_runtime(settings, db_path=settings.pulsar_db_path)))
    refused = client.get("/v1/datawarehouse", params={"live_pull": True})
    assert refused.status_code == 200
    assert refused.json()["live_pull"] is False
    assert "不会从这里拉全量" in refused.json()["reply"]
    body = client.get("/v1/datawarehouse").json()
    assert body["ok"] is True
    assert body["live_pull"] is False
    assert [row["sleeve_id"] for row in body["sleeves"]] == ["crypto_spot", "us_equity", "us_future"]
    assert "bars" not in body
    assert client.post("/v1/datawarehouse").status_code == 405


def test_sputnik_topbar_exclusive_selection_contract():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) 斯普特尼克打开时隐藏 .mode-thumb，且 #chrome-datawarehouse 默认收成图标，仅进入斯普特尼克展开文字
    assert 'html[data-mode="pulse"] #page-datawarehouse { display: none !important; }' in html
    assert 'html[data-view="datawarehouse"] .mode-thumb {' in html
    dw_thumb = html.split('html[data-view="datawarehouse"] .mode-thumb {', 1)[1].split("}", 1)[0]
    assert "opacity: 0;" in dw_thumb
    assert "scale(0.92)" in dw_thumb
    thumb_css = html.split(".mode-thumb {", 1)[1].split("}", 1)[0]
    assert "opacity 200ms var(--ease-out)" in thumb_css
    entry_css = html.split("#chrome-datawarehouse {", 1)[1].split("}", 1)[0]
    assert "width: var(--hit);" in entry_css
    assert "padding: 0;" in entry_css
    label_css = html.split("#chrome-datawarehouse .sputnik-entry-label {", 1)[1].split("}", 1)[0]
    assert "max-width: 0;" in label_css
    assert "opacity: 0;" in label_css
    open_label_css = html.split('html[data-view="datawarehouse"] #chrome-datawarehouse .sputnik-entry-label {', 1)[1].split("}", 1)[0]
    assert "max-width: 96px;" in open_label_css
    assert "opacity: 1;" in open_label_css

    # 2) 页内 #datawarehouse-close（「回到自转」「回到脉冲」）已彻底移除
    assert 'id="datawarehouse-close"' not in html
    assert "回到自转" not in html
    assert "回到脉冲" not in html
    assert "syncDatawarehouseCloseLabel" not in html

    # 3) syncModeButtons 在 data-view === "datawarehouse" 时把两个模式按钮的 aria-pressed 都置为 false
    sync_btns = html.split("function syncModeButtons()", 1)[1].split("function syncCurrencyButtons()", 1)[0]
    assert 'const inWarehouse = htmlEl.dataset.view === "datawarehouse";' in sync_btns
    assert '!inWarehouse && currentMode === "pulse"' in sync_btns
    assert '!inWarehouse && currentMode === "spinning"' in sync_btns

    # 4) setMode 在斯普特尼克页点「自转 Spinning」(mode === currentMode) 会调 applyView("board", ...) 退出
    set_mode_fn = html.split("function setMode(", 1)[1].split("function updateEmpty()", 1)[0]
    assert 'if (htmlEl.dataset.view === "datawarehouse")' in set_mode_fn
    assert 'applyView("board"' in set_mode_fn

    # 5) sputnikReturnMode 记住来源页供 Esc 退出，且 jumpToAsteroidSleeve 能退出斯普特尼克
    assert 'let sputnikReturnMode = "spinning";' in html
    close_fn = html.split("function closeDatawarehouse()", 1)[1].split("function applyMode(", 1)[0]
    assert 'if (sputnikReturnMode === "pulse") setMode("pulse", true);' in close_fn
    assert 'else applyView("board", true);' in close_fn
    assert 'if (htmlEl.dataset.view === "datawarehouse") { closeDatawarehouse(); return; }' in html
    apply_view_fn = html.split("function applyView(", 1)[1].split("function closeDatawarehouse()", 1)[0]
    assert apply_view_fn.index("sputnikReturnMode =") < apply_view_fn.index('applyMode("spinning", false)')
    jump_fn = html.split("function jumpToAsteroidSleeve(", 1)[1].split("function renderSpinning(", 1)[0]
    assert 'currentMode !== "spinning" || htmlEl.dataset.view === "datawarehouse"' in jump_fn


def test_phase2_sputnik_lineage_and_pulse_fact_cards_contract():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) 斯普特尼克第 6 块只读 L1 玻璃：特征覆盖与实验谱系
    assert 'id="sputnik-research-lineage"' in html
    assert "<h2>特征覆盖与实验谱系</h2>" in html
    assert 'id="sputnik-feature-coverage"' in html
    assert 'id="sputnik-feature-crypto_spot"' in html
    assert 'id="sputnik-feature-us_equity"' in html
    assert 'id="sputnik-feature-us_future"' in html
    assert "尚无特征缓存，绝不填 0 伪造" in html
    assert 'id="sputnik-lineage-list"' in html
    assert "还没有实验谱系记录；在脉冲跑完研究或横截面探索后会自动记入。" in html
    assert "/v1/datawarehouse/features" in html
    assert "/v1/research/lineage?limit=12" in html
    load_dw = html.split("async function loadDatawarehouse()", 1)[1].split("function applyView(", 1)[0]
    assert "Promise.all" in load_dw
    assert "token !== warehouseToken" in load_dw
    assert "paintSputnikFeatureCoverage" in load_dw
    assert "paintSputnikLineage" in load_dw
    for token in (
        "通过审计",
        "2×成本淘汰",
        "高相关淘汰",
        "DSR 未达标",
        "no_ic",
        "预测力不足",
        "regime_narrow",
        "单一环境偏科",
        "honesty_audit_failed",
        "诚实校验未过",
        "turnover_too_high",
        "drawdown_too_high",
        "did_not_beat_incumbent",
        "holdout_failed",
        "insufficient_bars",
        "lineage-eval-mode",
        "lineage-verdict",
        "lineage-dsr",
        "lineage-rankic",
    ):
        assert token in html
    assert "weak_ic" not in html
    assert "low_ic" not in html
    cs_fn = html.split("function crossSectionalFactCard(", 1)[1].split("function portfolioRiskFactCard(", 1)[0]
    assert "m.hold_q" in cs_fn
    assert "m.top_q" in cs_fn

    # 2) 脉冲 3 张只读事实卡与 TOOL_ZH 中文映射
    for tool_zh in (
        'explore_alpha_dsl: "表达式试算"',
        'propose_dsl_freeze: "报备冻结实测"',
        'explore_cross_sectional: "横截面探索"',
        'portfolio_risk_summary: "组合相关性与敞口"',
        'run_research_loop: "科研循环"',
    ):
        assert tool_zh in html
    assert 'id="fact-cross-sectional"' in html
    assert 'data-kind="cross-sectional"' in html
    assert "通过全部审计，可报备待人审冻结" in html
    assert "已自动淘汰 · 写入失败记忆" in html
    assert 'id="fact-portfolio-risk"' in html
    assert 'data-kind="portfolio-risk"' in html
    assert "组合相关性与敞口摘要" in html
    assert "只读建议，绝不触碰停机限额或主网 · LLM 不下单" in html
    assert 'id="fact-research-loop"' in html
    assert 'data-kind="research-loop"' in html
    assert "研究循环摘要" in html
    assert "待人审提案须人核准后才进入后续流程 · 绝不触碰停机限额或主网" in html

    # 3) 禁止黑话红线：整份 index.html 不得出现 过门 / 真宇宙 / 风控
    assert "过门" not in html
    assert "真宇宙" not in html
    assert "风控" not in html
