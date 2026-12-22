from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import LIVE_CONFIRM_PHRASE, Settings
from pulsar.mcp_server import mcp_call
from pulsar.recursive_self_improvement import ABSOLUTE_DENY, DEFAULT_SCOPES, sanitize_scopes
from pulsar.recursive_self_improvement.stage import expected_met
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, **extra)
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_continuation_stays_inside_one_grant():
    from pulsar.recursive_self_improvement.evolve import continuation_decision

    base = dict(
        granted={"research", "briefing"},
        rounds_done=1,
        max_rounds=2,
        killed=False,
        next_bottleneck_id="sentiment_feed",
        lessons_written=2,
        live_changed=False,
    )
    ok, reason = continuation_decision(**base)
    assert ok is True
    assert reason == "read_lessons"
    stopped, why = continuation_decision(**{**base, "max_rounds": 1})
    assert stopped is False
    assert why == "max_rounds"
    stopped, why = continuation_decision(**{**base, "next_bottleneck_id": "human_gap"})
    assert why == "human_gap"
    stopped, why = continuation_decision(**{**base, "killed": True})
    assert why == "kill"
    stopped, why = continuation_decision(**{**base, "granted": {"briefing"}})
    assert why == "research_not_granted"
    stopped, why = continuation_decision(**{**base, "live_changed": True})
    assert why == "live_moved"
    stopped, why = continuation_decision(**{**base, "rounds_done": 2, "max_rounds": 3})
    assert why == "one_continuation"


def test_expected_met_ignores_noop_harness():
    assert (
        expected_met(
            {
                "harness": [{"kept": True, "holdout_before": 1.0, "holdout_after": 1.0}],
                "backtests": [],
                "trade": {},
            }
        )
        is False
    )
    assert (
        expected_met(
            {
                "harness": [{"kept": True, "holdout_before": 1.0, "holdout_after": 1.2}],
                "backtests": [],
                "trade": {},
            }
        )
        is True
    )


def test_sanitize_strips_absolute_gates():
    granted, denied = sanitize_scopes(
        ["research", "disable_kill", "raise_limits", "divert_funds", "enable_live", "paper_trade", "not_a_scope"]
    )
    assert granted == ["research", "paper_trade"]
    assert "disable_kill" in denied
    assert "enable_live" in denied
    assert "not_a_scope" in denied
    for name in ABSOLUTE_DENY:
        _, blocked = sanitize_scopes([name])
        assert name in blocked


def test_propose_quotes_resources_and_does_not_trade(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    live_before = rt.settings.live_enabled()
    out = rt.propose_self_improve(mode="thrifty")
    assert out["ok"] is True
    stage = out["stage"]
    assert stage["status"] == "proposed"
    assert stage["id"].startswith("sis_")
    assert "收益" in stage["goal"]
    assert "paper_trade" in stage["requested_scopes"]
    assert "live_trade" not in stage["requested_scopes"]
    assert stage["resources"]["max_rounds"] >= 1
    horses = int(stage["resources"]["est_horses"])
    matches = int(stage["resources"]["est_matches"])
    assert horses >= 8
    assert matches >= horses
    assert stage["resources"]["max_seconds"] >= 45 + 10 * matches
    assert any("舆情" in gap for gap in (stage["inventory"]["gaps"] or []))
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert rt.settings.live_enabled() is live_before is False
    ov = rt.overview()
    assert ov["self_improve"]["stage"]["id"] == stage["id"]
    assert ov["kill"]["tripped"] is False


def test_run_without_grant_fails(tmp_path: Path):
    rt = _runtime(tmp_path)
    proposed = rt.propose_self_improve()
    stage_id = proposed["stage"]["id"]
    out = rt.run_self_improve(stage_id)
    assert out["ok"] is False
    assert out["reason"] == "not_granted"
    assert rt.db.get_self_improve_stage(stage_id)["status"] == "proposed"
    assert rt.db.fetchall("SELECT id FROM orders") == []


def test_grant_denies_absolute_and_does_not_enable_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    kill_before = rt._kill_public()
    limits_before = rt.overview()["limits"]
    stage_id = rt.propose_self_improve()["stage"]["id"]
    out = rt.grant_self_improve(
        stage_id,
        ["paper_trade", "briefing", "disable_kill", "enable_live", "divert_funds", "live_trade"],
    )
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False
    granted = out["stage"]["granted_scopes"]
    denied = out["stage"]["denied_scopes"]
    assert "paper_trade" in granted
    assert "live_trade" in denied
    assert "disable_kill" in denied
    assert "enable_live" in denied
    assert rt._kill_public()["tripped"] == kill_before["tripped"]
    assert rt.overview()["limits"] == limits_before


def test_grant_without_paper_trade_leaves_orders(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["watchlist", "briefing", "research"])
    assert out["ok"] is True
    briefing = out["briefing"]
    assert briefing["trade"]["fills_delta"] == 0
    assert briefing["live_opened_by_loop"] is False
    assert briefing["live_enabled_after"] is False
    assert any(step["id"] == "research" and step["status"] == "done" for step in briefing["steps"])
    assert briefing["continued"] is False
    assert briefing["continuation"]["reason"] == "max_rounds"
    assert not any(step["id"] == "continue_research" for step in briefing["steps"])
    assert any(step["id"] == "sentiment" and step["status"] == "skipped" for step in briefing["steps"])
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert rt.settings.live_enabled() is False


def test_granted_research_reads_lessons_and_runs_one_more_round(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_improve_max_rounds=2, pulsar_improve_max_seconds=120)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    live_before = rt.settings.live_enabled()
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["research", "briefing"])
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is live_before is False
    briefing = out["briefing"]
    assert briefing["rounds"] == 2
    assert briefing["continued"] is True
    assert briefing["continuation"]["reason"] == "read_lessons"
    assert briefing["continuation"]["read_lessons"] >= 1
    diagnose = next(step for step in briefing["steps"] if step["id"] == "continue_diagnose")
    assert diagnose["n"] >= 1
    assert any(step["id"] == "continue_research" and step["status"] == "done" for step in briefing["steps"])
    assert any(step["id"] == "continue_backtest" and step["status"] == "skipped" for step in briefing["steps"])
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    again = rt.run_self_improve(stage_id)
    assert again["ok"] is False
    assert again["reason"] == "already_finished"


def test_kill_blocks_the_extra_round(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_improve_max_rounds=2, pulsar_improve_max_seconds=120)
    rt.trip("test_kill")
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["research", "briefing"])
    assert out["ok"] is True
    assert out["briefing"]["continued"] is False
    assert out["briefing"]["continuation"]["reason"] == "kill"
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False
    assert not any(step["id"] == "continue_research" for step in out["briefing"]["steps"])


def test_grant_paper_trade_may_fill_but_never_opens_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    live_before = rt.settings.live_enabled()
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id, ["research", "paper_trade", "briefing"])
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is live_before is False
    assert out["briefing"]["trade"]["live_used"] is False
    public = rt.self_improve_public(stage_id)
    assert public["stage"]["status"] == "done"
    assert public["stage"]["briefing"]["goal"]


def test_wake_chat_proposes_grant_chat_runs(tmp_path: Path):
    rt = _runtime(tmp_path)
    wake = rt.handle_chat("唤醒递归自我改进")
    assert wake["tool"] == "propose_self_improve"
    assert "准许开工" in wake["reply"]
    stage = wake["data"]["stage"]
    granted = rt.grant_and_run_self_improve(stage["id"], ["briefing", "watchlist"])
    assert granted["ok"] is True
    brief = rt.handle_chat("阶段简报")
    assert brief["tool"] == "self_improve_briefing"
    assert "简报" in brief["reply"] or "阶段" in brief["reply"]


def test_api_and_mcp_surface(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/")
    assert home.status_code == 200
    assert 'id="pulse-self-improve"' not in home.text
    assert "self-improve-card" in home.text
    assert "准许这一轮" in home.text
    assert "暂不执行" in home.text
    assert "递归自我改进 · 报备审批" in home.text
    assert "永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。" in home.text
    assert 'id="self-improve-status"' in home.text
    assert "self-improve-dialog" in home.text
    assert "self-improve-schedule" in home.text
    assert "asteroid-grokbot" not in home.text
    assert "准许开工" in home.text
    assert "self-improve-steps" in home.text
    assert "self-improve-plan" in home.text
    assert "tape-sentiment" in home.text
    assert "舆情笔记（不作因子）" in home.text
    assert "/v1/self-improve" in home.text
    assert "/start" in home.text
    assert "/dismiss" in home.text
    proposed = client.post("/v1/self-improve", json={"mode": "thrifty"}).json()
    assert proposed["ok"] is True
    stage_id = proposed["stage"]["id"]
    listed = client.get("/v1/self-improve").json()
    assert listed["stage"]["id"] == stage_id
    refused = client.post(f"/v1/self-improve/{stage_id}/run")
    assert refused.status_code == 400
    started = client.post(
        f"/v1/self-improve/{stage_id}/start",
        json={"scopes": ["briefing", "watchlist"]},
    ).json()
    assert started["ok"] is True
    assert started["briefing"]["live_opened_by_loop"] is False
    ov = client.get("/v1/overview").json()
    assert ov["live_enabled"] is False
    assert ov["self_improve"]["stage"]["status"] == "done"
    man = client.get("/mcp/manifest").json()
    names = {row["name"] for row in man["tools"]}
    assert "propose_self_improve" in names
    assert "self_improve_briefing" in names
    assert "grant_self_improve" not in names
    mcp = mcp_call(rt, "propose_self_improve", {"mode": "thrifty"})
    assert mcp["ok"] is True
    assert mcp["stage"]["status"] == "proposed"
    assert mcp["stage"]["id"] != stage_id
    try:
        mcp_call(rt, "grant_self_improve", {"stage_id": stage_id})
        raise AssertionError("mcp must not grant")
    except (KeyError, PermissionError):
        pass


def test_live_already_on_still_cannot_be_opened_by_loop(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_live=True, pulsar_live_confirm=LIVE_CONFIRM_PHRASE)
    assert rt.settings.live_enabled() is True
    proposed = rt.propose_self_improve()
    assert "live_trade" not in proposed["stage"]["requested_scopes"]
    out = rt.grant_and_run_self_improve(proposed["stage"]["id"], ["briefing", "live_trade"])
    assert out["ok"] is True
    assert out["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is True
    assert out["briefing"]["trade"]["live_used"] is False
    assert "live_trade" not in (out["stage"]["granted_scopes"] or [])
    assert "live_trade" in (out["stage"]["denied_scopes"] or [])


def test_default_scopes_omit_live():
    from pulsar.recursive_self_improvement import GRANTABLE, STANDING_SCOPES
    assert "live_trade" not in DEFAULT_SCOPES
    assert "live_trade" not in GRANTABLE
    assert "paper_trade" in DEFAULT_SCOPES
    assert "catalog_propose" in DEFAULT_SCOPES
    assert "catalog_propose" in STANDING_SCOPES
    assert "shell" not in STANDING_SCOPES


def test_run_picks_sleeve_symbols_and_backtests_mix(tmp_path: Path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    import numpy as np

    from pulsar.ports.market import Bar

    rt = _runtime(tmp_path)
    # 现货回测严格禁空（allow_short=False）后，喂一段明确多头波段合成 K 线，
    # 让至少 2 只目录因子在真实纯多头口径下打败 RSI(14) 并触发多因子组合流程。
    rng = np.random.default_rng(1)
    idx = np.arange(800, dtype=float)
    rets = 0.0008 + 0.0022 * np.sin(idx / 45.0) + rng.normal(0.0, 0.005, size=800)
    closes = 30000.0 * np.cumprod(1.0 + rets)
    t0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    long_bars = [
        Bar(
            ts=t0 + timedelta(hours=i),
            open=float(px),
            high=float(px * 1.004),
            low=float(px * 0.996),
            close=float(px),
            volume=100.0,
        )
        for i, px in enumerate(closes)
    ]
    binance = rt.markets.get("binance_spot")
    orig_candles = binance.candles

    def _candles(symbol: str, timeframe: str = "1h", limit: int = 1000):
        if symbol == "BTCUSDT":
            return list(long_bars[-min(len(long_bars), int(limit)) :])
        return orig_candles(symbol, timeframe=timeframe, limit=limit)

    monkeypatch.setattr(binance, "candles", _candles)
    stage_id = rt.propose_self_improve(mode="thrifty")["stage"]["id"]
    out = rt.grant_and_run_self_improve(stage_id)
    assert out["ok"] is True
    briefing = out["briefing"]
    pick = next(step for step in briefing["steps"] if step["id"] == "pick")
    assert "BTCUSDT" in pick["symbols"]
    assert "AAPL" not in pick["symbols"]
    indicators = next(step for step in briefing["steps"] if step["id"] == "indicators")
    assert "rsi14_mr" in (indicators.get("factors") or [])
    mix = next(step for step in briefing["steps"] if step["id"] == "multifactor")
    assert mix["status"] == "done"
    assert any(str(aid).startswith("ast_mix_") for aid in (mix.get("asteroid_ids") or []))
    assert "确认" in str(mix.get("note") or "")
    backtests = briefing["backtests"]
    assert any(str(row.get("asteroid_id") or "").startswith("ast_rsi14_mr") for row in backtests)
    # 新组组合须脉冲确认后才回测；本阶段只记下未确认，不当真跑通。
    assert any(row.get("mix") and row.get("reason") == "asteroid_unconfirmed" for row in backtests)
    assert not any(row.get("mix") and row.get("ok") for row in backtests)
    assert rt.list_pending_asteroids()["pending_n"] >= 1
    assert out["stage"]["status"] == "done"
    assert out["live_opened_by_loop"] is False
    public = rt.self_improve_public(stage_id)
    assert public["stage"]["briefing"]["steps"]
    assert briefing["bottleneck"]["id"]
    assert briefing["memory_written"] is True
    assert any(step["id"] == "diagnose" and step["status"] == "done" for step in briefing["steps"])
    assert any(step["id"] == "remember" and step["status"] == "done" for step in briefing["steps"])
    spec = rt.get_harness("crypto_spot")
    assert spec.memory_topk == 20
    assert spec.notes
    assert rt.db.list_self_improve_lessons(4)
    nxt = rt.propose_self_improve()
    diag = (nxt["stage"]["inventory"] or {}).get("diagnosis") or {}
    assert (diag.get("read_lessons") or 0) >= 1
    assert (briefing.get("next_bottleneck") or {}).get("id")
    assert (briefing.get("next_bottleneck") or {}).get("id") != briefing["bottleneck"]["id"]
    assert (diag.get("bottleneck") or {}).get("id") == briefing["next_bottleneck"]["id"]


def test_diagnose_names_glue_then_moves_bottleneck():
    from pulsar.recursive_self_improvement.evolve import diagnose

    first = diagnose(
        sleeves=("crypto_spot", "us_equity"),
        sleeve_tapes={"crypto_spot": "binance_public", "us_equity": "synthetic"},
        kill=False,
        live_enabled=False,
        lessons=[],
        pulse_memories=[],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={},
        watch_rows=[],
        rejected_factors=[],
    )
    assert first["bottleneck"]["id"] == "glue_watch_to_research"
    assert first["focus_sleeves"] == ["crypto_spot"]
    assert any("舆情" in gap for gap in first["gaps"])
    after_glue = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[{"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"}],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
    )
    assert after_glue["bottleneck"]["id"] == "sentiment_feed"
    synthetic = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "synthetic"},
        kill=False,
        live_enabled=False,
        lessons=[],
        pulse_memories=[],
        custom_watches=[],
        paper_factors=[],
        mixes=[],
        harness_notes={},
        watch_rows=[],
        rejected_factors=[],
    )
    assert synthetic["bottleneck"]["id"] == "no_real_tape"
    second = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[{"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"}],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert second["bottleneck"]["id"] == "selection_defaults"
    third = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[
            {"lesson": "LESSON:did:glue_watch_to_research"},
            {"lesson": "LESSON:did:selection_defaults"},
            {"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"},
            {"lesson": "LESSON:focus:crypto_spot:ETHUSDT 扫描里优于主标的 BTCUSDT"},
        ],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert third["bottleneck"]["id"] == "paper_focus"
    assert "ETHUSDT" in (third["bottleneck"].get("why") or "")
    fourth = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[
            {"lesson": "LESSON:did:glue_watch_to_research"},
            {"lesson": "LESSON:did:selection_defaults"},
            {"lesson": "LESSON:did:paper_focus"},
            {"lesson": "LESSON:acted:focus:crypto_spot:ETHUSDT"},
            {"lesson": "LESSON:focus:crypto_spot:ETHUSDT 扫描里优于主标的 BTCUSDT"},
            {"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"},
        ],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert fourth["bottleneck"]["id"] not in {
        "glue_watch_to_research",
        "selection_defaults",
        "paper_focus",
        "sentiment_feed",
    }


def test_diagnose_drops_cross_sleeve_focus():
    from pulsar.recursive_self_improvement.evolve import diagnose, rank_watch_symbols
    from pulsar.sleeves import infer_sleeve, symbol_fits_sleeve, watchlist_for

    assert infer_sleeve("RKLB") == "us_equity"
    assert infer_sleeve("BTCUSDT") == "crypto_spot"
    assert not symbol_fits_sleeve("crypto_spot", "RKLB")
    assert "RKLB" not in watchlist_for("crypto_spot", ["RKLB", "ETHUSDT"])
    assert "ETHUSDT" in watchlist_for("crypto_spot", ["RKLB", "ETHUSDT"])
    ranked = rank_watch_symbols(
        [{"sleeve_id": "crypto_spot", "symbol": "RKLB", "change_pct": 90.0, "rsi14": 80.0}],
        ("crypto_spot",),
        [("crypto_spot", "RKLB"), ("crypto_spot", "ETHUSDT")],
    )
    assert "RKLB" not in ranked
    assert ranked[0] == "ETHUSDT"
    mixed = diagnose(
        sleeves=("crypto_spot",),
        sleeve_tapes={"crypto_spot": "binance_public"},
        kill=False,
        live_enabled=False,
        lessons=[
            {"lesson": "LESSON:did:glue_watch_to_research"},
            {"lesson": "LESSON:did:selection_defaults"},
            {"lesson": "LESSON:research_ignores_watch 晋升仍只看主标的"},
            {"lesson": "LESSON:focus:crypto_spot:RKLB 扫描里优于主标的 BTCUSDT"},
            {"lesson": "LESSON:focus:crypto_spot:ETHUSDT 扫描里优于主标的 BTCUSDT"},
        ],
        pulse_memories=[{"title": "递归自我改进"}],
        custom_watches=[{"sleeve_id": "crypto_spot", "symbol": "RKLB"}],
        paper_factors=[
            {"factor_id": "rsi7_mr", "state": "paper"},
            {"factor_id": "rsi_div20", "state": "paper"},
        ],
        mixes=[{"id": "ast_mix_crypto_spot_x"}],
        harness_notes={"crypto_spot": "plan"},
        watch_rows=[{"sleeve_id": "crypto_spot", "symbol": "RKLB", "change_pct": 12.0}],
        rejected_factors=[],
        sentiment_ready=True,
    )
    assert mixed["bottleneck"]["id"] == "paper_focus"
    assert "ETHUSDT" in (mixed["bottleneck"].get("why") or "")
    assert "RKLB" not in (mixed["bottleneck"].get("why") or "")
    assert mixed["preferred_focus"] == [{"sleeve_id": "crypto_spot", "symbol": "ETHUSDT"}]
    assert "RKLB" not in (mixed.get("ranked_symbols") or [])


def test_self_improve_card_state_machine_and_dead_code_cleanup():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) 死模板、死样式与死 token 已彻底移除
    assert 'id="self-improve-briefing-card"' not in html
    assert ".self-improve-briefing-card .fact-row" not in html
    assert ".self-improve-briefing-card [data-steps]" not in html
    assert "--quote-dot-all-deep" not in html

    # 2) cancelled 与 dismissed 明确拆分，且支持 running + cancel_requested 正在停止
    state_fn = html.split("function selfImproveCardState(", 1)[1].split("function selfImproveSleevesZh(", 1)[0]
    assert 'if (s === "dismissed") return "dismissed";' in state_fn
    assert 'if (s === "cancelled") return "cancelled";' in state_fn
    assert 'dismissed: "已暂缓"' in state_fn
    assert 'cancelled: "已停止"' in state_fn
    assert 'if (state === "running" && cancelling) return "正在停止";' in state_fn
    assert "cancel_requested" in state_fn
    assert "本轮报备已暂缓，未执行，不会打开主网。" in html
    assert "本轮已中途停下，未打开主网。" in html
    assert "已发出停止请求，等待当前步骤收尾" in html

    # 3) si-stop 分支仅在真正进入终态时停止轮询，非终态保持/继续轮询以拿回最终简报
    stop_branch = html.split('if (action === "si-stop")', 1)[1].split("function selfImprovePackFrom(", 1)[0]
    assert "if (selfImproveIsTerminal(st))" in stop_branch
    assert "watchSelfImproveCard(card, proposalId)" in stop_branch
    assert "stopAllSelfImproveCardPolls();" in html

    # 4) 全通道断开（state=stopped 且 not_subscribed 非空）同样展示明细原因
    paint_qs = html.split("function paintQuoteStream(", 1)[1].split("async function loadQuoteStream(", 1)[0]
    assert 'info.state === "stopped" && missedRows.length > 0' in paint_qs


def test_thinking_live_step_and_session_keepalive_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) 思考折叠栏实时步骤副标 .thinking-live-step
    assert "--session-running-dot: #2BB8C4;" in html
    assert "--session-running-dot-size: 7px;" in html
    assert '<span class="thinking-live-step"></span>' in html
    assert ".thinking-live-step {" in html
    assert ".thinking-live-step:empty { display: none; }" in html
    assert "function setThinkingLiveStep(" in html
    phase_fn = html.split("function setThinkingPhase(", 1)[1].split("const GOAL_STATE_ZH", 1)[0]
    assert 'setThinkingLiveStep(details, "")' in phase_fn

    # 2) 按会话 ID 保活执行中状态 activeChatTurns，不因切会话强杀后台流
    assert "const activeChatTurns = new Map();" in html
    assert "let sending = false;" not in html
    assert "let chatAbort = null;" not in html
    new_fn = html.split("async function newPulseSession()", 1)[1].split("async function openPulseSession(", 1)[0]
    assert "abortChat(" not in new_fn
    open_fn = html.split("async function openPulseSession(", 1)[1].split("async function restorePulseSession(", 1)[0]
    assert "abortChat(" not in open_fn
    assert "attachActiveTurnForSession(id);" in open_fn

    # 3) 左侧会话列表运行中呼吸指示点 + data-running
    paint_sess = html.split("function paintSessions()", 1)[1].split("async function syncReplayedSelfImproveCards(", 1)[0]
    assert "activeChatTurns.has(row.id)" in paint_sess
    assert 'data-running="true"' in paint_sess
    assert 'class="session-running-dot"' in paint_sess
    assert "后台执行中" in paint_sess

    # 4) postChat 空会话同步占位防连发、建会话带 sessionSwitchSeq 防串台、去掉 __pending_ 恒真判定
    post_fn = html.split("async function postChat(", 1)[1].split("function handleSubmitText(", 1)[0]
    assert 'fetch(API + "/v1/sessions"' in post_fn
    assert "const startSeq = sessionSwitchSeq;" in post_fn
    assert post_fn.index("activeChatTurns.set(turnSessionId, turn);") < post_fn.index('fetch(API + "/v1/sessions"')
    assert "currentSessionId === oldId && startSeq === sessionSwitchSeq" in post_fn
    assert 'turn.sessionId.startsWith("__pending_")' in post_fn
    assert '|| turn.sessionId.startsWith("__pending_")' not in post_fn
    assert "const isCurrent = oldId === currentSessionId;" in post_fn
    assert "readChatStream(res.body, turn)" in post_fn
    assert "const stillHere = turn.sessionId === currentSessionId;" in post_fn
    assert "loadingSessionId === turn.sessionId" in post_fn

    # 5) 清空 logEl 前先 hideThinking() 摘除离屏 #thinking-row ID，且回放后自同步审批卡
    replay_fn = html.split("function replayMessages(", 1)[1].split("async function loadSessions()", 1)[0]
    assert replay_fn.index("hideThinking();") < replay_fn.index('logEl.innerHTML = "";')
    assert replay_fn.index("hideThinking();") >= 0
    assert new_fn.index("hideThinking();") < new_fn.index('logEl.innerHTML = "";')
    assert "syncReplayedSelfImproveCards();" in replay_fn
    sync_fn = html.split("async function syncReplayedSelfImproveCards()", 1)[1].split("function attachActiveTurnForSession(", 1)[0]
    assert "/v1/self-improve/" in sync_fn
    assert "watchSelfImproveCard(card, stageId);" in sync_fn


def test_self_improve_card_interrupted_resume_contract():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) CSS：暖琥珀 interrupted 状态样式、.self-improve-card-resume 主按钮、自转胶囊 interrupted 提示态
    assert '.self-improve-card[data-state="interrupted"]' in html
    assert '.self-improve-card-state[data-state="interrupted"]' in html
    assert ".self-improve-card-resume" in html
    assert '#self-improve-status[data-stage="interrupted"]' in html

    # 2) JS 状态机：interrupted 独立识别且返回「已中断」，不属于终态
    state_fn = html.split("function selfImproveCardState(", 1)[1].split("function selfImproveSleevesZh(", 1)[0]
    assert 'if (s === "interrupted") return "interrupted";' in state_fn
    assert 'interrupted: "已中断"' in state_fn
    term_line = html.split("function selfImproveIsTerminal(", 1)[1].split("}", 1)[0]
    assert "interrupted" not in term_line

    # 3) 渲染与交互：优先读 completed_steps_n、「从断点继续」(si-resume) + 「暂不继续」+ si-grant/si-resume 承接 interrupted
    assert 'class="self-improve-card-resume" data-action="si-resume"' in html
    assert "从断点继续" in html
    assert "暂不继续" in html
    assert "completed_steps_n" in html
    assert "interrupted_reason" in html
    assert "last_completed_step" in html
    grant_branch = html.split('if (action === "si-grant")', 1)[1].split('if (action === "si-resume")', 1)[0]
    assert 'st === "interrupted"' in grant_branch
    assert "data.interrupted" in grant_branch
    resume_branch = html.split('if (action === "si-resume")', 1)[1].split('if (action === "si-dismiss")', 1)[0]
    assert '/resume' in resume_branch
    assert "live: false" in resume_branch
    assert 'st === "interrupted"' in resume_branch
    assert "watchSelfImproveCard(card, proposalId);" in resume_branch
    assert ".self-improve-card-resume" in html.split("logEl.addEventListener(", 1)[1].split("});", 1)[0]

    # 4) 回放自同步与尘埃云状态胶囊支持 interrupted
    sync_fn = html.split("async function syncReplayedSelfImproveCards()", 1)[1].split("function attachActiveTurnForSession(", 1)[0]
    assert 'state !== "interrupted"' in sync_fn
    status_fn = html.split("function paintSelfImproveStatus(", 1)[1].split("function paintSelfImproveSchedule(", 1)[0]
    assert 'else if (status === "interrupted") { key = "interrupted"; text = "已中断"; }' in status_fn
