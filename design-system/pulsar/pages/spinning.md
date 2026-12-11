# Spinning（自转）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Spinning surface.
Canonical numbers: `docs/design/visual.md` §「模块 · 卡片 · 顶栏」.
**方案甲不可回退清单**（每次出预览前自检，未点名否定禁止默默删）：`docs/design/visual.md` 顶部 —— 模块/卡轻玻璃透底（可再透一档）、水晕已加回但仍淡于满强度 + **左上极淡日光**、球缘无色线、凹槽滑动、扁顶栏**全点**（禁常驻 `$ / ¥` 滑块）+ 轻玻璃浮层、**选中=透+虚光+发亮发丝+轻凸起（禁粗色实线）**、**审视层/内嵌卡框内完整落点（禁横滑救命）**、**卡内滑条贴缘 thumb 2 / hover ≤3**、**审视关闭=右上小叉（不占内容区）**。
Hero preview: `design-system/pulsar/previews/方案甲-滑条状态日光.jpg`（自 `_preview-rim-groove.html` 真实观感；禁止生成模型画实心白卡）. 选中对照：`方案甲-选中无实线虚光.jpg`. 前推：`方案甲-定稿-玻璃水晕微调.jpg`. 前锁：`方案甲-定稿-玻璃透视锁定.jpg`. 透视/满强度对照：`方案甲-定稿-色圈收窄.jpg` · `方案甲-定稿-渐变玻璃球缘.jpg`. 有色描边 / 色圈 /「离球有缝」/ 过淡删光晕 / 实心白砖 / **选中粗蓝实线包边** / **靠横滑藏裁切** / **顶栏 $/¥ 滑块混排** / **宽白滑条** / **审视「关闭」文案胶囊占内容区**一律作废。

## Density

5/10 — medium. Traditional app canvas. **Modules & strategy cards = light translucent glass** (low fill, moderate blur, hairline — not heavy convex frost, not opaque pith). Chrome stays the clearest tier. Never a user glass toggle. **已否决厚重浓玻璃.**

## Page background

Light creek gradient (not flat `#EEF6FF` alone): full-intensity vitality from `方案甲-定稿-渐变玻璃球缘.jpg`; near-white → foam → `#D4EAF8`; **caustic / water halo ~20–28% quieter than full** + **top-left soft sunshaft** (warm near-white / pale sun-yellow, not orange/purple). CSS Diff in `docs/design/visual.md` §「底板轻盈渐变」.

## Chrome（方案甲扁顶栏 · 凹槽滑动）

| 项 | 规格 |
| --- | --- |
| 高度 | 48–52px；`--chrome-offset` ~52 |
| 与第一模块 gutter | `--chrome-gap` 16px |
| 玻璃 | fill 0.20–0.30 · blur ≤28 · 发丝边更透 |
| 主 tab | **凹槽轨道 + 滑动拇指**；段宽 ≥120；命中高 ≥44；未选在槽内，点选拇指滑到目标（220–280ms；减少动态瞬时） |
| 右侧状态 | **全部**点 6px · 间距 4px；币种等进轻玻璃浮层；禁常驻 `$ / ¥` 滑块 |
| 卡内滑条 | 贴内右缘 · thumb 2 / hover ≤3 · 正文 gutter 10–12 · 轨道上下 inset 8–12 |

Sticky header must not cover 「小行星」/「尘埃云」. Hit ≥44px. Do not shrink type. Do not use two independent jumping pills.

## Module · 策略卡（自转落地 · 透视度表）

| 面 | 尺寸 / 圆角 / 垫 | 填充 / blur | 字 |
| --- | --- | --- | --- |
| 大模块（小行星等） | pad 20 · radius 24–28 | 轻玻璃 **0.34–0.46** · blur **16–22** · 发丝更透 · 近零影 | 标题 17/700 · 草案 12 · 说明 13/1.4 |
| 策略卡 | **140×168** · radius 20 · pad 12 | 轻玻璃 **0.38–0.50** · blur **14–20** | 卡名 14/600 |
| 照片球 | Ø80（英雄 176） | 真照片圆裁 | **无描边** · 贴边软影 ≤2px + inset 高光 |
| 资产线角标 | 右上 inset 8 · badge 22 或色点 8 | 资产线色 | 无市场词 |

## Board (draft — order not locked)

Flexible 2×2 + full-width 资产线 row. Each module carries 「草案」.

0. 小行星 — equal **140×168** cards (radius 20, pad 12) on **light glass** (fill 0.38–0.50); circle-cropped planet photo Ø80 with **no colored stroke** — flush soft rim shadow ≤2px + inset highlight only (no thick dark halo / detached ring / hard rim line); sleeve badge/dot top-right inset 8; mix cards may add a quiet 组合 chip on the status row. **已准许（2026-12-10）：** 棋盘只收人确认从尘埃云升上来的策略包。未回测不占格，不摆三颗草案行星。上棋盘不会自动冻住买卖。不在卡上加「未确认」占坑角标。组建上限口述仍见 `docs/design/interaction.md` §10 / §10e。初筛回测不在这张卡上。Click expands a highlighted large card (假设 / 策略 / **回测** `#sec-backtest` / 挖掘 / 复盘); source `is-open` + sheet share one select language (**clearer fill · inset glow · bright near-white hairline 78% · outer halo 20–22px/12–11% · translateY(-1px) + short drop** — locked in `visual.md` §选中态) — **no thick colored solid rim / no 2px blue ring**; hero soft rim still ≤**2px**, still no stroke. **Sheet fit (visual #8):** pad **16–20**; **`#asteroid-close` = corner ✕** — absolute top-right on the sheet frame, `--sheet-close-inset` **6–8**, visual **20–24** / hit ≥**44**, `aria-label="关闭"`, light glass/hairline (no solid pill, no visible「关闭」copy); **not** inside `.asteroid-sheet-body`, does not steal title-row flex or crush body copy; body scrolls vertically only (`overflow-x: hidden`); actions inset ≥**12–16**; tabs may wrap — never clip QMT half-off with a horizontal scrollbar. Canonical: `docs/design/visual.md` §关闭控件. Backtest is **creek paper on the sheet**, not a blotter, not Bloomberg, not a fifth module. Keep `#backtest-meta` · four **net** series vs 现任冠军/买入持有/现金 · `#backtest-stats` · `#backtest-style` 保守/激进 · `#backtest-presets` · `#asteroid-backtest` · `#backtest-factors` · `#backtest-universe` (caption「同资产线独立走步，不是组合盈亏。」) · `#backtest-trades`. Honesty add-ons (do not invent brokers / live / a fifth gross curve): execution clocks in `#backtest-meta`；毛/净/费用 in `#backtest-stats`；`#backtest-folds` kicker「全样本切片诊断」；`#backtest-months` caption「净收益·按月」；ghost `#backtest-packet`「下载走步包」 in `.backtest-kicker-end`. Synthetic tape **合成**. Button `#asteroid-backtest` 「回测」 POSTs the **on-paper** style / stops / dates — never POST `/v1/research`, never live, never the paper book. Strategy cluster: 保守/激进 segmented, 止损 % / 止盈 %, same-sleeve RSI `.leg-chip`s, `#asteroid-formulas` labeled 公式 then Python per leg, ghost 「组成新行星」. Sheet actions: 钉到脉冲 · 保存 only (two ghost capsules). Do not add 针对挖掘, 重新对照, or Grok Bot. Mining section still shows records (`miningCopy` unchanged); empty copy points to Pulse wake / 「开始研究」. Replay is this planet's paper book, not a sheet mine button. No live enable. Mix is another planet on the same sleeve, not a blended book. Recursive Self-Improvement is a whole-agent round, not this planet.
1. **尘埃云**（主标题）+ 副标题「目录因子」— `#mod-dust-cloud` / `.mod-factors`。**已准许。** 人手导入仍只在这里（`#dust-import`）。闸门：准许进目录 → 展开层回测（对照现任冠军）→ 人确认升为小行星 → 棋盘。回测复用审视层 `#sec-backtest` 的 `paintBacktest`，挂在 `.dust-backtest`，不另做图、不复制全局 id。说得清的一行是 `.dust-backtest-verdict`。没赢过也可以由人决定升，但不会自动升，也不会自动冻住。族内赛季仍在脉冲或递归自我改进里发动；这里只读 `#dust-season-brief`，ghost `#dust-goto-pulse-season`「去脉冲开赛」与「去脉冲一句话生成」同模式，禁止一键导入并开赛。页头现任冠军和「对照：{名}」保留。哪边发令哪边确认，状态相互校验。外环 **递归自我改进** 仍是旁边一行 `#self-improve-status`，不是本体，不写成 RSI。真源：`docs/design/interaction.md` §14。
2. 个人资产纵览 — per 资产线; 分账合计 is display-only; amounts follow chrome USD/CNY
3. **行情** `#mod-tape` — 标题锁 **行情**（禁止「选股宇宙」）。**已准许：** 只留市场条、关注名单、必要时热点。眉题 `.universe-kicker` 改为 **关注**（废「关注 · 出票」）。不渲染 `tape.picks`，不画「按因子出票」，删掉「还没有按因子选出的票。」。`#tape-markets` BTC / SPY / QQQ / MES；`#tape-watchlist`（aria「关注名单」）；`#tape-movers` 热点；`#tape-sentiment` 本轮不动。加入控件仍是「加入关注」。三条资产线分列。初筛在回测和模拟实盘，不在这块看板。
4. 模拟实盘与复盘自进化 — click-to-expand `.mod-paper` / `#paper-body`. **Two sandboxes, never one blended blotter.** First sandbox: 币安公开 K 线 / 盈透 TWS, pull real K only, no orders. Second sandbox: after beating the current best, freeze the rule; newly fallen real K is the second sample; the agent only buys/sells here with delay (next bar after signal), slippage, and commission. No live. Chat still has no order ticket. If `overview.sandbox` is missing, keep the old summary 「成交 n 笔 · 持仓 n · 三条资产线分账」. Harness rollback ≠ fill rollback. Fill rows may show 延迟 / 滑点 / 佣金 / 中间价 when those fields exist.
5. 小 Pulse 窗 — compact `#agent-surface`; 「展开到脉冲 Pulse」. Keep `#pulse-context` as a smaller creek stroke ring in composer chrome. Hide `#pulse-self-improve`、`#pulse-quote-stream`、`#pulse-membership` (`display: none`) — Pulse-only. Do not split capacity into a board module, do not draw it as an RSI track, and do not put the quote-stream / membership switch on the asteroid sheet.

### 禁止主屏模块（2026-12-09 数仓拍板）

- **`#mod-mining-universe` /「挖因子宇宙」整块展览：从自转主屏去掉。** 能力改称 **历史成员表**（后台/工具用语），不是主屏大模块；只读问答走脉冲（`docs/design/interaction.md` §13）。
- 卸子钩子：`#mining-as-of` · `#mining-n` · `#mining-relation` · `#mining-channels` · `#mining-gaps` · `#mining-filter` · `#mining-members` · `#mining-empty` · `.mod-mining`；棋盘勿留 `grid-area: mining` 空槽。
- **`trial_run` / `research_mining_trial_run`：界面永不出现**（不写路径、不做角标、不进事实卡）。
- **不做**第二张「成员」棋盘大模块。运维看 **数据后台整页**（下节）。

## 数据后台（运维整页 · 不占棋盘格）

真源：`docs/design/interaction.md` §13h。视觉：`docs/design/visual.md`「数据后台运维整页」。

| 项 | 规格 |
| --- | --- |
| 入口 | `#chrome-datawarehouse`「数据后台」· 顶栏轻 ghost · 主 tab 右 / 状态点左 · ≥44px · **不进** `.board` 网格 |
| 页 | `#page-datawarehouse`；`html[data-view="datawarehouse"]` 时藏棋盘、揭整页；`?view=datawarehouse` |
| 关 | `#datawarehouse-close`「回到自转」或小叉 aria「关闭数据后台」 |
| 四块 | `#dw-membership` · `#dw-coverage` · `#dw-gaps` · `#dw-side` — 模块轻玻璃；只读 |
| 缺口口径 | 日志只追加看尾巴；overlay 只留状态（缺口 / 放弃 / 不可用）——不把整份日志再抄进状态 |
| 禁止 | 一键拉九千只、回补主钮、开主网、trial_run、复活挖因子宇宙展览 |

空态：缺字段「—」；缺口空「最近没有记下的缺口。」；旁路摘要缺则只留固定说明句。续写/回补提示回脉冲，本页无写控件。

## Backtest honesty（`#sec-backtest`）

QuantJourney-inspired labels on the asteroid sheet. Still one continuous creek-paper report. Glass stays on chrome / sheet actions — **do not glass these blocks**. Parent implements in `index.html`; this page does not change promotion math, kill limits, live flags, or the RSI family (RSI on screen means the oscillator only).

**已准许（2026-12-10）：** 这一块是唯一的回测渲染。尘埃云展开层 `.dust-backtest` 调用同一个 `paintBacktest(root, report)`，子块用 class，不把 `#backtest-meta` 等全局 id 克隆进每一行，不另做第二套图。初筛发生在尘埃云；审视层这份是已升上棋盘的卷宗。尘埃云回测不得先升成小行星再去调小行星回测口。空态两句见 `docs/design/interaction.md` §14d 与 §4。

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

Fill / carry / live book share one `.book-stack` + `.book-table` with `--book-cols` (buy/sell · ticker · qty · three money cols). **No sleeve badge on book or fill rows** — the planet already is one 资产线; only `.side-mark` remains. The dot shows **B** (lagoon) or **S** (bell pepper); the accessible name stays 买 / 卖. Do not put arrows back in this mark. Post-freeze fills stay in that same stack, grouped by ticker.

**Group head IA** (`button.book-group-head.book-group-toggle`): always-visible `.book-group-chevron` (▸ collapsed / ▾ expanded, `aria-hidden`) · full `.sym` · `.book-group-count`（买 n 笔 · 卖 n 笔）· trailing `.book-group-pnl`（该标的冻住后总盈亏，`+/−` tabular, `.pnl-up`/`.pnl-down`; bind `fills_by_symbol[].net_pnl`; missing →「—」). Never sum fill prices into PnL. `aria-label` includes the PnL.

**Expand / collapse (hard):** **First open collapsed** (`aria-expanded="false"`; `.book-group-body` `hidden`). **Click only** — `aria-expanded` follows click; stay open after mouse leaves; click again to collapse. **Same sheet / sandbox-panel session:** remember opened groups in a memory `Set` (key e.g. `freeze_id|symbol`, peer to `expandedFactors` / `expandedFreezes`); overview poll / redraw must keep them open. Clear when the person collapses the group, closes the panel, switches asteroid, or full-page reloads — not on 8s overview refresh. **Forbidden:** `mouseenter`/`mouseover`/CSS `:hover` to open; `mouseleave`/`mouseout` to close. Hover may change cursor / wash only. Same behavior in asteroid 复盘 and Spinning freeze panel. Do not write expand state to localStorage.

Newest fill first inside a group; groups ordered by each group's newest fill. Time is the recorded stamp to the second (`2026-11-25 00:00:00`), including a stored `00:00:00`. Wide panels keep that on one line; narrow panels wrap the clock under the date. Never shorten it to `11-25`. Full ticker, no ellipsis. Qty is its own column; `--book-qty` 4em so 「少于 1 股」 wraps inside the cell and does not stretch siblings. US equity qty prefers `shares`, else rounds `quantity` to an integer + 「股」; `|qty| < 0.5` → 「少于 1 股」. Optional fill meta: 第一/第二沙箱 · 延迟 n 根 · 滑点 n bp · 佣金 · 中间价. Missing keys stay off the line. Row / group-toggle min-height 44px. Horizontal scroll if the panel is narrow — never clip SPY / GOOGL.

页头与审视层复盘共用一块字（`.book-brief`），不另做盈利卡：手头现金、权益、净盈亏，同一块再写已实现、手里浮盈、佣金，以及冻住截止、成交记到、现价用到。**口径：只算冻住截止之后**（从那时带着的仓接续走到现在）。棋盘「对照」净数同口径。不要写「含冻住前」「从第一笔算到现在」。表题是「冻住截止前带着的仓 / 现在持仓 / 冻住之后的买卖」，题旁 12px 小字；带着的仓只说明接续，不进页头净盈亏。盈亏格主数字是这一手浮盈，以前卖掉的只在现在持仓里作第二行。

Asteroid sheet `#asteroid-actions` is a **card footer** (flex column: `.asteroid-sheet-body` scrolls, actions stay at the bottom of `.sheet-dialog`). Not sticky over holdings. Two ghost capsules only: 钉到脉冲 · 保存. Same `--hit` 44px, padding 0 12px (`--sheet-action-pad-x`), gap 8px (`--sheet-action-gap`), 1px border. Right-aligned, hairline top, transparent. No `#asteroid-mine`, no 重新对照.

Copy (frozen):

- 第一沙箱：币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。
- 第二沙箱：策略冻住之后，新落下的真 K 线才是第二段样本。代理只在这里按延迟（信号后下一根成交）、滑点、佣金买卖实测。不打开主网。

`sandbox.first` / `sandbox.second` may append a note; they must not replace the frozen sentences. `freezes[]` empty → 还没有冻住的策略. Positions belong to the second sandbox. `orders[].sandbox=first` should not happen; if it does, list it under 第一沙箱 honestly.

## Honest empty

No fake brokers, no invented fills, no blended trading P&L. Missing `watchlists` → 默认关注 placeholders (BTCUSDT, SPY/QQQ, MES). Missing `harness_snapshots` / `replay` / `orders` → labeled empty, ask Pulse. Missing `overview.sandbox` → old paper summary, do not invent two-sandbox counts. Missing backtest on the sheet → 卷宗空态（§4），hide `#backtest-packet`, `#backtest-months`, `#backtest-folds`, tape badge. Dust expand uses the 初筛 sentence with 「对照：{名}」. No promoted asteroids → the §14 empty sentence, not three draft planets. Do not render an empty 「按因子出票」 group when `tape.picks` is missing or ignored. Missing membership stats → **do not** resurrect `#mod-mining-universe`; ask Pulse 「历史成员表 as_of 有多少」.

## ~900px

Single column. Mini Pulse sticky bottom. Page still scrolls to 模拟实盘. `#backtest-meta` / `#backtest-stats` two columns. `.backtest-kicker-end` may wrap; packet stays ≥44px.
