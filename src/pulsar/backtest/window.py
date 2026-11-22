"""Backtest calendar window. Slice after fetch; does not place fills."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from pulsar.ports.market import Bar

PRESETS: dict[str, dict[str, Any]] = {
    "1m": {"days": 30, "label": "1 个月"},
    "3m": {"days": 90, "label": "3 个月"},
    "6m": {"days": 180, "label": "6 个月"},
    "1y": {"days": 365, "label": "1 年"},
    "2y": {"days": 730, "label": "2 年"},
    "ytd": {"days": None, "label": "今年以来"},
    "max": {"days": None, "label": "全部"},
}

DAILY_CHOICES = ("6m", "1y", "2y", "ytd", "max")
HOURLY_CHOICES = ("1m", "3m", "max")


def window_choices(timeframe: str) -> list[dict[str, str]]:
    keys = DAILY_CHOICES if str(timeframe).startswith("1d") else HOURLY_CHOICES
    return [{"id": key, "label": str(PRESETS[key]["label"])} for key in keys]


def parse_day(raw: str | None) -> datetime | None:
    text = str(raw or "").strip()[:10]
    if len(text) < 10:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _aware(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts


def resolve_window(
    *,
    timeframe: str,
    bars: list[Bar],
    window: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    choices = window_choices(timeframe)
    allowed = {row["id"] for row in choices}
    last = _aware(bars[-1].ts) if bars else datetime.now(timezone.utc)
    first = _aware(bars[0].ts) if bars else last
    custom_start = parse_day(start)
    custom_end = parse_day(end)
    key = str(window or "").strip().lower()
    if custom_start or custom_end:
        key = "custom"
        begin = custom_start or first
        finish = custom_end or last
        label = "自选区间"
    elif key == "ytd" and "ytd" in allowed:
        begin = datetime(last.year, 1, 1, tzinfo=last.tzinfo or timezone.utc)
        finish = last
        label = str(PRESETS["ytd"]["label"])
    elif key in allowed and key in PRESETS and PRESETS[key]["days"]:
        finish = last
        begin = last - timedelta(days=int(PRESETS[key]["days"]))
        label = str(PRESETS[key]["label"])
    else:
        key = "max"
        begin = first
        finish = last
        label = str(PRESETS["max"]["label"])
    if begin > finish:
        begin, finish = finish, begin
    return {
        "id": key,
        "label": label,
        "start": begin,
        "end": finish,
        "choices": choices,
    }


def slice_bars(bars: list[Bar], start: datetime, end: datetime) -> list[Bar]:
    begin = _aware(start).date()
    finish = _aware(end).date()
    out: list[Bar] = []
    for bar in bars:
        day = _aware(bar.ts).date()
        if begin <= day <= finish:
            out.append(bar)
    return out


def window_indices(
    stamps: list[datetime],
    start: datetime | None,
    end: datetime | None,
) -> tuple[int, int]:
    """Inclusive date span on a bar series. None means keep that edge."""

    n = len(stamps)
    if n == 0:
        return 0, 0
    if start is None and end is None:
        return 0, n
    i0, i1 = 0, n
    if start is not None:
        begin = _aware(start).date()
        while i0 < i1 and _aware(stamps[i0]).date() < begin:
            i0 += 1
    if end is not None:
        finish = _aware(end).date()
        while i1 > i0 and _aware(stamps[i1 - 1]).date() > finish:
            i1 -= 1
    return i0, i1


def fetch_limit(timeframe: str, window: dict[str, Any]) -> int:
    start = _aware(window["start"])
    end = _aware(window["end"])
    now = datetime.now(timezone.utc)
    # Latest-N fetch is anchored at now, so cover requested start through now.
    days = max(1, int((max(end, now) - start).days) or 1)
    if str(timeframe).startswith("1d"):
        return min(2000, max(80, int(days * 0.85) + 40))
    if window.get("id") == "max":
        return 3000
    return min(6000, max(200, days * 24 + 48))


def public_window(window: dict[str, Any]) -> dict[str, Any]:
    start = window.get("start")
    end = window.get("end")
    return {
        "window_id": window.get("id"),
        "window_label": window.get("label"),
        "start": start.date().isoformat() if hasattr(start, "date") else None,
        "end": end.date().isoformat() if hasattr(end, "date") else None,
        "choices": window.get("choices") or [],
    }
