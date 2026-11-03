"""Display FX only. Books stay in their native currency; UI may show CNY."""

from __future__ import annotations

from datetime import datetime, timezone

from pulsar.markets.remote import binance_get_json

FALLBACK_USD_CNY = 7.25
FX_URLS = (
    "https://api.frankfurter.app/latest?from=USD&to=CNY",
    "https://open.er-api.com/v6/latest/USD",
)


def fetch_usd_cny(timeout: float = 4.0) -> dict:
    last_error: Exception | None = None
    for url in FX_URLS:
        try:
            status, payload = binance_get_json(url, timeout=timeout)
            if status >= 400 or not isinstance(payload, dict):
                raise ValueError(f"fx http {status}")
            rate = _parse_usd_cny(payload)
            if rate <= 0:
                raise ValueError("fx rate missing")
            return {
                "usd_cny": round(rate, 4),
                "source": url.split("/")[2],
                "stale": False,
                "as_of": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            last_error = exc
    return {
        "usd_cny": FALLBACK_USD_CNY,
        "source": "fallback",
        "stale": True,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "error": str(last_error)[:160] if last_error else None,
    }


def _parse_usd_cny(payload: dict) -> float:
    rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else {}
    if "CNY" in rates:
        return float(rates["CNY"])
    if "CNH" in rates:
        return float(rates["CNH"])
    return 0.0
