"""冻住之后的对照钟。

每个策略只看见已经收完、并且不晚于自己这一分钟的 K 线。
美股只走美东常规时段。加密全天。期货不另编假期表。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pulsar.markets.equity_daily_extend import NYSE_TZ
from pulsar.markets.minute_screen import last_closed_minute
from pulsar.markets.sandbox import SandboxCosts, SandboxQuote, quote_fill
from pulsar.ports.market import Bar
from pulsar.research.second_sandbox import bar_ts, parse_ts

_EQUITY_OPEN = 9 * 60 + 30
_EQUITY_CLOSE = 16 * 60


def resolve_execution_clock(
    execution_minute: datetime | str | None,
    now: datetime | None = None,
) -> datetime:
    """这一分钟。不能晚于已经收完的最后一分钟。"""

    closed = last_closed_minute(now)
    chosen = parse_ts(execution_minute)
    if chosen is None:
        return closed
    chosen = _floor_minute(chosen)
    if chosen > closed:
        return closed
    return chosen


def in_execution_session(sleeve_id: str, ts: datetime) -> bool:
    """这一分钟能不能走。美股看常规时段，周末不算。加密和期货不另编假期。"""

    if sleeve_id == "crypto_spot":
        return True
    if sleeve_id == "us_future":
        return True
    if sleeve_id not in {"us_equity", "us_equity_short"}:
        return False
    local = _as_utc(ts).astimezone(NYSE_TZ)
    if local.weekday() >= 5:
        return False
    minute_of_day = local.hour * 60 + local.minute
    return _EQUITY_OPEN <= minute_of_day < _EQUITY_CLOSE


def clip_execution_bars(
    bars: list[Bar],
    *,
    clock: datetime,
    sleeve_id: str,
) -> list[Bar]:
    """丢掉还没走到的分钟，以及这条线时段外的分钟。不补缺的分钟。"""

    end = _floor_minute(clock)
    kept: list[Bar] = []
    seen: set[str] = set()
    for bar in sorted(bars, key=bar_ts):
        ts = _as_utc(bar_ts(bar))
        floored = _floor_minute(ts)
        if floored > end:
            continue
        if not in_execution_session(sleeve_id, ts):
            continue
        key = floored.isoformat()
        if key in seen:
            continue
        seen.add(key)
        kept.append(bar)
    return kept


def has_clock_minute(bars: list[Bar], clock: datetime) -> bool:
    end = _floor_minute(clock)
    return any(_floor_minute(bar_ts(bar)) == end for bar in bars)


def minute_fill_can_book(
    sleeve_id: str,
    side: str,
    booked_qty: float,
    priced_qty: float,
    quote: SandboxQuote,
    fill_bar: Bar,
    costs: SandboxCosts,
) -> bool:
    """分钟成交落账前的三道检查。对不上就不记这一笔。"""

    if sleeve_id in {"us_equity", "us_equity_short"} and not _whole_shares(booked_qty):
        return False
    signal = parse_ts(quote.signal_ts)
    fill = parse_ts(quote.fill_ts)
    if signal is None or fill is None or fill <= signal:
        return False
    if abs((bar_ts(fill_bar) - fill).total_seconds()) >= 1:
        return False
    expected = quote_fill(
        side,
        fill_bar,
        priced_qty,
        costs,
        signal_ts=quote.signal_ts,
        urgent=False,
        tape=quote.tape,
    )
    if not _same(expected.mid, float(fill_bar.open)):
        return False
    return _same(quote.mid, expected.mid) and _same(quote.price, expected.price)


def _whole_shares(quantity: float) -> bool:
    if quantity <= 0:
        return False
    nearest = round(quantity)
    return nearest >= 1 and abs(quantity - nearest) <= 1e-9


def _same(left: float, right: float) -> bool:
    return abs(float(left) - float(right)) <= 1e-9


def minute_fill_is_next(signal_ts: object, fill_ts: object) -> bool:
    """成交必须是信号那一分钟的下一分钟。缺了就不能跳到更后面。"""

    signal = parse_ts(signal_ts)
    fill = parse_ts(fill_ts)
    if signal is None or fill is None:
        return False
    return _floor_minute(fill) - _floor_minute(signal) == timedelta(minutes=1)


def _floor_minute(ts: datetime) -> datetime:
    moment = _as_utc(ts)
    return moment.replace(second=0, microsecond=0)


def _as_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)
