from pathlib import Path

from pulsar.agents.chat import format_season
from pulsar.config import Settings
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.season import schedule_horses, season_horses
from pulsar.research.sources import VALIDATED_SPECS, source_gap_notes
from pulsar.runtime import build_runtime


def test_catalog_includes_published_horses_and_source_gaps():
    ids = {spec.id for spec in season_horses()}
    assert "rsi14_mr" in ids
    assert "rsi_gs_2080" in ids
    assert "rsi_trend50" in ids
    assert "tsmom_480" in ids
    assert "sma_20_50" in ids
    assert all(spec.source for spec in VALIDATED_SPECS)
    notes = " ".join(source_gap_notes())
    assert "基本面" in notes
    assert "12 个月" in notes


def test_schedule_puts_noise_first_and_champion_last():
    horses = schedule_horses(season_horses(), BASELINE_ID)
    assert horses[0].kind == "noise"
    assert horses[-1].id == BASELINE_ID
    assert BASELINE_ID not in {spec.id for spec in horses[1:-1]}


def test_season_rsi14_is_seed_champion_and_can_lose(tmp_path: Path):
    rt = _runtime(tmp_path)
    assert rt.db.champion_factor("crypto_spot") is None
    rows = rt.run_family_season(sleeve_ids=("crypto_spot",), place_fills=False, max_matches=4)
    detail = rows[0]["detail"]
    assert detail["champions"]["crypto_spot"]
    champ = rt.db.champion_factor("crypto_spot")
    assert champ
    matches = detail["matches"]
    snaps = detail.get("snapshot_ids") or {}
    assert snaps
    assert all(str(value).startswith("snap_") for value in snaps.values())
    assert matches[0]["challenger"] == "noise_control"
    assert matches[0]["state"] == "rejected"
    assert not matches[0]["belt_changed"]
    if champ != BASELINE_ID:
        assert any(row.get("belt_changed") for row in matches)
    reply = format_season(rows[0])
    assert "种子冠军" in reply
    assert "基本面" in reply


def test_rule_chat_opens_season_for_survival_prompt(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)

    def fake_season(**kwargs):
        return [
            {
                "ok": True,
                "kind": "season",
                "detail": {
                    "champions": {"crypto_spot": "rsi14_mr"},
                    "matches": [{"note": "噪声对照，不能戴冠军。"}],
                    "paper": [],
                    "rejected": [],
                    "source_gaps": source_gap_notes(),
                    "data_gaps": [],
                },
            }
        ]

    monkeypatch.setattr(rt, "run_family_season", fake_season)
    events = list(rt._rule_chat_events("现在应该有优胜劣汰，不断生成新因子"))
    tools = [event.get("name") for event in events if event.get("type") == "tool"]
    assert "run_family_season" in tools
    done = next(event for event in events if event.get("type") == "done")
    reply = (done.get("result") or {}).get("reply", "")
    assert "种子冠军" in reply
    assert "基本面" in reply


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_improve_max_rounds=1,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)
