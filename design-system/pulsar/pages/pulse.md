# Pulse（脉冲）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Pulse surface.

## Density

2/10 — spacious. One centered L3 liquid-glass composer over the continuous Sunlit Creek canvas (`#F7FAFD → #EFF6FC → #E2F0FA` + 4 drifting `.aura` glows), not a board of panels.

## Layout

- No dashboard, tables, sleeve columns, module grid, gate table, or audit list.
- Chrome is a unified floating L3 glass `.chrome-dock` (`min(1240px, calc(100% - 24px))`, 3-col `1fr auto 1fr`, 54px high): left `P2` mark (`pulsar-star-core.jpg` + `pulsar-p2.svg`) + `Pulsar`, center **脉冲 Pulse / 自转 Spinning** with translucent liquid-droplet `.mode-thumb`, right lightweight `#chrome-datawarehouse[data-surface="sputnik"]` `S1` satellite capsule (`aria-label="斯普特尼克"`) + compact `#status-dots` slot (`#pills`, `#chrome-assets-dot`, `#ccy-open`, `#llm-open` tucked right without overflowing onto Spinning). Hover/click → L3 light-glass popover (touch: press only). No disclaimer. No persistent `$ / ¥` slider. Not a status dashboard.
- LIVE / 停机 / 行情 / 币种 / 资产 are dots with popovers, not on the composer; dots cannot enable live. Header tape dot & popover honestly distinguish `all` (全部已订阅，溪水青点) / `partial` (部分订阅，暖琥珀点，分两行写币安与盈透 TWS 状态，绝不笼统写「已订阅」) / `stopped` (未开启).
- **顶栏资产弹层 `#chrome-assets-pop`（紧凑 L3 液态玻璃卡片 · 2026-12-18 修正）：**
  - 容器：`width: min(376px, calc(100vw - 24px))`（`min-width: min(320px, calc(100vw - 24px))`），右对齐顶栏状态点（`right: 0; left: auto`），L3 液态玻璃材质，`border-radius: 20px`，`padding: 14px 16px`；严禁退化成 ~160px 窄竖条。
  - 顶部页头 `.assets-pop-head`：左主标题「资产」（13px/700）+ 右/旁精简副标「只读摘要 · 不开主网、不下单」（11px/500 muted）+ 底部发丝分隔。
  - 三条资产线 `.assets-pop-list`（`#chrome-assets-row-crypto_spot` / `us_equity` / `us_future`，class `.assets-pop-row`，`min-height: 54px`），每条严格 2 行左右对照：
    - 第 1 行（`.assets-row-top`）：左「资产线中文名（`.assets-row-name`）+ 通道小徽章（`.assets-row-channel`：`真K线` / `TWS` / `已存真K线` / `无真K线`）」，右「真实净值（`.assets-row-equity`，13.5px/700、`tabular-nums; white-space: nowrap; flex-shrink: 0`）」。
    - 第 2 行（`.assets-row-bot`）：左「`模拟 · 冻住 N`（或 `尚未冻住买卖`）」（`.assets-row-sim`，11.5px muted），右「冻住后净盈亏（`.assets-row-pnl`，12px/600、`tabular-nums; white-space: nowrap; flex-shrink: 0`，`.pnl-up`/`.pnl-down` 语义色）」。
  - 底部「分账合计」单行 `.assets-pop-foot`：上发丝分隔，左「分账合计 · 仅展示」（`.assets-foot-label`），右「合计金额（`.assets-foot-total`，13px/700、`tabular-nums; white-space: nowrap; flex-shrink: 0`）」。
  - **硬性排版锁**：所有金额与负号节点强制 `white-space: nowrap; word-break: keep-all; flex-shrink: 0; font-variant-numeric: tabular-nums;`，**严禁负号或币种符号与金额折成两行**。只读，不能开主网、不能下单。
- Empty: orb + hello + 1-sentence subtitle (`研究策略、查明细或调停机，默认模拟实盘`) + centered L3 glass `#composer` (`0.44→0.14→0.32`, `blur(42px) saturate(2.35) brightness(1.05)` + `--gx/--gy`). No input placeholder. Minimal suggestion chips `.pulse-suggestions` (≤3–4 quiet hairline capsules, not a second toolbar; includes natural-language 「跑一轮递归自我改进」) may sit quietly with the empty composer. Equal-size asteroid cards (L2 glass) only if `overview.asteroids` has pinned human-confirmed packs with a readable backtest or season conclusion (same 140×168 cell as Spinning). Untested drafts do not render.
- **Minimal composer chrome (2026-12-18 第一轮改造收口):** Top `.composer-chrome` row keeps **only** `#pulse-model` (Grok / DeepSeek / 兼容 / 本地规则, ≥44px glass capsule). Bottom row is the clean input + Send/Abort. **Thoroughly removed from `.composer-chrome`:** permanent `#pulse-context` ring, `#pulse-self-improve`, `#pulse-quote-stream`, and `#pulse-membership`.
  - **Silent context & conditional notice:** Context management runs silently in the background; capacity detail (`上下文容量 n% · 宽裕/偏紧/已满`) lives inside `#pulse-model`'s hover tooltip / `title` (`当前模型 · 上下文容量 n% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网`). **Only when tool-output pruning, memory distillation, or early-conversation folding actually occurs**, a quiet lightweight capsule `.pulse-context-notice` (`role="status"`, `aria-live="polite"`) floats gently inside the thread: 「较早对话与工具细节已自动整理，关键经验已记入长期记忆」.
  - **In-thread Recursive Self-Improvement approval card:** Asking for recursive self-improvement in chat (or clicking the suggestion chip 「跑一轮递归自我改进」) triggers `propose_self_improve` and renders an **L3 light-glass approval card** `.self-improve-card` directly in the thread (no large modal dialog). It shows target scope (three asset lines or named line), resource estimate, permission scope list, and static boundary copy (`永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。`). Footer actions directly on card: primary 「准许这一轮」 (`.self-improve-card-grant`, creek-700, calls `grant_self_improve`, `live: false`) and ghost 「暂不执行」 (`.self-improve-card-dismiss`). After approval, the card updates in-place to `running` and outputs an expandable stage briefing card `.self-improve-briefing-card` (wins / rejects / gaps).
    - **Checkpoint interrupted state (`data-state="interrupted"` · Phase 1 Batch 1C):** When network drop, timeout, or local restart interrupts execution after SQLite checkpointing, `.self-improve-card-state[data-state="interrupted"]` shows 「**已中断**」 with warm amber styling (`--quote-partial-ink` `#92400E` on `--quote-partial-bg` + `--quote-partial-border`, clearly distinct from creek-blue `running` and pepper `failed`). `.self-improve-card-progress` reports the interruption reason + saved checkpoint progress (e.g. `执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。` + optional last completed step label). `.self-improve-card-actions` displays primary **「从断点继续」** (`.self-improve-card-resume[data-action="si-resume"]`, L3 creek primary capsule, ≥44px hit → `POST /v1/self-improve/{stage_id}/resume` → smooth transition to `running` & resume polling) and secondary glass-border ghost **「暂不继续」** (`.self-improve-card-dismiss[data-action="si-dismiss"]`, ≥44px → marks `dismissed`). Respects `prefers-reduced-motion` (instant state swap) and `prefers-reduced-transparency` (opaque `--color-surface` + solid amber/creek border).
  - **Quote stream & membership:** Quote stream toggle moved to Sputnik `.sputnik-watch-head` (`#sputnik-quote-stream`). Historical membership stays read-only natural dialogue (ask 覆盖 / as_of 人数 / 缺口尾巴 → reply + optional `#fact-membership` kicker「历史成员表」; never backfill ~9000, never change kill/limits, never dump roster into 关注). Switching model or granting a round never opens live. Coaching is harvested from conversation (positive experience + debugging) into the system prompt — no pin / retire / filter chrome, no `#pulse-memory*`. Keep `#pulse-session-search`.
- Session goal `#pulse-goal` sits in the same composer glass (below chrome): title + one-line summary + **准许 / 继续 / 暂停 / 清除** by `data-state`. Blind-replay long-run adds `#pulse-goal-replay` under the title: chips **冻结点** / **自选日起** + hint **蒙眼重放到现在**; pick start before 准许 (`need_start`→`start_ready`/`proposed`→`running`). proposed/start_ready→准许+清除；need_start→清除 only；running→摘要+暂停+清除；paused→上次摘要+继续+清除；done/none→hidden. 「准许」= this-session long-run only, never live / Allow. Detail progress stays in `#thinking-row` (progress/stall/fail). Not a second dashboard.
- Sessions (`#pulse-sessions`, `#pulse-session-new`, `#pulse-sessions-list`): overlay rail, 44px 新对话. History list only after past chats, and only when the rail is open. Open rail shows `#pulse-session-search` (titles/summaries). Overlay does **not** shift the centered composer. **切会话保活执行中状态（2026-12-18 新增）：** 当某个后台会话仍在执行中时，对应列表项挂 `.session-item[data-running="true"]`，右侧显示一个 **7px 蓝青色呼吸指示点** `.session-running-dot`（`--session-running-dot: #2BB8C4`，外晕克制呼吸 `1.8s ease-in-out infinite`，`aria-hidden="true"`；`.session-item` 的 `aria-label` / `title` 附「后台执行中」）。点击切回该会话即无缝续看实时流与 `#thinking-row`；运行完毕后清除 `data-running`。`prefers-reduced-motion: reduce` 降级为静态蓝青实点（`animation: none`）。
- After first message: thread is the only information surface; composer docks bottom.
- Waiting is `details.thinking#thinking-row`: `<summary>` single-line flex row (`min-height: 44px; min-width: 0; display: flex; align-items: center; gap: 8px`) containing small rotating `.pulse-spin` + visible `.thinking-label`（「思考中」/「执行中」/「已停住」/ 完成后「思考」）+ **单行省略实时步骤副标 `.thinking-live-step`**（`flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap`，例：`准许开工 · 正在跑研究赛季…`，`title` 挂完整步骤句）+ Cursor-like chevron. Even when collapsed, `.thinking-live-step` lets the user see what is running right now; clicking summary expands `.thinking-body` where every step (thought / `.thinking-tool` / `.thinking-progress` / `.thinking-stall` / `.thinking-fail`) is clearly readable in chronological order. After the reply finishes (`data-phase="done"`), clear `.thinking-live-step` and fold the disclosure collapsed inside `.bot`. Not an orb alone, not 「发送中…」, not a CSS ring, not bouncing dots. Abort is a quiet creek ghost. Edit is 「改」 on the user bubble.

## Accessibility

Focus order on Pulse: 新对话 →（有历史）历史 → `#pulse-session-search` → P2/Pulsar → mode（`.mode-thumb`）→ `#chrome-datawarehouse`（`S1` 斯普特尼克轻量胶囊）→ `#status-dots`（`#pills` / `#chrome-assets-dot` / `#ccy-open` / `#llm-open`）→ asteroids → thread（含 `.self-improve-card` 内「准许这一轮」/「暂不执行」与可展开 `.self-improve-briefing-card`）→（空态若有）`.pulse-suggestions` 建议芯片 → `#pulse-model` →（有目标时）可见的 `#pulse-goal-*` 动作与 `#pulse-replay-*` 起点芯片 → input → send / abort. Skip any coaching management panel. `.pulse-context-notice` uses `role="status"` `aria-live="polite"` (non-focusable). Hit targets ≥44px. Visible focus ring.

## Motion

Composer is the shared element. Morph to Spinning’s mini Pulse window (`460ms --ease-liquid` cross-fade + scale). Tactile spring (`--ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1)`): all buttons, capsules, `.mode-thumb`, and asteroid cards press-shrink `85–90ms` and spring-rebound (`scale(1.06, 1.08)` press / `scaleX(1.10) scaleY(0.94)` slide on `.mode-thumb`); Sputnik opens by sliding in from the right (`28px`). Running background sessions in `#pulse-sessions-list` animate `.session-running-dot` with a gentle 1.8s creek-cyan pulse (`opacity: 0.55 → 1` + soft halo). Reduced motion = instant, aura static, `.session-running-dot` degrades to a crisp static creek-cyan dot. Thinking pulsar: core still, beams sweep with `--ease-liquid`; reduced motion keeps the static star.

## Copy density

Greeting once（有事直接问 Pulsar）+ 1-sentence subtitle（`研究策略、查明细或调停机，默认模拟实盘`，≤18字，只说是什么）. No input placeholder. No second toolbar. Minimal suggestion chips `.pulse-suggestions` (≤3–4 quiet suggestions, e.g. 「跑一轮递归自我改进」). Currency toggle sits in `#ccy-open` light-glass popover. Visible wait copy is 「思考」 next to the pulsar; composer `aria-label` may say 脉冲在转. Abort = 中止. Edit = 改. Thinking summary = 思考. Session new = 新对话. History = 历史. Session search = 搜标题或摘要. No coaching chrome (no 调教 / 钉住 / 退役 / 种类筛). Model picker `#pulse-model` labels: Grok / DeepSeek / 兼容 / 本地规则; hover/title carries silent context detail: `上下文容量 {n}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网`. Conditional thread context notice `.pulse-context-notice` = `较早对话与工具细节已自动整理，关键经验已记入长期记忆` (shown only on real pruning / distillation / folding). In-thread Recursive Self-Improvement approval card `.self-improve-card`: kicker = `递归自我改进 · 报备审批`; state pills = `待准许` / `运行中` / `已中断`（warm amber）/ `本轮完成` / `已暂缓` / `已停住`; primary = `准许这一轮`; ghost = `暂不执行`; interrupted primary = `从断点继续` (`.self-improve-card-resume[data-action="si-resume"]`); interrupted ghost = `暂不继续` (`.self-improve-card-dismiss[data-action="si-dismiss"]`); interrupted summary example = `执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。`; gates = `永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。`; running stop ghost = `停这一轮`; briefing kicker = `阶段简报` (expandable wins / rejects / gaps; `缺口会写明缺什么，不编造舆情或真金。`). Membership fact-card kicker = 历史成员表; footnote = 不能加入关注，不能出票，不能拿来比谁赢. Forbidden on Pulse chrome: `#pulse-context` 常驻圆环、`#pulse-self-improve`、`#pulse-quote-stream`、`#pulse-membership`、挖因子宇宙、选股宇宙、trial_run 路径、一键拉九千只. Goal strip kicker = 目标. Grant = 准许（本会话长跑开/续，不会打开主网；never Allow）. Resume = 继续. Pause = 暂停. Clear = 清除. Proposed summary optional = 准许后才会接着跑. Blind-replay: kicker 重放起点; chips 冻结点 / 自选日起; hint 蒙眼重放到现在; need_start summary = 先选重放起点，再准许.

### 尘埃云协作（已准许 · 2026-12-10）

自转 **尘埃云**仍只做人手粘贴，并在进目录之后做回测判定。**一句话生成**、**外部链接取摘要**、**族内赛季**都在本面发动（赛季也可由递归自我改进发动），再把草稿或简报落到尘埃云。尘埃云只有「去脉冲开赛」ghost，不能一键开赛。

脉冲须能对准：现任冠军、尘埃云草稿 / 待准许、摘要失败须补齐、回测是否说得清、赛季一行简报、升级待确认、已经升上棋盘的策略包。不要把整张表画进 composer。问候下的小行星排只出现已确认、卷宗在的包；未回测不占排。

链接摘要**失败就提示失败**；人补齐正文前不得准许进目录。升为小行星：须已有说得清的回测或赛季结论。指令若发自脉冲，确认也在线程，文案写明对照谁、升上去会冻住假设和公式、不会自动冻住买卖、不会打开主网。禁止「还不会进回测」。确认态与自转行内同态校验。真源：`docs/design/interaction.md` §14。

### 历史成员表（只读 · 2026-12-09 · 2026-12-18 撤输入栏常驻钮）

能力名 **历史成员表**（不是自转模块）。人可直接在对话里问覆盖 / as_of 人数 / 缺口尾巴（`#pulse-membership` 已从 `.composer-chrome` 撤除）。详见 `docs/design/interaction.md` §13。结果进气泡与 `#fact-membership`，不进主屏展览。

### 线程内只读科研事实卡（Phase 2 Batch 2C · 2026-12-22）

脉冲对话流按工具返回渲染两类轻量 **L3 轻玻璃事实卡**（`width: min(100%, 560px)`，`border-radius: 20px`，`padding: 16px 18px`，遵循溪光日照 L3 玻璃层；`prefers-reduced-transparency` 回退 `--color-surface` + 实色描边；`prefers-reduced-motion` 瞬时出现；卡片内交互元素命中 ≥44px；严禁黑话，绝不触碰停机限额或主网）：

1. **`explore_cross_sectional` 卡片（`#fact-cross-sectional` / `.fact-card[data-kind="cross-sectional"]`）：**
   - 眉题「**横截面探索**」+ 资产线中文 + 右侧结论胶囊 `.fact-verdict-pill`（颜色+文字双写）。
   - 紧凑定义格 `.fact-grid`（`tabular-nums; white-space: nowrap`）：池规模（`symbols_n`）、换手缓冲带与调仓频率、相对同池等权超额夏普、横截面 RankIC、DSR、2× 成本压力结论。
   - 结论行 `.fact-verdict-line`：通过显示「**通过全部审计，可报备待人审冻结**」（溪水青语义 `--quote-all-ink`），淘汰显示「**已自动淘汰 · 写入失败记忆**」（红彩椒/暖琥珀语义）。
   - 固定声明 `.fact-note`：**「未下模拟成交 · 主网保持关闭」**。
2. **`portfolio_risk_summary` / `run_research_loop` 卡片（`#fact-portfolio-risk` / `#fact-research-loop`）：**
   - **`#fact-portfolio-risk`**（`.fact-card[data-kind="portfolio-risk"]`，眉题「**组合相关性与敞口摘要**」，禁写「风控」）：只读展示所属资产线在跑策略相关性提示（`.risk-corr-note`）、波动率目标定仓建议权重（`.risk-weights`，`tabular-nums`）、单策略 / 单标的 / 总敞口上限提示（`.risk-caps`）。固定声明：**「只读建议，绝不触碰停机限额或主网 · LLM 不下单」**。
   - **`#fact-research-loop`**（`.fact-card[data-kind="research-loop"]`，眉题「**研究循环摘要**」）：只读展示科研循环试错数、演化代数、分叉次数、待人审提案数（`tabular-nums`）。固定声明：**「待人审提案须人核准后才进入后续流程 · 绝不触碰停机限额或主网」**。

### 斯普特尼克整页入口（顶栏轻量胶囊，不进 composer）

运维与盯盘整页 `#page-datawarehouse[data-surface="sputnik"]` 在脉冲顶栏右侧以轻量 `S1` 卫星胶囊 `#chrome-datawarehouse[data-surface="sputnik"]`（`aria-label="斯普特尼克"`，44×44px 热区）露出，点击后整页从右侧滑入（28px）；**禁止**在 `#composer` 或问候区放置斯普特尼克卡片、实时行情开关或成员表按钮，保持对话主区极空。composer 顶排仅保留 `#pulse-model`。

### Assembly caps + asteroid confirm (dialogue only)

This round: **no new Pulse chrome** for caps. First backtest now happens on the dust-cloud expand (see `docs/design/interaction.md` §14); do not tell the person they must occupy an asteroid before a backtest, and do not say 「还不会进回测」. Assembly-cap talk stays in the thread（§10 / §10e）and applies to packs already on the board. No alertdialog, no composer button, no chip row. Default caps spoken as plain numbers: 因子公式 3 · 每资产线每轮新组 4 · 未确认挂起 8 · 每轮回测 4 · 未准许公式报备 3. Agent proposes raise → human says 准许 →生效. 递归自我改进 never self-raises. Cap-hit replies stay one short actionable sentence. Optional fact-card kickers only: 「确认」 / 「组建上限」. Forbidden in user copy: 过门、真宇宙、风控、RSI-as-outer-loop.

### Freeze 复盘口径（共享；本页无新 chrome）

Asteroid 复盘与自转冻住小面板同一套字与控件（详见 `docs/design/interaction.md` 仓表对齐 / `pages/spinning.md`）：页头现金·权益·净盈亏与棋盘「对照」净数只算 **冻住截止之后**；短句不要「含冻住前」「从第一笔算到现在」。冻住之后的买卖按标的分组：组头 `button.book-group-head.book-group-toggle` + 可见 `.book-group-chevron` + `.book-group-pnl`（`fills_by_symbol[].net_pnl`）；首次进入 `aria-expanded=false`；同一审视层会话内用内存 `Set`（键建议 `freeze_id|symbol`）记住点开过的组，总览重绘后仍保持展开；**只靠点击**展开/收起，禁止 hover 展开、mouseleave 收起。脉冲不另做盈利仪表盘。
