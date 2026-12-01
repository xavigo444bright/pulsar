# Spinning（自转）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Spinning surface.

## Density

5/10 — medium. Traditional app canvas. Convex glass modules. Chrome is heavy glass, never a user toggle.

## Board (draft — order not locked)

Flexible 2×2 + full-width 资产线 row. Each module carries 「草案」.

0. 小行星 — equal 140×168 cards; circle-cropped planet photo; sleeve badge top-right; mix cards may add a quiet 组合 chip on the status row. **本轮无棋盘改动：** 不在卡上加「未确认」角标、底栏不加「确认进回测」；确认与组建上限调高只走脉冲对话（`docs/design/interaction.md` §10）。Click expands a highlighted large card (假设 / 策略 / **回测** `#sec-backtest` / 挖掘 / 复盘). Backtest is **creek paper on the sheet**, not a blotter, not Bloomberg, not a fifth module. Keep `#backtest-meta` · four **net** series vs 现任冠军/买入持有/现金 · `#backtest-stats` · `#backtest-style` 保守/激进 · `#backtest-presets` · `#asteroid-backtest` · `#backtest-factors` · `#backtest-universe` (caption「同资产线独立走步，不是组合盈亏。」) · `#backtest-trades`. Honesty add-ons (do not invent brokers / live / a fifth gross curve): execution clocks in `#backtest-meta`；毛/净/费用 in `#backtest-stats`；`#backtest-folds` kicker「全样本切片诊断」；`#backtest-months` caption「净收益·按月」；ghost `#backtest-packet`「下载走步包」 in `.backtest-kicker-end`. Synthetic tape **合成**. Button `#asteroid-backtest` 「回测」 POSTs the **on-paper** style / stops / dates — never POST `/v1/research`, never live, never the paper book. Strategy cluster: 保守/激进 segmented, 止损 % / 止盈 %, same-sleeve RSI `.leg-chip`s, `#asteroid-formulas` labeled 公式 then Python per leg, ghost 「组成新行星」. Sheet actions: 钉到脉冲 · 保存 only (two ghost capsules). Do not add 针对挖掘, 重新对照, or Grok Bot. Mining section still shows records (`miningCopy` unchanged); empty copy points to Pulse wake / 「开始研究」. Replay is this planet's paper book, not a sheet mine button. No live enable. Mix is another planet on the same sleeve, not a blended book. Recursive Self-Improvement is a whole-agent round, not this planet.
1. 因子挖掘与自迭代 — 已发表目录；rows collapsed (name · 资产线 · 状态芯片); expand shows labeled 公式 (math) then Python tabs 聚宽 / Ptrade / QMT. Outer loop **递归自我改进** (whole agent). Quiet `#self-improve-status` for 尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看. Click opens `#self-improve-dialog`. Not a new module. Never label the loop RSI. Do not expand the RSI family from this sheet.
2. 个人资产纵览 — per 资产线; 分账合计 is display-only; amounts follow chrome USD/CNY
3. **行情** `#mod-tape` — Apple Stocks IA replacing 三条资产线·市场. `#tape-markets` strip BTC / SPY / QQQ / MES; `#tape-watchlist` rows (name, sparkline, last, %); `#tape-movers` 热点. Three 资产线 stay separate (D007). Not a blended portfolio, not a Bloomberg terminal.
4. 模拟实盘与复盘自进化 — click-to-expand `.mod-paper` / `#paper-body`. **Two sandboxes, never one blended blotter.** First sandbox: 币安公开 K 线 / 盈透 TWS, pull real K only, no orders. Second sandbox: after beating the current best, freeze the rule; newly fallen real K is the second sample; the agent only buys/sells here with delay (next bar after signal), slippage, and commission. No live. Chat still has no order ticket. If `overview.sandbox` is missing, keep the old summary 「成交 n 笔 · 持仓 n · 三条资产线分账」. Harness rollback ≠ fill rollback. Fill rows may show 延迟 / 滑点 / 佣金 / 中间价 when those fields exist.
5. 小 Pulse 窗 — compact `#agent-surface`; 「展开到脉冲 Pulse」. Keep `#pulse-context` as a smaller creek stroke ring in composer chrome. Hide `#pulse-self-improve` and `#pulse-quote-stream` (`display: none`) — both stay Pulse-only. Do not split capacity into a board module, do not draw it as an RSI track, and do not put the quote-stream switch on the asteroid sheet.

## Backtest honesty（`#sec-backtest`）

QuantJourney-inspired labels on the asteroid sheet. Still one continuous creek-paper report. Glass stays on chrome / sheet actions — **do not glass these blocks**. Parent implements in `index.html`; this page does not change promotion, risk, live flags, or the RSI family.

Order on a filled report (match the sheet DOM): window controls → `#backtest-meta` → benchmarks → legend + **four net curves** → `#backtest-stats` → `#backtest-months` → `#backtest-folds` → factors → universe → trades.

### Kicker end

`.backtest-kicker-end` (gap 8px): `#backtest-tape-badge` · `#backtest-packet` · 草案.

| 钩子 | 可见条件 | 文案 |
| --- | --- | --- |
| `#backtest-tape-badge` | filled and `tape === "synthetic"` | **合成**（不得写「合成盘口」扮活） |
| `#backtest-packet` | filled report exists; else `hidden` | ghost · ≥44px · **下载走步包** · JSON only |

Packet sits **next to** the tape badge. Not a second 回测. Not pepper. Empty sheet: hide the button (do not show a disabled download).

### Execution clocks (`#backtest-meta`)

Keep every existing meta row. Append two honesty rows (always, once filled):

| dt | dd（冻结核，不是用户可改） |
| --- | --- |
| 回测成交 | 信号后下一根收盘 |
| 纸面成交 | 第二沙箱：信号后下一根开盘，含滑点与佣金 |

Existing rows stay: 标的 · 资产线 · 风格 · 止损 / 止盈 · 区间 · 窗口 · K线 · 盘源 · 费率 · 起始净值 · 年化 · **时段留出**（was 样本外）· 范围「未开主网 · 非模拟实盘成交」.

Protocol: `fill_clock.backtest` = `next_bar_close`；`fill_clock.paper` = `next_bar_open_plus_costs`. Missing keys still show the frozen Chinese — these are product clocks, not invented fills.

### Gross vs net (`#backtest-stats`)

Lead with three signed definition cells, then the existing compact stats. Chart **does not** gain a fifth series.

| dt | 字段 | 显示 |
| --- | --- | --- |
| 毛收益 | `gross_return` | +/− 百分数 |
| 净收益 | `net_return`（缺则 `total_return`） | +/− 百分数；与曲线终点一致 |
| 费用拖累 | `fee_drag` | 费用吃掉的收益，带符号；缺则 — |

`equity_curve` / `.curve-self` is **net**. Never plot `gross_equity_curve`. Legend stays 这颗 / RSI(14) / 买入持有 / 现金.

Rename the holdout stats cell **时段留出 vs 现任冠军** (not 样本外; while the seed still holds the belt the label is RSI(14)). Rename **切片胜出** (not 折叠胜出) so stats do not contradict `#backtest-folds`.

### Slice diagnostics (`#backtest-folds`)

This is **not** per-fold refit OOS. Do not title it 走步折叠 / 走步折叠 Sharpe.

- Kicker: **全样本切片诊断**
- Caption (frozen): **同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。**
- Pills or compact table may still show 折 / 窗口 / 这颗 / RSI(14) / 根数.

Protocol: `fold_kind: "slice_diagnostics"`；`fold_warmup_purged: true`；`fold_embargo_bars: 1`. UI copy must not say 走步折叠 even if the Python helper is still named `walk_forward`.

### Period holdout (not 样本外)

Last ~1/5 of the same frozen rule. Every user-visible string that was 样本外 on this sheet becomes **时段留出**.

| 位置 | 文案 |
| --- | --- |
| `#backtest-meta` dt | 时段留出 |
| `#backtest-stats` dt | 时段留出 vs 现任冠军（种子仍是 RSI(14) 时写 RSI(14)） |
| 拒绝原因 `holdout_did_not_beat_baseline` | 时段留出未击败 RSI(14) |
| 拒绝原因 `walk_forward_majority_failed` | 切片诊断多数未过 |

Protocol keys may keep `oos_*` / `holdout_*` in JSON. Optional `holdout_kind: "period_holdout"`. Never label it 样本外 on screen.

### Monthly net (`#backtest-months`)

New block after folds. Compact month cells, creek paper, **not** a Bloomberg calendar and **not** a GitHub contribution graph.

- Caption / kicker: **净收益·按月**
- Markup: `.backtest-month-grid` of `.backtest-month` cells (same grammar as fold pills: min-width 72px, radius 12px, wrap). Not a weekday calendar.
- Cell: `dt` month `2026-03` or `3月` + `dd` signed `net_return`.
- Classes: `.is-up` creek wash · `.is-down` lantern-pepper wash · `.is-zero` muted. Optional `.is-strong` for |r| ≥ ~3%. Text still `+/−` via `--color-pnl-up/down`.
- Color is not the only channel. Missing months: skip；do not invent 0.
- `hidden` until a filled report **and** `monthly_net[]`. Empty: hide the whole block.
- ~900px: let the flex grid wrap. Do not grow into a Bloomberg calendar.

Protocol: `monthly_net[]` = `{ year, month, net_return }` (month 1–12). Net only.

### Walk packet (`#backtest-packet`)

Ghost capsule, `min-height: var(--hit)`, label **下载走步包**. Click downloads JSON of the filled sheet report (run metadata + net metrics + clocks + fold_kind + monthly_net). Filename `pulsar-walk-{asteroid_id}.json`. Do not include paper-book fills, live flags, or a HTML dashboard. Hide until filled.

## Paper sandboxes（`#mod-paper`）

One click-to-expand module. Glass stays on chrome — **do not glass these two blocks**. Not a second order blotter. Parent fills `overview.sandbox` and `orders[]`; this page does not change live flags, kill, or limits.

| 钩子 | 有 `overview.sandbox` | 缺字段 |
| --- | --- | --- |
| `.module-note` | 两个沙箱固定句（第一只拉真K线，第二才买卖实测；聊天无下单席；回滚说明书 ≠ 回滚成交） | 同左，产品含义不退回 |
| `.paper-summary` | 第一只拉K线 · 第二实测 n 笔 · 冻住 n · 第二段样本 n 根 · 未开主网 | 成交 n 笔 · 持仓 n · 三条资产线分账 |
| `.paper-detail` | `.sandbox-block` 第一 / 第二 分开；冻住名单可展开看冻住后买卖和盈亏；持仓；成交复盘；审计 | 持仓 · 成交复盘 · 审计 |
| 复盘空态 | 还没有第二沙箱成交。赢过现在最好的之后才冻住策略，在新落下的真 K 线上买卖实测。聊天里没有下单席。 | 还没有模拟成交。赢过现在最好的之后会自动记入，不从这里下单。 |

Fill / carry / live book share one `.book-stack` + `.book-table` with `--book-cols` (buy/sell · ticker · qty · three money cols). **No sleeve badge on book or fill rows** — the planet already is one 资产线; only `.side-mark` remains. The dot shows **B** (lagoon) or **S** (bell pepper); the accessible name stays 买 / 卖. Do not put arrows back in this mark. Post-freeze fills stay in that same stack, grouped by ticker: header is the full symbol plus 买 n 笔 · 卖 n 笔, never a summed price. Newest fill first inside a group; groups ordered by each group's newest fill. Time is the recorded stamp to the second (`2026-11-25 00:00:00`), including a stored `00:00:00`. Wide panels keep that on one line; narrow panels wrap the clock under the date. Never shorten it to `11-25`. Full ticker, no ellipsis. Qty is its own column; `--book-qty` 4em so 「少于 1 股」 wraps inside the cell and does not stretch siblings. US equity qty prefers `shares`, else rounds `quantity` to an integer + 「股」; `|qty| < 0.5` → 「少于 1 股」. Optional fill meta: 第一/第二沙箱 · 延迟 n 根 · 滑点 n bp · 佣金 · 中间价. Missing keys stay off the line. Row min-height 44px. Horizontal scroll if the panel is narrow — never clip SPY / GOOGL.

页头与审视层复盘共用一块字（`.book-brief`），不另做盈利卡：手头现金、权益、净盈亏，同一块再写已实现、手里浮盈、佣金，以及冻住截止、成交记到、现价用到。表题是「冻住截止前带着的仓 / 现在持仓 / 冻住之后的买卖」，题旁 12px 小字；盈亏格主数字是这一手浮盈，以前卖掉的只在现在持仓里作第二行。

Asteroid sheet `#asteroid-actions` is a **card footer** (flex column: `.asteroid-sheet-body` scrolls, actions stay at the bottom of `.sheet-dialog`). Not sticky over holdings. Two ghost capsules only: 钉到脉冲 · 保存. Same `--hit` 44px, padding 0 12px (`--sheet-action-pad-x`), gap 8px (`--sheet-action-gap`), 1px border. Right-aligned, hairline top, transparent. No `#asteroid-mine`, no 重新对照.

Copy (frozen):

- 第一沙箱：币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。
- 第二沙箱：策略冻住之后，新落下的真 K 线才是第二段样本。代理只在这里按延迟（信号后下一根成交）、滑点、佣金买卖实测。不打开主网。

`sandbox.first` / `sandbox.second` may append a note; they must not replace the frozen sentences. `freezes[]` empty → 还没有冻住的策略. Positions belong to the second sandbox. `orders[].sandbox=first` should not happen; if it does, list it under 第一沙箱 honestly.

## Chrome clearance

Sticky glass header must not cover 「因子挖掘与自迭代」. `--chrome-offset` + spacer. Hit targets ≥ 44px. Do not shrink type.

## Honest empty

No fake brokers, no invented fills, no blended trading P&L. Missing `watchlists` → 默认关注 placeholders (BTCUSDT, SPY/QQQ, MES). Missing `harness_snapshots` / `replay` / `orders` → labeled empty, ask Pulse. Missing `overview.sandbox` → old paper summary, do not invent two-sandbox counts. Missing backtest report → note + 草案; hide `#backtest-packet`, `#backtest-months`, `#backtest-folds`, tape badge.

## ~900px

Single column. Mini Pulse sticky bottom. Page still scrolls to 模拟实盘. `#backtest-meta` / `#backtest-stats` two columns. `.backtest-kicker-end` may wrap; packet stays ≥44px.
