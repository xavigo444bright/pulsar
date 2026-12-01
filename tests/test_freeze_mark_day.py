"""冻住公开行的 mark_day：还拿着的仓，用研究档案最后一根的日期。"""

from datetime import date, datetime, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime, mark_day_label


def test_mark_day_label_same_day():
    day = date(2026, 11, 20)
    assert mark_day_label([day]) == "2026-11-20"
    assert mark_day_label([day, day, None]) == "2026-11-20"


def test_mark_day_label_spans_early_to_late():
    assert (
        mark_day_label([date(2026, 11, 20), None, date(2026, 11, 18)])
        == "2026-11-18 至 2026-11-20"
    )


def test_mark_day_label_without_dates():
    assert mark_day_label([]) == ""
    assert mark_day_label([None, None]) == ""
    assert mark_day_label(["2026-11-20", datetime(2026, 11, 20, tzinfo=timezone.utc)]) == ""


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


def _last_bar(day: date, close: float) -> Bar:
    return Bar(
        ts=datetime(day.year, day.month, day.day, 21, 0, tzinfo=timezone.utc),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1.0,
    )


def test_freeze_public_row_mark_day_uses_open_books_last_bar(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    aid = "ast_rsi21_mr_us_equity"
    rt.db.upsert_sandbox_freeze(
        aid,
        "rsi21_mr",
        "us_equity",
        {},
        datetime(2026, 11, 13, tzinfo=timezone.utc).isoformat(),
    )

    def _order(oid: str, symbol: str, side: str, qty: float, price: float) -> None:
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
                "ts": "2026-11-17T00:00:00+00:00",
                "sandbox": "second",
            }
        )

    _order("spy-buy", "SPY", "buy", 1.0, 100.0)
    _order("qqq-buy", "QQQ", "buy", 2.0, 50.0)
    _order("iwm-buy", "IWM", "buy", 1.0, 40.0)
    _order("iwm-sell", "IWM", "sell", 1.0, 41.0)
    _order("aapl-buy", "AAPL", "buy", 1.0, 10.0)

    last = {
        "SPY": _last_bar(date(2026, 11, 20), 121.5),
        "QQQ": _last_bar(date(2026, 11, 18), 80.25),
        "IWM": _last_bar(date(2020, 1, 2), 7.0),
    }

    def _tape(sleeve_id: str, symbol: str) -> dict:
        bar = last.get(symbol)
        if bar is None:
            return {"bars": []}
        return {"bars": [bar], "tape": "stored", "qualified": True}

    monkeypatch.setattr(rt, "_load_local_tape", _tape)
    row = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    assert row["mark_day"] == "2026-11-18 至 2026-11-20"
    books = {item["symbol"]: item for item in row["books"]}
    assert books["SPY"]["mark"] == 121.5
    assert books["QQQ"]["mark"] == 80.25
    assert abs(float(books["IWM"]["quantity"])) < 1e-12
    assert abs(float(books["AAPL"]["quantity"])) >= 1e-12
    assert books["AAPL"]["mark"] is None
    assert "net_pnl" in row
    sheet = rt.get_asteroid(aid)
    assert sheet["sandbox"]["mark_day"] == row["mark_day"]
    assert sheet["sandbox"]["net_pnl"] == row["net_pnl"]

    monkeypatch.setattr(rt, "_load_local_tape", lambda sleeve_id, symbol: {"bars": []})
    bare = next(item for item in rt.sandbox_public()["freezes"] if item["asteroid_id"] == aid)
    assert "mark_day" not in bare
    assert "net_pnl" in bare
