"""Last local bar before an explicit tape extend.

Sandbox freeze reads this as-of, not wall clock. Incremental load writes
it; estimate, proposal, and promotion do not.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pulsar.research.second_sandbox import parse_ts

LOG_NAME = "extend_log.jsonl"


def record_tape_extend(
    data_dir: Path | None,
    *,
    venue: str,
    symbol: str,
    timeframe: str,
    previous_as_of: object,
    new_as_of: object,
    appended: int,
) -> dict[str, Any] | None:
    """Append one extend edge. Does not rewrite research snapshots."""

    if data_dir is None:
        return None
    prev = parse_ts(previous_as_of)
    new = parse_ts(new_as_of)
    if prev is None or new is None or new <= prev:
        return None
    n = int(appended or 0)
    if n <= 0:
        return None
    row = {
        "venue": str(venue),
        "symbol": str(symbol),
        "timeframe": str(timeframe),
        "previous_as_of": prev.isoformat(),
        "new_as_of": new.isoformat(),
        "appended": n,
        "recorded": datetime.now(timezone.utc).isoformat(),
    }
    path = _path(Path(data_dir))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def first_extend_previous(
    data_dir: Path | None,
    *,
    venue: str,
    symbol: str,
    timeframe: str,
) -> str | None:
    """First pre-extend last bar for this tape. Later extends keep this edge."""

    if data_dir is None:
        return None
    path = _path(Path(data_dir))
    if not path.is_file():
        return None
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                continue
            if (
                str(row.get("venue") or "") == venue
                and str(row.get("symbol") or "") == symbol
                and str(row.get("timeframe") or "") == timeframe
            ):
                text = str(row.get("previous_as_of") or "")
                if text:
                    return text
    except (OSError, json.JSONDecodeError):
        return None
    return None


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / "tapes" / LOG_NAME
