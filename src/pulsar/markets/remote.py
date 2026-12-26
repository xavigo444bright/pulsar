"""Optional remote tape and testnet account probe.

Clone-and-run stays on synthetic bars. Public Binance klines do not need keys.
IBKR needs a local paper TWS/Gateway. Research still fills the local paper book.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from typing import Any

from pulsar.markets.synthetic import positive_finite_float
from pulsar.ports.market import Bar

BINANCE_INTERVAL = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}

# api.binance.com is often 451 from Python TLS. data-api.binance.vision is the public market-data host.
BINANCE_KLINE_URLS = (
    "https://data-api.binance.vision/api/v3/klines",
    "https://api.binance.com/api/v3/klines",
)
BINANCE_KLINE_URL = BINANCE_KLINE_URLS[0]
BINANCE_TESTNET_REST = "https://testnet.binance.vision"


def ibkr_bar_vwap_turnover(item: Any, volume: float) -> tuple[float | None, float | None]:
    """从盈透历史 K 线对象安全提取原生均价（average）与成交额，无有效值留空不编价。"""
    vwap = positive_finite_float(getattr(item, "average", None))
    if vwap is None:
        return None, None
    vol = positive_finite_float(volume)
    if vol is None:
        return vwap, None
    turnover = positive_finite_float(vwap * vol)
    return vwap, turnover


def parse_binance_klines(rows: list) -> list[Bar]:
    bars: list[Bar] = []
    for row in rows:
        vol = float(row[5])
        turnover = positive_finite_float(row[7]) if len(row) > 7 else None
        vwap: float | None = None
        if turnover is not None and math.isfinite(vol) and vol > 0.0:
            vwap = positive_finite_float(turnover / vol)
        bars.append(
            Bar(
                ts=datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=vol,
                vwap=vwap,
                turnover=turnover,
            )
        )
    return bars


def remote_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 6.0) -> tuple[int, object]:
    """GET JSON. Prefer system curl: some hosts 451 Python httpx/urllib TLS."""
    if shutil.which("curl"):
        return _curl_get_json(url, headers, timeout)
    return _httpx_get_json(url, headers, timeout)


def binance_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 6.0) -> tuple[int, object]:
    """GET JSON. Prefer system curl: Binance WAF 451s Python httpx/urllib TLS from some regions."""
    return remote_get_json(url, headers, timeout)


def remote_get_text(url: str, headers: dict[str, str] | None = None, timeout: float = 6.0) -> tuple[int, str]:
    if shutil.which("curl"):
        return _curl_get_text(url, headers, timeout)
    import httpx

    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, headers=headers)
        return response.status_code, response.text or ""


def _curl_get_json(url: str, headers: dict[str, str] | None, timeout: float) -> tuple[int, object]:
    body = tempfile.NamedTemporaryFile(delete=False)
    body.close()
    cfg = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
    try:
        cfg.write(f'url = "{url}"\n')
        cfg.write("silent\nshow-error\ngloboff\n")
        cfg.write(f"max-time = {max(int(timeout), 1)}\n")
        for key, value in (headers or {}).items():
            escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
            cfg.write(f'header = "{key}: {escaped}"\n')
        cfg.close()
        proc = subprocess.run(
            ["curl", "-K", cfg.name, "-o", body.name, "-w", "%{http_code}"],
            capture_output=True,
            text=True,
            check=False,
        )
        code_txt = (proc.stdout or "").strip()
        code = int(code_txt) if code_txt.isdigit() else 0
        if proc.returncode != 0 and code == 0:
            raise ValueError(f"binance curl: {(proc.stderr or 'failed').strip()[:180]}")
        raw = Path(body.name).read_text(encoding="utf-8") or "null"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"msg": raw[:180]}
        return code, payload
    finally:
        Path(body.name).unlink(missing_ok=True)
        Path(cfg.name).unlink(missing_ok=True)


def _curl_get_text(url: str, headers: dict[str, str] | None, timeout: float) -> tuple[int, str]:
    body = tempfile.NamedTemporaryFile(delete=False)
    body.close()
    cfg = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
    try:
        cfg.write(f'url = "{url}"\n')
        cfg.write("silent\nshow-error\ngloboff\n")
        cfg.write(f"max-time = {max(int(timeout), 1)}\n")
        for key, value in (headers or {}).items():
            escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
            cfg.write(f'header = "{key}: {escaped}"\n')
        cfg.close()
        proc = subprocess.run(
            ["curl", "-K", cfg.name, "-o", body.name, "-w", "%{http_code}"],
            capture_output=True,
            text=True,
            check=False,
        )
        code_txt = (proc.stdout or "").strip()
        code = int(code_txt) if code_txt.isdigit() else 0
        if proc.returncode != 0 and code == 0:
            raise ValueError(f"remote curl: {(proc.stderr or 'failed').strip()[:180]}")
        raw = Path(body.name).read_text(encoding="utf-8", errors="replace")
        return code, raw
    finally:
        Path(body.name).unlink(missing_ok=True)
        Path(cfg.name).unlink(missing_ok=True)


def _httpx_get_json(url: str, headers: dict[str, str] | None, timeout: float) -> tuple[int, object]:
    import httpx

    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, headers=headers)
        try:
            payload = response.json()
        except Exception:
            payload = {"msg": response.text[:180]}
        return response.status_code, payload


def parse_bar_ts(value: date | datetime | str | None) -> datetime | None:
    """UTC timestamp from a date, datetime, or ISO string."""

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        ts = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        ts = datetime.fromisoformat(text)
    except ValueError:
        day = parse_bar_day(value)
        if day is None:
            return None
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def ping_binance(timeout: float = 6.0) -> dict:
    """Public market-data ping. No keys. Does not place orders."""

    last = "unreachable"
    for base in ("https://data-api.binance.vision/api/v3/ping", "https://api.binance.com/api/v3/ping"):
        try:
            status, _payload = binance_get_json(base, timeout=timeout)
            if status == 200:
                return {"ok": True, "host": base}
            last = f"http {status}"
        except Exception as exc:  # noqa: BLE001
            last = str(exc)[:180]
    return {"ok": False, "error": last}


def _binance_kline_page(
    symbol_id: str,
    interval: str,
    take: int,
    timeout: float,
    *,
    start_ms: int | None = None,
    end_ms: int | None = None,
) -> tuple[list[Bar] | None, Exception | None]:
    params: dict[str, str | int] = {"symbol": symbol_id, "interval": interval, "limit": take}
    if start_ms is not None:
        params["startTime"] = start_ms
    if end_ms is not None:
        params["endTime"] = end_ms
    query = urlencode(params)
    last_error: Exception | None = None
    for base in BINANCE_KLINE_URLS:
        try:
            status, payload = binance_get_json(f"{base}?{query}", timeout=timeout)
            if status >= 400:
                msg = payload.get("msg") if isinstance(payload, dict) else payload
                raise ValueError(f"binance klines {status}: {msg}")
            if not isinstance(payload, list):
                raise ValueError("binance klines: unexpected payload")
            page = parse_binance_klines(payload)
            if not page:
                raise ValueError("binance klines: empty")
            return page, None
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    return None, last_error


def fetch_binance_klines(
    symbol: str,
    timeframe: str = "1h",
    limit: int = 500,
    timeout: float = 10.0,
    since: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
) -> list[Bar]:
    interval = BINANCE_INTERVAL.get(timeframe, "1h")
    symbol_id = symbol.replace("/", "").upper()
    want = max(int(limit), 1)
    since_ts = parse_bar_ts(since)
    end_ts = parse_bar_ts(end)
    last_error: Exception | None = None
    if since_ts is not None:
        collected: list[Bar] = []
        start_ms = int(since_ts.timestamp() * 1000) + 1
        cap_ms = int(end_ts.timestamp() * 1000) if end_ts is not None else None
        for _ in range(8):
            take = min(1000, 1000 if cap_ms is not None else max(want - len(collected), 1))
            page, last_error = _binance_kline_page(
                symbol_id,
                interval,
                take,
                timeout,
                start_ms=start_ms,
                end_ms=cap_ms,
            )
            if not page:
                break
            extra = [
                bar
                for bar in page
                if bar.ts > since_ts and (end_ts is None or bar.ts <= end_ts)
            ]
            if collected:
                last_seen = collected[-1].ts
                extra = [bar for bar in extra if bar.ts > last_seen]
            if not extra:
                break
            collected.extend(extra)
            start_ms = int(extra[-1].ts.timestamp() * 1000) + 1
            if cap_ms is not None and start_ms > cap_ms:
                break
            if len(page) < take:
                break
        if not collected and last_error is not None:
            raise last_error
        return collected
    collected = []
    end_ms: int | None = int(end_ts.timestamp() * 1000) if end_ts is not None else None
    for _ in range(8):
        take = min(1000, want - len(collected) if collected else min(1000, want))
        if take <= 0:
            break
        page, last_error = _binance_kline_page(
            symbol_id,
            interval,
            take,
            timeout,
            end_ms=end_ms,
        )
        if not page:
            break
        if collected:
            first = collected[0].ts
            page = [bar for bar in page if bar.ts < first]
        if not page:
            break
        collected = page + collected
        if len(collected) >= want or len(page) < take:
            break
        end_ms = int(collected[0].ts.timestamp() * 1000) - 1
        if end_ms <= 0:
            break
    if not collected:
        raise last_error or ValueError("binance klines: unreachable")
    if end_ts is not None:
        collected = [bar for bar in collected if bar.ts <= end_ts]
    return collected[-want:]


def sign_binance_query(secret: str, params: dict[str, str | int]) -> str:
    query = urlencode(params)
    return hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()


def fetch_binance_testnet_account(api_key: str, api_secret: str, timeout: float = 6.0) -> dict:
    """Signed USER_DATA probe. Never logs the secret. Testnet only."""
    if not api_key or not api_secret:
        raise ValueError("binance testnet keys missing")
    params: dict[str, str | int] = {"timestamp": int(time.time() * 1000), "recvWindow": 5000}
    signature = sign_binance_query(api_secret, params)
    query = urlencode(params)
    url = f"{BINANCE_TESTNET_REST}/api/v3/account?{query}&signature={signature}"
    status, payload = binance_get_json(url, headers={"X-MBX-APIKEY": api_key}, timeout=timeout)
    if status >= 400:
        msg = payload.get("msg") if isinstance(payload, dict) else payload
        raise ValueError(f"binance testnet account: {msg}")
    if not isinstance(payload, dict):
        raise ValueError("binance testnet account: unexpected payload")
    usdt = 0.0
    for row in payload.get("balances") or []:
        if str(row.get("asset")) == "USDT":
            usdt = float(row.get("free") or 0.0)
            break
    return {"ok": True, "usdt_free": usdt, "can_trade": bool(payload.get("canTrade", True))}


def _ensure_asyncio_loop() -> None:
    import asyncio

    try:
        asyncio.get_running_loop()
        return
    except RuntimeError:
        pass
    try:
        loop = asyncio.get_event_loop_policy().get_event_loop()
        if not loop.is_closed():
            return
    except RuntimeError:
        pass
    asyncio.set_event_loop(asyncio.new_event_loop())


def _run_ibkr(fn, timeout: float):
    """ib-insync needs a thread-local asyncio loop. FastAPI AnyIO workers don't have one."""
    if threading.current_thread().name.startswith("pulsar-ibkr"):
        _ensure_asyncio_loop()
        return fn()

    box: dict[str, object] = {}

    def _go() -> None:
        try:
            _ensure_asyncio_loop()
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=_go, name="pulsar-ibkr_worker", daemon=True)
    thread.start()
    thread.join(timeout=timeout + 4)
    if thread.is_alive():
        raise TimeoutError("ibkr worker timed out")
    if "error" in box:
        raise box["error"]  # type: ignore[misc]
    return box.get("value")


_ibkr_client_seq = 30
_ibkr_client_lock = threading.Lock()
_ibkr_host_ok: str | None = None


def _alloc_ibkr_client_id(preferred: int) -> int:
    global _ibkr_client_seq
    with _ibkr_client_lock:
        _ibkr_client_seq = max(_ibkr_client_seq + 1, int(preferred) + 1)
        return _ibkr_client_seq


def _parse_ibkr_ts(raw: object, util: object) -> datetime:
    if isinstance(raw, datetime):
        ts = raw
    elif isinstance(raw, date):
        ts = datetime(raw.year, raw.month, raw.day)
    else:
        text = str(raw or "").strip()
        if len(text) == 8 and text.isdigit():
            ts = datetime.strptime(text, "%Y%m%d")
        else:
            try:
                ts = util.parseIBDatetime(text)  # type: ignore[attr-defined]
            except Exception:
                ts = datetime.strptime(text[:8], "%Y%m%d")
    if ts.tzinfo is None:
        try:
            from zoneinfo import ZoneInfo

            ts = ts.replace(tzinfo=ZoneInfo("America/New_York"))
        except Exception:  # noqa: BLE001
            ts = ts.replace(tzinfo=timezone.utc)
    return ts


def ibkr_hosts(preferred: str) -> list[str]:
    ordered: list[str] = []
    for host in (preferred, "localhost", "::1", "127.0.0.1"):
        name = str(host or "").strip()
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def connect_ibkr_readonly(host: str, port: int, client_id: int, timeout: float = 6.0):
    """Long-lived TWS quotes connection. Orders stay off. Caller must disconnect."""

    return _open_ibkr(host, port, client_id, timeout)


def _open_ibkr(host: str, port: int, client_id: int, timeout: float):
    from ib_insync import IB

    global _ibkr_host_ok
    last: Exception | None = None
    for candidate in ibkr_hosts(_ibkr_host_ok or host):
        ib = IB()
        try:
            ib.connect(
                candidate,
                port,
                clientId=_alloc_ibkr_client_id(client_id),
                timeout=timeout,
                readonly=True,
            )
            _ibkr_host_ok = candidate
            return ib, candidate
        except Exception as exc:  # noqa: BLE001
            last = exc
            try:
                ib.disconnect()
            except Exception:  # noqa: BLE001
                pass
    raise last or ConnectionError("ibkr unreachable")


def ibkr_history_roots(symbol: str, asset: str) -> tuple[str, ...]:
    """History comes from the requested root only. MES never splices ES."""

    _ = asset
    name = str(symbol or "").strip().upper()
    return (name,) if name else tuple()


_IBKR_PRIMARY_EXCHANGE = {
    "NYSE ARCA": "ARCA",
    "NYSEARCA": "ARCA",
    "ARCA": "ARCA",
    "NYSE": "NYSE",
    "NASDAQ": "NASDAQ",
    "NASDAQ GS": "NASDAQ",
    "NASDAQ GM": "NASDAQ",
    "NASDAQ CM": "NASDAQ",
    "AMEX": "AMEX",
    "NYSE AMERICAN": "AMEX",
    "NYSE MKT": "AMEX",
    "BATS": "BATS",
    "IEX": "IEX",
    "PINK": "PINK",
}


def ibkr_primary_exchange(name: str | None) -> str | None:
    """TWS primaryExchange codes. 'NYSE Arca' is ARCA, not 'NYSE ARCA'."""

    text = str(name or "").strip().upper()
    if not text:
        return None
    mapped = _IBKR_PRIMARY_EXCHANGE.get(text)
    if mapped:
        return mapped
    if " " in text:
        return None
    return text


def ibkr_equity_qualify_plan(
    symbol: str,
    qualify_specs: list[dict] | None = None,
    *,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
) -> list[tuple[str, str | None]]:
    """Ordered (ibkr_symbol, primary_exchange) attempts for one instrument.

    Tries the ticker valid at as_of first, then other codes of the same
    name. Does not splice a different root (MES never becomes ES).
    """

    specs = list(qualify_specs or [])
    if not specs:
        from pulsar.research.universe.store import equity_quote_specs

        specs = equity_quote_specs(symbol, as_of=as_of, data_dir=data_dir)
    plan: list[tuple[str, str | None]] = []
    seen: set[tuple[str, str | None]] = set()
    for spec in specs:
        ibkr = str(spec.get("ibkr_symbol") or spec.get("symbol") or "").strip()
        if not ibkr:
            continue
        exchange = ibkr_primary_exchange(str(spec.get("exchange") or "") or None)
        for item in ((ibkr, exchange), (ibkr, None)):
            if item in seen:
                continue
            seen.add(item)
            plan.append(item)
    if not plan:
        name = str(symbol or "").strip()
        if name:
            plan.append((name, None))
    return plan


def qualify_ibkr_equity(
    symbol: str,
    host: str,
    port: int,
    client_id: int,
    *,
    timeout: float = 15.0,
    qualify_specs: list[dict] | None = None,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
) -> dict:
    """Try TWS qualify only. Does not pull bars or invent prices."""

    from pulsar.research.universe.tws_status import reject_qualified_contract, tws_qualify_blocked

    blocked = tws_qualify_blocked(None, symbol)
    if not blocked and qualify_specs:
        for spec in qualify_specs:
            blocked = tws_qualify_blocked(spec.get("instrument_id"), spec.get("symbol") or symbol)
            if blocked:
                break
    if blocked:
        return {
            "ok": False,
            "symbol": str(symbol or "").strip().upper(),
            "reason": blocked["reason"],
            "detail": blocked["detail"],
            "tried": [],
            "history_complete": False,
        }

    def _go() -> dict:
        from ib_insync import Stock

        ib, used = _open_ibkr(host, port, client_id, timeout)
        tried: list[str] = []
        try:
            for ibkr_symbol, exchange in ibkr_equity_qualify_plan(
                symbol,
                qualify_specs,
                data_dir=data_dir,
                as_of=as_of,
            ):
                label = f"{ibkr_symbol}/{exchange}" if exchange else ibkr_symbol
                tried.append(label)
                kwargs = {}
                if exchange:
                    kwargs["primaryExchange"] = exchange
                found = ib.qualifyContracts(Stock(ibkr_symbol, "SMART", "USD", **kwargs))
                if found:
                    contract = found[0]
                    payload = {
                        "ok": True,
                        "symbol": str(symbol or "").strip().upper(),
                        "ibkr_symbol": ibkr_symbol,
                        "exchange": exchange,
                        "qualified_symbol": getattr(contract, "symbol", ibkr_symbol),
                        "primary_exchange": getattr(contract, "primaryExchange", None) or exchange,
                        "con_id": getattr(contract, "conId", None),
                        "tried": tried,
                        "host": used,
                    }
                    return reject_qualified_contract(payload)
            return {
                "ok": False,
                "symbol": str(symbol or "").strip().upper(),
                "reason": "cannot_qualify",
                "tried": tried,
                "host": used,
            }
        finally:
            ib.disconnect()

    try:
        return _run_ibkr(_go, timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "symbol": str(symbol or "").strip().upper(),
            "reason": "tws_unavailable",
            "error": str(exc)[:180],
            "tried": [],
        }


def ibkr_pull_timeout(limit: int) -> float:
    n = int(limit)
    if n < 200:
        return 5.0
    if n >= 500:
        return 60.0
    return 10.0


def ibkr_daily_duration(limit: int) -> str:
    n = int(limit)
    if n <= 20:
        return "15 D"
    if n <= 70:
        return "3 M"
    if n <= 140:
        return "6 M"
    if n <= 280:
        return "1 Y"
    if n <= 520:
        return "2 Y"
    if n <= 1400:
        return "5 Y"
    return "10 Y"


def ibkr_gap_duration(since: date, end: date) -> str:
    """How far back TWS should look when appending after a local last bar."""

    days = max(1, (end - since).days + 5)
    if days <= 14:
        return "2 W"
    if days <= 31:
        return "1 M"
    if days <= 93:
        return "3 M"
    if days <= 186:
        return "6 M"
    if days <= 370:
        return "1 Y"
    if days <= 740:
        return "2 Y"
    return "5 Y"


def parse_bar_day(value: date | datetime | str | None) -> date | None:
    """Calendar day from a date, datetime, or YYYY-MM-DD prefix."""

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return date.fromisoformat(text[:10])
    return None


_PUBLIC_WEB_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
_NASDAQ_HIST = "https://api.nasdaq.com/api/quote/{symbol}/historical"


def nasdaq_public_symbol(symbol: str) -> str:
    """NASDAQ quote ticker. BRK-B is BRK.B on that site."""

    return str(symbol or "").strip().upper().replace("-", ".")


def fetch_public_equity_daily(
    symbol: str,
    *,
    since: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
    timeout: float = 8.0,
    aliases: list[str] | None = None,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
) -> list[Bar]:
    """US equity daily OHLCV from public web pages.

    Google Finance has no historical CSV; its quote page hung from this
    machine. Yahoo Finance is 403 and unused. NASDAQ's public historical
    table is the working page. Tries the then-ticker and other codes of
    the same name (FI also tries FISV). Does not invent bars.
    """

    stop = parse_bar_day(end)
    start = parse_bar_day(since)
    if stop is None:
        stop = datetime.now(timezone.utc).date()
    if start is None:
        start = stop - timedelta(days=21)
    if start > stop:
        start, stop = stop, start
    names: list[str] = []
    for raw in (symbol, *(aliases or ())):
        name = nasdaq_public_symbol(raw)
        if name and name not in names:
            names.append(name)
    if not aliases:
        try:
            from pulsar.research.universe.store import equity_quote_specs

            for spec in equity_quote_specs(symbol, as_of=as_of or stop, data_dir=data_dir):
                name = nasdaq_public_symbol(str(spec.get("symbol") or ""))
                if name and name not in names:
                    names.append(name)
        except Exception:  # noqa: BLE001
            pass
    if not names:
        return []
    bars: list[Bar] = []
    last_status = 0
    last_name = names[0]
    for name in names:
        last_name = name
        headers = {
            "User-Agent": _PUBLIC_WEB_UA,
            "Accept": "application/json",
            "Referer": f"https://www.nasdaq.com/market-activity/stocks/{name.lower()}/historical",
        }
        for assetclass in ("stocks", "etf"):
            url = (
                f"{_NASDAQ_HIST.format(symbol=name)}"
                f"?assetclass={assetclass}&fromdate={start:%Y-%m-%d}&todate={stop:%Y-%m-%d}"
            )
            status, payload = remote_get_json(url, headers=headers, timeout=timeout)
            last_status = status
            if status in {429, 503}:
                time.sleep(1.5)
                status, payload = remote_get_json(url, headers=headers, timeout=timeout)
                last_status = status
            if status != 200:
                continue
            bars = _parse_nasdaq_daily_table(payload)
            if bars:
                break
        if bars:
            break
    if not bars:
        raise ValueError(f"public web: empty daily for {symbol} (tried {last_name}, http {last_status})")
    clipped: list[Bar] = []
    from pulsar.research.history_gate import bar_day

    for bar in bars:
        day = bar_day(bar)
        if day is None:
            continue
        if day < start or day > stop:
            continue
        clipped.append(bar)
    return clipped


def _parse_nasdaq_daily_table(payload: object) -> list[Bar]:
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    table = data.get("tradesTable")
    rows = table.get("rows") if isinstance(table, dict) else None
    if not isinstance(rows, list):
        return []
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo("America/New_York")
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    bars: list[Bar] = []
    seen: set[date] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        day = _parse_us_mdy(row.get("date"))
        if day is None or day in seen:
            continue
        open_px = _parse_money(row.get("open"))
        high_px = _parse_money(row.get("high"))
        low_px = _parse_money(row.get("low"))
        close_px = _parse_money(row.get("close"))
        if None in (open_px, high_px, low_px, close_px):
            continue
        seen.add(day)
        bars.append(
            Bar(
                ts=datetime(day.year, day.month, day.day, tzinfo=tz),
                open=float(open_px),
                high=float(high_px),
                low=float(low_px),
                close=float(close_px),
                volume=float(_parse_money(row.get("volume")) or 0.0),
            )
        )
    bars.sort(key=lambda item: item.ts)
    return bars


def _parse_us_mdy(value: object) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        return parse_bar_day(text)


def _parse_money(value: object) -> float | None:
    text = str(value or "").strip().replace("$", "").replace(",", "")
    if not text or text.upper() in {"N/A", "NA", "--", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def ibkr_end_datetime(end: date | datetime | str | None) -> str:
    """IBKR daily cutoff at the regular-session close. Empty means 'now'."""

    day = parse_bar_day(end)
    if day is None:
        return ""
    return f"{day:%Y%m%d} 16:00:00"


def ibkr_minute_end_datetime(end: date | datetime | str | None) -> str:
    """1 分钟历史的截止时刻。有具体时点用时点；只有日期用美东收盘。空串表示此刻。

    必须带 US/Eastern。无时区时 TWS 会按登录地时区解读，中国登录会把
    「16:00」当成北京时间，美股常规时段要约就会拉空。
    """

    if end is None or end == "":
        return ""
    if isinstance(end, datetime):
        moment = end if end.tzinfo is not None else end.replace(tzinfo=timezone.utc)
        try:
            from zoneinfo import ZoneInfo

            local = moment.astimezone(ZoneInfo("America/New_York"))
        except Exception:  # noqa: BLE001
            local = moment.astimezone(timezone.utc)
        return f"{local:%Y%m%d %H:%M:%S} US/Eastern"
    day = parse_bar_day(end)
    if day is None:
        return ""
    return f"{day:%Y%m%d} 16:00:00 US/Eastern"


def ibkr_looks_disconnected(exc: BaseException) -> bool:
    """True when TWS dropped, not when a single contract has no bars."""

    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    text = str(exc).lower()
    return any(
        word in text
        for word in ("not connected", "disconnected", "unreachable", "timed out", "timeout")
    )


def ping_ibkr(host: str, port: int, client_id: int, timeout: float = 6.0) -> dict:
    def _go() -> dict:
        ib, used = _open_ibkr(host, port, client_id, timeout)
        try:
            accounts = list(ib.managedAccounts() or [])
            return {"ok": True, "accounts": accounts, "host": used}
        finally:
            ib.disconnect()

    return _run_ibkr(_go, timeout)


def ibkr_history_bar_size(timeframe: str) -> str:
    """历史 K 线的粗细。日线和小时保持原样。只有明确要 1 分钟才用 1 min。"""

    text = str(timeframe or "")
    if text in {"1m", "1min"}:
        return "1 min"
    if text.endswith("h"):
        return "1 hour"
    return "1 day"


def ibkr_history_request(
    timeframe: str,
    limit: int,
    since: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
) -> dict[str, str | bool | int]:
    """盈透历史请求参数。日线、小时的时长和截止方式不改。"""

    size = ibkr_history_bar_size(timeframe)
    minute = size == "1 min"
    daily = size == "1 day"
    want = int(limit)
    since_day = parse_bar_day(since)
    end_day = parse_bar_day(end)
    if minute:
        duration = "1 D"
        end_text = ibkr_minute_end_datetime(end)
    elif daily and since_day is not None:
        duration = ibkr_gap_duration(since_day, end_day) if end_day is not None else "1 M"
        end_text = ibkr_end_datetime(end_day)
    elif daily:
        duration = ibkr_daily_duration(want)
        end_text = ibkr_end_datetime(end_day)
    elif want < 120:
        duration = "5 D"
        end_text = ""
    elif want < 400:
        duration = "2 M"
        end_text = ""
    elif want < 900:
        duration = "6 M"
        end_text = ""
    else:
        duration = "1 Y"
        end_text = ""
    return {
        "barSizeSetting": size,
        "durationStr": duration,
        "endDateTime": end_text,
        "useRTH": True if daily else False,
        "whatToShow": "TRADES",
        "formatDate": 1,
    }


def clip_ibkr_history_bars(
    bars: list[Bar],
    timeframe: str,
    since: date | datetime | str | None,
    end: date | datetime | str | None,
    limit: int,
) -> list[Bar]:
    """裁掉窗口外的 K 线。1 分钟按时间戳裁，日线和小时仍按交易日裁。"""

    if ibkr_history_bar_size(timeframe) == "1 min":
        since_ts = parse_bar_ts(since)
        end_ts = parse_bar_ts(end)
        kept: list[Bar] = []
        for bar in bars:
            ts = bar.ts if bar.ts.tzinfo is not None else bar.ts.replace(tzinfo=timezone.utc)
            ts = ts.astimezone(timezone.utc)
            if since_ts is not None and ts <= since_ts:
                continue
            if end_ts is not None and ts > end_ts:
                continue
            kept.append(bar)
        if since_ts is None and end_ts is None:
            return kept[-max(int(limit), 1) :]
        return kept
    since_day = parse_bar_day(since)
    end_day = parse_bar_day(end)
    if since_day is not None or end_day is not None:
        from pulsar.research.history_gate import bar_day

        clipped: list[Bar] = []
        for bar in bars:
            day = bar_day(bar)
            if day is None:
                continue
            if since_day is not None and day <= since_day:
                continue
            if end_day is not None and day > end_day:
                continue
            clipped.append(bar)
        return clipped
    return list(bars)[-max(int(limit), 1) :]


def _ibkr_history_on(
    ib: Any,
    symbol: str,
    asset: str,
    *,
    timeframe: str,
    limit: int,
    qualify_specs: list[dict] | None = None,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
    since: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
) -> list[Bar]:
    """已打开的 IB 连接上拉一段历史。调用方负责连接生命周期。"""

    _ensure_asyncio_loop()
    from ib_insync import ContFuture, Future, Stock, util

    from pulsar.research.universe.tws_status import reject_qualified_contract, tws_qualify_blocked

    if asset == "us_equity":
        blocked = tws_qualify_blocked(None, symbol)
        if not blocked:
            for spec in qualify_specs or []:
                blocked = tws_qualify_blocked(spec.get("instrument_id"), spec.get("symbol") or symbol)
                if blocked:
                    break
        if blocked:
            raise ValueError(f"ibkr: {blocked['reason']} {symbol}")

    roots = ibkr_history_roots(symbol, asset)
    root = roots[0] if roots else str(symbol)
    tried: list[str] = []
    qualified = None
    if asset == "us_equity":
        for ibkr_symbol, exchange in ibkr_equity_qualify_plan(
            symbol,
            qualify_specs,
            data_dir=data_dir,
            as_of=as_of,
        ):
            label = f"{ibkr_symbol}/{exchange}" if exchange else ibkr_symbol
            tried.append(label)
            kwargs = {}
            if exchange:
                kwargs["primaryExchange"] = exchange
            found = ib.qualifyContracts(Stock(ibkr_symbol, "SMART", "USD", **kwargs))
            if found:
                contract = found[0]
                checked = reject_qualified_contract(
                    {
                        "ok": True,
                        "symbol": str(symbol or "").strip().upper(),
                        "ibkr_symbol": ibkr_symbol,
                        "exchange": exchange,
                        "qualified_symbol": getattr(contract, "symbol", ibkr_symbol),
                        "primary_exchange": getattr(contract, "primaryExchange", None) or exchange,
                        "con_id": getattr(contract, "conId", None),
                    }
                )
                if not checked.get("ok"):
                    continue
                qualified = found
                break
    else:
        candidates = [ContFuture(root, "CME"), Future(root, "CME")]
        for contract in candidates:
            found = ib.qualifyContracts(contract)
            if found:
                qualified = found
                break
    if not qualified:
        detail = ", ".join(tried) if tried else root
        raise ValueError(f"ibkr: cannot qualify {root} (tried {detail})")
    request = ibkr_history_request(timeframe, limit, since, end)
    raw = ib.reqHistoricalData(
        qualified[0],
        endDateTime=str(request["endDateTime"]),
        durationStr=str(request["durationStr"]),
        barSizeSetting=str(request["barSizeSetting"]),
        whatToShow=str(request["whatToShow"]),
        useRTH=bool(request["useRTH"]),
        formatDate=int(request["formatDate"]),
    )
    bars: list[Bar] = []
    for item in raw:
        ts = _parse_ibkr_ts(item.date, util)
        vol = float(item.volume or 0)
        vwap, turnover = ibkr_bar_vwap_turnover(item, vol)
        bars.append(
            Bar(
                ts=ts,
                open=float(item.open),
                high=float(item.high),
                low=float(item.low),
                close=float(item.close),
                volume=vol,
                vwap=vwap,
                turnover=turnover,
            )
        )
    if not bars:
        raise ValueError(f"ibkr: empty history for {symbol}")
    clipped = clip_ibkr_history_bars(bars, timeframe, since, end, limit)
    if not clipped:
        raise ValueError(f"ibkr: empty history for {symbol}")
    return clipped


def fetch_ibkr_bars(
    symbol: str,
    asset: str,
    host: str,
    port: int,
    client_id: int,
    timeframe: str = "1h",
    limit: int = 500,
    timeout: float = 8.0,
    qualify_specs: list[dict] | None = None,
    data_dir: Path | None = None,
    as_of: date | datetime | str | None = None,
    since: date | datetime | str | None = None,
    end: date | datetime | str | None = None,
    ib: Any | None = None,
) -> list[Bar]:
    def _go() -> list[Bar]:
        own = ib is None
        conn = ib
        if own:
            conn, _used = _open_ibkr(host, port, client_id, timeout)
        assert conn is not None
        try:
            return _ibkr_history_on(
                conn,
                symbol,
                asset,
                timeframe=timeframe,
                limit=limit,
                qualify_specs=qualify_specs,
                data_dir=data_dir,
                as_of=as_of,
                since=since,
                end=end,
            )
        finally:
            if own:
                conn.disconnect()

    if ib is not None:
        return _go()
    return _run_ibkr(_go, timeout)


class IbkrHistoryClient:
    """同一补齐任务内复用一条 TWS 只读连接；按日要约之间短暂停。"""

    def __init__(
        self,
        host: str,
        port: int,
        client_id: int,
        *,
        timeout: float = 45.0,
        pause_s: float = 0.4,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.client_id = int(client_id)
        self.timeout = float(timeout)
        self.pause_s = float(pause_s)
        self._commands: queue.Queue[tuple[dict[str, Any], dict[str, Any], threading.Event] | None] | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._boot_error: BaseException | None = None
        self._calls = 0

    def __enter__(self) -> IbkrHistoryClient:
        self._commands = queue.Queue()
        self._ready.clear()
        self._boot_error = None
        self._calls = 0
        self._thread = threading.Thread(target=self._worker, name="pulsar-ibkr_worker", daemon=True)
        self._thread.start()
        if not self._ready.wait(self.timeout + 4):
            self.close()
            raise TimeoutError("ibkr worker timed out")
        if self._boot_error is not None:
            err = self._boot_error
            self.close()
            raise err
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        commands = self._commands
        thread = self._thread
        self._commands = None
        self._thread = None
        if commands is not None:
            try:
                commands.put(None)
            except Exception:  # noqa: BLE001
                pass
        if thread is not None and thread.is_alive():
            thread.join(self.timeout + 4)

    def fetch(
        self,
        symbol: str,
        asset: str,
        *,
        timeframe: str = "1m",
        limit: int = 500,
        qualify_specs: list[dict] | None = None,
        data_dir: Path | None = None,
        as_of: date | datetime | str | None = None,
        since: date | datetime | str | None = None,
        end: date | datetime | str | None = None,
    ) -> list[Bar]:
        commands = self._commands
        if commands is None:
            raise RuntimeError("ibkr history client is closed")
        if self._calls > 0 and self.pause_s > 0:
            time.sleep(self.pause_s)
        self._calls += 1
        box: dict[str, Any] = {}
        done = threading.Event()
        commands.put(
            (
                {
                    "symbol": symbol,
                    "asset": asset,
                    "timeframe": timeframe,
                    "limit": limit,
                    "qualify_specs": qualify_specs,
                    "data_dir": data_dir,
                    "as_of": as_of,
                    "since": since,
                    "end": end,
                },
                box,
                done,
            )
        )
        if not done.wait(self.timeout + 4):
            raise TimeoutError("ibkr worker timed out")
        if "error" in box:
            raise box["error"]
        return list(box.get("value") or [])

    def _worker(self) -> None:
        commands = self._commands
        if commands is None:
            self._ready.set()
            return
        ib = None
        try:
            _ensure_asyncio_loop()
            ib, _used = _open_ibkr(self.host, self.port, self.client_id, self.timeout)
            self._ready.set()
        except BaseException as exc:  # noqa: BLE001
            self._boot_error = exc
            self._ready.set()
            return
        assert ib is not None
        try:
            while True:
                item = commands.get()
                if item is None:
                    break
                req, box, done = item
                try:
                    box["value"] = _ibkr_history_on(ib, **req)
                except BaseException as exc:  # noqa: BLE001
                    box["error"] = exc
                done.set()
        finally:
            try:
                ib.disconnect()
            except Exception:  # noqa: BLE001
                pass
