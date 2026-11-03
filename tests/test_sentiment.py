from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.markets.sentiment import (
    compact_notes,
    fetch_sentiment,
    parse_fear_greed,
    parse_funding,
    parse_long_short,
    parse_rss_titles,
)
from pulsar.recursive_self_improvement.evolve import diagnose
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, **extra)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _snapshot() -> dict:
    return {
        "ok": True,
        "ready": True,
        "items": [
            {
                "id": "fear_greed",
                "ok": True,
                "label": "加密恐惧贪婪",
                "source": "alternative.me",
                "value": 28,
                "value_txt": "28",
                "classification": "Fear",
            },
            {"id": "funding", "ok": False, "label": "funding", "error": "timeout"},
        ],
        "note": "舆情（只作笔记，不是可晋升因子族）：加密恐惧贪婪 28 (Fear)",
        "factor_family": None,
    }


def test_parsers_and_notes_never_invent():
    fg = parse_fear_greed({"data": [{"value": "72", "value_classification": "Greed"}]})
    assert fg["ok"] is True
    assert fg["value"] == 72
    assert fg["classification"] == "Greed"
    fund = parse_funding({"lastFundingRate": "0.0001"})
    assert fund["ok"] is True
    assert abs(fund["value"] - 0.0001) < 1e-12
    ls = parse_long_short([{"longShortRatio": "1.25"}])
    assert ls["value"] == 1.25
    titles = parse_rss_titles(
        "<rss><channel><item><title>One</title></item><item><title>Two</title></item></channel></rss>"
    )
    assert titles == ["One", "Two"]
    note = compact_notes(_snapshot())
    assert "恐惧贪婪" in note
    assert "只作笔记" in note
    assert "timeout" not in note
    assert compact_notes({"items": [{"ok": False, "error": "nope"}]}) == ""


def test_fetch_failure_does_not_invent(monkeypatch):
    def boom(_timeout: float):
        raise ValueError("unreachable")

    monkeypatch.setattr("pulsar.markets.sentiment._fear_greed", boom)
    monkeypatch.setattr("pulsar.markets.sentiment._funding", boom)
    monkeypatch.setattr("pulsar.markets.sentiment._long_short", boom)
    monkeypatch.setattr("pulsar.markets.sentiment._headlines", boom)
    out = fetch_sentiment(timeout=0.1)
    assert out["ok"] is False
    assert out["ready"] is False
    assert out["factor_family"] is None
    assert all(row.get("ok") is False for row in out["items"])
    assert all("value" not in row for row in out["items"])
    assert "不编造" in (out.get("note") or "")


def test_diagnose_sentiment_feed_then_ready():
    base = dict(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[{"lesson": "LESSON:did:glue_watch_to_research"}],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
    )
    missing = diagnose(**base)
    assert missing["bottleneck"]["id"] == "sentiment_feed"
    assert missing["sentiment_ready"] is False
    assert any("舆情" in gap for gap in missing["gaps"])
    ready = diagnose(**base, sentiment_ready=True)
    assert ready["bottleneck"]["id"] != "sentiment_feed"
    assert ready["sentiment_ready"] is True
    assert not any("舆情" in gap for gap in ready["gaps"])


def test_disabled_board_does_not_fetch(tmp_path: Path, monkeypatch):
    called = {"n": 0}

    def boom():
        called["n"] += 1
        raise AssertionError("must not fetch")

    monkeypatch.setattr("pulsar.runtime.fetch_sentiment", boom)
    rt = _runtime(tmp_path, pulsar_sentiment=False)
    board = rt.sentiment_board()
    assert board["ok"] is False
    assert board.get("reason") == "disabled"
    assert called["n"] == 0
    ov = rt.overview()
    assert ov["sentiment"]["ok"] is False
    assert called["n"] == 0


def test_mocked_fetch_writes_workbench(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("pulsar.runtime.fetch_sentiment", _snapshot)
    rt = _runtime(tmp_path, pulsar_sentiment=True)
    board = rt.sentiment_board(force=True)
    assert board["ok"] is True
    stored = rt.db.latest_sentiment()
    assert stored and stored["ok"] is True
    assert stored["factor_family"] is None
    kwargs = rt._self_improve_diagnose_kwargs(("crypto_spot",), force_tape=False)
    assert kwargs["sentiment_ready"] is True
    diag = diagnose(**kwargs)
    assert not any("舆情" in gap for gap in diag["gaps"])
    prompt = rt.researcher.prompt_block(
        rt.get_harness("crypto_spot"),
        [],
        [],
        compact_notes(stored),
    )
    assert "只作笔记" in prompt
    assert "恐惧贪婪" in prompt
    client = TestClient(create_app(rt))
    sent = client.get("/v1/sentiment").json()
    assert sent["ok"] is True
    assert sent["factor_family"] is None


def test_self_improve_step_lands_feed(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("pulsar.runtime.fetch_sentiment", _snapshot)
    rt = _runtime(tmp_path, pulsar_sentiment=True)
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["briefing", "watchlist"])
    assert out["ok"] is True
    step = next(row for row in out["briefing"]["steps"] if row["id"] == "sentiment")
    assert step["status"] == "done"
    assert rt.db.latest_sentiment()["ok"] is True
    lessons = " ".join(row.get("lesson") or "" for row in rt.db.list_self_improve_lessons(20))
    assert "LESSON:did:sentiment_feed" in lessons
