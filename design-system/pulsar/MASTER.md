# Design System Master File

> **LOGIC:** When building a specific page, first check `design-system/pulsar/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file.
> If not, strictly follow the rules below.

---

**Project:** Pulsar
**Generated:** 2026-10-22
**Refined:** 2026-12-10漏斗已准许（尘埃云闸门：准许进目录 → 展开层回测判定，复用审视层回测组件、不另做图 → 人确认升小行星 → 棋盘；须说得清的回测或族内赛季结论；未回测不占棋盘；上棋盘≠自动冻住；赛季只在脉冲/递归自我改进发动，尘埃云只读简报+「去脉冲开赛」；行情去掉按因子出票与 `tape.picks`，眉题改为「关注」 → `interaction.md` §14） · 2026-12-10尘埃云已准许 (**主屏立刻改名**「尘埃云」+ 副标题「目录因子」；自转=工作台、人手导入；一句话/链接→脉冲；行内升小行星+两边确认同态；链接失败须补齐才准许；冠军页头+对照：{名} → `interaction.md` §14 · `pages/spinning.md`) · 2026-12-09数据后台运维整页 (**入口** 自转顶栏 `#chrome-datawarehouse`「数据后台」不占棋盘格；`#page-datawarehouse` 只读四块 membership/coverage/gaps/side；脉冲不挂整页；缺口=日志尾巴+overlay 状态；禁一键拉九千/开主网 → `interaction.md` §13h · `pages/spinning.md`) · 2026-12-09数仓界面 (**藏** `#mod-mining-universe`「挖因子宇宙」；能力名 **历史成员表**；脉冲只读 `#pulse-membership` / `#fact-membership`；`#mod-tape` 标题锁 **行情** 废「选股宇宙」；**trial_run 不进界面** → `docs/design/interaction.md` §13 · `pages/spinning.md` · `pages/pulse.md`) · 2026-12-09关闭小叉 (**#8** 审视 `#asteroid-close` 可见 ✕ · aria「关闭」· 外框右上 inset **6–8** · 视觉 **20–24** / 热区 ≥**44** · 轻玻璃发丝 · 不进 body 不挤正文 → `docs/design/visual.md` §关闭控件；对照 `_preview-rim-groove.html`) · 2026-12-09浮层半高·溪色渐进·水波 (**#10** 浮层视觉 22/热区≥44 · 标题9/正文11/钮12 · pad 5×8 · 圆角12 · **#1/#2** 同族 alpha 阶梯禁死白死蓝硬切 · **#3** 日光+克制水波焦散略强一档 → `docs/design/visual.md`；对照 `previews/方案甲-浮层半高水波.jpg` + `_preview-rim-groove.html`) · 2026-12-09滑条·全点顶栏·日光 (**#9** 卡内滑条贴缘 thumb 2/hover≤3 · **#6/#10** 状态全点+轻玻璃浮层禁常驻$/¥滑块 · **#3** 左上极淡日光黄；对照 `previews/方案甲-滑条状态日光.jpg`) · 2026-12-09选中发亮发丝+轻凸起 + 框内落点 (**#7** 选中=透+虚光+发亮发丝78%+外晕20–22px/12–11%+translateY(-1px)+短外影；禁粗色实线 · **#8** 审视层 pad 16–20 / 关闭叉 inset 6–8 · 底栏 ≥12–16 / 禁横滑救命；对照 `previews/方案甲-选中无实线虚光.jpg`) · 2026-12-09选中虚光加码 (虚光+5%/外晕+10% 档保留为虚光基底) · 2026-12-08玻璃水晕微调 (**不可回退清单** → `docs/design/visual.md` 顶部；对照 `previews/方案甲-定稿-玻璃水晕微调.jpg`；玻璃再透一档 · 水晕加回但仍淡于满强度；禁止再漂实心白卡) · 2026-12-08玻璃透视锁定 · 2026-12-08晚再拧 (球缘 **无描边** 仅贴边软影 ≤2px；主 tab=凹槽滑动拇指) · 2026-12-08晚 (底板渐变+模块轻玻璃) · 2026-12-08 (人选定主推 **方案甲**：扁顶栏+加宽主 tab；旧色圈作废。**已否决厚重浓玻璃**) · 2026-12-07晚 (否决厚重高光外影 → 轻量透亮) · 2026-12-07 (双面、脉冲极空、浅溪日光) · 2026-12-05 (Pulse `#pulse-goal` + blind-replay)
**Category:** Light, fresh agent OS — not a marketing site, not a Bloomberg terminal
**Design Dials:** Pulse density 2/10 (spacious) · Spinning density 5/10 (medium) · Variance 3/10 · Motion 6/10 (spring morph)
**Canonical CSS:** `docs/design/visual.md` + `src/pulsar/api/static/index.html` `:root`
**Canonical IA:** `docs/design/interaction.md`

`ui-ux-pro-max --design-system` suggested Enterprise Gateway, Inter, night-indigo + dream-violet, and OLED dark. **All rejected.** Persist was not `--force`d over this file.

Color search (Water / Weather / Travel sky) suggested `#0284C7` / `#0EA5E9` / `#F0F9FF`. **Kept the sky-water family**, shifted off stagnant lagoon teal `#2BB8C4` / `#EAF7F6`. Bell pepper stays.

Typography search confirmed Plus Jakarta Sans. Paired with Noto Sans SC (legal Netflix-adjacent CJK). Do not pirate Netflix Sans.

Kept from search (verified):

- **Style:** Liquid Glass **light/clear** after 2026-12-07 veto — chrome **and** Spinning modules / strategy cards (restrained aerogel, not heavy convex frost).
- **Spacing grammar:** Minimalism / Swiss — white space, one accent family, grid.
- **UX:** empty states with a next action; confirmation before kill; `?mode=` deep link; chips as real buttons with `aria-pressed`; `prefers-reduced-motion`; visible focus; contrast ≥ 4.5:1; sticky chrome must not obscure content (`scroll-padding-top` + spacer).
- **Not used:** glassmorphism-as-wallpaper, purple SaaS, gold-on-black terminal, Inter, glass intensity toggle, teal pool water.

---

## Non-negotiable product rules

1. **Two modes, one product.** Default **脉冲 Pulse**: the viewport is the agent. **自转 Spinning**: a traditional app canvas of draft modules. Switch is a glass control. Persist `localStorage` key `pulsar.ui.mode`. Honor `?mode=pulse|spinning`.
2. **Pulse is empty.** No dashboard, no tables, no market columns, no module grid. Facts and actions go through the agent. Chips are suggestions, not a second toolbar.
3. **Glass is light and clear, and not a setting.** Chrome (composer, mode switch, header, dialog) **plus** each Spinning module and strategy card — low fill, moderate blur, hairline, weak/no outer shadow. **Not** a frosted brick; not opaque pith bricks. Honor `prefers-reduced-transparency` / `prefers-reduced-motion`. No 「玻璃 浓/淡」 control. No `pulsar.ui.glass`.
4. **Chrome must not cover content.** Flat Plan-A header: height target 48–52px, measure `--chrome-offset` (~52). Spacer + `scroll-padding-top` + `--chrome-gap` 16px keep first module fully visible. Hit targets ≥ 44px. Status = **all micro dots** in the header row (方案甲) — kill / pause / tape / currency / key alike; **no** persistent `$ / ¥` slider mixed with dots. Hover or click (touch: press only) opens a **half-height light-glass** popover (visual ~22px row/buttons, type 9/11/12, pad 5×8; **hit still ≥44** via transparent enlarge; chrome fill 0.20–0.30). Do not restore a full-width heavy status island under the header.
5. **Paper-first, labeled 模拟实盘.** Default chrome is LIVE 关闭. Never draw a live-enable control. Chat **cannot** turn live on. UI copy: 纸交易 → 模拟实盘. If status moves into 设置, 主网 is **readout only** (关闭), never a switch that opens live.
6. **Kill is always honest.** Live / kill / tape remain visible somehow (micro dots in header, settings rows, or on-demand capsule)—honest, not hidden forever. Kill is an audit event; confirm before trip.
7. **Three books, never blended as a trading number.** User-facing: **资产线** or **市场**, never “three sleeves” in Chinese. IDs `crypto_spot` / `us_equity` / `us_future` stay muted mono. Optional sum only as **分账合计**, labeled as display-only.
8. **RSI on screen = Relative Strength Index only.** **Recursive Self-Improvement / 递归自我改进** is always spelled out. Never label that loop “RSI”.
9. **Not financial advice.** No guaranteed-profit chrome, no purple-AI-SaaS, no emoji-as-icon, no “稳赚 / 一键实盘”.
10. User-facing copy: **Simplified Chinese**. Token names and IDs: English. Mode labels show both scripts once: **脉冲 Pulse** / **自转 Spinning**.
11. **Currency.** Default USD. USD ↔ CNY lives in the **currency micro-dot’s light-glass popover** (not a persistent header slider). Persist `localStorage` key `pulsar.ui.currency`. Read `overview.fx.usd_cny`. Missing fx → still switch the glyph, label **汇率待接**.
12. Do not fake an iPhone status bar or home indicator. This is a web agent OS that *learns* Apple.
13. **小行星 is a named strategy pack** (hypothesis + strategy + mining + replay). Code token `asteroid`. It is **not** the Pulse greeting orb. Greeting orb = 88px pale creek glass sphere, unnamed, not selectable. Asteroid = a real planet photograph, circle-cropped, one stable image per id (hash-ranked so the 24 packs are not clones), **equal-size cards** in Pulse row and Spinning belt, sleeve **icon badge top-right only** (no market words on the card). Title is one scrolling line, never ellipsis. Seed names drop the sleeve suffix when they match `default_name` or `· BTC 现货|美股|美股期货`. Seed planets stay **1:1 factors** (own factor locked). Mix planets (`ast_mix_*`, `mix: true`) are extra same-sleeve cards — never a merged book across sleeves (D007). Optional quiet **组合** chip shares the status row, still 140×168. Spinning click **expands into a highlighted large card** with the same photo, larger, and a stronger bulge (shadow, rim light, highlight); close returns to the equal grid. **Selected / open = 透 + 虚光 + 发亮发丝 + 轻凸起** — clearer fill + inset glow + bright near-white hairline (**78%**, 0.5px) + outer halo (**20–22px / 12–11%**) + `translateY(-1px)` + short drop; **never** thick colored solid rim / 2px blue ring. Locked in `docs/design/visual.md` §选中态. **Inspect / nested cards must fit in-frame** (pad 16–20, close/actions inset ≥12, body vertical scroll only, tabs may wrap — never horizontal-scroll rescue); see §框内完整落点 / checklist **#8**. Reduced motion drops zoom and tilt; the lift stays as a still frame. Pulse empty state shows the card row only when `overview.asteroids` has items. Persist selected target `localStorage` key `pulsar.ui.asteroid`. Optional `?asteroid=`.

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
| Thick glass / fill ≥0.7 / blur 48 | Light glass on chrome **and** modules/cards (fill 0.20–0.50 by tier) | 人要透亮；否决厚砖，也否决「只给 chrome、内容实心」 |
| User glass 浓/淡 / 浓玻璃口号 | Always light-clear `--glass-tint` (~0.26) | Glass is not a setting; veto heavy specular/shadow |
| Density 9 dashboard | Pulse 2 / Spinning 5 | Two modes, two densities |
| Card hover translateY | Border / fill shift only on hover | No layout-shifting hover; **selected `is-open` may use `translateY(-1px)`** (locked lift, not hover) |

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
| `--radius-sheet` | `28px` | Composer / large modules |
| `--radius-card` | `24px` | Content modules |
| `--asteroid-card-radius` | `20px` | Equal strategy cards |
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
| `--asteroid-card-radius` | 20px | Card corner |
| `--asteroid-card-pad` | 12px | Card inner pad |
| `--asteroid-rim-glow` | **≤2px** soft edge | Photo-sphere **no colored stroke** — volume from flush soft shadow + inset highlight only |
| `--asteroid-badge` / `--asteroid-dot` | 22px / 8px | Top-right sleeve mark |
| `--module-pad` | 20px | Spinning module inner pad |
| `--module-fill` / `--card-fill` | glass 0.34–0.46 / 0.38–0.50 · blur 16–22 / 14–20 | Light glass on modules & cards (chrome still clearer; one notch clearer than 透视锁定) |
| `--page-bg` | layered radial + 158° linear + soft caustic ripples | Near-white → creek-50 → `#D4EAF8`; caustic/halo **~20–28% quieter than 渐变玻璃球缘 full baseline** + **top-left soft sunshaft** + **restrained water caustic** (one notch stronger than 滑条状态日光; not realist waves; not leafy green) |
| `--chrome-height` / `--chrome-offset` | 50 / ~52 | Flat Plan-A bar |
| `--chrome-tab-min` | 120px | Mode tab min hit width; track hit ≥44 |
| `--duration-thumb` | 250ms (220–280) | Groove thumb slide; reduced-motion = instant |
| `--chrome-dot` / `--chrome-dot-gap` | 6px / 4px | Header status micro-dots (all status = dots) |
| `--pop-visual-h` / pad / type | 22 / 5×8 / 9·11·12 | Half-height status popover; hit ≥44 via transparent enlarge |
| `--scroll-thumb` / `--scroll-thumb-hover` | 2px / ≤3px | In-card scrollbar; flush to inner edge; content gutter 10–12 |
| `--scroll-track-inset-y` | 8–12px | Track vertical inset — not full-height |
| `--pulse-context-size` | 22px / 16px spin | Visible glyph; hit stays 44px |
| `--pulse-context-pct` | 0–100 | used/budget fill for `#pulse-context` |
| `--asteroid-size-card` | 80px | Planet photograph on equal cards |
| `--asteroid-size-hero` | 176px | Expanded planet photograph |
| `--asteroid-size-token` | 22px | Composer target token |
| `--planet-void` | `#05080c` | Circle matte behind the photograph (must not read as a wide well) |
| `--color-cta` | `--creek-700` | Send |
| `--color-on-cta` | `--caustic` | Text on Send |
| `--color-destructive` | `--pepper-600` | Kill confirm fill |
| `--color-destructive-text` | `--pepper-700` | Kill copy on foam |
| `--color-live-off` | `--creek-700` | Honest default |
| `--color-live-on` | `--pepper-500` | Warning, never celebration |
| `--color-pnl-up` | `--creek-800` | Signed P&L only |
| `--color-pnl-down` | `--pepper-700` | Signed P&L only |
| `--glass-tint` | `rgba(238,247,255,0.26)` | Light-clear chrome (**已否决厚重浓玻璃**；勿回 0.82) |
| `--glass-clear` | `rgba(220,240,255,0.20)` | Lighter chrome spare; no UI toggle |
| `--sleeve-crypto` | `--creek-500` | `crypto_spot` |
| `--sleeve-equity` | `--sunshaft-400` | `us_equity` |
| `--sleeve-future` | `--stone-600` | `us_future` |

### Layer 3 — Component

See `docs/design/visual.md`. Composer, mode switch, pills, dialog, board cards, RSI track, currency switch, expandable rows, planet photograph / equal card / expanded sheet, **策略簇** (`#sec-strategy`: static 保守/激进 capsule, tabular SL/TP, `.leg-chip`, ghost 组成新行星), **回测报告** (`#sec-backtest`: meta line, 200px four-series chart, stats dl, same-sleeve universe rows, compact trades; creek paper, not a blotter), **递归自我改进** (`#pulse-self-improve` glass peer; `#self-improve-dialog` same sheet as kill; `#self-improve-status` quiet Spinning line), **实时行情** (`#pulse-quote-stream` glass peer beside wake; one-click toggle, Pulse only), **上下文容量** (`#pulse-context` creek stroke ring, `role="meter"`, not RSI). `--chrome-offset` is measured live from the sticky header. `--asteroid-card-w/h` lock equal cells; `--asteroid-size-card/hero/token` size the three photograph scales.

---

## Typography

- **UI / Chinese copy:** Plus Jakarta Sans + Noto Sans SC, 400 / 500 / 600 / 700
- **Wordmark Pulsar:** 700, 17px, tracking `0.02em`
- **Module title:** 700, 17px
- **Card title:** 600, 14px
- **Captions / module blurb:** 400, 13px / 1.4, muted creek-800
- **Draft chip:** 12px capsule muted
- **Mode tabs:** 14–15px, 600–700; min width 120px
- **IDs, RSI, equity, timestamps, factor codes:** tabular-nums, 600
- **Pulse scale (density 2):** 13 caption · 15 body · 17 composer input · 22 hello
- **Spinning scale (density 5):** 12 draft · 13 caption · 14 card/factor · 15 body · 17 module title
- Do not load Inter, IBM Plex, pirated SF, or Netflix Sans files

---

## Module · card · chrome (numeric lock · 2026-12-08晚再拧)

Canonical detail: `docs/design/visual.md` §「模块 · 卡片 · 顶栏」. Conflicts → this table + Plan-A preview win; **已否决厚重浓玻璃** · **作废离球有缝色圈**.

| Surface | Size / pad / radius | Fill | Edge / shadow | Type |
| --- | --- | --- | --- | --- |
| Page bg | full viewport | layered gradient (near-white → `#EEF6FF` → `#D4EAF8`) | caustic/halo **~20–28% quieter than full baseline** | — |
| Header (甲) | H 48–52 · tab min 120 · hit ≥44 · **all** dots 6/gap 4 · light-glass popover | glass 0.20–0.30 · blur ≤28 | **inset groove track** + sliding white thumb; no persistent $/¥ slider | Pulsar 17/700 · tabs 14–15 |
| In-card scroll | thumb 2 / hover ≤3 · edge flush · gutter 10–12 · track inset-y 8–12 | — | transparent track; no wide white gutter | — |
| Module (小行星…) | pad 20 · radius 24–28 · gutter 16 under chrome | glass **0.34–0.46** · blur **16–22** | hairline clearer · near-zero shadow | title 17/700 · draft 12 · blurb 13/1.4 |
| Strategy card | **140×168** · pad 12 · radius 20 | glass **0.38–0.50** · blur **14–20** | hairline clearer · near-zero | title 14/600 |
| Photo sphere | Ø 80 (hero 176) | real photo + void matte | **no stroke** · soft rim shadow ≤2px + inset highlight | — |
| Sleeve mark | top-right inset 8 · badge 22 or dot 8 | sleeve token color | — | no market words on card |

**方案甲不可回退清单**（每次出预览前自检）：`docs/design/visual.md` 顶部。未点名否定的项禁止默默删掉——尤其是模块/策略卡透视玻璃。

Preview: `design-system/pulsar/previews/方案甲-滑条状态日光.jpg`（主：贴缘细滑条 + 全点顶栏浮层 + 日光底板；自 `_preview-rim-groove.html` 导出）· 选中对照 `方案甲-选中无实线虚光.jpg` · 前推 `方案甲-定稿-玻璃水晕微调.jpg` · 前锁 `方案甲-定稿-玻璃透视锁定.jpg`。透视/活力对照：`方案甲-定稿-色圈收窄.jpg` · `方案甲-定稿-渐变玻璃球缘.jpg`。

---

## Surfaces

### Pulse（脉冲）— default

The entire viewport is the agent.

- Floating glass chrome: one row, wordmark + **脉冲 Pulse / 自转 Spinning** + **all status as micro-dots** (currency included). Hover/click → light-glass popover. No disclaimer. No persistent `$ / ¥` slider. Not a dashboard header.
- Centered glass composer (pale greeting orb + field) when the thread is empty. No subtitle, no chips, no input placeholder. After the first message, the composer **docks** to the bottom with a spring morph.
- Composer chrome (not a second toolbar, not a settings page): one quiet creek-glass row — `#pulse-model` Grok / DeepSeek / 兼容 / 本地规则, `#pulse-context` creek stroke ring (`role="meter"`, used/budget, `data-pressure` ok/tight/full), `#pulse-self-improve` 「唤醒递归自我改进」, `#pulse-quote-stream` 「实时行情」 / 「已订阅」, and optional `#pulse-membership` 「成员表」 (Pulse only, ≥44px glass peers; wake keeps `margin-left: auto`, quote then membership to its right). The ring is a required hook, not a button, not a settings page, not an RSI track. Switching model, reading capacity, waking the outer loop, toggling quotes, or asking membership does **not** open live. Quote stream is a one-click toggle (no dialog): watchlist only, short cache only; research / 对照 / 续日线 do not call it. `#pulse-membership` is read-only ask (覆盖 / as_of / 缺口尾巴) → reply + optional `#fact-membership`; never backfill ~9000, never change kill/limits, never dump roster into 关注. Coaching is harvested from conversation (positive experience + debugging) into the system prompt. Do **not** ship `#pulse-memory` / `#pulse-memory-filters` / `#pulse-memory-list` / `#pulse-memory-note`. Keep `#pulse-session-search`.
- Session goal strip `#pulse-goal` (Pulse only, inside the composer glass, below chrome): title + one-line summary + state actions **准许 / 继续 / 暂停 / 清除**. `data-state` `proposed` → 准许+清除；`running` → summary+暂停+清除；`paused` → last summary+继续+清除；`done` / none → hidden. 「准许」means session long-run open/continue only — never live. Detail progress / stall / fail stays in `#thinking-row`. Not a dashboard, not a progress track.
- Sessions `#pulse-sessions`: overlay 44px 「新对话」 (`#pulse-session-new`). History list is a fold, not a sidebar dashboard. When open, `#pulse-session-search` filters titles/summaries. Empty Pulse stays centered — the rail does not steal the composer.
- If `overview.asteroids` has items, a **quiet row of equal-size named asteroid cards** sits under the greeting. Tap to target that strategy in chat (`aria-pressed`). Empty / missing array: show nothing extra.
- Conversation is the only information surface. Research, why-not-promoted, risk, kill, paper, harness arrive as replies or compact **in-thread** glass fact cards.
- LIVE / 停机 / 行情 / 币种 = micro-dots with light-glass popovers. Not order controls; cannot enable live from a dot.
- Switching to Spinning is the only app-like escape hatch.

### Spinning（自转）

A traditional app / web canvas. Modules are **drafts** (`草案`) — honest empty states, not fake brokers. **Must scroll.** Chrome spacer keeps the first column title clear. Modules & strategy cards = **light glass** (fill 0.34–0.50, moderate blur, clearer hairline — not heavy frost, not opaque pith). Page = creek foam gradient (near-white → `#EEF6FF` → `#E2F0FB`) with caustic ~20–28% quieter than full.

0. **小行星** — strategy packs a person has confirmed up from 尘埃云. Untested ideas do not occupy the board. Being on the board does not freeze trading. Equal **140×168** cards (radius 20, pad 12); circle-cropped photo Ø80 with **no colored stroke** — flush soft rim shadow ≤2px + inset highlight only; sleeve badge/dot top-right inset 8. Click expands a highlighted large card (假设 / 策略 / **回测** / 挖掘 / 复盘); **selected/open = 透+虚光+发亮发丝+轻凸起** (never thick colored solid rim) — see `visual.md` §选中态; sheet must **fit in-frame** (pad 16–20; close = corner ✕ inset 6–8 / hit ≥44; actions ≥12–16; no horizontal-scroll rescue) — §框内完整落点 / §关闭控件. Backtest `#sec-backtest` is a per-asteroid walk-forward **report** on the sheet: `#backtest-meta` · four-series chart vs 现任冠军 / 买入持有 / 现金 · `#backtest-stats` · same-sleeve `#backtest-universe` · `#backtest-trades`. Button `#asteroid-backtest` 「回测」 stays on the sheet — never POST `/v1/research`, never live, never the paper book. Synthetic tape copy is **合成**. Sheet backtest is the dossier of the same renderer the dust expand uses (`.dust-backtest`); do not draw a second chart. An empty board uses the §14 sentence, not three draft planets. Mix cards may show a quiet 组合 chip.
1. **尘埃云**（subtitle **目录因子**）— **已准许.** Manual import on Spinning (`#dust-import`). Gate: 准许进目录 → inline backtest vs 现任冠军 → human confirm「升为小行星」→ board. Backtest reuses the asteroid-sheet renderer inside `.dust-backtest` (no second chart, no cloned global ids). Promote needs a readable backtest **or** a readable family-season line, plus confirm on the issuing surface; states must match. Family season still starts on Pulse or **递归自我改进**; this module only refreshes `#dust-season-brief` and may show ghost「去脉冲开赛」. Header **现任冠军** and「对照：{名}」stay. Outer loop stays quiet `#self-improve-status` beside the module, never labeled RSI. See `interaction.md` §14.
2. **模拟实盘与复盘自进化** — click-to-expand paper book. Two sandboxes: first pulls 币安公开 K 线 / 盈透 TWS (no orders); second is freeze-then-new-K live-like fills (delay, slippage, commission). Freeze 复盘 / 冻住小面板 headline + board 「对照」 PnL = **post-cutoff only** (carry at freeze, then post-freeze fills to now) — never whole-book「含冻住前」. Post-freeze fills group by ticker, **first open collapsed**; `button.book-group-head.book-group-toggle` + visible `.book-group-chevron`; **click-only** toggle (`aria-expanded` follows click; no hover/mouseleave collapse). Within the same sheet / sandbox-panel session, remember opened groups in a memory `Set` (key e.g. `freeze_id|symbol`, peer to `expandedFactors` / `expandedFreezes`); overview poll redraw must keep them open until the person collapses, closes the panel, switches asteroid, or full-page reloads. Group head also shows that ticker’s post-cutoff `.book-group-pnl` from `fills_by_symbol[].net_pnl`. Same in 复盘 and Spinning freeze panel. Chat has no order ticket. No live. Harness rollback ≠ fill rollback.
3. **行情** `#mod-tape` — 标题锁 **行情**（禁止「选股宇宙」）。**已准许：** markets `#tape-markets` + watchlist `#tape-watchlist` + movers `#tape-movers` when needed. Kicker **关注**（not 关注 · 出票）. Do not render `tape.picks` or 「按因子出票」. Sentiment block stays. Three 资产线 stay separate. Screening stays in backtest and the paper book, not on this board.
4. **个人资产纵览** — per-line cash/equity; optional **分账合计** labeled 仅展示，不是交易数字.
5. **小 Pulse 窗** — compact composer that expands back to Pulse (shared-element morph). Keep `#pulse-context` as a smaller creek stroke ring in the same chrome row. Hide `#pulse-membership` with wake/quote. Do not split capacity into a board module.

**Forbidden board module:** `#mod-mining-universe` / 「挖因子宇宙」— remove from Spinning. Capability name **历史成员表** is backend/tooling + Pulse read-only Q&A only (`interaction.md` §13). Ops surface is **数据后台** `#page-datawarehouse` via Spinning chrome `#chrome-datawarehouse` — not a board module (`§13h`). **`trial_run` never appears in UI.**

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
| segmented | Mode switch, 策略风格；币种在浮层内 | Mode: glass groove + sliding thumb. Currency: two keys inside light-glass popover (not a persistent header slider). Strategy style is a **static** two-button capsule — pressed fill, no extra thumb motion |
| status dot | Header LIVE / kill / tape / currency / key | 6px · gap 4 · hit ≥44; hover preview / click lock (touch: press only); **one popover at a time** (mutex); read-only popovers **shared height**; **every dot incl. key** must hover-preview; popover = chrome light glass · visual.md #10 |
| expandable row | Factor / market / paper | min-height 44px, `aria-expanded` |
| book group toggle | Post-freeze fills by ticker | `button.book-group-head.book-group-toggle`; visible `.book-group-chevron`; click-only `aria-expanded`; first open collapsed; session `Set` (`freeze_id|symbol`) survives overview redraw; clear on panel close / switch asteroid / full reload; group `.book-group-pnl` from `fills_by_symbol[].net_pnl`; never hover-open / mouseleave-close |
| thinking | Pulse wait + long-task visibility | `html.is-thinking` + `#composer.is-thinking`. Thread `details.thinking#thinking-row` (small `.pulse-spin` + `.thinking-label` + chevron). `data-phase`: thinking→「思考中」 / running|stalled→「执行中」 / failed→「已停住」 / done→「思考」. Body one timeline: thought · `.thinking-tool` · `.thinking-progress` · `.thinking-stall` · `.thinking-fail`. Default collapsed; first content opens; stall/fail force-open once. After success: fold inside `.bot` collapsed; after fail: stay open with 「已停住」. No dashboard progress bar |
| disabled | Busy | Send fades to 0.45 only when actually disabled at rest |

Hover: fill/border only, 180ms. Focus: 2px creek ring, 2px offset. No translateY.

### Pills (status, not nav)

| State | Label | Color | Where |
| --- | --- | --- | --- |
| live off | 微点 · 主网交易关闭 | quiet abyss | header dots → light-glass popover |
| live on | 同一微点 · 主网交易开启 | pepper | same |
| kill armed | 微点 · 停机待命 | quiet abyss | same |
| kill tripped | 微点 · 已停机 · {reason} | pepper + banner | same + `role=alert` |
| currency | 微点 · USD/CNY | quiet abyss | popover switch; no header slider |
| sim | 模拟实盘 | creek wash chip | 模拟实盘模块 / 已冻住的策略包。尘埃云未升的行不用这枚芯片冒充已冻住 |
| rejected | 拒绝 | pepper wash chip | 尘埃云行或复盘，必须带文字 |
| promote pending | 升为小行星待确认 | muted wash + weight, not color-only | 只在尘埃云行；不是棋盘卡 |
| promoted | 已升为小行星 | quiet chip | 确认之后的尘埃云行 |

Status marks are **dots** (not a mixed icon+slider strip). Interactive dots (currency) open a light-glass popover; readout dots explain state only — cannot enable live or trip kill from the chrome. Words live in the popover, `aria-label`, and `title`. Do not encode status with color alone. Tape / kill / live use quiet vs pepper fill on the same 6px dot language.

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
- ❌ Freeze 复盘 / 棋盘「对照」用整段「权益−起始、含冻住前」当标题；短句写「从第一笔算到现在」
- ❌ Post-freeze fill groups expanded on first open; wiping open groups on overview redraw; or a new PnL dashboard card for freeze replay
- ❌ LIVE 开启 as a success chip; any control that enables live
- ❌ Labeling Recursive Self-Improvement as “RSI”; hanging the outer loop on one asteroid; drawing Grok Bot on the product surface
- ❌ Checking `#self-improve-live` or treating 准许开工 as 开启主网
- ❌ A Spinning module titled RSI for the outer loop; the loop is a quiet `#self-improve-status` line
- ❌ “sleeve” in Chinese sentences; 纸交易 left in the UI
- ❌ Emoji as icons; procedural rocks or candy CSS spheres as 小行星; painting the photograph with sleeve color
- ❌ Colored stroke / hard rim line / detached ring / orbital gap around the photo sphere (rim = soft shadow ≤2px only, no stroke)
- ❌ Mode switch as two independent jumping pills (must be **inset groove + one sliding thumb**)
- ❌ Heavy glass fill ≥0.7 or blur 48; opaque pith bricks on modules/cards (must stay light glass)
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
- ❌ Spinning board module `#mod-mining-universe` / 「挖因子宇宙」exhibition; historical membership as a main-board module
- ❌ UI copy 「选股宇宙」「关注 · 出票」「按因子出票」; rendering `tape.picks`; a second backtest chart; 「还不会进回测」; untested asteroids occupying the board; dust one-click 「导入并开赛」; `trial_run` paths on any surface
- ❌ Membership entry that one-click pulls ~9000 names, opens live, or changes kill/limits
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
- [ ] Spinning **尘埃云**: gate 准许进目录 → `.dust-backtest` (same renderer as `#sec-backtest`, no second chart) → confirm 升为小行星; readable backtest or season line required; 「对照：{名}」; `#dust-goto-pulse-season` does not start a season; `#self-improve-status` beside module, full name 递归自我改进
- [ ] Asteroid sheet actions: 钉到脉冲 · 保存 only. No `#asteroid-mine`, no 重新对照, no `#asteroid-grokbot`
- [ ] Pulse empty: asteroid cards only for confirmed packs with a dossier; untested drafts do not render; else orb + composer
- [ ] Asteroid cards equal 140×168; sleeve = top-right badge/dot only; title scrolls, no ellipsis; **photo rim = no stroke, soft shadow ≤2px only**
- [ ] Mode switch = inset groove + sliding thumb (hit ≥44, tab ≥120, 220–280ms; reduced-motion instant)
- [ ] Spinning modules & cards = light glass (0.34–0.50 + moderate blur + clearer hairline), not heavy frost / not opaque pith; Plan-A flat header + groove tabs; page bg = soft creek gradient with caustic ~20–28% quieter than full
- [ ] Spinning click expands a highlighted large card (same planet, stronger bulge still within **2px** rim cap + 假设 / 策略 / 回测卷宗 / 挖掘 / 复盘); selected/open uses soft select (glow +5% / halo +10%, no colored solid rim); reduced motion keeps the bulge still; empty board is a sentence, not draft planets; page still scrolls
- [ ] Spinning 行情 `#mod-tape` titled **行情**, kicker **关注**; no `tape.picks`, no 「按因子出票」, no 选股宇宙; markets + watchlist + movers; backtest lives on dust expand and as the sheet dossier; first-column title is not covered
- [ ] Pulse optional `#pulse-membership` is read-only ask only; `#fact-membership` kicker「历史成员表」; no trial_run; no full-roster pull from UI
- [ ] Spinning `#chrome-datawarehouse` → `#page-datawarehouse` read-only (membership / coverage / gaps / side); Pulse has no ops-page chrome; no one-click backfill / live from page
- [ ] Factor rows start collapsed; market + 模拟实盘 expand on click
- [ ] Freeze 复盘 headline + board 「对照」 = post-cutoff PnL only; no 「含冻住前」 / 「从第一笔算到现在」
- [ ] Post-freeze fills: `button.book-group-head.book-group-toggle` + visible `.book-group-chevron`; first open `aria-expanded=false`; click-only (no hover expand / mouseleave collapse); session memory `Set` (`freeze_id|symbol`) keeps opened groups across overview redraw; clear on panel close / switch asteroid / full reload; group head shows `.book-group-pnl` from `fills_by_symbol[].net_pnl`; same in 复盘 and Spinning freeze panel
- [ ] Mode switch morphs; persists `pulsar.ui.mode`; honors `?mode=`
- [ ] Currency toggle in chrome; persists `pulsar.ui.currency`; no glass toggle
- [ ] 已否决厚重浓玻璃; light-clear chrome only; reduced-transparency / reduced-motion honored
- [ ] Header is Plan-A flat row (Pulsar + widened mode tabs + **all** micro status dots). No persistent `$ / ¥` slider. Dots do not enable live or trip kill; currency switches inside light-glass popover
- [ ] In-card scrollbar: flush inner edge · thumb 2px / hover ≤3px · content gutter 10–12 · track inset-y 8–12
- [ ] Page bg keeps creek wash + restrained top-left sunshaft (not orange / not purple)
- [ ] On-screen RSI = Relative Strength Index; 递归自我改进 spelled out
- [ ] Three books structurally separate; 分账合计 is labeled display-only
- [ ] Kill confirm before trip; no live-enable control
- [ ] Chinese copy; 模拟实盘 not 纸交易; 资产线 not “sleeve”
- [ ] Contrast ≥ 4.5:1; focus visible; hit targets ≥ 44px
- [ ] Creek-blue, not teal; desktop spacious Pulse; ~900px stacks Spinning
