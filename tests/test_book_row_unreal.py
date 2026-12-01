"""账本行这一手浮盈：空是横线，数字 0 仍是 0，主数字不含以前卖掉的。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

PAGE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "pulsar"
    / "api"
    / "static"
    / "index.html"
)

# 切出页面函数来跑。不拿正则锁整段 HTML。
_FUNCS = (
    "esc",
    "fxInfo",
    "fmtMoney",
    "fillSideZh",
    "fillSideKey",
    "qtyUnit",
    "bookLiveQty",
    "bookQty",
    "isEquityCrumb",
    "fmtShares",
    "sideMark",
    "bookUnrealMain",
    "bookRowHtml",
)

_CHECK = r"""
function spanText(html, className) {
  const needle = 'class="' + className;
  const at = html.indexOf(needle);
  if (at < 0) return "";
  const gt = html.indexOf(">", at);
  const end = html.indexOf("</span>", gt);
  if (gt < 0 || end < 0) throw new Error("找不到 " + className);
  return html.slice(gt + 1, end);
}

function row(book, showPrior) {
  return bookRowHtml(book, "us_equity", {}, null, showPrior);
}

function mustMain(label, book, showPrior, expected) {
  const html = row(book, showPrior);
  const main = spanText(html, "pnl-main");
  if (main !== expected) {
    throw new Error(
      label + "：主数字是「" + main + "」，要「" + expected + "」"
    );
  }
  return html;
}

function mustPrior(html, amount) {
  const prior = spanText(html, "pnl-prior");
  const money = fmtMoney(amount, {}, true);
  if (prior.indexOf("以前卖掉的") < 0 || prior.indexOf(money) < 0) {
    throw new Error("以前卖掉的应另写，实际：「" + prior + "」");
  }
  const main = spanText(html, "pnl-main");
  if (main.indexOf(money) >= 0 || main.indexOf("以前卖掉的") >= 0) {
    throw new Error("主数字含了以前卖掉的：「" + main + "」");
  }
}

const spot = {
  symbol: "SPY",
  quantity: 10,
  shares: 10,
  avg_price: 100,
  mark: null,
};

for (const raw of [null, undefined, ""]) {
  const html = mustMain(
    "空",
    Object.assign({}, spot, { unrealized_pnl: raw, realized_pnl: 40 }),
    true,
    "—"
  );
  mustPrior(html, 40);
  if (spanText(html, "pnl-main") === fmtMoney(0, {}, true)) {
    throw new Error("空被画成了 0");
  }
}

{
  const html = mustMain(
    "缺字段",
    Object.assign({}, spot, { realized_pnl: 40 }),
    true,
    "—"
  );
  mustPrior(html, 40);
}

{
  const html = mustMain(
    "数字0",
    Object.assign({}, spot, { mark: 100, unrealized_pnl: 0, realized_pnl: 40 }),
    true,
    fmtMoney(0, {}, true)
  );
  if (spanText(html, "pnl-main") === "—") {
    throw new Error("数字 0 不能画成横线");
  }
  mustPrior(html, 40);
}

{
  const html = mustMain(
    "这一手",
    Object.assign({}, spot, { mark: 110, unrealized_pnl: 100, realized_pnl: 40 }),
    true,
    fmtMoney(100, {}, true)
  );
  if (spanText(html, "pnl-main") === fmtMoney(140, {}, true)) {
    throw new Error("主数字把以前卖掉的加进去了");
  }
  mustPrior(html, 40);
}

{
  const html = mustMain(
    "带着的仓空",
    Object.assign({}, spot, { unrealized_pnl: null, realized_pnl: 40 }),
    undefined,
    "—"
  );
  if (html.indexOf("以前卖掉的") >= 0) {
    throw new Error("带着的仓不写以前卖掉的");
  }
  if (spanText(html, "pnl-main") === fmtMoney(40, {}, true)) {
    throw new Error("带着的仓把以前卖掉的写成了主数字");
  }
}

mustMain(
  "带着的仓数字0",
  Object.assign({}, spot, { mark: 100, unrealized_pnl: 0, realized_pnl: 40 }),
  undefined,
  fmtMoney(0, {}, true)
);

if (bookUnrealMain(null) !== null) throw new Error("null 应是空");
if (bookUnrealMain(undefined) !== null) throw new Error("没给应是空");
if (bookUnrealMain("") !== null) throw new Error("空字符串应是空");
if (bookUnrealMain(0) !== 0) throw new Error("数字 0 应仍是 0");
if (bookUnrealMain(4) !== 4) throw new Error("正数应原样留下");
if (bookUnrealMain("0") !== 0) throw new Error("字符串 0 应是数字 0");
"""


def _extract(source: str, name: str) -> str:
    marker = f"function {name}("
    found = source.count(marker)
    if found != 1:
        raise AssertionError(f"页面里 function {name} 出现了 {found} 次")
    start = source.find(marker)
    brace = source.find("{", start)
    if brace < 0:
        raise AssertionError(f"{name} 没有函数体")
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                body = source[start : i + 1]
                if body.count("{") != body.count("}"):
                    raise AssertionError(f"{name} 括号不成对")
                return body
    raise AssertionError(f"{name} 括号没闭合")


def _node() -> str:
    found = shutil.which("node")
    if found:
        return found
    root = Path.home() / ".nvm" / "versions" / "node"
    bins = list(root.glob("v*/bin/node")) if root.is_dir() else []
    if not bins:
        raise AssertionError("本机没有 node，跑不了页面里的浮盈判断")

    def version_key(path: Path) -> tuple[int, ...]:
        name = path.parent.parent.name.lstrip("v")
        nums = []
        for part in name.split("."):
            nums.append(int(part) if part.isdigit() else 0)
        return tuple(nums)

    return str(max(bins, key=version_key))


def test_book_row_unreal_blank_is_dash_and_zero_stays_zero(tmp_path: Path):
    page = PAGE.read_text(encoding="utf-8")
    parts = ['let currentCurrency = "USD";']
    row = ""
    for name in _FUNCS:
        body = _extract(page, name)
        if name == "bookRowHtml":
            row = body
        parts.append(body)
    assert "bookUnrealMain(" in row
    assert "Number(b && b.unrealized_pnl)" not in row
    script = tmp_path / "book_unreal_check.js"
    script.write_text("\n".join(parts) + "\n" + _CHECK, encoding="utf-8")
    run = subprocess.run(
        [_node(), str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    detail = (run.stderr or run.stdout or "页面浮盈检查失败").strip()
    assert run.returncode == 0, detail
