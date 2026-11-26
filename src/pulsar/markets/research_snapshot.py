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

MINING_INPUT_KIND = "mining_input_snapshot"
from pulsar.ports.market import Bar


class SnapshotFrozenError(RuntimeError):
    """The bar file already exists and cannot be rewritten."""


class SnapshotPermissionError(PermissionError):
    """A bound snapshot cannot be changed without approval."""


class SnapshotMismatchError(ValueError):
    """Replayed snapshot is not the requested symbol or timeframe."""


def load_snapshot_bars(data_dir: Path, snapshot_id: str) -> list[Bar]:
    """Replay bars by snapshot id. Season and backtest use this, not ``tapes/``.

    This does not read or write the short tape cache, and it does not
    import a sandbox implementation.
    """

    return ResearchSnapshotStore(data_dir).replay(snapshot_id)


def snapshot_feed_key(venue: str, symbol: str, timeframe: str) -> str:
    return f"{venue}:{symbol}:{timeframe}"


def freeze_research_bars(
    data_dir: Path | None,
    *,
    symbol: str,
    timeframe: str,
    venue: str,
    bars: list[Bar],
    tape: str,
    snapshot_id: str | None = None,
    conclusion_id: str | None = None,
) -> dict[str, Any]:
    """Freeze the bar set a conclusion uses, or replay an existing snapshot id.

    Callers must keep using the returned bars. They must not read ``tapes/``
    again for this conclusion. A later short pull cannot change these bytes.
    """

    if snapshot_id:
        if data_dir is None:
            raise ValueError("按研究快照编号取 K 线需要 data_dir")
        spec = ResearchSnapshotStore(data_dir).get(snapshot_id)
        assert_snapshot_match(spec, symbol=symbol, timeframe=timeframe)
        replayed = load_snapshot_bars(data_dir, snapshot_id)
        _bind_optional(data_dir, snapshot_id, conclusion_id)
        return {**spec, "bars": replayed, "tape": spec.get("tape") or tape}
    rows = list(bars or [])
    if not rows or data_dir is None:
        return {
            "snapshot_id": None,
            "bars": rows,
            "tape": tape,
            "symbol": symbol,
            "timeframe": timeframe,
            "venue": venue,
            "frozen": False,
        }
    spec = ResearchSnapshotStore(data_dir).freeze(
        symbol=symbol,
        timeframe=timeframe,
        venue=venue,
        bars=rows,
        as_of=rows[-1].ts,
        tape=tape,
    )
    sid = str(spec["snapshot_id"])
    replayed = load_snapshot_bars(data_dir, sid)
    _bind_optional(data_dir, sid, conclusion_id)
    return {**spec, "bars": replayed, "tape": tape}


def pull_and_freeze_bars(
    data_dir: Path | None,
    market: Any,
    symbol: str,
    *,
    timeframe: str = "1h",
    limit: int = 800,
    snapshot_id: str | None = None,
    conclusion_id: str | None = None,
) -> dict[str, Any]:
    """Pull once only when no snapshot id is given, then always replay the freeze."""

    venue = str(getattr(market, "market_id", None) or "unknown")
    tape = str(
        getattr(market, "tape_source", None) or getattr(market, "_last_tape", None) or "synthetic"
    )
    if snapshot_id:
        return freeze_research_bars(
            data_dir,
            symbol=symbol,
            timeframe=timeframe,
            venue=venue,
            bars=[],
            tape=tape,
            snapshot_id=snapshot_id,
            conclusion_id=conclusion_id,
        )
    pulled: list[Bar] = []
    if market is not None:
        pulled = list(market.candles(symbol, timeframe=timeframe, limit=limit) or [])
        tape = str(
            getattr(market, "tape_source", None)
            or getattr(market, "_last_tape", None)
            or tape
        )
        venue = str(getattr(market, "market_id", None) or venue)
    return freeze_research_bars(
        data_dir,
        symbol=symbol,
        timeframe=timeframe,
        venue=venue,
        bars=pulled,
        tape=tape,
        conclusion_id=conclusion_id,
    )


def _norm_symbol(value: str) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _norm_timeframe(value: str) -> str:
    return str(value or "").strip().lower()


def assert_snapshot_match(spec: dict[str, Any], *, symbol: str, timeframe: str) -> None:
    got_symbol = str(spec.get("symbol") or "")
    got_timeframe = str(spec.get("timeframe") or "")
    if _norm_symbol(got_symbol) != _norm_symbol(symbol):
        raise SnapshotMismatchError(f"研究快照品种对不上：这份是 {got_symbol}，要的是 {symbol}。")
    if _norm_timeframe(got_timeframe) != _norm_timeframe(timeframe):
        raise SnapshotMismatchError(f"研究快照周期对不上：这份是 {got_timeframe}，要的是 {timeframe}。")


def research_bar_limit(sleeve_id: str, *, window: dict[str, Any] | None = None) -> int:
    """Season and full-window backtest pull the same number of bars.

    Daily pull sizes cover the natural-year spans used by admission.
    They are fetch windows, not trading-day gates. Crypto hourly stays 800.
    """

    from pulsar.backtest.window import fetch_limit
    from pulsar.sleeves import SHORT_EQUITY_SLEEVE_ID, quote_timeframe

    tf = quote_timeframe(sleeve_id)
    wid = str((window or {}).get("id") or "max")
    if window is not None and wid not in {"", "max"}:
        return int(fetch_limit(tf, window))
    if sleeve_id in {"us_equity", SHORT_EQUITY_SLEEVE_ID}:
        return 2000  # cover 5 natural years of US equity daily bars
    if sleeve_id == "us_future":
        return 1200  # cover 3 natural years of MES daily bars
    return 800


def load_research_bars(
    data_dir: Path | None,
    market: Any,
    symbol: str,
    *,
    sleeve_id: str,
    snapshot_id: str | None = None,
    snapshot_ids: dict[str, str] | None = None,
    conclusion_id: str | None = None,
    window: dict[str, Any] | str | None = None,
    start: str | None = None,
    end: str | None = None,
    bars: list[Bar] | None = None,
) -> dict[str, Any]:
    """One freeze/replay entry for season and backtest.

    Timeframe comes from the sleeve: US equity and futures are daily, crypto spot is hourly.
    Replay checks symbol and timeframe against the snapshot. A later short tape cannot replace it.
    """

    from pulsar.backtest.window import resolve_window, slice_bars
    from pulsar.sleeves import SLEEVE_BY_ID, quote_timeframe

    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    tf = quote_timeframe(sleeve_id)
    venue = str(
        (sleeve.market_id if sleeve else None)
        or getattr(market, "market_id", None)
        or "unknown"
    )
    key = snapshot_feed_key(venue, symbol, tf)
    feed = snapshot_ids if snapshot_ids is not None else {}
    sid = snapshot_id or feed.get(key)
    tape = str(
        getattr(market, "tape_source", None) or getattr(market, "_last_tape", None) or "synthetic"
    )
    if sid:
        packed = freeze_research_bars(
            data_dir,
            symbol=symbol,
            timeframe=tf,
            venue=venue,
            bars=[],
            tape=tape,
            snapshot_id=sid,
            conclusion_id=conclusion_id,
        )
        packed["feed_key"] = key
        packed["timeframe"] = packed.get("timeframe") or tf
        if snapshot_ids is not None and packed.get("snapshot_id"):
            snapshot_ids[key] = str(packed["snapshot_id"])
        return packed

    from pulsar.markets.qualify import qualify_research_bars, read_research_archive

    pulled: list[Bar] = list(bars) if bars is not None else []
    win_id = "max"
    limit_window: dict[str, Any] | None = None
    if isinstance(window, dict):
        win_id = str(window.get("id") or "max")
        limit_window = window
    elif window:
        win_id = str(window)
    fetch_error: str | None = None
    already_qualified = False
    if bars is None:
        archive = read_research_archive(data_dir, venue, symbol, tf)
        if archive.get("state") == "unqualified":
            return _research_load_fail(
                state="unqualified",
                tape=archive.get("tape") or tape,
                timeframe=tf,
                venue=venue,
                symbol=symbol,
                feed_key=key,
                reasons=list(archive.get("reasons") or []),
            )
        if archive.get("state") == "ok":
            limit = research_bar_limit(
                sleeve_id, window=limit_window if win_id not in {"", "max"} else None
            )
            pulled = list(archive["bars"])
            if len(pulled) > limit:
                pulled = pulled[-limit:]
            tape = str(archive.get("tape") or tape)
            already_qualified = True
        elif market is not None:
            limit = research_bar_limit(
                sleeve_id, window=limit_window if win_id not in {"", "max"} else None
            )
            try:
                pulled = list(market.candles(symbol, timeframe=tf, limit=limit) or [])
            except Exception as exc:  # noqa: BLE001
                fetch_error = str(exc)[:180]
                pulled = []
            tape = str(
                getattr(market, "tape_source", None) or getattr(market, "_last_tape", None) or tape
            )
    rows = pulled
    if rows and win_id not in {"", "max"}:
        resolved = resolve_window(
            timeframe=tf,
            bars=rows,
            window=None if win_id == "custom" else win_id,
            start=start,
            end=end,
        )
        if resolved.get("id") != "max":
            rows = slice_bars(rows, resolved["start"], resolved["end"])
    if not rows:
        if fetch_error:
            return _research_load_fail(
                state="fetch_error",
                tape=tape,
                timeframe=tf,
                venue=venue,
                symbol=symbol,
                feed_key=key,
                error=fetch_error,
            )
        return _research_load_fail(
            state="missing",
            tape=tape,
            timeframe=tf,
            venue=venue,
            symbol=symbol,
            feed_key=key,
        )
    if not already_qualified:
        verdict = qualify_research_bars(list(rows), timeframe=tf)
        if not verdict["ok"]:
            return _research_load_fail(
                state="unqualified",
                tape=tape,
                timeframe=tf,
                venue=venue,
                symbol=symbol,
                feed_key=key,
                reasons=list(verdict.get("reasons") or []),
            )
    packed = freeze_research_bars(
        data_dir,
        symbol=symbol,
        timeframe=tf,
        venue=venue,
        bars=rows,
        tape=tape,
        conclusion_id=conclusion_id,
    )
    packed["feed_key"] = key
    packed["timeframe"] = packed.get("timeframe") or tf
    packed["state"] = "ok"
    packed["ok"] = True
    packed["qualified"] = True
    if snapshot_ids is not None and packed.get("snapshot_id"):
        snapshot_ids[key] = str(packed["snapshot_id"])
    return packed


def _research_load_fail(
    *,
    state: str,
    tape: str,
    timeframe: str,
    venue: str,
    symbol: str,
    feed_key: str,
    reasons: list[Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Empty research load. Callers see missing / unqualified / fetch_error."""

    out: dict[str, Any] = {
        "ok": False,
        "state": state,
        "qualified": False if state == "unqualified" else None,
        "bars": [],
        "tape": tape,
        "timeframe": timeframe,
        "venue": venue,
        "symbol": symbol,
        "feed_key": feed_key,
        "reasons": list(reasons or []),
        "snapshot_id": None,
        "wrote_tape": False,
        "frozen": False,
    }
    if error:
        out["error"] = error
    if state == "unqualified":
        out["qualified"] = False
    return out


def _bind_optional(data_dir: Path, snapshot_id: str, conclusion_id: str | None) -> None:
    if not conclusion_id:
        return
    try:
        ResearchSnapshotStore(data_dir).bind(
            snapshot_id,
            conclusion_id=conclusion_id,
            state="in_progress",
        )
    except (KeyError, SnapshotPermissionError, ValueError):
        return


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

    def as_ofs_for(
        self,
        *,
        symbol: str,
        timeframe: str,
        venue: str | None = None,
        skip_prefixes: tuple[str, ...] = ("extend_", "sandbox_"),
    ) -> list[str]:
        """Existing research snapshot cutoffs. Does not rewrite files.

        Incremental-load and sandbox-walk freezes are not a research window.
        """

        wanted = str(symbol)
        tf = str(timeframe)
        market = str(venue) if venue else ""
        out: list[str] = []
        for sid, meta in self._index().items():
            if not str(sid).startswith("snap_"):
                continue
            if str(meta.get("symbol") or "") != wanted:
                continue
            if str(meta.get("timeframe") or "") != tf:
                continue
            if market and str(meta.get("venue") or "") not in {market, ""}:
                continue
            conc = str(meta.get("conclusion_id") or "")
            if skip_prefixes and any(conc.startswith(prefix) for prefix in skip_prefixes):
                continue
            as_of = meta.get("as_of")
            if as_of:
                out.append(str(as_of))
        return out

    def freeze_mining_inputs(
        self,
        *,
        as_of: str,
        primary_snapshot_id: str,
        tape_digests: dict[str, dict[str, Any]],
        factor_ids: list[str],
    ) -> dict[str, Any]:
        snapshot_id = mining_input_identity(
            as_of=as_of,
            primary_snapshot_id=primary_snapshot_id,
            tape_digests=tape_digests,
            factor_ids=list(factor_ids),
        )
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._mining_path(snapshot_id)
        payload = {
            "kind": MINING_INPUT_KIND,
            "snapshot_id": snapshot_id,
            "as_of": str(as_of),
            "primary_snapshot_id": str(primary_snapshot_id),
            "tape_digests": {
                str(key): dict(value)
                for key, value in sorted((tape_digests or {}).items())
                if isinstance(value, dict)
            },
            "factor_ids": [str(item) for item in factor_ids],
            "fetched_n": len(tape_digests or {}),
            "frozen": True,
        }
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        if path.exists():
            self._require_same_bytes(path, encoded)
        else:
            self._create_exclusive(path, encoded)
        created = datetime.now(timezone.utc).isoformat()
        self._touch_index(
            snapshot_id,
            symbol="SPY",
            timeframe="1d",
            venue="ibkr_equity",
            as_of=str(as_of),
            created=created,
        )
        return self.get_mining_inputs(snapshot_id)

    def get_mining_inputs(self, snapshot_id: str) -> dict[str, Any]:
        path = self._mining_path(snapshot_id)
        if not path.is_file():
            raise KeyError(snapshot_id)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("kind") != MINING_INPUT_KIND or not payload.get("frozen"):
            raise SnapshotFrozenError("宽样本输入快照文件损坏")
        meta = self._index().get(snapshot_id) or {}
        return {
            **payload,
            "status": meta.get("status") or "active",
            "bound": bool(meta.get("bound")),
            "published": bool(meta.get("published")),
            "conclusion_id": meta.get("conclusion_id"),
        }

    def _mining_path(self, snapshot_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in snapshot_id)
        return self.root / f"{safe}.json"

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


def freeze_mining_inputs(
    data_dir: Path | None,
    *,
    as_of: str,
    primary_snapshot_id: str,
    tape_digests: dict[str, dict[str, Any]],
    factor_ids: list[str],
) -> dict[str, Any]:
    """Freeze the wide-sample input fingerprint. Replay never rewrites the file.

    Tape bytes stay in the short cache. This file records which bytes were used.
    Changed tapes produce a new id. The old file stays byte-identical.
    """

    if data_dir is None:
        raise ValueError("冻宽样本输入需要 data_dir")
    return ResearchSnapshotStore(data_dir).freeze_mining_inputs(
        as_of=as_of,
        primary_snapshot_id=primary_snapshot_id,
        tape_digests=tape_digests,
        factor_ids=factor_ids,
    )


def assert_mining_tapes_match(frozen: dict[str, Any], current: dict[str, dict[str, Any]]) -> None:
    """Replay the same snapshot only when local daily fingerprints still match."""

    prior = frozen.get("tape_digests") if isinstance(frozen.get("tape_digests"), dict) else {}
    left = {str(key): dict(value) for key, value in prior.items() if isinstance(value, dict)}
    right = {str(key): dict(value) for key, value in (current or {}).items() if isinstance(value, dict)}
    if left != right:
        raise SnapshotMismatchError("本机日线已经变了，不能用旧快照重放。请新建快照。")


def mining_input_identity(
    *,
    as_of: str,
    primary_snapshot_id: str,
    tape_digests: dict[str, dict[str, Any]],
    factor_ids: list[str],
) -> str:
    canonical = {
        "as_of": str(as_of),
        "factor_ids": [str(item) for item in factor_ids],
        "primary_snapshot_id": str(primary_snapshot_id),
        "tape_digests": tape_digests,
    }
    raw = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"msnap_{digest}"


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
