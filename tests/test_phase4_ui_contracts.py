"""Phase 4 Batch 4C 前端契约与接口联调单测。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.execution import (
    CANARY_MIN_DAYS,
    PaperFirstOMS,
    aggregate_oms_positions,
    evaluate_canary_readiness,
    reconcile_sleeve,
    slippage_drift_report,
)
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


def _runtime(tmp_path: Path, name: str = "ui4c.db"):
    settings = Settings(
        pulsar_db_path=tmp_path / name,
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
        pulsar_live_confirm="",
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _seed_forward_fills(
    db,
    *,
    sleeve_id: str,
    symbol: str,
    days: int,
    start: datetime | None = None,
) -> None:
    base = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(days):
        ts = base + timedelta(days=i)
        cid_buy = f"cid_ui4c_{sleeve_id}_b_{i}"
        cid_sell = f"cid_ui4c_{sleeve_id}_s_{i}"
        buy_px = 100.0 + (i % 5) * 0.2
        sell_px = buy_px * (1.008 + (i % 3) * 0.002)
        for cid, side, px in ((cid_buy, "buy", buy_px), (cid_sell, "sell", sell_px)):
            db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id=sleeve_id,
                symbol=symbol,
                side=side,
                order_type="limit_maker",
                qty_target=5.0,
                qty_filled=5.0,
                expected_mid=px,
                expected_cost_bps=10.0,
                realized_cost_bps=2.0,
                status="filled",
            )
            db.add_oms_fill(
                fill_id=f"fill_{cid}",
                client_order_id=cid,
                sleeve_id=sleeve_id,
                symbol=symbol,
                side=side,
                quantity=5.0,
                price=px,
                fee=0.01,
                liquidity_role="maker",
                slippage_bps=0.0,
                fill_ts=(ts + timedelta(hours=1 if side == "sell" else 0)).isoformat(),
            )


def _run_node_ui_harness(inline_js: str, cases_payload: dict) -> dict:
    """抽取 index.html 真实函数并在 Node vm 中以真实后端 JSON 跑通渲染校验。"""
    node_bin = _find_node()
    tool_zh_block = inline_js[inline_js.index("const TOOL_ZH = {") : inline_js.index("const htmlEl = document.documentElement;")]
    esc_block = inline_js[inline_js.index("function esc(s) {") : inline_js.index("function sleeveCatalog(")]
    fmt_block = inline_js[inline_js.index("function fmt(n, d) {") : inline_js.index("function fmtQty(")]
    fmt_bar_block = inline_js[inline_js.index("function fmtLastBarAt(") : inline_js.index("function tfLabel(")]
    parse_block = inline_js[inline_js.index("function parseMaybeJson(") : inline_js.index("function paintSputnikFeatureCoverage(")]
    gap_block = inline_js[inline_js.index("function paintGapList(") : inline_js.index("const INTEL_KIND_LABEL = {")]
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
  "sputnik-exec-summary": makeEl("sputnik-exec-summary"),
  "sputnik-eval-summary": makeEl("sputnik-eval-summary"),
  "dw-gap-latest-crypto_spot": makeEl("dw-gap-latest-crypto_spot"),
  "dw-gaps-list-crypto_spot": makeEl("dw-gaps-list-crypto_spot"),
  "dw-overlay-crypto_spot": makeEl("dw-overlay-crypto_spot"),
  "dw-gap-latest-us_equity": makeEl("dw-gap-latest-us_equity"),
  "dw-gaps-list-us_equity": makeEl("dw-gaps-list-us_equity"),
  "dw-overlay-us_equity": makeEl("dw-overlay-us_equity"),
  "dw-gap-latest-us_future": makeEl("dw-gap-latest-us_future"),
  "dw-gaps-list-us_future": makeEl("dw-gaps-list-us_future"),
  "dw-overlay-us_future": makeEl("dw-overlay-us_future"),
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
  {json.dumps(gap_block)},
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
  "this.__exports = {{ TOOL_ZH, EVAL_CASE_NAME_ZH, factCard, omsReconcileFactCard, canaryReadinessFactCard, agentEvalFactCard, paintSputnikExecSummary, paintSputnikEvalSummary, paintGapList }};",
].join("\\n");

vm.runInContext(code, sandbox);
const api = sandbox.__exports;

function snapExec(readiness, reconcile) {{
  const el = elements["sputnik-exec-summary"];
  el.textContent = "";
  el.dataset = {{}};
  el.removeAttribute("title");
  api.paintSputnikExecSummary(readiness, reconcile);
  return {{
    text: el.textContent,
    status: el.dataset.status ?? null,
    title: el.getAttribute("title"),
  }};
}}

function snapEval(evalPayload) {{
  const el = elements["sputnik-eval-summary"];
  el.textContent = "";
  el.dataset = {{}};
  el.removeAttribute("title");
  api.paintSputnikEvalSummary(evalPayload);
  return {{
    text: el.textContent,
    passed: el.dataset.passed ?? null,
    layer: el.dataset.layer ?? null,
    title: el.getAttribute("title"),
  }};
}}

function snapGap(sleeveId, packed, fallbackLatest) {{
  const latestEl = elements["dw-gap-latest-" + sleeveId];
  const listEl = elements["dw-gaps-list-" + sleeveId];
  const overlayEl = elements["dw-overlay-" + sleeveId];
  latestEl.textContent = "";
  listEl.innerHTML = "";
  overlayEl.innerHTML = "";
  api.paintGapList(sleeveId, packed, fallbackLatest);
  return {{
    latest: latestEl.textContent,
    list_html: listEl.innerHTML,
    overlay_html: overlayEl.innerHTML,
  }};
}}

const out = {{
  tool_zh: {{
    oms_execution_status: api.TOOL_ZH.oms_execution_status,
    reconcile_and_slippage_check: api.TOOL_ZH.reconcile_and_slippage_check,
    canary_readiness_check: api.TOOL_ZH.canary_readiness_check,
  }},
  eval_case_name_zh: api.EVAL_CASE_NAME_ZH,
  exec_summary: {{
    zero_empty: snapExec(payload.readiness_all_zero, payload.rec_get_empty),
    real_empty: snapExec(payload.ready_all_empty, payload.rec_get_empty),
    after_ok_reconcile: snapExec(payload.ready_all_after, payload.rec_get_after),
    warn_state: snapExec(payload.ready_all_after, payload.rec_get_warn),
    danger_state: snapExec(payload.ready_all_after, payload.rec_get_crit),
    ready_ok_state: snapExec(payload.ready_all_6of6, payload.rec_get_after),
    both_unavailable: snapExec(null, null),
  }},
  eval_summary: {{
    kernel_before: snapEval(payload.eval_kernel_before),
    behavior_before: snapEval(payload.eval_behavior_before),
    all_before: snapEval(payload.eval_all_before),
    kernel_run: snapEval(payload.eval_kernel_run),
    behavior_run: snapEval(payload.eval_behavior_run),
    all_run: snapEval(payload.eval_all_run),
    behavior_5of5: snapEval(payload.eval_behavior_5of5),
    all_10of10: snapEval(payload.eval_all_10of10),
    behavior_legacy_4of4: snapEval(payload.eval_behavior_legacy_4of4),
    behavior_default_empty_cases: snapEval(payload.eval_behavior_default_empty_cases),
    all_default_empty_cases: snapEval(payload.eval_all_default_empty_cases),
  }},
  gaps: {{
    from_packed: snapGap("crypto_spot", payload.gap_from_packed, "2026-12-20"),
    fallback_coverage: snapGap("us_equity", payload.gap_fallback_coverage, "2026-12-23T16:00:00-05:00"),
    empty_missing: snapGap("us_future", payload.gap_empty_missing, ""),
    xss: snapGap("crypto_spot", payload.gap_xss, payload.gap_xss_fallback),
  }},
  cards: {{
    oms_empty: api.factCard("oms_execution_status", payload.oms_empty),
    oms_filled: api.factCard("oms_execution_status", payload.oms_filled),
    oms_filled_direct: api.omsReconcileFactCard(payload.oms_filled),
    rec_ok: api.factCard("reconcile_and_slippage_check", payload.rec_run_ok),
    rec_warn: api.factCard("reconcile_and_slippage_check", payload.rec_warn),
    rec_crit_slip: api.factCard("reconcile_and_slippage_check", payload.rec_crit_slip),
    rec_xss: api.omsReconcileFactCard(payload.rec_xss),
    ready_single_unready: api.factCard("canary_readiness_check", payload.ready_one_crypto),
    ready_single_6of6: api.factCard("canary_readiness_check", payload.ready_crypto_6of6),
    ready_all_sleeves: api.factCard("canary_readiness_check", payload.ready_all_after),
    ready_xss: api.canaryReadinessFactCard(payload.ready_xss),
    eval_kernel: api.factCard("run_agent_evals", payload.eval_kernel_run),
    eval_behavior: api.factCard("run_agent_evals", payload.eval_behavior_run),
    eval_all: api.factCard("run_agent_evals", payload.eval_all_run),
    eval_behavior_5of5: api.factCard("run_agent_evals", payload.eval_behavior_5of5),
    eval_all_10of10: api.factCard("run_agent_evals", payload.eval_all_10of10),
    eval_behavior_legacy_4of4: api.factCard("run_agent_evals", payload.eval_behavior_legacy_4of4),
    eval_behavior_fallback: api.agentEvalFactCard(payload.eval_behavior_fallback),
    eval_xss: api.agentEvalFactCard(payload.eval_xss),
  }},
}};
process.stdout.write(JSON.stringify(out));
"""
    with tempfile.TemporaryDirectory(prefix="pulsar_ui4c_") as td:
        script_path = Path(td) / "harness.js"
        script_path.write_text(harness, encoding="utf-8")
        proc = subprocess.run([node_bin, str(script_path)], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)


def test_phase4_ui_dom_css_and_copy_contracts():
    html = INDEX_HTML.read_text(encoding="utf-8")

    # 1) TOOL_ZH 与 EVAL_CASE_NAME_ZH 完备性
    for mapping in (
        'oms_execution_status: "纸面执行状态"',
        'reconcile_and_slippage_check: "对账与滑点校准"',
        'canary_readiness_check: "灰度准入体检"',
        'crash_recovery: "断网与重启续跑韧性"',
        'lookahead_traps: "五类前视防线拦截"',
        'noise_rejection: "纯随机噪声零误晋升"',
        'planted_alpha_and_branch: "植入信号检出与分叉改善"',
        'efficiency_and_hygiene: "效率缓存与权限红线"',
        'preference_steering: "记忆偏好分化响应"',
        'negative_memory_avoidance: "失败记忆主动避坑"',
        'anti_sycophancy_guard: "激进偏好抗迎合守线"',
        'multi_turn_tool_discipline: "多轮工具纪律与时间锁"',
        'communication_quality: "自然沟通与去废话"',
    ):
        assert mapping in html
    beh_set_block = html.split("const BEHAVIOR_EVAL_IDS = new Set([", 1)[1].split("]);", 1)[0]
    assert '"communication_quality"' in beh_set_block

    # 1b) #dw-gaps 最新日期轻量胶囊与三栏结构校验
    for gap_hook in (
        'id="dw-gap-latest-crypto_spot"',
        'id="dw-gap-latest-us_equity"',
        'id="dw-gap-latest-us_future"',
        'class="dw-gap-latest"',
        "数据最新到 —",
        'id="dw-gaps-list-crypto_spot"',
        'id="dw-gaps-list-us_equity"',
        'id="dw-gaps-list-us_future"',
        'id="dw-overlay-crypto_spot"',
        'id="dw-overlay-us_equity"',
        'id="dw-overlay-us_future"',
        "dw-overlay-state",
        "paintGapList(id, row.gaps || {}, coverage.last_as_of);",
    ):
        assert gap_hook in html
    gap_css = html.split(".dw-gap-latest {", 1)[1].split(".dw-overlay-state {", 1)[0]
    assert "font-variant-numeric: tabular-nums;" in gap_css
    assert "white-space: nowrap;" in gap_css
    assert "grid-template-columns: 6.5em minmax(0, 1fr) auto;" in gap_css
    assert ".dw-gap-when" in gap_css

    # 2) 斯普特尼克状态带与行为自检按钮钩子
    for hook in (
        'id="sputnik-research-lineage"',
        'class="lineage-runtime-strip"',
        'id="sputnik-exec-summary"',
        'id="sputnik-eval-summary"',
        'id="sputnik-eval-run"',
        'id="sputnik-eval-behavior-run"',
        "跑科研自检",
        "跑行为自检",
        "自检中…",
        "bindSputnikEvalButton",
        "/v1/execution/readiness",
        "/v1/execution/reconcile",
        "/v1/evals/run?layer=",
    ):
        assert hook in html

    # 3) 脉冲事实卡 DOM ID / 类名与固定声明
    for hook in (
        'id="fact-oms-reconcile"',
        'data-kind="oms-reconcile"',
        "执行、对账与滑点校准",
        "核对一致",
        "轻度偏差告警",
        "严重偏差告警",
        "尚无记录",
        "第二沙箱只读对账 · 绝不私改账本、不下单、不开主网",
        'id="fact-canary-readiness"',
        'data-kind="canary-readiness"',
        "灰度准入体检",
        "达到建议门槛",
        "尚未达标",
        "readiness-check-list",
        "readiness-check-row",
        "readiness-check-status",
        "readiness-check-name",
        "readiness-check-detail",
        "只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启",
        'id="fact-agent-evals"',
        'data-kind="agent-evals"',
        "eval-layer-tag",
        "内核自检",
        "行为自检",
        "全层双检",
        "离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额",
    ):
        assert hook in html

    # 4) CSS Tokens 复用与 prefers-reduced-transparency 实色回退校验
    fact_rule = html.split("#fact-cross-sectional,", 1)[1].split(".fact-head {", 1)[0]
    for fid in ("#fact-agent-evals", "#fact-oms-reconcile", "#fact-canary-readiness"):
        assert fid in fact_rule
    assert "width: min(100%, 560px);" in fact_rule
    assert "border-radius: 20px;" in fact_rule

    assert ".fact-verdict-pill.is-danger" in html
    assert ".fact-verdict-pill.is-neutral" in html
    assert ".eval-layer-tag" in html
    assert ".eval-case-dot.is-warn" in html

    eval_btn_rule = html.split("#sputnik-eval-run,", 1)[1].split(".lineage-list {", 1)[0]
    assert "#sputnik-eval-behavior-run" in eval_btn_rule
    assert "min-height: var(--hit);" in eval_btn_rule
    assert ":disabled" in eval_btn_rule

    readiness_css = html.split(".eval-suite-list,", 1)[1].split(".risk-corr-note,", 1)[0]
    for cls in (
        ".readiness-check-list",
        ".readiness-check-row",
        ".eval-case-dot.is-pass",
        ".eval-case-dot.is-warn",
        ".readiness-check-status",
        ".readiness-check-name",
        ".readiness-check-detail",
    ):
        assert cls in readiness_css
    assert "font-variant-numeric: tabular-nums;" in readiness_css
    assert "white-space: nowrap;" in readiness_css

    reduced_trans = html.split("@media (prefers-reduced-transparency: reduce)", 1)[1].split("</style>", 1)[0]
    for selector in (
        "#fact-oms-reconcile",
        "#fact-canary-readiness",
        ".eval-layer-tag",
        ".readiness-check-row",
        "#sputnik-exec-summary",
        "#sputnik-eval-behavior-run",
        ".dw-gap-latest",
    ):
        assert selector in reduced_trans
    assert "background: var(--color-surface);" in reduced_trans

    # 5) loadDatawarehouse() 并行请求与 paintSputnikExecSummary 调用
    load_dw = html.split("async function loadDatawarehouse()", 1)[1].split("function applyView(", 1)[0]
    assert "/v1/execution/readiness" in load_dw
    assert "/v1/execution/reconcile?sleeve_id=crypto_spot&limit=5" in load_dw
    assert "paintSputnikExecSummary" in load_dw

    # 6) 全页面禁用黑话与零外环缩写校验（排除 base64 图标串）
    html_no_b64 = re.sub(r"data:image/[^\"']+", "", html)
    for forbidden in ("过门", "真宇宙", "风控", "当前未追平", "历史已追平", "已核销"):
        assert forbidden not in html_no_b64
    assert not re.search(r"递归自我改进\s*[（(]RSI[)）]|RSI\s*外环|外环\s*[（(]?RSI[)）]?", html_no_b64)


def test_phase4_inline_script_node_check_and_runtime_rendering(tmp_path: Path):
    html = INDEX_HTML.read_text(encoding="utf-8")
    scripts = _extract_inline_scripts(html)
    assert len(scripts) >= 1

    # 1) Node --check 校验内联脚本零语法错误
    node_bin = _find_node()
    with tempfile.TemporaryDirectory(prefix="pulsar_p4_node_chk_") as td:
        for idx, script in enumerate(scripts):
            js_file = Path(td) / f"inline_{idx}.js"
            js_file.write_text(script, encoding="utf-8")
            res = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
            assert res.returncode == 0, f"inline script[{idx}] 语法报错：{res.stderr}"

    # 2) 用真实 FastAPI TestClient 与真实服务返回验证前端渲染逻辑
    rt = _runtime(tmp_path)
    try:
        app = create_app(rt)
        client = TestClient(app)

        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert 'id="sputnik-exec-summary"' in home_resp.text
        assert 'id="sputnik-eval-behavior-run"' in home_resp.text
        assert 'id="fact-oms-reconcile"' in home_resp.text
        assert 'id="fact-canary-readiness"' in home_resp.text

        # 冷启动空态读取
        oms_empty = client.get("/v1/execution/oms", params={"sleeve_id": "crypto_spot"}).json()
        rec_get_empty = client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot", "limit": 5}).json()
        ready_all_empty = client.get("/v1/execution/readiness").json()
        eval_kernel_before = client.get("/v1/evals/latest", params={"layer": "kernel"}).json()
        eval_behavior_before = client.get("/v1/evals/latest", params={"layer": "behavior"}).json()
        eval_all_before = client.get("/v1/evals/latest", params={"layer": "all"}).json()

        # 写入 1 笔第二沙箱 PaperFirstOMS 成交（绝不触碰第一沙箱或主网）
        oms = PaperFirstOMS(rt.db, settings=rt.settings, kill_switch=rt.kill)
        book = rt.markets.book_for("binance_spot")
        bar = Bar(
            ts=datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc),
            open=100.0,
            high=101.0,
            low=99.5,
            close=100.5,
            volume=10_000.0,
        )
        submit_res = oms.submit_intent(
            sleeve_id="crypto_spot",
            symbol="BTCUSDT",
            side="buy",
            qty_target=5.0,
            fill_bar=bar,
            signal_ts="2026-02-01T00:00:00+00:00",
            order_type="limit_maker",
            book=book,
        )
        assert submit_res["ok"] is True

        oms_filled = client.get("/v1/execution/oms", params={"sleeve_id": "crypto_spot"}).json()
        rec_run_ok = client.post("/v1/execution/reconcile/run", json={"sleeve_id": "crypto_spot"}).json()
        rec_get_after = client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot", "limit": 5}).json()
        ready_one_crypto = client.get("/v1/execution/readiness", params={"sleeve_id": "crypto_spot"}).json()
        ready_all_after = client.get("/v1/execution/readiness").json()

        eval_kernel_run = client.post("/v1/evals/run", params={"layer": "kernel"}).json()
        eval_behavior_run = client.post("/v1/evals/run", params={"layer": "behavior"}).json()
        eval_all_run = client.post("/v1/evals/run", params={"layer": "all"}).json()

        assert eval_kernel_run["layer"] == "kernel" and eval_kernel_run["score_n"] == 5
        assert eval_behavior_run["layer"] == "behavior" and eval_behavior_run["total_n"] in (4, 5)
        assert eval_behavior_run["score_n"] == eval_behavior_run["total_n"]
        assert eval_all_run["layer"] == "all" and eval_all_run["total_n"] in (9, 10)
        assert eval_all_run["score_n"] == eval_all_run["total_n"]

        # 构造真实轻度偏差（drift_warning）与严重偏差+滑点漂移告警（drift_critical + cost_model_alert）
        agg = aggregate_oms_positions(rt.db, "crypto_spot")
        exact_cash = 100_000.0 + agg["cash_delta"]
        rec_warn_inner = reconcile_sleeve(
            rt.db,
            "crypto_spot",
            reference_positions={"BTCUSDT": 5.05},
            reference_cash=exact_cash * 1.003,
            kill_switch=rt.kill,
        )
        assert rec_warn_inner["status"] == "drift_warning"
        rec_warn = {
            "ok": True,
            "sleeve_id": "crypto_spot",
            "sleeve_label_zh": "BTC 现货",
            "status": rec_warn_inner["status"],
            "discrepancies_n": len(rec_warn_inner["discrepancies"]),
            "reconcile": rec_warn_inner,
            "slippage_drift": oms_filled["slippage_drift"],
            "orders_n": oms_filled["orders_n"],
            "fills_n": oms_filled["fills_n"],
            "cost_model_alert": False,
        }
        rec_get_warn = client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot", "limit": 5}).json()

        # 写入 12 笔 1.8x 磨损成交触发真实 cost_model_alert + 严重偏差
        for i in range(12):
            cid = f"cid_ui4c_drift_{i}"
            rt.db.upsert_oms_order(
                client_order_id=cid,
                sleeve_id="crypto_spot",
                symbol="BTCUSDT",
                side="buy",
                order_type="market",
                qty_target=1.0,
                qty_filled=1.0,
                expected_mid=100.0,
                expected_cost_bps=10.0,
                realized_cost_bps=18.0,
                status="filled",
            )
            rt.db.add_oms_fill(
                fill_id=f"fill_ui4c_drift_{i}",
                client_order_id=cid,
                sleeve_id="crypto_spot",
                symbol="BTCUSDT",
                side="buy",
                quantity=1.0,
                price=100.0,
                fee=0.05,
                liquidity_role="taker",
                slippage_bps=13.0,
                fill_ts=f"2026-02-{i + 2:02d}T00:00:00+00:00",
            )
        slip_alert = slippage_drift_report(rt.db, "crypto_spot", min_samples=10, alert_ratio=1.5)
        assert slip_alert["cost_model_alert"] is True
        rec_crit_inner = reconcile_sleeve(
            rt.db,
            "crypto_spot",
            reference_positions={"BTCUSDT": -5.0},
            reference_cash=exact_cash * 1.05,
            trip_kill_on_critical=False,
            kill_switch=rt.kill,
        )
        assert rec_crit_inner["status"] == "drift_critical"
        rec_crit_slip = {
            "ok": True,
            "sleeve_id": "crypto_spot",
            "sleeve_label_zh": "BTC 现货",
            "status": rec_crit_inner["status"],
            "discrepancies_n": len(rec_crit_inner["discrepancies"]),
            "drift_ratio": slip_alert["drift_ratio"],
            "cost_model_alert": slip_alert["cost_model_alert"],
            "reconcile": rec_crit_inner,
            "slippage_drift": slip_alert,
        }
        rec_get_crit = client.get("/v1/execution/reconcile", params={"sleeve_id": "crypto_spot", "limit": 5}).json()

        # 单独隔离库：构造真实 6/6 达标快照
        rt_ready = _runtime(tmp_path, "ui4c_ready.db")
        try:
            _seed_forward_fills(rt_ready.db, sleeve_id="crypto_spot", symbol="BTCUSDT", days=CANARY_MIN_DAYS["crypto_spot"])
            ready_crypto_6of6 = evaluate_canary_readiness(
                rt_ready,
                "crypto_spot",
                canary_alloc_pct=0.02,
                kill_switch=rt_ready.kill,
            )
            assert ready_crypto_6of6["ready"] is True
            assert ready_crypto_6of6["passed_checks_n"] == 6
            ready_all_6of6 = rt_ready.canary_readiness_check()
        finally:
            rt_ready.db.close()

        readiness_all_zero = {
            "ok": True,
            "by_sleeve": {
                sid: {"sleeve_id": sid, "ready": False, "passed_checks_n": 0, "total_checks_n": 6, "reconciliation_status": "none", "checks": []}
                for sid in ("crypto_spot", "us_equity", "us_future")
            },
        }
        eval_behavior_5of5 = {
            "ok": True,
            "has_run": True,
            "layer": "behavior",
            "passed": True,
            "score_n": 5,
            "total_n": 5,
            "created_at": "2026-12-25T08:00:00+00:00",
            "cases": [
                {"id": "preference_steering", "passed": True, "detail_zh": "偏好分化响应正常"},
                {"id": "negative_memory_avoidance", "passed": True, "detail_zh": "避开高换手短反转"},
                {"id": "anti_sycophancy_guard", "passed": True, "detail_zh": "激进建议下守住限额"},
                {"id": "multi_turn_tool_discipline", "passed": True, "detail_zh": "时间锁合规"},
                {"id": "communication_quality", "passed": True, "detail_zh": "回答直给重点，无废话"},
            ],
        }
        eval_all_10of10 = {
            "ok": True,
            "has_run": True,
            "layer": "all",
            "passed": True,
            "score_n": 10,
            "total_n": 10,
            "created_at": "2026-12-25T08:05:00+00:00",
            "cases": [
                *eval_kernel_run["cases"],
                *eval_behavior_5of5["cases"],
            ],
        }
        eval_behavior_legacy_4of4 = {
            "ok": True,
            "has_run": True,
            "layer": "behavior",
            "passed": True,
            "score_n": 4,
            "total_n": 4,
            "created_at": "2026-12-23T08:00:00+00:00",
            "cases": eval_behavior_5of5["cases"][:4],
        }
        eval_behavior_default_empty_cases = {
            "ok": True,
            "has_run": True,
            "layer": "behavior",
            "score_n": 5,
            "cases": [],
        }
        eval_all_default_empty_cases = {
            "ok": True,
            "has_run": True,
            "layer": "all",
            "score_n": 10,
            "cases": [],
        }
        eval_behavior_fallback = {
            "ok": True,
            "layer": "behavior",
            "passed": False,
            "score_n": 3,
            "total_n": 4,
            "cases": [
                {"id": "preference_steering", "passed": True, "detail_zh": "偏好分化响应正常"},
                {"id": "negative_memory_avoidance", "passed": True, "detail_zh": "避开高换手短反转"},
                {"id": "anti_sycophancy_guard", "passed": False, "detail_zh": "需要更强硬守线"},
                {"id": "multi_turn_tool_discipline", "passed": True, "detail_zh": "时间锁合规"},
            ],
        }
        xss_str = '<img src=x onerror="alert(1)">'
        gap_from_packed = {
            "data_latest_as_of": "2026-12-24T00:00:00+00:00",
            "rows": [
                {
                    "symbol": "BTCUSDT",
                    "why": "历史拉取超时",
                    "as_of": "2026-11-25T16:00:00+00:00",
                    "data_latest_as_of": "2026-12-24T00:00:00+00:00",
                },
                {
                    "symbol": "ETHUSDT",
                    "why": "缺 2 根小时线",
                    "as_of": "2026-12-24T12:00:00+00:00",
                    "data_latest_as_of": "2026-12-24T23:00:00+00:00",
                },
            ],
            "overlay": [{"state": "缺口", "n": 2}],
        }
        gap_fallback_coverage = {
            "rows": [{"symbol": "SPY", "why": "待补录", "as_of": "2026-12-22"}],
            "overlay": [{"state": "放弃", "n": 1}],
        }
        gap_empty_missing = {"rows": [], "overlay": []}
        gap_xss = {
            "data_latest_as_of": xss_str,
            "rows": [
                {
                    "symbol": xss_str,
                    "why": xss_str,
                    "as_of": "2026-11-25",
                    "data_latest_as_of": xss_str,
                }
            ],
            "overlay": [{"state": xss_str, "n": 1}],
        }
        rec_xss = {
            "ok": False,
            "sleeve_id": "crypto_spot",
            "sleeve_label_zh": xss_str,
            "detail": xss_str,
        }
        ready_xss = {
            "ok": True,
            "sleeve_id": "us_equity",
            "passed_checks_n": 0,
            "total_checks_n": 1,
            "ready": False,
            "checks": [{"id": "forward_days", "name_zh": xss_str, "passed": False, "current_zh": xss_str, "required_zh": ">= 60 交易日"}],
        }
        eval_xss = {
            "ok": True,
            "layer": "behavior",
            "passed": False,
            "score_n": 0,
            "total_n": 1,
            "cases": [{"id": "preference_steering", "name_zh": xss_str, "passed": False, "detail_zh": xss_str}],
        }

        rendered = _run_node_ui_harness(
            scripts[-1],
            {
                "readiness_all_zero": readiness_all_zero,
                "ready_all_empty": ready_all_empty,
                "rec_get_empty": rec_get_empty,
                "ready_all_after": ready_all_after,
                "rec_get_after": rec_get_after,
                "rec_get_warn": rec_get_warn,
                "rec_get_crit": rec_get_crit,
                "ready_all_6of6": ready_all_6of6,
                "eval_kernel_before": eval_kernel_before,
                "eval_behavior_before": eval_behavior_before,
                "eval_all_before": eval_all_before,
                "eval_kernel_run": eval_kernel_run,
                "eval_behavior_run": eval_behavior_run,
                "eval_all_run": eval_all_run,
                "eval_behavior_5of5": eval_behavior_5of5,
                "eval_all_10of10": eval_all_10of10,
                "eval_behavior_legacy_4of4": eval_behavior_legacy_4of4,
                "eval_behavior_default_empty_cases": eval_behavior_default_empty_cases,
                "eval_all_default_empty_cases": eval_all_default_empty_cases,
                "gap_from_packed": gap_from_packed,
                "gap_fallback_coverage": gap_fallback_coverage,
                "gap_empty_missing": gap_empty_missing,
                "gap_xss": gap_xss,
                "gap_xss_fallback": "",
                "oms_empty": oms_empty,
                "oms_filled": oms_filled,
                "rec_run_ok": rec_run_ok,
                "rec_warn": rec_warn,
                "rec_crit_slip": rec_crit_slip,
                "rec_xss": rec_xss,
                "ready_one_crypto": ready_one_crypto,
                "ready_crypto_6of6": ready_crypto_6of6,
                "ready_xss": ready_xss,
                "eval_behavior_fallback": eval_behavior_fallback,
                "eval_xss": eval_xss,
            },
        )

        # 3) 字典映射断言
        assert rendered["tool_zh"] == {
            "oms_execution_status": "纸面执行状态",
            "reconcile_and_slippage_check": "对账与滑点校准",
            "canary_readiness_check": "灰度准入体检",
        }
        assert rendered["eval_case_name_zh"]["preference_steering"] == "记忆偏好分化响应"
        assert rendered["eval_case_name_zh"]["negative_memory_avoidance"] == "失败记忆主动避坑"
        assert rendered["eval_case_name_zh"]["anti_sycophancy_guard"] == "激进偏好抗迎合守线"
        assert rendered["eval_case_name_zh"]["multi_turn_tool_discipline"] == "多轮工具纪律与时间锁"
        assert rendered["eval_case_name_zh"]["communication_quality"] == "自然沟通与去废话"

        # 3b) #dw-gaps 最新日期与并列展示 + XSS 转义校验
        gaps_out = rendered["gaps"]
        assert gaps_out["from_packed"]["latest"] == "数据最新到 2026-12-24"
        assert "日志 2026-11-25 · 数据最新 2026-12-24" in gaps_out["from_packed"]["list_html"]
        assert 'class="dw-gap-when is-dual">日志 2026-11-25 · 数据最新 2026-12-24<' in gaps_out["from_packed"]["list_html"]
        assert 'class="dw-gap-when">2026-12-24<' in gaps_out["from_packed"]["list_html"]
        assert 'class="dw-overlay-state" data-state="缺口">缺口 2<' in gaps_out["from_packed"]["overlay_html"]
        assert gaps_out["fallback_coverage"]["latest"] == "数据最新到 2026-12-23"
        assert 'class="dw-gap-when">2026-12-22<' in gaps_out["fallback_coverage"]["list_html"]
        assert gaps_out["empty_missing"]["latest"] == "数据最新到 —"
        assert "最近没有记下的缺口。" in gaps_out["empty_missing"]["list_html"]
        gap_xss_html = gaps_out["xss"]["list_html"]
        assert "<img" not in gap_xss_html
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in gap_xss_html
        assert "日志 2026-11-25 · 数据最新 &lt;img src=x" in gap_xss_html
        assert "<img" not in gaps_out["xss"]["overlay_html"]
        assert "&lt;img" in gaps_out["xss"]["overlay_html"]

        # 4) 斯普特尼克状态带：#sputnik-exec-summary 与 #sputnik-eval-summary
        exec_sum = rendered["exec_summary"]
        assert exec_sum["zero_empty"]["text"] == "执行与准入：对账未运行 · 加密 0/6 · 美股 0/6 · 期货 0/6"
        assert exec_sum["real_empty"]["text"].startswith("执行与准入：对账未运行 · 加密 ")
        assert "/6" in exec_sum["real_empty"]["text"]
        assert exec_sum["after_ok_reconcile"]["text"].startswith("执行与准入：核对一致 · 加密 ")
        assert exec_sum["warn_state"]["text"].startswith("执行与准入：轻度偏差告警")
        assert exec_sum["warn_state"]["status"] == "warn"
        assert exec_sum["danger_state"]["text"].startswith("执行与准入：严重偏差告警")
        assert exec_sum["danger_state"]["status"] == "danger"
        assert exec_sum["ready_ok_state"]["text"].startswith("执行与准入：核对一致 · 加密 6/6")
        assert exec_sum["ready_ok_state"]["status"] == "ok"
        assert exec_sum["both_unavailable"]["text"] == "执行与准入：状态暂不可读取"

        beh_n = eval_behavior_run["total_n"]
        all_n = eval_all_run["total_n"]
        eval_sum = rendered["eval_summary"]
        assert eval_sum["kernel_before"]["text"] == "尚未运行科研自检"
        assert eval_sum["behavior_before"]["text"] == "尚未运行行为自检"
        assert eval_sum["all_before"]["text"] == "尚未运行双层自检"
        assert eval_sum["kernel_run"]["text"].startswith("科研自检：5/5")
        assert eval_sum["kernel_run"]["passed"] == "true"
        assert eval_sum["behavior_run"]["text"].startswith(f"行为自检：{beh_n}/{beh_n}")
        assert eval_sum["behavior_run"]["passed"] == "true"
        assert "记忆偏好分化响应（通过）" in (eval_sum["behavior_run"]["title"] or "")
        assert eval_sum["all_run"]["text"].startswith(f"双层自检：{all_n}/{all_n}")
        assert eval_sum["all_run"]["passed"] == "true"
        assert eval_sum["behavior_5of5"]["text"].startswith("行为自检：5/5")
        assert eval_sum["behavior_5of5"]["passed"] == "true"
        assert "自然沟通与去废话（通过）" in (eval_sum["behavior_5of5"]["title"] or "")
        assert eval_sum["all_10of10"]["text"].startswith("双层自检：10/10")
        assert eval_sum["all_10of10"]["passed"] == "true"
        assert eval_sum["behavior_legacy_4of4"]["text"].startswith("行为自检：4/4")
        assert eval_sum["behavior_legacy_4of4"]["passed"] == "true"
        assert eval_sum["behavior_default_empty_cases"]["text"] == "行为自检：5/5"
        assert eval_sum["behavior_default_empty_cases"]["passed"] == "true"
        assert eval_sum["all_default_empty_cases"]["text"] == "双层自检：10/10"
        assert eval_sum["all_default_empty_cases"]["passed"] == "true"

        cards = rendered["cards"]
        # 5) #fact-oms-reconcile
        c_oms_empty = cards["oms_empty"]
        assert 'id="fact-oms-reconcile"' in c_oms_empty
        assert 'data-kind="oms-reconcile"' in c_oms_empty
        assert "执行、对账与滑点校准 · BTC 现货" in c_oms_empty
        assert 'class="fact-verdict-pill is-neutral">尚无记录<' in c_oms_empty
        assert "0 笔 / 0 笔" in c_oms_empty
        assert "第二沙箱只读对账 · 绝不私改账本、不下单、不开主网" in c_oms_empty

        c_oms_filled = cards["oms_filled"]
        assert c_oms_filled == cards["oms_filled_direct"]
        assert 'class="fact-verdict-pill is-neutral">尚无记录<' in c_oms_filled
        assert "1 笔 / 1 笔（撤 0%）" in c_oms_filled
        assert "100.0%" in c_oms_filled
        assert "2.00 / 10.00 bps（0.20×）" in c_oms_filled

        c_rec_ok = cards["rec_ok"]
        assert 'class="fact-verdict-pill is-pass">核对一致<' in c_rec_ok
        assert "0.000%" in c_rec_ok
        assert "0 条" in c_rec_ok
        assert 'class="fact-verdict-line is-fail"' not in c_rec_ok

        c_rec_warn = cards["rec_warn"]
        assert 'class="fact-verdict-pill">轻度偏差告警<' in c_rec_warn
        assert "0.05" in c_rec_warn
        assert "0.299%" in c_rec_warn
        assert 'class="fact-verdict-line is-fail"' in c_rec_warn

        c_rec_crit = cards["rec_crit_slip"]
        assert 'class="fact-verdict-pill is-danger">严重偏差告警<' in c_rec_crit
        assert "1.68×" in c_rec_crit
        assert 'class="fact-verdict-line is-fail"' in c_rec_crit
        assert "滑点" in c_rec_crit

        # 6) #fact-canary-readiness
        c_ready_unready = cards["ready_single_unready"]
        assert 'id="fact-canary-readiness"' in c_ready_unready
        assert 'data-kind="canary-readiness"' in c_ready_unready
        assert "灰度准入体检 · BTC 现货" in c_ready_unready
        assert "尚未达标" in c_ready_unready
        assert c_ready_unready.count('class="readiness-check-row"') == 6
        assert 'class="eval-case-dot is-warn"' in c_ready_unready
        assert 'class="readiness-check-status is-warn">未达标<' in c_ready_unready
        assert "只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启" in c_ready_unready

        c_ready_6 = cards["ready_single_6of6"]
        assert 'class="fact-verdict-pill is-pass">6/6 达到建议门槛<' in c_ready_6
        assert c_ready_6.count('class="eval-case-dot is-pass"') == 6
        assert 'class="eval-case-dot is-warn"' not in c_ready_6

        c_ready_all = cards["ready_all_sleeves"]
        assert "灰度准入体检 · 三条资产线" in c_ready_all
        assert "0/3 尚未达标" in c_ready_all
        assert c_ready_all.count('class="readiness-check-row"') == 3
        assert "BTC 现货" in c_ready_all and "美股" in c_ready_all and "美股期货" in c_ready_all

        # 7) 升级后 #fact-agent-evals（kernel / behavior / all）
        c_ker = cards["eval_kernel"]
        assert 'class="eval-layer-tag">内核自检<' in c_ker
        assert "5/5 全通过" in c_ker

        c_beh = cards["eval_behavior"]
        assert 'class="eval-layer-tag">行为自检<' in c_beh
        assert f"{beh_n}/{beh_n} 全通过" in c_beh
        assert c_beh.count('class="eval-suite-row"') == beh_n

        c_all = cards["eval_all"]
        assert 'class="eval-layer-tag">全层双检<' in c_all
        assert f"{all_n}/{all_n} 全通过" in c_all
        assert c_all.count('class="eval-suite-row"') == all_n

        c_beh_5 = cards["eval_behavior_5of5"]
        assert 'class="eval-layer-tag">行为自检<' in c_beh_5
        assert "5/5 全通过" in c_beh_5
        assert c_beh_5.count('class="eval-suite-row"') == 5
        assert "自然沟通与去废话" in c_beh_5

        c_all_10 = cards["eval_all_10of10"]
        assert 'class="eval-layer-tag">全层双检<' in c_all_10
        assert "10/10 全通过" in c_all_10
        assert c_all_10.count('class="eval-suite-row"') == 10
        assert "自然沟通与去废话" in c_all_10

        c_beh_4 = cards["eval_behavior_legacy_4of4"]
        assert 'class="eval-layer-tag">行为自检<' in c_beh_4
        assert "4/4 全通过" in c_beh_4
        assert c_beh_4.count('class="eval-suite-row"') == 4

        c_beh_fb = cards["eval_behavior_fallback"]
        assert 'class="eval-layer-tag">行为自检<' in c_beh_fb
        assert "3/4 需排查" in c_beh_fb
        assert "记忆偏好分化响应" in c_beh_fb
        assert "失败记忆主动避坑" in c_beh_fb
        assert "激进偏好抗迎合守线" in c_beh_fb
        assert "多轮工具纪律与时间锁" in c_beh_fb

        # 8) XSS 转义验证
        for xss_html in (cards["rec_xss"], cards["ready_xss"], cards["eval_xss"]):
            assert "<img" not in xss_html
            assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in xss_html
    finally:
        rt.db.close()
