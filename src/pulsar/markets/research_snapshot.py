"""Frozen research snapshots, addressed by snapshot id.

A research snapshot is the bar set a conclusion was computed on, cut off
at one as-of time. The file is written once. A later backfill creates a
new id. Replay always reads that id, never the short tape cache under
``tapes/``.

Retention: a snapshot bound to an in-progress or published conclusion is
kept. A discarded snapshot expires two quarters after it was discarded,
unless someone pins it. The agent may delete only expired, unbound,
unpinned snapshots. Changing a bound snapshot requires an explicit approval.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pulsar.markets.tapes import RESEARCH_SNAPSHOT_KIND
from pulsar.ports.market import Bar


class SnapshotFrozenError(RuntimeError):
    """The bar file already exists and cannot be rewritten."""


class SnapshotPermissionError(PermissionError):
    """A bound snapshot cannot be changed without approval."""


def load_snapshot_bars(data_dir: Path, snapshot_id: str) -> list[Bar]:
    """Thin replay hook. Sandbox and backtest load bars by snapshot id.

    This does not read or write the short tape cache, and it does not
    import a sandbox implementation.
    """

    return ResearchSnapshotStore(data_dir).replay(snapshot_id)


class ResearchSnapshotStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir) / "research_snapshots"

    def freeze(
        self,
        *,
        symbol: str,
        timeframe: str,
        venue: str,
        bars: list[Bar],
        as_of: datetime | str,
        tape: str,
    ) -> dict[str, Any]:
        if not bars:
            raise ValueError("研究快照至少要有一根 K 线")
        cutoff = _as_of(as_of)
        dumped = [row.model_dump(mode="json") for row in bars]
        snapshot_id = snapshot_identity(
            symbol=symbol,
            timeframe=timeframe,
            venue=venue,
            as_of=cutoff,
            bars=dumped,
        )
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._frozen_path(snapshot_id)
        payload = {
            "kind": RESEARCH_SNAPSHOT_KIND,
            "snapshot_id": snapshot_id,
            "symbol": symbol,
            "timeframe": timeframe,
            "venue": venue,
            "as_of": cutoff,
            "tape": tape,
            "frozen": True,
            "n": len(dumped),
            "bars": dumped,
        }
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if path.exists():
            self._require_same_bytes(path, encoded)
        else:
            self._create_exclusive(path, encoded)
        created = datetime.now(timezone.utc).isoformat()
        self._touch_index(
            snapshot_id,
            symbol=symbol,
            timeframe=timeframe,
            venue=venue,
            as_of=cutoff,
            created=created,
        )
        return self.get(snapshot_id)

    def backfill(
        self,
        *,
        symbol: str,
        timeframe: str,
        venue: str,
        bars: list[Bar],
        as_of: datetime | str,
        tape: str,
    ) -> dict[str, Any]:
        """New cutoff or new bars produce a new id. Older files stay byte-identical."""

        prior = self._frozen_blobs()
        row = self.freeze(
            symbol=symbol,
            timeframe=timeframe,
            venue=venue,
            bars=bars,
            as_of=as_of,
            tape=tape,
        )
        self._require_prior_unchanged(prior)
        return row

    def replay(self, snapshot_id: str) -> list[Bar]:
        payload = self._read_frozen(snapshot_id)
        raw = payload.get("bars") or []
        return [Bar.model_validate(row) for row in raw if isinstance(row, dict)]

    def get(self, snapshot_id: str) -> dict[str, Any]:
        payload = self._read_frozen(snapshot_id)
        meta = self._index().get(snapshot_id) or {}
        return _public(payload, meta)

    def amend_bars(self, snapshot_id: str, bars: list[Bar]) -> None:
        del bars
        if not self._frozen_path(snapshot_id).is_file():
            raise KeyError(snapshot_id)
        raise SnapshotFrozenError("研究快照已硬冻结，不能原地改写。回补请新建快照。")

    def bind(
        self,
        snapshot_id: str,
        *,
        conclusion_id: str,
        state: str,
    ) -> dict[str, Any]:
        if state not in {"in_progress", "published"}:
            raise ValueError("结论状态只能是 in_progress 或 published")
        self._read_frozen(snapshot_id)
        index = self._index()
        row = dict(index[snapshot_id])
        row["bound"] = True
        row["published"] = state == "published"
        row["conclusion_id"] = conclusion_id
        row["conclusion_state"] = state
        index[snapshot_id] = row
        self._write_index(index)
        return self.get(snapshot_id)

    def pin(self, snapshot_id: str) -> dict[str, Any]:
        self._read_frozen(snapshot_id)
        index = self._index()
        row = dict(index[snapshot_id])
        row["pinned"] = True
        index[snapshot_id] = row
        self._write_index(index)
        return self.get(snapshot_id)

    def discard(
        self,
        snapshot_id: str,
        *,
        approved: bool = False,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        self._read_frozen(snapshot_id)
        index = self._index()
        row = dict(index[snapshot_id])
        if _protected(row) and not approved:
            raise SnapshotPermissionError("绑定进行中或已发表结论的快照，改动须经用户批准。")
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        row["status"] = "discarded"
        row["discarded_at"] = moment.astimezone(timezone.utc).isoformat()
        index[snapshot_id] = row
        self._write_index(index)
        return self.get(snapshot_id)

    def release(
        self,
        snapshot_id: str,
        *,
        approved: bool = False,
        now: datetime | None = None,
    ) -> None:
        """Delete one snapshot. Bound or published snapshots need approval.

        Without approval, only an expired, unbound, unpinned snapshot can go.
        """

        index = self._index()
        row = index.get(snapshot_id)
        if row is None:
            raise KeyError(snapshot_id)
        if _protected(row) and not approved:
            raise SnapshotPermissionError("绑定进行中或已发表结论的快照，改动须经用户批准。")
        if not approved and not _expired_unbound(row, now or datetime.now(timezone.utc)):
            raise SnapshotPermissionError("未过期的快照不能由代理自动清理。")
        path = self._frozen_path(snapshot_id)
        if path.is_file():
            path.unlink()
        index.pop(snapshot_id, None)
        self._write_index(index)

    def purge_expired(self, *, now: datetime | None = None) -> list[str]:
        """Drop discarded snapshots whose two quarters are over.

        Skips pinned snapshots and anything bound to an in-progress or
        published conclusion.
        """

        moment = now or datetime.now(timezone.utc)
        removed: list[str] = []
        for snapshot_id, row in list(self._index().items()):
            if not _expired_unbound(row, moment):
                continue
            self.release(snapshot_id, approved=False, now=moment)
            removed.append(snapshot_id)
        return removed

    def _touch_index(
        self,
        snapshot_id: str,
        *,
        symbol: str,
        timeframe: str,
        venue: str,
        as_of: str,
        created: str,
    ) -> None:
        index = self._index()
        current = index.get(snapshot_id)
        if current is not None:
            return
        index[snapshot_id] = {
            "snapshot_id": snapshot_id,
            "symbol": symbol,
            "timeframe": timeframe,
            "venue": venue,
            "as_of": as_of,
            "status": "active",
            "bound": False,
            "published": False,
            "pinned": False,
            "conclusion_id": None,
            "conclusion_state": None,
            "discarded_at": None,
            "created": created,
        }
        self._write_index(index)

    def _frozen_path(self, snapshot_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in snapshot_id)
        return self.root / f"{safe}.json"

    def _index_path(self) -> Path:
        return self.root / "index.json"

    def _index(self) -> dict[str, dict[str, Any]]:
        path = self._index_path()
        if not path.is_file():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        rows = payload.get("snapshots") if isinstance(payload, dict) else None
        if not isinstance(rows, dict):
            return {}
        return {str(key): dict(value) for key, value in rows.items() if isinstance(value, dict)}

    def _write_index(self, rows: dict[str, dict[str, Any]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._index_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"snapshots": rows}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)

    def _read_frozen(self, snapshot_id: str) -> dict[str, Any]:
        path = self._frozen_path(snapshot_id)
        if not path.is_file():
            raise KeyError(snapshot_id)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("kind") != RESEARCH_SNAPSHOT_KIND or not payload.get("frozen"):
            raise SnapshotFrozenError("研究快照文件损坏")
        return payload

    def _frozen_blobs(self) -> dict[str, bytes]:
        if not self.root.is_dir():
            return {}
        blobs: dict[str, bytes] = {}
        for path in self.root.glob("snap_*.json"):
            blobs[path.name] = path.read_bytes()
        return blobs

    def _require_prior_unchanged(self, prior: dict[str, bytes]) -> None:
        for name, blob in prior.items():
            path = self.root / name
            if not path.is_file() or path.read_bytes() != blob:
                raise SnapshotFrozenError("回补改写了已有研究快照。")

    def _require_same_bytes(self, path: Path, encoded: bytes) -> None:
        current = path.read_bytes()
        if current != encoded:
            raise SnapshotFrozenError("研究快照已硬冻结，不能原地改写。")

    def _create_exclusive(self, path: Path, encoded: bytes) -> None:
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(path, flags, 0o644)
        except FileExistsError as exc:
            raise SnapshotFrozenError("研究快照已硬冻结，不能原地改写。") from exc
        try:
            os.write(fd, encoded)
        finally:
            os.close(fd)


def snapshot_identity(
    *,
    symbol: str,
    timeframe: str,
    venue: str,
    as_of: str,
    bars: list[dict[str, Any]],
) -> str:
    canonical = {
        "as_of": as_of,
        "bars": bars,
        "symbol": symbol,
        "timeframe": timeframe,
        "venue": venue,
    }
    raw = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"snap_{digest}"


def plus_two_quarters(moment: datetime) -> datetime:
    """Discarded snapshots expire six calendar months later. That is two quarters."""

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    month_index = moment.month - 1 + 6
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def _as_of(value: datetime | str) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    text = str(value or "").strip()
    if not text:
        raise ValueError("研究快照必须带截止时点")
    return text


def _protected(row: dict[str, Any]) -> bool:
    return bool(row.get("bound") or row.get("published"))


def _expired_unbound(row: dict[str, Any], now: datetime) -> bool:
    if row.get("pinned") or _protected(row):
        return False
    if row.get("status") != "discarded":
        return False
    discarded = row.get("discarded_at")
    if not discarded:
        return False
    try:
        moment = datetime.fromisoformat(str(discarded))
    except ValueError:
        return False
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc) >= plus_two_quarters(moment)


def _public(payload: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "snapshot_id": payload.get("snapshot_id"),
        "kind": payload.get("kind"),
        "symbol": payload.get("symbol"),
        "timeframe": payload.get("timeframe"),
        "venue": payload.get("venue"),
        "as_of": payload.get("as_of"),
        "tape": payload.get("tape"),
        "frozen": True,
        "n": payload.get("n"),
        "status": meta.get("status") or "active",
        "bound": bool(meta.get("bound")),
        "published": bool(meta.get("published")),
        "pinned": bool(meta.get("pinned")),
        "conclusion_id": meta.get("conclusion_id"),
        "conclusion_state": meta.get("conclusion_state"),
        "discarded_at": meta.get("discarded_at"),
        "created": meta.get("created"),
    }
