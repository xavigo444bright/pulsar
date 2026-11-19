from pulsar.decision.rules import RuleDecisionPort
from pulsar.ports.decision import DecisionRequest, Question


def test_choice_score_noul_shape():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"name": "RSI(14) mean reversion", "family": "rsi", "spec": {"kind": "rsi_mean_reversion"}},
            questions={
                "is_rsi_family": Question(type="noul", instructions="RSI family?"),
                "novelty": Question(
                    type="score",
                    instructions="Novelty",
                    levels=["duplicate", "near", "fresh", "very_new"],
                ),
                "disposition": Question(
                    type="choice",
                    instructions="Next",
                    options={"gauntlet": "a", "memory": "b", "discard": "c"},
                ),
            },
        )
    )
    noul = resp.answers["is_rsi_family"]
    score = resp.answers["novelty"]
    choice = resp.answers["disposition"]
    assert noul.type == "noul" and noul.noul >= 0.9
    assert score.type == "score" and 1 <= score.score <= 4
    assert choice.type == "choice" and choice.selected in choice.probabilities
    assert abs(sum(choice.probabilities.values()) - 1) < 1e-6


def test_chat_routes_chinese_research():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "开始研究", "text": "开始研究"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "list_factors": "l",
                        "why_not_promoted": "w",
                        "start_research": "s",
                        "risk_status": "r",
                        "kill": "k",
                        "paper_trade": "p",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "start_research"  # type: ignore[union-attr]


def test_keep_harness_noul_follows_sleeve_holdout():
    port = RuleDecisionPort()
    drop = port.decide(
        DecisionRequest(
            state={"holdout_delta": -0.4, "sleeve_id": "crypto_spot"},
            questions={"keep_harness": Question(type="noul", instructions="Keep this harness?")},
        )
    )
    keep = port.decide(
        DecisionRequest(
            state={"holdout_delta": 0.2, "sleeve_id": "crypto_spot"},
            questions={"keep_harness": Question(type="noul", instructions="Keep this harness?")},
        )
    )
    assert drop.answers["keep_harness"].noul < 0.35  # type: ignore[union-attr]
    assert keep.answers["keep_harness"].noul >= 0.35  # type: ignore[union-attr]


def test_chat_routes_asteroid_question():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "假设还成立吗", "text": "假设还成立吗"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "read_asteroid": "a",
                        "why_not_promoted": "w",
                        "start_research": "s",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "read_asteroid"  # type: ignore[union-attr]


def test_chat_routes_extend_us_equity_daily():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "请续上美股日线", "text": "请续上美股日线"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "start_research": "s",
                        "extend_us_equity_daily": "e",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "extend_us_equity_daily"  # type: ignore[union-attr]


def test_chat_routes_extend_mes_before_equity_daily():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "请续上MES日线", "text": "请续上MES日线"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "extend_us_equity_daily": "e",
                        "extend_mes_daily": "m",
                        "start_research": "s",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "extend_mes_daily"  # type: ignore[union-attr]


def test_chat_routes_extend_btcusdt_hourly():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "请续上比特币小时线", "text": "请续上比特币小时线"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "extend_us_equity_daily": "e",
                        "extend_btcusdt_hourly": "b",
                        "start_research": "s",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "extend_btcusdt_hourly"  # type: ignore[union-attr]


def test_chat_routes_second_sandbox_advance():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "请做对照推进", "text": "请做对照推进"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "start_research": "s",
                        "paper_trade": "p",
                        "extend_us_equity_daily": "e",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "paper_trade"  # type: ignore[union-attr]


def test_chat_routes_chinese_improve():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"intent": "开始自我改进", "text": "开始自我改进"},
            questions={
                "chat_tool": Question(
                    type="choice",
                    instructions="Pick the operator tool",
                    options={
                        "overview": "o",
                        "start_research": "s",
                        "start_improve": "i",
                        "harness_status": "h",
                    },
                )
            },
        )
    )
    assert resp.answers["chat_tool"].selected == "start_improve"  # type: ignore[union-attr]


def test_noise_is_not_rsi_family():
    port = RuleDecisionPort()
    resp = port.decide(
        DecisionRequest(
            state={"name": "coin flip", "description": "random", "family": "other", "spec": {"kind": "noise"}},
            questions={"is_rsi_family": Question(type="noul", instructions="RSI family membership")},
        )
    )
    assert resp.answers["is_rsi_family"].noul < 0.5  # type: ignore[union-attr]
