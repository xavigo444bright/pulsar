from pathlib import Path

from pulsar.config import Settings
from pulsar.runtime import build_runtime


def test_pinned_asteroid_is_backtested_without_a_model(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.patch_asteroid(aid, {"pinned": True})
    before = len(rt.db.fetchall("SELECT id FROM orders"))
    chat = rt.handle_chat("回测")
    assert chat["tool"] == "backtest_asteroid"
    assert chat["model"] == "rules"
    assert chat["data"]["ok"] is True
    assert chat["data"]["placed_fills"] is False
    assert chat["data"]["backtest"]["asteroid_id"] == aid
    assert "对照 RSI(14)" in chat["reply"]
    assert len(rt.db.fetchall("SELECT id FROM orders")) == before


def test_chat_focus_wins_over_the_pin(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.patch_asteroid("ast_rsi14_slope_us_equity", {"pinned": True})
    chat = rt.handle_chat("回测", asteroid_id="ast_rsi14_slope_crypto_spot")
    assert chat["data"]["backtest"]["asteroid_id"] == "ast_rsi14_slope_crypto_spot"


def test_explain_rejection_uses_the_ledger_label(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.ensure_seed_asteroids()
    rt.db.set_promotion("rsi14_slope", "crypto_spot", "rejected", "holdout_did_not_beat_baseline")
    rt.db.set_promotion("rsi14_mr", "us_equity", "rejected", "turnover_too_high")
    rt.patch_asteroid(aid, {"pinned": True})
    chat = rt.handle_chat("解释拒绝")
    assert chat["tool"] == "why_not_promoted"
    assert chat["data"][0]["factor_id"] == "rsi14_slope"
    assert chat["data"][0]["sleeve_id"] == "crypto_spot"
    assert "时段留出未击败 RSI(14)" in chat["reply"]
    assert "换手过高" not in chat["reply"]
    assert "已过门" not in chat["reply"]


def test_unresearched_pin_is_not_given_a_fake_rejection(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.patch_asteroid("ast_rsi14_slope_crypto_spot", {"pinned": True})
    chat = rt.handle_chat("为什么没过门")
    assert "尚未挖掘完" in chat["reply"]
    assert "时段留出未击败 RSI(14)" not in chat["reply"]
    assert "换手过高" not in chat["reply"]


def test_many_pins_are_not_guessed(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.patch_asteroid("ast_rsi14_slope_crypto_spot", {"pinned": True})
    rt.patch_asteroid("ast_rsi14_slope_us_equity", {"pinned": True})
    before = len(rt.db.list_asteroid_backtests(limit=20))
    chat = rt.handle_chat("回测")
    assert chat["data"]["reason"] == "many_pinned"
    assert "多颗" in chat["reply"]
    assert len(rt.db.list_asteroid_backtests(limit=20)) == before
    why = rt.handle_chat("解释拒绝")
    assert why["data"]["reason"] == "many_pinned"


def test_backtest_without_a_pin_asks_for_one(tmp_path: Path):
    rt = _runtime(tmp_path)
    chat = rt.handle_chat("回测")
    assert chat["data"]["reason"] == "no_asteroid"
    assert "钉住" in chat["reply"]


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)
