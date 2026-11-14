"""Backfill existing local US equity daily tapes and MES daily.

History K lines only. Does not place orders, open paper trading, or
touch mainnet. Writes only under the local tapes directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pulsar.markets.remote import fetch_ibkr_bars, ibkr_pull_timeout, ping_ibkr
from pulsar.markets.research_snapshot import research_bar_limit
from pulsar.markets.tapes import TapeStore
from pulsar.research.history_gate import classify_history

EQUITY_VENUE = "ibkr_equity"
FUTURES_VENUE = "ibkr_futures"


def existing_equity_daily_symbols(data_dir: Path) -> list[str]:
    folder = Path(data_dir) / "tapes" / EQUITY_VENUE
    if not folder.is_dir():
        return []
    names: list[str] = []
    for path in sorted(folder.glob("*_1d.json")):
        stem = path.stem
        if stem.endswith("_1d"):
            names.append(stem[: -len("_1d")])
    return names


def mes_daily_present(data_dir: Path) -> bool:
    return (Path(data_dir) / "tapes" / FUTURES_VENUE / "MES_1d.json").is_file()


def run_offline_daily_backfill(
    data_dir: Path,
    *,
    host: str,
    port: int,
    client_id: int,
    futures_client_id: int | None = None,
) -> dict[str, Any]:
    """Pull longer daily history into existing local archives. Stop on first failure."""

    ping = ping_ibkr(host, port, client_id, timeout=6.0)
    if not ping.get("ok"):
        return {
            "ok": False,
            "reason": "tws_unavailable",
            "ping": ping,
            "rows": [],
            "failed": None,
        }
    rows: list[dict[str, Any]] = []
    equity_store = TapeStore(data_dir, EQUITY_VENUE)
    equity_limit = research_bar_limit("us_equity")
    for symbol in existing_equity_daily_symbols(data_dir):
        row, err = _pull_one(
            equity_store,
            symbol,
            sleeve_id="us_equity",
            asset="us_equity",
            host=host,
            port=port,
            client_id=client_id,
            limit=equity_limit,
        )
        if err:
            return {
                "ok": False,
                "reason": err["reason"],
                "failed": symbol,
                "error": err.get("error"),
                "tape": err.get("tape"),
                "ping": ping,
                "rows": rows,
            }
        rows.append(row)
    if mes_daily_present(data_dir):
        fut_id = int(futures_client_id) if futures_client_id is not None else int(client_id) + 1
        fut_store = TapeStore(data_dir, FUTURES_VENUE)
        mes_limit = research_bar_limit("us_future")
        row, err = _pull_one(
            fut_store,
            "MES",
            sleeve_id="us_future",
            asset="us_future",
            host=host,
            port=port,
            client_id=fut_id,
            limit=mes_limit,
        )
        if err:
            return {
                "ok": False,
                "reason": err["reason"],
                "failed": "MES",
                "error": err.get("error"),
                "tape": err.get("tape"),
                "ping": ping,
                "rows": rows,
            }
        rows.append(row)
    return {"ok": True, "reason": "ok", "ping": ping, "rows": rows, "failed": None}


def _pull_one(
    store: TapeStore,
    symbol: str,
    *,
    sleeve_id: str,
    asset: str,
    host: str,
    port: int,
    client_id: int,
    limit: int,
    qualify_specs: list[dict[str, Any]] | None = None,
    data_dir: Path | None = None,
    as_of: Any = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    root = Path(data_dir) if data_dir is not None else (store.root.parent.parent if store.root else None)
    specs = qualify_specs
    if specs is None and asset == "us_equity":
        from pulsar.research.universe.store import equity_quote_specs

        specs = equity_quote_specs(symbol, as_of=as_of, data_dir=root)
    try:
        bars = fetch_ibkr_bars(
            symbol,
            asset,
            host,
            port,
            client_id,
            timeframe="1d",
            limit=limit,
            timeout=ibkr_pull_timeout(limit),
            qualify_specs=specs,
            data_dir=root,
            as_of=as_of,
        )
    except Exception as exc:  # noqa: BLE001
        return None, {"reason": "backfill_failed", "error": str(exc)[:180]}
    if not bars:
        return None, {"reason": "backfill_failed", "error": "empty_history"}
    written = store.save(symbol, "1d", bars, "ibkr")
    loaded = store.load(symbol, "1d")
    use = list((loaded or {}).get("bars") or written or bars)
    if not use:
        return None, {"reason": "backfill_failed", "error": "archive_empty"}
    verdict = classify_history(
        sleeve_id,
        symbol,
        use,
        tape="ibkr",
        pull_limit=limit,
        as_of=as_of,
    )
    first = use[0].ts.date().isoformat() if use else None
    last = use[-1].ts.date().isoformat() if use else None
    return {
        "symbol": symbol,
        "sleeve_id": sleeve_id,
        "n": len(use),
        "first": first,
        "last": last,
        "calendar_days": verdict.calendar_days,
        "history_channel": verdict.channel,
        "history_reason": verdict.reason,
        "five_year_backtest": verdict.five_year_backtest,
        "mes_three_year": verdict.mes_three_year,
        "coverage_complete": verdict.coverage_complete,
    }, None
