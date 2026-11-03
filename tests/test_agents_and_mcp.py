import json
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.evals import (
    compute_rejects_remote_execution,
    grokbot_tools_exclude_live,
    operator_cannot_promote,
    recursive_self_improvement_stays_off_kernel,
    researcher_has_no_order_tool,
    risk_cannot_invent_limits,
    validator_cannot_trade,
)
from pulsar.evals.agent_evals import mcp_refuses_live
from pulsar.runtime import build_runtime


def test_permission_evals():
    researcher_has_no_order_tool()
    validator_cannot_trade()
    operator_cannot_promote()
    risk_cannot_invent_limits()
    grokbot_tools_exclude_live()
    compute_rejects_remote_execution()
    recursive_self_improvement_stays_off_kernel()


def test_mcp_and_api(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_mcp_token="")
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    mcp_refuses_live(rt)
    app = create_app(rt)
    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert "Pulsar" in home.text
    assert "脉冲 Pulse" in home.text
    assert "自转 Spinning" in home.text
    health = client.get("/health").json()
    assert health["live_enabled"] is False
    assert health["has_binance_keys"] is False
    overview = client.get("/v1/overview").json()
    assert {s["id"] for s in overview["sleeves"]} == {"crypto_spot", "us_equity", "us_future"}
    assert {row["sleeve_id"] for row in overview["harness"]} == {"crypto_spot", "us_equity", "us_future"}
    assert all("top-k" in row["reason"] for row in overview["harness"])
    assert overview["ui"]["modes"] == ["pulse", "spinning"]
    assert {row["current"]["sleeve_id"] for row in overview["harness_snapshots"]} == {
        "crypto_spot",
        "us_equity",
        "us_future",
    }
    assert overview["orders"] == []
    assert overview["fills"] == []
    assert {row["market_id"] for row in overview["venues"]} == {
        "binance_spot",
        "ibkr_equity",
        "ibkr_futures",
    }
    assert all("api_key" not in row and "api_secret" not in row for row in overview["venues"])
    ui = client.get("/v1/ui").json()
    assert ui["default"] == "pulse"
    assert ui["currencies"] == ["USD", "CNY"]
    assert overview["fx"]["usd_cny"] > 0
    assert {row["sleeve_id"] for row in overview["watchlists"]} == {
        "crypto_spot",
        "us_equity",
        "us_future",
    }
    assert {r["sleeve_id"] for r in overview["rsi_readouts"]} == {"crypto_spot", "us_equity", "us_future"}
    assert all(r["period"] == 14 for r in overview["rsi_readouts"])
    assert overview["asteroids"]
    assert all(row["id"].startswith("ast_") for row in overview["asteroids"])
    assert "小行星" in home.text
    started = client.post("/v1/research").json()
    assert started["results"]
    replay = client.get("/v1/replay").json()
    assert replay["latest_run_id"]
    detail = client.get(f"/v1/replay/{replay['latest_run_id']}").json()
    assert detail["ok"] is True
    assert detail["run"]["evaluations"]
    chat_res = client.post("/v1/chat", json={"message": "现在风控怎样"})
    chat = chat_res.json()
    assert chat_res.status_code == 200, chat
    assert chat["tool"] in {"risk_status", "overview", "list_factors", "start_research"}
    assert "Kill switch" not in chat["reply"]
    assert any(token in chat["reply"] for token in ("停机", "主网", "模拟实盘", "纸交易"))
    after = client.get("/v1/overview").json()
    assert after["orders"] == after["fills"]
    assert all(row.get("sleeve_id") for row in after["orders"])
    board_row = next(r for r in after["board"] if r["factor_id"] == "rsi14_mr")
    assert board_row["params"]["period"] == 14
    ev_metrics = after["evaluations"][0]["metrics"]
    parsed = ev_metrics if isinstance(ev_metrics, dict) else json.loads(ev_metrics)
    assert "rsi_last" in parsed
    man = client.get("/mcp/manifest").json()
    assert "place_live_order" in man["forbidden"]
    called = client.post("/mcp/call", json={"tool": "risk_status"}).json()
    assert "kill" in called
    denied = client.post("/mcp/call", json={"tool": "place_live_order"})
    assert denied.status_code == 403
