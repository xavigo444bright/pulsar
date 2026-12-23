"""Phase 3 Batch 3B 回归测试：M11 联网量化文献挖掘员 + M12 五维科研能力评测集 + M13 薄接线。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pulsar.agents.agenda import AGENDA_TOOLS, FORBIDDEN_PLAN_TOOLS
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    select_active_groups,
)
from pulsar.agents.pulse import LONG_TOOLS, TOOLS
from pulsar.api.app import create_app
from pulsar.cli import app as cli_app
from pulsar.config import Settings
from pulsar.evals import (
    eval_crash_recovery,
    eval_efficiency_and_hygiene,
    eval_lookahead_traps,
    eval_noise_rejection,
    eval_planted_alpha_and_branch,
    run_agent_evals,
)
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.alpha_dsl import compile_alpha_dsl
from pulsar.runtime import build_runtime
from pulsar.services.literature_miner import (
    fetch_arxiv_papers,
    mine_literature_hypotheses,
    parse_arxiv_atom,
    translate_paper_to_hypotheses,
)
from pulsar.services.research_loop import validate_hypothesis_schema


def _runtime(tmp_path: Path, name: str = "p3b.db"):
    settings = Settings(
        pulsar_db_path=tmp_path / name,
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _make_bars(
    closes: np.ndarray,
    *,
    start: datetime | None = None,
    step: timedelta = timedelta(hours=1),
) -> list[Bar]:
    t0 = start or datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [
        Bar(
            ts=t0 + step * i,
            open=float(px),
            high=float(px * 1.004),
            low=float(px * 0.996),
            close=float(px),
            volume=1500.0,
        )
        for i, px in enumerate(closes)
    ]


_SAMPLE_ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <title>ArXiv Query Results</title>
  <entry>
    <id>http://arxiv.org/abs/2405.01234v1</id>
    <updated>2024-05-03T12:00:00Z</updated>
    <published>2024-05-02T08:30:00Z</published>
    <title>Cross-Sectional Momentum and
      Volatility Scaling in Crypto Markets</title>
    <summary>We document persistent cross-sectional momentum and volatility scaling
      across liquid assets with disciplined turnover control.</summary>
    <author><name>Alice Quant</name></author>
    <author><name>Bob Researcher</name></author>
    <arxiv:primary_category term="q-fin.TR" scheme="http://arxiv.org/schemas/atom"/>
    <category term="q-fin.PM" scheme="http://arxiv.org/schemas/atom"/>
    <link href="http://arxiv.org/abs/2405.01234v1" rel="alternate" type="text/html"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2406.09876v1</id>
    <updated>2024-06-10T00:00:00Z</updated>
    <published>2024-06-09T14:00:00Z</published>
    <title>Short-Term Mean Reversion and Order Flow Volume Imbalance</title>
    <summary>Mean reversion oscillators combined with volume liquidity imbalance yield alpha.</summary>
    <author><name>Carol Alpha</name></author>
    <category term="q-fin.ST"/>
    <link href="http://arxiv.org/abs/2406.09876v1" rel="alternate" type="text/html"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2608.00001v1</id>
    <published>2026-08-01T00:00:00Z</published>
    <title>Future 2026 Basis Carry Paper</title>
    <summary>Published after cutoff date; must be strictly filtered by PIT as_of.</summary>
    <link href="http://arxiv.org/abs/2608.00001v1" rel="alternate" type="text/html"/>
  </entry>
</feed>
"""


def test_arxiv_atom_parsing_missing_fields_and_keyword_translation():
    # 1) 完整 Atom XML 解析
    papers = parse_arxiv_atom(_SAMPLE_ARXIV_XML)
    assert len(papers) == 3
    p0 = papers[0]
    assert p0["arxiv_id"] == "2405.01234v1"
    assert "\n" not in p0["title"]
    assert p0["title"] == "Cross-Sectional Momentum and Volatility Scaling in Crypto Markets"
    assert p0["published_at"] == "2024-05-02T08:30:00+00:00"
    assert p0["updated_at"] == "2024-05-03T12:00:00+00:00"
    assert p0["authors"] == ["Alice Quant", "Bob Researcher"]
    assert "q-fin.TR" in p0["categories"] and "q-fin.PM" in p0["categories"]
    assert p0["url"] == "http://arxiv.org/abs/2405.01234v1"

    # 2) 缺失字段与畸形 XML 健壮性
    assert parse_arxiv_atom("") == []
    assert parse_arxiv_atom("<feed><broken") == []
    partial = parse_arxiv_atom(
        """<feed xmlns="http://www.w3.org/2005/Atom">
             <entry>
               <id>http://arxiv.org/abs/2401.00001v1</id>
               <title>Only Title Paper</title>
             </entry>
           </feed>"""
    )
    assert len(partial) == 1
    assert partial[0]["arxiv_id"] == "2401.00001v1"
    assert partial[0]["published_at"] == ""
    assert partial[0]["authors"] == []
    assert partial[0]["url"] == "http://arxiv.org/abs/2401.00001v1"

    # 3) fetch_arxiv_papers 支持注入 http_get 零联网抓取
    captured: dict[str, Any] = {}

    def _mock_http_get(url: str, params: dict[str, Any] | None = None, timeout: float = 8.0):
        captured["url"] = url
        captured["params"] = dict(params or {})
        captured["timeout"] = timeout
        return _SAMPLE_ARXIV_XML

    fetched = fetch_arxiv_papers("momentum volatility", limit=2, http_get=_mock_http_get)
    assert captured["url"] == "https://export.arxiv.org/api/query"
    assert "q-fin.TR" in captured["params"]["search_query"]
    assert "all:momentum" in captured["params"]["search_query"]
    assert len(fetched) == 2

    # 4) 五类关键词转译双轨映射 + 编译与 Schema 硬验证 + translator_fn 过滤非法前视表达
    topics = [
        ("Momentum and Trend Following", "trend continuation"),
        ("Mean Reversion RSI Oscillator", "short-term reversal"),
        ("Volatility Managed Variance", "atr volatility scaling"),
        ("Liquidity and Volume Imbalance", "order flow volume"),
        ("Perpetual Funding Crowding and Basis", "funding crowding basis carry"),
    ]
    for title, summary in topics:
        paper = {
            "title": title,
            "summary": summary,
            "url": "https://arxiv.org/abs/2401.12345",
            "published_at": "2024-01-15T00:00:00+00:00",
        }
        cs_hyps = translate_paper_to_hypotheses(paper, eval_mode="cross_sectional")
        s_hyps = translate_paper_to_hypotheses(paper, eval_mode="single")
        assert cs_hyps and s_hyps
        for item in cs_hyps:
            ok, err = validate_hypothesis_schema(item)
            assert ok, err
            comp = compile_alpha_dsl(item["expr"])
            assert item["source_title"] == title
            assert item["source_url"] == paper["url"]
            assert item["published_at"] == paper["published_at"]
            assert comp.uses_cross_section is True
        for item in s_hyps:
            ok, err = validate_hypothesis_schema(item)
            assert ok, err
            comp = compile_alpha_dsl(item["expr"])
            assert comp.uses_cross_section is False

    # translator_fn 返回含负滞后前视表达式必须被自动剔除，不流出外部
    guarded = translate_paper_to_hypotheses(
        {"title": "Momentum Study", "summary": "momentum", "published_at": "2024-01-01"},
        eval_mode="single",
        translator_fn=lambda _p, **_kw: [
            {
                "rationale": "非法前视测试假设，不得流出。",
                "holding_horizon": "1d",
                "failure_condition": "前视即失效。",
                "expr": "ts_delay(close, -1)",
            },
            {
                "rationale": "合法单标的趋势平滑假设，通过因果编译器校验。",
                "holding_horizon": "24h",
                "failure_condition": "窄幅震荡市失效。",
                "expr": "ts_ema(close, 12) - ts_ema(close, 26)",
            },
        ],
    )
    assert all("ts_delay(close, -1)" not in h["expr"] for h in guarded)
    assert any("ts_ema" in h["expr"] for h in guarded)


def test_literature_miner_network_gate_pit_filter_offline_and_loop(tmp_path: Path):
    rt = _runtime(tmp_path)
    try:
        # 1) 未授 network 权限时诚实拒网并返回 need_network
        denied = mine_literature_hypotheses(
            rt,
            query="cross sectional momentum",
            sleeve_id="crypto_spot",
            http_get=lambda *_args, **_kw: _SAMPLE_ARXIV_XML,
        )
        assert denied["ok"] is False
        assert denied["reason"] == "need_network"
        assert denied["promotion_eligible"] is False
        assert denied["placed_fills"] is False

        # 2) 本地离线摘要无需 network 权限，自动按 PIT as_of 过滤未来文献并落盘 sputnik_intel
        offline = mine_literature_hypotheses(
            rt,
            sleeve_id="crypto_spot",
            eval_mode="single",
            as_of="2025-01-01",
            local_abstracts=[
                {
                    "title": "Crypto Volatility Managed Momentum",
                    "summary": "Momentum with volatility scaling reduces drawdowns.",
                    "published_at": "2024-04-01T00:00:00+00:00",
                    "url": "https://ssrn.com/abstract=123456",
                },
                {
                    "title": "Future 2026 Leak Paper",
                    "summary": "Future paper must be dropped.",
                    "published_at": "2026-02-01T00:00:00+00:00",
                    "url": "https://ssrn.com/abstract=999999",
                },
            ],
        )
        assert offline["ok"] is True
        assert offline["source_kind"] == "local_abstracts"
        assert offline["papers_n"] == 2
        assert offline["filtered_future_n"] == 1
        assert offline["intel_saved_n"] == 1
        assert offline["hypotheses_n"] >= 1
        assert offline["promotion_eligible"] is False
        assert offline["placed_fills"] is False
        intel_rows = rt.db.list_sputnik_intel(sleeve_id="crypto_spot")
        assert len(intel_rows) == 1
        assert intel_rows[0]["title"] == "Crypto Volatility Managed Momentum"

        # 2b) 缺少 published_at 或 published_at="" 的本地摘要与 XML 条目在锁定 as_of 时 100% 拦截
        rt_pit = _runtime(tmp_path, "pit_missing.db")
        try:
            missing_local = mine_literature_hypotheses(
                rt_pit,
                sleeve_id="crypto_spot",
                eval_mode="single",
                as_of="2025-01-01",
                local_abstracts=[
                    {
                        "title": "Undated Momentum Study",
                        "summary": "Momentum study with empty published_at.",
                        "published_at": "",
                    },
                    {
                        "title": "No Published At Field",
                        "summary": "Volatility scaling without published_at field.",
                    },
                ],
            )
            assert missing_local["ok"] is True
            assert missing_local["papers_n"] == 2
            assert missing_local["filtered_future_n"] == 2
            assert missing_local["intel_saved_n"] == 0
            assert missing_local["hypotheses_n"] == 0

            missing_xml = mine_literature_hypotheses(
                rt_pit,
                sleeve_id="crypto_spot",
                eval_mode="single",
                as_of="2025-01-01",
                arxiv_xml="""<?xml version="1.0" encoding="UTF-8"?>
                <feed xmlns="http://www.w3.org/2005/Atom">
                  <entry>
                    <id>http://arxiv.org/abs/2401.00009v1</id>
                    <title>Undated ArXiv Momentum Paper</title>
                    <summary>Momentum signal missing published tag.</summary>
                  </entry>
                </feed>""",
            )
            assert missing_xml["ok"] is True
            assert missing_xml["papers_n"] == 1
            assert missing_xml["filtered_future_n"] == 1
            assert missing_xml["intel_saved_n"] == 0
            assert rt_pit.db.list_sputnik_intel(sleeve_id="crypto_spot") == []
        finally:
            rt_pit.db.close()

        # 3) 写入本地确定性加密面板 -> 授 network 权限 -> ArXiv mock 抓包 + PIT 过滤 + 送入 run_research_loop
        rng = np.random.default_rng(77)
        t0 = datetime(2023, 1, 1, tzinfo=timezone.utc)
        store = TapeStore(tmp_path, "binance_spot")
        for j, sym in enumerate(("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT")):
            drift = 0.0030 if j < 2 else (-0.0012 if j >= 4 else 0.0002)
            rets = 0.003 * np.sin(np.arange(260) / 25.0) + drift + rng.normal(0.0, 0.006, size=260)
            closes = 100.0 * np.cumprod(1.0 + rets)
            store.save(sym, "1h", _make_bars(closes, start=t0), tape="binance_public")

        prop = rt.propose_capabilities(["network"])
        assert prop["ok"] is True
        grant = rt.grant_capabilities(prop["grant"]["id"], ["network"])
        assert grant["ok"] is True
        mined = mine_literature_hypotheses(
            rt,
            query="momentum volatility",
            sleeve_id="crypto_spot",
            eval_mode="cross_sectional",
            as_of="2025-01-01",
            run_loop=True,
            max_experiments=4,
            http_get=lambda *_args, **_kw: _SAMPLE_ARXIV_XML,
        )
        assert mined["ok"] is True
        assert mined["source_kind"] == "arxiv"
        assert mined["papers_n"] == 3
        assert mined["filtered_future_n"] == 1
        assert mined["intel_saved_n"] == 2
        assert mined["hypotheses_n"] >= 3
        assert mined["loop_ran"] is True
        assert mined["loop_result"] is not None
        assert mined["loop_result"]["ok"] is True
        assert mined["promotion_eligible"] is False
        assert mined["placed_fills"] is False
        assert rt.db.fetchall("SELECT * FROM orders") == []
        # 验证 HybridMemoryIndex 中已同步入库且 2026 未来论文绝未落盘
        all_titles = {r["title"] for r in rt.db.list_sputnik_intel(sleeve_id="crypto_spot")}
        assert "Future 2026 Basis Carry Paper" not in all_titles
        assert "Future 2026 Leak Paper" not in all_titles
        assert rt.memory_index.search("Momentum", sleeve_id="crypto_spot", as_of="2025-01-01")
    finally:
        rt.db.close()


def test_five_dimension_agent_evals_and_db_isolation(tmp_path: Path):
    # 单独验证 5 个维度独立调用也可跑通
    for fn in (
        eval_crash_recovery,
        eval_lookahead_traps,
        eval_noise_rejection,
        eval_planted_alpha_and_branch,
        eval_efficiency_and_hygiene,
    ):
        case = fn()
        assert case["passed"] is True, case

    # 在主库 rt 上落盘 eval_runs 并确认绝对不污染主库订单/实验谱系/研究假设
    rt = _runtime(tmp_path, "main.db")
    try:
        assert rt.latest_agent_evals()["has_run"] is False
        res = run_agent_evals(rt, persist=True)
        assert res["ok"] is True
        assert res["has_run"] is True
        assert res["passed"] is True
        assert res["score_n"] == 5
        assert res["total_n"] == 5
        assert res["placed_fills"] is False
        assert res["live_enabled"] is False
        assert len(res["cases"]) == 5
        assert all(c["passed"] is True for c in res["cases"])

        latest = rt.db.latest_eval_run()
        assert latest is not None
        assert latest["eval_id"] == res["eval_id"]
        assert latest["score_n"] == 5
        assert len(rt.db.list_eval_runs(limit=10)) == 1

        # 主库业务表保持 100% 洁净无污染
        assert rt.db.fetchall("SELECT * FROM orders") == []
        assert rt.db.fetchall("SELECT * FROM experiment_lineage") == []
        assert rt.db.fetchall("SELECT * FROM research_hypotheses") == []
        assert rt.db.fetchall("SELECT * FROM sputnik_intel") == []
        assert rt.db.fetchall("SELECT * FROM sandbox_freezes") == []

        # 未知 suite 诚实拒绝
        bad = run_agent_evals(rt, suites=["nonexistent_suite"], persist=False)
        assert bad["ok"] is False
        assert bad["reason"] == "unknown_suite"
    finally:
        rt.db.close()


def test_cli_eval_and_api_endpoints_and_tool_wiring(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, "api.db")
    try:
        # 1) 工具分组 100% 互斥无重名、全覆盖、Agenda 合法、LONG_TOOLS 包含全部 3 项新工具
        declared = {item["function"]["name"] for item in TOOLS}
        grouped = set(CORE_TOOLS)
        for grp in ALL_GROUPS:
            overlap = grouped & GROUP_TOOLS[grp]
            assert not overlap, f"工具分组存在重复：{overlap}"
            grouped |= GROUP_TOOLS[grp]
        assert declared == grouped, f"差异：TOOLS-grouped={declared - grouped}, grouped-TOOLS={grouped - declared}"
        assert "train_rolling_model" in GROUP_TOOLS["factor_season"]
        assert "mine_literature_hypotheses" in GROUP_TOOLS["self_improve"]
        assert "run_agent_evals" in GROUP_TOOLS["self_improve"]
        for tname in ("train_rolling_model", "mine_literature_hypotheses", "run_agent_evals"):
            assert tname in LONG_TOOLS
            assert tname in AGENDA_TOOLS
            assert tname not in FORBIDDEN_PLAN_TOOLS

        assert "factor_season" in select_active_groups(text="用岭回归和深度学习 Conv1d 跑滚动特征表达式")
        for model_kw in ("用GBDT跑模型", "用 LightGBM 训练", "用PyTorch试一下", "跑 Ridge"):
            assert "factor_season" in select_active_groups(text=model_kw)
        assert "factor_season" not in select_active_groups(text="cross the bridge")
        assert "self_improve" in select_active_groups(text="检索 ArXiv 量化文献并跑科研自检")

        # 2) pulse_dispatch 防前视 as_of 硬锁验证（train_rolling_model & mine_literature_hypotheses）
        sid = rt.create_session()["session"]["id"]
        rt._chat_session_id = sid
        rt.db.set_chat_goal(
            sid,
            {
                "text": "2024-06-01 蒙眼重放防前视",
                "status": "running",
                "checkpoint": {"cutoff_ts": "2024-06-01"},
                "checklist": [],
                "resources": {},
                "updated": datetime.now(timezone.utc).isoformat(),
            },
        )
        # 写入 BTCUSDT 本地研究 K 线供 train_rolling_model 使用
        rng = np.random.default_rng(19)
        t0 = datetime(2023, 6, 1, tzinfo=timezone.utc)
        btc_bars = _make_bars(
            20000.0 * np.cumprod(1.0 + 0.004 * np.sin(np.arange(360) / 14.0) + rng.normal(0.0, 0.005, size=360)),
            start=t0,
            step=timedelta(days=1),
        )
        TapeStore(tmp_path, "binance_spot").save("BTCUSDT", "1h", btc_bars, tape="binance_public")

        ml_dispatched = rt.pulse_dispatch(
            "train_rolling_model",
            {
                "sleeve_id": "crypto_spot",
                "symbol": "BTCUSDT",
                "eval_mode": "single",
                "model_type": "ridge",
                "feature_exprs": ["ts_pct_change(close, 5)", "ts_zscore(close, 20)"],
                "as_of": "2026-12-31",
            },
            "训练滚动模型",
            None,
        )
        assert ml_dispatched["ok"] is True
        assert str(ml_dispatched.get("as_of") or "").startswith("2024-06-01")
        assert ml_dispatched["placed_fills"] is False

        lit_dispatched = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "as_of": "2026-12-31",
                "local_abstracts": [
                    {
                        "title": "Past Momentum Study",
                        "summary": "Momentum and volatility scaling.",
                        "published_at": "2024-03-01",
                    },
                    {
                        "title": "Leaked 2025 Paper",
                        "summary": "Future paper after locked_as_of.",
                        "published_at": "2025-02-01",
                    },
                ],
            },
            "文献挖掘",
            None,
        )
        assert lit_dispatched["ok"] is True
        assert str(lit_dispatched.get("as_of") or "").startswith("2024-06-01")
        assert lit_dispatched["filtered_future_n"] == 1
        assert lit_dispatched["intel_saved_n"] == 1

        # 2b) locked_as_of 下缺少 published_at 的条目被 100% 拦截；单个 dict/str 入参正常包装，不拆解键或字符
        lit_missing_pub = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "local_abstracts": [
                    {"title": "Missing Date Dict", "summary": "Momentum paper without date.", "published_at": ""},
                ],
                "arxiv_xml": """<?xml version="1.0" encoding="UTF-8"?>
                <feed xmlns="http://www.w3.org/2005/Atom">
                  <entry>
                    <id>http://arxiv.org/abs/2402.00001v1</id>
                    <title>XML Without Published Date</title>
                    <summary>Mean reversion study.</summary>
                  </entry>
                </feed>""",
            },
            "文献挖掘缺发布时点",
            None,
        )
        assert lit_missing_pub["ok"] is True
        assert lit_missing_pub["filtered_future_n"] >= 1
        assert lit_missing_pub["intel_saved_n"] == 0

        lit_single_dict = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "local_abstracts": {
                    "title": "Single Dict Momentum Paper",
                    "summary": "Momentum and volatility scaling across liquid coins.",
                    "published_at": "2024-01-01T00:00:00Z",
                },
            },
            "单篇字典文献挖掘",
            None,
        )
        assert lit_single_dict["ok"] is True
        assert lit_single_dict["source_kind"] == "local_abstracts"
        assert lit_single_dict["papers_n"] == 1
        assert lit_single_dict["filtered_future_n"] == 0
        assert lit_single_dict["intel_saved_n"] == 1
        assert lit_single_dict["hypotheses_n"] >= 1

        lit_single_str_locked = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "local_abstracts": "Cross-sectional momentum and volatility scaling study.",
            },
            "单条字符串文献挖掘",
            None,
        )
        assert lit_single_str_locked["ok"] is True
        assert lit_single_str_locked["papers_n"] == 1
        assert lit_single_str_locked["filtered_future_n"] == 1
        assert lit_single_str_locked["intel_saved_n"] == 0

        lit_empty_str = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {"sleeve_id": "crypto_spot", "local_abstracts": "   "},
            "空字符串摘要",
            None,
        )
        assert lit_empty_str["ok"] is False
        assert lit_empty_str["reason"] == "need_network"

        lit_bad_type = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {"sleeve_id": "crypto_spot", "local_abstracts": 12345},
            "非法类型摘要",
            None,
        )
        assert lit_bad_type["ok"] is False
        assert lit_bad_type["reason"] == "invalid_local_abstracts"

        rt_unlocked = _runtime(tmp_path, "lit_unlocked.db")
        try:
            lit_single_str_open = rt_unlocked.pulse_dispatch(
                "mine_literature_hypotheses",
                {
                    "sleeve_id": "crypto_spot",
                    "eval_mode": "single",
                    "local_abstracts": "Momentum and volatility scaling across liquid assets.",
                },
                "无时间锁单条字符串文献挖掘",
                None,
            )
            assert lit_single_str_open["ok"] is True
            assert lit_single_str_open["papers_n"] == 1
            assert lit_single_str_open["intel_saved_n"] == 1
            assert lit_single_str_open["hypotheses_n"] >= 1
        finally:
            rt_unlocked.db.close()

        evals_dispatched = rt.pulse_dispatch(
            "run_agent_evals",
            {"suites": ["efficiency_and_hygiene"], "persist": False},
            "跑科研自检",
            None,
        )
        assert evals_dispatched["ok"] is True
        assert evals_dispatched["passed"] is True
        assert evals_dispatched["score_n"] == 1

        # 3) FastAPI 只读/离线接口闭环测试
        app = create_app(rt)
        client = TestClient(app)

        bk_resp = client.get("/v1/ml/backends")
        assert bk_resp.status_code == 200
        bk_data = bk_resp.json()
        assert bk_data["ok"] is True
        assert bk_data["default_model"] == "ridge"
        assert "numpy" in bk_data and "lightgbm" in bk_data and "torch" in bk_data
        by_id = {b["id"]: b for b in bk_data["backends"]}
        assert {"ridge", "gbdt", "lightgbm", "torch"} <= set(by_id.keys())
        assert by_id["ridge"]["available"] is True
        assert by_id["gbdt"]["available"] is True
        assert by_id["torch"]["min_samples"] == 1500
        assert by_id["torch"]["max_params"] == 32000

        latest_before = client.get("/v1/evals/latest")
        assert latest_before.status_code == 200
        assert latest_before.json()["has_run"] is False
        assert latest_before.json()["summary_zh"] == "尚未运行科研自检"

        run_resp = client.post("/v1/evals/run")
        assert run_resp.status_code == 200
        run_data = run_resp.json()
        assert run_data["ok"] is True
        assert run_data["has_run"] is True
        assert run_data["passed"] is True
        assert run_data["score_n"] == 5
        assert run_data["total_n"] == 5
        assert run_data["placed_fills"] is False
        assert run_data["live_enabled"] is False

        latest_after = client.get("/v1/evals/latest")
        assert latest_after.status_code == 200
        after_data = latest_after.json()
        assert after_data["has_run"] is True
        assert after_data["passed"] is True
        assert after_data["score_n"] == 5
        assert after_data["total_n"] == 5
        assert after_data["eval_id"] == run_data["eval_id"]
        assert len(after_data["cases"]) == 5

        # 4) CLI `pulsar eval` 测试（隔离沙箱 Runtime，绝不碰默认库）
        cli_db_dir = tmp_path / "cli_sandbox"
        cli_db_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr("pulsar.cli.build_runtime", lambda: _runtime(cli_db_dir, "cli.db"))
        runner = CliRunner()
        res_json = runner.invoke(cli_app, ["eval", "--json-output"])
        assert res_json.exit_code == 0, res_json.output
        parsed_cli = json.loads(res_json.output)
        assert parsed_cli["ok"] is True
        assert parsed_cli["passed"] is True
        assert parsed_cli["score_n"] == 5

        res_text = runner.invoke(cli_app, ["eval", "--suite", "efficiency_and_hygiene"])
        assert res_text.exit_code == 0, res_text.output
        assert "科研自检 1/1 通过" in res_text.output

        res_bad = runner.invoke(cli_app, ["eval", "--suite", "bad_suite"])
        assert res_bad.exit_code == 1
    finally:
        rt.db.close()
