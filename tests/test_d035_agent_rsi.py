from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.research.rsi.miner import candidate_universe
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVES


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    extra.setdefault("pulsar_improve_schedule_min_seconds", 1)
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, **extra)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_default_propose_is_whole_agent(tmp_path: Path):
    rt = _runtime(tmp_path)
    out = rt.propose_self_improve()
    assert out["ok"] is True
    stage = out["stage"]
    assert stage["mode"] == "global"
    assert set(stage["sleeves"]) == {sleeve.id for sleeve in SLEEVES}
    assert stage["resources"]["agent_wide"] is True
    assert "catalog_propose" in stage["requested_scopes"]
    public = rt.self_improve_public()
    assert public["schedule"]["enabled"] is False
    assert public["pending_horses"] == []


def test_schedule_proposes_without_standing(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders = len(rt.db.fetchall("SELECT id FROM orders"))
    patched = rt.patch_self_improve_schedule(
        {"enabled": True, "interval_seconds": 1, "standing_scopes": []}
    )
    assert patched["schedule"]["enabled"] is True
    assert patched["schedule"]["standing"] is False
    tick = rt.tick_self_improve_schedule(force=True, drain=True)
    assert tick["reason"] == "proposed"
    assert tick["stage"]["status"] == "proposed"
    assert tick["stage"]["mode"] == "global"
    assert tick["stage"]["resources"]["origin"] == "schedule"
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders
    again = rt.tick_self_improve_schedule(force=True, drain=True)
    assert again["reason"] == "waiting_grant"


def test_schedule_standing_strips_frozen_and_runs(tmp_path: Path):
    rt = _runtime(tmp_path)
    live = rt.settings.live_enabled()
    patched = rt.patch_self_improve_schedule(
        {
            "enabled": True,
            "interval_seconds": 1,
            "standing_scopes": ["briefing", "watchlist", "enable_live", "shell"],
        }
    )
    standing = patched["schedule"]["standing_scopes"]
    assert "briefing" in standing
    assert "enable_live" not in standing
    assert "shell" not in standing
    tick = rt.tick_self_improve_schedule(force=True, drain=True)
    assert tick["ok"] is True
    assert tick["reason"] == "started"
    assert tick["stage"]["status"] == "done"
    assert rt.settings.live_enabled() is live is False
    assert tick["live_opened_by_loop"] is False
    public = rt.self_improve_public()
    assert public["schedule"]["unseen_briefing"] is True
    acked = rt.ack_self_improve(tick["stage"]["id"])
    assert acked["schedule"]["unseen_briefing"] is False


def test_propose_does_not_wait_on_live_tape(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    rt._watch_rows = [
        {"sleeve_id": "us_equity", "symbols": [{"symbol": "SPY", "change_pct": 0.01}]}
    ]

    def boom(*_args, **_kwargs):
        raise AssertionError("propose must not wait on live tape")

    monkeypatch.setattr(rt, "tape_board", boom)
    monkeypatch.setattr(rt, "venue_status", boom)
    out = rt.propose_self_improve()
    assert out["ok"] is True
    assert out["stage"]["status"] == "proposed"
    assert out["stage"]["mode"] == "global"


def test_cancel_proposed_stage(tmp_path: Path):
    rt = _runtime(tmp_path)
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.cancel_self_improve(stage_id)
    assert out["ok"] is True
    assert out["stage"]["status"] == "cancelled"
    blocked = rt.run_self_improve(stage_id)
    assert blocked["ok"] is False


def test_catalog_propose_drafts_horse_waiting_for_human(tmp_path: Path):
    rt = _runtime(tmp_path)
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["briefing", "catalog_propose"])
    assert out["ok"] is True
    pending = rt.self_improve_public()["pending_horses"]
    horse = next(row for row in pending if row.get("name") == "相对强弱21")
    assert horse["status"] == "proposed"
    assert horse["id"] not in {spec.id for spec in candidate_universe()}
    granted = rt.grant_horse(horse["id"])
    assert granted["ok"] is True
    rt.bind_catalog()
    assert any(spec.id == horse["id"] for spec in candidate_universe())


def test_api_schedule_and_folded_grokbot(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert "唤醒递归自我改进" in home.text
    assert "asteroid-grokbot" not in home.text
    assert "self-improve-schedule" in home.text
    scheduled = client.patch(
        "/v1/self-improve/schedule",
        json={"enabled": True, "interval_seconds": 1, "standing_scopes": ["briefing"]},
    ).json()
    assert scheduled["ok"] is True
    assert scheduled["schedule"]["enabled"] is True
    ticked = client.post("/v1/self-improve/tick?force=true").json()
    assert ticked["ok"] is True
    assert ticked["reason"] in {"proposed", "started", "busy", "waiting_grant"}
    rt.overview()
    aid = "ast_rsi14_mr_crypto_spot"
    folded = client.post("/v1/grokbot", json={"asteroid_id": aid})
    assert folded.status_code == 410
