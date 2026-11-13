from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pulsar.config import Settings
from pulsar.dev.reflux import append_diary_note
from pulsar.research.archive import memories_for_research
from pulsar.research.experiments import archive_failure, register_experiment, search_records
from pulsar.research.failures import kin_of_failures, record_failure
from pulsar.research.report import ReportStore, ResearcherReadOnly
from pulsar.backtest.gates import GateReport
from pulsar.research.rsi.family import FactorSpec
from pulsar.research.second_sandbox import dump_spec
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _spec(kind="rsi_mean_reversion", fid="rsi14_mr"):
    return FactorSpec(
        id=fid,
        name="RS Index(14)",
        family="rsi",
        kind=kind,
        params={"period": 14, "oversold": 30, "overbought": 70},
        description="seed",
        complexity=1,
        source="Wilder 1978",
    )


def test_shared_search_by_strategy_time_and_market_state(tmp_path: Path):
    rt = _runtime(tmp_path)
    register_experiment(
        tmp_path,
        {
            "strategy_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "market_state": "range",
            "created": "2026-10-01T00:00:00+00:00",
            "total_return": 0.02,
            "drawdown": 0.03,
            "applicability": {
                "sleeve_id": "crypto_spot",
                "symbol": "BTCUSDT",
                "market_state": "range",
                "note": "这一段行情上的观察，不是永久禁令。",
            },
        },
    )
    register_experiment(
        tmp_path,
        {
            "strategy_id": "macd_hist",
            "sleeve_id": "us_equity",
            "market_state": "trend",
            "created": "2026-11-01T00:00:00+00:00",
            "total_return": 0.1,
        },
    )
    store = ReportStore(tmp_path)
    store.write(
        {
            "strategy_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "market_state": "range",
            "created": "2026-10-15T00:00:00+00:00",
            "total_return": 0.04,
            "drawdown": 0.02,
            "win_rate": 0.5,
        },
        db=rt.db,
    )
    found = rt.search_experiments(strategy_id="rsi14_mr", market_state="range")
    assert found["rows"]
    assert all(row["strategy_id"] == "rsi14_mr" for row in found["rows"])
    assert all(row["market_state"] == "range" for row in found["rows"])
    early = rt.search_experiments(end="2026-10-10T00:00:00+00:00")
    assert [row["strategy_id"] for row in early["rows"] if row.get("source") == "experiment"] == [
        "rsi14_mr"
    ]
    notes = {str((row.get("applicability") or {}).get("note") or "") for row in found["rows"]}
    assert any("不是永久禁令" in note for note in notes)


def test_failure_archive_keeps_market_state_not_a_hard_ban(tmp_path: Path):
    rt = _runtime(tmp_path)
    spec = _spec(kind="rsi_slope", fid="rsi14_slope")
    archive_failure(
        rt.db,
        spec,
        "crypto_spot",
        "holdout_did_not_beat_incumbent",
        market_state="stress",
        conditions={"symbol": "BTCUSDT", "market_state": "stress"},
        data_dir=tmp_path,
    )
    rows = memories_for_research(rt.db, "crypto_spot", 4, ["rsi14_slope"])
    assert rows[0]["market_state"] == "stress"
    assert "不是把参数写死" in str(rows[0].get("conditions") or rows[0].get("why") or "")
    kin = kin_of_failures(_spec(kind="rsi_slope", fid="rsi14_slope_fast"), rows)
    assert kin is not None
    still = kin_of_failures(_spec(kind="macd_hist", fid="macd_hist"), rows)
    assert still is None
    found = search_records(tmp_path, rt.db, strategy_id="rsi14_slope", market_state="stress")
    assert any(row["source"] == "failure" for row in found["rows"])
    archive = rt.search_archive(factor_id="rsi14_slope")
    assert archive["failures"][0]["market_state"] == "stress"
    assert archive["experiments"]


def test_shared_ledger_is_not_reflux_or_chat_memory(tmp_path: Path):
    rt = _runtime(tmp_path)
    append_diary_note(
        tmp_path,
        session_id="sess_dev",
        title="回流草稿",
        summary="开发侧回流不应进入实验登记",
        kind="draft",
    )
    rt.db.add_pulse_memory("对话记忆", "只属于某一个研究员会话")
    register_experiment(
        tmp_path,
        {
            "strategy_id": "rsi14_mr",
            "sleeve_id": "crypto_spot",
            "market_state": "mixed",
        },
    )
    found = search_records(tmp_path, rt.db, strategy_id="rsi14_mr")
    blob = str(found)
    assert "开发侧回流" not in blob
    assert "某一个研究员会话" not in blob
    reader = ResearcherReadOnly(ReportStore(tmp_path))
    with pytest.raises(ValueError):
        reader.read_at("grant", "rpt_none")


def test_research_failure_lands_in_shared_archive(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)

    def fake_evaluate(spec, bars, fee, baseline):
        if spec.id == "rsi14_mr" or spec.kind == "noise":
            return GateReport(
                True,
                ["baseline_reference"],
                {
                    "sharpe": 0.2,
                    "is_baseline": True,
                    "total_return": 0.01,
                    "max_drawdown": 0.01,
                    "excess_sharpe": 0.0,
                },
            )
        return GateReport(
            False,
            ["did_not_beat_rsi14_baseline"],
            {
                "sharpe": -0.9,
                "excess_sharpe": -0.4,
                "total_return": -0.1,
                "max_drawdown": 0.2,
            },
        )

    monkeypatch.setattr("pulsar.promotion.machine.evaluate_factor", fake_evaluate)
    result = rt.research(
        sleeve_ids=("crypto_spot",),
        factor_ids=("rsi14_slope",),
        place_fills=False,
    )
    assert result[0]["ok"] is True
    found = rt.search_experiments(strategy_id="rsi14_slope")
    failures = [row for row in found["rows"] if row.get("source") == "failure"]
    assert failures
    notes = " ".join(str((row.get("applicability") or {}).get("note") or "") for row in failures)
    assert "不是把参数写死" in notes
    assert any(row.get("market_state") for row in failures)


def test_decay_alert_registers_a_shared_experiment(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    spec = _spec()
    rt.ensure_seed_asteroids()
    rt.db.set_promotion(spec.id, "crypto_spot", "paper", "test")
    rt.db.upsert_sandbox_freeze(
        "ast_rsi14_mr_crypto_spot",
        spec.id,
        "crypto_spot",
        {"legs": [dump_spec(spec)], "kind": spec.kind, "params": dict(spec.params or {})},
        datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat(),
    )
    monkeypatch.setattr(
        "pulsar.research.decay.observe_version",
        lambda *_args, **_kwargs: {
            "total_return": -0.18,
            "max_drawdown": 0.12,
            "win_rate": 0.2,
            "sharpe": -0.5,
            "excess_sharpe": -0.2,
            "equity_curve": [1.0, 0.88],
            "packet": {"sandbox": "second", "decay": True},
            "symbol": "BTCUSDT",
        },
    )
    rt.monitor_decay(force=True)
    later = datetime.now(timezone.utc) + timedelta(days=30)
    out = rt.monitor_decay(now=later, force=True)
    assert out["alerts"]
    found = rt.search_experiments(strategy_id="rsi14_mr")
    assert any(row.get("report_id") == out["reports"][0]["report_id"] for row in found["rows"])
    proposed = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert proposed["stage"]["inventory"]["rsi_drawdown"][0]["hard_stop"] is False
    assert proposed["stage"]["status"] == "proposed"
