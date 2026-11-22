"""Per-strategy paper ledger. One factor on one sleeve, not a blended book."""

from __future__ import annotations

from typing import Any


def attribute_orders(rows: list[dict[str, Any]]) -> dict[str, Any]:
    qty = 0.0
    avg = 0.0
    realized = 0.0
    fees = 0.0
    fills: list[dict[str, Any]] = []
    for row in rows:
        side = str(row.get("side") or "")
        size = float(row.get("quantity") or 0)
        price = float(row.get("price") or 0)
        fee = float(row.get("fee") or 0)
        fees += fee
        signed = size if side == "buy" else -size
        if qty == 0 or (qty > 0 and signed > 0) or (qty < 0 and signed < 0):
            new_qty = qty + signed
            if abs(new_qty) > 1e-12:
                avg = (avg * abs(qty) + price * abs(signed)) / abs(new_qty)
            else:
                avg = 0.0
            qty = new_qty
        else:
            close_qty = min(abs(signed), abs(qty))
            realized += (price - avg) * close_qty * (1 if qty > 0 else -1)
            qty += signed
            if abs(qty) < 1e-12:
                qty = 0.0
                avg = 0.0
        fills.append(
            {
                "id": row.get("id"),
                "side": side,
                "quantity": size,
                "price": price,
                "fee": fee,
                "ts": row.get("ts"),
                "symbol": row.get("symbol"),
                "mode": row.get("mode"),
                "tape": row.get("tape"),
                "asteroid_id": row.get("asteroid_id"),
            }
        )
    return {
        "quantity": qty,
        "avg_price": avg if abs(qty) > 1e-12 else 0.0,
        "realized_pnl": realized,
        "fees": fees,
        "fills": fills,
    }


def mark_pnl(book: dict[str, Any], mark: float | None) -> dict[str, Any]:
    qty = float(book.get("quantity") or 0)
    avg = float(book.get("avg_price") or 0)
    realized = float(book.get("realized_pnl") or 0)
    fees = float(book.get("fees") or 0)
    unrealized = None if mark is None or abs(qty) < 1e-12 else (float(mark) - avg) * qty
    net = realized - fees if unrealized is None else realized + unrealized - fees
    out = dict(book)
    out["mark"] = mark
    out["unrealized_pnl"] = unrealized
    out["net_pnl"] = net
    return out


def replay_notes(evidence: dict[str, Any], evaluations: list[dict[str, Any]]) -> dict[str, Any]:
    passes = []
    for ev in reversed(evaluations):
        metrics = ev.get("metrics") if isinstance(ev.get("metrics"), dict) else {}
        if metrics.get("role") == "scan":
            continue
        passes.append(
            {
                "created": ev.get("created"),
                "run_id": ev.get("run_id") or metrics.get("run_id"),
                "symbol": ev.get("symbol"),
                "passed": bool(ev.get("passed")),
                "sharpe": metrics.get("sharpe"),
                "excess_sharpe": metrics.get("excess_sharpe"),
                "tape": metrics.get("tape"),
                "trades": metrics.get("trades"),
            }
        )
    notes: list[dict[str, Any]] = []
    history = evidence.get("mining_history") if isinstance(evidence.get("mining_history"), list) else []
    current = evidence.get("mining") if isinstance(evidence.get("mining"), dict) else None
    for note in [*history, *([current] if current else [])]:
        if not isinstance(note, dict):
            continue
        narrative = note.get("narrative")
        if not narrative:
            continue
        notes.append(
            {
                "run_id": note.get("run_id"),
                "next_action": note.get("next_action"),
                "narrative": narrative,
            }
        )
    return {"passes": passes, "notes": notes}


def cash_from_orders(rows: list[dict[str, Any]], starting_cash: float) -> float:
    """Cash after these fills, starting from the sleeve's opening cash."""

    cash = float(starting_cash)
    for row in rows:
        qty = float(row.get("quantity") or 0)
        price = float(row.get("price") or 0)
        fee = float(row.get("fee") or 0)
        notional = qty * price
        side = str(row.get("side") or "").lower()
        if side in {"buy", "long"}:
            cash -= notional + fee
        else:
            cash += notional - fee
    return cash


def equity_from_books(cash: float, books: list[dict[str, Any]]) -> float:
    total = float(cash)
    for book in books:
        qty = float(book.get("quantity") or 0)
        if abs(qty) < 1e-12:
            continue
        mark = book.get("mark")
        if mark is None:
            mark = book.get("avg_price") or 0
        total += qty * float(mark)
    return total


def public_shares(sleeve_id: str, quantity: Any) -> float:
    """US stocks show whole shares. Cash and PnL still use the raw ledger quantity."""

    qty = float(quantity or 0)
    if sleeve_id != "us_equity":
        return qty
    whole = int(abs(qty) + 0.5)
    if whole == 0:
        return 0.0
    return (1.0 if qty > 0 else -1.0) * float(whole)


def public_book(book: dict[str, Any], sleeve_id: str) -> dict[str, Any]:
    qty = book.get("quantity")
    return {
        "symbol": book.get("symbol"),
        "quantity": qty,
        "shares": public_shares(sleeve_id, qty),
        "avg_price": book.get("avg_price"),
        "realized_pnl": book.get("realized_pnl"),
        "unrealized_pnl": book.get("unrealized_pnl"),
        "net_pnl": book.get("net_pnl"),
        "fees": book.get("fees"),
        "mark": book.get("mark"),
    }


def books_by_symbol(rows: list[dict[str, Any]], marks: dict[str, float | None]) -> list[dict[str, Any]]:
    """One paper book per symbol. The sleeve total stays a separate blend of the same fills."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if symbol not in grouped:
            order.append(symbol)
            grouped[symbol] = []
        grouped[symbol].append(row)
    books: list[dict[str, Any]] = []
    for symbol in order:
        book = mark_pnl(attribute_orders(grouped[symbol]), marks.get(symbol))
        book["symbol"] = symbol
        books.append(book)
    return books


def symbol_reads(evaluations: list[dict[str, Any]], primary: str) -> list[dict[str, Any]]:
    """Latest pass or scan for each symbol this factor has actually looked at."""
    latest: dict[str, dict[str, Any]] = {}
    for ev in evaluations:
        symbol = str(ev.get("symbol") or "")
        if not symbol or symbol in latest:
            continue
        metrics = ev.get("metrics") if isinstance(ev.get("metrics"), dict) else {}
        role = str(metrics.get("role") or ("primary" if symbol == primary else "scan"))
        latest[symbol] = {
            "symbol": symbol,
            "primary": role != "scan" and symbol == primary,
            "role": role,
            "passed": bool(ev.get("passed")),
            "excess_sharpe": metrics.get("excess_sharpe"),
            "sharpe": metrics.get("sharpe"),
            "tape": metrics.get("tape"),
            "trades": metrics.get("trades"),
        }
    rows = list(latest.values())
    rows.sort(key=lambda row: (not row["primary"], str(row["symbol"])))
    return rows
