"""Phase 3 Batch 3C 前端契约与接口联调单测。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.backtest.cross_sectional import build_panel
from pulsar.config import Settings
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime

INDEX_HTML = Path("src/pulsar/api/static/index.html")


def _find_node() -> str:
    explicit = Path("/Users/xavigo4bright/.nvm/versions/node/v24.18.0/bin/node")
    if explicit.exists():
        return str(explicit)
    found = shutil.which("node")
    assert found, "需要 Node.js 以校验 index.html 内联脚本语法与运行态渲染契约"
    return found


def _extract_inline_scripts(html: str) -> list[str]:
    return re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, flags=re.S)


def _runtime(tmp_path: Path, name: str = "ui3c.db"):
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


def _make_panel(n_bars: int = 240, n_sym: int = 6):
    import numpy as np

    rng = np.random.default_rng(314)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    bars_map: dict[str, list[Bar]] = {}
    for j in range(n_sym):
        closes = 100.0 * np.cumprod(1.0 + rng.normal(0.001 * (j - 2), 0.01, size=n_bars))
        bars_map[f"EQ{j:02d}"] = [
            Bar(
                ts=start + timedelta(days=i),
                open=float(px),
                high=float(px * 1.004),
                low=float(px * 0.996),
                close=float(px),
                volume=1000.0,
            )
            for i, px in enumerate(closes)
        ]
    return build_panel(bars_map, sleeve_id="us_equity", timeframe="1d")


def _make_single_bars(n_bars: int = 240) -> list[Bar]:
    import numpy as np

    rng = np.random.default_rng(271)
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    closes = 4200.0 * np.cumprod(1.0 + rng.normal(0.0005, 0.009, size=n_bars))
    return [
        Bar(
            ts=start + timedelta(days=i),
            open=float(px),
            high=float(px * 1.004),
            low=float(px * 0.996),
            close=float(px),
            volume=1500.0,
        )
        for i, px in enumerate(closes)
    ]


def _run_node_ui_harness(inline_js: str, cases_payload: dict) -> dict:
    """抽取 index.html 真实函数并在 Node vm 中以真实后端 JSON 跑通渲染校验。"""
    node_bin = _find_node()
    snippet_start = inline_js.index("const TOOL_ZH = {")
    snippet_end = inline_js.index("const htmlEl = document.documentElement;")
    tool_zh_block = inline_js[snippet_start:snippet_end]

    esc_block = inline_js[inline_js.index("function esc(s) {") : inline_js.index("function sleeveCatalog(")]
    fmt_block = inline_js[inline_js.index("function fmt(n, d) {") : inline_js.index("function fmtQty(")]
    fmt_bar_block = inline_js[inline_js.index("function fmtLastBarAt(") : inline_js.index("function tfLabel(")]
    parse_block = inline_js[inline_js.index("function parseMaybeJson(") : inline_js.index("function paintSputnikFeatureCoverage(")]
    lineage_block = inline_js[inline_js.index("const EVAL_MODE_ZH = {") : inline_js.index("const EVAL_CASE_NAME_ZH = {")]
    sputnik_block = inline_js[inline_js.index("const EVAL_CASE_NAME_ZH = {") : inline_js.index("let warehouseToken = 0;")]
    fact_block = inline_js[inline_js.index("function factCard(tool, data) {") : inline_js.index("function dustFactCard(")]

    harness = f"""
const vm = require("node:vm");
const payload = {json.dumps(cases_payload, ensure_ascii=False)};

function makeEl(id) {{
  const attrs = {{}};
  return {{
    id,
    textContent: "",
    innerHTML: "",
    dataset: {{}},
    setAttribute(k, v) {{ attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; }},
    removeAttribute(k) {{ delete attrs[k]; }},
    attrs,
  }};
}}

const elements = {{
  "sputnik-lineage-list": makeEl("sputnik-lineage-list"),
  "sputnik-ml-backends": makeEl("sputnik-ml-backends"),
  "sputnik-eval-summary": makeEl("sputnik-eval-summary"),
}};

const sandbox = {{
  document: {{
    getElementById(id) {{ return elements[id] || null; }},
  }},
}};
vm.createContext(sandbox);

const code = [
  {json.dumps(tool_zh_block)},
  {json.dumps(esc_block)},
  {json.dumps(fmt_block)},
  {json.dumps(fmt_bar_block)},
  {json.dumps(parse_block)},
  {json.dumps(lineage_block)},
  {json.dumps(sputnik_block)},
  "function selfImproveFactCard() {{ return ''; }}",
  "function dustFactCard() {{ return ''; }}",
  "function dustPromoteCard() {{ return ''; }}",
  "function incumbentLabel() {{ return 'RSI(14)'; }}",
  "function backtestTape(t) {{ return t || '—'; }}",
  "function fmtFracPct(n) {{ return String(n); }}",
  "function factorLabel() {{ return ''; }}",
  "function stateClass(s) {{ return s || ''; }}",
  "const STATE_ZH = {{}};",
  {json.dumps(fact_block)},
  "this.__exports = {{ TOOL_ZH, EVAL_MODE_ZH, factCard, rollingMlFactCard, literatureFactCard, agentEvalFactCard, paintSputnikLineage, paintSputnikMlBackends, paintSputnikEvalSummary, normalizeFeatureImportances }};",
].join("\\n");

vm.runInContext(code, sandbox);
const api = sandbox.__exports;

api.paintSputnikLineage(payload.lineage_all);
const lineageAllHtml = elements["sputnik-lineage-list"].innerHTML;

api.paintSputnikLineage(payload.lineage_ml_cs_only);
const lineageMlCsOnlyHtml = elements["sputnik-lineage-list"].innerHTML;

api.paintSputnikLineage(payload.lineage_ml_single_only);
const lineageMlSingleOnlyHtml = elements["sputnik-lineage-list"].innerHTML;

api.paintSputnikLineage(payload.lineage_cs_only);
const lineageCsOnlyHtml = elements["sputnik-lineage-list"].innerHTML;

api.paintSputnikMlBackends(payload.ml_backends);
const backendsText = elements["sputnik-ml-backends"].textContent;
const backendsTitle = elements["sputnik-ml-backends"].getAttribute("title");

api.paintSputnikEvalSummary(payload.eval_latest_before);
const evalBeforeText = elements["sputnik-eval-summary"].textContent;
const evalBeforePassed = elements["sputnik-eval-summary"].dataset.passed ?? null;

api.paintSputnikEvalSummary(payload.eval_run);
const evalAfterText = elements["sputnik-eval-summary"].textContent;
const evalAfterPassed = elements["sputnik-eval-summary"].dataset.passed ?? null;
const evalAfterTitle = elements["sputnik-eval-summary"].getAttribute("title");

const out = {{
  tool_zh: {{
    train_rolling_model: api.TOOL_ZH.train_rolling_model,
    mine_literature_hypotheses: api.TOOL_ZH.mine_literature_hypotheses,
    run_agent_evals: api.TOOL_ZH.run_agent_evals,
  }},
  lineageAllHtml,
  lineageMlCsOnlyHtml,
  lineageMlSingleOnlyHtml,
  lineageCsOnlyHtml,
  backendsText,
  backendsTitle,
  evalBeforeText,
  evalBeforePassed,
  evalAfterText,
  evalAfterPassed,
  evalAfterTitle,
  cards: {{
    ml_torch_missing: api.rollingMlFactCard(payload.ml_torch_missing),
    ml_dl_small: api.rollingMlFactCard(payload.ml_dl_small),
    ml_dl_small_dispatch: api.factCard("train_rolling_model", payload.ml_dl_small),
    ml_gbdt_ok: api.factCard("train_rolling_model", payload.ml_gbdt_ok),
    ml_ridge_ok: api.factCard("train_rolling_model", payload.ml_ridge_ok),
    ml_array_imp: api.factCard("train_rolling_model", payload.ml_array_imp),
    lit_need_network: api.factCard("mine_literature_hypotheses", payload.lit_need_network),
    lit_timelock_empty: api.factCard("mine_literature_hypotheses", payload.lit_timelock_empty),
    lit_saved: api.factCard("mine_literature_hypotheses", payload.lit_saved),
    eval_run: api.factCard("run_agent_evals", payload.eval_run),
    eval_partial_fallback: api.factCard("run_agent_evals", payload.eval_partial_fallback),
  }},
}};
process.stdout.write(JSON.stringify(out));
"""
    with tempfile.TemporaryDirectory(prefix="pulsar_ui3c_") as td:
        script_path = Path(td) / "harness.js"
        script_path.write_text(harness, encoding="utf-8")
        proc = subprocess.run([node_bin, str(script_path)], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)


def test_phase3_ui_dom_css_and_copy_contracts():
    html = INDEX_HTML.read_text(encoding="utf-8")

    # 1) 脉冲 TOOL_ZH 与谱系 EVAL_MODE_ZH 映射
    for mapping in (
        'train_rolling_model: "滚动模型训练"',
        'mine_literature_hypotheses: "文献挖掘"',
        'run_agent_evals: "科研能力自检"',
        'cross_sectional: "横截面"',
        'single: "单标的"',
        'ml_cross_sectional: "ML 横截面"',
        'ml_single: "ML 单标的"',
    ):
        assert mapping in html

    # 2) 斯普特尼克 #sputnik-research-lineage 头部轻量状态带与按钮热区
    for hook in (
        'id="sputnik-research-lineage"',
        'class="lineage-runtime-strip"',
        'id="sputnik-ml-backends"',
        'id="sputnik-eval-summary"',
        'id="sputnik-eval-run"',
        "跑科研自检",
        "自检中…",
        "尚未运行科研自检",
        "/v1/ml/backends",
        "/v1/evals/latest",
        "/v1/evals/run",
    ):
        assert hook in html

    # 3) 3 张 L3 轻玻璃科研事实卡 DOM / CSS / 固定声明
    for hook in (
        'id="fact-rolling-ml"',
        'data-kind="rolling-ml"',
        "ml-family-tag",
        "ml-importance-list",
        "ml-importance-row",
        "ml-importance-name",
        "ml-importance-bar",
        "ml-importance-pct",
        "严格训练集内标准化 · 未下模拟成交 · 主网保持关闭",
        'id="fact-literature"',
        'data-kind="literature"',
        "lit-source-tag",
        "lit-hyp-list",
        "lit-hyp-item",
        "lit-hyp-summary",
        "lit-hyp-formula",
        "文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考",
        'id="fact-agent-evals"',
        'data-kind="agent-evals"',
        "eval-suite-list",
        "eval-suite-row",
        "eval-case-dot",
        "eval-case-status",
        "eval-case-name",
        "eval-case-detail",
        "离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额",
    ):
        assert hook in html

    # 4) CSS 并入与 prefers-reduced-transparency 实色回退校验
    fact_rule = html.split("#fact-cross-sectional,", 1)[1].split(".fact-head {", 1)[0]
    for fid in ("#fact-portfolio-risk", "#fact-research-loop", "#fact-rolling-ml", "#fact-literature", "#fact-agent-evals"):
        assert fid in fact_rule
    assert "width: min(100%, 560px);" in fact_rule

    reduced_trans = html.split("@media (prefers-reduced-transparency: reduce)", 1)[1].split("</style>", 1)[0]
    for selector in (
        ".lineage-runtime-strip",
        "#fact-rolling-ml",
        "#fact-literature",
        "#fact-agent-evals",
        ".ml-importance-list",
        ".lit-hyp-item",
        ".eval-suite-row",
    ):
        assert selector in reduced_trans
    assert "background: var(--color-surface);" in reduced_trans

    # 5) loadDatawarehouse() 并行请求与事件隔离校验
    load_dw = html.split("async function loadDatawarehouse()", 1)[1].split("function applyView(", 1)[0]
    assert "/v1/ml/backends" in load_dw
    assert "/v1/evals/latest" in load_dw
    assert "paintSputnikMlBackends" in load_dw
    assert "paintSputnikEvalSummary" in load_dw

    # 6) 禁用黑话与外环缩写检查（排除 base64 图标数据串）
    html_no_b64 = re.sub(r"data:image/[^\"']+", "", html)
    for forbidden in ("过门", "真宇宙", "风控"):
        assert forbidden not in html_no_b64
    assert not re.search(r"递归自我改进\s*[（(]RSI[)）]|RSI\s*外环|外环\s*[（(]?RSI[)）]?", html_no_b64)


def test_phase3_inline_script_node_check_and_runtime_rendering(tmp_path: Path, monkeypatch):
    html = INDEX_HTML.read_text(encoding="utf-8")
    scripts = _extract_inline_scripts(html)
    assert len(scripts) >= 1

    # 1) Node --check 校验所有内联脚本零语法错误
    node_bin = _find_node()
    with tempfile.TemporaryDirectory(prefix="pulsar_node_chk_") as td:
        for idx, script in enumerate(scripts):
            js_file = Path(td) / f"inline_{idx}.js"
            js_file.write_text(script, encoding="utf-8")
            res = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
            assert res.returncode == 0, f"inline script[{idx}] 语法报错：{res.stderr}"

    # 2) 用真实 TestClient + 真实服务构造后端返回并喂给前端真实函数校验
    rt = _runtime(tmp_path)
    try:
        app = create_app(rt)
        client = TestClient(app)

        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert 'id="sputnik-eval-run"' in home_resp.text
        assert 'id="fact-rolling-ml"' in home_resp.text
        assert 'id="fact-literature"' in home_resp.text
        assert 'id="fact-agent-evals"' in home_resp.text

        ml_backends = client.get("/v1/ml/backends").json()
        eval_latest_before = client.get("/v1/evals/latest").json()
        eval_run = client.post("/v1/evals/run").json()
        eval_latest_after = client.get("/v1/evals/latest").json()
        assert eval_latest_before["has_run"] is False
        assert eval_run["ok"] is True and eval_run["score_n"] == 5 and eval_run["total_n"] == 5
        assert eval_run["placed_fills"] is False and eval_run["live_enabled"] is False
        assert eval_latest_after["eval_id"] == eval_run["eval_id"]

        panel = _make_panel(n_bars=260, n_sym=6)
        feats = [
            "cs_rank(ts_pct_change(close, 5))",
            "cs_rank(ts_pct_change(close, 10))",
            "cs_rank(ts_pct_change(close, 20))",
            "cs_zscore(ts_std(returns, 20))",
        ]
        from pulsar.ml.rolling_sandbox import run_rolling_ml_sandbox
        from pulsar.services.research_loop import run_research_loop

        with monkeypatch.context() as mp:
            mp.setitem(sys.modules, "torch", None)
            ml_torch_missing = run_rolling_ml_sandbox(rt, "us_equity", feats, model_type="torch_gru", panel=panel)
        assert ml_torch_missing["ok"] is False
        assert ml_torch_missing["reason"] == "torch_unavailable"
        assert ml_torch_missing["sleeve_id"] == "us_equity"
        assert ml_torch_missing["model_type"] == "torch_gru"

        with monkeypatch.context() as mp:
            mp.setitem(sys.modules, "torch", types.SimpleNamespace(__version__="2.5.0-mock"))
            ml_dl_small = run_rolling_ml_sandbox(rt, "us_equity", feats, model_type="torch_gru", panel=panel)
        assert ml_dl_small["ok"] is False
        assert ml_dl_small["reason"] == "insufficient_samples_for_dl"
        assert ml_dl_small["sleeve_id"] == "us_equity"
        assert ml_dl_small["model_type"] == "torch_gru"

        ml_ridge_ok = run_rolling_ml_sandbox(rt, "us_equity", feats, model_type="ridge", panel=panel)
        ml_gbdt_ok = run_rolling_ml_sandbox(rt, "us_equity", feats, model_type="gbdt", panel=panel)
        ml_single_ok = run_rolling_ml_sandbox(
            rt,
            "us_future",
            ["ts_pct_change(close, 3)", "ts_pct_change(close, 5)", "ts_ema(returns, 4)"],
            model_type="ridge",
            eval_mode="single",
            symbol="MES",
            bars=_make_single_bars(240),
            zscore_window=20,
        )
        assert ml_single_ok["ok"] is True
        assert ml_single_ok["eval_mode"] == "ml_single"

        loop_cs = run_research_loop(
            rt,
            sleeve_id="us_equity",
            eval_mode="cross_sectional",
            panel=panel,
            max_experiments=1,
            max_generations=1,
        )
        assert loop_cs["ok"] is True

        lineage_payload = client.get("/v1/research/lineage?limit=12").json()
        assert lineage_payload["ok"] is True
        ml_cs_row = next(r for r in lineage_payload["lineage"] if r["eval_mode"] == "ml_cross_sectional")
        ml_single_row = next(r for r in lineage_payload["lineage"] if r["eval_mode"] == "ml_single")
        cs_row = next(r for r in lineage_payload["lineage"] if r["eval_mode"] == "cross_sectional")
        ml_array_imp = {
            **ml_ridge_ok,
            "passed": True,
            "feature_importances": [
                {"name": "cs_rank(ts_pct_change(close, 5))", "importance": 0.48},
                {"name": "cs_rank(ts_pct_change(close, 10))", "importance": 0.27},
                {"name": "cs_rank(ts_pct_change(close, 20))", "importance": 0.15},
                {"name": "cs_zscore(ts_std(returns, 20))", "importance": 0.06},
                {"name": "cs_rank(volume)", "importance": 0.04},
            ],
        }

        lit_need_network = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {"sleeve_id": "crypto_spot", "query": "momentum"},
            "文献挖掘",
            None,
        )
        lit_timelock_empty = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "as_of": "2024-01-01",
                "local_abstracts": [
                    {
                        "title": "Future 2026 Paper",
                        "summary": "Momentum paper published after cutoff.",
                        "published_at": "2026-08-01T00:00:00+00:00",
                    }
                ],
            },
            "文献挖掘",
            None,
        )
        lit_saved = rt.pulse_dispatch(
            "mine_literature_hypotheses",
            {
                "sleeve_id": "crypto_spot",
                "eval_mode": "single",
                "as_of": "2025-12-31",
                "local_abstracts": [
                    {
                        "title": "Momentum, Reversion and Volatility Liquidity in Crypto",
                        "summary": "Studies trend momentum, rsi reversion, volatility scaling and volume liquidity.",
                        "published_at": "2024-06-01T00:00:00+00:00",
                    }
                ],
            },
            "文献挖掘",
            None,
        )

        eval_partial_fallback = {
            "ok": True,
            "passed": False,
            "score_n": 4,
            "total_n": 5,
            "cases": [
                {"id": "crash_recovery", "passed": True, "detail_zh": "断点恢复通过"},
                {"id": "lookahead_traps", "passed": True, "detail_zh": "五类拦截 5/5"},
                {"id": "noise_rejection", "passed": False, "detail_zh": "发现 1 次误晋升"},
                {"id": "planted_alpha_and_branch", "passed": True, "detail_zh": "分叉与检出正常"},
                {"id": "efficiency_and_hygiene", "passed": True, "detail_zh": "权限红线全通过"},
            ],
        }

        rendered = _run_node_ui_harness(
            scripts[-1],
            {
                "ml_backends": ml_backends,
                "eval_latest_before": eval_latest_before,
                "eval_run": eval_run,
                "lineage_all": lineage_payload,
                "lineage_ml_cs_only": {"ok": True, "lineage": [ml_cs_row]},
                "lineage_ml_single_only": {"ok": True, "lineage": [ml_single_row]},
                "lineage_cs_only": {"ok": True, "lineage": [cs_row]},
                "ml_torch_missing": ml_torch_missing,
                "ml_dl_small": ml_dl_small,
                "ml_gbdt_ok": ml_gbdt_ok,
                "ml_ridge_ok": ml_ridge_ok,
                "ml_array_imp": ml_array_imp,
                "lit_need_network": lit_need_network,
                "lit_timelock_empty": lit_timelock_empty,
                "lit_saved": lit_saved,
                "eval_partial_fallback": eval_partial_fallback,
            },
        )

        assert rendered["tool_zh"] == {
            "train_rolling_model": "滚动模型训练",
            "mine_literature_hypotheses": "文献挖掘",
            "run_agent_evals": "科研能力自检",
        }
        assert rendered["backendsText"].startswith("机器学习：")
        assert "NumPy 岭回归" in rendered["backendsText"]
        assert "梯度提升树就绪" in rendered["backendsText"]
        assert "深度时序未安装（可选扩展）" in rendered["backendsText"]
        assert "1500" in (rendered["backendsTitle"] or "")

        assert rendered["evalBeforeText"] == "尚未运行科研自检"
        assert rendered["evalBeforePassed"] is None
        assert rendered["evalAfterText"].startswith("科研自检：5/5")
        assert rendered["evalAfterPassed"] == "true"
        assert "断网与重启续跑韧性（通过）" in (rendered["evalAfterTitle"] or "")

        # 斯普特尼克实验谱系：ML 横截面 / ML 单标的 / Phase 2 横截面真实行渲染
        lin_all_html = rendered["lineageAllHtml"]
        assert '<span class="lineage-eval-mode">ML 横截面</span>' in lin_all_html
        assert '<span class="lineage-eval-mode">ML 单标的</span>' in lin_all_html
        assert '<span class="lineage-eval-mode">横截面</span>' in lin_all_html
        assert set(re.findall(r'<span class="lineage-eval-mode">(.*?)</span>', lin_all_html)) == {
            "ML 横截面",
            "ML 单标的",
            "横截面",
        }
        lin_ml_cs_html = rendered["lineageMlCsOnlyHtml"]
        assert '<span class="lineage-eval-mode">ML 横截面</span>' in lin_ml_cs_html
        assert "单标的" not in lin_ml_cs_html
        lin_ml_single_html = rendered["lineageMlSingleOnlyHtml"]
        assert '<span class="lineage-eval-mode">ML 单标的</span>' in lin_ml_single_html
        assert "美股期货" in lin_ml_single_html
        lin_cs_html = rendered["lineageCsOnlyHtml"]
        assert '<span class="lineage-eval-mode">横截面</span>' in lin_cs_html
        assert "ML " not in lin_cs_html

        cards = rendered["cards"]
        # train_rolling_model 降级态：直接喂后端真实失败返回，带出资产线与模型家族中文，不渲染空表假 0
        c_torch = cards["ml_torch_missing"]
        assert 'id="fact-rolling-ml"' in c_torch
        assert "严格滚动模型沙箱 · 美股" in c_torch
        assert "轻量循环时序" in c_torch
        assert "后端不可用" in c_torch
        assert 'class="fact-verdict-line is-fail"' in c_torch
        assert "<dl" not in c_torch
        assert "严格训练集内标准化 · 未下模拟成交 · 主网保持关闭" in c_torch

        c_dl_small = cards["ml_dl_small"]
        assert c_dl_small == cards["ml_dl_small_dispatch"]
        assert "严格滚动模型沙箱 · 美股" in c_dl_small
        assert "轻量循环时序" in c_dl_small
        assert "后端不可用" in c_dl_small
        assert "1500" in c_dl_small
        assert "<dl" not in c_dl_small

        assert "梯度提升树" in cards["ml_gbdt_ok"]

        # train_rolling_model 正常态 + Top 4 特征重要度（对象与数组两种输入）
        c_ridge = cards["ml_ridge_ok"]
        assert "严格滚动模型沙箱 · 美股" in c_ridge
        assert "线性岭回归" in c_ridge
        assert f"隔离 {ml_ridge_ok['purge_bars']}+{ml_ridge_ok['embargo_bars']} 根" in c_ridge
        assert c_ridge.count('class="ml-importance-row"') == 4
        c_arr = cards["ml_array_imp"]
        assert 'class="fact-verdict-pill is-pass">通过<' in c_arr
        assert "通过全部审计，可报备待人审冻结" in c_arr
        assert c_arr.count('class="ml-importance-row"') == 4

        # mine_literature_hypotheses 三种状态
        c_net = cards["lit_need_network"]
        assert 'id="fact-literature"' in c_net
        assert "ArXiv 公开摘要" in c_net
        assert "需联网权限" in c_net
        assert 'class="lit-hyp-item"' not in c_net
        assert "文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考" in c_net

        c_tl = cards["lit_timelock_empty"]
        assert "本地离线摘要" in c_tl
        assert "无满足时间锁文献" in c_tl
        assert 'class="fact-verdict-line is-fail"' in c_tl

        c_lit = cards["lit_saved"]
        assert 'class="fact-verdict-pill is-pass">已存笔记<' in c_lit
        assert 1 <= c_lit.count('class="lit-hyp-item"') <= 3

        # run_agent_evals 正常与部分未过兜底中文名
        c_eval = cards["eval_run"]
        assert 'id="fact-agent-evals"' in c_eval
        assert "5/5 全通过" in c_eval
        assert c_eval.count('class="eval-suite-row"') == 5
        assert "离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额" in c_eval

        c_eval_fail = cards["eval_partial_fallback"]
        assert "4/5 需排查" in c_eval_fail
        assert "纯随机噪声零误晋升" in c_eval_fail
        assert "效率缓存与权限红线" in c_eval_fail
        assert 'class="eval-case-dot is-fail"' in c_eval_fail
        assert 'class="eval-case-status is-fail">未过<' in c_eval_fail
    finally:
        rt.db.close()
