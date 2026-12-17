"""关注搜索联想：本机优先、联网诚实失败、禁价量、主网仍关。"""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.markets.synthetic import generate_bars
from pulsar.markets.tapes import TapeStore
from pulsar.runtime import build_runtime
from pulsar.sleeves import approved_future_roots

HTML = Path("src/pulsar/api/static/index.html")


def _runtime(tmp_path: Path, **extra):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_chat_backend="rules",
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_spinning_page_tape_suggest_hooks():
    html = HTML.read_text(encoding="utf-8")
    assert 'id="tape-suggest"' in html
    assert "tape-suggest-item" in html
    assert "tape-suggest-src-watched" in html
    assert "tape-suggest-src-local" in html
    assert "tape-suggest-src-remote" in html
    assert 'aria-controls="tape-suggest"' in html
    assert "aria-activedescendant" in html
    assert "appearance: none" in html
    assert "-webkit-appearance: none" in html
    # 单层外轮廓：focus-within 不得再叠 --focus-ring
    focus_start = html.index(".tape-search:focus-within")
    focus_block = html[focus_start : focus_start + 320]
    assert "var(--focus-ring)" not in focus_block
    assert "--tape-search-hairline-focus" in focus_block or "tape-search-hairline-focus" in html
    # reduced-transparency 也不得叠 focus-ring 当第二框
    reduced = html[html.index("@media (prefers-reduced-transparency") :]
    reduced_focus = reduced[reduced.index(".tape-search:focus-within") : reduced.index(".tape-search:focus-within") + 220]
    assert "var(--focus-ring)" not in reduced_focus
    assert "/v1/tape/suggest" in html
    assert "联网检索未通" in html


def test_spinning_page_tape_suggest_stacks_above_watchlist():
    """#tape-suggest 不能困在 .module > * z-index:1 的同级栈里被名单/舆情盖住。"""
    html = HTML.read_text(encoding="utf-8")
    assert ".module > * { position: relative; z-index: 1; }" in html
    search_lift = re.search(
        r"#sputnik-market-watch\s+\.tape-search\s*\{[^}]*z-index:\s*([2-9]|\d{2,})",
        html,
        flags=re.DOTALL,
    )
    assert search_lift, "行情搜索条须抬高 stacking，联想才能盖过后续名单/舆情"
    suggest_z = re.search(r"#tape-suggest\s*\{[^}]*z-index:\s*(\d+)", html, flags=re.DOTALL)
    assert suggest_z and int(suggest_z.group(1)) >= 2


def test_tape_suggest_local_hit_empty_q_and_no_prices(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    empty = client.get("/v1/tape/suggest", params={"q": "", "remote": "false"})
    assert empty.status_code == 200
    body = empty.json()
    assert body["live_enabled"] is False
    assert body["remote_ok"] is True
    assert len(body["items"]) <= 3
    assert all(row["source"] == "watched" for row in body["items"])
    for row in body["items"]:
        assert "last" not in row
        assert "change_pct" not in row
        assert "sparkline" not in row
        assert "price" not in row

    # 本机已存真K线应进 local
    bars = generate_bars("SOLUSDT", n=40, timeframe="1h")
    TapeStore(tmp_path, "binance_spot").save("SOLUSDT", "1h", bars, "binance_public")
    local = client.get("/v1/tape/suggest", params={"q": "SOL", "remote": "false"})
    assert local.status_code == 200
    packed = local.json()
    assert packed["live_enabled"] is False
    symbols = {(row["symbol"], row["sleeve_id"], row["source"]) for row in packed["items"]}
    assert ("SOLUSDT", "crypto_spot", "local") in symbols or any(
        row["symbol"] == "SOLUSDT" and row["source"] in {"local", "watched"} for row in packed["items"]
    )
    for row in packed["items"]:
        assert "last" not in row and "change_pct" not in row and "sparkline" not in row

    # 已关注命中
    spy = client.get("/v1/tape/suggest", params={"q": "SPY", "remote": "false"})
    assert spy.status_code == 200
    spy_rows = spy.json()["items"]
    assert any(row["symbol"] == "SPY" and row["source"] == "watched" and row["sleeve_id"] == "us_equity" for row in spy_rows)


def test_tape_suggest_remote_failure_honest_and_futures_whitelist(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    def boom_crypto(query, *, limit=8, timeout=6.0):
        return [], "币安交易对未通：测"

    def boom_equity(query, *, limit=8, timeout=6.0):
        return [], "美股公开检索未通：测"

    import pulsar.markets.tape_suggest as suggest_mod

    monkeypatch.setattr(suggest_mod, "_remote_crypto", boom_crypto)
    monkeypatch.setattr(suggest_mod, "_remote_equity", boom_equity)

    # 期货只准许根；联网股币失败时本机/白名单仍可出
    fut = client.get("/v1/tape/suggest", params={"q": "MES", "remote": "true"})
    assert fut.status_code == 200
    body = fut.json()
    assert body["live_enabled"] is False
    assert any(row["symbol"] == "MES" for row in body["items"])
    remote_fut = [row for row in body["items"] if row["symbol"] == "MES" and row["source"] == "remote"]
    # MES 也可能已在 watched；若走到 remote 必须是 us_future
    for row in remote_fut:
        assert row["sleeve_id"] == "us_future"
    assert "MNQ" in approved_future_roots()
    assert "MES" in approved_future_roots()

    # 未准许根不应出现在期货联网白名单结果里
    from pulsar.markets.tape_suggest import _remote_future

    assert _remote_future("ZZZ", limit=8) == []
    assert all(row["symbol"] in approved_future_roots() for row in _remote_future("M", limit=20))

    bad = rt.tape_suggest("ZZNOPE", limit=8, include_remote=True)
    # 股币都失败且无期货命中 → remote_ok false，本机仍 200 结构
    assert bad["live_enabled"] is False
    assert bad["remote_ok"] is False
    assert bad["remote_note"]
    assert "未通" in bad["remote_note"]
    for row in bad["items"]:
        assert row["source"] != "remote" or row["sleeve_id"] == "us_future"
        assert "last" not in row


def test_tape_suggest_does_not_open_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    assert rt.settings.live_enabled() is False
    packed = rt.tape_suggest("NVDA", limit=4, include_remote=False)
    assert packed["live_enabled"] is False
    ov = rt.overview()
    assert ov["live_enabled"] is False


def _seed_local_research_tape(data_dir: Path, venue: str, symbol: str, timeframe: str) -> None:
    """写入 tapes/<venue> 研究档，供联想本机命中（list_local 扫这层）。"""

    import json

    bars = generate_bars(symbol, n=40, timeframe=timeframe)
    folder = data_dir / "tapes" / venue
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "tape": "binance_public" if venue == "binance_spot" else "ibkr",
        "stored_tape": "binance_stored" if venue == "binance_spot" else "ibkr_stored",
        "symbol": symbol,
        "timeframe": timeframe,
        "as_of": bars[-1].ts.isoformat(),
        "n": len(bars),
        "bars": [bar.model_dump(mode="json") for bar in bars],
    }
    (folder / f"{symbol}_{timeframe}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_tape_suggest_remote_success_injected_and_no_quote_book(tmp_path: Path):
    """注入联网成功：带 name、无价量、主网仍关；同码本机/已关注压过联网；冷缓存不进报价。"""

    rt = _runtime(tmp_path)
    assert rt._watch_rows == []
    assert rt._bars_by_key == {}
    watch_at_before = rt._watch_at

    def equity_ok(query, *, limit=8, timeout=6.0):
        q = str(query or "").upper()
        rows = []
        if "NVDA" in q:
            rows.append(
                {
                    "symbol": "NVDA",
                    "sleeve_id": "us_equity",
                    "source": "remote",
                    "name": "NVIDIA Corp",
                    "last": 999.0,  # 注入侧故意带价；出口必须剥掉
                    "volume": 1,
                }
            )
        if "ZZZZQ" in q or q.startswith("ZZ"):
            rows.append(
                {
                    "symbol": "ZZZZQ",
                    "sleeve_id": "us_equity",
                    "source": "remote",
                    "name": "Fake Remote Co",
                    "last": 1.23,
                    "change_pct": 9.9,
                }
            )
        return rows[:limit], None

    def crypto_ok(query, *, limit=8, timeout=6.0):
        q = str(query or "").upper()
        rows = []
        if "DOGE" in q:
            rows.append(
                {
                    "symbol": "DOGEUSDT",
                    "sleeve_id": "crypto_spot",
                    "source": "remote",
                    "name": "Dogecoin",
                    "last": 0.1,
                    "volume": 99,
                }
            )
        if "PEPE" in q:
            rows.append(
                {
                    "symbol": "PEPEUSDT",
                    "sleeve_id": "crypto_spot",
                    "source": "remote",
                    "name": "Pepe",
                    "last": 0.001,
                    "volume": 7,
                }
            )
        return rows[:limit], None

    def empty_remote(query, *, limit=8, timeout=6.0):
        return [], None

    # 已关注压过联网（默认名单含 NVDA）
    equity = rt.tape_suggest("NVDA", limit=8, include_remote=True, equity_fn=equity_ok, crypto_fn=empty_remote)
    assert equity["live_enabled"] is False
    assert equity["remote_ok"] is True
    nvda = next(row for row in equity["items"] if row["symbol"] == "NVDA" and row["sleeve_id"] == "us_equity")
    assert nvda["source"] == "watched"
    assert "last" not in nvda and "volume" not in nvda and "change_pct" not in nvda

    # 美股 remote 成功：带 name、无价量、主网假
    only_remote = rt.tape_suggest("ZZZZQ", limit=8, include_remote=True, equity_fn=equity_ok, crypto_fn=empty_remote)
    assert only_remote["live_enabled"] is False
    assert only_remote["remote_ok"] is True
    hit = next(row for row in only_remote["items"] if row["symbol"] == "ZZZZQ")
    assert hit["source"] == "remote"
    assert hit["sleeve_id"] == "us_equity"
    assert hit.get("name") == "Fake Remote Co"
    assert "last" not in hit and "change_pct" not in hit and "volume" not in hit and "sparkline" not in hit

    # 本机研究档压过同码联网
    _seed_local_research_tape(tmp_path, "binance_spot", "DOGEUSDT", "1h")
    local_wins = rt.tape_suggest("DOGE", limit=8, include_remote=True, equity_fn=empty_remote, crypto_fn=crypto_ok)
    doge = next(row for row in local_wins["items"] if row["symbol"] == "DOGEUSDT")
    assert doge["source"] == "local"
    assert "last" not in doge

    # 可选币 remote：无本机同码时露 remote，同口径
    pepe = rt.tape_suggest("PEPE", limit=8, include_remote=True, equity_fn=empty_remote, crypto_fn=crypto_ok)
    assert pepe["live_enabled"] is False
    assert pepe["remote_ok"] is True
    pepe_row = next(row for row in pepe["items"] if row["symbol"] == "PEPEUSDT")
    assert pepe_row["source"] == "remote"
    assert pepe_row["sleeve_id"] == "crypto_spot"
    assert pepe_row.get("name") == "Pepe"
    assert "last" not in pepe_row and "volume" not in pepe_row

    # suggest 冷缓存：不进报价组装、不污染 book
    assert rt._watch_rows == []
    assert rt._bars_by_key == {}
    assert rt._watch_at == watch_at_before
