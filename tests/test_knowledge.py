from pathlib import Path

from pulsar.agents.agenda import accept_agenda
from pulsar.config import Settings
from pulsar.research.knowledge import knowledge_catalog, render_catalog, render_sleeve_card, sleeve_card
from pulsar.runtime import build_runtime


def test_card_expands_one_sleeve_and_leaves_the_packet_behind(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.patch_asteroid("ast_rsi14_slope_us_equity", {"hypothesis": "美股独有标记XYZ"})
    spec = rt.get_harness("crypto_spot")
    data = spec.to_dict()
    data["notes"] = "加密经营计划标记"
    data["version"] = spec.version + 1
    rt.db.add_harness_snapshot("crypto_spot", data["version"], data, "test", spec.version)
    rt.db.add_self_improve_lesson("sis_test", "crypto_spot", "加密教训标记", {})
    rt.db.add_self_improve_lesson("sis_test", "us_equity", "美股教训不要进现货卡", {})
    rt.db.add_asteroid_backtest(
        "bt_packet",
        "ast_rsi14_slope_crypto_spot",
        "crypto_spot",
        ["rsi14_slope"],
        "conservative",
        {
            "sharpe": 0.2,
            "symbol": "BTCUSDT",
            "packet": {"schema": "pulsar.backtest.v1", "equity": list(range(40))},
            "monthly_returns": [0.01] * 12,
            "python": "def rsi(close): pass",
        },
        ["holdout_did_not_beat_baseline"],
        False,
    )
    card = sleeve_card(rt.db, "crypto_spot")
    text = render_sleeve_card(card)
    assert "加密经营计划标记" in text
    assert "加密教训标记" in text
    assert "时段留出未击败 RSI(14)" in text
    assert "RSI(14)" in text
    assert "美股独有标记XYZ" not in text
    assert "美股教训不要进现货卡" not in text
    assert "pulsar.backtest.v1" not in text
    assert "monthly_returns" not in text
    assert "def rsi" not in text
    assert "passorder" not in text
    catalog = render_catalog(knowledge_catalog(rt.db))
    assert "crypto_spot" in catalog
    assert "us_equity" in catalog
    assert "us_future" in catalog
    assert "美股独有标记XYZ" not in catalog
    assert "未展开" in catalog
    other = render_sleeve_card(sleeve_card(rt.db, "us_equity"))
    assert "美股独有标记XYZ" in other
    assert sleeve_card(rt.db, "forex")["reason"] == "unknown_sleeve"


def test_research_prompt_must_read_that_sleeve_card(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.patch_asteroid("ast_rsi14_slope_us_equity", {"hypothesis": "美股独有标记XYZ"})
    rt.db.add_self_improve_lesson("sis_test", "crypto_spot", "加密教训标记", {})
    result = rt.research(asteroid_id="ast_rsi14_slope_crypto_spot", place_fills=False)
    prompt = result[0]["detail"]["prompt"]
    assert "知识卡片 · BTC 现货" in prompt
    assert "本轮必读" in prompt
    assert "加密教训标记" in prompt
    assert "美股独有标记XYZ" not in prompt
    assert "def rsi" not in prompt


def test_rule_chat_lists_the_catalog_without_trading(tmp_path: Path):
    rt = _runtime(tmp_path)
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    reply = rt.handle_chat("看一下知识卡片")
    assert reply["tool"] == "read_knowledge"
    assert "未展开" in reply["reply"]
    assert reply["data"]["card"] is None
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before
    opened = rt.read_knowledge(sleeve_id="crypto_spot")
    assert opened["card"]["sleeve_id"] == "crypto_spot"
    assert "python" not in opened["card"]["formulas"][0]
    missing = rt.read_knowledge(sleeve_id="forex")
    assert missing["ok"] is False
    assert missing["reason"] == "unknown_sleeve"


def test_agenda_may_read_a_card():
    parsed, err = accept_agenda({"steps": [{"tool": "read_knowledge", "detail": "crypto_spot"}]})
    assert err is None
    assert parsed["steps"][0]["tool"] == "read_knowledge"


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)
