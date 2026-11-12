from __future__ import annotations

from pulsar.db import Database
from pulsar.markets.paper import PaperBook
from pulsar.ports.decision import DecisionPort, DecisionRequest, Question
from pulsar.ports.market import Order
from pulsar.risk.gates import GateFinding, evaluate_gates
from pulsar.risk.killswitch import KillSwitch
from pulsar.risk.limits import BookLimits, book_for_market


class RiskOfficer:
    """May trip the kill switch on a live daily-loss breach. May not invent limits.

    Drawdown is recorded for Recursive Self-Improvement. It does not trip
    the kill switch on paper, sandbox, backtest, or live.
    """

    name = "risk_officer"

    def __init__(
        self,
        db: Database,
        decision: DecisionPort,
        kill: KillSwitch,
        books: dict[str, BookLimits],
    ) -> None:
        self.db = db
        self.decision = decision
        self.kill = kill
        self.books = books
        self.last_findings: list[GateFinding] = []
        self.last_drawdown = 0.0
        self.last_daily_loss = 0.0
        self._exposure_confirmed: set[tuple[str, str]] = set()

    def confirm_symbol_exposure(self, market_id: str, symbol: str) -> None:
        self._exposure_confirmed.add((market_id, symbol))

    def drawdown_input(self) -> dict[str, float | bool]:
        return {
            "drawdown_pct": self.last_drawdown,
            "daily_loss_pct": self.last_daily_loss,
            "hard_stop": False,
        }

    def review_book(self, market_id: str, book: PaperBook, *, live: bool = False) -> KillSwitch:
        key = book_for_market(market_id)
        limits = self.books[key]
        dd = book.drawdown_pct()
        daily = book.daily_loss_pct()
        self.last_drawdown = dd
        self.last_daily_loss = daily
        state = {
            "kill_already": self.kill.tripped,
            "live": live,
            "drawdown_pct": dd,
            "daily_loss_pct": daily,
            "max_drawdown_pct": limits.max_drawdown_pct,
            "max_daily_loss_pct": limits.max_daily_loss_pct,
        }
        noul = self.decision.decide(
            DecisionRequest(
                state=state,
                questions={
                    "should_trip_kill": Question(
                        type="noul",
                        instructions="Daily loss on live can trip. Drawdown cannot.",
                    )
                },
            )
        )
        self.db.log_decision(
            noul.backend,
            {"market": market_id, "live": live},
            noul.answers["should_trip_kill"].model_dump(),
        )
        self.db.add_risk_event(
            key,
            "drawdown",
            {
                "reason": "recorded_for_rsi",
                "market_id": market_id,
                "drawdown_pct": dd,
                "live": live,
                "hard_stop": False,
            },
        )
        if live and daily >= limits.max_daily_loss_pct:
            self._trip(key, f"daily loss {daily:.2%} >= {limits.max_daily_loss_pct:.2%}", market_id)
        return self.kill

    def allow_order(
        self,
        market_id: str,
        order: Order,
        book: PaperBook,
        price: float,
        live_enabled: bool,
        promoted: bool,
        grokbot_scope: str,
    ) -> tuple[bool, str]:
        if self.kill.tripped:
            return False, f"kill_switch:{self.kill.reason}"
        key = book_for_market(market_id)
        limits = self.books[key]
        findings = evaluate_gates(
            book=book,
            order=order,
            price=price,
            limits=limits,
            live=live_enabled,
        )
        self.last_findings = findings
        if grokbot_scope != "local" and live_enabled:
            return False, "grokbot_cannot_live"
        if live_enabled and not promoted:
            return False, "not_promoted"
        if live_enabled:
            position = _finding(findings, "position_cap")
            if position.breached:
                return False, "notional_limit"
            exposure = _finding(findings, "symbol_exposure")
            if exposure.breached and (market_id, order.symbol) not in self._exposure_confirmed:
                self.db.add_risk_event(
                    key,
                    "symbol_exposure",
                    {
                        "reason": "needs_human",
                        "market_id": market_id,
                        "symbol": order.symbol,
                        "detail": exposure.detail,
                        "hard_block": False,
                    },
                )
                return False, "exposure_needs_human"
        self.review_book(market_id, book, live=live_enabled)
        if self.kill.tripped:
            return False, f"kill_switch:{self.kill.reason}"
        return True, "ok"

    def _trip(self, book: str, reason: str, market_id: str) -> None:
        self.kill.trip(reason, book)
        self.db.add_risk_event(book, "kill", {"reason": reason, "market_id": market_id})
        self.db.audit(self.name, "kill_switch", {"reason": reason, "market": market_id})


def _finding(findings: list[GateFinding], gate: str) -> GateFinding:
    for row in findings:
        if row.gate == gate:
            return row
    raise KeyError(gate)
