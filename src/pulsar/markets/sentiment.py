"""Public sentiment feeds. Notes and workbench only — not a new promotable factor family.

Never invent a score when a source fails. Fear & Greed, Binance funding / long-short,
and public RSS titles are the v0 board.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree

from pulsar.markets.remote import binance_get_json, remote_get_text

UA = {"User-Agent": "Pulsar/0.1 (+https://github.com/pulsar)"}
FNG_URL = "https://api.alternative.me/fng/?limit=1"
FUNDING_URLS = (
    "https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT",
    "https://www.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT",
)
LS_URLS = (
    "https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=BTCUSDT&period=4h&limit=1",
)
RSS_FEEDS = (
    ("coindesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("yahoo_spy", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=SPY&region=US&lang=en-US"),
)


def fetch_sentiment(*, timeout: float = 4.0) -> dict[str, Any]:
    jobs = {
        "fear_greed": _fear_greed,
        "funding": _funding,
        "long_short": _long_short,
        "headlines": _headlines,
    }
    items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {key: pool.submit(fn, timeout) for key, fn in jobs.items()}
        for key, fut in futs.items():
            try:
                items.append(fut.result())
            except Exception as exc:  # noqa: BLE001
                items.append(_fail(key, str(exc)[:160]))
    ok_items = [row for row in items if row.get("ok")]
    return {
        "ok": bool(ok_items),
        "ready": bool(ok_items),
        "as_of": datetime.now(timezone.utc).isoformat(),
        "items": items,
        "note": compact_notes({"items": items}) if ok_items else "公共舆情源都没拉到，不编造。",
        "factor_family": None,
    }


def compact_notes(snapshot: dict[str, Any] | None) -> str:
    lines: list[str] = []
    for row in (snapshot or {}).get("items") or []:
        if not row.get("ok"):
            continue
        label = row.get("label") or row.get("id")
        value = row.get("value_txt") or row.get("value")
        extra = row.get("classification") or ""
        bit = f"{label} {value}".strip()
        if extra:
            bit += f" ({extra})"
        if row.get("headlines"):
            titles = " / ".join(str(item) for item in row["headlines"][:3])
            bit += f" · {titles}"
        lines.append(bit)
    if not lines:
        return ""
    return "舆情（只作笔记，不是可晋升因子族）：" + "；".join(lines)


def parse_fear_greed(payload: object) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else None
    row = data[0] if isinstance(data, list) and data else None
    if not isinstance(row, dict):
        raise ValueError("fear_greed payload")
    value = int(str(row.get("value")))
    klass = str(row.get("value_classification") or "")
    return _ok(
        "fear_greed",
        "加密恐惧贪婪",
        "alternative.me",
        value,
        f"{value}",
        classification=klass,
    )


def parse_funding(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("funding payload")
    raw = payload.get("lastFundingRate")
    if raw is None:
        raise ValueError("funding missing")
    rate = float(raw)
    return _ok("funding", "BTC 资金费率", "binance_fapi", rate, f"{rate:.4%}")


def parse_long_short(payload: object) -> dict[str, Any]:
    row = payload[0] if isinstance(payload, list) and payload else payload
    if not isinstance(row, dict):
        raise ValueError("long_short payload")
    raw = row.get("longShortRatio")
    if raw is None:
        raise ValueError("long_short missing")
    ratio = float(raw)
    return _ok("long_short", "BTC 账户多空比", "binance_fapi", ratio, f"{ratio:.3f}")


def parse_rss_titles(xml_text: str, limit: int = 3) -> list[str]:
    root = ElementTree.fromstring(xml_text)
    titles: list[str] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        if title and title not in titles:
            titles.append(title)
        if len(titles) >= limit:
            break
    if not titles:
        raise ValueError("rss empty")
    return titles


def _fear_greed(timeout: float) -> dict[str, Any]:
    status, payload = binance_get_json(FNG_URL, headers=UA, timeout=timeout)
    if status >= 400:
        raise ValueError(f"fear_greed http {status}")
    return parse_fear_greed(payload)


def _funding(timeout: float) -> dict[str, Any]:
    last: Exception | None = None
    for url in FUNDING_URLS:
        try:
            status, payload = binance_get_json(url, headers=UA, timeout=timeout)
            if status >= 400:
                raise ValueError(f"funding http {status}")
            return parse_funding(payload)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last or ValueError("funding unreachable")


def _long_short(timeout: float) -> dict[str, Any]:
    last: Exception | None = None
    for url in LS_URLS:
        try:
            status, payload = binance_get_json(url, headers=UA, timeout=timeout)
            if status >= 400:
                raise ValueError(f"long_short http {status}")
            return parse_long_short(payload)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last or ValueError("long_short unreachable")


def _headlines(timeout: float) -> dict[str, Any]:
    headlines: list[str] = []
    sources: list[str] = []
    last: Exception | None = None
    for name, url in RSS_FEEDS:
        try:
            status, text = remote_get_text(url, headers=UA, timeout=timeout)
            if status >= 400 or not text:
                raise ValueError(f"{name} http {status}")
            titles = parse_rss_titles(text, 2)
            headlines.extend(titles)
            sources.append(name)
        except Exception as exc:  # noqa: BLE001
            last = exc
    if not headlines:
        raise last or ValueError("headlines empty")
    return _ok(
        "headlines",
        "公开标题",
        "+".join(sources),
        len(headlines),
        str(len(headlines)),
        headlines=headlines[:4],
    )


def _ok(
    id_: str,
    label: str,
    source: str,
    value: float | int,
    value_txt: str,
    **extra: Any,
) -> dict[str, Any]:
    row = {
        "id": id_,
        "ok": True,
        "label": label,
        "source": source,
        "value": value,
        "value_txt": value_txt,
    }
    row.update(extra)
    return row


def _fail(id_: str, error: str) -> dict[str, Any]:
    return {"id": id_, "ok": False, "label": id_, "error": error[:160]}
