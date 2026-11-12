from pathlib import Path

import numpy as np

from pulsar.agents.risk_officer import RiskOfficer
from pulsar.backtest.engine import run_signal
from pulsar.config import Settings
from pulsar.db import Database
from pulsar.decision.rules import RuleDecisionPort
from pulsar.markets.paper import PaperBook
from pulsar.markets.registry import MarketRegistry
from pulsar.ports.market import Order
from pulsar.recursive_self_improvement.drawdown import (
    file_rsi_proposal,
    hypothesis_for,
    judge_drawdown,
)
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import BookLimits


def _officer(tmp_path: Path) -> tuple[RiskOfficer, KillSwitch, PaperBook]:
    db = Database(tmp_path / "t.db")
    kill = KillSwitch()
    books = {
        "spot": BookLimits("spot", 0.05, 0.02, 0.08),
        "equity": BookLimits("equity", 0.05, 0.02, 0.08),
        "futures": BookLimits("futures", 0.02, 0.01, 0.05),
    }
    risk = RiskOfficer(db, RuleDecisionPort(), kill, books)
    settings = Settings(pulsar_db_path=tmp_path / "t.db", pulsar_data_dir=tmp_path)
    book = MarketRegistry(settings).spot_book
    return risk, kill, book


def _order(quantity: float = 0.001) -> Order:
    return Order(symbol="BTCUSDT", side="buy", quantity=quantity)


def test_drawdown_does_not_trip_on_paper_or_live(tmp_path: Path):
    risk, kill, book = _officer(tmp_path)
    book.peak_equity = 100_000
    book.cash = 90_000
    risk.review_book("binance_spot", book, live=False)
    assert not kill.tripped
    assert risk.drawdown_input()["hard_stop"] is False
    assert risk.last_drawdown == 0.1
    risk.review_book("binance_spot", book, live=True)
    assert not kill.tripped
    ok, reason = risk.allow_order(
        "binance_spot", _order(), book, 40_000, False, True, "local"
    )
    assert ok and reason == "ok"


def test_daily_loss_hard_block_is_live_only(tmp_path: Path):
    risk, kill, book = _officer(tmp_path)
    book.day_realized = -3_000
    risk.review_book("binance_spot", book, live=False)
    assert not kill.tripped
    ok, _reason = risk.allow_order(
        "binance_spot", _order(), book, 40_000, False, True, "local"
    )
    assert ok
    assert not kill.tripped
    risk.review_book("binance_spot", book, live=True)
    assert kill.tripped
    assert "daily loss" in (kill.reason or "")


def test_position_cap_blocks_only_live_and_exposure_waits_for_a_person(tmp_path: Path):
    risk, kill, book = _officer(tmp_path)
    book.fill(_order(1), 10_000, "crypto_spot")
    small = _order(0.0001)
    ok, reason = risk.allow_order("binance_spot", small, book, 10_000, False, True, "local")
    assert ok and reason == "ok"
    names = {row.gate: row for row in risk.last_findings}
    assert names["symbol_exposure"].breached
    assert names["symbol_exposure"].hard_block is False
    assert names["symbol_exposure"].needs_human
    assert names["position_cap"].hard_block is False
    blocked, why = risk.allow_order("binance_spot", small, book, 10_000, True, True, "local")
    assert not blocked and why == "exposure_needs_human"
    assert not kill.tripped
    risk.confirm_symbol_exposure("binance_spot", "BTCUSDT")
    allowed, reason = risk.allow_order("binance_spot", small, book, 10_000, True, True, "local")
    assert allowed and reason == "ok"
    huge = _order(1)
    denied, why = risk.allow_order("binance_spot", huge, book, 10_000, True, True, "local")
    assert not denied and why == "notional_limit"
    paper_ok, paper_reason = risk.allow_order(
        "binance_spot", huge, book, 10_000, False, True, "local"
    )
    assert paper_ok and paper_reason == "ok"


def test_backtest_walk_is_not_cut_short_by_drawdown():
    close = np.linspace(100, 40, 30)
    result = run_signal(close, np.ones(30), fee_bps=1)
    assert len(result.equity) == len(close)
    assert result.max_drawdown > 0.4


def test_drawdown_judgment_files_a_proposal_without_granting(tmp_path: Path):
    aging = judge_drawdown(drawdown=0.07, limit=0.08, sharpe=0.4, win_rate=0.5)
    failure = judge_drawdown(
        drawdown=0.12,
        limit=0.08,
        sharpe=-0.2,
        excess_sharpe=-0.3,
        win_rate=0.2,
    )
    stop = judge_drawdown(drawdown=0.5, limit=0.08, sharpe=-1.0)
    quiet = judge_drawdown(drawdown=0.02, limit=0.08, sharpe=0.8, win_rate=0.6)
    assert aging["verdict"] == "parameter_aging"
    assert failure["verdict"] == "factor_failure"
    assert stop["verdict"] == "stop"
    assert quiet["verdict"] == "observe"
    assert aging["hard_stop"] is False
    db = Database(tmp_path / "t.db")
    stage = file_rsi_proposal(
        db,
        sleeve_id="crypto_spot",
        verdict=failure["verdict"],
        drawdown=failure["drawdown"],
        hypothesis=hypothesis_for(failure, "rsi14_mr"),
        strategy_id="rsi14_mr",
    )
    assert stage["status"] == "proposed"
    assert not stage.get("granted_scopes")
    assert stage["resources"]["live_opened_by_loop"] is False
    assert stage["resources"]["auto_grant"] is False
    assert "enable_live" not in stage["requested_scopes"]
    assert "RS Index(14)" in stage["inventory"]["hypothesis"]
    assert "人准许" in stage["inventory"]["hypothesis"]
