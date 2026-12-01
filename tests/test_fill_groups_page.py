"""冻住之后的买卖：两个标的分组，近的在前，组头只数笔数。"""

from __future__ import annotations

import subprocess
from pathlib import Path

from test_book_row_unreal import PAGE, _extract, _node

# 切出页面函数来跑。不拿正则锁整段 HTML。
_FUNCS = (
    "esc",
    "fillSideZh",
    "fillSideKey",
    "fillTsText",
    "compareFillNewest",
    "sideMark",
    "fillGroupCountLabel",
    "fillGroups",
)

_CHECK = r"""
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
"""


def test_fill_groups_newest_first_and_header_counts_sides(tmp_path: Path):
    page = PAGE.read_text(encoding="utf-8")
    parts = [_extract(page, name) for name in _FUNCS]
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
