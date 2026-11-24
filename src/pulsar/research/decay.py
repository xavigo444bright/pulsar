"""First-layer decay monitor for frozen paper horses.

Only BTCUSDT / SPY / MES. Default cadence is two weeks; weekly only if
the frozen spec is pre-marked as short-period microstructure. A hit must
survive a longer confirmation window before decay_alert and a Recursive
Self-Improvement proposal. This layer does not retrain, does not drop a
horse, and does not treat the calendar as a license to change a formula.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pulsar.markets.research_snapshot import load_research_bars
from pulsar.markets.sandbox import costs_for
from pulsar.recursive_self_improvement.drawdown import judge_drawdown
from pulsar.research.fills import SLICE_PCT, latest_raw_signal, tradable_sign
from pulsar.research.planet import combine_raw, normalize_style, size_mult
from pulsar.research.report import (
    drawdown_limit_for_sleeve,
    file_from_metrics,
    market_state_from_metrics,
)
from pulsar.research.second_sandbox import load_spec, metrics_from_orders, parse_ts, walk_intents
from pulsar.sleeves import SLEEVE_BY_ID

LAYER1_SYMBOLS = {
    "crypto_spot": "BTCUSDT",
    "us_equity": "SPY",
    "us_future": "MES",
}

DEFAULT_CADENCE_DAYS = 14
WEEKLY_CADENCE_DAYS = 7
CONFIRM_MULTIPLIER = 2
DECAY_VERDICTS = {"parameter_aging", "factor_failure", "stop"}
MICROSTRUCTURE_KINDS = frozenset(
    {"microstructure", "order_flow", "short_period_microstructure"}
)


def cadence_days(spec: dict[str, Any] | None) -> int:
    payload = spec if isinstance(spec, dict) else {}
    if str(payload.get("monitor_cadence") or "").strip() == "weekly":
        return WEEKLY_CADENCE_DAYS
    kind = str(payload.get("kind") or "")
    if kind in MICROSTRUCTURE_KINDS:
        return WEEKLY_CADENCE_DAYS
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    if str(params.get("monitor_cadence") or "").strip() == "weekly":
        return WEEKLY_CADENCE_DAYS
    legs = payload.get("legs") if isinstance(payload.get("legs"), list) else []
    for leg in legs:
        if not isinstance(leg, dict):
            continue
        if str(leg.get("kind") or "") in MICROSTRUCTURE_KINDS:
            return WEEKLY_CADENCE_DAYS
        if str(leg.get("monitor_cadence") or "").strip() == "weekly":
            return WEEKLY_CADENCE_DAYS
        nested = leg.get("params") if isinstance(leg.get("params"), dict) else {}
        if str(nested.get("monitor_cadence") or "").strip() == "weekly":
            return WEEKLY_CADENCE_DAYS
    return DEFAULT_CADENCE_DAYS


def confirmation_days(cadence: int) -> int:
    return int(cadence) * CONFIRM_MULTIPLIER


def layer1_symbol(sleeve_id: str) -> str | None:
    return LAYER1_SYMBOLS.get(sleeve_id)


def run_decay_monitor(
    runtime: Any,
    *,
    now: datetime | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Calendar monitor for frozen paper horses.

    Call from Runtime.monitor_decay or Pulse. A granted Recursive
    Self-Improvement trade step may also call it; that is not the only
    entry. Default cadence is two weeks. Skip when the watch is not due.
    Do not install crontab or launchd. Alerts only: no auto-drop, no
    retrain, no formula change.
    """

    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        clock = clock.replace(tzinfo=timezone.utc)
    data_dir = getattr(getattr(runtime, "settings", None), "pulsar_data_dir", None)
    watches = _load_watches(data_dir)
    board = runtime._promotion_board() if hasattr(runtime, "_promotion_board") else {}
    watched: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for freeze in runtime.db.list_sandbox_freezes():
        sleeve_id = str(freeze.get("sleeve_id") or "")
        symbol = layer1_symbol(sleeve_id)
        if not symbol:
            skipped.append({"asteroid_id": freeze.get("asteroid_id"), "reason": "not_layer1"})
            continue
        factor_id = str(freeze.get("factor_id") or "")
        if board.get((factor_id, sleeve_id)) != "paper":
            skipped.append({"asteroid_id": freeze.get("asteroid_id"), "reason": "not_paper"})
            continue
        spec = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
        cadence = cadence_days(spec)
        key = _watch_key(str(freeze.get("asteroid_id") or ""), symbol)
        watch = dict(watches.get(key) or _blank_watch(freeze, symbol, cadence))
        last_check = parse_ts(watch.get("last_check"))
        if not force and last_check is not None and clock - last_check < timedelta(days=cadence):
            skipped.append({"asteroid_id": freeze.get("asteroid_id"), "reason": "cadence"})
            continue
        metrics = observe_version(runtime, freeze, symbol)
        if metrics.get("qualified") is False:
            skipped.append(
                {
                    "asteroid_id": freeze.get("asteroid_id"),
                    "symbol": symbol,
                    "reason": "unqualified",
                    "reasons": list(metrics.get("reasons") or []),
                }
            )
            continue
        metrics["market_state"] = market_state_from_metrics(metrics)
        limit = drawdown_limit_for_sleeve(sleeve_id, getattr(runtime, "settings", None))
        judgment = judge_drawdown(
            drawdown=float(metrics.get("max_drawdown") or 0.0),
            limit=limit,
            sharpe=_optional_float(metrics.get("sharpe")),
            excess_sharpe=_optional_float(metrics.get("excess_sharpe")),
            win_rate=_optional_float(metrics.get("win_rate")),
        )
        watch["last_check"] = clock.isoformat()
        watch["last_verdict"] = judgment["verdict"]
        watch["cadence_days"] = cadence
        watch["version"] = freeze.get("frozen_at") or freeze.get("cutoff_ts")
        watch["drawdown"] = judgment["drawdown"]
        watch["hard_stop"] = False
        watch["eliminated"] = False
        watch["snapshot_id"] = metrics.get("snapshot_id")
        watched.append(
            {
                "asteroid_id": freeze.get("asteroid_id"),
                "strategy_id": factor_id,
                "sleeve_id": sleeve_id,
                "symbol": symbol,
                "verdict": judgment["verdict"],
                "hard_stop": False,
                "snapshot_id": metrics.get("snapshot_id"),
            }
        )
        if judgment["verdict"] not in DECAY_VERDICTS:
            if watch.get("alerted") or watch.get("first_hit"):
                watch["recovered"] = clock.isoformat()
            watch["first_hit"] = None
            watch["hit_verdict"] = None
            watch["alerted"] = False
            watch["confirmed"] = False
            if watch.get("report_id"):
                watch["last_report_id"] = watch.get("report_id")
            watch["report_id"] = None
            watches[key] = watch
            continue
        if not watch.get("first_hit"):
            watch["first_hit"] = clock.isoformat()
            watch["hit_verdict"] = judgment["verdict"]
        confirm_after = parse_ts(watch.get("first_hit"))
        ready = bool(
            confirm_after is not None
            and clock - confirm_after >= timedelta(days=confirmation_days(cadence))
        )
        if not ready:
            pending.append(
                {
                    "asteroid_id": freeze.get("asteroid_id"),
                    "verdict": judgment["verdict"],
                    "confirm_days": confirmation_days(cadence),
                }
            )
            watches[key] = watch
            continue
        if watch.get("alerted") and watch.get("report_id"):
            watches[key] = watch
            continue
        filed = file_from_metrics(
            data_dir,
            runtime.db,
            metrics,
            strategy_id=factor_id,
            sleeve_id=sleeve_id,
            reasons=["decay_alert", str(judgment["verdict"])],
            settings=getattr(runtime, "settings", None),
        )
        if filed:
            watch["alerted"] = True
            watch["report_id"] = filed.get("report_id")
            watch["confirmed"] = True
            reports.append(filed)
            alerts.append(
                {
                    "asteroid_id": freeze.get("asteroid_id"),
                    "report_id": filed.get("report_id"),
                    "verdict": judgment["verdict"],
                    "hard_stop": False,
                    "proposal": (filed.get("proposal") or {}).get("status"),
                }
            )
        watches[key] = watch
    _save_watches(data_dir, watches)
    return {
        "ok": True,
        "layer": 1,
        "symbols": list(LAYER1_SYMBOLS.values()),
        "hard_stop": False,
        "auto_drop": False,
        "auto_retrain": False,
        "watched": watched,
        "skipped": skipped,
        "pending": pending,
        "alerts": alerts,
        "reports": [
            {
                "report_id": row.get("report_id"),
                "triggers": row.get("triggers"),
                "rsi_verdict": row.get("rsi_verdict"),
                "proposal": row.get("proposal"),
            }
            for row in reports
        ],
    }


def observe_version(runtime: Any, freeze: dict[str, Any], symbol: str) -> dict[str, Any]:
    """Walk the frozen formula on new bars. Do not revalue stored fills."""

    sleeve_id = str(freeze.get("sleeve_id") or "")
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    spec_payload = freeze.get("spec") if isinstance(freeze.get("spec"), dict) else {}
    frozen_specs = [load_spec(item) for item in (spec_payload.get("legs") or [])]
    frozen_specs = [item for item in frozen_specs if item is not None]
    style = normalize_style(spec_payload.get("style") or "conservative")
    packed: dict[str, Any] = {
        "bars": [],
        "snapshot_id": None,
        "tape": spec_payload.get("tape"),
    }
    if sleeve is not None:
        market = runtime.markets.get(sleeve.market_id)
        data_dir = getattr(getattr(runtime, "settings", None), "pulsar_data_dir", None)
        try:
            packed = load_research_bars(
                data_dir,
                market,
                symbol,
                sleeve_id=sleeve_id,
            )
        except Exception:  # noqa: BLE001
            packed = {
                "bars": [],
                "snapshot_id": None,
                "tape": spec_payload.get("tape"),
            }
        if packed.get("qualified") is False:
            return {
                "qualified": False,
                "reasons": list(packed.get("reasons") or []),
                "symbol": symbol,
                "tape": packed.get("tape") or spec_payload.get("tape"),
                "versioned": False,
                "n_intents": 0,
            }
    bars = list(packed.get("bars") or [])
    book = runtime.markets.book_for(sleeve.market_id) if sleeve else None
    starting = float(book.starting_cash) if book else 10_000.0
    last = float(bars[-1].close) if bars and getattr(bars[-1], "close", 0) else 0.0
    unit = 0.0
    if sleeve is not None and last > 0:
        unit = max(sleeve.min_qty, (starting * SLICE_PCT * size_mult(style)) / last)
    costs = costs_for(sleeve) if sleeve is not None else None
    intents: list[Any] = []
    if frozen_specs and sleeve is not None and bars and costs is not None and unit > 0:

        def _signal(prefix, _specs=frozen_specs, _style=style, _asset=sleeve.asset_class):
            signs = [
                float(tradable_sign(latest_raw_signal(spec, prefix), _asset))
                for spec in _specs
            ]
            return float(combine_raw(signs, _style))

        intents, _waiting, _last = walk_intents(
            bars,
            symbol=symbol,
            cutoff=freeze.get("cutoff_ts"),
            last_replay=None,
            pending=None,
            signal_fn=_signal,
            asset_class=sleeve.asset_class,
            costs=costs,
            current_qty=0.0,
            unit=unit,
        )
    orders = [_intent_order(item, packed.get("snapshot_id")) for item in intents]
    mark = last if last > 0 else None
    metrics = metrics_from_orders(
        orders,
        starting_cash=starting,
        last_mark=mark,
        snapshot_id=packed.get("snapshot_id"),
    )
    metrics["tape"] = spec_payload.get("tape") or packed.get("tape")
    metrics["symbol"] = symbol
    metrics["version"] = freeze.get("frozen_at") or freeze.get("cutoff_ts")
    metrics["versioned"] = True
    metrics["n_intents"] = len(intents)
    metrics["stale"] = packed.get("stale")
    metrics["packet"] = {
        **(metrics.get("packet") if isinstance(metrics.get("packet"), dict) else {}),
        "sandbox": "second",
        "decay": True,
        "version": metrics["version"],
        "walk": "versioned",
        "second_sample": True,
    }
    return metrics


def _intent_order(intent: Any, snapshot_id: str | None) -> dict[str, Any]:
    quote = getattr(intent, "quote", None)
    price = float(getattr(quote, "price", 0) or 0)
    qty = float(getattr(intent, "quantity", 0) or 0)
    commission = float(getattr(quote, "commission_bps", 0) or 0)
    fee = qty * price * commission / 10_000.0 if price > 0 and qty > 0 else 0.0
    return {
        "side": getattr(intent, "side", ""),
        "quantity": qty,
        "price": price,
        "fee": fee,
        "symbol": getattr(intent, "symbol", ""),
        "ts": getattr(quote, "fill_ts", None),
        "sandbox": "second",
        "snapshot_id": snapshot_id,
        "signal_ts": getattr(quote, "signal_ts", None),
        "note": "decay_versioned_walk",
    }


def _watch_key(asteroid_id: str, symbol: str) -> str:
    return f"{asteroid_id}:{symbol}"


def _blank_watch(freeze: dict[str, Any], symbol: str, cadence: int) -> dict[str, Any]:
    return {
        "asteroid_id": freeze.get("asteroid_id"),
        "strategy_id": freeze.get("factor_id"),
        "sleeve_id": freeze.get("sleeve_id"),
        "symbol": symbol,
        "cadence_days": cadence,
        "last_check": None,
        "first_hit": None,
        "hit_verdict": None,
        "alerted": False,
        "confirmed": False,
        "eliminated": False,
        "hard_stop": False,
        "report_id": None,
        "snapshot_id": None,
        "version": freeze.get("frozen_at") or freeze.get("cutoff_ts"),
    }


def _load_watches(data_dir: Path | None) -> dict[str, dict[str, Any]]:
    path = _watch_path(data_dir)
    if path is None or not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _save_watches(data_dir: Path | None, watches: dict[str, dict[str, Any]]) -> None:
    path = _watch_path(data_dir)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(watches, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _watch_path(data_dir: Path | None) -> Path | None:
    if data_dir is None:
        return None
    return Path(data_dir) / "decay" / "watches.json"


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
