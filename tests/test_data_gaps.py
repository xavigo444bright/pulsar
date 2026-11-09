from pathlib import Path

from pulsar.agents.chat import format_backtest, format_research
from pulsar.config import Settings
from pulsar.research.gaps import data_gaps
from pulsar.runtime import build_runtime


def test_gaps_name_the_synthetic_sleeve_and_leave_real_tape_alone():
    gaps = data_gaps(
        {"crypto_spot": "binance_public", "us_equity": "synthetic", "us_future": "ibkr"},
        sentiment_ready=False,
    )
    notes = [row["note"] for row in gaps]
    assert any("美股走合成盘口" in note and "不是真K线" in note for note in notes)
    assert not any("BTC" in note for note in notes)
    assert not any("期货" in note and "合成" in note for note in notes)
    assert any(row["kind"] == "sentiment" and "没有编造舆情" in row["note"] for row in gaps)
    ready = data_gaps({"crypto_spot": "binance_public"}, sentiment_ready=True)
    assert ready == []


def test_backtest_reply_marks_synthetic_as_a_gap():
    synthetic = format_backtest(
        {"ok": True, "backtest": {"passed": False, "metrics": {"tape": "synthetic", "symbol": "BTCUSDT"}}}
    )
    assert "合成盘口" in synthetic
    assert "不是真K线" in synthetic
    assert "没有补造K线" in synthetic
    real = format_backtest(
        {"ok": True, "backtest": {"passed": True, "metrics": {"tape": "binance_public", "symbol": "BTCUSDT"}}}
    )
    assert "不是真K线" not in real


def test_research_records_the_gap_and_does_not_promote_on_sentiment(tmp_path: Path):
    rt = _runtime(tmp_path)
    result = rt.research(asteroid_id="ast_rsi14_slope_crypto_spot", place_fills=False)
    detail = result[0]["detail"]
    notes = " ".join(row["note"] for row in detail["data_gaps"])
    assert "BTC 现货走合成盘口" in notes
    assert "舆情源未接" in notes
    reply = format_research(result[0])
    assert "不是真K线" in reply
    assert "没有编造舆情" in reply
    row = rt.db.fetchone(
        "SELECT metrics FROM evaluations WHERE factor_id = ? AND sleeve_id = ? ORDER BY id DESC LIMIT 1",
        ("rsi14_slope", "crypto_spot"),
    )
    metrics = row["metrics"]
    if isinstance(metrics, str):
        import json

        metrics = json.loads(metrics)
    assert metrics["sentiment_used"] is False
    promo = rt.db.fetchone(
        "SELECT reason FROM promotions WHERE factor_id = ? AND sleeve_id = ?",
        ("rsi14_slope", "crypto_spot"),
    )
    assert "舆情" not in (promo["reason"] or "")


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)
