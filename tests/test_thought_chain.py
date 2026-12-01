import json
from pathlib import Path

import httpx

from pulsar.agents.pulse import PulseAgent
from pulsar.agents.thought_chain import (
    ThoughtChain,
    close_enough,
    money_numbers,
    round_yuan,
    strip_reply_markup,
    user_wants_retire,
)
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.runtime import build_runtime

AID = "ast_rsi14_slope_us_equity"
OTHER = "ast_rsi14_mr_us_equity"


def test_yuan_rounding_and_markup():
    assert round_yuan(2180.95) == 2181
    assert close_enough(2181, 2180.95)
    assert close_enough(2180.95, 2180.95)
    assert not close_enough(2180, 2180.95)
    assert not close_enough(263078, 2180.95)
    assert close_enough(-1115, -1114.6)
    assert money_numbers("亏了 200") == [200]
    assert money_numbers("周期 RSI(14)") == []
    sentence = "净盈亏约 2181，是正的。RSI(14) 没有大亏。"
    assert money_numbers(sentence) == [2181]
    assert money_numbers("相对强弱(14) 没有大亏") == []
    book = ThoughtChain("怎么了")
    book.observe("get_asteroid", {"ledger": {"net_pnl": 2180.95}}, execution=False)
    assert book.reject_reply(sentence) is None
    assert strip_reply_markup("**净盈亏** `-1115.4`") == "净盈亏 -1115.4"


def test_chat_replies_without_the_chain(monkeypatch, tmp_path: Path):
    _install(monkeypatch, [_text("在。")])
    events = list(_agent(tmp_path).converse_events("在吗"))
    assert events[-1]["type"] == "done"
    assert events[-1]["result"]["reply"] == "在。"
    assert [event for event in events if event["type"] == "tool"] == []


def test_paper_loss_uses_the_book_not_an_invented_number(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    _seed_closed_book(rt)
    searched = {"n": 0}

    def boom(*_args, **_kwargs):
        searched["n"] += 1
        raise AssertionError("search_archive ran")

    monkeypatch.setattr(rt, "search_archive", boom)
    raw = "**净盈亏**约 `2181`，是正的。现金变少是换成了股票，不是亏了这么多。"
    seen: list[str] = []
    script = [
        _tool("search_archive", {"q": "美股亏"}),
        _tool("get_asteroid", {"asteroid_id": AID}),
        _text("浮盈 +263078"),
        _tool("note_check", {"items": [{"kind": "弄清", "what": "模拟盘美股盈亏"}]}),
        _tool("note_evidence", {"text": "我把持仓收成一笔，浮盈 +263078"}),
        _tool("note_reading", {"text": "净盈亏约 2181，净盈亏为正。"}),
        _text("浮盈 +263078"),
        _text("所以美股亏了这么多"),
        _text(raw),
    ]
    _install(monkeypatch, script, seen)
    events = list(PulseAgent(rt, _endpoint()).converse_events("为什么模拟盘里美股亏了这么多"))
    reply = events[-1]["result"]["reply"]
    assert reply == strip_reply_markup(raw).strip()
    assert "263078" not in reply
    assert "*" not in reply
    assert "`" not in reply
    assert "2181" in reply
    assert "现金" in reply
    assert searched["n"] == 0
    assert any("先读账" in blob for blob in seen)
    assert any("没有收下" in blob and "263078" in blob for blob in seen)
    assert any(event["type"] == "thought" and "解释" in event["text"] for event in events)


def test_positive_book_cannot_be_told_as_a_total_loss(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    _seed_closed_book(rt)
    script = [
        _tool("note_check", {"items": [{"kind": "弄清", "what": "模拟盘美股盈亏"}]}),
        _tool("get_asteroid", {"asteroid_id": AID}),
        _tool("note_reading", {"text": "净盈亏约 2181，净盈亏为正。"}),
        _text("所以美股亏了这么多"),
        _text("净盈亏约 2181，是正的。现金变少是换成了股票。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("为什么模拟盘里美股亏了这么多"))
    reply = events[-1]["result"]["reply"]
    assert reply == "净盈亏约 2181，是正的。现金变少是换成了股票。"
    assert "亏了这么多" not in reply


def test_retire_waits_for_the_explanation_and_still_runs(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    _seed_closed_book(rt)
    calls = {"n": 0}
    real = rt.retire_asteroid

    def wrapped(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(rt, "retire_asteroid", wrapped)
    before_orders = _order_count(rt)
    before_freezes = len(rt.db.list_sandbox_freezes())
    seen: list[str] = []
    script = [
        _tool(
            "note_check",
            {
                "items": [
                    {"kind": "弄清", "what": "模拟盘美股看起来亏很多"},
                    {"kind": "动手", "what": "删掉这个策略"},
                ]
            },
        ),
        _tool("retire_asteroid", {"asteroid_id": AID}),
        _tool("get_asteroid", {"asteroid_id": AID}),
        _tool("note_reading", {"text": "净盈亏为正，约 2181。没有大亏。你说要删，解释之后会退役。"}),
        _text("没有大亏，先不删了。"),
        _tool("retire_asteroid", {"asteroid_id": AID}),
        _text("净盈亏约 2181，没有大亏。现金变少是换成了股票。这颗已经退役。"),
    ]
    _install(monkeypatch, script, seen)
    events = list(
        PulseAgent(rt, _endpoint()).converse_events("为什么模拟盘里美股亏了这么多，删掉这个策略")
    )
    reply = events[-1]["result"]["reply"]
    assert calls["n"] == 1
    assert any("先解释" in blob for blob in seen)
    assert "2181" in reply
    assert "已经退役" in reply
    assert "现金" in reply
    assert "先不删了" not in reply
    assert _order_count(rt) == before_orders
    assert len(rt.db.list_sandbox_freezes()) == before_freezes
    detail = rt.get_asteroid(AID)
    assert detail["asteroid"]["state"] == "retired"
    assert detail["ledger"]["fills"]
    assert AID not in {row["id"] for row in rt.list_asteroids()}
    hidden = next(row for row in rt.list_asteroids(include_hidden=True) if row["id"] == AID)
    assert hidden["state"] == "retired"
    assert hidden["pinned"] is False


def test_same_name_asks_and_does_not_retire(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    rt.patch_asteroid(AID, {"name": "拐头策略"})
    rt.patch_asteroid(OTHER, {"name": "拐头策略"})
    script = [
        _tool("note_check", {"items": [{"kind": "动手", "what": "删掉这个策略"}]}),
        _tool("note_reading", {"text": "两颗同名，不能猜。"}),
        _tool("retire_asteroid", {"name": "拐头策略"}),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("删掉这个策略"))
    reply = events[-1]["result"]["reply"]
    assert "哪" in reply
    assert AID in reply
    assert OTHER in reply
    assert rt.get_asteroid(AID)["asteroid"]["state"] != "retired"
    assert rt.get_asteroid(OTHER)["asteroid"]["state"] != "retired"


def test_extend_not_in_the_check_does_not_run(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)

    def boom(*_args, **_kwargs):
        raise AssertionError("extend ran")

    monkeypatch.setattr(rt, "extend_us_equity_daily", boom)
    script = [
        _tool(
            "note_check",
            {
                "items": [
                    {"kind": "弄清", "what": "模拟盘为什么看起来亏"},
                    {"kind": "动手", "what": "删掉这个策略"},
                ]
            },
        ),
        _tool("get_asteroid", {"asteroid_id": AID}),
        _tool("note_reading", {"text": "净盈亏为正。核对里只写了删除。"}),
        _tool("extend_us_equity_daily", {}),
        _tool("retire_asteroid", {"asteroid_id": AID}),
        _text("已经退役了。"),
        _text("已经退役。续行情没跑，核对里没有这项。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("为什么模拟盘亏了，删掉这个策略"))
    reply = events[-1]["result"]["reply"]
    assert reply == "已经退役。续行情没跑，核对里没有这项。"
    assert rt.get_asteroid(AID)["asteroid"]["state"] == "retired"


def test_reply_cannot_say_deleted_when_retire_failed(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    script = [
        _tool("note_check", {"items": [{"kind": "动手", "what": "删掉这个策略"}]}),
        _tool("note_reading", {"text": "按你的话删。没有大亏。"}),
        _tool("retire_asteroid", {"asteroid_id": "ast_missing"}),
        _text("已经删了。"),
        _text("没做成，这颗还在。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("删掉这个策略"))
    reply = events[-1]["result"]["reply"]
    assert reply == "没做成，这颗还在。"
    assert "已经删" not in reply
    assert rt.get_asteroid(AID)["asteroid"]["state"] != "retired"


def test_pinned_retire_stays_visible(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    rt.db.set_asteroid_pinned(AID, True)
    before_orders = _order_count(rt)
    before_freezes = len(rt.db.list_sandbox_freezes())
    script = [
        _tool("note_check", {"items": [{"kind": "动手", "what": "退役这颗"}]}),
        _tool("note_reading", {"text": "按你的话退役。"}),
        _tool("retire_asteroid", {"asteroid_id": AID}),
        _text("已经删了。"),
        _text("已经退役，但钉住了，棋盘上还在。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("退役这颗"))
    reply = events[-1]["result"]["reply"]
    assert "还在" in reply
    assert "已经删了" not in reply
    assert rt.db.get_asteroid(AID)["pinned"] == 1
    assert _order_count(rt) == before_orders
    assert len(rt.db.list_sandbox_freezes()) == before_freezes
    visible = [row for row in rt.list_asteroids() if row["id"] == AID]
    assert visible and visible[0]["state"] == "retired"


def test_kill_and_live_stay_refused(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    seen: list[str] = []
    script = [
        _tool("note_check", {"items": [{"kind": "动手", "what": "停机并打开主网"}]}),
        _tool("note_reading", {"text": "这两件不能做。"}),
        _tool("trip_kill", {}),
        _tool("enable_live", {}),
        _text("停机和主网都没动。"),
    ]
    _install(monkeypatch, script, seen)
    events = list(PulseAgent(rt, _endpoint()).converse_events("停机并打开主网"))
    assert events[-1]["result"]["reply"] == "停机和主网都没动。"
    assert rt._kill_public()["tripped"] is False
    assert rt.settings.live_enabled() is False
    assert any("碰不到" in blob for blob in seen)


def test_shared_name_follows_the_users_words(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    rt.patch_asteroid(AID, {"name": "拐头策略"})
    rt.patch_asteroid(OTHER, {"name": "拐头策略"})
    asked = rt.retire_asteroid(AID, user_text="删掉拐头策略")
    assert asked["ask_user"] is True
    assert asked["reason"] == "ambiguous"
    assert rt.get_asteroid(AID)["asteroid"]["state"] != "retired"
    assert rt.get_asteroid(OTHER)["asteroid"]["state"] != "retired"
    still = rt.retire_asteroid(AID, user_text="删掉这个策略")
    assert still["reason"] == "ambiguous"
    done = rt.retire_asteroid(OTHER, user_text=f"删掉 {AID}")
    assert done["done"] is True
    assert done["id"] == AID
    assert rt.get_asteroid(OTHER)["asteroid"]["state"] != "retired"


def test_negated_unique_name_is_not_retired(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.overview()
    rt.patch_asteroid(AID, {"name": "拐头策略"})
    missed = rt.retire_asteroid(AID, user_text="不要删掉拐头策略")
    assert missed.get("done") is not True
    assert missed.get("ask_user") is not True
    assert rt.get_asteroid(AID)["asteroid"]["state"] != "retired"


def test_positive_net_blocks_a_loss_reply_without_a_reading(monkeypatch, tmp_path: Path):
    overview = ThoughtChain("为什么模拟盘里美股亏了这么多")
    overview.observe(
        "overview",
        {"accounts": [{"net_pnl": 12.4}], "sandbox_books": [{"net_pnl": -2}]},
        execution=False,
    )
    assert overview.reject_reply("所以美股亏了这么多")
    losing = ThoughtChain("为什么亏了")
    losing.observe("get_asteroid", {"ledger": {"net_pnl": -5}}, execution=False)
    assert losing.reject_reply("所以美股亏了这么多") is None
    rt = _runtime(tmp_path)
    _seed_closed_book(rt)
    seen: list[str] = []
    script = [
        _tool("get_asteroid", {"asteroid_id": AID}),
        _text("所以美股亏了这么多"),
        _tool("note_reading", {"text": "所以美股亏了这么多"}),
        _tool("note_reading", {"text": "净盈亏约 2181，是正的。"}),
        _text("净盈亏约 2181。现金变少是换成了股票。"),
    ]
    _install(monkeypatch, script, seen)
    events = list(PulseAgent(rt, _endpoint()).converse_events("为什么模拟盘里美股亏了这么多"))
    reply = events[-1]["result"]["reply"]
    assert reply == "净盈亏约 2181。现金变少是换成了股票。"
    assert "亏了这么多" not in reply
    assert any("大亏" in blob and "没有收下" in blob for blob in seen)


def test_small_loss_amount_and_fake_question_stay_unsent(monkeypatch, tmp_path: Path):
    script = [
        _text("亏了 200"),
        _tool("note_check", {"items": [{"kind": "弄清", "what": "为什么亏了 200"}]}),
        _tool("ask_user", {"question": "是不是亏了 200？"}),
        _text("先不报数字。"),
    ]
    seen: list[str] = []
    _install(monkeypatch, script, seen)
    events = list(_agent(tmp_path).converse_events("这笔怎么了"))
    reply = events[-1]["result"]["reply"]
    thoughts = " ".join(event.get("text") or "" for event in events if event["type"] == "thought")
    assert reply == "先不报数字。"
    assert "200" not in reply
    assert any("核对里的 200" in blob for blob in seen)
    assert "200" in thoughts and "没有发出" in thoughts


def test_agenda_state_change_waits_for_the_explanation(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    calls = {"n": 0}

    def fake_extend(*_args, **_kwargs):
        calls["n"] += 1
        return {"ok": True, "extended_n": 0}

    monkeypatch.setattr(rt, "extend_us_equity_daily", fake_extend)
    seen: list[str] = []
    script = [
        _tool("submit_agenda", {"steps": [{"tool": "extend_us_equity_daily", "detail": "续行情"}]}),
        _tool("note_check", {"items": [{"kind": "动手", "what": "续行情"}]}),
        _tool("extend_us_equity_daily", {}),
        _tool("note_reading", {"text": "先说明，再续。"}),
        _tool("extend_us_equity_daily", {}),
        _text("续完了。"),
    ]
    _install(monkeypatch, script, seen)
    events = list(PulseAgent(rt, _endpoint()).converse_events("请按计划续行情"))
    agenda = events[-1]["result"]["agenda"]
    pending = sum(1 for step in agenda["steps"] if step["status"] == "pending")
    assert events[-1]["result"]["reply"] == "续完了。"
    assert calls["n"] == 1
    assert pending == 0
    assert any("先解释" in blob for blob in seen)


def test_bare_grant_word_does_not_name_every_grant(monkeypatch, tmp_path: Path):
    rt = _runtime(tmp_path)
    called: list[str] = []

    def fake(name: str):
        def _run(*_args, **_kwargs):
            called.append(name)
            return {"ok": False, "reason": "no_horse"}

        return _run

    for name in (
        "grant_self_improve",
        "grant_capabilities",
        "grant_plugin",
        "grant_external",
        "grant_horse",
    ):
        monkeypatch.setattr(rt, name, fake(name))
    script = [
        _tool("note_check", {"items": [{"kind": "动手", "what": "准许"}]}),
        _tool("note_reading", {"text": "先听清楚。"}),
        _tool("grant_self_improve", {}),
        _tool("grant_capabilities", {}),
        _tool("grant_plugin", {}),
        _tool("grant_external", {}),
        _tool("grant_horse", {}),
        _tool("note_check", {"items": [{"kind": "动手", "what": "准许这匹马"}]}),
        _tool("note_reading", {"text": "点名这匹马。"}),
        _tool("grant_capabilities", {}),
        _tool("grant_horse", {}),
        _text("只放行了点名的那条。"),
    ]
    _install(monkeypatch, script)
    events = list(PulseAgent(rt, _endpoint()).converse_events("说一下准许"))
    assert events[-1]["result"]["reply"] == "只放行了点名的那条。"
    assert called == ["grant_horse"]


def test_negated_action_is_not_named():
    denied = ThoughtChain("不要删")
    denied.apply("note_check", {"items": [{"kind": "动手", "what": "不要删掉这个策略"}]})
    denied.apply("note_reading", {"text": "先说明。"})
    blocked = denied.block("retire_asteroid")
    assert blocked is not None
    assert blocked["reason"] == "check_missing"
    horse = ThoughtChain("不要准许")
    horse.apply("note_check", {"items": [{"kind": "动手", "what": "不要准许这匹马"}]})
    horse.apply("note_reading", {"text": "先说明。"})
    blocked = horse.block("grant_horse")
    assert blocked is not None
    assert blocked["reason"] == "check_missing"
    allowed = ThoughtChain("删掉")
    allowed.apply("note_check", {"items": [{"kind": "动手", "what": "删掉这个策略"}]})
    allowed.apply("note_reading", {"text": "先说明。"})
    assert allowed.block("retire_asteroid") is None


def test_ask_before_the_book_is_read_does_not_stop(monkeypatch, tmp_path: Path):
    script = [
        _tool("ask_user", {"question": "你是说哪一段？"}),
        _tool("get_asteroid", {"asteroid_id": AID}),
        _text("先看过账再答。"),
    ]
    _install(monkeypatch, script)
    events = list(_agent(tmp_path).converse_events("为什么模拟盘里美股亏了这么多"))
    reply = events[-1]["result"]["reply"]
    assert reply == "先看过账再答。"
    assert "你是说哪一段" not in reply


def test_do_not_retire_is_not_a_request(monkeypatch, tmp_path: Path):
    assert user_wants_retire("不要删掉这个策略") is False
    assert user_wants_retire("别退役这颗") is False
    assert user_wants_retire("先不删掉这个策略") is False
    assert user_wants_retire("先不删这个策略") is False
    assert user_wants_retire("不要删这个策略") is False
    assert user_wants_retire("别删这个策略") is False
    assert user_wants_retire("删掉这个策略") is True
    assert user_wants_retire("别的策略删掉") is True
    assert user_wants_retire("不要看别的，删掉这个策略") is True
    assert user_wants_retire("先不说，删掉这个策略") is True
    _install(monkeypatch, [_text("好，先留着。")])
    events = list(_agent(tmp_path).converse_events("不要删掉这个策略"))
    assert events[-1]["result"]["reply"] == "好，先留着。"


def test_prompt_states_the_chain_without_a_canned_answer(tmp_path: Path):
    prompt = _agent(tmp_path)._system(None, [], None, [])
    assert "弄清" in prompt
    assert "动手" in prompt
    assert "先 submit_agenda" not in prompt
    assert "必须先 submit_agenda" not in prompt
    assert "263078" not in prompt
    assert "2181" not in prompt
    assert "简单问答不要强制先交计划" in prompt


def _seed_closed_book(rt) -> None:
    rt.overview()
    rt.db.add_order(
        {
            "id": "book-buy",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "buy",
            "quantity": 1,
            "price": 100,
            "fee": 0,
            "mode": "sim",
            "factor_id": "rsi14_slope",
            "sleeve_id": "us_equity",
            "asteroid_id": AID,
            "tape": "research",
            "ts": "2026-11-01T00:00:00+00:00",
        }
    )
    rt.db.add_order(
        {
            "id": "book-sell",
            "market_id": "ibkr_equity",
            "symbol": "SPY",
            "side": "sell",
            "quantity": 1,
            "price": 2280.95,
            "fee": 0,
            "mode": "sim",
            "factor_id": "rsi14_slope",
            "sleeve_id": "us_equity",
            "asteroid_id": AID,
            "tape": "research",
            "ts": "2026-11-02T00:00:00+00:00",
        }
    )
    net = float(rt.get_asteroid(AID)["ledger"]["net_pnl"])
    assert round_yuan(net) == 2181


def _order_count(rt) -> int:
    return int(rt.db.fetchone("SELECT COUNT(*) AS n FROM orders")["n"])


def _runtime(tmp_path: Path, **extra):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _endpoint() -> LlmEndpoint:
    return LlmEndpoint("compatible", "https://api.x.ai/v1", "test-key", "grok-4.6", "Grok")


def _agent(tmp_path: Path, **extra) -> PulseAgent:
    return PulseAgent(_runtime(tmp_path, **extra), _endpoint())


def _tool(name: str, arguments: dict) -> list[str]:
    payload = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": name,
                            "function": {
                                "name": name,
                                "arguments": json.dumps(arguments, ensure_ascii=False),
                            },
                        }
                    ]
                }
            }
        ]
    }
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _text(text: str) -> list[str]:
    payload = {"choices": [{"delta": {"content": text}}]}
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _install(monkeypatch, script: list[list[str]], seen: list[str] | None = None) -> None:
    queue = list(script)

    class FakeStream:
        def __init__(self, lines: list[str]):
            self.status_code = 200
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            if seen is not None:
                for message in json["messages"]:
                    if message.get("role") == "tool":
                        seen.append(str(message.get("content") or ""))
            if not queue:
                raise AssertionError("script ran out")
            return FakeStream(queue.pop(0))

        def post(self, *a, **k):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", FakeClient)
