from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.fills import flatten_us_equity_odd_lot, lot_qty, plan_fill, tradable_sign
from pulsar.research.second_sandbox import dump_spec
from pulsar.research.rsi.miner import spec_by_id
from pulsar.runtime import build_runtime


def test_us_equity_lots_are_whole_shares():
    assert lot_qty("us_equity", 1.74) == 2.0
    assert lot_qty("us_equity", 0.16) == 1.0
    assert lot_qty("us_equity", 0.6) == 1.0
    assert lot_qty("crypto_spot", 0.09) == 0.09
    assert lot_qty("us_future", 1.4) == 1.4
    assert lot_qty("us_equity", 0) == 0.0


def test_spot_does_not_open_a_short_and_flat_is_a_noop():
    assert tradable_sign(-1, "crypto_spot") == 0
    assert tradable_sign(-1, "us_equity") == 0
    assert tradable_sign(-1, "us_future") == -1
    assert tradable_sign(1, "crypto_spot") == 1
    assert plan_fill(0, 0, 0.01) is None
    assert plan_fill(1, 0.01, 0.01) is None
    assert plan_fill(1, 0, 0.01) == ("buy", 0.01)
    assert plan_fill(0, 0.01, 0.01) == ("sell", 0.01)
    assert plan_fill(-1, 0, 0.01) == ("sell", 0.01)


def test_us_equity_odd_lot_is_dumped_not_topped_up():
    assert plan_fill(0, 0.16, 1) is None
    assert plan_fill(1, 0.16, 1) == ("buy", 0.84)
    assert flatten_us_equity_odd_lot(0.16) == ("sell", 0.16)
    assert flatten_us_equity_odd_lot(-0.4) == ("buy", 0.4)
    assert flatten_us_equity_odd_lot(0.0) is None
    assert flatten_us_equity_odd_lot(1.0) is None
    assert flatten_us_equity_odd_lot(1.16) is None
    assert plan_fill(1, 0.0, 1.0) == ("buy", 1.0)
    assert plan_fill(0, 0.0, 1.0) is None


def test_research_freeze_does_not_fill_the_first_sample(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25, ibkr_enabled=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    first = rt.research(sleeve_ids=("crypto_spot",), factor_ids=("rsi14_mr",))
    fills = first[0]["detail"]["fills"]
    assert fills == []
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    assert rt.db.get_sandbox_freeze("ast_rsi14_mr_crypto_spot") is None


def test_second_sandbox_follows_signal_and_does_not_restack(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25, ibkr_enabled=False)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.overview()
    rt.db.set_promotion("rsi14_mr", "crypto_spot", "paper", "test")
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        "rsi14_mr",
        "crypto_spot",
        {"legs": [dump_spec(spec)]},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: 1.0)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: 1.0)
    first = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")["fills"]
    assert first
    for row in first:
        assert row["side"] == "buy"
        assert row["signal"] == 1
        assert row["sandbox"] == "second"
    second = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_crypto_spot")["fills"]
    assert second == []


def _daily(start: date, n: int, close: float = 500.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        px = close + (i % 7)
        bars.append(Bar(ts=ts, open=px, high=px + 1, low=px - 1, close=px, volume=1.0))
    return bars


def _paper_avgo_crumb(rt, monkeypatch, *, signal: float, cutoff, price: float = 500.0) -> None:
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_mr", "us_equity", "paper", "test")
    spec = spec_by_id("rsi14_mr")
    assert spec is not None
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_us_equity",
        "rsi14_mr",
        "us_equity",
        {"legs": [dump_spec(spec)]},
        cutoff,
    )
    rt.db.add_order(
        {
            "id": "pre-avgo",
            "market_id": "ibkr_equity",
            "symbol": "AVGO",
            "side": "buy",
            "quantity": 0.16,
            "price": price,
            "fee": 0.0,
            "mode": "sim",
            "factor_id": "rsi14_mr",
            "sleeve_id": "us_equity",
            "asteroid_id": "ast_rsi14_mr_us_equity",
            "tape": "ibkr",
            "ts": "2026-11-01T00:00:00+00:00",
            "sandbox": None,
        }
    )
    rt.restore_paper_books()
    monkeypatch.setattr("pulsar.runtime.latest_raw_signal", lambda spec, bars: signal)
    monkeypatch.setattr("pulsar.runtime.combine_raw", lambda signs, style: signal)


def test_us_equity_odd_lot_sells_on_next_walk(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=500.0)
    TapeStore(tmp_path, "ibkr_equity").save("AVGO", "1d", daily, tape="ibkr")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    _paper_avgo_crumb(rt, monkeypatch, signal=0.0, cutoff=daily[-1].ts.isoformat())
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_us_equity")
    fills = [row for row in out["fills"] if row.get("symbol") == "AVGO"]
    assert fills
    assert all(row["side"] == "sell" for row in fills)
    assert abs(sum(float(row["quantity"]) for row in fills) - 0.16) < 1e-9
    assert all(row.get("sandbox") == "second" for row in fills)
    assert out["venue_touched"] is False
    stored = {str(row["id"]): row for row in rt.db.fetchall("SELECT id, quantity, side, venue_touched FROM orders")}
    assert abs(float(stored["pre-avgo"]["quantity"]) - 0.16) < 1e-9
    assert stored["pre-avgo"]["side"] == "buy"
    added = [row for key, row in stored.items() if key != "pre-avgo"]
    assert added
    assert all(int(row["venue_touched"] or 0) == 0 for row in added)
    public = next(
        item
        for item in rt.sandbox_public()["freezes"]
        if item["asteroid_id"] == "ast_rsi14_mr_us_equity"
    )
    live = [book for book in public["books"] if book.get("symbol") == "AVGO"]
    assert all(abs(float(book.get("quantity") or 0)) < 1e-12 for book in live)


def test_us_equity_odd_lot_then_whole_share_target(tmp_path: Path, monkeypatch):
    daily = _daily(date(2021, 11, 16), 1827, close=400.0)
    TapeStore(tmp_path, "ibkr_equity").save("AVGO", "1d", daily, tape="ibkr")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        ibkr_enabled=False,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    _paper_avgo_crumb(rt, monkeypatch, signal=1.0, cutoff=daily[-4].ts.isoformat(), price=400.0)
    out = rt.advance_second_sandbox(asteroid_id="ast_rsi14_mr_us_equity")
    fills = [row for row in out["fills"] if row.get("symbol") == "AVGO"]
    crumbs = [row for row in fills if 0 < float(row["quantity"]) < 1]
    wholes = [row for row in fills if abs(float(row["quantity"]) - round(float(row["quantity"]))) < 1e-9]
    assert crumbs
    assert all(row["side"] == "sell" for row in crumbs)
    assert abs(sum(float(row["quantity"]) for row in crumbs) - 0.16) < 1e-9
    assert wholes
    assert all(row["side"] == "buy" for row in wholes)
    assert all(abs(float(row["quantity"])) >= 1.0 - 1e-9 for row in wholes)
    assert all(abs(float(row["quantity"]) - 0.84) > 1e-9 for row in fills)
    stored = {str(row["id"]): float(row["quantity"]) for row in rt.db.fetchall("SELECT id, quantity FROM orders")}
    assert abs(stored["pre-avgo"] - 0.16) < 1e-9
