"""冻住之后的买卖：按标的分组，点击展开，组头带冻住后净盈亏。"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from test_book_row_unreal import PAGE, _extract, _node

# 切出页面函数来跑。不拿正则锁整段 HTML。
_FUNCS = (
    "esc",
    "fxInfo",
    "fmtMoney",
    "fillSideZh",
    "fillSideKey",
    "fillTsText",
    "compareFillNewest",
    "sideMark",
    "fillSideCounts",
    "fillGroupCountLabel",
    "fillGroups",
    "fillSymbolPnlMap",
    "fillGroupPnlText",
    "fillGroupPnlClass",
    "fillGroupAriaLabel",
    "freezeExpandId",
    "fillGroupExpandKey",
    "collapseFillGroupsIn",
    "clearExpandedFillGroupsForFreeze",
    "fillGroupHtml",
)

_CHECK = r"""
const expandedFillGroups = new Set();
function fillRowHtml() { return "<div class='fill-row'></div>"; }

const fills = [
  { symbol: "AAPL", side: "buy", price: 100, ts: "2026-11-20 00:00:10" },
  { symbol: "MSFT", side: "sell", price: 50, ts: "2026-11-21 00:00:20" },
  { symbol: "AAPL", side: "sell", price: 80, ts: "2026-11-25 00:00:30" },
  { symbol: "MSFT", side: "buy", price: 30, ts: "2026-11-28 11:00:15" },
  { symbol: "MSFT", side: "buy", price: 70, ts: "2026-11-28T12:00:40" },
];

const groups = fillGroups(fills);
if (groups.length !== 2) {
  throw new Error("应是两个标的，实际 " + groups.length);
}
if (groups[0].symbol !== "MSFT" || groups[1].symbol !== "AAPL") {
  throw new Error(
    "组应按该组最近一笔由近到远，实际 " + groups.map((group) => group.symbol).join("、")
  );
}

function stamps(group) {
  return group.rows.map((row) => fillTsText(row && row.ts));
}

const msft = stamps(groups[0]);
const aapl = stamps(groups[1]);
const msftWant = [
  "2026-11-28 12:00:40",
  "2026-11-28 11:00:15",
  "2026-11-21 00:00:20",
];
const aaplWant = ["2026-11-25 00:00:30", "2026-11-20 00:00:10"];
if (msft.join("|") !== msftWant.join("|")) {
  throw new Error("MSFT 组内应由近到远，实际 " + msft.join("、"));
}
if (aapl.join("|") !== aaplWant.join("|")) {
  throw new Error("AAPL 组内应由近到远，实际 " + aapl.join("、"));
}

function mustLabel(group, expected) {
  const label = fillGroupCountLabel(group.rows);
  if (label !== expected) {
    throw new Error(group.symbol + " 组头是「" + label + "」，要「" + expected + "」");
  }
  const sum = group.rows.reduce((acc, row) => acc + Number(row.price), 0);
  if (String(sum) && label.indexOf(String(sum)) >= 0) {
    throw new Error(group.symbol + " 组头把成交价加总写进去了：" + label);
  }
}

mustLabel(groups[0], "买 2 笔 · 卖 1 笔");
mustLabel(groups[1], "买 1 笔 · 卖 1 笔");

const buy = sideMark("buy");
const sell = sideMark("sell");
if (buy.indexOf("B") < 0) throw new Error("买应含 B");
if (sell.indexOf("S") < 0) throw new Error("卖应含 S");
const marks = buy + sell;
if (marks.indexOf("<svg") >= 0 || marks.indexOf("</svg>") >= 0) {
  throw new Error("买卖标记不要用上下箭头的 svg");
}
if (/[↑↓▲▼]/.test(marks)) {
  throw new Error("买卖标记不要用上下箭头");
}

const withSeconds = fillTsText("2026-11-28T12:00:40");
if (withSeconds !== "2026-11-28 12:00:40") {
  throw new Error("带秒的时间应保留到秒，实际「" + withSeconds + "」");
}
const spaced = fillTsText("2026-11-25 00:00:30");
if (spaced !== "2026-11-25 00:00:30") {
  throw new Error("带秒的时间应保留到秒，实际「" + spaced + "」");
}

const pnlMap = fillSymbolPnlMap({
  fills_by_symbol: [{ symbol: "MSFT", net_pnl: 12.5 }, { symbol: "AAPL", net_pnl: -3 }],
});
const msftGroup = Object.assign({}, groups[0], { net_pnl: pnlMap.get("MSFT").net_pnl });
const aaplGroup = Object.assign({}, groups[1], { net_pnl: pnlMap.get("AAPL").net_pnl });
const missingGroup = Object.assign({}, groups[0], { symbol: "ZZZ", net_pnl: null });

const freezeId = "ast-msft-freeze";
const msftKey = fillGroupExpandKey(freezeId, msftGroup.symbol);
if (msftKey !== freezeId + "|MSFT") {
  throw new Error("展开键应是 freeze_id|symbol，实际「" + msftKey + "」");
}
if (freezeExpandId({ asteroid_id: freezeId }) !== freezeId) {
  throw new Error("freezeExpandId 应以 asteroid_id 为准");
}

const msftHtml = fillGroupHtml(msftGroup, "us_equity", {}, freezeId);
if (msftHtml.indexOf('class="book-group-head book-group-toggle"') < 0) {
  throw new Error("组头应是 button.book-group-head.book-group-toggle");
}
if (msftHtml.indexOf('data-fill-group-key="' + msftKey + '"') < 0) {
  throw new Error("组头应带 data-fill-group-key=" + msftKey);
}
const msftBodyId = "book-group-body-" + freezeId + "-MSFT";
if (msftHtml.indexOf('id="' + msftBodyId + '"') < 0) {
  throw new Error("流水 id 应拼上 freezeId，要「" + msftBodyId + "」");
}
if (msftHtml.indexOf('aria-controls="' + msftBodyId + '"') < 0) {
  throw new Error("组头 aria-controls 应对齐流水 id");
}
const otherFreezeHtml = fillGroupHtml(msftGroup, "us_equity", {}, "other-freeze");
if (otherFreezeHtml.indexOf('id="book-group-body-other-freeze-MSFT"') < 0) {
  throw new Error("同标的不同冻住应有不同流水 id");
}
if (otherFreezeHtml.indexOf('id="' + msftBodyId + '"') >= 0) {
  throw new Error("不同冻住不应撞同一个流水 id");
}
if (msftHtml.indexOf('aria-expanded="false"') < 0) {
  throw new Error("组头默认应收起");
}
if (!/class="book-group-body"[^>]*\bhidden\b/.test(msftHtml)) {
  throw new Error("流水默认应带 hidden");
}
if (msftHtml.indexOf('class="book-group-chevron"') < 0 || msftHtml.indexOf("aria-hidden=\"true\"") < 0) {
  throw new Error("组头应有可见 aria-hidden chevron");
}
if (msftHtml.indexOf("book-group-pnl") < 0) {
  throw new Error("组头应有 .book-group-pnl");
}
const pnlWant = fmtMoney(12.5, {}, true);
if (msftHtml.indexOf(pnlWant) < 0) {
  throw new Error("组头应展示 fills_by_symbol.net_pnl，要「" + pnlWant + "」");
}
if (msftHtml.indexOf(String(50 + 30 + 70)) >= 0) {
  throw new Error("组头盈亏不能用成交价加总冒充");
}
const aria = fillGroupAriaLabel(msftGroup, {});
if (aria.indexOf("MSFT") < 0 || aria.indexOf("买 2 笔") < 0 || aria.indexOf("卖 1 笔") < 0) {
  throw new Error("读屏应含标的与笔数：" + aria);
}
if (aria.indexOf("冻住后净盈亏") < 0 || aria.indexOf(pnlWant) < 0) {
  throw new Error("读屏应含冻住后净盈亏：" + aria);
}

expandedFillGroups.add(msftKey);
const redrawOpen = fillGroupHtml(msftGroup, "us_equity", {}, freezeId);
if (redrawOpen.indexOf('aria-expanded="true"') < 0) {
  throw new Error("点开后重绘仍应 aria-expanded=true");
}
if (/class="book-group-body"[^>]*\bhidden\b/.test(redrawOpen)) {
  throw new Error("点开后重绘流水不应再带 hidden");
}
const redrawAgain = fillGroupHtml(msftGroup, "us_equity", {}, freezeId);
if (redrawAgain.indexOf('aria-expanded="true"') < 0) {
  throw new Error("再次重绘仍应保持展开");
}
expandedFillGroups.delete(msftKey);
const redrawClosed = fillGroupHtml(msftGroup, "us_equity", {}, freezeId);
if (redrawClosed.indexOf('aria-expanded="false"') < 0) {
  throw new Error("从 Set 删掉后重绘应收起");
}

// 收起冻住小面板：清记忆同时把明细里仍开着的组头收起；再打开仍应是收起。
expandedFillGroups.add(msftKey);
expandedFillGroups.add("other-freeze|MSFT");
const openToggle = {
  attrs: { "aria-expanded": "true", "data-fill-group-key": msftKey },
  setAttribute(name, value) { this.attrs[name] = String(value); },
  getAttribute(name) { return this.attrs[name]; },
  closest(sel) { return sel === ".book-group" ? openGroup : null; },
};
const openBody = { hidden: false };
const openGroup = {
  querySelector(sel) { return sel === ".book-group-body" ? openBody : null; },
};
const freezeDetail = {
  querySelectorAll(sel) {
    return sel === ".book-group-toggle" ? [openToggle] : [];
  },
};
const freezeBtn = {
  getAttribute(name) { return name === "data-freeze-key" ? freezeId : null; },
  parentElement: {
    querySelector(sel) { return sel === ".freeze-detail" ? freezeDetail : null; },
  },
};
global.document = {
  querySelectorAll(sel) {
    return sel === "[data-freeze-key]" ? [freezeBtn] : [];
  },
};
clearExpandedFillGroupsForFreeze(freezeId);
if (expandedFillGroups.has(msftKey)) {
  throw new Error("收起冻住后应清掉该冻住下的展开记忆");
}
if (!expandedFillGroups.has("other-freeze|MSFT")) {
  throw new Error("收起冻住不应清掉别的冻住记忆");
}
if (openToggle.attrs["aria-expanded"] !== "false") {
  throw new Error("收起冻住后组头应变收起（再打开仍收起）");
}
if (!openBody.hidden) {
  throw new Error("收起冻住后流水应变收起（再打开仍收起）");
}

// 收起沙箱：清全部记忆，并把明细里的组头收起。
expandedFillGroups.add(msftKey);
const paperToggle = {
  attrs: { "aria-expanded": "true" },
  setAttribute(name, value) { this.attrs[name] = String(value); },
  closest(sel) { return sel === ".book-group" ? paperGroup : null; },
};
const paperBody = { hidden: false };
const paperGroup = {
  querySelector(sel) { return sel === ".book-group-body" ? paperBody : null; },
};
const paperDetail = {
  querySelectorAll(sel) {
    return sel === ".book-group-toggle" ? [paperToggle] : [];
  },
};
expandedFillGroups.clear();
collapseFillGroupsIn(paperDetail);
if (expandedFillGroups.size !== 0) {
  throw new Error("收起沙箱后展开记忆应清空");
}
if (paperToggle.attrs["aria-expanded"] !== "false" || !paperBody.hidden) {
  throw new Error("收起沙箱后组头与流水应收起，再打开仍收起");
}

const missingHtml = fillGroupHtml(missingGroup, "us_equity", {}, freezeId);
if (missingHtml.indexOf("book-group-pnl") < 0 || missingHtml.indexOf("—") < 0) {
  throw new Error("缺 net_pnl 时应写「—」");
}
const missingAria = fillGroupAriaLabel(missingGroup, {});
if (missingAria.indexOf("—") < 0) {
  throw new Error("缺字段读屏也应写「—」：" + missingAria);
}

const aaplHtml = fillGroupHtml(aaplGroup, "us_equity", {}, freezeId);
const aaplPnl = fmtMoney(-3, {}, true);
if (aaplHtml.indexOf(aaplPnl) < 0) {
  throw new Error("AAPL 组头应展示负盈亏 " + aaplPnl);
}
"""


def test_fill_groups_newest_first_and_header_counts_sides(tmp_path: Path):
    page = PAGE.read_text(encoding="utf-8")
    parts = ['let currentCurrency = "USD";']
    parts.extend(_extract(page, name) for name in _FUNCS)
    script = tmp_path / "fill_groups_check.js"
    script.write_text("\n".join(parts) + "\n" + _CHECK, encoding="utf-8")
    run = subprocess.run(
        [_node(), str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    detail = (run.stderr or run.stdout or "买卖分组检查失败").strip()
    assert run.returncode == 0, detail


def test_fill_groups_click_only_no_hover_collapse_hooks():
    page = PAGE.read_text(encoding="utf-8")
    assert "book-group-toggle" in page
    assert "book-group-chevron" in page
    assert "book-group-pnl" in page
    assert "fills_by_symbol" in page
    assert "expandedFillGroups" in page
    assert "data-fill-group-key" in page
    assert "fillGroupExpandKey" in page
    assert "clearExpandedFillGroupsForFreeze" in page
    assert "collapseFillGroupsIn" in page
    assert re.search(
        r"""closest\(\s*["']\.book-group-toggle["']\s*\)""",
        page,
    ), "组头切换应走 click 委托"
    assert "expandedFillGroups.add" in page or "expandedFillGroups.has" in page
    assert "expandedFillGroups.clear()" in page
    assert "clearExpandedFillGroupsForFreeze" in page
    # 关掉审视层 / 换行星 / 收起冻结面板时清记忆
    close_fn = re.search(
        r"function\s+closeAsteroidSheet\s*\([^)]*\)\s*\{([\s\S]*?)\n    \}",
        page,
    )
    assert close_fn and "expandedFillGroups.clear()" in close_fn.group(1), (
        "关掉审视层时应清空成交组展开记忆"
    )
    assert re.search(
        r"asteroidSheetId\s*!==\s*ast\.id[\s\S]{0,180}expandedFillGroups\.clear\(\)",
        page,
    ), "换行星时应清空成交组展开记忆"
    assert re.search(
        r"expandedFreezes\.has\(key\)[\s\S]{0,120}expandedFreezes\.delete\(key\)[\s\S]{0,120}clearExpandedFillGroupsForFreeze\(key\)",
        page,
    ), "收起冻结面板时应清掉该冻住下的展开记忆"
    assert "clearExpandedFillGroupsForFreeze(key)" in page, (
        "收起冻住小面板时应清掉该冻住下的成交组展开记忆"
    )
    clear_fn = re.search(
        r"function\s+clearExpandedFillGroupsForFreeze\s*\([^)]*\)\s*\{([\s\S]*?)\n    \}",
        page,
    )
    assert (
        clear_fn
        and "expandedFillGroups.delete" in clear_fn.group(1)
        and "collapseFillGroupsIn" in clear_fn.group(1)
    ), "清冻住展开记忆时应清除 expandedFillGroups 并同步收起对应明细里的组头"
    assert re.search(
        r"book-group-body-\"\s*\+\s*safeFreeze\s*\+\s*\"-\"\s*\+\s*safeSym",
        page,
    ) or (
        "book-group-body-" in page
        and "safeFreeze" in page
        and "safeSym" in page
    ), "流水 id 应拼上 freezeId，避免同页撞 id"
    for hook in ("mouseenter", "mouseleave", "mouseover", "mouseout"):
        for match in re.finditer(rf"{hook}", page):
            window = page[max(0, match.start() - 80) : match.end() + 80]
            assert "book-group" not in window, f"发现 {hook} 靠近 book-group：{window}"
    assert not re.search(
        r"\.book-group[^{};]*:hover[^{]*\{[^}]*book-group-body",
        page,
        flags=re.S,
    )
    assert ".book-group-body[hidden]" in page
