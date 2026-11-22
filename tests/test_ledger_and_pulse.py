import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from pulsar.agents.pulse import PulseAgent
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint, resolve_llm
from pulsar.research.ledger import attribute_orders, books_by_symbol, mark_pnl, public_book, public_shares
from pulsar.runtime import build_runtime


def test_ledger_realizes_a_round_trip_and_marks_an_open_book():
    closed = mark_pnl(
        attribute_orders(
            [
                {"side": "buy", "quantity": 1, "price": 10, "fee": 0.1},
                {"side": "sell", "quantity": 1, "price": 12, "fee": 0.1},
            ]
        ),
        None,
    )
    assert closed["quantity"] == 0
    assert closed["realized_pnl"] == 2
    assert closed["net_pnl"] == 1.8
    opened = mark_pnl(attribute_orders([{"side": "buy", "quantity": 2, "price": 10, "fee": 0.2}]), 11)
    assert opened["unrealized_pnl"] == 2
    assert opened["net_pnl"] == 1.8
    books = books_by_symbol(
        [
            {"side": "buy", "quantity": 1, "price": 10, "fee": 0, "symbol": "BTCUSDT"},
            {"side": "buy", "quantity": 2, "price": 20, "fee": 0, "symbol": "ETHUSDT"},
        ],
        {"BTCUSDT": 12, "ETHUSDT": 18},
    )
    by_symbol = {row["symbol"]: row for row in books}
    assert by_symbol["BTCUSDT"]["unrealized_pnl"] == 2
    assert by_symbol["ETHUSDT"]["net_pnl"] == -4


def test_public_book_us_equity_shares_are_whole():
    assert public_shares("us_equity", 0.5261) == 1.0
    assert public_shares("us_equity", 1.73) == 2.0
    assert public_shares("us_equity", 0.16) == 0.0
    assert public_shares("us_equity", -0.5261) == -1.0
    assert public_shares("crypto_spot", 0.09) == 0.09
    assert public_shares("us_future", 1.4) == 1.4
    book = public_book(
        {
            "symbol": "SPY",
            "quantity": 0.5261,
            "avg_price": 100.0,
            "realized_pnl": 1.25,
            "unrealized_pnl": 2.5,
            "net_pnl": 3.75,
            "fees": 0.1,
            "mark": 110.0,
        },
        "us_equity",
    )
    assert book["quantity"] == 0.5261
    assert book["shares"] == 1.0
    assert book["realized_pnl"] == 1.25
    assert book["unrealized_pnl"] == 2.5
    crypto = public_book({"symbol": "BTCUSDT", "quantity": 0.09, "realized_pnl": 0.3}, "crypto_spot")
    assert crypto["quantity"] == 0.09
    assert crypto["shares"] == 0.09


def test_asteroid_detail_keeps_its_own_fills(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    rt.db.add_order(
        {
            "id": "o1",
            "market_id": "binance_spot",
            "symbol": "BTCUSDT",
            "side": "buy",
            "quantity": 0.01,
            "price": 100,
            "fee": 0.05,
            "mode": "sim",
            "factor_id": "rsi14_slope",
            "sleeve_id": "crypto_spot",
            "ts": "2026-10-24T00:00:00+00:00",
        }
    )
    got = rt.get_asteroid(aid)
    assert got["ledger"]["fills"][0]["price"] == 100
    assert got["ledger"]["quantity"] == 0.01
    assert "net_pnl" in got["ledger"]
    assert "passes" in got["replays"]
    other = rt.get_asteroid("ast_rsi14_slope_us_equity")
    assert other["ledger"]["fills"] == []


def test_grokbot_queue_has_no_secrets_and_validate_runs(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    queued = rt.queue_grokbot("validate", "ast_rsi14_slope_crypto_spot")
    blob = json.dumps(queued)
    assert "BINANCE" not in blob
    assert "api_key" not in blob
    done = rt.work_grokbot()
    assert done["ok"] is True
    assert done["job"]["status"] == "done"
    assert rt.work_grokbot()["reason"] == "empty"
    chat = rt.handle_chat("交给 grok 研究", asteroid_id="ast_rsi14_slope_crypto_spot")
    assert chat["tool"] == "propose_self_improve"


def test_planet_grokbot_research_is_folded(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_improve_max_rounds=3,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.overview()
    aid = "ast_rsi14_mr_us_equity"
    out = rt.dispatch_grokbot_planet(aid, drain=True)
    assert out["ok"] is False
    assert out["reason"] == "folded"
    assert out["live_enabled"] is False
    missing = rt.dispatch_grokbot_planet("nope")
    assert missing["ok"] is False
    assert missing["reason"] == "unknown_asteroid"
    client = TestClient(create_app(rt))
    posted = client.post("/v1/grokbot", json={"asteroid_id": aid})
    assert posted.status_code == 410
    assert client.post("/v1/grokbot", json={"asteroid_id": "nope"}).status_code == 404
    assert "grokbot_jobs" in client.get("/v1/overview").json()


def test_overnight_drains_queued_jobs_and_stays_off_live(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_improve_max_rounds=2,
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    assert rt.overnight_grokbot()["reason"] == "empty"
    rt.queue_grokbot("validate")
    rt.queue_grokbot("validate")
    overnight = rt.overnight_grokbot()
    assert overnight["ok"] is True
    assert overnight["live_enabled"] is False
    assert overnight["where"] == "local"
    assert len(overnight["jobs"]) == 2
    assert "api_key" not in json.dumps(overnight)
    assert rt.overnight_grokbot()["reason"] == "empty"
    assert rt.overview()["llm"]["configured"] is False
    assert "api_key" not in json.dumps(rt.overview()["llm"])


def test_factor_scan_keeps_watchlist_symbols_off_the_promotion_book(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.research(sleeve_ids=("us_equity",), factor_ids=("rsi14_mr",), place_fills=False)
    detail = rt.get_asteroid("ast_rsi14_mr_us_equity")
    by_symbol = {row["symbol"]: row for row in detail["symbols"]}
    assert by_symbol["SPY"]["primary"] is True
    assert by_symbol["QQQ"]["role"] == "scan"
    assert by_symbol["QQQ"]["primary"] is False
    assert all((row.get("symbol") or "SPY") == "SPY" for row in detail["replays"]["passes"])


def test_resolve_llm_picks_deepseek_when_that_is_the_only_key(monkeypatch):
    monkeypatch.setenv("PULSAR_LLM_PROVIDER", "auto")
    monkeypatch.setenv("PULSAR_LLM_API_KEY", "")
    monkeypatch.setenv("PULSAR_DEEPSEEK_API_KEY", "ds-test")
    endpoint = resolve_llm(Settings())
    assert endpoint is not None
    assert endpoint.provider == "deepseek"
    assert endpoint.label == "DeepSeek · deepseek-chat"


def test_pulse_model_can_read_then_answer(tmp_path: Path, monkeypatch):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_fx_usd_cny=7.25,
        pulsar_chat_backend="llm",
        pulsar_llm_provider="grok",
        pulsar_llm_api_key="test-key",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    rt.overview()
    calls = {"n": 0}
    rename = json.dumps({"asteroid_id": "ast_rsi14_slope_crypto_spot", "name": "拐头-改"})

    class FakeResp:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class FakeClient:
        def __init__(self, timeout=0):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):  # noqa: A002
            calls["n"] += 1
            if calls["n"] == 1:
                return FakeResp(
                    {
                        "choices": [
                            {
                                "message": {
                                    "tool_calls": [
                                        {
                                            "id": "c1",
                                            "function": {
                                                "name": "patch_asteroid",
                                                "arguments": rename,
                                            },
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                )
            return FakeResp({"choices": [{"message": {"content": "已经改成拐头-改。"}}]})

    monkeypatch.setattr(httpx, "Client", FakeClient)
    endpoint = LlmEndpoint("grok", "https://example.test/v1", "test-key", "grok-4", "Grok")
    result = PulseAgent(rt, endpoint).converse("把这颗改名为拐头-改", "ast_rsi14_slope_crypto_spot")
    assert result["model"] == "Grok"
    assert "拐头-改" in result["reply"]
    assert result["trace"][0]["name"] == "patch_asteroid"
    assert rt.get_asteroid("ast_rsi14_slope_crypto_spot")["asteroid"]["name"] == "拐头-改"
    denied = rt.pulse_dispatch("trip_kill", {}, "你好", None)
    assert denied["reason"] == "kill_requires_explicit_user_request"


def test_chat_events_stream_thoughts_then_reply(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    kinds = []
    thoughts = []
    for event in rt.handle_chat_events("风控"):
        kinds.append(event["type"])
        if event["type"] == "thought":
            thoughts.append(event["text"])
        if event["type"] == "done":
            assert event["result"]["tool"] == "risk_status"
    assert kinds[0] == "thought"
    assert "tool" in kinds
    assert kinds[-1] == "done"
    assert any("停机" in text and "限额" in text for text in thoughts)


def test_chat_sse_writes_thinking_events(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    client = TestClient(create_app(rt))
    with client.stream("POST", "/v1/chat", json={"message": "风控"}, headers={"Accept": "text/event-stream"}) as res:
        assert res.status_code == 200
        blob = b"".join(res.iter_bytes()).decode()
    assert '"type": "thought"' in blob
    assert '"type": "done"' in blob
    assert "停机和限额" in blob


def test_pulse_grok_body_asks_for_low_reasoning():
    endpoint = LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4.6", "Grok")
    agent = PulseAgent(object(), endpoint)
    body = agent._complete_body([{"role": "user", "content": "hi"}], True)
    assert body["reasoning_effort"] == "low"
    assert body["stream"] is True
    assert "thinking" not in body


def test_pulse_streams_reasoning_into_thought_events(monkeypatch, tmp_path):
    class FakeStream:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(
                [
                    'data: {"choices":[{"delta":{"reasoning_content":"先看停机有没有跳。"}}]}',
                    'data: {"choices":[{"delta":{"content":"停机未触发。"}}]}',
                    "data: [DONE]",
                ]
            )

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            assert json["reasoning_effort"] == "low"
            assert json["stream"] is True
            return FakeStream()

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    endpoint = LlmEndpoint("compatible", "https://api.x.ai/v1", "test-key", "grok-4.6", "Grok")
    events = list(PulseAgent(rt, endpoint).converse_events("风控"))
    assert events[0]["type"] == "thought"
    assert "停机" in events[0]["text"]
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "停机未触发。"
