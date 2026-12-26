from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.chat import format_overview
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.decision.rules import RuleDecisionPort
from pulsar.markets.quote_stream import (
    FIRST_SUBSCRIBE_BARS,
    StreamSession,
    StreamTarget,
    _binance_catchup,
    _ibkr_fail_reason,
    _open_binance_ws,
    connect_ibkr_stream,
    parse_binance_kline_event,
    subscription_targets,
)
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.research_snapshot import freeze_research_bars
from pulsar.markets.tapes import TapeStore
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.ports.market import Bar
from pulsar.research.second_sandbox import dump_spec, parse_ts
from pulsar.research.rsi.family import FactorSpec
from pulsar.runtime import build_runtime
from pulsar.sleeves import SCREEN, WATCHLISTS

ET = ZoneInfo("America/New_York")


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _bar(ts: datetime, close: float) -> Bar:
    return Bar(ts=ts, open=close, high=close + 1, low=close - 1, close=close, volume=10_000.0)


def _daily(start: date, n: int, close: float, tz=ET) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=tz) + timedelta(days=i)
        bars.append(_bar(ts, close + i))
    return bars


def _hours(start: datetime, n: int, close: float = 90_000.0) -> list[Bar]:
    return [_bar(start + timedelta(hours=i), close + i) for i in range(n)]


def _spec(fid: str = "rsi14_mr") -> FactorSpec:
    return FactorSpec(
        id=fid,
        name=fid,
        family="rsi",
        kind="rsi_mean_reversion",
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )


class ScriptedConnector:
    def __init__(
        self,
        *,
        ok: bool = True,
        reason: str | None = None,
        bars: list[tuple[str, Bar]] | None = None,
        missed: list[str] | None = None,
    ):
        self.ok = ok
        self.reason = reason
        self.bars = list(bars or [])
        self.missed_names = [str(name).upper() for name in (missed or [])]
        self.since: dict = {}
        self.symbols: list[str] = []
        self.stopped = False

    def __call__(self, targets, since_by_symbol, on_bar):
        self.since = dict(since_by_symbol)
        self.symbols = [item.symbol for item in targets]
        missed = [
            {"symbol": item.symbol, "reason": self.reason or "qualify_failed"}
            for item in targets
            if item.symbol in self.missed_names
        ]
        subscribed = [item.symbol for item in targets if item.symbol not in self.missed_names]
        if not self.ok or not subscribed:
            return StreamSession(
                ok=False,
                reason=self.reason or "unavailable",
                channel=targets[0].channel if targets else "",
                missed=[{"symbol": item.symbol, "reason": self.reason or "unavailable"} for item in targets],
            )
        by_market = {item.symbol: item.market_id for item in targets}
        for symbol, bar in self.bars:
            if symbol in self.missed_names or symbol not in by_market:
                continue
            on_bar(by_market[symbol], symbol, bar)
        return StreamSession(
            ok=True,
            subscribed=subscribed,
            missed=missed,
            _stop=lambda: setattr(self, "stopped", True),
        )


def _connectors(binance: ScriptedConnector, ibkr: ScriptedConnector) -> dict:
    return {"binance_public": binance, "ibkr": ibkr}


def _assert_stream_payload(body: dict, *, running: bool) -> None:
    assert body["running"] is running
    assert body["venue_touched"] is False
    assert body["orders"] is False
    assert body["wrote_research"] is False
    assert "subscribed" in body
    assert "not_subscribed" in body
    assert body["cache_root"]
    assert str(body["cache_root"]).endswith("realtime")
    assert isinstance(body.get("cache_last"), dict)


def test_pulse_runtime_can_start_and_stop(tmp_path: Path):
    rt = _runtime(tmp_path)
    btc = _bar(datetime(2026, 11, 19, 12, tzinfo=timezone.utc), 90_100.0)
    spy = _bar(datetime(2026, 11, 19, 11, tzinfo=ET), 670.0)
    bn = ScriptedConnector(bars=[("BTCUSDT", btc)])
    ib = ScriptedConnector(bars=[("SPY", spy)])
    started = rt.start_quote_stream(connectors=_connectors(bn, ib))
    assert started["ok"] is True
    assert started["running"] is True
    assert started["venue_touched"] is False
    assert started["orders"] is False
    assert started["wrote_research"] is False
    names = {row["symbol"] for row in started["subscribed"]}
    assert "BTCUSDT" in names
    assert "SPY" in names
    assert "MES" in names
    dispatched = rt.pulse_dispatch("quote_stream_status", {}, "实时行情", None)
    assert dispatched["running"] is True
    cache = RealtimeCache(tmp_path)
    assert cache.last_ts("binance_spot", "BTCUSDT", "1h") == btc.ts
    assert cache.last_ts("ibkr_equity", "SPY", "1h") == spy.ts
    stopped = rt.pulse_dispatch("stop_quote_stream", {}, "停止订阅", None)
    assert stopped["running"] is False
    assert bn.stopped is True
    assert ib.stopped is True
    assert cache.last_ts("binance_spot", "BTCUSDT", "1h") == btc.ts


def test_quote_stream_http_start_stop_matches_runtime(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector()
    rt.start_quote_stream = lambda connectors=None: rt._get_quote_stream().start(
        connectors=_connectors(bn, ib)
    )
    client = TestClient(create_app(rt))

    idle = client.get("/v1/quote-stream")
    assert idle.status_code == 200
    idle_body = idle.json()
    _assert_stream_payload(idle_body, running=False)
    assert idle_body["subscribed"] == []
    assert idle_body["not_subscribed"] == []
    assert idle_body["running"] == rt.quote_stream_status()["running"]

    started = client.post("/v1/quote-stream/start")
    assert started.status_code == 200
    started_body = started.json()
    _assert_stream_payload(started_body, running=True)
    names = {row["symbol"] for row in started_body["subscribed"]}
    assert "BTCUSDT" in names
    assert "SPY" in names
    via_rt = rt.quote_stream_status()
    assert started_body["running"] == via_rt["running"]
    assert {row["symbol"] for row in started_body["subscribed"]} == {
        row["symbol"] for row in via_rt["subscribed"]
    }

    status = client.get("/v1/quote-stream")
    assert status.status_code == 200
    status_body = status.json()
    _assert_stream_payload(status_body, running=True)
    assert status_body["running"] == rt.quote_stream_status()["running"]

    stopped = client.post("/v1/quote-stream/stop")
    assert stopped.status_code == 200
    stopped_body = stopped.json()
    _assert_stream_payload(stopped_body, running=False)
    assert bn.stopped is True
    assert ib.stopped is True
    assert stopped_body["running"] == rt.quote_stream_status()["running"]
    assert rt.quote_stream_status()["running"] is False


def test_home_quote_stream_button_uses_stream_endpoints_not_research(tmp_path: Path):
    rt = _runtime(tmp_path)
    html = TestClient(create_app(rt)).get("/").text
    assert 'id="pulse-quote-stream"' not in html
    composer = html.split('id="composer"', 1)[1].split('id="asteroid-dialog"', 1)[0]
    assert 'id="pulse-quote-stream"' not in composer
    assert 'id="sputnik-quote-stream"' not in composer
    sputnik = html.split('id="sputnik-market-watch"', 1)[1].split('id="sputnik-archive"', 1)[0]
    assert 'id="sputnik-quote-stream"' in sputnik
    assert 'id="sputnik-quote-detail"' in sputnik
    assert 'id="sputnik-quote-missing"' in sputnik
    assert 'data-stream-state="stopped"' in sputnik
    assert 'class="quote-state-dot"' in sputnik
    actions = html.split('id="asteroid-actions"', 1)[1].split("</div>", 1)[0]
    assert "quote-stream" not in actions
    assert "关注行情 · 已订阅" in html
    assert "部分订阅" in html
    assert "pill-tape" in html
    assert "pop-tape" in html
    toggle = html.split("async function toggleQuoteStream", 1)[1].split("</script>", 1)[0]
    assert "/v1/quote-stream/" in toggle
    assert "/v1/research" not in toggle
    load = html.split("async function loadQuoteStream", 1)[1].split("async function toggleQuoteStream", 1)[0]
    assert "/v1/quote-stream" in load
    assert "/v1/research" not in load


def test_rule_chat_routes_subscribe_verbs(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector(ok=False, reason="tws_unavailable")
    rt.start_quote_stream = lambda connectors=None: rt._get_quote_stream().start(connectors=_connectors(bn, ib))
    events = list(rt._rule_chat_events("开始订阅"))
    assert [event.get("name") for event in events if event.get("type") == "tool"] == ["start_quote_stream"]
    done = next(event for event in events if event.get("type") == "done")
    assert done["result"]["tool"] == "start_quote_stream"
    assert "短缓存" in done["result"]["reply"]
    assert "TWS" in done["result"]["reply"] or "tws_unavailable" in done["result"]["reply"] or "没订上" in done["result"]["reply"]
    status = list(rt._rule_chat_events("实时行情"))
    assert status[-1]["result"]["tool"] == "quote_stream_status"
    stop = list(rt._rule_chat_events("停止订阅"))
    assert stop[-1]["result"]["tool"] == "stop_quote_stream"


def test_chat_rules_pick_subscribe_tools():
    port = RuleDecisionPort()
    options = {
        "overview": "o",
        "start_research": "s",
        "start_quote_stream": "a",
        "stop_quote_stream": "b",
        "quote_stream_status": "c",
        "paper_trade": "p",
    }
    start = port.decide(
        DecisionRequest(
            state={"intent": "开始订阅", "text": "开始订阅"},
            questions={"chat_tool": Question(type="choice", instructions="Pick the operator tool", options=options)},
        )
    )
    assert start.answers["chat_tool"].selected == "start_quote_stream"
    stop = port.decide(
        DecisionRequest(
            state={"intent": "停止订阅", "text": "停止订阅"},
            questions={"chat_tool": Question(type="choice", instructions="Pick the operator tool", options=options)},
        )
    )
    assert stop.answers["chat_tool"].selected == "stop_quote_stream"
    status = port.decide(
        DecisionRequest(
            state={"intent": "实时行情", "text": "实时行情"},
            questions={"chat_tool": Question(type="choice", instructions="Pick the operator tool", options=options)},
        )
    )
    assert status.answers["chat_tool"].selected == "quote_stream_status"


def test_estimate_report_promote_extend_sandbox_do_not_start_stream(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT", "1h", _hours(datetime(2026, 11, 10, 9, tzinfo=timezone.utc), 12), tape="binance_public"
    )
    opened = {"n": 0}

    def trap(*_args, **_kwargs):
        opened["n"] += 1
        raise AssertionError("quote stream must stay closed")

    monkeypatch.setattr(rt, "start_quote_stream", trap)
    before = rt.quote_stream_status()
    assert before["running"] is False
    rt.pulse_dispatch("start_research", {}, "开始研究", None)
    rt.propose_self_improve("global")
    rt.extend_btcusdt_hourly = lambda **_k: {"ok": True, "extended": [], "paper_fills": []}
    rt.pulse_dispatch("extend_btcusdt_hourly", {}, "续小时线", None)
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    client = TestClient(create_app(rt))
    assert client.get("/v1/quote-stream").json()["running"] is False
    assert client.post("/v1/research").status_code == 200
    assert client.post("/v1/sandbox/advance", json={"asteroid_id": "ast_rsi14_mr_crypto_spot"}).status_code == 200
    assert opened["n"] == 0
    assert rt.quote_stream_status()["running"] is False
    assert client.get("/v1/quote-stream").json()["running"] is False


def test_only_watchlist_not_screen_mining_or_extra_local_tapes(tmp_path: Path):
    TapeStore(tmp_path, "binance_spot").save(
        "XRPUSDT", "1h", _hours(datetime(2026, 11, 1, tzinfo=timezone.utc), 4), tape="binance_public"
    )
    TapeStore(tmp_path, "ibkr_equity").save(
        "INTC", "1h", _hours(datetime(2026, 11, 19, 9, tzinfo=ET), 4), tape="ibkr"
    )
    TapeStore(tmp_path, "ibkr_futures").save("MNQ", "1d", _daily(date(2026, 1, 1), 8, 18_000.0), tape="ibkr")
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector()
    out = rt.start_quote_stream(connectors=_connectors(bn, ib))
    names = {row["symbol"] for row in out["targets"]}
    assert "BTCUSDT" in names
    assert "SPY" in names
    assert "MES" in names
    assert "XRPUSDT" not in names
    assert "INTC" not in names
    assert "MNQ" not in names
    assert "INTC" in SCREEN["us_equity"]
    assert "MNQ" in SCREEN["us_future"]
    assert "XRPUSDT" not in WATCHLISTS["crypto_spot"]
    assert set(bn.symbols) <= set(WATCHLISTS["crypto_spot"])
    assert "MES" in ib.symbols
    assert "MNQ" not in ib.symbols


def test_writes_short_cache_not_research_archive_or_snapshot(tmp_path: Path):
    daily = _daily(date(2026, 11, 1), 10, 650.0)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    frozen = freeze_research_bars(
        tmp_path,
        symbol="SPY",
        timeframe="1d",
        venue="ibkr_equity",
        bars=daily,
        tape="ibkr",
    )
    snap_path = tmp_path / "research_snapshots" / f"{frozen['snapshot_id']}.json"
    snap_before = snap_path.read_text(encoding="utf-8")
    tape_before = (tmp_path / "tapes" / "ibkr_equity" / "SPY_1d.json").read_text(encoding="utf-8")
    spy_h = _bar(datetime(2026, 11, 19, 11, tzinfo=ET), 999.0)
    bn = ScriptedConnector()
    ib = ScriptedConnector(bars=[("SPY", spy_h)])
    rt = _runtime(tmp_path)
    rt.start_quote_stream(connectors=_connectors(bn, ib))
    cache = RealtimeCache(tmp_path)
    packed = cache.load("ibkr_equity", "SPY", "1h")
    assert packed is not None
    assert packed["bars"][-1].close == 999.0
    assert packed["kind"] == "realtime_cache"
    assert (tmp_path / "tapes" / "ibkr_equity" / "SPY_1d.json").read_text(encoding="utf-8") == tape_before
    assert snap_path.read_text(encoding="utf-8") == snap_before
    assert not (tmp_path / "tapes" / "ibkr_equity" / "SPY_1h.json").exists()


def test_disconnect_resumes_from_last_cached_bar_and_does_not_overwrite(tmp_path: Path):
    first = _bar(datetime(2026, 11, 19, 10, tzinfo=ET), 100.0)
    same = _bar(datetime(2026, 11, 19, 10, tzinfo=ET), 555.0)
    nxt = _bar(datetime(2026, 11, 19, 11, tzinfo=ET), 101.0)
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector(bars=[("SPY", first)])
    rt.start_quote_stream(connectors=_connectors(bn, ib))
    rt.stop_quote_stream()
    ib2 = ScriptedConnector(bars=[("SPY", same), ("SPY", nxt)])
    rt.start_quote_stream(connectors=_connectors(ScriptedConnector(), ib2))
    assert ib2.since["SPY"] == first.ts
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "SPY", "1h")
    assert packed is not None
    assert packed["bars"][-2].close == 100.0
    assert packed["bars"][-1].close == 101.0
    assert packed["n"] == 2


def test_unavailable_channel_does_not_pretend_to_subscribe(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector(ok=False, reason="binance_stream_unavailable")
    ib = ScriptedConnector(ok=False, reason="tws_unavailable")
    out = rt.start_quote_stream(connectors=_connectors(bn, ib))
    assert out["running"] is False
    assert out["subscribed"] == []
    reasons = {row["symbol"]: row["reason"] for row in out["not_subscribed"]}
    assert reasons["BTCUSDT"] == "binance_stream_unavailable"
    assert reasons["SPY"] == "tws_unavailable"
    assert reasons["MES"] == "tws_unavailable"
    cache = RealtimeCache(tmp_path)
    assert cache.last_ts("binance_spot", "BTCUSDT", "1h") is None
    assert cache.last_ts("ibkr_equity", "SPY", "1h") is None
    assert cache.last_ts("ibkr_futures", "MES", "1h") is None


def test_failed_start_reply_lists_misses_not_stopped(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector(ok=False, reason="binance_stream_unavailable")
    ib = ScriptedConnector(ok=False, reason="tws_unavailable")
    rt.start_quote_stream = lambda connectors=None: rt._get_quote_stream().start(connectors=_connectors(bn, ib))
    events = list(rt._rule_chat_events("开始订阅"))
    reply = str((events[-1].get("result") or {}).get("reply") or "")
    assert "没订上" in reply
    assert "已停止" not in reply
    assert "tws_unavailable" in reply
    assert "binance_stream_unavailable" in reply


def test_stop_reply_says_stopped_not_never_opened(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector()
    rt.start_quote_stream = lambda connectors=None: rt._get_quote_stream().start(connectors=_connectors(bn, ib))
    list(rt._rule_chat_events("开始订阅"))
    events = list(rt._rule_chat_events("停止订阅"))
    reply = str((events[-1].get("result") or {}).get("reply") or "")
    assert "已停止" in reply
    assert "短缓存还在" in reply
    assert "没有打开" not in reply
    status = rt.quote_stream_status()
    assert status["running"] is False
    assert status["stopped"] is True


def test_all_names_unqualified_keeps_qualify_failed(tmp_path: Path):
    rt = _runtime(tmp_path)

    def ibkr_all_missed(targets, _since, _on_bar):
        return StreamSession(
            ok=False,
            reason="qualify_failed",
            channel="ibkr",
            subscribed=[],
            missed=[{"symbol": item.symbol, "reason": "qualify_failed"} for item in targets],
        )

    out = rt.start_quote_stream(
        connectors={"binance_public": ScriptedConnector(), "ibkr": ibkr_all_missed}
    )
    reasons = {row["symbol"]: row["reason"] for row in out["not_subscribed"]}
    names = {row["symbol"] for row in out["subscribed"]}
    assert "BTCUSDT" in names
    assert "SPY" not in names
    assert "MES" not in names
    assert reasons["SPY"] == "qualify_failed"
    assert reasons["MES"] == "qualify_failed"
    assert reasons["SPY"] != "tws_unavailable"
    assert reasons["MES"] != "tws_unavailable"


def test_channel_ok_but_one_name_unqualified_is_not_subscribed(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = ScriptedConnector()
    ib = ScriptedConnector(missed=["AAPL"], bars=[("SPY", _bar(datetime(2026, 11, 19, 11, tzinfo=ET), 670.0))])
    out = rt.start_quote_stream(connectors=_connectors(bn, ib))
    names = {row["symbol"] for row in out["subscribed"]}
    missed = {row["symbol"]: row["reason"] for row in out["not_subscribed"]}
    assert "SPY" in names
    assert "AAPL" not in names
    assert "AAPL" in missed
    cache = RealtimeCache(tmp_path)
    assert cache.last_ts("ibkr_equity", "SPY", "1h") is not None
    assert cache.last_ts("ibkr_equity", "AAPL", "1h") is None


def test_stops_do_not_use_watchlist_hourly_or_short_cache(tmp_path: Path):
    hourly = _hours(datetime(2026, 11, 19, 9, tzinfo=ET), 3, close=100.0)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1h", hourly, tape="ibkr")
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1h",
        [_bar(datetime(2026, 11, 20, 10, tzinfo=ET), 90.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.patch_asteroid("ast_rsi14_mr_us_equity", {"stop_loss_pct": 0.03, "take_profit_pct": 0.06})
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt.db.add_order(
        {
            "id": "eq-1",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1.0,
            "price": 800.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": "ast_rsi14_mr_us_equity",
            "tape": "ibkr",
            "sandbox": "second",
            "ts": "2026-11-16T00:00:00-05:00",
        }
    )
    fills = rt._apply_stops({"us_equity"})
    assert fills == []


def test_second_sandbox_uses_research_daily_not_watchlist_hourly_or_short_cache(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, 650.0)  # last 2026-11-16, five natural years
    hourly = _hours(datetime(2026, 11, 19, 9, tzinfo=ET), 3)  # last 11:00 ET
    hourly[-1] = _bar(datetime(2026, 11, 19, 11, tzinfo=ET), 9_999.0)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1h", hourly, tape="ibkr")
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1h",
        [_bar(datetime(2026, 11, 20, 10, tzinfo=ET), 8_888.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_us_equity",
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(_spec())]},
        daily[-4].ts.isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    candle_tf: list[str] = []
    equity = rt.markets.get("ibkr_equity")
    orig = equity.candles

    def wrapped(symbol, timeframe="1h", limit=500):
        candle_tf.append(str(timeframe))
        return orig(symbol, timeframe=timeframe, limit=limit)

    equity.candles = wrapped
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_us_equity")
    assert out["fills"]
    assert "1h" not in candle_tf
    assert all(str(row.get("tape") or "") in {"ibkr_stored", "ibkr"} for row in out["fills"])
    assert all(str(row.get("tape") or "") != "synthetic" for row in out["fills"])
    prices = [float(row["price"]) for row in out["fills"]]
    assert all(price not in {9_999.0, 8_888.0} for price in prices)
    assert all(abs(price - 9_999.0) > 1 for price in prices)
    assert all(abs(price - 8_888.0) > 1 for price in prices)
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_us_equity")
    replay = parse_ts(freeze["last_replay_ts"])
    assert replay is not None
    assert replay.date() == daily[-1].ts.date()
    assert replay.date() != date(2026, 11, 19)


def test_second_sandbox_btc_uses_research_hourly_not_short_cache(tmp_path: Path, monkeypatch):
    research = _hours(datetime(2026, 11, 10, 9, tzinfo=timezone.utc), 8)
    TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", research, tape="binance_public")
    RealtimeCache(tmp_path).append(
        "binance_spot",
        "BTCUSDT",
        "1h",
        [_bar(datetime(2026, 11, 19, 17, tzinfo=timezone.utc), 12_345.0)],
        "binance_public",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(_spec())]},
        research[2].ts.isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["fills"]
    assert all(str(row.get("tape") or "") in {"binance_stored", "binance_public"} for row in out["fills"])
    assert all(str(row.get("tape") or "") != "synthetic" for row in out["fills"])
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot")
    assert parse_ts(freeze["last_replay_ts"]) == research[-1].ts
    assert parse_ts(freeze["last_replay_ts"]).date() != date(2026, 11, 19)
    assert all(float(row["price"]) != 12_345.0 for row in out["fills"])


def test_extend_does_not_write_short_cache(tmp_path: Path, monkeypatch):
    TapeStore(tmp_path, "binance_spot").save(
        "BTCUSDT", "1h", _hours(datetime(2026, 11, 10, 9, tzinfo=timezone.utc), 4), tape="binance_public"
    )
    monkeypatch.setattr("pulsar.markets.sleeve_tape_extend.ping_binance", lambda: {"ok": True})
    monkeypatch.setattr(
        "pulsar.markets.sleeve_tape_extend.fetch_binance_klines",
        lambda *a, **k: _hours(datetime(2026, 11, 10, 13, tzinfo=timezone.utc), 2),
    )
    rt = _runtime(tmp_path)
    rt.extend_btcusdt_hourly(freeze=False)
    assert RealtimeCache(tmp_path).load("binance_spot", "BTCUSDT", "1h") is None
    assert TapeStore(tmp_path, "binance_spot").load("BTCUSDT", "1h") is not None


def test_worker_cannot_start_or_stop_quote_stream(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt._in_worker = True
    started = rt.pulse_dispatch("start_quote_stream", {}, "开始订阅", None)
    stopped = rt.pulse_dispatch("stop_quote_stream", {}, "停止订阅", None)
    assert started == {"ok": False, "reason": "worker_forbidden", "tool": "start_quote_stream"}
    assert stopped == {"ok": False, "reason": "worker_forbidden", "tool": "stop_quote_stream"}
    assert rt.quote_stream_status()["running"] is False
    rt._in_worker = False


def test_second_sandbox_mes_uses_research_daily_not_hourly_or_cache(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, 5_000.0)
    hourly = _hours(datetime(2026, 11, 19, 9, tzinfo=ET), 3, close=9_999.0)
    TapeStore(tmp_path, "ibkr_futures").save("MES", "1d", daily, tape="ibkr")
    TapeStore(tmp_path, "ibkr_futures").save("MES", "1h", hourly, tape="ibkr")
    RealtimeCache(tmp_path).append(
        "ibkr_futures",
        "MES",
        "1h",
        [_bar(datetime(2026, 11, 20, 10, tzinfo=ET), 8_888.0)],
        "ibkr",
    )
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "us_future", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_us_future",
        "rsi14_mr",
        "us_future",
        {"legs": [dump_spec(_spec())]},
        daily[-4].ts.isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_us_future")
    assert out["fills"]
    prices = [float(row["price"]) for row in out["fills"]]
    assert all(price not in {9_999.0, 8_888.0} for price in prices)
    freeze = rt.db.get_sandbox_freeze("ast_rsi14_mr_us_future")
    replay = parse_ts(freeze["last_replay_ts"])
    assert replay is not None
    assert replay.date() == daily[-1].ts.date()
    assert replay.date() != date(2026, 11, 19)


def test_agenda_allows_quote_stream_tools():
    parsed, err = accept_agenda({"steps": [{"tool": "start_quote_stream"}, {"tool": "quote_stream_status"}]})
    assert err is None
    assert parsed["steps"][0]["tool"] == "start_quote_stream"


def test_binance_ws_skips_system_proxy(monkeypatch):
    seen: dict = {}

    class Dummy:
        def close(self) -> None:
            return None

    def fake_connect(url, **kwargs):
        seen["url"] = url
        seen["kwargs"] = kwargs
        return Dummy()

    monkeypatch.setattr("websockets.sync.client.connect", fake_connect)
    ws = _open_binance_ws("wss://data-stream.binance.vision/stream?streams=btcusdt@kline_1h")
    assert seen["kwargs"].get("proxy") is None
    ws.close()


def test_ibkr_fail_reason_does_not_call_up_tws_when_handshake_stalls():
    assert _ibkr_fail_reason(connected=False, subscribed=[], missed=[]) == "tws_unavailable"
    assert (
        _ibkr_fail_reason(
            connected=True,
            subscribed=[],
            missed=[{"symbol": "SPY", "reason": "qualify_failed"}],
        )
        == "qualify_failed"
    )
    assert _ibkr_fail_reason(connected=True, subscribed=["SPY"], missed=[]) == "handshake_timeout"


def test_ibkr_handshake_timeout_disconnects(monkeypatch, tmp_path: Path):
    import threading

    import pulsar.markets.quote_stream as qs

    released = threading.Event()

    class FakeIB:
        def __init__(self) -> None:
            self.disconnected = False

        def disconnect(self) -> None:
            self.disconnected = True
            released.set()

        def isConnected(self) -> bool:
            return not self.disconnected

        def qualifyContracts(self, *_args, **_kwargs):
            released.wait(timeout=30)
            raise RuntimeError("disconnected")

    fake = FakeIB()
    monkeypatch.setattr(qs, "IBKR_READY_TIMEOUT", 0.2)
    monkeypatch.setattr(
        "pulsar.markets.remote.ping_ibkr",
        lambda *_a, **_k: {"ok": True, "host": "127.0.0.1"},
    )
    monkeypatch.setattr(
        "pulsar.markets.remote.connect_ibkr_readonly",
        lambda *_a, **_k: (fake, "127.0.0.1"),
    )
    target = StreamTarget(
        sleeve_id="us_equity",
        market_id="ibkr_equity",
        channel="ibkr",
        symbol="SPY",
        timeframe="1h",
        tape="ibkr",
    )
    session = connect_ibkr_stream(
        [target],
        {},
        lambda *_a: None,
        Settings(pulsar_data_dir=tmp_path, ibkr_enabled=False, pulsar_db_path=tmp_path / "p.db"),
    )
    assert session.ok is False
    assert session.reason == "handshake_timeout"
    assert fake.disconnected is True


def test_ibkr_handshake_timeout_disconnects_without_ib_insync(monkeypatch, tmp_path: Path):
    import sys

    import pulsar.markets.quote_stream as qs

    class FakeIB:
        def __init__(self) -> None:
            self.disconnected = False

        def disconnect(self) -> None:
            self.disconnected = True

        def isConnected(self) -> bool:
            return not self.disconnected

    fake = FakeIB()
    monkeypatch.setitem(sys.modules, "ib_insync", None)
    monkeypatch.setattr(qs, "IBKR_READY_TIMEOUT", 0.2)
    monkeypatch.setattr(
        "pulsar.markets.remote.ping_ibkr",
        lambda *_a, **_k: {"ok": True, "host": "127.0.0.1"},
    )
    monkeypatch.setattr(
        "pulsar.markets.remote.connect_ibkr_readonly",
        lambda *_a, **_k: (fake, "127.0.0.1"),
    )
    target = StreamTarget(
        sleeve_id="us_equity",
        market_id="ibkr_equity",
        channel="ibkr",
        symbol="SPY",
        timeframe="1h",
        tape="ibkr",
    )
    session = connect_ibkr_stream(
        [target],
        {},
        lambda *_a: None,
        Settings(pulsar_data_dir=tmp_path, ibkr_enabled=False, pulsar_db_path=tmp_path / "p.db"),
    )
    assert session.ok is False
    assert session.reason == "handshake_timeout"
    assert fake.disconnected is True


def test_closed_binance_kline_parses_open_kline_is_ignored():
    open_evt = {"data": {"k": {"t": 1_000, "s": "BTCUSDT", "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3", "x": False}}}
    closed = {"data": {"k": {"t": 1_700_000_000_000, "s": "BTCUSDT", "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3", "x": True}}}
    assert parse_binance_kline_event(open_evt) is None
    parsed = parse_binance_kline_event(closed)
    assert parsed is not None
    symbol, bar = parsed
    assert symbol == "BTCUSDT"
    assert bar.close == 1.5


def test_subscription_targets_skip_mnq_even_if_listed():
    targets = subscription_targets({"us_future": ("MES", "MNQ"), "us_equity": ("SPY",), "crypto_spot": ("BTCUSDT", "XRPUSDT")})
    names = {item.symbol for item in targets}
    assert "MES" in names
    assert "MNQ" not in names
    assert "SPY" in names
    assert "BTCUSDT" in names
    assert "XRPUSDT" in names


def _btc_target() -> StreamTarget:
    return StreamTarget(
        sleeve_id="crypto_spot",
        market_id="binance_spot",
        channel="binance_public",
        symbol="BTCUSDT",
        timeframe="1h",
        tape="binance_public",
    )


def test_binance_catchup_writes_closed_hours_when_cache_empty(monkeypatch):
    closed = datetime(2026, 11, 20, 15, tzinfo=timezone.utc)
    forming = closed + timedelta(hours=1)
    earlier = closed - timedelta(hours=1)
    monkeypatch.setattr(
        "pulsar.markets.sleeve_tape_extend.last_completed_crypto_hour",
        lambda now=None: closed,
    )
    fetched: dict = {}

    def fake_fetch(symbol, timeframe="1h", since=None, end=None, limit=500, **_kwargs):
        fetched.update(symbol=symbol, timeframe=timeframe, since=since, end=end, limit=limit)
        return [_bar(earlier, 90_000.0), _bar(closed, 90_100.0), _bar(forming, 90_200.0)]

    monkeypatch.setattr("pulsar.markets.remote.fetch_binance_klines", fake_fetch)
    seen: list[datetime] = []
    _binance_catchup([_btc_target()], {}, lambda _m, _s, bar: seen.append(bar.ts))
    assert fetched["since"] is None
    assert fetched["end"] == closed
    assert fetched["limit"] == FIRST_SUBSCRIBE_BARS
    assert seen == [earlier, closed]
    assert forming not in seen


def test_binance_catchup_skips_bars_at_or_before_edge(monkeypatch):
    closed = datetime(2026, 11, 20, 15, tzinfo=timezone.utc)
    edge = datetime(2026, 11, 20, 13, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "pulsar.markets.sleeve_tape_extend.last_completed_crypto_hour",
        lambda now=None: closed,
    )

    def fake_fetch(symbol, timeframe="1h", since=None, end=None, limit=500, **_kwargs):
        assert since == edge
        assert end == closed
        return [
            _bar(edge, 1.0),
            _bar(datetime(2026, 11, 20, 14, tzinfo=timezone.utc), 2.0),
            _bar(closed, 3.0),
            _bar(closed + timedelta(hours=1), 4.0),
        ]

    monkeypatch.setattr("pulsar.markets.remote.fetch_binance_klines", fake_fetch)
    seen: list[float] = []
    _binance_catchup(
        [_btc_target()],
        {"BTCUSDT": edge},
        lambda _m, _s, bar: seen.append(bar.close),
    )
    assert seen == [2.0, 3.0]


def test_idle_overview_reads_existing_short_cache_cursor(tmp_path: Path):
    ts = datetime(2026, 11, 20, 15, tzinfo=timezone.utc)
    RealtimeCache(tmp_path).append(
        "binance_spot",
        "BTCUSDT",
        "1h",
        [_bar(ts, 90_100.0)],
        "binance_public",
    )
    rt = _runtime(tmp_path)
    opened = {"n": 0}

    def trap(*_args, **_kwargs):
        opened["n"] += 1
        raise AssertionError("idle cache cursor must not start the quote stream")

    rt.start_quote_stream = trap
    status = rt.quote_stream_status()
    ov = rt.overview()
    assert status["running"] is False
    assert ov["quote_stream"]["running"] is False
    assert status["cache_last"]["BTCUSDT"] == ts.isoformat()
    assert ov["quote_stream"]["cache_last"]["BTCUSDT"] == ts.isoformat()
    text = format_overview(ov)
    assert "BTCUSDT" in text
    assert "短缓存还没有已收盘K线" not in text
    assert opened["n"] == 0
    assert rt.quote_stream_status()["running"] is False


def test_overview_speaks_loop_and_does_not_start_stream(tmp_path: Path):
    rt = _runtime(tmp_path)
    opened = {"n": 0}

    def trap(*_args, **_kwargs):
        opened["n"] += 1
        raise AssertionError("overview must not start the quote stream")

    rt.start_quote_stream = trap
    ov = rt.overview()
    assert ov["quote_stream"]["running"] is False
    assert ov["quote_stream"]["wrote_research"] is False
    assert isinstance(ov["quote_stream"].get("cache_last"), dict)
    assert rt.quote_stream_status()["running"] is False
    text = format_overview(ov)
    assert "盈透纸面下单和主网都还没开权" in text
    assert "实时行情没有打开" in text
    assert "短缓存还没有已收盘K线" in text
    assert opened["n"] == 0


def test_format_overview_mentions_freeze_follow_and_short_cache():
    text = format_overview(
        {
            "live_enabled": False,
            "kill": {},
            "accounts": [],
            "sandbox": {
                "freezes": [
                    {
                        "name": "RSI(14)",
                        "sleeve_id": "crypto_spot",
                        "second_sample_n": 8,
                        "fill_n": 0,
                    }
                ],
                "by_sleeve": {"crypto_spot": 8, "us_equity": 0, "us_future": 0},
                "second_sample_n": 8,
                "fill_n": 0,
                "auto_follow": True,
            },
            "quote_stream": {
                "running": False,
                "cache_last": {"BTCUSDT": "2026-11-20T15:00:00+00:00"},
            },
            "board": [],
            "asteroids": [],
        }
    )
    assert "冻住 1 条" in text
    assert "BTC 现货第二段 8 根" in text
    assert "合计 8 根" in text
    assert "服务会自己跟进对照。还在等下一根真 K 线落下来" in text
    assert "不会拿去准许盈透纸面" in text
    assert "第一沙箱只拉行情" in text
    assert "未开主网" in text
    assert "实时行情没有打开" in text
    assert "BTCUSDT" in text
    assert "短缓存还没有已收盘K线" not in text
