"""Freeze a promoted horse and walk the second sample in the second sandbox."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import math
from typing import Any, Callable

from pulsar.markets.sandbox import SandboxCosts, SandboxQuote, quote_fill
from pulsar.ports.market import Bar
from pulsar.research.fills import plan_fill, tradable_sign
from pulsar.research.rsi.family import FactorSpec


SignalFn = Callable[[list[Bar]], float]


@dataclass
class SandboxIntent:
    symbol: str
    side: str
    quantity: float
    signal: int
    quote: SandboxQuote
    reason: str = "signal"


def dump_spec(spec: FactorSpec) -> dict[str, Any]:
    return {
        "id": spec.id,
        "name": spec.name,
        "family": spec.family,
        "kind": spec.kind,
        "params": dict(spec.params or {}),
        "description": spec.description,
        "complexity": int(spec.complexity),
        "source": spec.source or "",
    }


def load_spec(data: dict[str, Any] | None) -> FactorSpec | None:
    if not isinstance(data, dict) or not data.get("id"):
        return None
    return FactorSpec(
        id=str(data["id"]),
        name=str(data.get("name") or data["id"]),
        family=str(data.get("family") or "rsi"),
        kind=str(data.get("kind") or "rsi_mean_reversion"),
        params=dict(data.get("params") or {}),
        description=str(data.get("description") or ""),
        complexity=int(data.get("complexity") or 1),
        source=str(data.get("source") or ""),
    )


def bar_ts(bar: Any) -> datetime:
    raw = getattr(bar, "ts", None)
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=timezone.utc)
        return raw
    if raw is None:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    text = str(raw)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_ts(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def as_of_upper_bound(as_of: object) -> datetime | None:
    """将日期/时间戳统一解析为 UTC 上界：纯日期自动补到当日 23:59:59.999999+00:00。"""
    if as_of is None or as_of == "":
        return None
    if isinstance(as_of, datetime):
        return as_of if as_of.tzinfo else as_of.replace(tzinfo=timezone.utc)
    if isinstance(as_of, date):
        return datetime(as_of.year, as_of.month, as_of.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
    text = str(as_of).strip()
    if not text:
        return None
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            year, month, day = (int(part) for part in text.split("-"))
            return datetime(year, month, day, 23, 59, 59, 999999, tzinfo=timezone.utc)
        except ValueError:
            return None
    return parse_ts(text)


def second_sample(bars: list[Bar], cutoff: object) -> list[Bar]:
    edge = parse_ts(cutoff)
    if edge is None:
        return list(bars)
    return [bar for bar in bars if bar_ts(bar) > edge]


def cutoff_of(bars: list[Bar]) -> str | None:
    if not bars:
        return None
    return bar_ts(bars[-1]).isoformat()


def edge_on_tape(bars: list[Bar], as_of: object) -> datetime | None:
    """Map a research as-of onto the last tape bar that is still in that window."""

    if not bars:
        return None
    text = str(as_of or "").strip()
    dt = parse_ts(as_of)
    if dt is None:
        return None
    date_only = "T" not in text and " " not in text
    if date_only:
        day = dt.date()
        same = [bar for bar in bars if bar_ts(bar).date() == day]
        if same:
            return bar_ts(same[-1])
    before = [bar for bar in bars if bar_ts(bar) <= dt]
    if before:
        return bar_ts(before[-1])
    return None


def research_freeze_cutoff(
    bars: list[Bar],
    *,
    snapshot_as_ofs: list[str] | None = None,
    extend_previous_as_of: str | None = None,
) -> str | None:
    """Last bar of the research window, not wall clock, not the newest tape tail.

    Prefer the latest research snapshot or pre-extend last bar that sits
    strictly before the current tape last. If nothing is earlier, freeze at
    the tape last (second sample stays empty until new bars arrive).
    """

    tape_last = cutoff_of(bars)
    if not tape_last:
        return None
    last_dt = parse_ts(tape_last)
    if last_dt is None:
        return tape_last
    candidates: list[datetime] = []
    for raw in snapshot_as_ofs or []:
        edge = edge_on_tape(bars, raw)
        if edge is not None and edge < last_dt:
            candidates.append(edge)
    if candidates:
        return max(candidates).isoformat()
    prev_edge = edge_on_tape(bars, extend_previous_as_of) if extend_previous_as_of else None
    if prev_edge is not None and prev_edge < last_dt:
        return prev_edge.isoformat()
    return tape_last


def metrics_from_orders(
    orders: list[dict[str, Any]],
    *,
    starting_cash: float,
    last_mark: float | None = None,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    """Map second-sandbox fills onto the report metric fields. Does not halt."""

    cash = float(starting_cash or 0.0)
    start = cash if cash > 0 else 1.0
    qty = 0.0
    avg = 0.0
    curve = [1.0]
    closed = 0
    wins = 0
    last_price = last_mark
    for row in orders:
        side = str(row.get("side") or "")
        size = float(row.get("quantity") or 0.0)
        price = float(row.get("price") or 0.0)
        fee = float(row.get("fee") or 0.0)
        if size <= 0 or price <= 0:
            continue
        signed = size if side == "buy" else -size
        if qty == 0 or (qty > 0 and signed > 0) or (qty < 0 and signed < 0):
            new_qty = qty + signed
            if abs(new_qty) > 1e-12:
                avg = (avg * abs(qty) + price * abs(signed)) / abs(new_qty)
            qty = new_qty
        else:
            close_qty = min(abs(signed), abs(qty))
            realized = (price - avg) * close_qty * (1 if qty > 0 else -1)
            closed += 1
            if realized > 0:
                wins += 1
            qty += signed
            if abs(qty) < 1e-12:
                qty = 0.0
                avg = 0.0
        if side == "buy":
            cash -= size * price + fee
        else:
            cash += size * price - fee
        last_price = price
        curve.append((cash + qty * price) / start)
    mark = float(last_mark) if last_mark is not None else last_price
    if mark is not None:
        equity = cash + qty * float(mark)
        if curve:
            curve[-1] = equity / start
        else:
            curve.append(equity / start)
    peak = curve[0] if curve else 1.0
    drawdown = 0.0
    for value in curve:
        peak = max(peak, value)
        if peak > 0:
            drawdown = max(drawdown, (peak - value) / peak)
    return {
        "total_return": (curve[-1] - 1.0) if curve else 0.0,
        "max_drawdown": drawdown,
        "win_rate": (wins / closed) if closed else None,
        "equity_curve": curve,
        "closed_trades": closed,
        "snapshot_id": snapshot_id,
        "packet": {"sandbox": "second"},
    }


def _quote_fee(quote: SandboxQuote, size: float, costs: SandboxCosts) -> float:
    raw_fee = getattr(quote, "fee", None)
    if raw_fee is not None:
        return max(0.0, float(raw_fee))
    bps = float(getattr(quote, "commission_bps", costs.commission_bps) or 0.0)
    return max(0.0, float(size)) * float(quote.price) * bps / 10_000.0


def walk_intents(
    bars: list[Bar],
    *,
    symbol: str,
    cutoff: object,
    last_replay: object,
    pending: dict[str, Any] | None,
    signal_fn: SignalFn,
    asset_class: str,
    costs: SandboxCosts,
    current_qty: float,
    unit: float,
    unit_fn: Callable[[list[Bar]], float] | None = None,
    tape: str | None = None,
    accept_fill: Callable[[str, datetime], bool] | None = None,
    accept_book: Callable[[str, float, SandboxQuote, Bar], bool] | None = None,
    available_cash: float | None = None,
    cash_cap: bool = False,
) -> tuple[list[SandboxIntent], dict[str, Any] | None, str | None]:
    """    信号看完这根，成交在后面那根的开盘。

    accept_fill 和 accept_book 只给分钟对照用。没通过就不追加意图，也不改数量。
    unit_fn 按信号这根已经收完的收盘定数量。后面那根的收盘不参加这一笔。
    研究日线那条不传，行为不变。
    cash_cap=True 且传入 available_cash 时，买单按实时现金校验与缩量，绝不透支。
    """
    delay = max(1, int(costs.delay_bars))
    edge = parse_ts(cutoff)
    replayed = parse_ts(last_replay)
    start = 0
    if replayed is not None:
        start = next((i for i, bar in enumerate(bars) if bar_ts(bar) > replayed), len(bars))
    qty = float(current_qty)
    cash: float | None = float(available_cash) if (cash_cap and available_cash is not None) else None
    waiting = dict(pending) if pending else None
    intents: list[SandboxIntent] = []
    for i in range(start, len(bars)):
        bar = bars[i]
        if waiting:
            sig_i = _index_at(bars, waiting.get("signal_ts"))
            if sig_i is not None and i >= sig_i + delay:
                if edge is None or bar_ts(bar) > edge:
                    side = str(waiting.get("side") or "")
                    size = float(waiting.get("qty") or 0)
                    sign = int(waiting.get("sign") or 0)
                    signal_ts = str(waiting.get("signal_ts") or "")
                    take = bool(side and size > 0)
                    if take and accept_fill is not None and not accept_fill(signal_ts, bar_ts(bar)):
                        take = False
                    quote: SandboxQuote | None = None
                    fee = 0.0
                    if take:
                        quote = quote_fill(
                            side,
                            bar,
                            size,
                            costs,
                            signal_ts=signal_ts,
                            tape=tape,
                        )
                        fee = _quote_fee(quote, size, costs)
                        if side == "buy" and cash is not None:
                            total_cost = size * quote.price + fee
                            if total_cost > cash + 1e-9:
                                fee_rate = fee / max(size * quote.price, 1e-9)
                                denom = quote.price * (1.0 + max(0.0, fee_rate))
                                if cash <= 0.0 or denom <= 0.0:
                                    size = 0.0
                                elif asset_class == "us_equity":
                                    size = float(math.floor(cash / denom + 1e-12))
                                else:
                                    size = max(0.0, (cash / denom) * (1.0 - 1e-9))
                                if size <= 0.0:
                                    take = False
                                else:
                                    quote = quote_fill(
                                        side,
                                        bar,
                                        size,
                                        costs,
                                        signal_ts=signal_ts,
                                        tape=tape,
                                    )
                                    fee = _quote_fee(quote, size, costs)
                                    if size * quote.price + fee > cash + 1e-9:
                                        if asset_class == "us_equity" and size >= 1.0:
                                            size = float(int(size) - 1)
                                            if size > 0.0:
                                                quote = quote_fill(
                                                    side,
                                                    bar,
                                                    size,
                                                    costs,
                                                    signal_ts=signal_ts,
                                                    tape=tape,
                                                )
                                                fee = _quote_fee(quote, size, costs)
                                        if size <= 0.0 or size * quote.price + fee > cash + 1e-9:
                                            take = False
                        if take and accept_book is not None and not accept_book(side, size, quote, bar):
                            take = False
                    if take and quote is not None:
                        intents.append(
                            SandboxIntent(
                                symbol=symbol,
                                side=side,
                                quantity=size,
                                signal=sign,
                                quote=quote,
                            )
                        )
                        qty = qty + size if side == "buy" else qty - size
                        if cash is not None:
                            if side == "buy":
                                cash = max(0.0, cash - (size * quote.price + fee))
                            else:
                                cash += size * quote.price - fee
                waiting = None
        if edge is not None and bar_ts(bar) <= edge:
            continue
        if waiting:
            continue
        prefix = bars[: i + 1]
        raw = float(signal_fn(prefix))
        sign = tradable_sign(raw, asset_class)
        size_unit = float(unit_fn(prefix)) if unit_fn is not None else unit
        planned = plan_fill(sign, qty, size_unit)
        if planned is None and size_unit <= 0.0 and sign == 0 and abs(qty) > 1e-12:
            planned = ("sell" if qty > 0 else "buy", abs(qty))
        if planned is None:
            continue
        side, size = planned
        waiting = {
            "sign": sign,
            "side": side,
            "qty": size,
            "signal_ts": bar_ts(bar).isoformat(),
        }
    last_ts = bar_ts(bars[-1]).isoformat() if bars else (replayed.isoformat() if replayed else None)
    return intents, waiting, last_ts


def _index_at(bars: list[Bar], ts: object) -> int | None:
    edge = parse_ts(ts)
    if edge is None:
        return None
    for i, bar in enumerate(bars):
        if bar_ts(bar) == edge:
            return i
    return None
