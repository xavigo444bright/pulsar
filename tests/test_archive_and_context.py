import json
from pathlib import Path

from pulsar.agents.compress import dumps_for_prompt, fit_live_messages, fold_history, parse_summary
from pulsar.agents.pulse import _compact
from pulsar.config import Settings
from pulsar.research.archive import memories_for_research
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra: object):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_older_factor_failure_outranks_newer_other_factors(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.remember_failure(
        "RSI拐头 / crypto_spot",
        "holdout_did_not_beat_baseline",
        "rsi14_slope",
        "crypto_spot",
    )
    for i in range(30):
        rt.db.remember_failure(f"放量 {i}", "turnover_too_high", "rsi_vol", "crypto_spot")
    rows = memories_for_research(rt.db, "crypto_spot", 5, ["rsi14_slope"])
    assert rows[0]["retrieved"] is True
    assert rows[0]["reason"] == "holdout_did_not_beat_baseline"
    assert "turnover_too_high" in {row["reason"] for row in rows[1:]}


def test_research_prompt_reads_the_matching_failure(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.db.remember_failure(
        "RSI拐头 / crypto_spot",
        "holdout_did_not_beat_baseline",
        "rsi14_slope",
        "crypto_spot",
    )
    for i in range(30):
        rt.db.remember_failure(f"放量 {i}", "turnover_too_high", "rsi_vol", "crypto_spot")
    result = rt.research(asteroid_id="ast_rsi14_slope_crypto_spot", place_fills=False)
    prompt = result[0]["detail"]["prompt"]
    assert "时段留出未击败 RSI(14)" in prompt
    assert "Retrieved failures" in prompt


def test_search_archive_returns_cards_without_the_walk_packet(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.ensure_seed_asteroids()
    rt.db.remember_failure(
        "RSI拐头 / crypto_spot",
        "holdout_did_not_beat_baseline",
        "rsi14_slope",
        "crypto_spot",
    )
    rt.db.add_asteroid_backtest(
        "bt_packet",
        aid,
        "crypto_spot",
        ["rsi14_slope"],
        "conservative",
        {
            "sharpe": 0.2,
            "excess_sharpe": -0.4,
            "symbol": "BTCUSDT",
            "window_label": "1y",
            "packet": {"schema": "pulsar.backtest.v1", "equity": list(range(800))},
            "monthly_returns": [0.01] * 36,
            "fold_rows": [{"equity": list(range(40))}],
        },
        ["holdout_did_not_beat_baseline"],
        False,
    )
    found = rt.search_archive(asteroid_id=aid, reason="时段留出未击败 RSI(14)")
    blob = json.dumps(found, ensure_ascii=False)
    assert found["ok"] is True
    assert found["failures"][0]["reasons_zh"] == ["时段留出未击败 RSI(14)"]
    assert found["walks"][0]["id"] == "bt_packet"
    assert found["walks"][0]["sharpe"] == 0.2
    assert "pulsar.backtest.v1" not in blob
    assert "monthly_returns" not in blob
    assert "fold_rows" not in blob
    packed = _compact(rt.db.get_asteroid_backtest("bt_packet"))
    assert "pulsar.backtest.v1" not in packed
    assert "monthly_returns" not in packed
    assert "0.2" in packed


def test_prompt_dump_strips_walk_packet():
    text = dumps_for_prompt(
        {
            "metrics": {
                "sharpe": 0.2,
                "packet": {"schema": "pulsar.backtest.v1", "equity": list(range(500))},
                "monthly_returns": [0.01] * 40,
                "reasons": ["holdout_did_not_beat_baseline"],
            }
        }
    )
    assert "pulsar.backtest.v1" not in text
    assert "monthly_returns" not in text
    assert "走步整包未放入提示" in text
    assert "0.2" in text


def test_short_history_stays_verbatim():
    messages = [
        {
            "id": i + 1,
            "role": "user" if i % 2 == 0 else "assistant",
            "content": "先核对 ast_rsi14_slope_crypto_spot" if i == 0 else f"第{i}句",
        }
        for i in range(40)
    ]
    summary, until, recent = fold_history(messages, "", 0)
    assert summary == ""
    assert until == 0
    assert len(recent) == 40
    assert recent[0]["content"].startswith("先核对")


def test_history_folds_only_past_the_safety_valve():
    messages = []
    for i in range(20):
        messages.append(
            {
                "id": i + 1,
                "role": "user" if i % 2 == 0 else "assistant",
                "content": "先核对 ast_rsi14_slope_crypto_spot" if i == 0 else f"第{i}句 拒绝",
                "tool": "search_archive" if i == 1 else None,
            }
        )
    summary, until, recent = fold_history(messages, "", 0, budget_chars=90)
    assert 0 < len(recent) < 20
    assert recent[-1]["id"] == 20
    assert until < 20
    parsed = parse_summary(summary)
    assert "ast_rsi14_slope_crypto_spot" in parsed["意图"]
    assert "search_archive" in parsed["工具"]
    more = recent + [
        {"id": 21, "role": "user", "content": "接着看下一颗" * 8},
        {"id": 22, "role": "assistant", "content": "好"},
    ]
    summary2, until2, recent2 = fold_history(more, summary, until, budget_chars=90)
    assert until2 >= until
    assert "ast_rsi14_slope_crypto_spot" in parse_summary(summary2)["意图"]
    assert recent2[-1]["id"] == 22
    assert len(recent2) < len(more)


def test_long_note_stays_until_the_call_would_overflow():
    note = "假设仍然成立。" * 400
    full = dumps_for_prompt({"note": note})
    assert note in full
    assert "安全阀" not in full
    shrunk = dumps_for_prompt({"note": note}, limit=800)
    assert "安全阀" in shrunk
    assert len(shrunk) <= 800


def test_older_tool_payload_yields_when_the_live_call_overflows():
    messages = [
        {"role": "system", "content": "系统"},
        {"role": "user", "content": "问"},
        {"role": "tool", "tool_call_id": "1", "content": "甲" * 120},
        {"role": "tool", "tool_call_id": "2", "content": "乙" * 120},
    ]
    fit_live_messages(messages, 200)
    assert "已让出上下文" in messages[2]["content"]
    assert messages[3]["content"].startswith("乙")


def test_rule_chat_search_and_session_summary(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.db.remember_failure(
        "RSI拐头 / crypto_spot",
        "holdout_did_not_beat_baseline",
        "rsi14_slope",
        "crypto_spot",
    )
    session = rt.create_session()["session"]
    sid = session["id"]
    for i in range(20):
        role = "user" if i % 2 == 0 else "assistant"
        content = "先核对 ast_rsi14_slope_crypto_spot" if i == 0 else f"第{i}句"
        tool = "backtest_asteroid" if i == 1 else None
        rt.db.add_chat_message(sid, role, content, tool=tool)
    found = rt.handle_chat("检索失败原因：时段留出未击败 RSI(14)", asteroid_id=aid, session_id=sid)
    assert found["tool"] == "search_archive"
    assert "时段留出未击败 RSI(14)" in found["reply"]
    assert "pulsar.backtest.v1" not in json.dumps(found["data"], ensure_ascii=False)
    row = rt.db.get_chat_session(sid)
    assert not (row.get("summary") or "").strip()
    assert int(row.get("summary_until") or 0) == 0


def test_extreme_session_folds_the_oldest_turns(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_context_chars=360)
    session = rt.create_session()["session"]
    sid = session["id"]
    for i in range(12):
        role = "user" if i % 2 == 0 else "assistant"
        content = "先核对 ast_rsi14_slope_crypto_spot" if i == 0 else ("甲" * 80)
        rt.db.add_chat_message(sid, role, content, tool="backtest_asteroid" if i == 1 else None)
    rt.handle_chat("总览", session_id=sid)
    row = rt.db.get_chat_session(sid)
    assert "先核对 ast_rsi14_slope_crypto_spot" in (row.get("summary") or "")
    assert int(row.get("summary_until") or 0) >= 1
    rt.handle_chat("再看一眼", session_id=sid)
    again = rt.db.get_chat_session(sid)
    assert "先核对 ast_rsi14_slope_crypto_spot" in (again.get("summary") or "")
    assert int(again.get("summary_until") or 0) >= int(row.get("summary_until") or 0)
