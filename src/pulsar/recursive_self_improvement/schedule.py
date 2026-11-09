"""Agent-wide Recursive Self-Improvement clock.

Timer may propose a round, or run inside standing scopes after a human grant.
It never grants new catalog horses, never opens live, never touches kill or limits.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pulsar.recursive_self_improvement.stage import DEFAULT_SCOPES, sanitize_scopes

INTERVALS = (3600, 21600, 86400, 604800)
INTERVAL_ZH = {
    3600: "1 小时",
    21600: "6 小时",
    86400: "24 小时",
    604800: "7 天",
}
DEFAULT_INTERVAL = 86400
STANDING_SCOPES = DEFAULT_SCOPES + ("catalog_propose",)


def clamp_interval(seconds: Any, min_seconds: float = 3600) -> int:
    try:
        value = int(seconds)
    except (TypeError, ValueError):
        value = DEFAULT_INTERVAL
    floor = max(1, int(min_seconds or 1))
    if value < floor:
        value = floor
    if value > INTERVALS[-1]:
        value = INTERVALS[-1]
    nearest = min(INTERVALS, key=lambda item: abs(item - value))
    if value in INTERVALS or floor < INTERVALS[0]:
        return value
    return nearest


def sanitize_standing(raw: list[str] | tuple[str, ...] | None) -> tuple[list[str], list[str]]:
    granted, denied = sanitize_scopes(raw)
    kept: list[str] = []
    for name in granted:
        if name in STANDING_SCOPES:
            kept.append(name)
        else:
            denied.append(name)
    return kept, denied


def parse_ts(raw: str | None) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def due(last_tick: str | None, interval_seconds: int, *, now: datetime | None = None) -> bool:
    stamp = parse_ts(last_tick)
    if stamp is None:
        return True
    here = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    elapsed = (here - stamp).total_seconds()
    return elapsed >= max(1, int(interval_seconds or DEFAULT_INTERVAL))


def schedule_public(
    row: dict[str, Any] | None,
    *,
    unseen_briefing: bool = False,
    pending_n: int = 0,
) -> dict[str, Any]:
    data = dict(row or {})
    interval = int(data.get("interval_seconds") or DEFAULT_INTERVAL)
    standing = data.get("standing_scopes") or []
    if isinstance(standing, str):
        standing = []
    enabled = bool(int(data.get("enabled") or 0))
    paused = bool(int(data.get("paused") or 0))
    return {
        "enabled": enabled,
        "paused": paused,
        "interval_seconds": interval,
        "interval_zh": INTERVAL_ZH.get(interval, f"{interval} 秒"),
        "standing_scopes": list(standing),
        "standing": bool(standing),
        "last_tick": data.get("last_tick"),
        "last_stage_id": data.get("last_stage_id"),
        "informed_at": data.get("informed_at"),
        "unseen_briefing": bool(unseen_briefing),
        "pending_horses_n": int(pending_n),
        "note": (
            "定时已开。到点先报备资源和权限，人准许后才开工。"
            if enabled and not paused and not standing
            else (
                "定时已开。到点在已授权范围内开工，仍不打开主网。"
                if enabled and not paused and standing
                else ("定时已暂停。" if paused else "定时关着。要点唤醒才会报备一轮。")
            )
        ),
    }
