"""Project-shared experiment registry and failure archive.

Records live next to reports in the project data directory. They are
list-searched by strategy, time, and market state. This is not developer
reflux, not one researcher's chat memory, and not a vector store.

Applicability is a description of the conditions around a result. It is
not a permanent ban copied from one stretch of tape.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from pulsar.research.report import ReportStore, _matches, _run_row

SCHEMA = "pulsar.experiment.v1"


class ExperimentStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir) / "experiments"

    def register(self, draft: dict[str, Any]) -> dict[str, Any]:
        record = _record(draft)
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(str(record["experiment_id"]))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return record

    def read(self, experiment_id: str) -> dict[str, Any]:
        path = self._path(experiment_id)
        if not path.is_file():
            raise KeyError(experiment_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def all(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        rows: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("exp_*.json")):
            try:
                rows.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return rows

    def _path(self, experiment_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in experiment_id)
        return self.root / f"{safe}.json"


def register_experiment(data_dir: Path | None, draft: dict[str, Any]) -> dict[str, Any] | None:
    if data_dir is None:
        return None
    return ExperimentStore(Path(data_dir)).register(draft)


def register_from_report(data_dir: Path | None, report: dict[str, Any]) -> dict[str, Any] | None:
    if not report:
        return None
    agent = report.get("agent") or {}
    summary = report.get("summary") or {}
    verdict = report.get("rsi_verdict") or {}
    mining = summary.get("mining") if isinstance(summary.get("mining"), dict) else {}
    applicability = {
        "sleeve_id": report.get("sleeve_id"),
        "market_state": agent.get("market_state") or "unknown",
        "snapshot_id": report.get("snapshot_id"),
        "note": "这一段行情上的观察，不是永久禁令。",
    }
    if mining:
        applicability["mining_source"] = mining.get("source")
        applicability["mining_as_of"] = mining.get("as_of")
        applicability["mining_n"] = mining.get("n")
        applicability["mining_fetched_n"] = mining.get("fetched_n")
        applicability["mining_estimated_n"] = mining.get("estimated_n")
        applicability["mining_skipped_n"] = mining.get("skipped_n")
        applicability["universe_kind"] = mining.get("universe_kind")
    return register_experiment(
        data_dir,
        {
            "source": "report",
            "report_id": report.get("report_id"),
            "strategy_id": report.get("strategy_id"),
            "sleeve_id": report.get("sleeve_id"),
            "snapshot_id": report.get("snapshot_id"),
            "created": report.get("created"),
            "market_state": agent.get("market_state") or "unknown",
            "total_return": summary.get("return"),
            "drawdown": summary.get("drawdown"),
            "win_rate": summary.get("win_rate"),
            "rsi_verdict": verdict.get("verdict"),
            "rsi_label": verdict.get("label"),
            "failure_codes": list(agent.get("failure_codes") or []),
            "applicability": applicability,
        },
    )


def archive_failure(
    db: Any,
    spec: Any,
    sleeve_id: str,
    reason: str,
    *,
    market_state: str | None = None,
    conditions: dict[str, Any] | None = None,
    data_dir: Path | None = None,
) -> None:
    from pulsar.research.failures import record_failure

    record_failure(
        db,
        spec,
        sleeve_id,
        reason,
        market_state=market_state,
        conditions=conditions,
    )
    applicability = dict(conditions or {})
    applicability.setdefault("sleeve_id", sleeve_id)
    if market_state:
        applicability.setdefault("market_state", market_state)
    applicability.setdefault("note", "这一段行情上的失败记录，不是把参数写死。")
    register_experiment(
        data_dir,
        {
            "source": "failure",
            "strategy_id": getattr(spec, "id", None),
            "sleeve_id": sleeve_id,
            "market_state": market_state or "unknown",
            "failure_codes": [reason],
            "kind": getattr(spec, "kind", None),
            "applicability": applicability,
        },
    )


def search_records(
    data_dir: Path | None,
    db: Any | None = None,
    *,
    strategy_id: str | None = None,
    start: str | None = None,
    end: str | None = None,
    market_state: str | None = None,
) -> dict[str, Any]:
    """Shared list search. Reports, experiments, failures, research runs."""

    rows: list[dict[str, Any]] = []
    if data_dir is not None:
        store = ExperimentStore(Path(data_dir))
        rows.extend(_experiment_row(item) for item in store.all())
        reports = ReportStore(Path(data_dir)).search(
            strategy_id=strategy_id,
            start=start,
            end=end,
            market_state=market_state,
            db=db,
        )
        rows.extend(reports.get("rows") or [])
    elif db is not None:
        for item in db.list_research_runs(200):
            rows.append(_run_row(item))
    if db is not None:
        rows.extend(_failure_rows(db))
    kept = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        if not _matches(
            row,
            strategy_id=strategy_id,
            start=start,
            end=end,
            market_state=market_state,
        ):
            continue
        key = (str(row.get("source") or ""), str(row.get("id") or ""))
        if key in seen:
            continue
        seen.add(key)
        kept.append(row)
    kept.sort(key=lambda row: str(row.get("created") or ""))
    return {
        "rows": kept,
        "by_strategy": _group(kept, "strategy_id"),
        "by_market_state": _group(kept, "market_state"),
    }


def _record(draft: dict[str, Any]) -> dict[str, Any]:
    created = str(draft.get("created") or datetime.now(timezone.utc).isoformat())
    applicability = dict(draft.get("applicability") or {})
    if "note" not in applicability:
        applicability["note"] = "这一段行情上的观察，不是永久禁令。"
    return {
        "schema": SCHEMA,
        "experiment_id": str(draft.get("experiment_id") or ("exp_" + uuid4().hex[:12])),
        "source": str(draft.get("source") or "experiment"),
        "report_id": draft.get("report_id"),
        "strategy_id": str(draft.get("strategy_id") or ""),
        "sleeve_id": str(draft.get("sleeve_id") or ""),
        "snapshot_id": draft.get("snapshot_id"),
        "created": created,
        "market_state": str(draft.get("market_state") or "unknown"),
        "total_return": draft.get("total_return"),
        "drawdown": draft.get("drawdown"),
        "win_rate": draft.get("win_rate"),
        "rsi_verdict": draft.get("rsi_verdict"),
        "rsi_label": draft.get("rsi_label"),
        "failure_codes": [str(code) for code in (draft.get("failure_codes") or [])],
        "kind": draft.get("kind"),
        "applicability": applicability,
        "hard_stop": False,
    }


def _experiment_row(item: dict[str, Any]) -> dict[str, Any]:
    applicability = item.get("applicability") if isinstance(item.get("applicability"), dict) else {}
    return {
        "source": str(item.get("source") or "experiment"),
        "id": item.get("experiment_id"),
        "report_id": item.get("report_id"),
        "strategy_id": item.get("strategy_id"),
        "sleeve_id": item.get("sleeve_id"),
        "created": item.get("created"),
        "market_state": item.get("market_state") or "unknown",
        "total_return": item.get("total_return"),
        "drawdown": item.get("drawdown"),
        "win_rate": item.get("win_rate"),
        "failure_codes": list(item.get("failure_codes") or []),
        "rsi_verdict": item.get("rsi_verdict"),
        "rsi_label": item.get("rsi_label"),
        "applicability": applicability,
        "kind": item.get("kind"),
        "mining_source": applicability.get("mining_source"),
        "mining_as_of": applicability.get("mining_as_of"),
        "mining_n": applicability.get("mining_n"),
        "mining_fetched_n": applicability.get("mining_fetched_n"),
        "mining_estimated_n": applicability.get("mining_estimated_n"),
        "mining_skipped_n": applicability.get("mining_skipped_n"),
        "universe_kind": applicability.get("universe_kind"),
    }


def _failure_rows(db: Any) -> list[dict[str, Any]]:
    if not hasattr(db, "search_failure_memories"):
        return []
    rows = []
    for item in db.search_failure_memories(limit=400):
        conditions = item.get("conditions")
        if isinstance(conditions, str) and conditions:
            try:
                conditions = json.loads(conditions)
            except json.JSONDecodeError:
                conditions = {}
        if not isinstance(conditions, dict):
            conditions = {}
        rows.append(
            {
                "source": "failure",
                "id": item.get("id"),
                "strategy_id": item.get("factor_id"),
                "sleeve_id": item.get("sleeve_id"),
                "created": item.get("created"),
                "market_state": item.get("market_state") or conditions.get("market_state") or "unknown",
                "failure_codes": [str(item.get("reason") or "")],
                "kind": item.get("kind"),
                "applicability": conditions,
            }
        )
    return rows


def _group(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = str(row.get(key) or "unknown")
        bucket = groups.setdefault(name, {"n": 0})
        bucket["n"] += 1
    return groups
