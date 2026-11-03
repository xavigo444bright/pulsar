"""Optional remote tape and testnet account probe.

Clone-and-run stays on synthetic bars. Public Binance klines do not need keys.
IBKR needs a local paper TWS/Gateway. Research still fills the local paper book.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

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


def parse_binance_klines(rows: list) -> list[Bar]:
    bars: list[Bar] = []
    for row in rows:
        bars.append(
            Bar(
                ts=datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
        )
    return bars


def binance_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 6.0) -> tuple[int, object]:
    """GET JSON. Prefer system curl: Binance WAF 451s Python httpx/urllib TLS from some regions."""
    if shutil.which("curl"):
        return _curl_get_json(url, headers, timeout)
    return _httpx_get_json(url, headers, timeout)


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


def fetch_binance_klines(symbol: str, timeframe: str = "1h", limit: int = 500, timeout: float = 10.0) -> list[Bar]:
    interval = BINANCE_INTERVAL.get(timeframe, "1h")
    symbol_id = symbol.replace("/", "").upper()
    want = max(int(limit), 1)
    collected: list[Bar] = []
    end_ms: int | None = None
    last_error: Exception | None = None
    for _ in range(8):
        take = min(1000, want - len(collected) if collected else min(1000, want))
        if take <= 0:
            break
        params: dict[str, str | int] = {"symbol": symbol_id, "interval": interval, "limit": take}
        if end_ms is not None:
            params["endTime"] = end_ms
        query = urlencode(params)
        page: list[Bar] | None = None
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
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                page = None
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

    def _go():
        _ensure_asyncio_loop()
        return fn()

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="pulsar-ibkr") as pool:
        return pool.submit(_go).result(timeout=timeout + 4)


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


def ping_ibkr(host: str, port: int, client_id: int, timeout: float = 6.0) -> dict:
    def _go() -> dict:
        ib, used = _open_ibkr(host, port, client_id, timeout)
        try:
            accounts = list(ib.managedAccounts() or [])
            return {"ok": True, "accounts": accounts, "host": used}
        finally:
            ib.disconnect()

    return _run_ibkr(_go, timeout)


def fetch_ibkr_bars(
    symbol: str,
    asset: str,
    host: str,
    port: int,
    client_id: int,
    timeframe: str = "1h",
    limit: int = 500,
    timeout: float = 8.0,
) -> list[Bar]:
    def _go() -> list[Bar]:
        from ib_insync import ContFuture, Future, Stock, util

        ib, _used = _open_ibkr(host, port, client_id, timeout)
        try:
            if asset == "us_equity":
                candidates = [Stock(symbol, "SMART", "USD")]
            else:
                candidates = [ContFuture(symbol, "CME"), Future(symbol, "CME")]
            qualified = None
            for contract in candidates:
                found = ib.qualifyContracts(contract)
                if found:
                    qualified = found
                    break
            if not qualified:
                raise ValueError(f"ibkr: cannot qualify {symbol}")
            daily = not str(timeframe or "").endswith("h")
            size = "1 day" if daily else "1 hour"
            if daily:
                if limit <= 20:
                    duration = "15 D"
                elif limit <= 70:
                    duration = "3 M"
                elif limit <= 140:
                    duration = "6 M"
                elif limit <= 280:
                    duration = "1 Y"
                elif limit <= 520:
                    duration = "2 Y"
                else:
                    duration = "5 Y"
            elif limit < 120:
                duration = "5 D"
            elif limit < 400:
                duration = "2 M"
            elif limit < 900:
                duration = "6 M"
            else:
                duration = "1 Y"
            raw = ib.reqHistoricalData(
                qualified[0],
                endDateTime="",
                durationStr=duration,
                barSizeSetting=size,
                whatToShow="TRADES",
                useRTH=True if daily else False,
                formatDate=1,
            )
            bars: list[Bar] = []
            for item in raw:
                ts = _parse_ibkr_ts(item.date, util)
                bars.append(
                    Bar(
                        ts=ts,
                        open=float(item.open),
                        high=float(item.high),
                        low=float(item.low),
                        close=float(item.close),
                        volume=float(item.volume or 0),
                    )
                )
            if not bars:
                raise ValueError(f"ibkr: empty history for {symbol}")
            return bars[-limit:]
        finally:
            ib.disconnect()

    return _run_ibkr(_go, timeout)
