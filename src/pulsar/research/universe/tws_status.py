"""TWS qualify / backfill abandonment for unclear contracts.

This does not delete membership. Official windows and delisted_at stay.
Do not use the SHLD ARCA contract as 2018 Sears. Do not treat SBNY on
PINK as Nasdaq history. RSI here means Recursive Self-Improvement.
"""

from __future__ import annotations

from typing import Any

# Abandoned for live qualify / history pull only. Archive rows stay.
TWS_ABANDONED: dict[str, dict[str, str]] = {
    "us.ctra": {
        "symbol": "CTRA",
        "reason": "tws_qualify_abandoned",
        "tws_history": "tws_qualify_abandoned",
        "detail": "当前代码 CTRA 无法 qualify。COG→CTRA 的时点映射仍有效。不再反复 qualify，不编价格。",
    },
    "us.wbd": {
        "symbol": "WBD",
        "reason": "tws_qualify_abandoned",
        "tws_history": "tws_qualify_abandoned",
        "detail": "当前代码 WBD 无法 qualify。DISCA→WBD 的时点映射仍有效。不再反复 qualify，不编价格。",
    },
    "us.jcp": {
        "symbol": "JCP",
        "reason": "tws_qualify_abandoned",
        "tws_history": "tws_qualify_abandoned",
        "detail": "JCP 的 TWS 回补已废弃。成员档案仍保留，不编价格。",
    },
    "us.sbny": {
        "symbol": "SBNY",
        "reason": "tws_history_unavailable",
        "tws_history": "tws_history_unavailable",
        "detail": "SBNY 在 PINK 上的 qualify 不能当成纳斯达克历史已经补到。TWS 历史不可用。成员档案仍保留。",
    },
    "us.shld": {
        "symbol": "SHLD",
        "reason": "tws_wrong_contract",
        "tws_history": "tws_wrong_contract",
        "detail": "SHLD 在 ARCA 上的合同 con_id 653579427 不是 2018 年退市的 Sears。不得拿去 qualify 或回补。",
    },
}

# SHLD ARCA contract is not the 2018 Sears listing.
REFUSED_CON_IDS = frozenset({653579427})
SBNY_PINK_NOT_NASDAQ_HISTORY = True


def tws_abandonment(instrument_id: str | None) -> dict[str, str] | None:
    iid = str(instrument_id or "").strip()
    row = TWS_ABANDONED.get(iid)
    return dict(row) if row else None


def tws_qualify_blocked(instrument_id: str | None, symbol: str | None = None) -> dict[str, str] | None:
    hit = tws_abandonment(instrument_id)
    if hit:
        return hit
    name = str(symbol or "").strip().upper()
    if not name:
        return None
    for row in TWS_ABANDONED.values():
        if row["symbol"] == name:
            return dict(row)
    return None


def tws_contract_refused(
    symbol: str | None,
    exchange: str | None = None,
    con_id: int | None = None,
) -> str | None:
    """Return a reason if this TWS contract must not be used for history."""

    name = str(symbol or "").strip().upper()
    exch = str(exchange or "").strip().upper()
    try:
        cid = int(con_id) if con_id is not None else None
    except (TypeError, ValueError):
        cid = None
    if cid in REFUSED_CON_IDS:
        return "tws_wrong_contract"
    if name == "SHLD" and exch == "ARCA" and cid == 653579427:
        return "tws_wrong_contract"
    if name == "SBNY" and exch == "PINK":
        return "tws_history_unavailable"
    return None


def reject_qualified_contract(payload: dict[str, Any]) -> dict[str, Any]:
    """Turn a misleading qualify success into an explicit refusal."""

    reason = tws_contract_refused(
        payload.get("qualified_symbol") or payload.get("ibkr_symbol") or payload.get("symbol"),
        payload.get("primary_exchange") or payload.get("exchange"),
        payload.get("con_id"),
    )
    if not reason:
        return payload
    out = dict(payload)
    out["ok"] = False
    out["qualified"] = False
    out["reason"] = reason
    out["history_complete"] = False
    if reason == "tws_history_unavailable":
        out["detail"] = "PINK 上的 SBNY 不能当成纳斯达克历史已经补到。"
    elif reason == "tws_wrong_contract":
        out["detail"] = "这个 SHLD 合同不是 2018 年退市的 Sears，不能用来回补。"
    return out
