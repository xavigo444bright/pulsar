from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import LIVE_CONFIRM_PHRASE, Settings
from pulsar.mcp_server import mcp_call
from pulsar.recursive_self_improvement import ABSOLUTE_DENY, DEFAULT_SCOPES, sanitize_scopes
from pulsar.recursive_self_improvement.stage import expected_met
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


def test_expected_met_ignores_noop_harness():
    assert (
        expected_met(
            {
                "harness": [{"kept": True, "holdout_before": 1.0, "holdout_after": 1.0}],
                "backtests": [],
                "trade": {},
            }
        )
        is False
    )
    assert (
        expected_met(
            {
                "harness": [{"kept": True, "holdout_before": 1.0, "holdout_after": 1.2}],
                "backtests": [],
                "trade": {},
            }
        )
        is True
    )


def test_sanitize_strips_absolute_gates():
    granted, denied = sanitize_scopes(
        ["research", "disable_kill", "raise_limits", "divert_funds", "enable_live", "paper_trade", "not_a_scope"]
    )
    assert granted == ["research", "paper_trade"]
    assert "disable_kill" in denied
    assert "enable_live" in denied
    assert "not_a_scope" in denied
    for name in ABSOLUTE_DENY:
        _, blocked = sanitize_scopes([name])
        assert name in blocked


def test_propose_quotes_resources_and_does_not_trade(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    live_before = rt.settings.live_enabled()
    out = rt.propose_self_improve(mode="thrifty")
    assert out["ok"] is True
    stage = out["stage"]
    assert stage["status"] == "proposed"
    assert stage["id"].startswith("sis_")
    assert "收益" in stage["goal"]
    assert "paper_trade" in stage["requested_scopes"]
    assert "live_trade" not in stage["requested_scopes"]
    assert stage["resources"]["max_rounds"] >= 1
    assert any("舆情" in gap for gap in (stage["inventory"]["gaps"] or []))
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert rt.settings.live_enabled() is live_before is False
    ov = rt.overview()
    assert ov["self_improve"]["stage"]["id"] == stage["id"]
    assert ov["kill"]["tripped"] is False


def test_run_without_grant_fails(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_self_improve()
    stage_id = proposed["stage"]["id"]
    out = rt.run_self_improve(stage_id)
    assert out["ok"] is False
    assert out["reason"] == "not_granted"
    assert rt.db.get_self_improve_stage(stage_id)["status"] == "proposed"
    assert rt.db.fetchall("SELECT id FROM orders") == []


def test_grant_denies_absolute_and_does_not_enable_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    kill_before = rt._kill_public()
    limits_before = rt.overview()["limits"]
    stage_id = rt.propose_self_improve()["stage"]["id"]
    out = rt.grant_self_improve(
        stage_id,
        ["paper_trade", "briefing", "disable_kill", "enable_live", "divert_funds", "live_trade"],
    )
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False
    granted = out["stage"]["granted_scopes"]
    denied = out["stage"]["denied_scopes"]
    assert "paper_trade" in granted
    assert "live_trade" in denied
    assert "disable_kill" in denied
    assert "enable_live" in denied
    assert rt._kill_public()["tripped"] == kill_before["tripped"]
    assert rt.overview()["limits"] == limits_before


def test_grant_without_paper_trade_leaves_orders(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    stage_id = rt.propose_self_improve()["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["watchlist", "briefing", "research"])
    assert out["ok"] is True
    briefing = out["briefing"]
    assert briefing["trade"]["fills_delta"] == 0
    assert briefing["live_opened_by_loop"] is False
    assert briefing["live_enabled_after"] is False
    assert any(step["id"] == "research" and step["status"] == "done" for step in briefing["steps"])
    assert any(step["id"] == "sentiment" and step["status"] == "skipped" for step in briefing["steps"])
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert rt.settings.live_enabled() is False


def test_grant_paper_trade_may_fill_but_never_opens_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    live_before = rt.settings.live_enabled()
    stage_id = rt.propose_self_improve()["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["research", "paper_trade", "briefing"])
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is live_before is False
    assert out["briefing"]["trade"]["live_used"] is False
    public = rt.self_improve_public(stage_id)
    assert public["stage"]["status"] == "done"
    assert public["stage"]["briefing"]["goal"]


def test_wake_chat_proposes_grant_chat_runs(tmp_path: Path):
    rt = _runtime(tmp_path)
    wake = rt.handle_chat("唤醒递归自我改进")
    assert wake["tool"] == "propose_self_improve"
    assert "准许开工" in wake["reply"]
    stage = wake["data"]["stage"]
    granted = rt.grant_and_run_self_improve(stage["id"], ["briefing", "watchlist"])
    assert granted["ok"] is True
    brief = rt.handle_chat("阶段简报")
    assert brief["tool"] == "self_improve_briefing"
    assert "简报" in brief["reply"] or "阶段" in brief["reply"]


def test_api_and_mcp_surface(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert home.status_code == 200
    assert "唤醒递归自我改进" in home.text
    assert "self-improve-dialog" in home.text
    assert "准许开工" in home.text
    assert "self-improve-steps" in home.text
    assert "self-improve-plan" in home.text
    assert "tape-sentiment" in home.text
    assert "舆情 · 笔记" in home.text
    assert "/v1/self-improve" in home.text
    assert "/start" in home.text
    proposed = client.post("/v1/self-improve", json={"mode": "thrifty"}).json()
    assert proposed["ok"] is True
    stage_id = proposed["stage"]["id"]
    listed = client.get("/v1/self-improve").json()
    assert listed["stage"]["id"] == stage_id
    refused = client.post(f"/v1/self-improve/{stage_id}/run")
    assert refused.status_code == 400
    started = client.post(
        f"/v1/self-improve/{stage_id}/start",
        json={"scopes": ["briefing", "watchlist"]},
    ).json()
    assert started["ok"] is True
    assert started["briefing"]["live_opened_by_loop"] is False
    ov = client.get("/v1/overview").json()
    assert ov["live_enabled"] is False
    assert ov["self_improve"]["stage"]["status"] == "done"
    man = client.get("/mcp/manifest").json()
    names = {row["name"] for row in man["tools"]}
    assert "propose_self_improve" in names
    assert "self_improve_briefing" in names
    assert "grant_self_improve" not in names
    mcp = mcp_call(rt, "propose_self_improve", {"mode": "thrifty"})
    assert mcp["ok"] is True
    assert mcp["stage"]["status"] == "proposed"
    assert mcp["stage"]["id"] != stage_id
    try:
        mcp_call(rt, "grant_self_improve", {"stage_id": stage_id})
        raise AssertionError("mcp must not grant")
    except KeyError:
        pass


def test_live_already_on_still_cannot_be_opened_by_loop(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_live=True, pulsar_live_confirm=LIVE_CONFIRM_PHRASE)
    assert rt.settings.live_enabled() is True
    proposed = rt.propose_self_improve()
    assert "live_trade" not in proposed["stage"]["requested_scopes"]
    out = rt.grant_and_run_self_improve(proposed["stage"]["id"], ["briefing", "live_trade"])
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is True
    assert out["briefing"]["trade"]["live_used"] is False
    assert "live_trade" not in (out["stage"]["granted_scopes"] or [])
    assert "live_trade" in (out["stage"]["denied_scopes"] or [])


def test_default_scopes_omit_live():
    from pulsar.recursive_self_improvement import GRANTABLE
    assert "live_trade" not in DEFAULT_SCOPES
    assert "live_trade" not in GRANTABLE
    assert "paper_trade" in DEFAULT_SCOPES


def test_run_picks_sleeve_symbols_and_backtests_mix(tmp_path: Path):
    rt = _runtime(tmp_path)
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id)
    assert out["ok"] is True
    briefing = out["briefing"]
    pick = next(step for step in briefing["steps"] if step["id"] == "pick")
    assert "BTCUSDT" in pick["symbols"]
    assert "AAPL" not in pick["symbols"]
    indicators = next(step for step in briefing["steps"] if step["id"] == "indicators")
    assert "rsi14_mr" in (indicators.get("factors") or [])
    mix = next(step for step in briefing["steps"] if step["id"] == "multifactor")
    assert mix["status"] == "done"
    assert any(str(aid).startswith("ast_mix_") for aid in (mix.get("asteroid_ids") or []))
    backtests = briefing["backtests"]
    assert any(str(row.get("asteroid_id") or "").startswith("ast_rsi14_mr") for row in backtests)
    assert any(row.get("mix") for row in backtests)
    assert out["stage"]["status"] == "done"
    assert out["live_opened_by_loop"] is False
    public = rt.self_improve_public(stage_id)
    assert public["stage"]["briefing"]["steps"]
    assert briefing["bottleneck"]["id"]
    assert briefing["memory_written"] is True
    assert any(step["id"] == "diagnose" and step["status"] == "done" for step in briefing["steps"])
    assert any(step["id"] == "remember" and step["status"] == "done" for step in briefing["steps"])
    spec = rt.get_harness("crypto_spot")
    assert spec.memory_topk == 20
    assert spec.notes
    assert rt.db.list_self_improve_lessons(4)
    nxt = rt.propose_self_improve()
    diag = (nxt["stage"]["inventory"] or {}).get("diagnosis") or {}
    assert (diag.get("read_lessons") or 0) >= 1
    assert (briefing.get("next_bottleneck") or {}).get("id")
    assert (briefing.get("next_bottleneck") or {}).get("id") != briefing["bottleneck"]["id"]
    assert (diag.get("bottleneck") or {}).get("id") == briefing["next_bottleneck"]["id"]


def test_diagnose_names_glue_then_moves_bottleneck():
    from pulsar.recursive_self_improvement.evolve import diagnose

    first = diagnose(
        sleeves=("crypto_spot", "us_equity"),
        sleeve_tapes={"crypto_spot": "binance_public", "us_equity": "synthetic"},
        kill=False,
        live_enabled=False,
        lessons=[],
        pulse_memories=[],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={},
        watch_rows=[],
        rejected_factors=[],
    )
    assert first["bottleneck"]["id"] == "glue_watch_to_research"
    assert first["focus_sleeves"] == ["crypto_spot"]
    assert any("舆情" in gap for gap in first["gaps"])
    after_glue = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[{"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"}],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
    )
    assert after_glue["bottleneck"]["id"] == "sentiment_feed"
    synthetic = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "synthetic"},
        kill=False,
        live_enabled=False,
        lessons=[],
        pulse_memories=[],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={},
        watch_rows=[],
        rejected_factors=[],
    )
    assert synthetic["bottleneck"]["id"] == "no_real_tape"
    second = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[{"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"}],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert second["bottleneck"]["id"] == "selection_defaults"
    third = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[
            {"lesson": "LESSON:did:glue_watch_to_research"},
            {"lesson": "LESSON:did:selection_defaults"},
            {"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"},
            {"lesson": "LESSON:focus:crypto_spot:ETHUSDT 扫描里优于主标的 BTCUSDT"},
        ],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert third["bottleneck"]["id"] == "paper_focus"
    assert "ETHUSDT" in (third["bottleneck"].get("why") or "")
    fourth = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[
            {"lesson": "LESSON:did:glue_watch_to_research"},
            {"lesson": "LESSON:did:selection_defaults"},
            {"lesson": "LESSON:did:paper_focus"},
            {"lesson": "LESSON:acted:focus:crypto_spot:ETHUSDT"},
            {"lesson": "LESSON:focus:crypto_spot:ETHUSDT 扫描里优于主标的 BTCUSDT"},
            {"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"},
        ],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert fourth["bottleneck"]["id"] not in {
        "glue_watch_to_research",
        "selection_defaults",
        "paper_focus",
        "sentiment_feed",
    }
