"""行情关注只读联想：本机优先，联网补全。不回价量，不开主网，不订实时。"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlencode

from pulsar.datawarehouse import tape_coverage
from pulsar.markets.remote import remote_get_json
from pulsar.sleeves import (
    CRYPTO_QUOTES,
    SLEEVE_BY_ID,
    SLEEVES,
    approved_future_roots,
    quote_timeframe,
    symbol_fits_sleeve,
)

# 联想载荷禁止出现的价量字段名（契约钉死）。
_FORBIDDEN_ITEM_KEYS = frozenset(
    {
        "last",
        "prev",
        "change_pct",
        "price",
        "bid",
        "ask",
        "volume",
        "sparkline",
        "spark",
        "rsi14",
    }
)

_BINANCE_EXCHANGE_URLS = (
    "https://data-api.binance.vision/api/v3/exchangeInfo",
    "https://api.binance.com/api/v3/exchangeInfo",
)
_YAHOO_SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"

_binance_cache: tuple[float, tuple[str, ...]] | None = None
_BINANCE_TTL_SEC = 3600.0


def _clean_query(raw: str) -> str:
    return "".join(ch for ch in str(raw or "").upper() if ch.isalnum())


def _item(
    symbol: str,
    sleeve_id: str,
    source: str,
    *,
    name: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "symbol": str(symbol).strip().upper(),
        "sleeve_id": sleeve_id,
        "source": source,
    }
    short = str(name or "").strip()
    if short:
        row["name"] = short[:64]
    return row


def _dedupe_keep_priority(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    rank = {"watched": 0, "local": 1, "remote": 2}
    best: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in rows:
        sym = str(row.get("symbol") or "").strip().upper()
        sid = str(row.get("sleeve_id") or "")
        if not sym or sid not in SLEEVE_BY_ID:
            continue
        if not symbol_fits_sleeve(sid, sym):
            continue
        key = f"{sid}:{sym}"
        src = str(row.get("source") or "")
        prev = best.get(key)
        if prev is None:
            best[key] = row
            order.append(key)
            continue
        if rank.get(src, 9) < rank.get(str(prev.get("source") or ""), 9):
            merged = dict(row)
            if not merged.get("name") and prev.get("name"):
                merged["name"] = prev["name"]
            best[key] = merged
    return [best[key] for key in order]


def _strip_forbidden(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in _FORBIDDEN_ITEM_KEYS}


def _watched_items(
    watched: Iterable[tuple[str, str]],
    query: str,
    *,
    limit: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sleeve_id, symbol in watched:
        sym = str(symbol or "").strip().upper()
        sid = str(sleeve_id or "")
        if not sym or sid not in SLEEVE_BY_ID:
            continue
        if query and query not in sym:
            continue
        if not symbol_fits_sleeve(sid, sym):
            continue
        out.append(_item(sym, sid, "watched"))
        if len(out) >= limit:
            break
    return out


def _membership_local(data_dir: Path | None, query: str, *, limit: int) -> list[dict[str, Any]]:
    if not query or limit <= 0:
        return []
    out: list[dict[str, Any]] = []
    # 美股历史成员表：只按前缀/包含筛，不把整表摊开。
    try:
        from pulsar.research.universe.membership import load_membership_instruments

        for row in load_membership_instruments(data_dir):
            tickers = row.get("tickers") or []
            for ticker in tickers:
                sym = str((ticker or {}).get("symbol") or "").strip().upper()
                if not sym or query not in sym:
                    continue
                if not symbol_fits_sleeve("us_equity", sym):
                    continue
                out.append(_item(sym, "us_equity", "local"))
                if len(out) >= limit:
                    return out
    except Exception:  # noqa: BLE001 — 本机表缺失时跳过，不编列表
        pass
    # 币 / 期货薄表（有则用）。
    for sleeve in SLEEVES:
        if sleeve.id == "us_equity":
            continue
        try:
            from pulsar.datawarehouse import membership_as_of

            packed = membership_as_of(sleeve.id, data_dir=data_dir, live_pull=False)
        except Exception:  # noqa: BLE001
            continue
        for sym in packed.get("symbols") or []:
            name = str(sym or "").strip().upper()
            if not name or query not in name:
                continue
            if not symbol_fits_sleeve(sleeve.id, name):
                continue
            out.append(_item(name, sleeve.id, "local"))
            if len(out) >= limit:
                return out
    return out


def _tape_local(data_dir: Path | None, query: str, *, limit: int) -> list[dict[str, Any]]:
    if not query or limit <= 0:
        return []
    out: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        try:
            packed = tape_coverage(sleeve.id, data_dir=data_dir, live_pull=False)
        except Exception:  # noqa: BLE001
            continue
        for sym in packed.get("names") or []:
            name = str(sym or "").strip().upper()
            if not name or query not in name:
                continue
            if not symbol_fits_sleeve(sleeve.id, name):
                continue
            out.append(_item(name, sleeve.id, "local"))
            if len(out) >= limit:
                return out
    # 研究档目录扫一遍（与 picking 同一入口），补上 coverage 未列到的。
    try:
        from pulsar.research.picking import list_local_research_symbols

        for sleeve in SLEEVES:
            tf = quote_timeframe(sleeve.id)
            for sym in list_local_research_symbols(data_dir, sleeve.market_id, tf):
                name = str(sym or "").strip().upper()
                if not name or query not in name:
                    continue
                if not symbol_fits_sleeve(sleeve.id, name):
                    continue
                out.append(_item(name, sleeve.id, "local"))
                if len(out) >= limit:
                    return out
    except Exception:  # noqa: BLE001
        pass
    return out


def _load_binance_usdt_symbols(*, timeout: float = 6.0) -> tuple[tuple[str, ...], str | None]:
    global _binance_cache
    now = time.monotonic()
    if _binance_cache is not None and now - _binance_cache[0] < _BINANCE_TTL_SEC:
        return _binance_cache[1], None
    last_err: str | None = None
    for url in _BINANCE_EXCHANGE_URLS:
        try:
            status, payload = remote_get_json(url, timeout=timeout)
            if status >= 400 or not isinstance(payload, dict):
                last_err = f"币安交易对 {status or '未通'}"
                continue
            symbols: list[str] = []
            for row in payload.get("symbols") or []:
                if not isinstance(row, dict):
                    continue
                if str(row.get("status") or "") != "TRADING":
                    continue
                sym = str(row.get("symbol") or "").strip().upper()
                if not sym or not any(sym.endswith(q) for q in CRYPTO_QUOTES):
                    continue
                symbols.append(sym)
            packed = tuple(dict.fromkeys(symbols))
            _binance_cache = (now, packed)
            return packed, None
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)[:120] or "币安交易对未通"
    return (), last_err or "币安交易对未通"


def _remote_crypto(query: str, *, limit: int, timeout: float = 6.0) -> tuple[list[dict[str, Any]], str | None]:
    symbols, err = _load_binance_usdt_symbols(timeout=timeout)
    if err and not symbols:
        return [], err
    out: list[dict[str, Any]] = []
    for sym in symbols:
        if query not in sym:
            continue
        if not symbol_fits_sleeve("crypto_spot", sym):
            continue
        out.append(_item(sym, "crypto_spot", "remote"))
        if len(out) >= limit:
            break
    return out, None


def _remote_equity(query: str, *, limit: int, timeout: float = 6.0) -> tuple[list[dict[str, Any]], str | None]:
    """公开美股代码检索（Yahoo Finance search）。不依赖 TWS。"""

    params = urlencode(
        {
            "q": query,
            "quotesCount": max(limit * 2, 8),
            "newsCount": 0,
            "listsCount": 0,
        }
    )
    url = f"{_YAHOO_SEARCH_URL}?{params}"
    headers = {
        "User-Agent": "PulsarTapeSuggest/1.0 (+local research; no trading)",
        "Accept": "application/json",
    }
    try:
        status, payload = remote_get_json(url, headers=headers, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return [], f"美股公开检索未通：{str(exc)[:80]}"
    if status >= 400 or not isinstance(payload, dict):
        return [], f"美股公开检索未通：HTTP {status or '—'}"
    out: list[dict[str, Any]] = []
    for row in payload.get("quotes") or []:
        if not isinstance(row, dict):
            continue
        qtype = str(row.get("quoteType") or row.get("typeDisp") or "").upper()
        if qtype and qtype not in {"EQUITY", "ETF", "MUTUALFUND", "INDEX"}:
            # 只要股票/ETF 类；跳过期货/加密等以免混仓
            if qtype in {"FUTURE", "CRYPTOCURRENCY", "OPTION", "CURRENCY"}:
                continue
        sym = str(row.get("symbol") or "").strip().upper()
        # Yahoo 偶发带交易所后缀；只收纯字母 1–5 码
        if not sym.isalpha() or not (1 <= len(sym) <= 5):
            continue
        if query not in sym and not sym.startswith(query):
            # 也允许短名命中，但仍须能归美股线
            short = str(row.get("shortname") or row.get("longname") or "")
            if query.lower() not in short.lower():
                continue
        if not symbol_fits_sleeve("us_equity", sym):
            continue
        name = str(row.get("shortname") or row.get("longname") or "").strip() or None
        out.append(_item(sym, "us_equity", "remote", name=name))
        if len(out) >= limit:
            break
    return out, None


def _remote_future(query: str, *, limit: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for root in sorted(approved_future_roots()):
        if query not in root:
            continue
        if not symbol_fits_sleeve("us_future", root):
            continue
        out.append(_item(root, "us_future", "remote"))
        if len(out) >= limit:
            break
    return out


def gather_remote(
    query: str,
    *,
    limit: int = 8,
    timeout: float = 6.0,
    crypto_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
    equity_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    if not query or limit <= 0:
        return [], True, None
    notes: list[str] = []
    remote_rows: list[dict[str, Any]] = []
    crypto_search = crypto_fn or _remote_crypto
    equity_search = equity_fn or _remote_equity
    crypto_rows, crypto_err = crypto_search(query, limit=limit, timeout=timeout)
    if crypto_err:
        notes.append(crypto_err)
    remote_rows.extend(crypto_rows)
    equity_rows, equity_err = equity_search(query, limit=limit, timeout=timeout)
    if equity_err:
        notes.append(equity_err)
    remote_rows.extend(equity_rows)
    remote_rows.extend(_remote_future(query, limit=limit))
    # 仅在有把握时按资产线前置（完整现货后缀 / 已准许期货根）；短字母前缀不猜，避免 ETH→美股。
    preferred_sleeve: str | None = None
    if any(query.endswith(q) for q in CRYPTO_QUOTES):
        preferred_sleeve = "crypto_spot"
    elif query in approved_future_roots():
        preferred_sleeve = "us_future"
    if preferred_sleeve:
        preferred = [r for r in remote_rows if r.get("sleeve_id") == preferred_sleeve]
        other = [r for r in remote_rows if r.get("sleeve_id") != preferred_sleeve]
        remote_rows = preferred + other
    cleaned = [_strip_forbidden(r) for r in _dedupe_keep_priority(remote_rows)][:limit]
    if notes and not cleaned:
        return [], False, "；".join(notes)[:180]
    if notes:
        return cleaned, True, "；".join(notes)[:180]
    return cleaned, True, None


def suggest(
    query: str,
    *,
    watched: Iterable[tuple[str, str]] = (),
    data_dir: Path | None = None,
    local_limit: int = 8,
    remote_limit: int = 8,
    include_remote: bool = True,
    remote_timeout: float = 6.0,
    crypto_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
    equity_fn: Callable[..., tuple[list[dict[str, Any]], str | None]] | None = None,
) -> dict[str, Any]:
    """拼装联想结果。空查询只回极短已关注，不拉联网。"""

    q = _clean_query(query)
    watched_list = list(watched)
    if not q:
        items = [_strip_forbidden(r) for r in _watched_items(watched_list, "", limit=3)]
        return {
            "q": "",
            "items": items,
            "remote_ok": True,
            "remote_note": None,
            "live_enabled": False,
        }

    local_cap = max(int(local_limit), 0)
    watched_rows = _watched_items(watched_list, q, limit=local_cap)
    remain = max(local_cap - len(watched_rows), 0)
    local_rows = _membership_local(data_dir, q, limit=remain)
    remain = max(local_cap - len(watched_rows) - len(local_rows), 0)
    local_rows.extend(_tape_local(data_dir, q, limit=remain))
    local_merged = _dedupe_keep_priority([*watched_rows, *local_rows])[:local_cap]

    remote_ok = True
    remote_note: str | None = None
    remote_rows: list[dict[str, Any]] = []
    if include_remote:
        remote_rows, remote_ok, remote_note = gather_remote(
            q,
            limit=max(int(remote_limit), 0),
            timeout=remote_timeout,
            crypto_fn=crypto_fn,
            equity_fn=equity_fn,
        )

    # 同码：已关注/本机压过联网
    items = [
        _strip_forbidden(r)
        for r in _dedupe_keep_priority([*local_merged, *remote_rows])
    ]
    # 保持本机段在前：先 local_merged 顺序，再补 remote 里未出现的
    seen = {f"{r['sleeve_id']}:{r['symbol']}" for r in local_merged}
    ordered = [_strip_forbidden(r) for r in local_merged]
    for row in items:
        key = f"{row['sleeve_id']}:{row['symbol']}"
        if key in seen:
            continue
        ordered.append(_strip_forbidden(row))
        seen.add(key)

    return {
        "q": q,
        "items": ordered,
        "remote_ok": remote_ok,
        "remote_note": remote_note,
        "live_enabled": False,
    }
