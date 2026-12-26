"""Explicit long-lived quote stream into the realtime short cache.

Pulse/Runtime start and stop this. Estimate, proposal, promotion,
incremental load, and the second sandbox must not open it and must not
write the short cache. First sandbox is quotes only: no venue orders.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote as urlquote

from pulsar.config import Settings
from pulsar.markets.realtime_cache import RealtimeCache
from pulsar.markets.remote import ibkr_bar_vwap_turnover
from pulsar.markets.synthetic import positive_finite_float
from pulsar.ports.market import Bar
from pulsar.research.second_sandbox import bar_ts
from pulsar.sleeves import SLEEVES, stream_timeframe, watchlist_for

BINANCE_STREAM_URLS = (
    "wss://data-stream.binance.vision/stream?streams={streams}",
    "wss://stream.binance.com:9443/stream?streams={streams}",
)
CHANNEL_LABELS_ZH = {
    "binance_public": "币安公开流",
    "ibkr": "盈透 TWS",
}
_CHANNEL_SHORT_ZH = {
    "binance_public": "币安",
    "ibkr": "盈透 TWS",
}
SKIP_FUTURE_ROOTS = frozenset({"MNQ", "MNQ1", "NQ", "ES", "MES1"})
IBKR_READY_TIMEOUT = 120.0
FIRST_SUBSCRIBE_BARS = 48
OnBar = Callable[[str, str, Bar], None]
Connector = Callable[[list["StreamTarget"], dict[str, datetime], OnBar], "StreamSession"]


@dataclass(frozen=True)
class StreamTarget:
    sleeve_id: str
    market_id: str
    channel: str
    symbol: str
    timeframe: str
    tape: str

    def as_dict(self) -> dict[str, str]:
        return {
            "sleeve_id": self.sleeve_id,
            "market_id": self.market_id,
            "channel": self.channel,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "tape": self.tape,
        }


@dataclass
class StreamSession:
    ok: bool
    reason: str | None = None
    channel: str = ""
    subscribed: list[str] = field(default_factory=list)
    missed: list[dict[str, str]] = field(default_factory=list)
    _stop: Callable[[], None] | None = field(default=None, repr=False)

    def stop(self) -> None:
        if self._stop is not None:
            self._stop()


def subscription_targets(
    names_by_sleeve: dict[str, tuple[str, ...] | list[str]] | None = None,
) -> list[StreamTarget]:
    """Current sleeve watchlists only. Not SCREEN, not the mining universe."""

    out: list[StreamTarget] = []
    wanted = names_by_sleeve or {sleeve.id: watchlist_for(sleeve.id) for sleeve in SLEEVES}
    for sleeve in SLEEVES:
        tf = stream_timeframe(sleeve.id)
        channel = "binance_public" if sleeve.id == "crypto_spot" else "ibkr"
        tape = "binance_public" if channel == "binance_public" else "ibkr"
        for symbol in wanted.get(sleeve.id) or ():
            name = str(symbol or "").strip().upper()
            if not name:
                continue
            if sleeve.id == "us_future" and name != "MES":
                continue
            if name in SKIP_FUTURE_ROOTS:
                continue
            out.append(
                StreamTarget(
                    sleeve_id=sleeve.id,
                    market_id=sleeve.market_id,
                    channel=channel,
                    symbol=name,
                    timeframe=tf,
                    tape=tape,
                )
            )
    return out


class QuoteStream:
    def __init__(
        self,
        data_dir: Path | None,
        settings: Settings,
        watchlists_fn: Callable[[], dict[str, tuple[str, ...] | list[str]]],
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir else None
        self.settings = settings
        self._watchlists_fn = watchlists_fn
        self.cache = RealtimeCache(self.data_dir)
        self._lock = threading.Lock()
        self._running = False
        self._stopped = False
        self._sessions: list[StreamSession] = []
        self._targets: list[StreamTarget] = []
        self._subscribed: list[dict[str, Any]] = []
        self._not_subscribed: list[dict[str, Any]] = []

    def start(self, connectors: dict[str, Connector] | None = None) -> dict[str, Any]:
        with self._lock:
            if self._running:
                return self._status_locked()
            targets = subscription_targets(self._watchlists_fn())
            self._targets = list(targets)
            self._subscribed = []
            self._not_subscribed = []
            self._sessions = []
            self._running = True
            self._stopped = False
        grouped: dict[str, list[StreamTarget]] = {}
        for target in targets:
            grouped.setdefault(target.channel, []).append(target)
        connectors = connectors or default_connectors(self.settings)
        subscribed: list[dict[str, Any]] = []
        missed: list[dict[str, Any]] = []
        sessions: list[StreamSession] = []
        for channel, rows in grouped.items():
            since = {
                item.symbol: ts
                for item in rows
                if (ts := self.cache.last_ts(item.market_id, item.symbol, item.timeframe))
                is not None
            }
            connector = connectors.get(channel)
            if connector is None:
                missed.extend({**item.as_dict(), "reason": _unavailable_reason(channel)} for item in rows)
                continue
            try:
                session = connector(rows, since, self._on_bar)
            except Exception as exc:  # noqa: BLE001
                session = StreamSession(
                    ok=False,
                    reason=_unavailable_reason(channel),
                    channel=channel,
                )
                session.reason = session.reason or str(exc)[:180]
            session.channel = channel
            accepted = {str(name).upper() for name in (session.subscribed or [])}
            miss_reason = {
                str(row.get("symbol") or "").upper(): str(row.get("reason") or "")
                for row in (session.missed or [])
                if isinstance(row, dict)
            }
            if session.ok and accepted:
                sessions.append(session)
                for item in rows:
                    if item.symbol in accepted:
                        subscribed.append({**item.as_dict(), "since": _iso(since.get(item.symbol))})
                    else:
                        missed.append(
                            {
                                **item.as_dict(),
                                "reason": miss_reason.get(item.symbol)
                                or session.reason
                                or _unavailable_reason(channel),
                            }
                        )
            else:
                why = session.reason or _unavailable_reason(channel)
                for item in rows:
                    missed.append(
                        {
                            **item.as_dict(),
                            "reason": miss_reason.get(item.symbol) or why,
                        }
                    )
        with self._lock:
            if not self._running:
                for session in sessions:
                    session.stop()
                self._subscribed = []
                self._not_subscribed = missed
                self._stopped = True
                return self._status_locked()
            self._sessions = sessions
            self._subscribed = subscribed
            self._not_subscribed = missed
            self._running = bool(sessions)
            self._stopped = False
            return self._status_locked()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            sessions = list(self._sessions)
            self._sessions = []
            self._running = False
            self._stopped = True
            self._subscribed = []
            self._not_subscribed = []
        for session in sessions:
            try:
                session.stop()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            return self._status_locked()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()

    def _on_bar(self, venue: str, symbol: str, bar: Bar) -> None:
        target = next((item for item in self._targets if item.market_id == venue and item.symbol == symbol), None)
        if target is None:
            return
        last = self.cache.last_ts(target.market_id, target.symbol, target.timeframe)
        if last is not None and bar_ts(bar) <= last:
            return
        self.cache.append(target.market_id, target.symbol, target.timeframe, [bar], target.tape)

    def _status_locked(self) -> dict[str, Any]:
        cache_root = str(self.data_dir / "realtime") if self.data_dir is not None else None
        cache_last = short_cache_last(self.data_dir, self._targets, self.cache)
        subscribed = []
        for row in self._subscribed:
            item = dict(row)
            item["last_ts"] = cache_last.get(str(item.get("symbol") or ""))
            subscribed.append(item)
        not_subscribed = list(self._not_subscribed)
        targets = [item.as_dict() for item in self._targets]
        summary = summarize_stream_state(
            self._targets,
            subscribed,
            not_subscribed,
            running=self._running,
        )
        return {
            "ok": True,
            "running": self._running,
            "stopped": bool(self._stopped and not self._running),
            "venue_touched": False,
            "orders": False,
            "targets": targets,
            "subscribed": subscribed,
            "not_subscribed": not_subscribed,
            "cache_root": cache_root,
            "cache_last": cache_last,
            "wrote_research": False,
            **summary,
        }


def _join_zh_suffix(prefix: str, suffix: str) -> str:
    if not prefix:
        return suffix
    if prefix[-1].isascii() and prefix[-1].isalnum():
        return f"{prefix} {suffix}"
    return f"{prefix}{suffix}"


def summarize_stream_state(
    targets: list[StreamTarget] | list[dict[str, Any]],
    subscribed: list[dict[str, Any]],
    not_subscribed: list[dict[str, Any]],
    *,
    running: bool,
) -> dict[str, Any]:
    """按通道汇总实时行情订阅的三态（stopped / partial / all）与诚实中文短句。"""

    def _channel_of(row: Any) -> str:
        if hasattr(row, "channel"):
            return str(getattr(row, "channel") or "").strip()
        if isinstance(row, dict):
            return str(row.get("channel") or "").strip()
        return ""

    ordered: list[str] = []
    for preferred in ("binance_public", "ibkr"):
        if any(_channel_of(item) == preferred for item in (*targets, *subscribed, *not_subscribed)):
            ordered.append(preferred)
    for item in (*targets, *subscribed, *not_subscribed):
        ch = _channel_of(item)
        if ch and ch not in ordered:
            ordered.append(ch)

    channels: dict[str, dict[str, Any]] = {}
    for ch in ordered:
        tgt_n = sum(1 for item in targets if _channel_of(item) == ch)
        sub_n = sum(1 for item in subscribed if _channel_of(item) == ch)
        missed_rows = [item for item in not_subscribed if _channel_of(item) == ch]
        miss_n = len(missed_rows)
        reason: str | None = None
        for row in missed_rows:
            text = str((row.get("reason") if isinstance(row, dict) else "") or "").strip()
            if text:
                reason = text
                break
        ch_ok = bool(running and sub_n > 0 and miss_n == 0 and (tgt_n == 0 or sub_n >= tgt_n))
        channels[ch] = {
            "channel": ch,
            "label_zh": CHANNEL_LABELS_ZH.get(ch, ch),
            "ok": ch_ok,
            "targets_n": tgt_n,
            "subscribed_n": sub_n,
            "missed_n": miss_n,
            "reason": reason,
        }

    total_sub = len(subscribed)
    total_missed = len(not_subscribed)
    all_targets_covered = bool(channels) and all(
        info["targets_n"] == 0 or info["subscribed_n"] >= info["targets_n"]
        for info in channels.values()
    )

    if not running or total_sub == 0:
        state = "stopped"
        down_labels = [
            info["label_zh"]
            for info in channels.values()
            if info["missed_n"] > 0
        ]
        if down_labels:
            summary_zh = f"未开启 · {_join_zh_suffix('、'.join(down_labels), '未通')}"
        else:
            summary_zh = "未开启"
    elif total_missed == 0 and all_targets_covered:
        state = "all"
        summary_zh = "全部已订阅"
    else:
        state = "partial"
        active_channels = [info for info in channels.values() if info["targets_n"] > 0 or info["subscribed_n"] > 0 or info["missed_n"] > 0]
        ok_chs = [info for info in active_channels if info["ok"]]
        down_chs = [info for info in active_channels if info["subscribed_n"] == 0 and (info["targets_n"] > 0 or info["missed_n"] > 0)]
        part_chs = [info for info in active_channels if info["subscribed_n"] > 0 and not info["ok"]]
        if ok_chs and down_chs and not part_chs:
            ok_text = "、".join(_CHANNEL_SHORT_ZH.get(info["channel"], info["label_zh"]) for info in ok_chs)
            down_text = "、".join(info["label_zh"] for info in down_chs)
            summary_zh = f"仅{_join_zh_suffix(ok_text, '已连')} · {_join_zh_suffix(down_text, '未通')}"
        elif part_chs and down_chs:
            down_text = "、".join(info["label_zh"] for info in down_chs)
            summary_zh = f"部分标的未订阅 · {_join_zh_suffix(down_text, '未通')}"
        else:
            summary_zh = "部分标的未订阅"

    return {
        "state": state,
        "channels": channels,
        "summary_zh": summary_zh,
    }


def default_connectors(settings: Settings) -> dict[str, Connector]:
    return {
        "binance_public": lambda targets, since, on_bar: connect_binance_stream(targets, since, on_bar),
        "ibkr": lambda targets, since, on_bar: connect_ibkr_stream(targets, since, on_bar, settings),
    }


def connect_binance_stream(
    targets: list[StreamTarget],
    since_by_symbol: dict[str, datetime],
    on_bar: OnBar,
) -> StreamSession:
    if not targets:
        return StreamSession(ok=False, reason="binance_stream_unavailable", channel="binance_public")
    streams = "/".join(f"{item.symbol.lower()}@kline_{item.timeframe}" for item in targets)
    ws = None
    for template in BINANCE_STREAM_URLS:
        url = template.format(streams=urlquote(streams, safe="@/_"))
        try:
            ws = _open_binance_ws(url)
            break
        except Exception:  # noqa: BLE001
            ws = None
    if ws is None:
        return StreamSession(ok=False, reason="binance_stream_unavailable", channel="binance_public")
    stop = threading.Event()

    def _run() -> None:
        try:
            _binance_catchup(targets, since_by_symbol, on_bar)
            _binance_listen(ws, targets, since_by_symbol, on_bar, stop)
        except Exception:  # noqa: BLE001
            return
        finally:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass

    thread = threading.Thread(target=_run, name="pulsar-binance-quote-stream", daemon=True)
    thread.start()
    return StreamSession(
        ok=True,
        channel="binance_public",
        subscribed=[item.symbol for item in targets],
        _stop=lambda: (stop.set(), _close_quiet(ws), thread.join(timeout=4)),
    )


def connect_ibkr_stream(
    targets: list[StreamTarget],
    since_by_symbol: dict[str, datetime],
    on_bar: OnBar,
    settings: Settings,
) -> StreamSession:
    from pulsar.markets.remote import ping_ibkr

    try:
        ping = ping_ibkr(settings.ibkr_host, settings.ibkr_port, settings.ibkr_client_id, timeout=3.0)
    except Exception:  # noqa: BLE001
        return StreamSession(ok=False, reason="tws_unavailable", channel="ibkr")
    if not ping.get("ok"):
        return StreamSession(ok=False, reason="tws_unavailable", channel="ibkr")
    host = str(ping.get("host") or settings.ibkr_host)
    stop = threading.Event()
    ready = threading.Event()
    box: dict[str, Any] = {"ib": None, "ok": False, "subscribed": [], "missed": []}

    def _run() -> None:
        from pulsar.markets.remote import (
            _ensure_asyncio_loop,
            _parse_ibkr_ts,
            connect_ibkr_readonly,
            ibkr_equity_qualify_plan,
            ibkr_history_roots,
        )

        _ensure_asyncio_loop()
        try:
            ib, _used = connect_ibkr_readonly(host, settings.ibkr_port, settings.ibkr_client_id, timeout=6.0)
            box["ib"] = ib
            by_bars: dict[int, StreamTarget] = {}
            for target in targets:
                if stop.is_set():
                    break
                contract = _qualify_stream_contract(
                    ib,
                    target,
                    plan=ibkr_equity_qualify_plan,
                    roots=ibkr_history_roots,
                    data_dir=Path(settings.pulsar_data_dir) if settings.pulsar_data_dir else None,
                )
                if contract is None:
                    box["missed"].append({"symbol": target.symbol, "reason": "qualify_failed"})
                    continue
                duration = _ibkr_stream_duration(since_by_symbol.get(target.symbol))
                raw = ib.reqHistoricalData(
                    contract,
                    endDateTime="",
                    durationStr=duration,
                    barSizeSetting="1 hour",
                    whatToShow="TRADES",
                    useRTH=False,
                    formatDate=1,
                    keepUpToDate=True,
                )
                closed = list(raw[:-1] if raw else [])
                edge = since_by_symbol.get(target.symbol)
                if closed:
                    from ib_insync import util

                    for item in closed:
                        bar = _ibkr_bar(item, util, _parse_ibkr_ts)
                        if edge is not None and bar_ts(bar) <= edge:
                            continue
                        on_bar(target.market_id, target.symbol, bar)
                by_bars[id(raw)] = target
                box["subscribed"].append(target.symbol)

            if stop.is_set() or not box["subscribed"]:
                box["ok"] = False
                ready.set()
                return

            from ib_insync import util

            def _on_update(bars: Any, has_new_bar: bool) -> None:
                if not has_new_bar or bars is None or len(bars) < 2:
                    return
                target = by_bars.get(id(bars))
                if target is None:
                    return
                bar = _ibkr_bar(bars[-2], util, _parse_ibkr_ts)
                edge = since_by_symbol.get(target.symbol)
                if edge is not None and bar_ts(bar) <= edge:
                    return
                on_bar(target.market_id, target.symbol, bar)

            ib.barUpdateEvent += _on_update
            box["ok"] = True
            ready.set()
            while not stop.is_set() and ib.isConnected():
                ib.waitOnUpdate(timeout=1.0)
        except Exception:  # noqa: BLE001
            box["ok"] = False
            ready.set()
        finally:
            ib = box.get("ib")
            if ib is not None:
                try:
                    ib.disconnect()
                except Exception:  # noqa: BLE001
                    pass

    thread = threading.Thread(target=_run, name="pulsar-ibkr-quote-stream", daemon=True)
    thread.start()
    ready.wait(timeout=IBKR_READY_TIMEOUT)
    if not box.get("ok"):
        _stop_ibkr(stop, box, thread, timeout=15)
        missed = list(box.get("missed") or [])
        return StreamSession(
            ok=False,
            reason=_ibkr_fail_reason(
                connected=box.get("ib") is not None,
                subscribed=list(box.get("subscribed") or []),
                missed=missed,
            ),
            channel="ibkr",
            missed=missed,
        )
    return StreamSession(
        ok=True,
        channel="ibkr",
        subscribed=list(box.get("subscribed") or []),
        missed=list(box.get("missed") or []),
        _stop=lambda: _stop_ibkr(stop, box, thread),
    )


def parse_binance_kline_event(payload: dict[str, Any]) -> tuple[str, Bar] | None:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict):
        return None
    kline = data.get("k")
    if not isinstance(kline, dict) or not kline.get("x"):
        return None
    symbol = str(kline.get("s") or "").upper()
    if not symbol:
        return None
    vol = float(kline.get("v") or 0)
    turnover = positive_finite_float(kline.get("q"))
    vwap = positive_finite_float(turnover / vol) if turnover is not None and vol > 0.0 else None
    return symbol, Bar(
        ts=datetime.fromtimestamp(int(kline["t"]) / 1000, tz=timezone.utc),
        open=float(kline["o"]),
        high=float(kline["h"]),
        low=float(kline["l"]),
        close=float(kline["c"]),
        volume=vol,
        vwap=vwap,
        turnover=turnover,
    )


def _open_binance_ws(url: str) -> Any:
    from websockets.sync.client import connect

    # Public kline stream. System SOCKS proxies need python-socks; REST ping
    # already reaches Binance directly, so the socket must too.
    return connect(url, open_timeout=6, close_timeout=2, proxy=None, legacy=True)


def _close_quiet(ws: Any) -> None:
    try:
        ws.close()
    except Exception:  # noqa: BLE001
        pass


def _binance_catchup(
    targets: list[StreamTarget],
    since_by_symbol: dict[str, datetime],
    on_bar: OnBar,
) -> None:
    from pulsar.markets.remote import fetch_binance_klines
    from pulsar.markets.sleeve_tape_extend import last_completed_crypto_hour

    closed = last_completed_crypto_hour()
    for target in targets:
        edge = since_by_symbol.get(target.symbol)
        try:
            if edge is None:
                rows = fetch_binance_klines(
                    target.symbol,
                    timeframe=target.timeframe,
                    end=closed,
                    limit=FIRST_SUBSCRIBE_BARS,
                )
            else:
                rows = fetch_binance_klines(
                    target.symbol,
                    timeframe=target.timeframe,
                    since=edge,
                    end=closed,
                    limit=500,
                )
        except Exception:  # noqa: BLE001
            continue
        for bar in rows:
            ts = bar_ts(bar)
            if ts > closed:
                continue
            if edge is not None and ts <= edge:
                continue
            on_bar(target.market_id, target.symbol, bar)


def _binance_listen(
    ws: Any,
    targets: list[StreamTarget],
    since_by_symbol: dict[str, datetime],
    on_bar: OnBar,
    stop: threading.Event,
) -> None:
    wanted = {item.symbol: item for item in targets}
    while not stop.is_set():
        try:
            raw = ws.recv(timeout=1)
        except TimeoutError:
            continue
        except Exception:  # noqa: BLE001
            return
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        parsed = parse_binance_kline_event(payload) if isinstance(payload, dict) else None
        if parsed is None:
            continue
        symbol, bar = parsed
        target = wanted.get(symbol)
        if target is None:
            continue
        edge = since_by_symbol.get(symbol)
        if edge is not None and bar_ts(bar) <= edge:
            continue
        on_bar(target.market_id, symbol, bar)


def _qualify_stream_contract(
    ib: Any,
    target: StreamTarget,
    *,
    Stock: Any = None,
    ContFuture: Any = None,
    Future: Any = None,
    plan: Callable[..., list[tuple[str, str | None]]],
    roots: Callable[[str, str], tuple[str, ...]],
    data_dir: Path | None,
) -> Any:
    if target.sleeve_id == "us_equity":
        if Stock is None:
            from ib_insync import Stock as _Stock

            Stock = _Stock
        for ibkr_symbol, exchange in plan(target.symbol, data_dir=data_dir):
            kwargs = {}
            if exchange:
                kwargs["primaryExchange"] = exchange
            found = ib.qualifyContracts(Stock(ibkr_symbol, "SMART", "USD", **kwargs))
            if found:
                return found[0]
        return None
    if ContFuture is None or Future is None:
        from ib_insync import ContFuture as _ContFuture, Future as _Future

        if ContFuture is None:
            ContFuture = _ContFuture
        if Future is None:
            Future = _Future
    root = (roots(target.symbol, "us_future") or (target.symbol,))[0]
    for contract in (ContFuture(root, "CME"), Future(root, "CME")):
        found = ib.qualifyContracts(contract)
        if found:
            return found[0]
    return None


def _ibkr_bar(item: Any, util: Any, parse_ts_fn: Callable[..., datetime]) -> Bar:
    vol = float(item.volume or 0)
    vwap, turnover = ibkr_bar_vwap_turnover(item, vol)
    return Bar(
        ts=parse_ts_fn(item.date, util),
        open=float(item.open),
        high=float(item.high),
        low=float(item.low),
        close=float(item.close),
        volume=vol,
        vwap=vwap,
        turnover=turnover,
    )


def _ibkr_stream_duration(since: datetime | None) -> str:
    if since is None:
        return "1 D"
    age = datetime.now(timezone.utc) - since
    if age.days <= 2:
        return "2 D"
    if age.days <= 7:
        return "1 W"
    return "1 M"


def _stop_ibkr(
    stop: threading.Event,
    box: dict[str, Any],
    thread: threading.Thread,
    timeout: float = 5,
) -> None:
    stop.set()
    ib = box.get("ib")
    if ib is not None:
        try:
            ib.disconnect()
        except Exception:  # noqa: BLE001
            pass
    thread.join(timeout=timeout)


def _ibkr_fail_reason(*, connected: bool, subscribed: list[str], missed: list[Any]) -> str:
    if connected and missed and not subscribed:
        return "qualify_failed"
    if connected:
        return "handshake_timeout"
    return "tws_unavailable"


def _unavailable_reason(channel: str) -> str:
    if channel == "ibkr":
        return "tws_unavailable"
    return "binance_stream_unavailable"


def short_cache_last(
    data_dir: Path | None,
    targets: list[StreamTarget],
    cache: RealtimeCache | None = None,
) -> dict[str, str]:
    store = cache if cache is not None else RealtimeCache(data_dir)
    out: dict[str, str] = {}
    for item in targets:
        ts = _iso(store.last_ts(item.market_id, item.symbol, item.timeframe))
        if ts:
            out[item.symbol] = ts
    return out


def _iso(value: object) -> str | None:
    if value is None:
        return None
    text = getattr(value, "isoformat", lambda: str(value))()
    return str(text)
