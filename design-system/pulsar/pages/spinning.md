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
| 已钉住图标 | **卡面右上** inset ≈8 · 钉字形 12–14px · **无底色** | 溪水或 ink | 禁「已 pin」；不与资产线标叠右上 |
| 资产线角标 | **板块头旁** 16–18（主挂载）；未钉卡面右上可空 | BTC `#F7931A` 橙圆₿ · **折带 N `#00A3C4`** · **折角单据+币**（小尺寸可简化） | 无市场词；废 wordmark/远期箭头；禁外链/CDN/emoji；对照 `marks/` |

## Board（**已准许 · 2026-12-13 · §16**）

> 人已说「行 开发吧」——可交开发落地。细节：`docs/design/interaction.md` §16。

宽屏 `grid-template-areas`（锁）：

```text
"asteroids asteroids"
"factors  factors"
"tape     pulse"
```

窄屏 ≤900px 单列：`asteroids` → `factors` → `tape` → `pulse`。通栏小行星（三线板块）→ 通栏尘埃云 → 并排行情 ∥ 小 Pulse。**退出 `.board`：** 个人资产纵览、`#mod-paper`。Each remaining module carries 「草案」。

0. **小行星** — `#mod-asteroids` 内三大板块 `#asteroid-sleeve-crypto_spot` / `us_equity` / `us_future`：板块头（**商标形 SVG 显示 18–20px、viewBox≥64**：BTC ₿ / **青色三折带 N** / **折角单据+币**；定稿见 `marks/*` 与 visual.md） + 资产线中文 + 本线通道 + 本线模拟账摘要）→ 本线星带（**钉住优先；已钉住始终露出**）→ 本线「已收起」可折。Equal **140×168** cards on **light glass**; circle-cropped photo Ø80, **no colored stroke**, soft rim ≤2px。**已钉住 → 卡面右上钉图标 12–14px、无底色**（占原角标位；资产线 SVG 不叠右上，主在板块头）。未钉住：卡面右上可空。诚实状态：已钉住（右上钉）· 没赢过 · 模拟实测中 · 已收起 · 尚未冻住买卖。禁「已 pin」字芯片；禁美股 wordmark/烛台；禁期货远期箭头抽象标。人控只留 **钉住**（字段 `pin`/`pinned`；`#asteroid-pin` 动作可写「钉住」「取消钉住」；废「关注」档与「钉到脉冲」）。**边界1：** 未升格草稿不能靠钉住进板块。**已准许（2026-12-10）：** 只收人确认从尘埃云升上来的包；未回测不占格；上棋盘 ≠ 自动冻住买卖。「没赢过」挡冻住买卖，不挡钉住可见（§16F）。Click expands sheet（假设 / 策略 / **回测** / 挖掘 / **复盘含冻住与第二沙箱**）— select language locked in `visual.md` §选中态; sheet fit #8; close = corner ✕. Sheet actions: **钉住 · 保存** only. 模拟实测从原 `#mod-paper` 迁入板块头摘要 + 审视层复盘；第一沙箱说明脚注级。No live. Mix = same-sleeve extra card. 递归自我改进 = whole-agent，不挂单星。细则仍见原 `#sec-backtest` / §4 仓表。
1. **尘埃云**（主标题）+ 副标题「目录因子」— `#mod-dust-cloud` / `.mod-factors`。**已准许。** 人手导入仍只在这里（`#dust-import`）。闸门：准许进目录 → 展开层回测（对照现任冠军）→ 人确认升为小行星 → 棋盘。回测复用审视层 `paintBacktest` → `.dust-backtest`。没赢过也可由人决定升，但不自动冻住。族内赛季只读 `#dust-season-brief` + ghost「去脉冲开赛」。外环 **递归自我改进** 旁行 `#self-improve-status`，不写成 RSI。真源：`interaction.md` §14。
2. **行情** `#mod-tape` — 标题锁 **行情**。**已准许 · 2026-12-12（§15 / §15g）：** 唯一轻玻璃 `#tape-search-form`（单层外轮廓 + `#tape-suggest`）+ `#tape-watchlist`；禁合成假价；删 `#tape-markets` / `#tape-movers` / `.tape-add`；舆情沉底 `<details>`；眉题「关注」+ 只读「实时订阅中」。三线分列。初筛在尘埃云回测与小行星审视层买卖实测。**与小 Pulse 并排**（§16E）。完整搜索/诚实价细则仍以 `interaction.md` §15 / §15g 为准。
3. **小 Pulse 窗** — compact `#agent-surface`; 「展开到脉冲 Pulse」. Keep `#pulse-context` smaller ring. Hide wake / quote / membership. **与行情并排**（不再与 `#mod-paper` 并排）。

### 顶栏资产点（§16D · 已准许 · 2026-12-13）

- `#chrome-assets-dot` 6px + `#chrome-assets-pop` 半高轻玻璃：三线真实&模拟分标签摘要；点行跳 `#asteroid-sleeve-{sleeve}`。
- **只读**（边界2）：不能开主网、不能下单。
- 取代主屏「个人资产纵览」大模块。

### 禁止主屏模块（2026-12-09 数仓 · 2026-12-12 行情 · **2026-12-13 §16 已准许**）

- **`#mod-mining-universe` /「挖因子宇宙」整块展览：从自转主屏去掉。** 能力改称 **历史成员表**；只读问答走脉冲（`interaction.md` §13）。
- **`#mod-paper` / `.mod-paper`「模拟实盘与复盘自进化」：退出棋盘**（并进小行星；勿留 `grid-area: paper` 空槽）。
- **个人资产纵览 / `.mod-assets`：退出棋盘**（改 `#chrome-assets-dot`；勿留 `grid-area: assets` 空槽）。
- 卸子钩子：`#mining-as-of` · `#mining-n` · `#mining-relation` · `#mining-channels` · `#mining-gaps` · `#mining-filter` · `#mining-members` · `#mining-empty` · `.mod-mining`；棋盘勿留 `grid-area: mining` 空槽。
- **`trial_run`：界面永不出现**。
- **不做**第二张「成员」棋盘大模块。运维看 **数据后台整页**（下节）。
- **`#tape-markets` / `#tape-movers` / `.tape-add`：删除，禁止复活。**
- **行情看板内的合成假价 / 假折线：彻底废除。** 联想禁编价；不做全网荐股榜；不因联想开主网。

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

## Paper sandboxes（**宿主改小行星 · `#mod-paper` 废 · §16 已准许 · 2026-12-13**）

> **已准许 · 2026-12-13：** 独立模块 `#mod-paper` 退出 `.board`。两个沙箱口径与仓表仍有效；UI 宿主 = 资产线板块头摘要 + 该星审视层复盘。Glass stays on chrome — **do not glass these two blocks**. Not a second order blotter. Parent fills `overview.sandbox` and `orders[]`; this page does not change live flags, kill, or limits.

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

Asteroid sheet `#asteroid-actions` is a **card footer** (flex column: `.asteroid-sheet-body` scrolls, actions stay at the bottom of `.sheet-dialog`). Not sticky over holdings. Two ghost capsules only: **钉住**（`#asteroid-pin`；动作文案「钉住」「取消钉住」）· 保存. Card pinned state = **top-right 12–14px pin glyph, no fill/pill** + `aria-label`「已钉住」— never 「pin / 已 pin」; sleeve SVG stays on section head. Same `--hit` 44px, padding 0 12px (`--sheet-action-pad-x`), gap 8px (`--sheet-action-gap`), 1px border. Right-aligned, hairline top, transparent. No `#asteroid-mine`, no 重新对照, no second「关注」tier.

Copy (frozen):

- 第一沙箱：币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。
- 第二沙箱：策略冻住之后，新落下的真 K 线才是第二段样本。代理只在这里按延迟（信号后下一根成交）、滑点、佣金买卖实测。不打开主网。

`sandbox.first` / `sandbox.second` may append a note; they must not replace the frozen sentences. `freezes[]` empty → 还没有冻住的策略. Positions belong to the second sandbox. `orders[].sandbox=first` should not happen; if it does, list it under 第一沙箱 honestly.

## Honest empty

No fake brokers, no invented fills, no blended trading P&L, **no synthetic fake quotes/sparklines in `#mod-tape`**. Unavailable quote row (no live channel and no local stored real K) → `.is-unavailable` with quiet「无真K线」, last `—`, change `—`, empty/faint-dashed spark slot (never a zig-zag curve). Stored-only real K → mark「已存真K线」+ `last_bar_at` so staleness is explicit. Missing `watchlists` → 默认关注 placeholders (BTCUSDT, SPY/QQQ, MES) with 主 on the primary row. Missing `last_bar_at` → group head 「—」, do not invent a clock. Missing sentiment → one gray line inside collapsed `<details>`, no tall empty box. Missing `harness_snapshots` / `replay` / `orders` → labeled empty, ask Pulse. Missing `overview.sandbox` → old paper summary, do not invent two-sandbox counts. Missing backtest on the sheet → 卷宗空态（§4），hide `#backtest-packet`, `#backtest-months`, `#backtest-folds`, tape badge. Dust expand uses the 初筛 sentence with 「对照：{名}」. No promoted asteroids → the §14 empty sentence, not three draft planets. Do not render `tape.picks`, `#tape-markets`, `#tape-movers`, or per-sleeve `.tape-add` forms. Missing membership stats → **do not** resurrect `#mod-mining-universe`; ask Pulse 「历史成员表 as_of 有多少」.

## ~900px

Single column: asteroids → factors → tape → pulse. Mini Pulse sticky bottom. Page still scrolls through asteroid sleeve sections（含模拟实测复盘）. `#backtest-meta` / `#backtest-stats` two columns. `.backtest-kicker-end` may wrap; packet stays ≥44px.
