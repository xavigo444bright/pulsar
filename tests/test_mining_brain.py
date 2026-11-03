from pathlib import Path

from pulsar.backtest.gates import GateReport
from pulsar.config import Settings
from pulsar.promotion.machine import PromotionRecord
from pulsar.research.brain import coerce_next_action, journal_for
from pulsar.research.rsi.family import BASELINE_ID, SEEDS
from pulsar.research.rsi.miner import EXTRA_SPECS
from pulsar.runtime import build_runtime

SLOPE = next(spec for spec in SEEDS if spec.id == "rsi14_slope")
BASE = next(spec for spec in SEEDS if spec.id == BASELINE_ID)
NOISE = next(spec for spec in EXTRA_SPECS if spec.kind == "noise")


def test_brain_cannot_promote_or_unretire(tmp_path: Path):
    rejected = PromotionRecord(SLOPE, "crypto_spot", "rejected", "did_not_beat_rsi14_baseline", GateReport(False, ["did_not_beat_rsi14_baseline"], {}))
    paper = PromotionRecord(SLOPE, "crypto_spot", "paper", "passed_sleeve_gates:crypto_spot", GateReport(True, [], {"excess_sharpe": 0.4}))
    noise = PromotionRecord(NOISE, "crypto_spot", "rejected", "rejected_family_or_noise", GateReport(False, ["rejected_family_or_noise"], {}))
    base = PromotionRecord(BASE, "crypto_spot", "candidate", "baseline_reference", GateReport(True, ["baseline_reference"], {"is_baseline": True}))
    assert coerce_next_action("keep", rejected) == "revise"
    assert coerce_next_action("retire", paper) == "keep"
    assert coerce_next_action("keep", noise) == "retire"
    assert coerce_next_action("retire", base) == "keep"


def test_research_writes_mining_journal(tmp_path: Path):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_fx_usd_cny=7.25)
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    rt.patch_asteroid(aid, {"hypothesis": "等拐头再买，这是我改过的假设。"})
    result = rt.research(asteroid_id=aid)
    detail = result[0]["detail"]
    assert detail["mining"]
    assert all("narrative" not in row for row in detail["mining"])
    got = rt.get_asteroid(aid)
    mining = got["asteroid"]["mining"]
    assert mining == got["mining"]
    assert got["asteroid"]["default_name"]
    assert "等拐头再买" in got["asteroid"]["hypothesis"]
    assert "等拐头再买" in mining["thesis"]
    assert mining["narrative"]
    assert mining["next_action"] in {"keep", "revise", "retire"}
    assert isinstance(mining["claim_holds"], float)
    assert mining["chain"]
    assert got["asteroid"]["evidence"]["mining"]["narrative"] == mining["narrative"]
    ov = rt.overview()
    row = next(item for item in ov["asteroids"] if item["id"] == aid)
    assert row["default_name"]
    assert row["mining_next"] in {"keep", "revise", "retire"}


def test_journal_noise_never_keep():
    rec = PromotionRecord(NOISE, "us_equity", "rejected", "rejected_family_or_noise", GateReport(False, ["rejected_family_or_noise"], {"tape": "synthetic"}))
    note = journal_for(rec, "random", coerce_next_action("keep", rec))
    assert note["next_action"] == "retire"
    assert "噪声" in note["narrative"]
