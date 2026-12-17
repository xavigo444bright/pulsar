# Pulse（脉冲）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Pulse surface.

## Density

2/10 — spacious. One centered L3 liquid-glass composer over the continuous Sunlit Creek canvas (`#F7FAFD → #EFF6FC → #E2F0FA` + 4 drifting `.aura` glows), not a board of panels.

## Layout

- No dashboard, tables, sleeve columns, module grid, gate table, or audit list.
- Chrome is a unified floating L3 glass `.chrome-dock` (`min(1240px, calc(100% - 24px))`, 3-col `1fr auto 1fr`, 54px high): left `P2` mark (`pulsar-star-core.jpg` + `pulsar-p2.svg`) + `Pulsar`, center **脉冲 Pulse / 自转 Spinning** with translucent liquid-droplet `.mode-thumb`, right lightweight `#chrome-datawarehouse[data-surface="sputnik"]` `S1` satellite capsule (`aria-label="斯普特尼克"`) + compact `#status-dots` slot (`#pills`, `#chrome-assets-dot`, `#ccy-open`, `#llm-open` tucked right without overflowing onto Spinning). Hover/click → L3 light-glass popover (touch: press only). No disclaimer. No persistent `$ / ¥` slider. Not a status dashboard.
- LIVE / 停机 / 行情 / 币种 are dots with popovers, not on the composer; dots cannot enable live.
- Empty: orb + hello + 1-sentence subtitle (`研究策略、查明细或调停机，默认模拟实盘`) + centered L3 glass `#composer` (`0.44→0.14→0.32`, `blur(42px) saturate(2.35) brightness(1.05)` + `--gx/--gy`). Equal-size asteroid cards (L2 glass) only if `overview.asteroids` has human-confirmed packs with a readable backtest or season conclusion (same 140×168 cell as Spinning). Untested drafts do not render.
- Quiet agent chrome on the composer, one creek-glass row, not a second dashboard: `#pulse-model` (Grok / DeepSeek / 兼容 / 本地规则), `#pulse-context` (creek stroke ring, `role="meter"`, used/budget, `data-pressure` ok/tight/full), `#pulse-self-improve` 「唤醒递归自我改进」, `#pulse-quote-stream` 「实时行情」 / 「已订阅」, and optional `#pulse-membership` 「成员表」 (≥44px glass peers; wake `margin-left: auto`, quote stream immediately to its right, membership after quote). `#pulse-context` is a required hook: readonly, not a button, not a settings page, not an RSI track. Switching model, reading capacity, waking the outer loop, toggling quotes, or asking membership does **not** open live. Quote stream is a one-click toggle, no dialog; watchlist short cache only; research / 对照 / 续日线 do not call it. `#pulse-membership` is **read-only ask** only: fills a plain question (覆盖 / as_of 人数 / 缺口尾巴) or dispatches `pulsar:membership-ask` — never backfill ~9000 names, never change kill/limits, never dump the roster into 关注. Results arrive as reply + optional `#fact-membership` (kicker「历史成员表」). Coaching is harvested from conversation (positive experience + debugging) into the system prompt — no pin / retire / filter chrome, no `#pulse-memory*`. Keep `#pulse-session-search`.
- Session goal `#pulse-goal` sits in the same composer glass (below chrome): title + one-line summary + **准许 / 继续 / 暂停 / 清除** by `data-state`. Blind-replay long-run adds `#pulse-goal-replay` under the title: chips **冻结点** / **自选日起** + hint **蒙眼重放到现在**; pick start before 准许 (`need_start`→`start_ready`/`proposed`→`running`). proposed/start_ready→准许+清除；need_start→清除 only；running→摘要+暂停+清除；paused→上次摘要+继续+清除；done/none→hidden. 「准许」= this-session long-run only, never live / Allow. Detail progress stays in `#thinking-row` (progress/stall/fail). Not a second dashboard.
- Sessions (`#pulse-sessions`, `#pulse-session-new`): overlay rail, 44px 新对话. History list only after past chats, and only when the rail is open. Open rail shows `#pulse-session-search` (titles/summaries). Overlay does **not** shift the centered composer.
- After first message: thread is the only information surface; composer docks bottom.
- Waiting is `details.thinking#thinking-row`: small rotating pulsar + visible label 「思考」 + Cursor-like chevron. Not an orb alone, not 「发送中…」, not a CSS ring, not bouncing dots, not 「思考中」. Default collapsed; click summary (≥44px) to read `.thinking-body` muted prose. After the reply the same fold sits above the answer inside `.bot`, still collapsed. Abort is a quiet creek ghost. Edit is 「改」 on the user bubble.

## Accessibility

Focus order on Pulse: 新对话 →（有历史）历史 → `#pulse-session-search` → P2/Pulsar → mode（`.mode-thumb`）→ `#chrome-datawarehouse`（`S1` 斯普特尼克轻量胶囊）→ `#status-dots`（`#pills` / `#chrome-assets-dot` / `#ccy-open` / `#llm-open`）→ `#pulse-model` → `#pulse-context`（只读，`tabindex="-1"`，Tab 跳过）→ `#pulse-self-improve` → `#pulse-quote-stream` →（若有）`#pulse-membership` →（有目标时）可见的 `#pulse-goal-*` 动作与 `#pulse-replay-*` 起点芯片 → asteroids → thread → input → send. Skip any coaching management panel. Hit targets ≥44px. Visible focus ring.

## Motion

Composer is the shared element. Morph to Spinning’s mini Pulse window (`460ms --ease-liquid` cross-fade + scale). Tactile spring (`--ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1)`): all buttons, capsules, `.mode-thumb`, and asteroid cards press-shrink `85–90ms` and spring-rebound (`scale(1.06, 1.08)` press / `scaleX(1.10) scaleY(0.94)` slide on `.mode-thumb`); Sputnik opens by sliding in from the right (`28px`). Reduced motion = instant, aura static. Thinking pulsar: core still, beams sweep with `--ease-liquid`; reduced motion keeps the static star.

## Copy density

Greeting once（有事直接问 Pulsar）+ 1-sentence subtitle（`研究策略、查明细或调停机，默认模拟实盘`，≤18字，只说是什么）. No suggestion chips, no input placeholder. No second toolbar. Currency toggle sits in `#ccy-open` light-glass popover. Visible wait copy is 「思考」 next to the pulsar; composer `aria-label` may say 脉冲在转. Abort = 中止. Edit = 改. Thinking summary = 思考. Session new = 新对话. History = 历史. Session search = 搜标题或摘要. No coaching chrome (no 调教 / 钉住 / 退役 / 种类筛). Model picker labels: Grok / DeepSeek / 兼容 / 本地规则. Context meter `#pulse-context` aria-label = 「上下文容量 12% · 宽裕」 (pressure_zh 宽裕 / 偏紧 / 已满). Title = 「偏紧会让出较早工具结果，不会打开主网。」 Wake = 唤醒递归自我改进（整台代理一轮，`mode: global`）. Quote stream = 未订「实时行情」 / 已订「已订阅」 / 忙碌「订阅中…」「断开中…」. Title / aria-label = 只订关注名单，写入短缓存，不会改研究档案，不会打开主网. No dialog. Membership entry `#pulse-membership` = 成员表. Title / aria-label = 只读问历史成员覆盖，不会开主网，不会拉全量，不会改停机和限额. Fact-card kicker = 历史成员表. Footnote = 不能加入关注，不能出票，不能拿来比谁赢. Forbidden on Pulse chrome: 挖因子宇宙、选股宇宙、trial_run 路径、一键拉九千只. Goal strip kicker = 目标. Grant = 准许（本会话长跑开/续，不会打开主网；never Allow）. Resume = 继续. Pause = 暂停. Clear = 清除. Proposed summary optional = 准许后才会接着跑. Blind-replay: kicker 重放起点; chips 冻结点 / 自选日起; hint 蒙眼重放到现在; need_start summary = 先选重放起点，再准许. Dialog intro = 这一轮对着整台代理。先看资源和权限，准许后才开工。不是针对一颗小行星。 Primary = 准许开工. Ghost = 取消. Gates = 永不赋予：改停机和限额、挪用真实资金、外环私自打开主网. Live checkbox (disabled, unchecked) = 主网成交 · 不会被外环自己打开. Cadence = 按间隔报备 + 1 小时 / 6 小时 / 24 小时 / 7 天, not a settings page. Standing = 已授权范围内定时开工. Intervene = 暂停定时 / 停这一轮. Informed = 看简报. Horses = 待人准许的新公式或新马. Gaps = 缺口会写明缺什么，不编造舆情或真金。 Briefing kicker = 阶段简报.

### 尘埃云协作（已准许 · 2026-12-10）

自转 **尘埃云**仍只做人手粘贴，并在进目录之后做回测判定。**一句话生成**、**外部链接取摘要**、**族内赛季**都在本面发动（赛季也可由递归自我改进发动），再把草稿或简报落到尘埃云。尘埃云只有「去脉冲开赛」ghost，不能一键开赛。

脉冲须能对准：现任冠军、尘埃云草稿 / 待准许、摘要失败须补齐、回测是否说得清、赛季一行简报、升级待确认、已经升上棋盘的策略包。不要把整张表画进 composer。问候下的小行星排只出现已确认、卷宗在的包；未回测不占排。

链接摘要**失败就提示失败**；人补齐正文前不得准许进目录。升为小行星：须已有说得清的回测或赛季结论。指令若发自脉冲，确认也在线程，文案写明对照谁、升上去会冻住假设和公式、不会自动冻住买卖、不会打开主网。禁止「还不会进回测」。确认态与自转行内同态校验。真源：`docs/design/interaction.md` §14。

### 历史成员表（只读 · 2026-12-09）

能力名 **历史成员表**（不是自转模块）。人可对话问覆盖 / as_of 人数 / 缺口尾巴；可选 `#pulse-membership` 填问句。详见 `docs/design/interaction.md` §13。结果进气泡与 `#fact-membership`，不进主屏展览。

### 斯普特尼克整页入口（顶栏轻量胶囊，不进 composer）

运维与盯盘整页 `#page-datawarehouse[data-surface="sputnik"]` 在脉冲顶栏右侧以轻量 `S1` 卫星胶囊 `#chrome-datawarehouse[data-surface="sputnik"]`（`aria-label="斯普特尼克"`，44×44px 热区）露出，点击后整页从右侧滑入（28px）；**禁止**在 `#composer` 或问候区放置斯普特尼克卡片或按钮，保持对话主区极空。composer 内部仅保留 `#pulse-membership`「成员表」只读问。

### Assembly caps + asteroid confirm (dialogue only)

This round: **no new Pulse chrome** for caps. First backtest now happens on the dust-cloud expand (see `docs/design/interaction.md` §14); do not tell the person they must occupy an asteroid before a backtest, and do not say 「还不会进回测」. Assembly-cap talk stays in the thread（§10 / §10e）and applies to packs already on the board. No alertdialog, no composer button, no chip row. Default caps spoken as plain numbers: 因子公式 3 · 每资产线每轮新组 4 · 未确认挂起 8 · 每轮回测 4 · 未准许公式报备 3. Agent proposes raise → human says 准许 →生效. 递归自我改进 never self-raises. Cap-hit replies stay one short actionable sentence. Optional fact-card kickers only: 「确认」 / 「组建上限」. Forbidden in user copy: 过门、真宇宙、风控、RSI-as-outer-loop.

### Freeze 复盘口径（共享；本页无新 chrome）

Asteroid 复盘与自转冻住小面板同一套字与控件（详见 `docs/design/interaction.md` 仓表对齐 / `pages/spinning.md`）：页头现金·权益·净盈亏与棋盘「对照」净数只算 **冻住截止之后**；短句不要「含冻住前」「从第一笔算到现在」。冻住之后的买卖按标的分组：组头 `button.book-group-head.book-group-toggle` + 可见 `.book-group-chevron` + `.book-group-pnl`（`fills_by_symbol[].net_pnl`）；首次进入 `aria-expanded=false`；同一审视层会话内用内存 `Set`（键建议 `freeze_id|symbol`）记住点开过的组，总览重绘后仍保持展开；**只靠点击**展开/收起，禁止 hover 展开、mouseleave 收起。脉冲不另做盈利仪表盘。
