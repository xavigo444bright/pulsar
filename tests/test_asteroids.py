import json
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.asteroids import asteroid_id
from pulsar.config import Settings
from pulsar.research.rsi.miner import candidate_universe
from pulsar.runtime import build_runtime
from pulsar.sleeves import SLEEVES


def _runtime(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_overview_seeds_named_asteroids(tmp_path: Path):
    rt = _runtime(tmp_path)
    ov = rt.overview()
    asts = ov["asteroids"]
    expected = {
        asteroid_id(spec.id, sleeve.id)
        for spec in candidate_universe()
        if spec.kind != "noise"
        for sleeve in SLEEVES
    }
    assert {row["id"] for row in asts} == expected
    assert all(row["state"] == "hypothesis" for row in asts)
    assert all("equity_curve" not in row for row in asts)
    slope = next(row for row in asts if row["id"] == "ast_rsi14_slope_crypto_spot")
    assert "拐头" in slope["name"]
    assert "往回靠" in slope["hypothesis"] or "拐头" in slope["hypothesis"]


def test_patch_survives_research_and_detail_keeps_curve(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    patched = rt.patch_asteroid(aid, {"name": "拐头-BTC", "hypothesis": "我改过的假设：等 RSI 拐头再买。"})
    assert patched["ok"] is True
    rt.research()
    got = rt.get_asteroid(aid)
    assert got["asteroid"]["name"] == "拐头-BTC"
    assert "我改过的假设" in got["asteroid"]["hypothesis"]
    assert got["asteroid"]["state"] in {"paper", "rejected", "candidate"}
    curves = [
        ev["metrics"].get("equity_curve")
        for ev in got["evaluations"]
        if isinstance(ev.get("metrics"), dict)
    ]
    assert any(isinstance(curve, list) and len(curve) > 4 for curve in curves)


def test_existing_promotions_hydrate_asteroid_state(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.research()
    aid = "ast_rsi14_slope_crypto_spot"
    rt.db._conn.execute(
        "UPDATE asteroids SET evidence = ?, hypothesis_locked = 0 WHERE id = ?",
        (json.dumps({"state": "hypothesis", "source": "seed"}), aid),
    )
    rt.db._conn.commit()
    row = next(item for item in rt.list_asteroids(include_hidden=True) if item["id"] == aid)
    assert row["state"] in {"paper", "rejected", "candidate"}
    detail = rt.get_asteroid(aid)
    assert detail["promotion"]
    assert detail["evaluations"]


def test_targeted_research_keeps_baseline_and_noise(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    result = rt.research(asteroid_id=aid)
    detail = result[0]["detail"]
    assert result[0]["ok"] is True
    assert detail["asteroid_id"] == aid
    assert set(detail["tape"]) == {"crypto_spot"}
    rows = detail["paper"] + detail["candidate"] + detail["rejected"]
    keys = {(row["factor_id"], row["sleeve_id"]) for row in rows}
    assert all(sleeve == "crypto_spot" for _, sleeve in keys)
    factors = {factor for factor, _ in keys}
    assert factors == {"rsi14_slope", "rsi14_mr", "noise_control"}


def test_pin_is_not_a_hypothesis_edit_and_chat_reads_one_pack(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    pinned = rt.patch_asteroid(aid, {"pinned": True})
    assert pinned["ok"] is True
    assert pinned["asteroid"]["pinned"] is True
    assert pinned["asteroid"]["hypothesis_locked"] is False
    rt.research(asteroid_id=aid)
    again = rt.get_asteroid(aid)
    assert again["asteroid"]["pinned"] is True
    bare = rt.handle_chat("假设还成立吗")
    assert bare["tool"] == "read_asteroid"
    assert "对准" in bare["reply"]
    chat = rt.handle_chat("假设还成立吗", asteroid_id=aid)
    assert chat["tool"] == "read_asteroid"
    assert "假设还成不成立" in chat["reply"]
    assert "下一步" in chat["reply"]
    step = rt.handle_chat("下一步改不改", asteroid_id=aid)
    assert step["tool"] == "read_asteroid"
    assert "下一步" in step["reply"]
    overview = rt.overview()
    row = next(item for item in overview["asteroids"] if item["id"] == aid)
    assert row["pinned"] is True
    assert sum(1 for item in overview["asteroids"] if item["pinned"]) == 1


def test_pinned_asteroid_why_stays_on_that_pack(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.research()
    aid = "ast_rsi14_slope_crypto_spot"
    chat = rt.handle_chat("为什么没晋升", asteroid_id=aid)
    assert chat["tool"] == "why_not_promoted"
    data = chat["data"]
    assert len(data) == 1
    assert data[0]["factor_id"] == "rsi14_slope"
    assert data[0]["sleeve_id"] == "crypto_spot"
    if data[0].get("state") == "paper":
        assert "已经在模拟盘" in chat["reply"]
    risk = rt.handle_chat("风控", asteroid_id=aid)
    assert risk["tool"] == "risk_status"
    assert "停机" in risk["reply"]
    assert any(step.get("name") == "risk_status" for step in risk["trace"])


def test_asteroid_api_and_mcp(tmp_path: Path):
    rt = _runtime(tmp_path)
    app = create_app(rt)
    client = TestClient(app)
    listed = client.get("/v1/asteroids").json()["asteroids"]
    assert listed
    aid = "ast_rsi14_mr_us_equity"
    body = client.patch(f"/v1/asteroids/{aid}", json={"name": "基线-美股"}).json()
    assert body["asteroid"]["name"] == "基线-美股"
    posted = client.post("/v1/research", json={"asteroid_id": aid})
    assert posted.status_code == 200
    assert posted.status_code != 410
    started = posted.json()
    assert "results" in started
    assert started["results"]
    assert started["results"][0]["ok"] is True
    assert started["results"][0]["detail"]["asteroid_id"] == aid
    detail = client.get(f"/v1/asteroids/{aid}").json()
    assert detail["ok"] is True
    assert detail["asteroid"]["name"] == "基线-美股"
    assert detail["asteroid"]["default_name"]
    assert "mining" in detail
    assert "mining" in detail["asteroid"]
    mcp = client.post("/mcp/call", json={"tool": "list_asteroids"}).json()
    assert any(row["id"] == aid for row in mcp["asteroids"])
