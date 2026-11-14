"""Offline daily history channels.

US equity champion-pool and main paper book need 5 natural years of the
name's own daily bars. Short US names get an isolated paper channel.
MES uses 3 natural years of MES itself. Crypto hourly bars are untouched.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.markets.tapes import LIVE_TAPES, STORED_TAPES
from pulsar.sleeves import SHORT_EQUITY_SLEEVE_ID

NATURAL_YEAR_DAYS = 365
US_EQUITY_YEARS = 5
US_EQUITY_SHORT_PAPER_YEARS = 2
US_EQUITY_OBSERVE_YEARS = 1
MES_YEARS = 3

CHANNEL_FIVE_YEAR = "five_year"
CHANNEL_SHORT_PAPER = "short_paper"
CHANNEL_OBSERVE = "observe"
CHANNEL_EXCLUDE = "exclude"
CHANNEL_MES = "mes_three_year"
CHANNEL_CRYPTO = "crypto_hourly"

REASON_ZH = {
    "five_year_champion": "满 5 个自然年，可进五年冠军池和主纸面账本。",
    "short_paper_isolated": "满 2 年但不足 5 年：独立纸面，隔离记账，没有五年回测印章。",
    "observe_only": "满 1 年但不足 2 年：只观察，不自动晋升。",
    "shorter_than_one_year": "不足 1 个自然年：排除，不进离线策略回测。",
    "cache_too_short": "本地缓存或拉取窗口盖不住该标的应有的历史深度，不能当成短历史。",
    "tws_unavailable": "TWS 不可用，又没有够长的已存真K线。不能把长历史标的送进短样本通道。",
    "mes_three_year": "满 3 个自然年的纯 MES 日线，可进期货纸面。不拼接 ES。",
    "mes_too_short": "MES 自身日线不满 3 个自然年。不拼接 ES，也不套美股短样本通道。",
    "crypto_hourly": "比特币小时带不套五年日线门槛，也不走短样本通道。",
    "no_bars": "没有日线，不能分档。",
    "tws_history_incomplete": "档案显示这只标的上市已满 5 年，但拿到的日线不够长。不当成短历史，先排除。",
}


@dataclass(frozen=True)
class HistoryVerdict:
    channel: str
    reason: str
    reason_zh: str
    five_year_backtest: bool
    mes_three_year: bool
    coverage_complete: bool
    first: str | None
    last: str | None
    calendar_days: int
    admit_eval: bool
    admit_paper: bool
    admit_champion: bool
    promotion_sleeve_id: str
    symbol: str
    sleeve_id: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "history_channel": self.channel,
            "history_reason": self.reason,
            "history_reason_zh": self.reason_zh,
            "five_year_backtest": self.five_year_backtest,
            "mes_three_year": self.mes_three_year,
            "coverage_complete": self.coverage_complete,
            "first": self.first,
            "last": self.last,
            "calendar_days": self.calendar_days,
            "admit_eval": self.admit_eval,
            "admit_paper": self.admit_paper,
            "admit_champion": self.admit_champion,
            "promotion_sleeve_id": self.promotion_sleeve_id,
            "symbol": self.symbol,
            "sleeve_id": self.sleeve_id,
        }


def bar_day(bar: Any) -> date | None:
    raw = getattr(bar, "ts", None)
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            raw = raw.replace(tzinfo=timezone.utc)
        return raw.date()
    if raw is None:
        return None
    text = str(raw).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.date()


def bar_span(bars: list[Any] | None) -> tuple[date | None, date | None, int]:
    days = [day for day in (bar_day(bar) for bar in bars or []) if day is not None]
    if not days:
        return None, None, 0
    first = min(days)
    last = max(days)
    return first, last, (last - first).days


def add_natural_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def spans_natural_years(first: date | None, last: date | None, years: int) -> bool:
    """Calendar span in natural days. Not a trading-day count."""

    if first is None or last is None or years <= 0:
        return False
    if last >= add_natural_years(first, years):
        return True
    return (last - first).days >= years * NATURAL_YEAR_DAYS


def stamp_history(metrics: dict[str, Any], verdict: HistoryVerdict) -> dict[str, Any]:
    metrics.update(verdict.as_dict())
    return metrics


def allows_paper_fill(asteroid_sleeve_id: str, verdict: HistoryVerdict) -> bool:
    if asteroid_sleeve_id == SHORT_EQUITY_SLEEVE_ID:
        return verdict.channel == CHANNEL_SHORT_PAPER
    if verdict.sleeve_id == "us_equity":
        return verdict.channel == CHANNEL_FIVE_YEAR
    if verdict.sleeve_id == "us_future":
        return verdict.channel == CHANNEL_MES
    return True


def listing_day_as_of(
    listed_from: date | datetime | str | None,
    as_of: date | datetime | str | None,
    bars: list[Any] | None,
) -> date | None:
    """Listing first day relative to the backtest as_of.

    If the name listed on or before as_of minus 5 natural years,
    archive_known 1990-01-02 is an acceptable first day. If it has
    been listed less than 5 years as of as_of, use the earliest
    obtained K line.
    """

    listed = _listed_day(listed_from)
    as_of_day = _listed_day(as_of)
    first, _, _ = bar_span(bars)
    if as_of_day is None:
        return listed
    five_start = add_natural_years(as_of_day, -US_EQUITY_YEARS)
    if listed is not None and listed <= five_start:
        return listed
    return first or listed


def classify_history(
    sleeve_id: str,
    symbol: str,
    bars: list[Any] | None,
    *,
    tape: str | None = None,
    pull_limit: int | None = None,
    coverage_complete: bool | None = None,
    listed_from: date | str | None = None,
    as_of: date | datetime | str | None = None,
) -> HistoryVerdict:
    """Pick the history channel from the name's own bars.

    Short-sample relaxation is US equity only. A long-history name with a
    short local cache is excluded, not sent to the short channel.
    """

    name = str(symbol or "").strip().upper()
    sid = str(sleeve_id or "")
    first, last, calendar_days = bar_span(bars)
    first_s = first.isoformat() if first else None
    last_s = last.isoformat() if last else None
    tape_name = str(tape or "")
    limit = int(pull_limit) if pull_limit is not None else research_bar_limit(sid)

    if sid == "crypto_spot":
        return _verdict(
            CHANNEL_CRYPTO,
            "crypto_hourly",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            True,
            eval_ok=True,
            paper=True,
            champion=True,
        )

    if sid == "us_future":
        need = research_bar_limit("us_future")
        covered = _coverage_complete(
            bars_ok=spans_natural_years(first, last, MES_YEARS),
            tape=tape_name,
            pull_limit=limit,
            need_limit=need,
            override=coverage_complete,
        )
        if spans_natural_years(first, last, MES_YEARS):
            return _verdict(
                CHANNEL_MES,
                "mes_three_year",
                sid,
                name,
                first_s,
                last_s,
                calendar_days,
                True,
                mes=True,
                eval_ok=True,
                paper=True,
                champion=True,
            )
        reason = "mes_too_short" if covered else _incomplete_reason(tape_name)
        return _verdict(
            CHANNEL_EXCLUDE,
            reason,
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            covered,
            eval_ok=False,
            paper=False,
            champion=False,
        )

    need = research_bar_limit("us_equity")
    covered = _coverage_complete(
        bars_ok=spans_natural_years(first, last, US_EQUITY_YEARS),
        tape=tape_name,
        pull_limit=limit,
        need_limit=need,
        override=coverage_complete,
    )
    if first is None or last is None:
        return _verdict(
            CHANNEL_EXCLUDE,
            "no_bars",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            False,
            eval_ok=False,
            paper=False,
            champion=False,
        )
    if spans_natural_years(first, last, US_EQUITY_YEARS):
        return _verdict(
            CHANNEL_FIVE_YEAR,
            "five_year_champion",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            True,
            five_year=True,
            eval_ok=True,
            paper=True,
            champion=True,
        )
    if not covered:
        return _verdict(
            CHANNEL_EXCLUDE,
            _incomplete_reason(tape_name),
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            False,
            eval_ok=False,
            paper=False,
            champion=False,
        )
    listed = (
        listing_day_as_of(listed_from, as_of, bars)
        if as_of is not None
        else _listed_day(listed_from)
    )
    if listed is not None and last is not None and spans_natural_years(listed, last, US_EQUITY_YEARS):
        return _verdict(
            CHANNEL_EXCLUDE,
            "tws_history_incomplete",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            True,
            eval_ok=False,
            paper=False,
            champion=False,
        )
    if spans_natural_years(first, last, US_EQUITY_SHORT_PAPER_YEARS):
        return _verdict(
            CHANNEL_SHORT_PAPER,
            "short_paper_isolated",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            True,
            eval_ok=True,
            paper=True,
            champion=False,
            promotion_sleeve_id=SHORT_EQUITY_SLEEVE_ID,
        )
    if spans_natural_years(first, last, US_EQUITY_OBSERVE_YEARS):
        return _verdict(
            CHANNEL_OBSERVE,
            "observe_only",
            sid,
            name,
            first_s,
            last_s,
            calendar_days,
            True,
            eval_ok=True,
            paper=False,
            champion=False,
        )
    return _verdict(
        CHANNEL_EXCLUDE,
        "shorter_than_one_year",
        sid,
        name,
        first_s,
        last_s,
        calendar_days,
        True,
        eval_ok=False,
        paper=False,
        champion=False,
    )


def _coverage_complete(
    *,
    bars_ok: bool,
    tape: str,
    pull_limit: int,
    need_limit: int,
    override: bool | None,
) -> bool:
    if override is not None:
        return bool(override)
    if bars_ok:
        return True
    if tape in LIVE_TAPES and pull_limit >= need_limit:
        return True
    return False


def _listed_day(value: date | datetime | str | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) >= 10:
        return date.fromisoformat(text[:10])
    return None


def _incomplete_reason(tape: str) -> str:
    if tape in STORED_TAPES:
        return "tws_unavailable"
    if tape in LIVE_TAPES:
        return "cache_too_short"
    return "cache_too_short"


def _verdict(
    channel: str,
    reason: str,
    sleeve_id: str,
    symbol: str,
    first: str | None,
    last: str | None,
    calendar_days: int,
    covered: bool,
    *,
    five_year: bool = False,
    mes: bool = False,
    eval_ok: bool,
    paper: bool,
    champion: bool,
    promotion_sleeve_id: str | None = None,
) -> HistoryVerdict:
    return HistoryVerdict(
        channel=channel,
        reason=reason,
        reason_zh=REASON_ZH[reason],
        five_year_backtest=five_year,
        mes_three_year=mes,
        coverage_complete=covered,
        first=first,
        last=last,
        calendar_days=calendar_days,
        admit_eval=eval_ok,
        admit_paper=paper,
        admit_champion=champion,
        promotion_sleeve_id=promotion_sleeve_id or sleeve_id,
        symbol=symbol,
        sleeve_id=sleeve_id,
    )
