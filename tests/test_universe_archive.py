from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.research.history_gate import (
    CHANNEL_CRYPTO,
    CHANNEL_EXCLUDE,
    CHANNEL_FIVE_YEAR,
    CHANNEL_MES,
    CHANNEL_OBSERVE,
    CHANNEL_SHORT_PAPER,
    classify_history,
)
from pulsar.research.universe.store import (
    known_members,
    mining_universe_as_of,
    record_listing_event,
    record_tws_gap,
    selection_symbols,
    tradable_as_of,
)
from pulsar.research.universe.us_equity_seed import seed_members
from pulsar.runtime import build_runtime
from pulsar.sleeves import SCREEN, WATCHLISTS, screen_for
from pulsar.markets.synthetic import generate_bars
from pulsar.ports.market import Bar


def _daily(start: date, n: int, close: float = 10.0) -> list[Bar]:
    bars: list[Bar] = []
    for i in range(n):
        ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=i)
        bars.append(Bar(ts=ts, open=close, high=close, low=close, close=close, volume=1.0))
    return bars


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _symbols(rows: list[dict]) -> set[str]:
    return {str(row["symbol"]) for row in rows}


def test_as_of_rebuilds_tradable_names_including_later_delisted():
    past = tradable_as_of(date(2018, 6, 1))
    names = _symbols(past)
    assert "BBBY" in names
    assert "SIVB" in names
    assert "TWTR" in names
    assert "FB" in names
    assert "META" not in names
    assert "FISV" in names
    assert "FI" not in names
    assert "DISCA" in names
    assert "WBD" not in names
    ids = {row["instrument_id"] for row in past if row["symbol"] in {"BBBY", "SIVB", "TWTR", "FB", "FISV", "DISCA"}}
    assert "us.bbby" in ids
    assert "us.meta" in ids
    assert "us.fi" in ids
    assert "us.wbd" in ids

    today = tradable_as_of(date(2024, 6, 1))
    now_names = _symbols(today)
    assert "BBBY" not in now_names
    assert "BYON" in now_names
    assert "SIVB" not in now_names
    assert "TWTR" not in now_names
    assert "META" in now_names
    assert "FB" not in now_names
    assert "FI" in now_names
    assert "FISV" not in now_names
    assert "WBD" in now_names
    assert "DISCA" not in now_names
    assert "ABNB" in now_names
    assert "us.bbby" in {row["instrument_id"] for row in known_members()}
    assert any(row["instrument_id"] == "us.bbby" for row in known_members())


def test_today_screen_is_not_the_past_universe():
    screen = set(screen_for("us_equity"))
    past = _symbols(tradable_as_of("2018-06-01"))
    assert "BBBY" not in screen
    assert "BBBY" in past
    assert past != screen
    assert len(past) > len(screen)


def test_mining_and_selection_are_separate():
    mining = mining_universe_as_of("us_equity", "2024-06-01")
    selection = selection_symbols("us_equity")
    assert selection == WATCHLISTS["us_equity"]
    assert selection == ("SPY", "QQQ", "AAPL", "NVDA", "MSFT", "TSLA")
    assert mining["n"] > len(selection)
    assert mining["n"] > len(SCREEN["us_equity"])
    assert mining["kind"] == "factor_mining"
    assert set(selection).issubset(_symbols(mining["members"]))
    members = seed_members()
    assert len(members) == len({row["instrument_id"] for row in members})
    assert len(members) > len(SCREEN["us_equity"])


def test_new_listings_do_not_backfill_the_past():
    past = _symbols(tradable_as_of("2018-06-01"))
    recent = _symbols(tradable_as_of("2024-06-01"))
    assert "ABNB" not in past
    assert "COIN" not in past
    assert "ARM" not in past
    assert "ABNB" in recent
    assert "COIN" in recent


def test_overlay_event_keeps_delisted_member(tmp_path: Path):
    record_listing_event(
        tmp_path,
        {
            "kind": "delist",
            "as_of": "2021-03-01",
            "member": {
                "instrument_id": "us.fakeco",
                "listed_from": "2015-01-02",
                "delisted_at": "2021-03-01",
                "exchange": "NYSE",
                "tickers": [
                    {
                        "symbol": "FAKE",
                        "start": "2015-01-02",
                        "end": "2021-03-01",
                        "exchange": "NYSE",
                    }
                ],
                "tws_history": "gap",
            },
        },
    )
    record_tws_gap(
        tmp_path,
        instrument_id="us.fakeco",
        symbol="FAKE",
        reason="tws_delisted_history_incomplete",
        as_of="2024-06-01",
        detail="TWS 没有这只退市股的完整日线。",
    )
    past = _symbols(tradable_as_of("2019-06-01", data_dir=tmp_path))
    now = _symbols(tradable_as_of("2024-06-01", data_dir=tmp_path))
    assert "FAKE" in past
    assert "FAKE" not in now
    assert any(row["instrument_id"] == "us.fakeco" for row in known_members(data_dir=tmp_path))
    assert "BBBY" in _symbols(tradable_as_of("2019-06-01", data_dir=tmp_path))


def test_five_year_and_short_sample_still_apply():
    five = classify_history(
        "us_equity",
        "AAPL",
        _daily(date(2019, 1, 1), 5 * 365 + 2),
        tape="ibkr",
        pull_limit=2000,
    )
    assert five.channel == CHANNEL_FIVE_YEAR
    short = classify_history(
        "us_equity",
        "NEWIPO",
        _daily(date(2023, 1, 1), 3 * 365 + 2),
        tape="ibkr",
        pull_limit=2000,
    )
    assert short.channel == CHANNEL_SHORT_PAPER
    observe = classify_history(
        "us_equity",
        "SHORT1",
        _daily(date(2025, 1, 1), 400),
        tape="ibkr",
        pull_limit=2000,
    )
    assert observe.channel == CHANNEL_OBSERVE
    tiny = classify_history(
        "us_equity",
        "TINY",
        _daily(date(2026, 6, 1), 80),
        tape="ibkr_stored",
        pull_limit=2000,
    )
    assert tiny.channel == CHANNEL_EXCLUDE
    spy_cache = classify_history(
        "us_equity",
        "SPY",
        _daily(date(2026, 8, 14), 80),
        tape="ibkr_stored",
        pull_limit=2000,
    )
    assert spy_cache.channel == CHANNEL_EXCLUDE
    assert spy_cache.channel != CHANNEL_SHORT_PAPER
    split_window = classify_history(
        "us_equity",
        "ODFL",
        _daily(date(2024, 5, 7), 920),
        tape="ibkr",
        pull_limit=2000,
        listed_from="1990-01-02",
    )
    assert split_window.channel == CHANNEL_EXCLUDE
    assert split_window.reason == "tws_history_incomplete"
    assert split_window.channel != CHANNEL_SHORT_PAPER


def test_crypto_and_mes_not_hit_by_equity_short_rules():
    crypto_names = _symbols(tradable_as_of("2024-06-01", sleeve_id="crypto_spot"))
    assert "BTCUSDT" in crypto_names
    assert "BBBY" not in crypto_names
    mes_names = _symbols(tradable_as_of("2024-06-01", sleeve_id="us_future"))
    assert "MES" in mes_names
    assert "BBBY" not in mes_names
    crypto = classify_history(
        "crypto_spot",
        "BTCUSDT",
        generate_bars("BTCUSDT", n=80, timeframe="1h"),
        tape="binance_public",
    )
    assert crypto.channel == CHANNEL_CRYPTO
    mes = classify_history(
        "us_future",
        "MES",
        _daily(date(2023, 1, 1), 3 * 365 + 2),
        tape="ibkr",
        pull_limit=1200,
    )
    assert mes.channel == CHANNEL_MES
    assert mes.five_year_backtest is False


def test_runtime_wires_selection_not_mining_into_backtest_names(tmp_path: Path):
    rt = _runtime(tmp_path)
    names = rt._backtest_universe("us_equity", ["rsi14_mr"])
    assert names[0] == "SPY"
    assert "QQQ" in names
    assert "AAPL" in names
    assert "IWM" not in names
    assert "BBBY" not in names
    assert len(names) <= 12
    mining = rt.mining_universe_as_of("us_equity", "2018-06-01")
    assert mining["n"] > len(names)
    assert any(row["symbol"] == "BBBY" for row in mining["members"])
    bt = rt.backtest_asteroid("ast_rsi14_mr_us_equity")
    assert bt["ok"] is True
    metrics = (bt.get("backtest") or {}).get("metrics") or {}
    assert int(metrics.get("mining_universe_n") or 0) > len(WATCHLISTS["us_equity"])
    assert list(metrics.get("selection_universe") or []) == list(WATCHLISTS["us_equity"])
    assert metrics.get("mining_universe_as_of")
    assert metrics.get("mining_source") == "mining_universe_as_of"
    as_of = metrics.get("mining_universe_as_of")
    roster = _symbols(rt.research_mining_names("us_equity", as_of))
    assert "mining_symbols" not in metrics
    assert "mining_estimate_detail" not in metrics
    assert int(metrics.get("mining_universe_n") or 0) == len(roster)
    assert roster != set(screen_for("us_equity"))
    assert "BBBY" not in {row.get("symbol") for row in (metrics.get("universe") or [])}
