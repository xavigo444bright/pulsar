# Design System Master File

> **LOGIC:** When building a specific page, first check `design-system/pulsar/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file.
> If not, strictly follow the rules below.

---

**Project:** Pulsar
**Generated:** 2026-10-22
**Refined:** 2026-12-05 (Pulse `#pulse-goal` + blind-replay start chips `#pulse-goal-replay`: 冻结点 / 自选日起 before 准许; progress stays in thinking)
**Category:** Light, fresh agent OS — not a marketing site, not a Bloomberg terminal
**Design Dials:** Pulse density 2/10 (spacious) · Spinning density 5/10 (medium) · Variance 3/10 · Motion 6/10 (spring morph)
**Canonical CSS:** `docs/design/visual.md` + `src/pulsar/api/static/index.html` `:root`
**Canonical IA:** `docs/design/interaction.md`

`ui-ux-pro-max --design-system` suggested Enterprise Gateway, Inter, night-indigo + dream-violet, and OLED dark. **All rejected.** Persist was not `--force`d over this file.

Color search (Water / Weather / Travel sky) suggested `#0284C7` / `#0EA5E9` / `#F0F9FF`. **Kept the sky-water family**, shifted off stagnant lagoon teal `#2BB8C4` / `#EAF7F6`. Bell pepper stays.

Typography search confirmed Plus Jakarta Sans. Paired with Noto Sans SC (legal Netflix-adjacent CJK). Do not pirate Netflix Sans.

Kept from search (verified):

- **Style:** Liquid Glass (`liquid-glass`) for **navigation and controls**; Spinning modules get a **convex glass edge**, not a flat frost.
- **Spacing grammar:** Minimalism / Swiss — white space, one accent family, grid.
- **UX:** empty states with a next action; confirmation before kill; `?mode=` deep link; chips as real buttons with `aria-pressed`; `prefers-reduced-motion`; visible focus; contrast ≥ 4.5:1; sticky chrome must not obscure content (`scroll-padding-top` + spacer).
- **Not used:** glassmorphism-as-wallpaper, purple SaaS, gold-on-black terminal, Inter, glass intensity toggle, teal pool water.

---

## Non-negotiable product rules

1. **Two modes, one product.** Default **脉冲 Pulse**: the viewport is the agent. **自转 Spinning**: a traditional app canvas of draft modules. Switch is a glass control. Persist `localStorage` key `pulsar.ui.mode`. Honor `?mode=pulse|spinning`.
2. **Pulse is empty.** No dashboard, no tables, no market columns, no module grid. Facts and actions go through the agent. Chips are suggestions, not a second toolbar.
3. **Glass is heavy, and not a setting.** Composer, mode switch, header, status cluster, dialog. Modules use a raised convex glass edge. Honor `prefers-reduced-transparency` / `prefers-reduced-motion`. No 「玻璃 浓/淡」 control. No `pulsar.ui.glass`.
4. **Chrome must not cover content.** Measure `--chrome-offset`. Spacer + `scroll-padding-top` keep 「因子挖掘与自迭代」 fully visible and clickable. Hit targets ≥ 44px. Do not shrink type to dodge the header.
5. **Paper-first, labeled 模拟实盘.** Default chrome is LIVE 关闭. Never draw a live-enable control. Chat **cannot** turn live on. UI copy: 纸交易 → 模拟实盘.
6. **Kill is always honest.** Live / kill / tape are icon marks in the glass cluster under the header (both modes), not clickable, not on the composer. Kill is an audit event; confirm before trip.
7. **Three books, never blended as a trading number.** User-facing: **资产线** or **市场**, never “three sleeves” in Chinese. IDs `crypto_spot` / `us_equity` / `us_future` stay muted mono. Optional sum only as **分账合计**, labeled as display-only.
8. **RSI on screen = Relative Strength Index only.** **Recursive Self-Improvement / 递归自我改进** is always spelled out. Never label that loop “RSI”.
9. **Not financial advice.** No guaranteed-profit chrome, no purple-AI-SaaS, no emoji-as-icon, no “稳赚 / 一键实盘”.
10. User-facing copy: **Simplified Chinese**. Token names and IDs: English. Mode labels show both scripts once: **脉冲 Pulse** / **自转 Spinning**.
11. **Currency.** Default USD. USD ↔ CNY sits in the same glass cluster as the status icons, in both Pulse and Spinning. Persist `localStorage` key `pulsar.ui.currency`. Read `overview.fx.usd_cny`. Missing fx → still switch the glyph, label **汇率待接**.
12. Do not fake an iPhone status bar or home indicator. This is a web agent OS that *learns* Apple.
13. **小行星 is a named strategy pack** (hypothesis + strategy + mining + replay). Code token `asteroid`. It is **not** the Pulse greeting orb. Greeting orb = 88px pale creek glass sphere, unnamed, not selectable. Asteroid = a real planet photograph, circle-cropped, one stable image per id (hash-ranked so the 24 packs are not clones), **equal-size cards** in Pulse row and Spinning belt, sleeve **icon badge top-right only** (no market words on the card). Title is one scrolling line, never ellipsis. Seed names drop the sleeve suffix when they match `default_name` or `· BTC 现货|美股|美股期货`. Seed planets stay **1:1 factors** (own factor locked). Mix planets (`ast_mix_*`, `mix: true`) are extra same-sleeve cards — never a merged book across sleeves (D007). Optional quiet **组合** chip shares the status row, still 140×168. Spinning click **expands into a highlighted large card** with the same photo, larger, and a stronger bulge (shadow, rim light, highlight); close returns to the equal grid. Reduced motion drops zoom and tilt; the bulge stays still. Pulse empty state shows the card row only when `overview.asteroids` has items. Persist selected target `localStorage` key `pulsar.ui.asteroid`. Optional `?asteroid=`.

---

## Overrides from persist (keep these rejections)

| Persist said | Pulsar uses | Why |
| --- | --- | --- |
| Pattern: Enterprise Gateway | Pulse composer OS + Spinning board | Not a sales landing page |
| Font: Inter | Plus Jakarta Sans + Noto Sans SC | Netflix-legal geometric + Source Han CJK; do not pirate Netflix Sans / SF files |
| Accent `#7C3AED` / `#22C55E` | Creek water CTA; pepper for kill / LIVE on | Sky-water is brand, not profit-green |
| Background `#0F172A` OLED | Creek foam `#EEF6FF` | Sunlight on a running stream — not a terminal, not avocado, not stagnant teal |
| Lagoon `#2BB8C4` / `#EAF7F6` | Creek `#2F9AE6` / `#EEF6FF` | Cooler, clearer blue; less green-cyan |
| “Avoid pure white backgrounds” | Off-white pith, not `#FFFFFF` wallpaper | Satisfies the avoid without going dark |
| Glassmorphism on every card | Convex glass edge on modules; heavy glass on controls | Apple: content under glass, but cards must read 3D |
| User glass 浓/淡 | Always heavy `--glass-tint` | Glass is not a setting |
| Density 9 dashboard | Pulse 2 / Spinning 5 | Two modes, two densities |
| Card hover translateY | Border / fill shift only | No layout-shifting hover |

---

## Brand voice

| Trait | Do | Don't |
| --- | --- | --- |
| Precise | 「该因子在美股期货没赢过现在最好的那一匹：未击败 RSI(14)。」 | 「策略表现不错。」 / 「该 sleeve 未过门」 / 「过门」「真宇宙」「风控」 |
| Honest | 「默认模拟实盘。主网不会从聊天打开。」 | 「智能体已为你开启实盘。」 |
| Fresh | Short sentences. Numbers in tabular. Creek + sunshaft, not gold foil | Hype, nebula gradients, trophy states |
| Governed | 「停机将拒绝后续下单。这是审计事件。」；组建上限须人准许才抬高 | Silent kill, one-click live, 外环私自调高组建上限 |
| Named | 「递归自我改进只改研究说明书，不回滚成交。」 | 「RSI 外环」 |

Tone shifts: **error** = direct + recovery; **kill tripped** = urgent, still factual; **empty** = next action through Pulse.

---

## Three-layer tokens

Primitives never appear in components. Components never hardcode hex. Full CSS: `docs/design/visual.md`.

### Layer 1 — Primitive (creek caustic under sun)

| Token | Value | Note |
| --- | --- | --- |
| `--creek-50` | `#EEF6FF` | Sunlit foam / page |
| `--creek-100` | `#D7ECFF` | Foam shade |
| `--creek-200` | `#B5DBFB` | Soft wash / user bubble |
| `--creek-400` | `#89D4FF` | Caustic highlight |
| `--creek-500` | `#2F9AE6` | Shallow running stream (brand) |
| `--creek-700` | `#0369A1` | CTA / deeper water |
| `--creek-800` | `#0C4A6E` | Muted text |
| `--abyss-950` | `#082F49` | Primary text |
| `--pepper-500` | `#E23D28` | Bell pepper (emphasis, LIVE on) |
| `--pepper-600` | `#C43322` | Pepper fill (button text contrast) |
| `--pepper-700` | `#A12B1C` | Pepper text on foam |
| `--sunshaft-400` | `#FDE68A` | Sunlight / 美股 |
| `--stone-600` | `#3B6F8C` | River stone / 美股期货 |
| `--white-100` | `#F8FBFF` | Opaque pith |
| `--caustic` | `#F2F9FF` | Near-white sparkle |
| `--space-*` | 4 / 8 / 12 / 16 / 24 / 32 / 48 / 64 | Pulse uses the large end |
| `--font-sans` | `"Plus Jakarta Sans", "Noto Sans SC", sans-serif` | All UI text |
| `--font-display` | same | Titles 600–700 |
| `--font-mono` | same + `tabular-nums` | Money, RSI, ids |
| `--ease-spring` | `cubic-bezier(0.22, 1, 0.36, 1)` | Morph |
| `--duration-morph` | `420ms` | Pulse ↔ Spinning |
| `--radius-sheet` | `28px` | Composer |
| `--radius-card` | `24px` | Content modules |
| `--radius-capsule` | `999px` | Chips, pills, mode switch |

### Layer 2 — Semantic

| Token | Maps to | Use |
| --- | --- | --- |
| `--color-background` | `--creek-50` | Page |
| `--color-background-shade` | `--creek-100` | Ambient shade |
| `--color-surface` | `--white-100` | Opaque pith |
| `--color-foreground` | `--abyss-950` | Primary text |
| `--color-muted-foreground` | `--creek-800` | Captions (≥ 4.5:1 on foam) |
| `--color-brand` | `--creek-500` | Selected controls |
| Pulse orb | creek mix 60% | Greeting only: creek-400/500/700 mixed 40% toward white; no terminator, no name |
| `--asteroid-card-w/h` | 140×168 | Equal card cell for Pulse row and Spinning belt |
| `--pulse-context-size` | 22px / 16px spin | Visible glyph; hit stays 44px |
| `--pulse-context-pct` | 0–100 | used/budget fill for `#pulse-context` |
| `--asteroid-size-card` | 80px | Planet photograph on equal cards |
| `--asteroid-size-hero` | 176px | Expanded planet photograph |
| `--asteroid-size-token` | 22px | Composer target token |
| `--planet-void` | `#05080c` | Circle matte behind the photograph |
| `--color-cta` | `--creek-700` | Send |
| `--color-on-cta` | `--caustic` | Text on Send |
| `--color-destructive` | `--pepper-600` | Kill confirm fill |
| `--color-destructive-text` | `--pepper-700` | Kill copy on foam |
| `--color-live-off` | `--creek-700` | Honest default |
| `--color-live-on` | `--pepper-500` | Warning, never celebration |
| `--color-pnl-up` | `--creek-800` | Signed P&L only |
| `--color-pnl-down` | `--pepper-700` | Signed P&L only |
| `--glass-tint` | `rgba(238,247,255,0.82)` | Always-on heavy glass |
| `--glass-clear` | `rgba(220,240,255,0.50)` | Internal only; no UI toggle |
| `--sleeve-crypto` | `--creek-500` | `crypto_spot` |
| `--sleeve-equity` | `--sunshaft-400` | `us_equity` |
| `--sleeve-future` | `--stone-600` | `us_future` |

### Layer 3 — Component

See `docs/design/visual.md`. Composer, mode switch, pills, dialog, board cards, RSI track, currency switch, expandable rows, planet photograph / equal card / expanded sheet, **策略簇** (`#sec-strategy`: static 保守/激进 capsule, tabular SL/TP, `.leg-chip`, ghost 组成新行星), **回测报告** (`#sec-backtest`: meta line, 200px four-series chart, stats dl, same-sleeve universe rows, compact trades; creek paper, not a blotter), **递归自我改进** (`#pulse-self-improve` glass peer; `#self-improve-dialog` same sheet as kill; `#self-improve-status` quiet Spinning line), **实时行情** (`#pulse-quote-stream` glass peer beside wake; one-click toggle, Pulse only), **上下文容量** (`#pulse-context` creek stroke ring, `role="meter"`, not RSI). `--chrome-offset` is measured live from the sticky header. `--asteroid-card-w/h` lock equal cells; `--asteroid-size-card/hero/token` size the three photograph scales.

---

## Typography

- **UI / Chinese copy:** Plus Jakarta Sans + Noto Sans SC, 400 / 500 / 600 / 700
- **Wordmark Pulsar:** 700, tracking `0.02em`
- **Captions:** 400, 13px, muted creek-800
- **Titles:** 700, 17–22px
- **IDs, RSI, equity, timestamps, factor codes:** tabular-nums, 600
- **Pulse scale (density 2):** 13 caption · 15 body · 17 composer input · 22 hello
- **Spinning scale (density 5):** 13 caption · 14 factor name · 15 body · 17 module title
- Do not load Inter, IBM Plex, pirated SF, or Netflix Sans files

---

## Surfaces

### Pulse（脉冲）— default

The entire viewport is the agent.

- Floating glass chrome: one row, wordmark + **脉冲 Pulse / 自转 Spinning**. No disclaimer. Status icons and USD/CNY sit in a second glass cluster under that row. Not a dashboard header.
- Centered glass composer (pale greeting orb + field) when the thread is empty. No subtitle, no chips, no input placeholder. After the first message, the composer **docks** to the bottom with a spring morph.
- Composer chrome (not a second toolbar, not a settings page): one quiet creek-glass row — `#pulse-model` Grok / DeepSeek / 兼容 / 本地规则, `#pulse-context` creek stroke ring (`role="meter"`, used/budget, `data-pressure` ok/tight/full), `#pulse-self-improve` 「唤醒递归自我改进」, and `#pulse-quote-stream` 「实时行情」 / 「已订阅」 (both Pulse only, ≥44px glass peers; wake keeps `margin-left: auto`, quote stream sits immediately to its right). The ring is a required hook, not a button, not a settings page, not an RSI track. Switching model, reading capacity, waking the outer loop, or toggling the quote stream does **not** open live. Quote stream is a one-click toggle (no dialog): watchlist only, short cache only; research / 对照 / 续日线 do not call it. Coaching is harvested from conversation (positive experience + debugging) into the system prompt. Do **not** ship `#pulse-memory` / `#pulse-memory-filters` / `#pulse-memory-list` / `#pulse-memory-note`. Keep `#pulse-session-search`.
- Session goal strip `#pulse-goal` (Pulse only, inside the composer glass, below chrome): title + one-line summary + state actions **准许 / 继续 / 暂停 / 清除**. `data-state` `proposed` → 准许+清除；`running` → summary+暂停+清除；`paused` → last summary+继续+清除；`done` / none → hidden. 「准许」means session long-run open/continue only — never live. Detail progress / stall / fail stays in `#thinking-row`. Not a dashboard, not a progress track.
- Sessions `#pulse-sessions`: overlay 44px 「新对话」 (`#pulse-session-new`). History list is a fold, not a sidebar dashboard. When open, `#pulse-session-search` filters titles/summaries. Empty Pulse stays centered — the rail does not steal the composer.
- If `overview.asteroids` has items, a **quiet row of equal-size named asteroid cards** sits under the greeting. Tap to target that strategy in chat (`aria-pressed`). Empty / missing array: show nothing extra.
- Conversation is the only information surface. Research, why-not-promoted, risk, kill, paper, harness arrive as replies or compact **in-thread** glass fact cards.
- LIVE / 停机 / 券商与盘口 = icon marks in the cluster under the header. Not order controls.
- Switching to Spinning is the only app-like escape hatch.

### Spinning（自转）

A traditional app / web canvas. Modules are **drafts** (`草案`) — honest empty states, not fake brokers. **Must scroll.** Chrome spacer keeps the first column title clear.

0. **小行星** — named strategy packs. Equal-size cards; click expands a highlighted large card (假设 / 策略 / **回测** / 挖掘 / 复盘). Backtest `#sec-backtest` is a per-asteroid walk-forward **report** on the sheet: `#backtest-meta` · four-series chart vs 现任冠军 / 买入持有 / 现金 · `#backtest-stats` · same-sleeve `#backtest-universe` · `#backtest-trades`. Button `#asteroid-backtest` 「回测」 stays on the sheet — never POST `/v1/research`, never live, never the paper book. Synthetic tape copy is **合成**. Empty stays **草案**. Mix cards may show a quiet 组合 chip.
1. **因子挖掘与自迭代** — Published-catalog board. Rows collapsed by default. Outer loop labeled **递归自我改进** (whole agent, never one asteroid). Quiet status line `#self-improve-status` (`data-stage` idle / proposed / running / done / scheduled / paused / unread) — not a new module. Click opens the wake dialog.
2. **模拟实盘与复盘自进化** — click-to-expand paper book. Two sandboxes: first pulls 币安公开 K 线 / 盈透 TWS (no orders); second is freeze-then-new-K live-like fills (delay, slippage, commission). Chat has no order ticket. No live. Harness rollback ≠ fill rollback.
3. **行情** `#mod-tape` — Apple Stocks IA (replaces 三条资产线·市场). Watchlist rows `#tape-watchlist` (name, sparkline, last, %); Markets strip `#tape-markets` BTC / SPY / QQQ / MES; movers `#tape-movers` 热点. Three 资产线 stay separate (D007). Not a blended portfolio, not Bloomberg.
4. **个人资产纵览** — per-line cash/equity; optional **分账合计** labeled 仅展示，不是交易数字.
5. **小 Pulse 窗** — compact composer that expands back to Pulse (shared-element morph). Keep `#pulse-context` as a smaller creek stroke ring in the same chrome row. Do not split capacity into a board module.

Spinning is monitor / audit / charts — **not** a second order blotter. RSI readouts live here (or as Pulse in-thread cards), never as a Pulse module grid.

---

## Component specs

### Buttons

| Variant | Use | Visual |
| --- | --- | --- |
| primary | 发送 | Creek-700 fill, caustic text, capsule, min-height 44px. While waiting: hide `.send-label`, show `.send-pulsar` |
| abort | 中止（思考时） | Quiet creek ghost beside Send; ≥44px; never pepper (pepper = kill / LIVE on) |
| edit | 用户气泡「改」 | Quiet ghost, ≥44px, not a second Send |
| ghost | Chips, 取消, 钉到脉冲, 保存假设 | Hairline creek, muted text, hover caustic wash |
| glass peer | 唤醒递归自我改进；实时行情（脉冲 composer） | Glass capsule; 44px hit; not creek-700 Send. Both Pulse-only. Wake opens the grant dialog. Quote stream is a one-click toggle (no dialog): 未订「实时行情」 / 已订「已订阅」 (`aria-pressed`), busy 「订阅中…」/「断开中…」 concave, never pepper, never live-green. Watchlist short cache only; never live; never on the asteroid sheet |
| meter | 上下文容量 `#pulse-context` | Hollow creek stroke ring, 44px hit, `role="meter"` `tabindex="-1"`. Not a button. `data-pressure` ok = quiet thin stroke; tight = denser stroke; full = solid creek-800 ring, never pepper fill, never OLED. Spinning shrinks the glyph, not the hit |
| grant | 准许开工；目标条「准许」 | Creek-700 fill, caustic text, capsule, min-height 44px. Not pepper (pepper = kill / LIVE on). Goal grant = session long-run only, never live |
| goal strip | Pulse `#pulse-goal` | Inside composer glass; hairline top; kicker「目标」+ title + one-line summary; actions by `data-state`. Blind-replay adds `#pulse-goal-replay` chips（冻结点 / 自选日起）before 准许. No progress track. Spinning hidden |
| destructive | 确认停机 | Pepper-600 fill, white text |
| segmented | Mode switch, currency, 策略风格 | Glass track + sliding creek thumb (mode / ccy only). Strategy style is a **static** two-button capsule — pressed fill, no extra thumb motion |
| expandable row | Factor / market / paper | min-height 44px, `aria-expanded` |
| thinking | Pulse wait + long-task visibility | `html.is-thinking` + `#composer.is-thinking`. Thread `details.thinking#thinking-row` (small `.pulse-spin` + `.thinking-label` + chevron). `data-phase`: thinking→「思考中」 / running|stalled→「执行中」 / failed→「已停住」 / done→「思考」. Body one timeline: thought · `.thinking-tool` · `.thinking-progress` · `.thinking-stall` · `.thinking-fail`. Default collapsed; first content opens; stall/fail force-open once. After success: fold inside `.bot` collapsed; after fail: stay open with 「已停住」. No dashboard progress bar |
| disabled | Busy | Send fades to 0.45 only when actually disabled at rest |

Hover: fill/border only, 180ms. Focus: 2px creek ring, 2px offset. No translateY.

### Pills (status, not nav)

| State | Label | Color | Where |
| --- | --- | --- | --- |
| live off | 电源环 · 主网交易关闭 | quiet abyss | glass cluster under header |
| live on | 同一电源环 · 主网交易开启 | pepper | same |
| kill armed | 暂停 · 停机待命 | quiet abyss | same |
| kill tripped | 暂停 · 已停机 · {reason} | pepper + banner | same + `role=alert` |
| sim | 模拟实盘 | creek wash chip | factor row |
| rejected | 拒绝 | pepper wash chip | factor row |
| candidate | 候选 | muted wash chip | factor row |

Status marks are icons, not buttons. Words live in `aria-label` and `title`. Do not encode status with color alone. Tape uses a waveform: real tape slightly stronger, disconnected quieter.

### Dialog (kill)

Glass sheet on a foam scrim. `role="alertdialog"`. Confirm is pepper, on the right. Esc / 取消 / backdrop closes without POSTing.

### Dialog (self-improve)

Same glass sheet + foam scrim as kill. `role="dialog"` `#self-improve-dialog`. Title 「唤醒递归自我改进」. This round is the **whole agent** (`mode: global`), not one asteroid. Inventory (能力 / 数据源 / 工具 / 缺口), resource quote (时间 / 轮次 / token / 预估研究 / 预估回测), requested scopes as a list. Cadence strip `.self-improve-cadence` lives in the control footer (always visible): switch `#self-improve-schedule` 「按间隔报备」 + capsule `#self-improve-interval` (1 小时 / 6 小时 / 24 小时 / 7 天). Not a settings page. Optional `#self-improve-standing` 「已授权范围内定时开工」. Intervene: `#self-improve-pause` / `#self-improve-stop`. Informed: `#self-improve-informed` always opens the briefing. Pending horses `#self-improve-horses` — human grant only. Absolute gates copy is static: 永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。 `#self-improve-live` stays **unchecked + disabled** — not a live-enable control. Primary 「准许开工」 `#self-improve-grant` is creek-700 (not pepper). Ghost 「取消」. After a stage, compact `#self-improve-briefing` (or clone `#self-improve-briefing-card` into the thread). Never POST `/v1/research` from this sheet. Never label the loop RSI. Never draw Grok Bot here or on the asteroid sheet.

### Charts (RSI)

Oscillator 0–100 per 资产线. Labels 超卖 / 中性 / 超买 required. Recursive Self-Improvement is never a ring or a sparkline. `#pulse-context` is conversation capacity (used/budget), never an RSI oscillator and never the outer loop.

---

## Motion

- Pulse ↔ Spinning: View Transitions on `agent-surface` (420ms spring). Fallback: 280ms opacity if API missing.
- Empty Pulse → first message: composer docks (same named element).
- Thinking pulsar: orb core still; lighthouse beam 1.8s `--ease-liquid`. Not a spinner ring. Thread wait is a **「思考中 / 执行中 / 已停住」 disclosure** with progress/stall/fail rows inside, not an orb alone and not a dashboard bar.
- Expand/collapse: 180ms chevron; instant if reduced motion. `details.thinking` collapsed by default (wait and after reply).
- `prefers-reduced-motion: reduce` → no VT, no orb breathe, pulsar beams freeze (star stays), RSI needle sits at last. `#pulse-context` never spins; value changes snap.
- `prefers-reduced-transparency: reduce` → glass becomes opaque `--color-surface`; ignore blur. `#pulse-context` track/arc become solid creek, not a filled disc.
- Animate at most the morph + the orb. Do not stagger the board.

---

## Anti-patterns

- ❌ Dark gold terminal, OLED indigo, purple AI nebula, stagnant pool teal
- ❌ Flat frosted rectangles; glass intensity as a user setting
- ❌ Sticky chrome covering the first column title
- ❌ Sticky opaque `#asteroid-actions` covering freeze book rows; adding `#asteroid-mine` / 针对挖掘 / 重新对照 to the sheet footer
- ❌ Sleeve badge on every book row next to the buy/sell mark
- ❌ Independent `max-content` book tables that drift 标的 / 股数 / 成本 columns
- ❌ Combined P&L used as a trading number
- ❌ LIVE 开启 as a success chip; any control that enables live
- ❌ Labeling Recursive Self-Improvement as “RSI”; hanging the outer loop on one asteroid; drawing Grok Bot on the product surface
- ❌ Checking `#self-improve-live` or treating 准许开工 as 开启主网
- ❌ A Spinning module titled RSI for the outer loop; the loop is a quiet `#self-improve-status` line
- ❌ “sleeve” in Chinese sentences; 纸交易 left in the UI
- ❌ Emoji as icons; procedural rocks or candy CSS spheres as 小行星; painting the photograph with sleeve color
- ❌ Sleeve copy on asteroid cards; title ellipsis; unequal card sizes; rectangular planet thumbs
- ❌ Fake iPhone chrome
- ❌ Guaranteed-profit or “智能理财” copy
- ❌ Order ticket on Spinning
- ❌ Backtest report as a Bloomberg table / module grid / blended-sleeve P&L
- ❌ Sliding thumb on 策略风格; mix planet drawn as a blended book across sleeves
- ❌ Hard-cut mode switch when motion is allowed
- ❌ Generic CSS spinner, bouncing dots, 「发送中…」 or 「思考中」 as the wait
- ❌ Coaching as composer chrome (pin / retire / kind filters); `#pulse-memory*` required hooks
- ❌ Drawing `#pulse-context` as an RSI track, a pepper/OLED pie, a button, or a Spinning module card
- ❌ Quote-stream dialog, 「开始订阅」 chip, asteroid-sheet quote switch, or live-green / pepper “on” lamp
- ❌ Waiting as an orb with no clickable 「思考」
- ❌ Pepper abort (abort is not kill)
- ❌ JSON dump / tool-list `ol` for 思考; body is readable prose
- ❌ Invisible focus, missing `cursor: pointer`, hit targets &lt; 44px
- ❌ Pirated Netflix Sans / SF font files

---

## Pre-delivery checklist

- [ ] Pulse wait = small rotating pulsar + clickable collapsed 「思考中/执行中/已停住」 + progress/stall/fail rows + 中止 + 改; no module grid / no dashboard progress bar
- [ ] Pulse has **no** module grid / market columns / tables / chips / subtitle / placeholder
- [ ] Pulse greeting orb ≠ asteroid photos (creek glass sphere vs circle-cropped planet)
- [ ] Pulse empty: orb + composer still centered; sessions overlay only 新对话; composer chrome = `#pulse-model` + `#pulse-context` + `#pulse-self-improve` + `#pulse-quote-stream`; `#pulse-goal` hidden until session goal; circle is `role="meter"` `tabindex="-1"`; no coaching panel; wake and quote stream are composer chrome, not a dashboard; quote stream has no dialog
- [ ] Pulse goal strip: proposed/start_ready shows 准许+清除; need_start (blind replay) shows start chips only +清除; running shows summary+暂停+清除; paused shows 继续+清除; done/none hidden; 准许 never means live; replay chips = 冻结点 / 自选日起 / 蒙眼重放到现在; thinking still owns progress/stall/fail
- [ ] Self-improve dialog: whole-agent quote + scopes + cadence strip (not a settings page) + pending horses + 永不赋予：改停机和限额…; live checkbox unchecked; 准许开工 / 取消 / 暂停定时 / 停这一轮 / 看简报; briefing always openable
- [ ] Spinning `#self-improve-status` in 因子挖掘与自迭代; not a new module; stages 尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看 with words, not color-only
- [ ] Asteroid sheet actions: 钉到脉冲 · 保存 only. No `#asteroid-mine`, no 重新对照, no `#asteroid-grokbot`
- [ ] Pulse empty: equal-size asteroid cards only if `overview.asteroids.length`; else orb + composer
- [ ] Asteroid cards equal size; sleeve = top-right badge only; title scrolls, no ellipsis
- [ ] Spinning click expands a highlighted large card (same planet, stronger bulge + 假设 / 策略 / 挖掘 / 复盘); reduced motion keeps the bulge still; empty stays 草案; page still scrolls
- [ ] Spinning shows 行情 `#mod-tape` (not a blended P&L) + backtest on the asteroid sheet; first-column title is not covered
- [ ] Factor rows start collapsed; market + 模拟实盘 expand on click
- [ ] Mode switch morphs; persists `pulsar.ui.mode`; honors `?mode=`
- [ ] Currency toggle in chrome; persists `pulsar.ui.currency`; no glass toggle
- [ ] Heavy convex glass; reduced-transparency / reduced-motion honored
- [ ] Header is one row (Pulsar + mode). Status icons and $ / ¥ share one cluster under it in both modes. Icons do not enable live or trip kill.
- [ ] On-screen RSI = Relative Strength Index; 递归自我改进 spelled out
- [ ] Three books structurally separate; 分账合计 is labeled display-only
- [ ] Kill confirm before trip; no live-enable control
- [ ] Chinese copy; 模拟实盘 not 纸交易; 资产线 not “sleeve”
- [ ] Contrast ≥ 4.5:1; focus visible; hit targets ≥ 44px
- [ ] Creek-blue, not teal; desktop spacious Pulse; ~900px stacks Spinning
