"""Session notes and heavy failures → a developer-side patch draft.

This is not the product diary or handoff. Pulse users never see these
files. A person on the development side must mark the draft reviewed
before it can be committed.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

DRAFT_HEADER = "reviewed"
HIGH_REASON_WEIGHT = {
    "kin_of_failed_horse": 5.0,
    "did_not_beat_incumbent": 4.0,
    "holdout_did_not_beat_incumbent": 4.0,
    "walk_forward_majority_failed": 4.0,
    "did_not_beat_rsi14_baseline": 3.0,
    "holdout_did_not_beat_baseline": 3.0,
    "drawdown_too_high": 3.0,
    "turnover_too_high": 2.5,
}
HIGH_WEIGHT_FLOOR = 3.0


class RefluxReviewError(PermissionError):
    """Handoff draft is not reviewed. Do not commit it."""


def reflux_root(data_dir: Path) -> Path:
    return Path(data_dir) / "dev" / "reflux"


def diary_path(data_dir: Path) -> Path:
    """Session notes for the reflux script. Not docs/pm-log/DIARY.md."""

    return reflux_root(data_dir) / "notes.jsonl"


def drafts_dir(data_dir: Path) -> Path:
    return reflux_root(data_dir) / "drafts"


def append_diary_note(
    data_dir: Path,
    *,
    session_id: str,
    title: str,
    summary: str,
    kind: str,
) -> dict[str, Any]:
    """Write a session digest for developers. Not shown in Pulse. Not the product diary."""

    text = " ".join(str(summary or "").split())
    if not text:
        return {}
    root = reflux_root(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    existing = list_diary_notes(data_dir, session_id=session_id)
    if existing and str(existing[-1].get("summary") or "") == text and existing[-1].get("kind") == kind:
        return existing[-1]
    entry = {
        "id": "dn_" + uuid4().hex[:12],
        "session_id": session_id,
        "title": (title or "会话要点")[:80],
        "summary": text[:4000],
        "kind": kind,
        "created": datetime.now(timezone.utc).isoformat(),
    }
    path = diary_path(data_dir)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def list_diary_notes(data_dir: Path, *, session_id: str | None = None) -> list[dict[str, Any]]:
    path = diary_path(data_dir)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict):
            continue
        if session_id and str(item.get("session_id") or "") != session_id:
            continue
        rows.append(item)
    return rows


def failure_weight(row: dict[str, Any], counts: Counter[tuple[Any, Any]]) -> float:
    reason = str(row.get("reason") or "")
    score = 1.0
    for code, pts in HIGH_REASON_WEIGHT.items():
        if code in reason:
            score = max(score, pts)
    repeats = int(counts.get((row.get("factor_id"), reason), 1))
    score += min(max(repeats - 1, 0), 3)
    if str(row.get("why") or "").strip():
        score += 0.5
    return score


def high_weight_failures(db: Any, *, limit: int = 20) -> list[dict[str, Any]]:
    rows = db.fetchall(
        """SELECT id, factor_id, sleeve_id, title, reason, kind, family, params, why, created
           FROM memories ORDER BY id DESC LIMIT 200"""
    )
    counts: Counter[tuple[Any, Any]] = Counter((row.get("factor_id"), row.get("reason")) for row in rows)
    ranked = sorted(rows, key=lambda row: failure_weight(row, counts), reverse=True)
    out: list[dict[str, Any]] = []
    for row in ranked:
        item = dict(row)
        item["weight"] = failure_weight(row, counts)
        if item["weight"] < HIGH_WEIGHT_FLOOR:
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def write_handoff_draft(
    data_dir: Path,
    *,
    notes: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    session_ids: list[str] | None = None,
) -> Path:
    drafts_dir(data_dir).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = drafts_dir(data_dir) / f"draft-{stamp}.md"
    sessions = session_ids or sorted({str(row.get("session_id") or "") for row in notes if row.get("session_id")})
    body = _render_draft(notes, failures, sessions)
    path.write_text(body, encoding="utf-8")
    return path


def reflux_session(
    data_dir: Path,
    db: Any,
    *,
    session_id: str,
    title: str,
    summary: str,
) -> dict[str, Any]:
    note = append_diary_note(
        data_dir,
        session_id=session_id,
        title=title or "会话结束",
        summary=summary,
        kind="session_end",
    )
    notes = list_diary_notes(data_dir, session_id=session_id)
    failures = high_weight_failures(db)
    path = write_handoff_draft(data_dir, notes=notes, failures=failures, session_ids=[session_id])
    return {"note": note, "draft": str(path), "reviewed": False, "failures": len(failures)}


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        meta[key.strip()] = value.strip()
    return meta, match.group(2)


def is_reviewed(path: Path) -> bool:
    if not path.is_file():
        return False
    meta, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
    return str(meta.get(DRAFT_HEADER) or "").lower() in {"true", "yes", "1"}


def mark_reviewed(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(path)
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    meta[DRAFT_HEADER] = "true"
    meta["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(_with_frontmatter(meta, body), encoding="utf-8")
    return path


def assert_reviewed_for_commit(path: Path) -> None:
    if not is_reviewed(path):
        raise RefluxReviewError("开发侧回流草稿未经人审，不能提交")


def _render_draft(
    notes: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    session_ids: list[str],
) -> str:
    meta = {
        DRAFT_HEADER: "false",
        "source": "reflux",
        "created": datetime.now(timezone.utc).isoformat(),
        "sessions": ",".join(item for item in session_ids if item),
        "audience": "developer",
    }
    lines = [
        "# 开发侧回流草稿",
        "",
        "只给开发侧人审。不是产品交接文档，也不是给脉冲用户看的日记。",
        "不要把这份文件放进 docs/pm-log，也不要给最终用户看。未经人审不能提交。",
        "",
        "## 本轮会话要点",
        "",
    ]
    if notes:
        for row in notes:
            lines.append(f"- {row.get('title') or '要点'}：{row.get('summary')}")
    else:
        lines.append("（这一轮还没有新的会话要点。）")
    lines.extend(["", "## 失败表里份量重的条目", ""])
    if failures:
        from pulsar.research.archive import reason_label

        for row in failures:
            why = str(row.get("why") or reason_label(str(row.get("reason") or "")) or row.get("reason") or "")
            lines.append(
                f"- {row.get('title') or row.get('factor_id')} / {row.get('factor_id')} / {row.get('sleeve_id')}："
                f"{why}（份量 {row.get('weight')}）"
            )
    else:
        lines.append("（失败表里没有份量够重的条目。）")
    lines.extend(
        [
            "",
            "## 人审后可抄的句子",
            "",
            "人看过之后，把仍成立的要点手工抄进开发侧交接。不要打开主网。不要自动改产品日记。",
            "",
        ]
    )
    return _with_frontmatter(meta, "\n".join(lines))


def _with_frontmatter(meta: dict[str, str], body: str) -> str:
    lines = ["---"]
    for key, value in meta.items():
        lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    return "\n".join(lines) + body.lstrip("\n")
