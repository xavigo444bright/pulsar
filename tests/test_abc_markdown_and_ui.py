"""A + B + C 联合升级前端契约与端到端联调单测（对应设计规范 §20）。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.datawarehouse.facade import warehouse_page
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime
from pulsar.services.universe_screen import screen_universe_alpha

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


def _runtime(tmp_path: Path, name: str = "abc_ui.db"):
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


def _make_bars(symbol: str, n: int = 260, *, with_vwap: bool = True, drift: float = 0.0012) -> list[Bar]:
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    bars: list[Bar] = []
    px = 100.0
    for idx in range(n):
        wave = 0.008 if (idx % 7) < 4 else -0.006
        open_px = px
        close_px = max(5.0, open_px * (1.0 + drift + wave))
        high_px = max(open_px, close_px) * 1.005
        low_px = min(open_px, close_px) * 0.995
        vwap_val = (high_px + low_px + close_px) / 3.0 if with_vwap else None
        bars.append(
            Bar(
                symbol=symbol,
                ts=base + timedelta(days=idx),
                open=round(open_px, 4),
                high=round(high_px, 4),
                low=round(low_px, 4),
                close=round(close_px, 4),
                volume=100000.0 + idx * 500.0,
                vwap=round(vwap_val, 4) if vwap_val is not None else None,
            )
        )
        px = close_px
    return bars


def _write_tape_file(
    data_dir: Path,
    market_id: str,
    symbol: str,
    timeframe: str,
    *,
    native_bars: int,
    fallback_bars: int,
    as_of: str = "2026-12-20",
) -> None:
    folder = data_dir / "tapes" / market_id
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    total = native_bars + fallback_bars
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(total):
        row = {
            "ts": (base + timedelta(days=i)).isoformat(),
            "open": 100.0,
            "high": 102.0,
            "low": 99.0,
            "close": 101.0,
            "volume": 5000.0,
        }
        if i < native_bars:
            row["vwap"] = 100.8
        rows.append(row)
    payload = {
        "symbol": symbol,
        "timeframe": timeframe,
        "tape": "binance_public" if market_id == "binance_spot" else "ibkr",
        "as_of": as_of,
        "n": len(rows),
        "bars": rows,
    }
    (folder / f"{symbol}_{timeframe}.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def _run_node_abc_harness(inline_js: str, payload: dict) -> dict:
    """从 index.html 抽取真实 A/B/C 函数并在 Node vm 中执行运行态断言。"""
    node_bin = _find_node()
    tool_zh_block = inline_js[inline_js.index("const TOOL_ZH = {") : inline_js.index("const htmlEl = document.documentElement;")]
    esc_block = inline_js[inline_js.index("function esc(s) {") : inline_js.index("function sleeveCatalog(")]
    fmt_block = inline_js[inline_js.index("function fmt(n, d) {") : inline_js.index("function fmtQty(")]
    parse_block = inline_js[inline_js.index("function parseMaybeJson(") : inline_js.index("function paintSputnikFeatureCoverage(")]
    vwap_block = inline_js[inline_js.index("function paintVwapCoverage(") : inline_js.index("function parseMaybeJson(")]
    fact_block = inline_js[inline_js.index("function factCard(tool, data) {") : inline_js.index("function dustFactCard(")]
    md_and_add_block = inline_js[inline_js.index("const BOT_MODEL_TAG_RE = ") : inline_js.index("function setThinking(")]

    harness = f"""
const vm = require("node:vm");
const payload = {json.dumps(payload, ensure_ascii=False)};

function makeEl(tag, id) {{
  const attrs = {{}};
  const el = {{
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    className: "",
    textContent: "",
    _innerHTML: "",
    dataset: {{}},
    hidden: false,
    children: [],
    _pre: {{ textContent: "" }},
    get innerHTML() {{ return this._innerHTML; }},
    set innerHTML(v) {{ this._innerHTML = String(v); }},
    querySelector(sel) {{
      if (sel === "pre" && this._innerHTML.includes("<pre></pre>")) return this._pre;
      return null;
    }},
    insertBefore(node) {{ this.children.unshift(node); }},
    appendChild(node) {{ this.children.push(node); return node; }},
    get firstChild() {{ return this.children[0] || null; }},
    setAttribute(k, v) {{ attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; }},
    removeAttribute(k) {{ delete attrs[k]; }},
    attrs,
  }};
  return el;
}}

const elements = {{
  "dw-as-of-crypto_spot": makeEl("dd", "dw-as-of-crypto_spot"),
  "dw-n-crypto_spot": makeEl("dd", "dw-n-crypto_spot"),
  "dw-member-note-crypto_spot": makeEl("p", "dw-member-note-crypto_spot"),
  "dw-covered-crypto_spot": makeEl("dd", "dw-covered-crypto_spot"),
  "dw-last-crypto_spot": makeEl("dd", "dw-last-crypto_spot"),
  "dw-vwap-crypto_spot": makeEl("p", "dw-vwap-crypto_spot"),
  "dw-as-of-us_equity": makeEl("dd", "dw-as-of-us_equity"),
  "dw-n-us_equity": makeEl("dd", "dw-n-us_equity"),
  "dw-member-note-us_equity": makeEl("p", "dw-member-note-us_equity"),
  "dw-covered-us_equity": makeEl("dd", "dw-covered-us_equity"),
  "dw-last-us_equity": makeEl("dd", "dw-last-us_equity"),
  "dw-vwap-us_equity": makeEl("p", "dw-vwap-us_equity"),
  "dw-as-of-us_future": makeEl("dd", "dw-as-of-us_future"),
  "dw-n-us_future": makeEl("dd", "dw-n-us_future"),
  "dw-member-note-us_future": makeEl("p", "dw-member-note-us_future"),
  "dw-covered-us_future": makeEl("dd", "dw-covered-us_future"),
  "dw-last-us_future": makeEl("dd", "dw-last-us_future"),
  "dw-vwap-us_future": makeEl("p", "dw-vwap-us_future"),
  "dw-side-summary": makeEl("p", "dw-side-summary"),
}};

const logEl = makeEl("div", "log");
logEl.scrollTop = 0;
logEl.scrollHeight = 0;

const sandbox = {{
  document: {{
    getElementById(id) {{ return elements[id] || null; }},
    createElement(tag) {{ return makeEl(tag, ""); }},
  }},
  logEl,
  lastOverview: null,
  watchlistEditing: false,
  dashText(v) {{ return v == null || v === "" ? "—" : String(v); }},
  paintGapList() {{}},
  paintSputnikRegimes() {{}},
  paintTapeBoard() {{}},
  sleeveCatalog() {{ return []; }},
  paintSputnikIntel() {{}},
  paintSputnikFundamentals() {{}},
  updateEmpty() {{}},
  persistSession() {{}},
  selfImproveFactCard() {{ return ""; }},
  dustFactCard() {{ return ""; }},
  dustPromoteCard() {{ return ""; }},
  incumbentLabel() {{ return "RSI(14)"; }},
  backtestTape(t) {{ return t || "—"; }},
  fmtFracPct(n) {{ return String(n); }},
  factorLabel() {{ return ""; }},
  stateClass(s) {{ return s || ""; }},
  STATE_ZH: {{}},
  EVAL_CASE_NAME_ZH: {{}},
  BEHAVIOR_EVAL_IDS: new Set(),
}};
vm.createContext(sandbox);

const code = [
  {json.dumps(tool_zh_block)},
  {json.dumps(esc_block)},
  {json.dumps(fmt_block)},
  {json.dumps(parse_block)},
  {json.dumps(vwap_block)},
  {json.dumps(fact_block)},
  {json.dumps(md_and_add_block)},
  "this.__exports = {{ TOOL_ZH, splitBotModelTag, renderPulseMarkdown, factCard, universeScreenFactCard, paintVwapCoverage, paintDatawarehouse, add }};",
].join("\\n");

vm.runInContext(code, sandbox);
const api = sandbox.__exports;

function snapVwap(sleeveId, vwapCov, cov) {{
  const el = elements["dw-vwap-" + sleeveId];
  el.textContent = "";
  el.dataset = {{}};
  el.removeAttribute("title");
  api.paintVwapCoverage(sleeveId, vwapCov, cov);
  return {{
    text: el.textContent,
    state: el.dataset.vwapState || null,
    title: el.getAttribute("title"),
  }};
}}

api.add("user", "**用户原样** <script>alert(1)</script>", null, null, {{ skipPersist: true }});
const userBubble = logEl.children[logEl.children.length - 1];

api.add("bot", "Gemini · gemini-2.5-pro\\n### 结论\\n\\n见下表。", "screen_universe_alpha", payload.screen_pass, {{ skipPersist: true }});
const botLiveBubble = logEl.children[logEl.children.length - 1];

api.add("bot", "OpenRouter · anthropic/claude-sonnet\\n回放 **正文**", "", null, {{ skipPersist: true }});
const botReplayBubble = logEl.children[logEl.children.length - 1];

api.add("bot", "仅普通正文，无模型首行", "", null, {{ skipPersist: true, model: "rules" }});
const botRulesBubble = logEl.children[logEl.children.length - 1];

api.paintDatawarehouse(payload.real_warehouse_page);
const realDwVwap = {{
  crypto_spot: {{
    text: elements["dw-vwap-crypto_spot"].textContent,
    state: elements["dw-vwap-crypto_spot"].dataset.vwapState || null,
    title: elements["dw-vwap-crypto_spot"].getAttribute("title"),
  }},
  us_equity: {{
    text: elements["dw-vwap-us_equity"].textContent,
    state: elements["dw-vwap-us_equity"].dataset.vwapState || null,
    title: elements["dw-vwap-us_equity"].getAttribute("title"),
  }},
  us_future: {{
    text: elements["dw-vwap-us_future"].textContent,
    state: elements["dw-vwap-us_future"].dataset.vwapState || null,
    title: elements["dw-vwap-us_future"].getAttribute("title"),
  }},
}};

const out = {{
  tool_zh: {{
    screen_universe_alpha: api.TOOL_ZH.screen_universe_alpha,
    warehouse_audit: api.TOOL_ZH.warehouse_audit,
    maintain_warehouse: api.TOOL_ZH.maintain_warehouse,
  }},
  md: {{
    rich: api.renderPulseMarkdown(payload.md_rich),
    xss: api.renderPulseMarkdown(payload.md_xss),
    xss_placeholder: api.renderPulseMarkdown(payload.md_xss_placeholder),
    code_link_label: api.renderPulseMarkdown(payload.md_code_link_label),
    code_no_reparse: api.renderPulseMarkdown(payload.md_code),
    split_gemini: api.splitBotModelTag("Gemini · gemini-2.5-pro\\n你好世界"),
    split_compatible: api.splitBotModelTag("兼容接口 · qwen3\\n第二行"),
    split_plain: api.splitBotModelTag("普通第一行\\n普通第二行"),
  }},
  bubbles: {{
    user_pre: userBubble._pre.textContent,
    user_html: userBubble.innerHTML,
    bot_live_html: botLiveBubble.innerHTML,
    bot_replay_html: botReplayBubble.innerHTML,
    bot_rules_html: botRulesBubble.innerHTML,
  }},
  cards: {{
    pass: api.factCard("screen_universe_alpha", payload.screen_pass),
    weak_all: api.factCard("screen_universe_alpha", payload.screen_weak_all),
    empty_top: api.factCard("screen_universe_alpha", payload.screen_empty_top),
    failed: api.factCard("screen_universe_alpha", payload.screen_failed),
    real_backend: api.factCard("screen_universe_alpha", payload.real_screen_result),
  }},
  vwap: {{
    full: snapVwap("crypto_spot", {{ vwap_native_ratio: 1.0, vwap_source: "native", native_bars: 500, total_bars: 500, inspected_symbols: 3 }}, {{ covered_n: 3 }}),
    partial_35: snapVwap("us_equity", {{ vwap_native_ratio: 0.35, vwap_source: "mixed", native_bars: 350, total_bars: 1000, inspected_symbols: 10 }}, {{ covered_n: 525 }}),
    partial_tiny: snapVwap("us_equity", {{ vwap_native_ratio: 0.002, vwap_source: "mixed", native_bars: 2, total_bars: 1000, inspected_symbols: 10 }}, {{ covered_n: 525 }}),
    none: snapVwap("us_future", {{ vwap_native_ratio: 0.0, vwap_source: "typical_price_fallback", native_bars: 0, total_bars: 400, inspected_symbols: 2 }}, {{ covered_n: 2 }}),
    unknown_empty: snapVwap("us_future", {{ vwap_native_ratio: 0.0, vwap_source: "typical_price_fallback", native_bars: 0, total_bars: 0, inspected_symbols: 0 }}, {{ covered_n: 0 }}),
    unknown_missing: snapVwap("us_future", null, {{ covered_n: 0 }}),
    real_dw: realDwVwap,
  }},
}};
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run([node_bin, "-e", harness], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Node harness 执行失败:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout)


def test_inline_script_syntax_and_static_contracts() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    scripts = _extract_inline_scripts(html)
    assert scripts, "index.html 缺少内联脚本"

    node_bin = _find_node()
    for idx, body in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as fp:
            fp.write(body)
            tmp = Path(fp.name)
        try:
            proc = subprocess.run([node_bin, "--check", str(tmp)], capture_output=True, text=True)
            assert proc.returncode == 0, f"内联脚本 #{idx} 语法错误:\n{proc.stderr}"
        finally:
            tmp.unlink(missing_ok=True)

    # 模块 A：安全 Markdown CSS 与回退
    for selector in (
        ".bot-model-tag",
        ".bot-md",
        ".bot-table-wrap",
        "table.bot-table",
        "pre.bot-code",
        ".bot-table .is-left",
        ".bot-table .is-center",
        ".bot-table .is-right",
        ".bot-table .is-num",
    ):
        assert selector in html, f"缺少模块 A CSS 规范选择器: {selector}"

    # 模块 B：#fact-universe-screen 宽度选择器组与组件样式
    width_group_start = html.index("#fact-cross-sectional,")
    width_group_end = html.index("width: min(100%, 560px);", width_group_start)
    assert "#fact-universe-screen" in html[width_group_start:width_group_end]
    for selector in (
        ".screen-scope-tag",
        ".screen-vwap-tag",
        ".screen-vwap-tag.is-native",
        ".screen-vwap-tag.is-mixed",
        ".screen-vwap-tag.is-approx",
        ".screen-formula-line",
        ".screen-kpi-grid",
        ".screen-top-wrap",
        "table.screen-top-table",
        ".screen-sym-cell",
        ".screen-origin-tag",
        ".screen-origin-tag.is-watch",
        ".screen-origin-tag.is-pool",
    ):
        assert selector in html, f"缺少模块 B CSS 规范选择器: {selector}"

    # 模块 C：斯普特尼克 #dw-coverage 三条资产线 .dw-vwap-pill 与只读边界（无手动全量补齐按钮）
    cov_start = html.index('<section class="dw-subblock" id="dw-coverage">')
    cov_end = html.index("</section>\n        <section class=\"dw-subblock\" id=\"dw-side\">", cov_start)
    cov_html = html[cov_start:cov_end]
    for sid in ("crypto_spot", "us_equity", "us_future"):
        pill_tag = f'<p class="dw-vwap-pill" id="dw-vwap-{sid}" data-vwap-state="unknown">原生 VWAP —</p>'
        assert pill_tag in cov_html, f"#dw-coverage 缺少 {sid} 原生 VWAP 胶囊"
        assert cov_html.index(f"dw-last-{sid}") < cov_html.index(f"dw-vwap-{sid}")
    assert "<button" not in cov_html, "斯普特尼克 #dw-coverage 严禁放手动全量补齐按钮"

    # 无障碍回退检查：prefers-reduced-transparency 与 prefers-reduced-motion
    rt_block = html[html.index("@media (prefers-reduced-transparency: reduce)") :]
    for selector in (
        "#fact-universe-screen",
        ".screen-scope-tag",
        ".screen-vwap-tag",
        ".screen-top-wrap",
        ".dw-vwap-pill",
        ".bot-table-wrap",
        "pre.bot-code",
        ".bot-md :not(pre) > code",
    ):
        assert selector in rt_block, f"prefers-reduced-transparency 缺少回退: {selector}"

    rm_start = html.index("@media (prefers-reduced-motion: reduce) {\n      *, *::before")
    rm_end = html.index("@media (prefers-reduced-transparency: reduce)", rm_start)
    rm_block = html[rm_start:rm_end]
    assert ".bot-table-wrap" in rm_block and "pre.bot-code" in rm_block

    # 禁用黑话检查（聚焦本轮新增函数与区块）
    new_sections = (
        html[html.index("function paintVwapCoverage(") : html.index("function paintDatawarehouse(")]
        + html[html.index("function universeScreenFactCard(") : html.index("function dustFactCard(")]
        + html[html.index("const BOT_MODEL_TAG_RE = ") : html.index("function setThinking(")]
    )
    for forbidden in ("过门", "真宇宙", "风控"):
        assert forbidden not in new_sections, f"本轮新增代码中严禁出现黑话: {forbidden}"


def test_abc_runtime_rendering_and_backend_integration(tmp_path: Path) -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    inline_js = "\n".join(_extract_inline_scripts(html))

    # 1) 真实后端 screen_universe_alpha 离线试算，验证字段 100% 匹配
    rt = _runtime(tmp_path)
    bars_map = {
        "NVDA": _make_bars("NVDA", 260, with_vwap=True, drift=0.0022),
        "AAPL": _make_bars("AAPL", 260, with_vwap=True, drift=0.0014),
        "AMD": _make_bars("AMD", 260, with_vwap=True, drift=-0.0005),
    }
    real_screen = screen_universe_alpha(
        rt,
        sleeve_id="us_equity",
        expr="ts_zscore(close / vwap - 1, 20)",
        hypothesis="测试原生 VWAP 乖离初筛",
        sample_size=3,
        mode="stratified",
        bars_by_symbol=bars_map,
    )
    assert real_screen["ok"] is True
    assert real_screen["placed_fills"] is False
    assert real_screen["live_enabled"] is False

    # 2) 真实后端 warehouse_page 三态 VWAP 覆盖率（全原生 / 部分原生 / 0% 近似回退）
    dw_dir = tmp_path / "dw_test"
    _write_tape_file(dw_dir, "binance_spot", "BTCUSDT", "1h", native_bars=20, fallback_bars=0)
    _write_tape_file(dw_dir, "ibkr_equity", "SPY", "1d", native_bars=7, fallback_bars=13)
    _write_tape_file(dw_dir, "ibkr_futures", "MES", "1d", native_bars=0, fallback_bars=20)
    real_dw = warehouse_page(data_dir=dw_dir, live_pull=False)
    assert real_dw["ok"] is True

    payload = {
        "md_rich": "\n".join(
            [
                "# 一级概览",
                "### 初筛对照",
                "",
                "核心结论：**夏普提升**，指标 `RSI(14)` 与 [研究文档](https://example.com/report?a=1&b=2)。",
                "",
                "| 标的 | 方向 | 夏普 | 净回报 |",
                "|:---|:---:|---:|---:|",
                "| NVDA | 做多 | +1.85 | +42.1% |",
                "| AMD | 观察 | -0.32 | (5.4%) |",
                "",
                "- 关注样本：3 只",
                "- 全池样本：12 只",
                "",
                "1. 先离线验证",
                "2. 不下单不开主网",
                "",
                "> 仅离线沙箱研究参考",
                "",
                "---",
                "",
                "```dsl",
                "ts_zscore(close / vwap - 1, 20)",
                "```",
            ]
        ),
        "md_xss": "\n".join(
            [
                "尝试注入 <script>alert(1)</script> 与 <img src=x onerror=alert(1)>",
                "恶意链接：[点我](javascript:alert(1)) · [数据](data:text/html,<script>1</script>) · [旧协议](vbscript:msgbox(1))",
                "安全链接：[合法地址](https://pulsar.local/docs?k=1&v=2)",
            ]
        ),
        "md_xss_placeholder": "\n".join(
            [
                "向量1：[x](https://a.com/`alert(1)`)",
                "向量2：[b](https://b.com) [a](https://a.com/\u0000T0\u0000) [c](https://c.com/\u0000L0\u0000) [d](https://d.com/\u0000C0\u0000)",
            ]
        ),
        "md_code_link_label": "正常代码链接：[`RSI(14)`](https://a.com/rsi)",
        "md_code": "行内 `**not bold** <script>x</script>`\n\n```python\n**not bold** [x](https://a.com) <img src=x>\n```",
        "screen_pass": {
            "ok": True,
            "sleeve_id": "us_equity",
            "mode": "stratified",
            "tested_n": 15,
            "universe_total_n": 525,
            "canonical_expr": "ts_zscore(close / vwap - 1, 20)",
            "vwap_source": "native",
            "vwap_native_ratio": 1.0,
            "summary": {
                "positive_sharpe_ratio": 0.6667,
                "median_sharpe": 0.84,
                "beat_incumbent_ratio": 0.4667,
            },
            "top_symbols": [
                {
                    "symbol": "NVDA",
                    "sharpe": 1.85,
                    "net_return": 0.421,
                    "max_drawdown": -0.112,
                    "in_watchlist": True,
                },
                {
                    "symbol": "AVGO",
                    "sharpe": 1.24,
                    "net_return": 0.256,
                    "max_drawdown": -0.095,
                    "in_watchlist": False,
                },
            ],
        },
        "screen_weak_all": {
            "ok": True,
            "sleeve_id": "us_equity",
            "mode": "all",
            "tested_n": 525,
            "universe_total_n": 525,
            "vwap_source": "mixed",
            "vwap_native_ratio": 0.35,
            "summary": {
                "positive_sharpe_ratio": 0.32,
                "median_sharpe": -0.15,
                "beat_incumbent_ratio": 0.12,
            },
            "top_symbols": [
                {
                    "symbol": "MSFT",
                    "sharpe": 0.45,
                    "net_return": 0.082,
                    "max_drawdown": -0.141,
                    "in_watchlist": False,
                },
            ],
        },
        "screen_empty_top": {
            "ok": True,
            "sleeve_id": "crypto_spot",
            "mode": "all",
            "tested_n": 12,
            "universe_total_n": 12,
            "vwap_source": "typical_price_fallback",
            "vwap_native_ratio": 0.0,
            "summary": {
                "positive_sharpe_ratio": 0.25,
                "median_sharpe": -0.2,
                "beat_incumbent_ratio": 0.08,
            },
            "top_symbols": [],
        },
        "screen_failed": {
            "ok": False,
            "sleeve_id": "us_equity",
            "mode": "stratified",
            "tested_n": 0,
            "reason": "no_eligible_symbols",
            "detail": "本轮没有达到最小 K 线门槛的可用标的。",
        },
        "real_screen_result": real_screen,
        "real_warehouse_page": real_dw,
    }

    res = _run_node_abc_harness(inline_js, payload)

    # 1) TOOL_ZH 新增 3 项核验
    assert res["tool_zh"]["screen_universe_alpha"] == "全池单标的初筛"
    assert res["tool_zh"]["warehouse_audit"] == "数仓自检"
    assert res["tool_zh"]["maintain_warehouse"] == "维护数据后台"

    # 2) 模块 A：块级 + 行内 Markdown 渲染与对齐
    rich_html = res["md"]["rich"]
    assert "<h1>一级概览</h1>" in rich_html
    assert "<h3>初筛对照</h3>" in rich_html
    assert "<strong>夏普提升</strong>" in rich_html
    assert "<code>RSI(14)</code>" in rich_html
    assert '<a href="https://example.com/report?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">研究文档</a>' in rich_html
    assert '<div class="bot-table-wrap"><table class="bot-table">' in rich_html
    assert '<th class="is-left">标的</th>' in rich_html
    assert '<th class="is-center">方向</th>' in rich_html
    assert '<th class="is-right">夏普</th>' in rich_html
    assert '<td class="is-right is-num">+1.85</td>' in rich_html
    assert '<td class="is-right is-num">+42.1%</td>' in rich_html
    assert '<td class="is-right is-num">(5.4%)</td>' in rich_html
    assert "<ul><li>关注样本：3 只</li><li>全池样本：12 只</li></ul>" in rich_html
    assert "<ol><li>先离线验证</li><li>不下单不开主网</li></ol>" in rich_html
    assert "<blockquote>仅离线沙箱研究参考</blockquote>" in rich_html
    assert "<hr>" in rich_html
    assert '<pre class="bot-code" data-lang="dsl"><code>ts_zscore(close / vwap - 1, 20)</code></pre>' in rich_html

    # 3) 模块 A：XSS 防护红线
    xss_html = res["md"]["xss"]
    assert "<script" not in xss_html
    assert "<img" not in xss_html
    assert "javascript:" not in xss_html
    assert "data:text/html" not in xss_html
    assert "vbscript:" not in xss_html
    assert xss_html.count("<a ") == 1
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss_html
    assert "&lt;img src=x onerror=alert(1)&gt;" in xss_html
    assert "点我 · 数据 · 旧协议" in xss_html
    assert '<a href="https://pulsar.local/docs?k=1&amp;v=2" target="_blank" rel="noopener noreferrer">合法地址</a>' in xss_html

    # 3b) 模块 A：占位符注入与 HTML 属性逃逸回归防护
    ph_html = res["md"]["xss_placeholder"]
    assert "\u0000" not in ph_html
    assert "<code>" not in ph_html
    assert 'href="https://a.com/<code' not in ph_html
    assert 'href="https://a.com/<a' not in ph_html
    assert 'href="https://c.com/<a' not in ph_html
    assert 'href="https://d.com/<code' not in ph_html
    for href in re.findall(r'href="([^"]*)"', ph_html):
        assert "<" not in href and ">" not in href and '"' not in href
        assert href.startswith("https://")
    assert '<a href="https://b.com" target="_blank" rel="noopener noreferrer">b</a>' in ph_html

    # 链接文字内允许正常展示行内代码
    assert (
        '<a href="https://a.com/rsi" target="_blank" rel="noopener noreferrer"><code>RSI(14)</code></a>'
        in res["md"]["code_link_label"]
    )

    # 4) 模块 A：代码块与行内代码不做二次解析
    code_html = res["md"]["code_no_reparse"]
    assert "<code>**not bold** &lt;script&gt;x&lt;/script&gt;</code>" in code_html
    assert '<pre class="bot-code" data-lang="python"><code>**not bold** [x](https://a.com) &lt;img src=x&gt;</code></pre>' in code_html

    # 5) 模块 A：首行模型标识抽离 + 用户气泡保持纯文本 <pre>
    assert res["md"]["split_gemini"] == {"modelTag": "Gemini · gemini-2.5-pro", "body": "你好世界"}
    assert res["md"]["split_compatible"] == {"modelTag": "兼容接口 · qwen3", "body": "第二行"}
    assert res["md"]["split_plain"] == {"modelTag": "", "body": "普通第一行\n普通第二行"}

    assert res["bubbles"]["user_pre"] == "**用户原样** <script>alert(1)</script>"
    assert "<pre></pre>" in res["bubbles"]["user_html"]
    assert "bot-md" not in res["bubbles"]["user_html"]

    bot_live = res["bubbles"]["bot_live_html"]
    assert '<div class="tool">全池单标的初筛</div>' in bot_live
    assert '<div class="bot-model-tag">Gemini · gemini-2.5-pro</div>' in bot_live
    assert '<div class="bot-md"><h3>结论</h3><p>见下表。</p></div>' in bot_live
    assert 'id="fact-universe-screen"' in bot_live
    assert bot_live.count("Gemini · gemini-2.5-pro") == 1

    bot_replay = res["bubbles"]["bot_replay_html"]
    assert '<div class="bot-model-tag">OpenRouter · anthropic/claude-sonnet</div>' in bot_replay
    assert "<strong>正文</strong>" in bot_replay

    bot_rules = res["bubbles"]["bot_rules_html"]
    assert "bot-model-tag" not in bot_rules
    assert '<div class="bot-md"><p>仅普通正文，无模型首行</p></div>' in bot_rules

    # 6) 模块 B：#fact-universe-screen 全部状态与真实后端数据校验
    card_pass = res["cards"]["pass"]
    assert 'id="fact-universe-screen"' in card_pass
    assert 'data-kind="universe-screen"' in card_pass
    assert "全池单标的初筛" in card_pass
    assert '<span class="screen-scope-tag">美股 · 分层抽样 15 只</span>' in card_pass
    assert '<span class="screen-vwap-tag is-native">原生 VWAP</span>' in card_pass
    assert '<span class="fact-verdict-pill is-pass">胜过现任 46.7%</span>' in card_pass
    assert "screen-formula-line" in card_pass
    assert "测试标的数" in card_pass and "15 只" in card_pass
    assert "正夏普占比" in card_pass and "66.7%" in card_pass
    assert "夏普中位数" in card_pass and "+0.84" in card_pass
    assert "胜过现任占比" in card_pass and "46.7%" in card_pass
    assert "table class=\"screen-top-table\"" in card_pass
    assert '<span class="screen-origin-tag is-watch">关注</span>' in card_pass
    assert '<span class="screen-origin-tag is-pool">全池</span>' in card_pass
    assert "仅离线沙箱验证，不下单、不开主网。" in card_pass

    card_weak = res["cards"]["weak_all"]
    assert '<span class="screen-scope-tag">美股 · 全池 525 只</span>' in card_weak
    assert '<span class="screen-vwap-tag is-mixed">部分原生 VWAP</span>' in card_weak
    assert '<span class="fact-verdict-pill">整体偏弱</span>' in card_weak

    card_empty_top = res["cards"]["empty_top"]
    assert '<span class="screen-vwap-tag is-approx">典型价近似</span>' in card_empty_top
    assert "本轮没有满足有效样本门槛的代表标的。" in card_empty_top

    card_failed = res["cards"]["failed"]
    assert '<span class="fact-verdict-pill is-danger">初筛未成</span>' in card_failed
    assert "screen-kpi-grid" not in card_failed
    assert "仅离线沙箱验证，不下单、不开主网。" in card_failed

    card_real = res["cards"]["real_backend"]
    assert 'id="fact-universe-screen"' in card_real
    assert '<span class="screen-vwap-tag is-native">原生 VWAP</span>' in card_real
    assert "3 只" in card_real
    assert "仅离线沙箱验证，不下单、不开主网。" in card_real

    # 7) 模块 C：斯普特尼克 .dw-vwap-pill 四态 + 真实 warehouse_page 联调
    assert res["vwap"]["full"]["state"] == "full"
    assert res["vwap"]["full"]["text"] == "原生 VWAP 100%"
    assert "500/500" in (res["vwap"]["full"]["title"] or "")

    assert res["vwap"]["partial_35"]["state"] == "partial"
    assert res["vwap"]["partial_35"]["text"] == "原生 VWAP 35% · 其余近似"

    assert res["vwap"]["partial_tiny"]["state"] == "partial"
    assert res["vwap"]["partial_tiny"]["text"] == "原生 VWAP <1% · 其余近似"

    assert res["vwap"]["none"]["state"] == "none"
    assert res["vwap"]["none"]["text"] == "VWAP 近似回退"

    assert res["vwap"]["unknown_empty"]["state"] == "unknown"
    assert res["vwap"]["unknown_empty"]["text"] == "原生 VWAP —"

    assert res["vwap"]["unknown_missing"]["state"] == "unknown"
    assert res["vwap"]["unknown_missing"]["text"] == "原生 VWAP —"

    # 真实 warehouse_page 输出联调：crypto=100%、us_equity=35%、us_future=0%
    assert res["vwap"]["real_dw"]["crypto_spot"]["state"] == "full"
    assert res["vwap"]["real_dw"]["crypto_spot"]["text"] == "原生 VWAP 100%"
    assert res["vwap"]["real_dw"]["us_equity"]["state"] == "partial"
    assert res["vwap"]["real_dw"]["us_equity"]["text"] == "原生 VWAP 35% · 其余近似"
    assert res["vwap"]["real_dw"]["us_future"]["state"] == "none"
    assert res["vwap"]["real_dw"]["us_future"]["text"] == "VWAP 近似回退"
