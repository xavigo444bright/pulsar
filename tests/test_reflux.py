import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pulsar.api.app import create_app
from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.dev.reflux import (
    RefluxReviewError,
    append_diary_note,
    assert_reviewed_for_commit,
    diary_path,
    high_weight_failures,
    is_reviewed,
    list_diary_notes,
    mark_reviewed,
    reflux_root,
    reflux_session,
    write_handoff_draft,
)
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_context_chars=360,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_context_fold_writes_diary_without_waiting(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session()["session"]["id"]
    for i in range(12):
        role = "user" if i % 2 == 0 else "assistant"
        content = "先核对 ast_rsi14_mr_crypto_spot" if i == 0 else ("甲" * 80)
        rt.db.add_chat_message(sid, role, content)
    rt.handle_chat("总览", session_id=sid)
    notes = list_diary_notes(tmp_path, session_id=sid)
    assert notes
    kinds = {row["kind"] for row in notes}
    assert "context_fold" in kinds or "context_pressure" in kinds
    assert any("先核对 ast_rsi14_mr_crypto_spot" in str(row.get("summary") or "") for row in notes)
    assert diary_path(tmp_path) == reflux_root(tmp_path) / "notes.jsonl"
    assert diary_path(tmp_path).is_file()
    assert not (tmp_path / "diary.md").exists()
    assert not (tmp_path / "pm-log").exists()
    assert not (tmp_path / "docs" / "pm-log").exists()


def test_session_end_builds_unreviewed_handoff_draft(tmp_path: Path):
    rt = _runtime(tmp_path)
    sid = rt.create_session(title="今晚对照")["session"]["id"]
    rt.db.add_chat_message(sid, "user", "对照现在最好的那一匹")
    rt.db.add_chat_message(sid, "assistant", "种子冠军还在。")
    rt.db.remember_failure(
        "拐头",
        "kin_of_failed_horse",
        "rsi14_slope",
        "crypto_spot",
        why="和已经失败的太像，不要再试。",
    )
    rt.db.remember_failure("拐头", "kin_of_failed_horse", "rsi14_slope", "crypto_spot")
    ended = rt.end_session(sid)
    assert ended["ok"] is True
    draft = Path(ended["reflux"]["draft"])
    assert draft.is_file()
    assert draft.parent == reflux_root(tmp_path) / "drafts"
    assert draft.name.startswith("draft-")
    text = draft.read_text(encoding="utf-8")
    assert "reviewed: false" in text
    assert "对照现在最好的那一匹" in text or "今晚对照" in text
    assert "份量" in text
    assert "docs/pm-log" in text
    assert is_reviewed(draft) is False
    with pytest.raises(RefluxReviewError, match="人审"):
        assert_reviewed_for_commit(draft)
    mark_reviewed(draft)
    assert_reviewed_for_commit(draft)
    deleted = rt.delete_session(sid)
    assert deleted["ok"] is True
    assert "reflux" not in deleted
    assert rt.db.get_chat_session(sid) is None


def test_reflux_draft_lists_high_weight_failures(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.remember_failure("轻的", "insufficient_bars", "rsi2_mr", "crypto_spot")
    rt.db.remember_failure(
        "重的",
        "did_not_beat_incumbent",
        "macd_12269",
        "crypto_spot",
        why="没赢过现在最好的。",
    )
    heavy = high_weight_failures(rt.db)
    assert any(row["factor_id"] == "macd_12269" for row in heavy)
    assert all(row["weight"] >= 3 for row in heavy)
    append_diary_note(
        tmp_path,
        session_id="ses_x",
        title="要点",
        summary="下一轮继续对照现任冠军。",
        kind="session_end",
    )
    path = write_handoff_draft(
        tmp_path,
        notes=list_diary_notes(tmp_path),
        failures=heavy,
        session_ids=["ses_x"],
    )
    body = path.read_text(encoding="utf-8")
    assert "下一轮继续对照现任冠军" in body
    assert "没赢过现在最好的" in body
    assert "macd_12269" in body
    assert "不是产品交接文档" in body
    assert not (tmp_path / "diary.md").exists()
    reflux_session(
        tmp_path,
        rt.db,
        session_id="ses_x",
        title="再记一笔",
        summary="会话结束。",
    )
    assert list_diary_notes(tmp_path, session_id="ses_x")


def test_delete_session_api_does_not_show_reflux_files(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    sid = rt.create_session(title="今晚对照")["session"]["id"]
    rt.db.add_chat_message(sid, "user", "对照现在最好的那一匹")
    res = client.delete(f"/v1/sessions/{sid}")
    assert res.status_code == 200
    blob = json.dumps(res.json())
    assert "reflux" not in blob
    assert "draft-" not in blob
    assert "dev/reflux" not in blob
    assert list_diary_notes(tmp_path, session_id=sid)
    drafts = list((reflux_root(tmp_path) / "drafts").glob("draft-*.md"))
    assert drafts
    assert not (tmp_path / "pm-log").exists()
    assert not (tmp_path / "diary.md").exists()


def test_reflux_cli_is_hidden_from_default_help():
    runner = CliRunner()
    help_text = runner.invoke(cli_app, ["--help"]).stdout
    assert "serve" in help_text
    assert "reflux" not in help_text
    hidden = runner.invoke(cli_app, ["reflux", "--help"])
    assert hidden.exit_code == 0
    assert "developer" in hidden.stdout.lower() or "开发" in hidden.stdout
