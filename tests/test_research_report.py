from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.db import Database
from pulsar.research.report import (
    ReportStore,
    ResearcherReadOnly,
    ResearcherReadOnlyError,
    report_from_backtest_metrics,
)
from pulsar.recursive_self_improvement.evolve import diagnose
from pulsar.runtime import build_runtime


def _draft(**overrides):
    base = {
        "strategy_id": "rsi14_mr",
        "sleeve_id": "crypto_spot",
        "snapshot_id": "snap_test",
        "market_state": "range",
        "created": "2026-11-13T00:00:00+00:00",
        "total_return": 0.12,
        "drawdown": 0.12,
        "drawdown_limit": 0.08,
        "win_rate": 0.25,
        "sharpe": -0.4,
        "excess_sharpe": -0.3,
        "equity_curve": [1.0, 1.05, 0.9],
        "factor_attribution": [{"factor_id": "rsi14_mr", "contribution": 0.12}],
        "failure_codes": ["drawdown_too_high"],
    }
    base.update(overrides)
    return base


def test_report_roundtrip_summary_and_agent_json(tmp_path: Path):
    db = Database(tmp_path / "t.db")
    store = ReportStore(tmp_path)
    saved = store.write(_draft(), db=db)
    loaded = store.read(saved["report_id"])
    assert loaded["summary"]["return"] == 0.12
    assert loaded["summary"]["drawdown"] == 0.12
    assert loaded["summary"]["win_rate"] == 0.25
    assert "收益" in loaded["summary"]["text"]
    assert "回撤" in loaded["summary"]["text"]
    assert "胜率" in loaded["summary"]["text"]
    assert loaded["agent"]["equity_curve"] == [1.0, 1.05, 0.9]
    assert loaded["agent"]["factor_attribution"][0]["factor_id"] == "rsi14_mr"
    assert loaded["agent"]["market_state"] == "range"
    assert loaded["agent"]["failure_codes"] == ["drawdown_too_high"]
    assert loaded["rsi_verdict"]["verdict"] == "factor_failure"
    assert loaded["rsi_verdict"]["hard_stop"] is False
    assert loaded["proposal"]["status"] == "proposed"
    assert not loaded["proposal"]["granted_scopes"]
    stage = db.get_self_improve_stage(loaded["proposal"]["stage_id"])
    assert stage["status"] == "proposed"
    assert "人准许" in stage["inventory"]["hypothesis"]


def test_readonly_contract_has_three_triggers(tmp_path: Path):
    db = Database(tmp_path / "t.db")
    store = ReportStore(tmp_path)
    loud = store.write(_draft(), db=db)
    quiet = store.write(
        _draft(
            strategy_id="macd_hist",
            drawdown=0.01,
            win_rate=0.6,
            sharpe=0.8,
            excess_sharpe=0.1,
            failure_codes=[],
            market_state="trend",
            created="2026-11-01T00:00:00+00:00",
        ),
        db=db,
    )
    reader = ResearcherReadOnly(store)
    done = reader.read_at("experiment_complete", loud["report_id"])
    assert done["ok"] and done["writable"] is False
    assert done["summary"]["drawdown"] == 0.12
    decay = reader.read_at("decay_alert", loud["report_id"])
    assert decay["ok"] and decay["agent"]["failure_codes"] == ["drawdown_too_high"]
    briefing = reader.read_at("outer_loop_briefing", loud["report_id"])
    assert briefing["ok"]
    assert briefing["proposal"]["status"] == "proposed"
    quiet_decay = reader.read_at("decay_alert", quiet["report_id"])
    assert quiet_decay["ok"] is False
    assert quiet_decay["reason"] == "not_at_trigger"
    triggers = {row["trigger"] for row in reader.list_at("experiment_complete")}
    assert triggers == {"experiment_complete"}
    with pytest.raises(ValueError):
        reader.read_at("grant", loud["report_id"])
    with pytest.raises(ResearcherReadOnlyError):
        reader.write_report({})
    with pytest.raises(ResearcherReadOnlyError):
        reader.grant("stage")
    with pytest.raises(ResearcherReadOnlyError):
        reader.place_order("BTCUSDT")


def test_review_filters_strategy_time_and_market_state(tmp_path: Path):
    db = Database(tmp_path / "t.db")
    store = ReportStore(tmp_path)
    store.write(_draft(), db=db)
    store.write(
        _draft(
            strategy_id="macd_hist",
            market_state="trend",
            created="2026-10-01T00:00:00+00:00",
            total_return=-0.02,
            drawdown=0.01,
            win_rate=0.6,
            sharpe=0.4,
            excess_sharpe=0.0,
            failure_codes=[],
        ),
        db=db,
    )
    db.add_research_run(
        "run_old",
        {
            "strategy_id": "rsi14_mr",
            "market_state": "range",
            "total_return": 0.04,
            "max_drawdown": 0.05,
            "win_rate": 0.5,
        },
    )
    view = store.search(db=db)
    assert len(view["rows"]) == 3
    ranged = store.search(strategy_id="rsi14_mr", market_state="range", db=db)
    assert {row["source"] for row in ranged["rows"]} == {"report", "research_run"}
    assert ranged["by_strategy"]["rsi14_mr"]["n"] == 2
    assert ranged["by_market_state"]["range"]["n"] == 2
    early = store.search(end="2026-10-15T00:00:00+00:00", db=db)
    assert [row["strategy_id"] for row in early["rows"]] == ["macd_hist"]
    draft = report_from_backtest_metrics(
        {
            "total_return": 0.05,
            "max_drawdown": 0.03,
            "win_rate": 0.4,
            "sharpe": 0.2,
            "reasons": ["walk_forward_majority_failed"],
            "equity_curve": [1.0, 1.05],
            "factor_legs": [{"factor_id": "rsi14_mr", "total_return": 0.05}],
        },
        strategy_id="rsi14_mr",
        sleeve_id="us_equity",
        market_state="high_vol",
        snapshot_id="snap_bt",
    )
    assert draft["equity_curve"] == [1.0, 1.05]
    assert draft["failure_codes"] == ["walk_forward_majority_failed"]
    assert draft["snapshot_id"] == "snap_bt"


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_backtest_path_writes_drawdown_report(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.ensure_seed_asteroids()
    out = rt.backtest_asteroid("ast_rsi14_mr_crypto_spot")
    assert out["ok"] is True
    card = out["report"]
    assert card
    assert str(card["report_id"]).startswith("rpt_")
    loaded = ReportStore(tmp_path).read(card["report_id"])
    assert "回撤" in loaded["summary"]["text"]
    assert loaded["summary"]["drawdown"] == pytest.approx(
        float((out["backtest"]["metrics"] or {}).get("max_drawdown") or 0.0)
    )
    assert loaded["rsi_verdict"]["hard_stop"] is False
    assert loaded["proposal"]["status"] == "proposed"
    assert loaded["proposal"]["requires_human"] is True
    assert not loaded["proposal"]["granted_scopes"]
    assert rt.kill.tripped is False
    reader = ResearcherReadOnly(ReportStore(tmp_path))
    done = reader.read_at("experiment_complete", card["report_id"])
    assert done["ok"] is True
    assert done["writable"] is False


def test_research_path_writes_drawdown_report(tmp_path: Path):
    rt = _runtime(tmp_path)
    rows = rt.research(
        sleeve_ids=("crypto_spot",),
        factor_ids=("rsi14_mr",),
        place_fills=False,
    )
    detail = rows[0]["detail"]
    reports = detail.get("reports") or []
    assert reports
    store = ReportStore(tmp_path)
    loaded = store.read(reports[0]["report_id"])
    assert loaded["sleeve_id"] == "crypto_spot"
    assert "drawdown" in loaded["summary"]
    assert loaded["rsi_verdict"]["hard_stop"] is False
    assert loaded["proposal"]["status"] == "proposed"
    found = store.search(strategy_id="rsi14_mr")
    assert any(row["source"] == "report" for row in found["rows"])


def test_wide_sample_report_uses_channel_and_marks_win_rate_uncomputed(tmp_path: Path):
    db = Database(tmp_path / "t.db")
    store = ReportStore(tmp_path)
    draft = report_from_backtest_metrics(
        {
            "total_return": -0.0407,
            "max_drawdown": 0.456,
            "win_rate": 0.0,
            "sharpe": -0.2,
            "equity_curve": [1.0, 0.95],
            "reasons": [],
            "mining_estimate": {
                "source": "mining_universe_as_of",
                "summary": {
                    "kind": "mining_estimate_summary",
                    "source": "mining_universe_as_of",
                    "as_of": "2026-11-13",
                    "n": 9691,
                    "estimated_n": 483,
                    "skipped_n": 9208,
                    "by_channel": {
                        "five_year": {
                            "estimated_n": 478,
                            "five_year_backtest": True,
                            "mean_sharpe": 0.24,
                            "mean_total_return": 0.0706,
                            "mean_drawdown": 0.12,
                            "mean_win_rate": None,
                            "zh": "五年",
                        },
                        "short_paper": {
                            "estimated_n": 5,
                            "five_year_backtest": False,
                            "mean_total_return": 0.012,
                            "mean_drawdown": 0.04,
                            "zh": "隔离纸面",
                        },
                    },
                },
            },
        },
        strategy_id="rsi14_mr",
        sleeve_id="us_equity",
        market_state="stress",
        snapshot_id="snap_primary",
    )
    assert draft["total_return"] == pytest.approx(0.0706)
    assert draft["drawdown"] == pytest.approx(0.12)
    assert draft["win_rate"] is None
    saved = store.write(draft, db=db)
    assert saved["summary"]["return"] == pytest.approx(0.0706)
    assert saved["summary"]["drawdown"] == pytest.approx(0.12)
    assert saved["summary"]["win_rate"] is None
    text = saved["summary"]["text"]
    assert "五年通道 478" in text
    assert "隔离纸面 5" in text
    assert "分开签署" in text
    assert "胜率未计算" in text
    assert "胜率 0.00%" not in text
    assert saved["proposal"]["status"] == "proposed"
    assert not saved["proposal"]["granted_scopes"]
    stage = db.get_self_improve_stage(saved["proposal"]["stage_id"])
    assert stage["status"] == "proposed"


def test_wide_sample_empty_five_year_does_not_stamp_zero_win_rate(tmp_path: Path):
    store = ReportStore(tmp_path)
    draft = report_from_backtest_metrics(
        {
            "total_return": -0.0407,
            "max_drawdown": 0.456,
            "win_rate": 0.0,
            "sharpe": -0.2,
            "equity_curve": [1.0, 0.95],
            "reasons": [],
            "mining_estimate": {
                "source": "mining_universe_as_of",
                "summary": {
                    "kind": "mining_estimate_summary",
                    "source": "mining_universe_as_of",
                    "as_of": "2026-11-13",
                    "n": 9691,
                    "estimated_n": 3,
                    "skipped_n": 9688,
                    "by_channel": {
                        "five_year": {
                            "estimated_n": 0,
                            "five_year_backtest": True,
                            "mean_win_rate": None,
                            "zh": "五年",
                        },
                        "short_paper": {
                            "estimated_n": 3,
                            "five_year_backtest": False,
                            "mean_total_return": 0.012,
                            "zh": "隔离纸面",
                        },
                    },
                },
            },
        },
        strategy_id="rsi14_mr",
        sleeve_id="us_equity",
        market_state="stress",
        snapshot_id="snap_primary",
    )
    assert draft["win_rate"] is None
    saved = store.write(draft)
    text = saved["summary"]["text"]
    assert "胜率未计算" in text
    assert "胜率 0.00%" not in text


def test_drawdown_report_feeds_rsi_proposal_without_hard_stop(tmp_path: Path):
    rt = _runtime(tmp_path)
    store = ReportStore(tmp_path)
    loud = store.write(
        _draft(strategy_id="rsi14_mr", sleeve_id="crypto_spot", drawdown=0.12),
        db=rt.db,
    )
    assert loud["rsi_verdict"]["verdict"] == "factor_failure"
    diag = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "synthetic"},
        drawdown_reports=store.search()["rows"],
    )
    assert diag["rsi_drawdown"]
    assert diag["rsi_drawdown"][0]["verdict"] == "factor_failure"
    assert diag["rsi_drawdown"][0]["hard_stop"] is False
    assert any("须人准许" in note for note in diag["next_human"])
    proposed = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert proposed["ok"] is True
    inventory = proposed["stage"]["inventory"]
    assert inventory["rsi_drawdown"][0]["verdict"] == "factor_failure"
    assert inventory["requires_human"] is True
    assert proposed["stage"]["status"] == "proposed"
    assert not proposed["stage"].get("granted_scopes")
    assert rt.kill.tripped is False
