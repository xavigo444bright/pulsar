"""从冻结时点重放已收完的分钟。时点不动，没有分钟就不用日线成交。"""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pulsar.agents.agenda import accept_agenda
from pulsar.agents.thought_chain import ThoughtChain
from pulsar.config import Settings
from pulsar.decision.rules import RuleDecisionPort
from pulsar.markets.minute_screen import load_minute_screen
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.sandbox import costs_for, quote_fill
from pulsar.markets.tapes import TapeStore
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.ports.market import Bar
from pulsar.research.fills import SLICE_PCT, affordable_lot_qty
from pulsar.research.ledger import books_by_symbol, cash_from_orders, equity_from_books
from pulsar.research.planet import size_mult
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import bar_ts, dump_spec, parse_ts
from pulsar.runtime import REPLAY_NO_MINUTE, build_runtime
from pulsar.sleeves import SLEEVE_BY_ID

ET = ZoneInfo("America/New_York")
AID = "ast_rsi14_mr_us_equity"
SENTENCE = "从冻结时点重放已收完的分钟。冻结时点没改。没有这段分钟，没有用日线代替。"


def _daily(start: date, n: int, close: float = 100.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = close + (i % 7)
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1_000.0))
    return bars


def _minute(ts: datetime, open_px: float, close_px: float | None = None) -> Bar:
    close = open_px if close_px is None else close_px
    return Bar(ts=ts, open=open_px, high=max(open_px, close) + 0.5, low=min(open_px, close) - 0.5, close=close, volume=1_000.0)


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.ensure_seed_asteroids()
    return rt


def _forbid_remote(monkeypatch, rt, *, block_advance: bool = True) -> None:
    def boom(*_args, **_kwargs):
        raise AssertionError("重放不能推进日线，也不能打开行情或请求交易所")

    if block_advance:
        monkeypatch.setattr(rt, "advance_second_sandbox", boom)
    monkeypatch.setattr(rt, "start_quote_stream", boom)
    monkeypatch.setattr("pulsar.markets.remote.fetch_ibkr_bars", boom)
    monkeypatch.setattr("pulsar.markets.remote.fetch_binance_klines", boom)


def _freeze(rt, cutoff: datetime, monkeypatch) -> dict:
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.upsert_sandbox_freeze(
        AID,
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)], "style": "conservative"},
        cutoff.isoformat(),
    )
    rt.db.update_sandbox_replay(
        AID,
        "2026-12-03T00:00:00+00:00",
        {
            "SPY": {
                "side": "buy",
                "qty": 1,
                "sign": 1,
                "signal_ts": "2026-12-03T00:00:00+00:00",
            }
        },
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    return rt.db.get_sandbox_freeze(AID)


def _order(rt, order_id: str, ts: str, qty: float, price: float) -> None:
    rt.db.add_order(
        {
            "id": order_id,
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": qty,
            "price": price,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": AID,
            "tape": "ibkr_stored",
            "ts": ts,
            "sandbox": "second",
        }
    )


def _public(rt) -> dict:
    rows = rt.sandbox_public()["freezes"]
    return next(row for row in rows if row["asteroid_id"] == AID)


def _spy_qty(books: list[dict]) -> float:
    for book in books:
        if book.get("symbol") == "SPY":
            return float(book.get("quantity") or 0)
    return 0.0


def _net(rows: list[dict]) -> float:
    total = 0.0
    for row in rows:
        if row.get("symbol") != "SPY":
            continue
        qty = float(row.get("quantity") or 0)
        total += qty if row.get("side") == "buy" else -qty
    return total


def test_replay_phrase_does_not_push_the_daily_book(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    called: list[str] = []

    def stub(*_args, **_kwargs):
        called.append("advance")
        return {"ok": True, "fills": [], "skipped": [], "walked": [], "reports": []}

    monkeypatch.setattr(rt, "advance_second_sandbox", stub)
    for text in ("从冻结时点重跑", "请重放分钟", "第二沙箱重跑"):
        called.clear()
        events = list(rt._rule_chat_events(text))
        tools = [event.get("name") for event in events if event.get("type") == "tool"]
        done = next(event for event in events if event.get("type") == "done")
        assert tools == ["propose_goal"]
        assert done["result"]["tool"] == "propose_goal"
        assert done["result"]["data"]["need_grant"] is True
        assert called == []
    events = list(rt._rule_chat_events("买卖实测"))
    assert [event.get("name") for event in events if event.get("type") == "tool"] == ["paper_trade"]
    assert called == ["advance"]


def test_rules_prefer_replay_over_the_daily_walk():
    port = RuleDecisionPort()
    options = {
        "overview": "o",
        "paper_trade": "p",
        "advance_second_sandbox": "a",
        "replay_frozen_execution": "r",
    }

    def chosen(text: str) -> str:
        resp = port.decide(
            DecisionRequest(
                state={"intent": text, "text": text},
                questions={"chat_tool": Question(type="choice", instructions="选工具", options=options)},
            )
        )
        return resp.answers["chat_tool"].selected  # type: ignore[union-attr]

    assert chosen("第二沙箱重跑") == "replay_frozen_execution"
    assert chosen("从冻结时点重跑") == "replay_frozen_execution"
    assert chosen("请做对照推进") == "paper_trade"


def test_replay_is_a_state_change_like_the_second_sandbox():
    blocked = ThoughtChain("从冻结时点重跑")
    denial = blocked.block("replay_frozen_execution")
    assert denial is not None and denial["reason"] == "check_missing"
    blocked.apply("note_check", {"items": [{"kind": "动手", "what": "从冻结时点重跑"}]})
    waiting = blocked.block("replay_frozen_execution")
    assert waiting is not None and waiting["reason"] == "explain_first"
    blocked.apply("note_reading", {"text": "先说明，再从冻结时点重放。"})
    assert blocked.block("replay_frozen_execution") is None

    daily = ThoughtChain("推进第二沙箱")
    daily.apply("note_check", {"items": [{"kind": "动手", "what": "推进第二沙箱"}]})
    daily.apply("note_reading", {"text": "推进日线对照。"})
    assert daily.block("advance_second_sandbox") is None
    assert daily.block("replay_frozen_execution") is not None

    named = ThoughtChain("第二沙箱重跑")
    named.apply("note_check", {"items": [{"kind": "动手", "what": "第二沙箱重跑"}]})
    named.apply("note_reading", {"text": "从冻结时点重放分钟。"})
    assert named.block("replay_frozen_execution") is None
    assert named.block("advance_second_sandbox") is not None

    accepted, err = accept_agenda(
        {"steps": [{"tool": "replay_frozen_execution", "detail": "从冻结时点重跑"}]}
    )
    assert err is None
    assert accepted is not None


def test_bars_after_the_freeze_do_not_change_the_starting_list(tmp_path: Path, monkeypatch):
    bars = _daily(date(2018, 1, 1), 220)
    cutoff = bars[200].ts
    TapeStore(tmp_path, "ibkr_equity").save("AAA", "1d", bars[:201], tape="ibkr")
    TapeStore(tmp_path, "ibkr_equity").save("BBB", "1d", bars[:202], tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)

    def fake_pick(spec, quotes, bars_map, top_n=8):
        late = [symbol for symbol, rows in bars_map.items() if rows and bar_ts(rows[-1]) > cutoff]
        if late:
            return [{"symbol": "BBB"}]
        return [{"symbol": "AAA"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    seen: list[str] = []

    def fetch(symbol, *, timeframe, since, end):
        seen.append(symbol)
        assert timeframe == "1m"
        edge = parse_ts(since)
        assert edge is not None
        assert edge >= parse_ts(cutoff) or edge.astimezone(ET).date() >= parse_ts(cutoff).astimezone(ET).date()
        return []

    out = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc), fetch=fetch)
    after = rt.db.get_sandbox_freeze(AID)
    saved = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert saved is not None
    assert saved["symbols"] == ["AAA"]
    assert saved["factor_id"] == "rsi14_mr"
    assert saved["sleeve_id"] == "us_equity"
    assert parse_ts(saved.get("as_of")) == cutoff
    assert seen
    assert set(seen) == {"AAA"}
    assert "BBB" not in seen
    assert out["fills"] == []
    assert REPLAY_NO_MINUTE in out["reply"]
    assert SENTENCE in out["reply"]
    assert "AAA" in out["reply"]
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]
    assert rt.db.fetchall("SELECT id FROM orders") == []


def test_missing_minutes_do_not_fill_at_the_daily_open(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)
    _order(rt, "carry", "2026-11-01T00:00:00+00:00", 2, 40.0)
    _order(rt, "daily-after", "2026-11-20T00:00:00+00:00", 4, 50.0)

    def fetch(symbol, *, timeframe, since, end):
        assert timeframe == "1m"
        assert symbol == "SPY"
        return []

    out = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
    )
    after = rt.db.get_sandbox_freeze(AID)
    stored = rt.db.fetchall("SELECT id FROM orders")
    public = _public(rt)
    assert {row["id"] for row in stored} == {"carry", "daily-after"}
    assert "daily-after" in {row["id"] for row in public["fills"]}
    assert _spy_qty(public["books"]) == _net(rt.db.fetchall("SELECT symbol, side, quantity FROM orders"))
    assert _spy_qty(public["carry"]) == 2
    assert REPLAY_NO_MINUTE in out["reply"]
    assert "SPY" in out["reply"]
    assert out["fills"] == []
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]


def test_injected_minutes_fill_at_the_next_open(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    signal = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill = signal + timedelta(minutes=1)
    later = fill + timedelta(minutes=1)
    forming = later + timedelta(minutes=1)
    minutes = [
        _minute(signal, 108.0, 101.0),
        _minute(fill, 110.0, 102.0),
        _minute(later, 120.0, 10.0),
        _minute(forming, 50.0, 777.0),
    ]
    RealtimeCache(tmp_path).append("ibkr_equity", "SPY", "1h", [_minute(datetime(2026, 12, 1, 16, tzinfo=ET), 8888.0)], "ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)
    book = rt.markets.book_for("ibkr_equity")
    notional = book.equity() * SLICE_PCT * size_mult("conservative")
    expected_qty = affordable_lot_qty("us_equity", notional, 101.0)
    leaked_qty = affordable_lot_qty("us_equity", notional, 10.0)
    assert expected_qty != leaked_qty

    def fetch(symbol, *, timeframe, since, end):
        assert timeframe == "1m"
        # 按日补齐：since 是 floor/该日会话起点，不晚于 cutoff 之后的重放起点。
        edge = parse_ts(since)
        assert edge is not None
        assert edge >= parse_ts(cutoff) or edge.astimezone(ET).date() >= parse_ts(cutoff).astimezone(ET).date()
        assert end < forming
        return minutes

    out = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, 20, tzinfo=ET),
        fetch=fetch,
    )
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert fills
    first = fills[0]
    assert parse_ts(first["signal_ts"]) == signal
    assert parse_ts(first["ts"]) == fill
    assert first["side"] == "buy"
    assert float(first["mid_price"]) == 110.0
    assert float(first["quantity"]) == expected_qty
    assert float(first["quantity"]) != leaked_qty
    expected = quote_fill(
        "buy",
        minutes[1],
        float(first["quantity"]),
        costs_for(SLEEVE_BY_ID["us_equity"]),
        signal_ts=str(first["signal_ts"]),
    )
    assert abs(float(first["price"]) - expected.price) <= 1e-9
    assert all(float(row["mid_price"]) not in {10.0, 777.0, 8888.0, 50.0} for row in fills)
    packed = RealtimeCache(tmp_path).load("ibkr_equity", "SPY", "1m")
    assert packed is not None
    assert all(bar.ts != forming for bar in packed["bars"])
    assert any(bar.close == 10.0 for bar in packed["bars"])
    after = rt.db.get_sandbox_freeze(AID)
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]
    stored = rt.db.fetchall("SELECT ts, mid_price FROM orders")
    assert stored
    assert all(parse_ts(row["ts"]) != forming for row in stored)
    assert all(float(row["mid_price"]) != 8888.0 for row in stored)


def test_finished_replay_keeps_the_old_fill_on_disk_but_not_on_the_book(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    signal = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill = signal + timedelta(minutes=1)
    later = fill + timedelta(minutes=1)
    minutes = [
        _minute(signal, 108.0, 101.0),
        _minute(fill, 110.0, 102.0),
        _minute(later, 120.0, 10.0),
    ]
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)
    _order(rt, "carry", "2026-11-01T00:00:00+00:00", 2, 40.0)
    _order(rt, "daily-after", "2026-11-20T00:00:00+00:00", 4, 50.0)

    def empty(symbol, *, timeframe, since, end):
        return []

    missing = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=empty,
    )
    unfinished = _public(rt)
    unfinished_orders = rt.db.fetchall("SELECT id, symbol, side, quantity FROM orders")
    assert REPLAY_NO_MINUTE in missing["reply"]
    assert "daily-after" in {row["id"] for row in unfinished["fills"]}
    assert _spy_qty(unfinished["books"]) == _net(unfinished_orders)
    assert _spy_qty(unfinished["carry"]) == 2

    def fetch(symbol, *, timeframe, since, end):
        return minutes

    done = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
    )
    finished = _public(rt)
    stored = rt.db.fetchall("SELECT id, symbol, side, quantity, price FROM orders")
    kept = [row for row in stored if row["id"] != "daily-after"]
    assert any(row["id"] == "daily-after" and float(row["price"]) == 50.0 for row in stored)
    assert "daily-after" not in {row["id"] for row in finished["fills"]}
    assert _spy_qty(finished["books"]) == _net(kept)
    assert _spy_qty(finished["books"]) != _net(stored)
    assert _spy_qty(finished["carry"]) == 2
    assert any(float(row.get("mid_price") or 0) == 110.0 for row in finished["fills"])
    assert "没有这段分钟，没有用日线代替" not in done["reply"]
    after = rt.db.get_sandbox_freeze(AID)
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]
    booked = {row["id"] for row in stored}
    rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
    )
    assert {row["id"] for row in rt.db.fetchall("SELECT id FROM orders")} == booked


def _flat_minutes(now: datetime):
    signal = datetime(2026, 12, 1, 10, 30, tzinfo=ET)
    fill = signal + timedelta(minutes=1)
    later = fill + timedelta(minutes=1)
    bars = [
        _minute(signal, 108.0, 101.0),
        _minute(fill, 110.0, 101.0),
        _minute(later, 110.0, 101.0),
    ]
    return signal, fill, later, bars, now


def test_old_daily_fill_does_not_change_replay_size_or_later_minutes(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    cutoff_close = float(daily[-1].close)
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt, block_advance=False)
    before = _freeze(rt, cutoff, monkeypatch)
    old_ts = (cutoff + timedelta(days=1)).isoformat()
    _order(rt, "daily-100", old_ts, 200, 101.0)
    rt.restore_paper_books()
    book = rt.markets.book_for("ibkr_equity")
    starting = float(rt.settings.starting_cash)
    clean = books_by_symbol([], {"SPY": cutoff_close})
    clean_equity = equity_from_books(cash_from_orders([], starting), clean)
    expected = affordable_lot_qty("us_equity", clean_equity * SLICE_PCT * size_mult("conservative"), 101.0)
    polluted = affordable_lot_qty("us_equity", book.equity() * SLICE_PCT * size_mult("conservative"), 101.0)
    assert expected != polluted
    _signal, _fill, later, minutes, _now = _flat_minutes(datetime(2026, 12, 1, 10, 33, tzinfo=ET))

    def fetch(symbol, *, timeframe, since, end):
        return minutes

    out = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 10, 33, tzinfo=ET), fetch=fetch)
    fills = [row for row in out["fills"] if row.get("reason") == "signal"]
    assert fills
    assert float(fills[0]["quantity"]) == expected
    assert float(fills[0]["quantity"]) != polluted
    public = _public(rt)
    assert "daily-100" not in {row["id"] for row in public["fills"]}
    stored_now = rt.db.fetchall("SELECT id, symbol, side, quantity FROM orders")
    assert any(row["id"] == "daily-100" for row in stored_now)
    kept_now = [row for row in stored_now if row["id"] != "daily-100"]
    assert abs(_spy_qty(public["books"]) - _net(kept_now)) < 1e-9
    fresh = _runtime(tmp_path)
    held = [row for row in fresh.markets.book_for("ibkr_equity").positions() if row.symbol == "SPY"]
    assert held
    assert abs(held[0].quantity - _net(kept_now)) < 1e-9
    assert abs(held[0].quantity - 100) > 1
    extra_signal = later + timedelta(minutes=1)
    extra_fill = extra_signal + timedelta(minutes=1)
    RealtimeCache(tmp_path).append(
        "ibkr_equity",
        "SPY",
        "1m",
        [_minute(extra_signal, 110.0, 101.0), _minute(extra_fill, 110.0, 101.0)],
        "ibkr",
    )
    nxt = rt.advance_second_sandbox(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 36, tzinfo=ET),
        execution_minute=extra_fill,
    )
    assert not any(row.get("side") == "sell" and float(row.get("quantity") or 0) >= 50 for row in nxt["fills"])
    _order(rt, "later-minute", "2026-12-01T21:00:00+00:00", 1, 110.0)
    again = _public(rt)
    stored_later = rt.db.fetchall("SELECT id, symbol, side, quantity FROM orders")
    kept_later = [row for row in stored_later if row["id"] != "daily-100"]
    assert "later-minute" in {row["id"] for row in again["fills"]}
    assert "daily-100" not in {row["id"] for row in again["fills"]}
    assert any(row["id"] == "daily-100" for row in stored_later)
    assert abs(_spy_qty(again["books"]) - _net(kept_later)) < 1e-9
    after = rt.db.get_sandbox_freeze(AID)
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]


def test_one_missing_minute_does_not_block_the_ready_name(tmp_path: Path, monkeypatch):
    long_bars = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = long_bars[-1].ts
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAA", "1d", long_bars, tape="ibkr")
    store.save("BBB", "1d", long_bars, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "AAA"}, {"symbol": "BBB"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    _signal, _fill, _later, minutes, _now = _flat_minutes(datetime(2026, 12, 1, 10, 33, tzinfo=ET))

    def fetch(symbol, *, timeframe, since, end):
        assert timeframe == "1m"
        if symbol == "BBB":
            return []
        return minutes

    out = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 10, 33, tzinfo=ET), fetch=fetch)
    assert out["fills"]
    assert all(row.get("symbol") == "AAA" for row in out["fills"])
    assert "BBB" in out["missing"]
    assert "AAA" not in out["missing"]
    assert "BBB 没有这段分钟" in out["reply"]
    assert "分钟成交" in out["reply"]
    after = rt.db.get_sandbox_freeze(AID)
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]
    assert (after.get("spec") or {}).get("minute_replay", {}).get("done") is True


def test_short_archive_does_not_block_replay_or_duplicate_the_fill(tmp_path: Path, monkeypatch):
    long_bars = _daily(date(2021, 11, 16), 1827, close=100.0)
    short_bars = _daily(date(2018, 1, 1), 210, close=80.0)
    cutoff = long_bars[-1].ts
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAA", "1d", long_bars, tape="ibkr")
    store.save("BBB", "1d", short_bars, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "AAA"}, {"symbol": "BBB"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    _signal, _fill, _later, minutes, _now = _flat_minutes(datetime(2026, 12, 1, 10, 33, tzinfo=ET))

    def fetch(symbol, *, timeframe, since, end):
        assert timeframe == "1m"
        return minutes

    first = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 10, 33, tzinfo=ET), fetch=fetch)
    saved = load_minute_screen(tmp_path, "us_equity", "rsi14_mr")
    assert saved is not None
    assert set(saved["symbols"]) == {"AAA", "BBB"}
    assert first["fills"]
    assert all(row.get("symbol") == "AAA" for row in first["fills"])
    assert "没有这段分钟，没有用日线代替" not in first["reply"]
    booked = {row["id"] for row in rt.db.fetchall("SELECT id FROM orders")}
    assert booked
    second = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 10, 33, tzinfo=ET), fetch=fetch)
    assert {row["id"] for row in rt.db.fetchall("SELECT id FROM orders")} == booked
    assert second["fills"] == []
    assert "没有这段分钟，没有用日线代替" not in second["reply"]
    after = rt.db.get_sandbox_freeze(AID)
    assert after["cutoff_ts"] == before["cutoff_ts"]
    assert after["frozen_at"] == before["frozen_at"]


def test_resume_replay_continues_from_last_replay_ts(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    _freeze(rt, cutoff, monkeypatch)
    _signal, _fill, later, minutes, _now = _flat_minutes(datetime(2026, 12, 1, 10, 33, tzinfo=ET))

    def fetch(symbol, *, timeframe, since, end):
        return minutes

    first = rt.replay_frozen_execution(asteroid_id=AID, now=datetime(2026, 12, 1, 10, 33, tzinfo=ET), fetch=fetch)
    assert first["fills"]
    freeze = rt.db.get_sandbox_freeze(AID)
    pointer = parse_ts(freeze["last_replay_ts"])
    assert pointer is not None
    assert pointer > cutoff
    assert (freeze.get("spec") or {}).get("minute_replay", {}).get("done") is True

    seen_starts: list[object] = []

    def spy_walk(bars, **kwargs):
        seen_starts.append(kwargs.get("last_replay"))
        return [], None, kwargs.get("last_replay")

    monkeypatch.setattr("pulsar.runtime.walk_intents", spy_walk)
    notes: list[str] = []
    second = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
        on_progress=notes.append,
    )
    assert second["ok"] is True
    assert second["fills"] == []
    assert seen_starts
    assert all(parse_ts(item) == pointer for item in seen_starts)
    assert any("从上次重放点继续" in note for note in notes)


def test_missing_minutes_do_not_claim_a_replay_cursor(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    before = _freeze(rt, cutoff, monkeypatch)
    daily_pointer = before["last_replay_ts"]
    assert daily_pointer

    def fetch(symbol, *, timeframe, since, end):
        return []

    out = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
    )
    after = rt.db.get_sandbox_freeze(AID)
    assert REPLAY_NO_MINUTE in out["reply"]
    assert out["fills"] == []
    assert after["last_replay_ts"] == daily_pointer
    assert not (after.get("spec") or {}).get("minute_replay")


def test_replay_from_later_than_cutoff_sets_pull_and_walk_start(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    _freeze(rt, cutoff, monkeypatch)
    sid = rt.create_session()["session"]["id"]
    rt._chat_session_id = sid
    start_day = "2026-11-23"
    rt.propose_goal(
        "从冻结时点重放",
        session_id=sid,
        resources={"tool": "replay_frozen_execution"},
        replay_from=start_day,
    )
    rt.grant_goal(session_id=sid)  # propose 已带 start_ts

    pull_since: list[object] = []
    import pulsar.markets.minute_screen as minute_screen

    real_pull = minute_screen.pull_closed_minute_bars

    def spy_pull(*args, **kwargs):
        pull_since.append(kwargs.get("since"))
        return real_pull(*args, **kwargs)

    monkeypatch.setattr("pulsar.markets.minute_screen.pull_closed_minute_bars", spy_pull)

    def fetch(symbol, *, timeframe, since, end):
        return []

    out = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 5, 12, 0, tzinfo=ET),
        fetch=fetch,
        replay_from=start_day,
    )
    assert out["fills"] == []
    assert pull_since
    stamped = [parse_ts(item) for item in pull_since if item]
    assert stamped
    assert all(ts is not None and ts.date() == date(2026, 11, 23) for ts in stamped)
    assert all(ts is not None and ts >= parse_ts(cutoff) for ts in stamped)
    assert "短缓存补历史分钟失败" in out["reply"]
    assert "空历史" in out["reply"] or "2026-11-23" in out["reply"]


def test_new_start_ts_resets_done_pointer_and_rewalks(tmp_path: Path, monkeypatch):
    """人选更早/不同起点：重置 minute_replay，从新起点再走，不卡在尖上。"""

    daily = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = daily[-1].ts
    TapeStore(tmp_path, "ibkr_equity").save("SPY", "1d", daily, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    _freeze(rt, cutoff, monkeypatch)
    early = datetime(2026, 11, 24, 10, 30, tzinfo=ET)
    tip = datetime(2026, 12, 4, 15, 30, tzinfo=ET)
    early_bars = [
        _minute(early, 100.0, 101.0),
        _minute(early + timedelta(minutes=1), 101.0, 102.0),
        _minute(early + timedelta(minutes=2), 102.0, 103.0),
    ]
    tip_bars = [
        _minute(tip, 110.0, 111.0),
        _minute(tip + timedelta(minutes=1), 111.0, 112.0),
        _minute(tip + timedelta(minutes=2), 112.0, 113.0),
    ]
    RealtimeCache(tmp_path).append("ibkr_equity", "SPY", "1m", early_bars + tip_bars, "ibkr")

    def fetch(symbol, *, timeframe, since, end):
        return []

    # 先从尖附近走完，done=True、指针在 12-04
    first = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 4, 15, 35, tzinfo=ET),
        fetch=fetch,
        replay_from="2026-12-04",
    )
    assert first["fills"]
    after_first = rt.db.get_sandbox_freeze(AID)
    mr1 = (after_first.get("spec") or {}).get("minute_replay") or {}
    assert mr1.get("done") is True
    tip_pointer = parse_ts(after_first["last_replay_ts"])
    assert tip_pointer is not None
    assert tip_pointer.astimezone(ET).date() == date(2026, 12, 4)

    seen_starts: list[object] = []

    def spy_walk(bars, **kwargs):
        seen_starts.append(kwargs.get("last_replay"))
        return [], None, kwargs.get("last_replay")

    monkeypatch.setattr("pulsar.runtime.walk_intents", spy_walk)
    notes: list[str] = []
    second = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 4, 15, 35, tzinfo=ET),
        fetch=fetch,
        replay_from="2026-11-24",
        on_progress=notes.append,
    )
    assert second["ok"] is True
    after = rt.db.get_sandbox_freeze(AID)
    mr = (after.get("spec") or {}).get("minute_replay") or {}
    assert mr.get("done") is True
    stored_from = parse_ts(mr.get("replay_from"))
    assert stored_from is not None
    assert stored_from.astimezone(ET).date() == date(2026, 11, 24)
    assert seen_starts
    walk_edge = parse_ts(seen_starts[0])
    assert walk_edge is not None
    assert walk_edge.astimezone(ET).date() == date(2026, 11, 24)
    assert any("按新起点重跑" in note for note in notes)
    assert not any("继续" in note for note in notes)
    assert REPLAY_NO_MINUTE not in second["reply"]


def test_partial_missing_minutes_do_not_claim_full_no_minute(tmp_path: Path, monkeypatch):
    """个别标的缺分钟且已有可走名单：回话不要整句盖成「没有这段分钟」。"""

    long_bars = _daily(date(2021, 11, 16), 1827, close=100.0)
    cutoff = long_bars[-1].ts
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("AAA", "1d", long_bars, tape="ibkr")
    store.save("BBB", "1d", long_bars, tape="ibkr")
    rt = _runtime(tmp_path)
    _forbid_remote(monkeypatch, rt)
    _freeze(rt, cutoff, monkeypatch)

    def fake_pick(spec, quotes, bars_map, top_n=8):
        return [{"symbol": "AAA"}, {"symbol": "BBB"}]

    monkeypatch.setattr("pulsar.markets.minute_screen.pick_rows", fake_pick)
    _signal, _fill, _later, minutes, _now = _flat_minutes(datetime(2026, 12, 1, 10, 33, tzinfo=ET))

    def fetch(symbol, *, timeframe, since, end):
        if symbol == "BBB":
            return []
        return minutes

    out = rt.replay_frozen_execution(
        asteroid_id=AID,
        now=datetime(2026, 12, 1, 10, 33, tzinfo=ET),
        fetch=fetch,
    )
    assert out["fills"]
    assert "BBB" in out["missing"]
    assert "BBB 没有这段分钟" in out["reply"]
    assert "分钟成交" in out["reply"]
    assert REPLAY_NO_MINUTE not in out["reply"]
