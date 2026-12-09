from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.backtest.gates import evaluate_factor, evaluate_factor_on_names
from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.picking import local_picking_names
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.research.second_sandbox import dump_spec
from pulsar.runtime import build_runtime
from pulsar.sleeves import SCREEN, WATCHLISTS


def _daily(start: date, n: int, close: float = 100.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = close + (i % 7)
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1.0))
    return bars


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _spec() -> FactorSpec:
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    return spec


def test_picking_uses_local_dailies_not_watchlist_or_screen(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("SPY", "1d", _daily(date(2018, 1, 1), 250), tape="ibkr")
    store.save("IWM", "1d", _daily(date(2018, 1, 1), 250), tape="ibkr")
    store.save("RKLB", "1d", _daily(date(2021, 1, 1), 250), tape="ibkr")
    names = local_picking_names("us_equity", tmp_path, primary="SPY")
    assert names[0] == "SPY"
    assert "IWM" in names
    assert "RKLB" in names
    assert "IWM" not in WATCHLISTS["us_equity"]
    assert "RKLB" not in SCREEN["us_equity"]
    assert "BBBY" not in names
    assert local_picking_names("us_future", tmp_path, primary="MES") == ["MES"]


def test_paper_symbols_follow_local_dailies(tmp_path: Path):
    store = TapeStore(tmp_path, "ibkr_equity")
    store.save("SPY", "1d", _daily(date(2018, 1, 1), 250), tape="ibkr")
    store.save("IWM", "1d", _daily(date(2018, 1, 1), 250), tape="ibkr")
    rt = _runtime(tmp_path)
    paper = rt._paper_symbols("us_equity", ["rsi14_mr"])
    assert "SPY" in paper
    assert "IWM" in paper
    assert "BBBY" not in paper
    assert rt._paper_symbols("crypto_spot", ["rsi14_mr"]) == ["BTCUSDT"]


def test_evaluate_on_names_one_matches_single():
    spec = _spec()
    bars = _daily(date(2018, 1, 1), 260, close=50)
    one = evaluate_factor(spec, bars, 1.0, spec)
    basket = evaluate_factor_on_names(spec, {"SPY": bars}, 1.0, spec)
    assert basket.metrics["selection_n"] == 1
    assert basket.passed == one.passed
    assert abs(float(basket.metrics["sharpe"]) - float(one.metrics["sharpe"])) < 1e-9


def test_sandbox_public_freeze_lists_fills_and_pnl(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    spec = _spec()
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")
    assert out["fills"]
    public = rt.sandbox_public()
    row = next(item for item in public["freezes"] if item["asteroid_id"] == "ast_rsi14_mr_crypto_spot")
    assert row["fill_n"] >= 1
    assert row["fills"]
    assert row["fills"][0]["symbol"] == "BTCUSDT"
    assert row["fills"][0]["shares"] == row["fills"][0]["quantity"]
    assert "net_pnl" in row
    assert "cash" in row
    assert "equity" in row
    sheet = rt.get_asteroid("ast_rsi14_mr_crypto_spot")
    assert sheet["sandbox"]["frozen"] is True
    assert sheet["sandbox"]["fills"]
    assert sheet["sandbox"]["cash"] is not None
    listed = next(item for item in rt.list_asteroids() if item["id"] == "ast_rsi14_mr_crypto_spot")
    assert listed["frozen"] is True


def test_freeze_public_row_lists_every_fill_after_cutoff(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    aid = "ast_rsi14_mr_crypto_spot"
    cutoff = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rt.db.upsert_sandbox_freeze(aid, "rsi14_mr", "crypto_spot", {}, cutoff.isoformat())

    def _order(oid: str, ts: datetime) -> None:
        rt.db.add_order(
            {
                "id": oid,
                "market_id": "binance_spot",
                "symbol": "BTCUSDT",
                "side": "buy",
                "quantity": 0.01,
                "price": 100.0,
                "fee": 0.0,
                "mode": "sim",
                "factor_id": "rsi14_mr",
                "sleeve_id": "crypto_spot",
                "asteroid_id": aid,
                "tape": "binance_stored",
                "ts": ts.isoformat(),
                "sandbox": "second",
            }
        )

    _order("before-cutoff", cutoff - timedelta(hours=1))
    n = 45
    expected = [f"after-{i:03d}" for i in range(n)]
    for i, oid in enumerate(expected):
        _order(oid, cutoff + timedelta(hours=i + 1))

    monkeypatch.setattr(rt, "_load_local_tape", lambda sleeve_id, symbol: {"bars": []})
    monkeypatch.setattr(rt, "_sleeve_mark", lambda sleeve_id: None)

    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    assert row["fill_n"] == n
    assert len(row["fills"]) == row["fill_n"]
    assert [item["id"] for item in row["fills"]] == expected
    assert row["fills"][0]["ts"] < row["fills"][-1]["ts"]
    assert "before-cutoff" not in {item["id"] for item in row["fills"]}

    detail = rt.get_asteroid(aid)["sandbox"]
    assert detail["fill_n"] == n
    assert len(detail["fills"]) == detail["fill_n"]
    assert [item["id"] for item in detail["fills"]] == expected
    assert detail["fills"][0]["id"] == expected[0]


def test_freeze_panel_keeps_carry_cash_and_holdings(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi21_mr")
    assert spec is not None
    aid = "ast_rsi21_mr_us_equity"
    rt.db.set_promotion("rsi21_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        datetime(2026, 11, 13, tzinfo=timezone.utc).isoformat(),
    )
    rt.db.add_order(
        {
            "id": "pre-buy",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1.0,
            "price": 100.0,
            "fee": 0.1,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr",
            "ts": "2026-11-01T00:00:00+00:00",
            "sandbox": None,
        }
    )
    rt.db.add_order(
        {
            "id": "post-sell",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "sell",
            "quantity": 0.4,
            "price": 110.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr",
            "ts": "2026-11-17T00:00:00-05:00",
            "sandbox": "second",
        }
    )
    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    assert [item["side"] for item in row["fills"]] == ["sell"]
    spy_now = next(item for item in row["books"] if item["symbol"] == "SPY")
    spy_carry = next(item for item in row["carry"] if item["symbol"] == "SPY")
    assert abs(float(spy_carry["quantity"]) - 1.0) < 1e-9
    assert spy_carry["shares"] == 1.0
    assert abs(float(spy_now["quantity"]) - 0.6) < 1e-9
    assert spy_now["shares"] == 1.0
    assert abs(float(row["fills"][0]["quantity"]) - 0.4) < 1e-9
    assert row["fills"][0]["shares"] == 0.0
    assert abs(float(row["cash"]) - (100_000.0 - 100.1 + 44.0)) < 1e-6
    assert row["equity"] is not None


def test_freeze_public_net_pnl_is_post_cutoff_only(tmp_path: Path, monkeypatch):
    """有冻住前+后成交时，公开净盈亏不是从起始 10 万整段算，而是仅 after 接续。"""

    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi21_mr")
    assert spec is not None
    aid = "ast_rsi21_mr_us_equity"
    rt.db.set_promotion("rsi21_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        datetime(2026, 11, 13, tzinfo=timezone.utc).isoformat(),
    )
    rt.db.add_order(
        {
            "id": "pre-buy",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1.0,
            "price": 100.0,
            "fee": 0.1,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr",
            "ts": "2026-11-01T00:00:00+00:00",
            "sandbox": None,
        }
    )
    rt.db.add_order(
        {
            "id": "post-sell",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "sell",
            "quantity": 0.4,
            "price": 110.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr",
            "ts": "2026-11-17T00:00:00-05:00",
            "sandbox": "second",
        }
    )
    monkeypatch.setattr(rt, "_load_local_tape", lambda sleeve_id, symbol: {"bars": []})
    monkeypatch.setattr(rt, "_sleeve_mark", lambda sleeve_id: None)
    monkeypatch.setattr(rt, "_symbol_mark", lambda sleeve_id, symbol: None)

    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    whole_from_start = float(row["equity"]) - float(row["starting_cash"])
    assert abs(whole_from_start - (100_003.9 - 100_000.0)) < 1e-6
    assert abs(float(row["net_pnl"]) - whole_from_start) > 1e-6
    # 仅 after：卖掉 0.4 股赚 4，冻住前佣金不进标题净盈亏 / 佣金。
    assert abs(float(row["net_pnl"]) - 4.0) < 1e-6
    assert abs(float(row["realized_pnl"]) - 4.0) < 1e-6
    assert abs(float(row["fees"]) - 0.0) < 1e-9
    assert row["carry"]
    by_symbol = row["fills_by_symbol"]
    assert isinstance(by_symbol, list) and by_symbol
    spy = next(item for item in by_symbol if item["symbol"] == "SPY")
    assert abs(float(spy["net_pnl"]) - 4.0) < 1e-6
    assert spy.get("sell_n") == 1
    assert spy.get("buy_n") == 0
    assert abs(sum(float(item["net_pnl"]) for item in by_symbol) - float(row["net_pnl"])) < 1e-6
    detail = rt.get_asteroid(aid)["sandbox"]
    assert abs(float(detail["net_pnl"]) - float(row["net_pnl"])) < 1e-9
    detail_spy = next(item for item in detail["fills_by_symbol"] if item["symbol"] == "SPY")
    assert abs(float(detail_spy["net_pnl"]) - 4.0) < 1e-6


def test_fills_by_symbol_net_pnl_splits_two_tickers(tmp_path: Path, monkeypatch):
    """两个标的时，fills_by_symbol.net_pnl 各自贡献，加总等于页头冻住后净盈亏。"""

    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi21_mr")
    assert spec is not None
    aid = "ast_rsi21_mr_us_equity"
    rt.db.set_promotion("rsi21_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        datetime(2026, 11, 13, tzinfo=timezone.utc).isoformat(),
    )
    for oid, symbol, side, qty, price, ts, sandbox in (
        ("pre-spy", "SPY", "buy", 1.0, 100.0, "2026-11-01T00:00:00+00:00", None),
        ("pre-qqq", "QQQ", "buy", 1.0, 50.0, "2026-11-01T00:00:00+00:00", None),
        ("post-spy", "SPY", "sell", 1.0, 110.0, "2026-11-17T00:00:00-05:00", "second"),
        ("post-qqq", "QQQ", "sell", 1.0, 40.0, "2026-11-18T00:00:00-05:00", "second"),
    ):
        rt.db.add_order(
            {
                "id": oid,
                "market_id": "ibkr_equity",
                "symbol": symbol,
                "side": side,
                "quantity": qty,
                "price": price,
                "fee": 0.0,
                "mode": "sim",
                "factor_id": "rsi21_mr",
                "sleeve_id": "us_equity",
                "asteroid_id": aid,
                "tape": "ibkr",
                "ts": ts,
                "sandbox": sandbox,
            }
        )
    monkeypatch.setattr(rt, "_load_local_tape", lambda sleeve_id, symbol: {"bars": []})
    monkeypatch.setattr(rt, "_sleeve_mark", lambda sleeve_id: None)
    monkeypatch.setattr(rt, "_symbol_mark", lambda sleeve_id, symbol: None)

    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    by_symbol = {item["symbol"]: item for item in row["fills_by_symbol"]}
    assert abs(float(by_symbol["SPY"]["net_pnl"]) - 10.0) < 1e-6
    assert abs(float(by_symbol["QQQ"]["net_pnl"]) - (-10.0)) < 1e-6
    assert abs(float(by_symbol["SPY"]["net_pnl"]) + float(by_symbol["QQQ"]["net_pnl"]) - float(row["net_pnl"])) < 1e-6
    # 禁止把成交价加总当成净盈亏
    assert abs(float(by_symbol["SPY"]["net_pnl"]) - 110.0) > 1e-6
    assert by_symbol["SPY"]["sell_n"] == 1
    assert by_symbol["QQQ"]["sell_n"] == 1


def test_freeze_public_net_pnl_includes_mark_rise_without_new_fills(tmp_path: Path, monkeypatch):
    """截止后档案现价上涨、无新成交：公开净盈亏 = 现在权益 − 截止权益（含浮盈），不能是 0。"""

    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi21_mr")
    assert spec is not None
    aid = "ast_rsi21_mr_us_equity"
    cutoff = datetime(2026, 11, 13, tzinfo=timezone.utc)
    rt.db.set_promotion("rsi21_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        cutoff.isoformat(),
    )
    rt.db.add_order(
        {
            "id": "pre-buy",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1.0,
            "price": 100.0,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": aid,
            "tape": "ibkr",
            "ts": "2026-11-01T00:00:00+00:00",
            "sandbox": None,
        }
    )
    bars = [
        Bar(
            ts=datetime(2026, 11, 12, 21, 0, tzinfo=timezone.utc),
            open=100.0,
            high=100.0,
            low=100.0,
            close=100.0,
            volume=1.0,
        ),
        Bar(
            ts=datetime(2026, 11, 20, 21, 0, tzinfo=timezone.utc),
            open=120.0,
            high=120.0,
            low=120.0,
            close=120.0,
            volume=1.0,
        ),
    ]

    def _tape(sleeve_id: str, symbol: str) -> dict:
        if symbol != "SPY":
            return {"bars": []}
        return {"bars": bars, "tape": "stored", "qualified": True}

    monkeypatch.setattr(rt, "_load_local_tape", _tape)
    monkeypatch.setattr(rt, "_sleeve_mark", lambda sleeve_id: None)

    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    assert row["fill_n"] == 0
    assert row["fills"] == []
    cutoff_equity = rt._equity_for_orders(
        [item for item in rt._asteroid_orders(rt.db.get_asteroid(aid)) if item["id"] == "pre-buy"],
        "us_equity",
        cutoff,
    )
    assert abs(float(row["equity"]) - (100_000.0 - 100.0 + 120.0)) < 1e-6
    assert abs(float(cutoff_equity) - (100_000.0 - 100.0 + 100.0)) < 1e-6
    want = float(row["equity"]) - float(cutoff_equity)
    assert abs(want - 20.0) < 1e-6
    assert abs(float(row["net_pnl"]) - want) < 1e-6
    assert abs(float(row["net_pnl"])) > 1e-9
    spy_row = next(item for item in row["fills_by_symbol"] if item["symbol"] == "SPY")
    assert abs(float(spy_row["net_pnl"]) - want) < 1e-6
    assert spy_row.get("fill_n") == 0
    detail = rt.get_asteroid(aid)["sandbox"]
    assert abs(float(detail["net_pnl"]) - float(row["net_pnl"])) < 1e-9


def test_freeze_us_equity_shares_keep_archived_orders(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    spec = spec_by_id("rsi21_mr")
    assert spec is not None
    aid = "ast_rsi21_mr_us_equity"
    rt.db.set_promotion("rsi21_mr", "us_equity", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        datetime(2026, 11, 13, tzinfo=timezone.utc).isoformat(),
    )

    def _order(oid: str, symbol: str, side: str, qty: float, price: float, ts: str, sandbox: str | None) -> None:
        rt.db.add_order(
            {
                "id": oid,
                "market_id": "ibkr_equity",
                "symbol": symbol,
                "side": side,
                "quantity": qty,
                "price": price,
                "fee": 0.0,
                "mode": "sim",
                "factor_id": "rsi21_mr",
                "sleeve_id": "us_equity",
                "asteroid_id": aid,
                "tape": "ibkr",
                "ts": ts,
                "sandbox": sandbox,
            }
        )

    _order("pre-frac", "SPY", "buy", 0.5261, 100.0, "2026-11-01T00:00:00+00:00", None)
    _order("pre-lot", "QQQ", "buy", 1.73, 50.0, "2026-11-01T00:00:00+00:00", None)
    _order("post-tiny", "SPY", "sell", 0.16, 110.0, "2026-11-17T00:00:00-05:00", "second")
    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    spy_carry = next(item for item in row["carry"] if item["symbol"] == "SPY")
    qqq_carry = next(item for item in row["carry"] if item["symbol"] == "QQQ")
    spy_now = next(item for item in row["books"] if item["symbol"] == "SPY")
    qqq_now = next(item for item in row["books"] if item["symbol"] == "QQQ")
    fill = row["fills"][0]
    assert abs(float(spy_carry["quantity"]) - 0.5261) < 1e-9
    assert spy_carry["shares"] == 1.0
    assert abs(float(qqq_carry["quantity"]) - 1.73) < 1e-9
    assert qqq_carry["shares"] == 2.0
    assert abs(float(spy_now["quantity"]) - 0.3661) < 1e-9
    assert spy_now["shares"] == 0.0
    assert abs(float(qqq_now["quantity"]) - 1.73) < 1e-9
    assert qqq_now["shares"] == 2.0
    assert abs(float(fill["quantity"]) - 0.16) < 1e-9
    assert fill["shares"] == 0.0
    assert abs(float(row["cash"]) - (100_000.0 - 0.5261 * 100.0 - 1.73 * 50.0 + 0.16 * 110.0)) < 1e-6
    stored = {str(item["id"]): float(item["quantity"]) for item in rt.db.fetchall("SELECT id, quantity FROM orders")}
    assert abs(stored["pre-frac"] - 0.5261) < 1e-9
    assert abs(stored["pre-lot"] - 1.73) < 1e-9
    assert abs(stored["post-tiny"] - 0.16) < 1e-9


def test_restore_paper_books_from_saved_fills(tmp_path: Path):
    first = _runtime(tmp_path)
    first.db.add_order(
        {
            "id": "eq-buy",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 2.0,
            "price": 50.0,
            "fee": 0.2,
            "mode": "sim",
            "factor_id": "rsi21_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": "ast_rsi21_mr_us_equity",
            "tape": "ibkr",
            "ts": "2026-11-01T00:00:00+00:00",
        }
    )
    second = _runtime(tmp_path)
    book = second.markets.book_for("ibkr_equity")
    assert abs(book.cash - (100_000.0 - 100.2)) < 1e-6
    held = book.positions()
    assert len(held) == 1
    assert held[0].symbol == "SPY"
    assert abs(held[0].quantity - 2.0) < 1e-9
