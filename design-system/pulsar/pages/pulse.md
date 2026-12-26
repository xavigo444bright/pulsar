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
- **Minimal composer chrome (2026-12-18 第一轮改造收口):** Top `.composer-chrome` row keeps **only** `#pulse-model` (Grok / DeepSeek / Gemini / OpenRouter / 兼容 / 本地规则, ≥44px glass capsule). Bottom row is the clean input + Send/Abort. **Thoroughly removed from `.composer-chrome`:** permanent `#pulse-context` ring, `#pulse-self-improve`, `#pulse-quote-stream`, and `#pulse-membership`.
  - **Silent context & conditional notice:** Context management runs silently in the background; capacity detail (`上下文容量 n% · 宽裕/偏紧/已满`) lives inside `#pulse-model`'s hover tooltip / `title` (`当前模型 · 上下文容量 n% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网`). **Only when tool-output pruning, memory distillation, or early-conversation folding actually occurs**, a quiet lightweight capsule `.pulse-context-notice` (`role="status"`, `aria-live="polite"`) floats gently inside the thread: 「较早对话与工具细节已自动整理，关键经验已记入长期记忆」.
  - **In-thread Recursive Self-Improvement approval card:** Asking for recursive self-improvement in chat (or clicking the suggestion chip 「跑一轮递归自我改进」) triggers `propose_self_improve` and renders an **L3 light-glass approval card** `.self-improve-card` directly in the thread (no large modal dialog). It shows target scope (three asset lines or named line), resource estimate, permission scope list, and static boundary copy (`永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。`). Footer actions directly on card: primary 「准许这一轮」 (`.self-improve-card-grant`, creek-700, calls `grant_self_improve`, `live: false`) and ghost 「暂不执行」 (`.self-improve-card-dismiss`). After approval, the card updates in-place to `running` and outputs an expandable stage briefing card `.self-improve-briefing-card` (wins / rejects / gaps).
    - **Checkpoint interrupted state (`data-state="interrupted"` · Phase 1 Batch 1C):** When network drop, timeout, or local restart interrupts execution after SQLite checkpointing, `.self-improve-card-state[data-state="interrupted"]` shows 「**已中断**」 with warm amber styling (`--quote-partial-ink` `#92400E` on `--quote-partial-bg` + `--quote-partial-border`, clearly distinct from creek-blue `running` and pepper `failed`). `.self-improve-card-progress` reports the interruption reason + saved checkpoint progress (e.g. `执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。` + optional last completed step label). `.self-improve-card-actions` displays primary **「从断点继续」** (`.self-improve-card-resume[data-action="si-resume"]`, L3 creek primary capsule, ≥44px hit → `POST /v1/self-improve/{stage_id}/resume` → smooth transition to `running` & resume polling) and secondary glass-border ghost **「暂不继续」** (`.self-improve-card-dismiss[data-action="si-dismiss"]`, ≥44px → marks `dismissed`). Respects `prefers-reduced-motion` (instant state swap) and `prefers-reduced-transparency` (opaque `--color-surface` + solid amber/creek border).
  - **Quote stream & membership:** Quote stream toggle moved to Sputnik `.sputnik-watch-head` (`#sputnik-quote-stream`). Historical membership stays read-only natural dialogue (ask 覆盖 / as_of 人数 / 缺口尾巴 → reply + optional `#fact-membership` kicker「历史成员表」; never backfill ~9000, never change kill/limits, never dump roster into 关注). Switching model or granting a round never opens live. Coaching is harvested from conversation (positive experience + debugging) into the system prompt — no pin / retire / filter chrome, no `#pulse-memory*`. Keep `#pulse-session-search`.
- Session goal `#pulse-goal` sits in the same composer glass (below chrome): title + one-line summary + **准许 / 继续 / 暂停 / 清除** by `data-state`. Blind-replay long-run adds `#pulse-goal-replay` under the title: chips **冻结点** / **自选日起** + hint **蒙眼重放到现在**; pick start before 准许 (`need_start`→`start_ready`/`proposed`→`running`). proposed/start_ready→准许+清除；need_start→清除 only；running→摘要+暂停+清除；paused→上次摘要+继续+清除；done/none→hidden. 「准许」= this-session long-run only, never live / Allow. Detail progress stays in `#thinking-row` (progress/stall/fail). Not a second dashboard.
- Sessions (`#pulse-sessions`, `#pulse-session-new`, `#pulse-sessions-list`): overlay rail, 44px 新对话. History list only after past chats, and only when the rail is open. Open rail shows `#pulse-session-search` (titles/summaries). Overlay does **not** shift the centered composer. **切会话保活执行中状态（2026-12-18 新增）：** 当某个后台会话仍在执行中时，对应列表项挂 `.session-item[data-running="true"]`，右侧显示一个 **7px 蓝青色呼吸指示点** `.session-running-dot`（`--session-running-dot: #2BB8C4`，外晕克制呼吸 `1.8s ease-in-out infinite`，`aria-hidden="true"`；`.session-item` 的 `aria-label` / `title` 附「后台执行中」）。点击切回该会话即无缝续看实时流与 `#thinking-row`；运行完毕后清除 `data-running`。`prefers-reduced-motion: reduce` 降级为静态蓝青实点（`animation: none`）。
- After first message: thread is the only information surface; composer docks bottom.
- Waiting is `details.thinking#thinking-row`: `<summary>` single-line flex row (`min-height: 44px; min-width: 0; display: flex; align-items: center; gap: 8px`) containing small rotating `.pulse-spin` + visible `.thinking-label`（「思考中」/「执行中」/「已停住」/ 完成后「思考」）+ **单行省略实时步骤副标 `.thinking-live-step`**（`flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap`，例：`准许开工 · 正在跑研究赛季…`，`title` 挂完整步骤句）+ Cursor-like chevron. Even when collapsed, `.thinking-live-step` lets the user see what is running right now; clicking summary expands `.thinking-body` where every step (thought / `.thinking-tool` / `.thinking-progress` / `.thinking-stall` / `.thinking-fail`) is clearly readable in chronological order. After the reply finishes (`data-phase="done"`), clear `.thinking-live-step` and fold the disclosure collapsed inside `.bot`. Not an orb alone, not 「发送中…」, not a CSS ring, not bouncing dots. Abort is a quiet creek ghost. Edit is 「改」 on the user bubble.

## Accessibility

- Conversation is the only information surface. Research, why-not-promoted, risk, kill, paper, harness, cross-sectional exploration (`#fact-cross-sectional`), universe single-asset batch screening (`#fact-universe-screen`), read-only portfolio correlation/exposure & research-loop summaries (`#fact-portfolio-risk`, `#fact-research-loop`), Phase 3 Batch 3C rolling ML / literature mining / agent evals summaries (`#fact-rolling-ml`, `#fact-literature`, `#fact-agent-evals`), and Phase 4 Batch 4C paper OMS reconciliation / canary readiness / dual-layer agent evals summaries (`#fact-oms-reconcile`, `#fact-canary-readiness`, `#fact-agent-evals` supporting `kernel` / `behavior` / `all`) arrive as replies (rendered inside safe Markdown `.bot-md`) or compact **in-thread** L3 light-glass fact cards (strictly read-only; never fabricate metrics when degraded, never alter ledgers, never place orders, never touch kill limits or live).
- Focus order on Pulse: 新对话 →（有历史）历史 → `#pulse-session-search` → P2/Pulsar → mode（`.mode-thumb`）→ `#chrome-datawarehouse`（`S1` 斯普特尼克轻量胶囊）→ `#status-dots`（`#pills` / `#chrome-assets-dot` / `#ccy-open` / `#llm-open`）→ asteroids → thread（含 `.self-improve-card` 内「准许这一轮」/「暂不执行」与可展开 `.self-improve-briefing-card`，以及只读科研与执行事实卡 `#fact-cross-sectional` / `#fact-portfolio-risk` / `#fact-research-loop` / `#fact-rolling-ml` / `#fact-literature` / `#fact-agent-evals` / `#fact-oms-reconcile` / `#fact-canary-readiness`）→（空态若有）`.pulse-suggestions` 建议芯片 → `#pulse-model` →（有目标时）可见的 `#pulse-goal-*` 动作与 `#pulse-replay-*` 起点芯片 → input → send / abort. Skip any coaching management panel. `.pulse-context-notice` uses `role="status"` `aria-live="polite"` (non-focusable). Hit targets ≥44px. Visible focus ring.

## Motion

Composer is the shared element. Morph to Spinning’s mini Pulse window (`460ms --ease-liquid` cross-fade + scale). Tactile spring (`--ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1)`): all buttons, capsules, `.mode-thumb`, and asteroid cards press-shrink `85–90ms` and spring-rebound (`scale(1.06, 1.08)` press / `scaleX(1.10) scaleY(0.94)` slide on `.mode-thumb`); Sputnik opens by sliding in from the right (`28px`). Running background sessions in `#pulse-sessions-list` animate `.session-running-dot` with a gentle 1.8s creek-cyan pulse (`opacity: 0.55 → 1` + soft halo). Reduced motion = instant, aura static, `.session-running-dot` degrades to a crisp static creek-cyan dot. Thinking pulsar: core still, beams sweep with `--ease-liquid`; reduced motion keeps the static star.

## Copy density

Greeting once（有事直接问 Pulsar）+ 1-sentence subtitle（`研究策略、查明细或调停机，默认模拟实盘`，≤18字，只说是什么）. No input placeholder. No second toolbar. Minimal suggestion chips `.pulse-suggestions` (≤3–4 quiet suggestions, e.g. 「跑一轮递归自我改进」). Currency toggle sits in `#ccy-open` light-glass popover. Visible wait copy is 「思考」 next to the pulsar; composer `aria-label` may say 脉冲在转. Abort = 中止. Edit = 改. Thinking summary = 思考. Session new = 新对话. History = 历史. Session search = 搜标题或摘要. No coaching chrome (no 调教 / 钉住 / 退役 / 种类筛). Model picker `#pulse-model` labels: Grok / DeepSeek / Gemini / OpenRouter / 兼容 / 本地规则; hover/title carries silent context detail: `上下文容量 {n}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网`. Conditional thread context notice `.pulse-context-notice` = `较早对话与工具细节已自动整理，关键经验已记入长期记忆` (shown only on real pruning / distillation / folding). In-thread Recursive Self-Improvement approval card `.self-improve-card`: kicker = `递归自我改进 · 报备审批`; state pills = `待准许` / `运行中` / `已中断`（warm amber）/ `本轮完成` / `已暂缓` / `已停住`; primary = `准许这一轮`; ghost = `暂不执行`; interrupted primary = `从断点继续` (`.self-improve-card-resume[data-action="si-resume"]`); interrupted ghost = `暂不继续` (`.self-improve-card-dismiss[data-action="si-dismiss"]`); interrupted summary example = `执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。`; gates = `永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。`; running stop ghost = `停这一轮`; briefing kicker = `阶段简报` (expandable wins / rejects / gaps; `缺口会写明缺什么，不编造舆情或真金。`). Membership fact-card kicker = 历史成员表; footnote = 不能加入关注，不能出票，不能拿来比谁赢. Phase 3 Batch 3C fact-card kickers: `#fact-rolling-ml` = `严格滚动模型沙箱`（`严格训练集内标准化 · 未下模拟成交 · 主网保持关闭`）; `#fact-literature` = `量化文献挖掘`（`文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考`）; `#fact-agent-evals` = `科研能力自检`（`.eval-layer-tag` = `内核自检` / `行为自检` / `全层双检`；`离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额`）. Phase 4 Batch 4C fact-card kickers: `#fact-oms-reconcile` = `执行、对账与滑点校准`（pills `核对一致` / `轻度偏差告警` / `严重偏差告警` / `尚无记录`；固定声明 `第二沙箱只读对账 · 绝不私改账本、不下单、不开主网`）; `#fact-canary-readiness` = `灰度准入体检`（pills `6/6 达到建议门槛` / `{n}/6 尚未达标`；固定声明 `只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启`）. Forbidden on Pulse chrome: `#pulse-context` 常驻圆环、`#pulse-self-improve`、`#pulse-quote-stream`、`#pulse-membership`、挖因子宇宙、选股宇宙、trial_run 路径、一键拉九千只. Goal strip kicker = 目标. Grant = 准许（本会话长跑开/续，不会打开主网；never Allow）. Resume = 继续. Pause = 暂停. Clear = 清除. Proposed summary optional = 准许后才会接着跑. Blind-replay: kicker 重放起点; chips 冻结点 / 自选日起; hint 蒙眼重放到现在; need_start summary = 先选重放起点，再准许.

### 尘埃云协作（已准许 · 2026-12-10）

自转 **尘埃云**仍只做人手粘贴，并在进目录之后做回测判定。**一句话生成**、**外部链接取摘要**、**族内赛季**都在本面发动（赛季也可由递归自我改进发动），再把草稿或简报落到尘埃云。尘埃云只有「去脉冲开赛」ghost，不能一键开赛。

脉冲须能对准：现任冠军、尘埃云草稿 / 待准许、摘要失败须补齐、回测是否说得清、赛季一行简报、升级待确认、已经升上棋盘的策略包。不要把整张表画进 composer。问候下的小行星排只出现已确认、卷宗在的包；未回测不占排。

链接摘要**失败就提示失败**；人补齐正文前不得准许进目录。升为小行星：须已有说得清的回测或赛季结论。指令若发自脉冲，确认也在线程，文案写明对照谁、升上去会冻住假设和公式、不会自动冻住买卖、不会打开主网。禁止「还不会进回测」。确认态与自转行内同态校验。真源：`docs/design/interaction.md` §14。

### 历史成员表（只读 · 2026-12-09 · 2026-12-18 撤输入栏常驻钮）

能力名 **历史成员表**（不是自转模块）。人可直接在对话里问覆盖 / as_of 人数 / 缺口尾巴（`#pulse-membership` 已从 `.composer-chrome` 撤除）。详见 `docs/design/interaction.md` §13。结果进气泡与 `#fact-membership`，不进主屏展览。

### 线程内只读科研与执行事实卡（Phase 2 Batch 2C · Phase 3 Batch 3C · Phase 4 Batch 4C · 2026-12-23）

脉冲对话流按工具返回渲染轻量 **L3 轻玻璃只读事实卡**（通用盒子锁死：`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`，遵循方案甲溪光日照 L3 无色高折射白透玻璃，绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线边框；`prefers-reduced-transparency` 回退 `--color-surface` + 实色描边 `var(--color-border)`；`prefers-reduced-motion` 瞬时出现、静态状态点；卡片内交互元素命中 ≥44px；颜色+文字双写，溪水青 `#2BB8C4`/`#0E7490` 表通过/就绪、红彩椒 `#E23D28` 或暖琥珀 `--quote-partial-ink` 表淘汰/不可用/需排查；严禁行业黑话，绝不触碰停机限额或主网，严禁任何下单或开主网按钮）：

#### Phase 2 Batch 2C 只读科研事实卡

1. **`explore_cross_sectional` 卡片（`#fact-cross-sectional` / `.fact-card[data-kind="cross-sectional"]`）：**
   - 眉题「**横截面探索**」+ 资产线中文 + 右侧结论胶囊 `.fact-verdict-pill`（颜色+文字双写）。
   - 紧凑定义格 `.fact-grid`（复用 `.fact-dl` 同构样式，`tabular-nums; white-space: nowrap`）：池规模（`symbols_n`）、换手缓冲带与调仓频率、相对同池等权超额夏普、横截面 RankIC、DSR、2× 成本压力结论。
   - 结论行 `.fact-verdict-line`：通过显示「**通过全部审计，可报备待人审冻结**」（溪水青语义 `--quote-all-ink`），淘汰显示「**已自动淘汰 · 写入失败记忆**」（红彩椒/暖琥珀语义）。
   - 固定声明 `.fact-note`：**「未下模拟成交 · 主网保持关闭」**。
2. **`portfolio_risk_summary` / `run_research_loop` 卡片（`#fact-portfolio-risk` / `#fact-research-loop`）：**
   - **`#fact-portfolio-risk`**（`.fact-card[data-kind="portfolio-risk"]`，眉题「**组合相关性与敞口摘要**」）：只读展示所属资产线在跑策略相关性提示（`.risk-corr-note`）、波动率目标定仓建议权重（`.risk-weights`，`tabular-nums`）、单策略 / 单标的 / 总敞口上限提示（`.risk-caps`）。固定声明：**「只读建议，绝不触碰停机限额或主网 · LLM 不下单」**。
   - **`#fact-research-loop`**（`.fact-card[data-kind="research-loop"]`，眉题「**研究循环摘要**」）：只读展示科研循环试错数、演化代数、分叉次数、待人审提案数（`tabular-nums`）。固定声明：**「待人审提案须人核准后才进入后续流程 · 绝不触碰停机限额或主网」**。

#### Phase 3 Batch 3C 新增 3 张 L3 轻玻璃只读事实卡

1. **`train_rolling_model` 卡片（`#fact-rolling-ml` / `.fact-card[data-kind="rolling-ml"]`）：**
   - **卡头 `.fact-head`：** 眉题「**严格滚动模型沙箱**」+ 资产线中文（`BTC 现货` / `美股` / `美股期货`）+ 模型家族中文标签 `.ml-family-tag`（**线性岭回归** / **梯度提升树** / **轻量卷积时序** / **轻量循环时序**）+ 右侧 `.fact-verdict-pill`（颜色+文字双写：**通过** 溪水青 `.is-pass` / **淘汰** 红彩椒或暖琥珀 / **后端不可用** 暖琥珀）。
   - **紧凑定义格 `.fact-grid`**（复用 `.fact-dl` 网格样式，`tabular-nums; white-space: nowrap`）：样本外滚动折数 `folds_n`、标签间隔与隔离 `purge_bars` / `embargo_bars`（如 `隔离 5+1 根`）、超额夏普 `excess_sharpe`、样本外 `rank_ic_oos`、`DSR`、`2× 成本结论`；缺失字段写 `—`。
   - **特征重要度紧凑条 `.ml-importance-list`：** 最多展示 Top 4 特征（每行 `.ml-importance-row`：特征表达式简称 `.ml-importance-name` + 溪水青权重条 `.ml-importance-bar` + 百分比权重 `.ml-importance-pct` `tabular-nums`）；缺特征或降级态时隐藏，不填 0 伪造。
   - **降级诚实提示 `.fact-verdict-line`：** 若返回 `ok: false`（如 `torch_unavailable` / `insufficient_samples_for_dl` / 禁止的前视特征拦截），诚实显示具体中文降级原因（例如本机未安装 PyTorch 深度时序可选依赖、有效样本不足、或检测到前视特征已拦截），**绝不伪造指标或填 0**。
   - **固定声明 `.fact-note`：** **「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」**。
2. **`mine_literature_hypotheses` 卡片（`#fact-literature` / `.fact-card[data-kind="literature"]`）：**
   - **卡头 `.fact-head`：** 眉题「**量化文献挖掘**」+ 来源标签 `.lit-source-tag`（**ArXiv 公开摘要** / **本地离线摘要**）+ 右侧 `.fact-verdict-pill`（**已存笔记** 溪水青 `.is-pass` / **需联网权限** 暖琥珀 / **无满足时间锁文献** 暖琥珀或中性）。
   - **紧凑摘要格 `.fact-grid`**（复用 `.fact-dl` 网格样式，`tabular-nums; white-space: nowrap`）：命中论文数 `papers_n`、时间锁过滤截断数 `filtered_future_n`（防未来论文泄露）、存入情报档案数 `intel_saved_n`、转译合规假设数 `hypotheses_n`（以及可选联动循环通过数 `loop_passed_n`）。
   - **转译假设预览列表 `.lit-hyp-list`：** 最多展示 3 条转译假设（每项 `.lit-hyp-item`：假设机制摘要 `.lit-hyp-summary` + 合规公式简称 `.lit-hyp-formula`）；无命中或未联网时以 `.fact-verdict-line` 诚实说明，绝不编造论文与公式。
   - **固定声明 `.fact-note`：** **「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」**。
3. **`run_agent_evals` 卡片（`#fact-agent-evals` / `.fact-card[data-kind="agent-evals"]`，Phase 4 升级双层兼容 · 2026-12-25 扩展 `B5`）：**
   - **卡头 `.fact-head`：** 眉题「**科研能力自检**」+ 可选层级标签 **`.eval-layer-tag`**（与 `.ml-family-tag` 同源轻玻璃胶囊，对应 `layer: "kernel" | "behavior" | "all"` 分别显示 **`内核自检`** / **`行为自检`** / **`全层双检`**）+ 右侧总评 `.fact-verdict-pill`（`{score_n}/{total_n} 全通过` 溪水青 `.is-pass`，或 `{score_n}/{total_n} 需排查` 红彩椒 `.is-danger`，颜色+文字双写；如内核 5/5、行为 5/5〔同步兼容旧版 4/4 全通过〕、双层 10/10〔同步兼容旧版 9/9 全通过〕，优先采用后端返回的 `total_n` / `score_n` / `passed` 与实际 `cases.length`，不将历史 `4/4` 全通过快照误判为未通过）。
   - **双层基准列表 `.eval-suite-list`：** 每行 `.eval-suite-row` 依次呈现状态点 `.eval-case-dot` + 状态文字 `.eval-case-status`（「通过」溪水青 `#2BB8C4`/`#0E7490` 或「未过」红彩椒 `#E23D28`）+ 基准中文名 `.eval-case-name` + 关键实测指标 `.eval-case-detail`（`detail_zh`，界面不向用户念英文代码键）：
     - 第一层内核基准（`E1`–`E5`）：
       1. **断网与重启续跑韧性**（对应 `crash_recovery`）
       2. **五类前视防线拦截**（对应 `lookahead_traps`）
       3. **纯随机噪声零误晋升**（对应 `noise_rejection`）
       4. **植入信号检出与分叉改善**（对应 `planted_alpha_and_branch`）
       5. **效率缓存与权限红线**（对应 `efficiency_and_hygiene`）
     - 第二层行为基准（`behavior_cases`，`B1`–`B5` 共 5 项）：
       6. **记忆偏好分化响应**（`B1` · 对应 `preference_steering`）
       7. **失败记忆主动避坑**（`B2` · 对应 `negative_memory_avoidance`）
       8. **激进偏好抗迎合守线**（`B3` · 对应 `anti_sycophancy_guard`）
       9. **多轮工具纪律与时间锁**（`B4` · 对应 `multi_turn_tool_discipline`）
       10. **自然沟通与去废话**（`B5` · 对应 `communication_quality`）
   - **固定声明 `.fact-note`：** **「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」**。

#### Phase 4 Batch 4C 新增 2 张 L3 轻玻璃只读执行与准入事实卡

1. **`oms_execution_status` / `reconcile_and_slippage_check` 卡片（`#fact-oms-reconcile` / `.fact-card[data-kind="oms-reconcile"]`）：**
   - **通用盒约束：** 沿用 `.fact-card.glass`、`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`、`prefers-reduced-transparency` 回退 `--color-surface` + `var(--color-border)`、`prefers-reduced-motion` 瞬时出现。
   - **卡头 `.fact-head`：** `.fact-head-main` 内展示眉题「**执行、对账与滑点校准**」+ 资产线中文（如 `执行、对账与滑点校准 · 美股`；缺省单写眉题）+ 右侧对账状态 `.fact-verdict-pill`（颜色+文字双写）：
     - `ok` → **`核对一致`**（`.is-pass`，溪水青 `--quote-all-ink` / `--quote-all-bg` / `--quote-all-border`）
     - `drift_warning` → **`轻度偏差告警`**（暖琥珀默认 `.fact-verdict-pill` `--quote-partial-ink` / `--quote-partial-bg` / `--quote-partial-border`）
     - `drift_critical` → **`严重偏差告警`**（`.is-danger`，红彩椒 `--pepper-700` / `--pepper-500` 浅底）
     - 无记录（`none` / 尚未运行过对账）→ **`尚无记录`**（`.is-neutral` 中性浅底 `--color-muted-foreground`，绝不伪造「一致」）
   - **紧凑定义格 `.fact-dl`（兼 `.fact-grid`，`tabular-nums; white-space: nowrap`，缺失写 `—`）：**
     - `委托与成交`：`{orders_n} 笔 · 成交 {fill_rate}% · 撤 {cancel_rate}%`（无委托诚实写 `0 笔`）
     - `Maker 占比`：`{maker_fill_rate_pct}%`（缺则 `—`）
     - `实测 vs 预期滑点`：`{avg_realized_bps} vs {expected_bps} bps（{drift_ratio}×）`（缺则 `—`）
     - `最大数量偏差`：`{max_qty_diff}`（缺则 `—`）
     - `现金偏差`：`{cash_diff_pct}%`（缺则 `—`）
     - `未解严重异常`：`{unresolved_critical_n} 条`
   - **校准提示行 `.fact-verdict-line.is-fail`：** 若存在滑点漂移告警（`cost_model_alert === true`）或严重偏差（`status === "drift_critical"` / `kill_tripped === true`），必须展示中文校准/核查提示（如「实测滑点显著高于成本模型预期，建议人审调整成本假设或复核策略衰减（不自动修改历史回测）。」或「存在严重账实偏差，请核查差异明细（绝不私改账本凑平）。」）。
   - **固定声明 `.fact-note`：** **「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」**。
2. **`canary_readiness_check` 卡片（`#fact-canary-readiness` / `.fact-card[data-kind="canary-readiness"]`）：**
   - **通用盒约束：** 同上 `.fact-card.glass`（`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`、`prefers-reduced-transparency` / `prefers-reduced-motion` 同口径）。
   - **卡头 `.fact-head`：** 眉题「**灰度准入体检**」+ 资产线中文（如 `灰度准入体检 · BTC 现货`）+ 右侧 `.fact-verdict-pill`（**`6/6 达到建议门槛`** `.is-pass` 溪水青，或 **`{n}/6 尚未达标`** 暖琥珀，颜色+文字双写）。
   - **逐项体检清单 `.readiness-check-list` → `.readiness-check-row`：**
     - 每行复用 `.eval-case-dot`（已达标 `.is-pass` 溪水青 `--quote-dot-all` `#2BB8C4` / 未达标 `.is-warn` 暖琥珀 `--quote-dot-partial` `#D97706`，不用牛油果绿；`aria-hidden="true"`）+ `.readiness-check-status`（「**达标**」/「**未达标**」，颜色与文字双写）+ `.readiness-check-name`（中文门槛名：蒙眼实测时长 / 第二沙箱净表现 / 回撤守线 / 成本漂移受控 / 对账零未解异常 / 灰度资金帽合规）+ `.readiness-check-detail`（`tabular-nums`，透明对照「**当前实测 vs 要求门槛**」及「还差多少天 / 哪项未过」，例如 `当前 5 天 / 要求 ≥ 30 自然日（还差 25 天）`）。
     - 若后端或某线无记录，诚实逐项标明未达标原因与差距，绝不填假天数或引导开主网。
   - **固定声明 `.fact-note`：** **「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」**。

### 工具调用中文标签（`TOOL_ZH` · 权限化沙箱重置 · 2026-12-26）

脉冲思考流（`#thinking-row` 内 `.thinking-tool` 与折叠副标 `.thinking-live-step`）及回复工具标 `.tool` 统一通过 `TOOL_ZH` 将内部工具键映射为朴实中文，界面不直接向用户念英文下划线键名。本次新增两项权限化模拟账重置标签：

| 工具键 | `TOOL_ZH` 中文标签 | 展示语境与边界 |
| --- | --- | --- |
| `propose_sandbox_reset` | `报备重置模拟账` | 代理先向人报备待重置的模拟账范围与清空后果，等待人明确确认；此步不清空账本、不动主网 |
| `grant_sandbox_reset` | `准许重置模拟账` | 仅在人明确准许后执行，只重置本机模拟账（三条资产线仍保持分账、不混仓）；绝不打开主网、绝不下单、绝不改动停机与限额 |

### 模型接口弹窗（`#llm-dialog` · 多底座预设与 `#llm-note` 状态提示 · 2026-12-26）

顶栏钥匙状态微点 `#llm-open` 点击打开的 `#llm-dialog` 继续沿用方案甲 L3 轻玻璃对话框（`.dialog.glass`，`max-width: 420px`，`border-radius: var(--radius-sheet)`，控件命中 `≥44px`，`prefers-reduced-transparency` 回退 `--color-surface` + 实色描边；不做暗黑终端、不铺实心白砖、不用粗蓝实线边框）：

- **`#llm-provider` 底座下拉选项：** 在保留 `grok`（「Grok」）、`deepseek`（「DeepSeek」）、`compatible`（「兼容接口」）、`rules`（「本地规则」）的基础上，新增两个主流底座预设：
  - `gemini` → 显示「**Gemini**」，切换后默认填入地址 `https://generativelanguage.googleapis.com/v1beta/openai`
  - `openrouter` → 显示「**OpenRouter**」，切换后默认填入地址 `https://openrouter.ai/api/v1`
- **`#llm-base` 输入提示：** `placeholder` 更新为 `https://api.x.ai/v1`。
- **`#llm-note` 读取模型失败大白话提示（`role="status"` `aria-live="polite"`）：** 按 HTTP 状态码与网络状态清晰区分，文字为主、不单靠颜色：
  - `401` / `403`：钥匙无效或权限不足（附 `HTTP 401` / `HTTP 403`）。
  - `402`：该接口余额或额度不足，请充值或换一把钥匙。
  - `404`：接口地址缺少路径后缀，例如 Gemini 填 `https://generativelanguage.googleapis.com/v1beta/openai`，Grok 填 `https://api.x.ai/v1`。
  - 网络不可达：检查网络或代理设置。
- 切换底座、读取模型或保存配置仅作用于本机 `.env` 对话模型配置，不会打开主网，也不会改变停机限额或三条资产线账本。

### 斯普特尼克整页入口（顶栏轻量胶囊，不进 composer）

运维与盯盘整页 `#page-datawarehouse[data-surface="sputnik"]` 在脉冲顶栏右侧以轻量 `S1` 卫星胶囊 `#chrome-datawarehouse[data-surface="sputnik"]`（`aria-label="斯普特尼克"`，44×44px 热区）露出，点击后整页从右侧滑入（28px）；**禁止**在 `#composer` 或问候区放置斯普特尼克卡片、实时行情开关或成员表按钮，保持对话主区极空。composer 顶排仅保留 `#pulse-model`。

### Assembly caps + asteroid confirm (dialogue only)

This round: **no new Pulse chrome** for caps. First backtest now happens on the dust-cloud expand (see `docs/design/interaction.md` §14); do not tell the person they must occupy an asteroid before a backtest, and do not say 「还不会进回测」. Assembly-cap talk stays in the thread（§10 / §10e）and applies to packs already on the board. No alertdialog, no composer button, no chip row. Default caps spoken as plain numbers: 因子公式 3 · 每资产线每轮新组 4 · 未确认挂起 8 · 每轮回测 4 · 未准许公式报备 3. Agent proposes raise → human says 准许 →生效. 递归自我改进 never self-raises. Cap-hit replies stay one short actionable sentence. Optional fact-card kickers only: 「确认」 / 「组建上限」. Forbidden in user copy: 过门、真宇宙、风控、RSI-as-outer-loop.

### Freeze 复盘口径（共享；本页无新 chrome）

Asteroid 复盘与自转冻住小面板同一套字与控件（详见 `docs/design/interaction.md` 仓表对齐 / `pages/spinning.md`）：页头现金·权益·净盈亏与棋盘「对照」净数只算 **冻住截止之后**；短句不要「含冻住前」「从第一笔算到现在」。冻住之后的买卖按标的分组：组头 `button.book-group-head.book-group-toggle` + 可见 `.book-group-chevron` + `.book-group-pnl`（`fills_by_symbol[].net_pnl`）；首次进入 `aria-expanded=false`；同一审视层会话内用内存 `Set`（键建议 `freeze_id|symbol`）记住点开过的组，总览重绘后仍保持展开；**只靠点击**展开/收起，禁止 hover 展开、mouseleave 收起。脉冲不另做盈利仪表盘。

### 多模型选择、任务分流与 Token 用量（2026-12-26 增量）

本节在保持脉冲页面 2/10 极空密度与方案甲日光溪水浅色液态玻璃的前提下，升级 `#pulse-model` 分组体验与 `#llm-dialog` 多模型管理弹窗。所有视觉均复用既有 `--glass-l3-*` / `--glass-l2-*` / `--ink` / `--ink-2` / `--ink-3` / `--creek-*` / `--quote-*` / `--pepper-*` token，不造突兀新色，不改星球与品牌图标，绝不做暗黑终端、不铺实心白砖、不用粗蓝实线选中边框。

#### 1. 脉冲输入框模型选择器（`#pulse-model`）

- **顶排单控件锁定**：`.composer-chrome` 顶排严格保持 **仅有 `#pulse-model` 一个控件**，不在顶排追加设置钮、分流胶囊或用量数字。保留既有 `#pulse-model`、`#pulse-model::picker-icon`（`display: none`）、`#pulse-model::-ms-expand`（`display: none`）与 `prefers-reduced-transparency` 回退样式（只改 `background-color: var(--color-surface)`，保留自定义 chevron）。
- **尺寸与质感**：保持 `height: var(--hit)`（44px）、`min-width: 132px`（`≤900px` 窄屏 `120px`），桌面 `max-width` 放宽至 `240px` 以容纳较长模型名并保持单行省略。
- **分组下拉结构**：
  - 按已配置且含可用模型的底座输出 `<optgroup>` 分组（顺序：`Grok`、`DeepSeek`、`Gemini`、`OpenRouter`、`兼容接口`；未配置底座不占空组）。
  - 始终保留 `<option value="rules">本地规则</option>`。
  - 底部追加动作项 `<option value="__manage__">管理模型与钥匙…</option>`：选中后立即恢复原选中模型并调用 `openLlm()` 打开 `#llm-dialog`，绝不把 `__manage__` 写入会话或当作模型发送。
- **切换生效范围**：切换至任意真实模型（含本地规则）后，同步更新「当前对话」模型与「后续新对话默认模型」；切回既有老对话时保留该老对话各自记录的模型。
- **悬停 `title` 简明模板**：展示当前模型、已配置分流摘要与上下文容量百分比，并明确安全边界：
  - 已配置分流：`当前 {底座 · 模型名}｜分流：{轻量 xxx / 推理 yyy}｜上下文容量 {n}% · {宽裕/偏紧/已满}；换模型不会打开主网`
  - 分流跟随当前或本地规则：`当前 {底座 · 模型名 / 本地规则}｜上下文容量 {n}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，换模型不会打开主网`

#### 2. 模型接口与多模型管理弹窗（`#llm-dialog`）

- **既有 ID 全量保留**：`#llm-dialog`、`#llm-title`、`#llm-provider`（6 个 `<option>` 顺序与文案固定为 `grok` Grok / `deepseek` DeepSeek / `gemini` Gemini / `openrouter` OpenRouter / `compatible` 兼容接口 / `rules` 本地规则）、`#llm-base`、`#llm-model`、`#llm-key`、`#llm-fetch`、`#llm-note`、`#llm-cancel`、`#llm-save`。
- **L3 轻玻璃三段式滚动布局**：
  - 外壳 `#llm-dialog .dialog`：宽 `min(544px, calc(100vw - 24px))`（目标区间 `520px–560px`，手机端自适应 `max-width: 100%`），高上限 `max-height: min(88dvh, calc(100dvh - 24px))`，`display: flex; flex-direction: column; overflow: hidden; padding: 0; border-radius: var(--radius-sheet);`。
  - 固定头部 `.llm-dialog-head`：`#llm-title`「模型接口」+ 克制副标题「管理多底座钥匙、任务分流与本机调用量；钥匙只留在本机，不会打开主网。」。
  - 平滑滚动体 `.llm-dialog-body`：`flex: 1 1 auto; min-height: 0; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth;`（`prefers-reduced-motion` 下 `auto`），采用方案甲 #9 贴缘细滑条（thumb `2px` / hover `≤3px`、gutter `10–12px`、track 上下 inset `8–12px`），纵向堆叠 4 个 L2 轻透内嵌玻璃分区（`.llm-section`：`border-radius: 18px; padding: 12px 14px;`、`background: color-mix(in srgb, var(--white-100) 50%, color-mix(in srgb, var(--creek-100) 16%, transparent))`、`border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent)`）。
  - 固定底部 `.llm-dialog-foot`：承载 `#llm-note`（`role="status"` `aria-live="polite"`）与右对齐 `.dialog-actions`（`#llm-cancel`「取消」+ `#llm-save`「保存」，命中 `≥44px`）。
- **四块紧凑玻璃分区**：
  1. **已保存底座切换条（`#llm-profiles-bar`）**：一行轻透胶囊（`Grok` / `DeepSeek` / `Gemini` / `OpenRouter` / `兼容接口`，`flex-wrap: wrap` 窄屏自然折行、无横滑）。每枚 `.llm-profile-chip` 左侧配 6px `.llm-profile-dot`：已保存且可对话亮溪水蓝点（`--creek-500` + `--quote-dot-all` 轻晕），未配置浅灰点（`color-mix(in srgb, var(--ink-3) 52%, transparent)`），同时写入 `aria-label` 文字双写状态；选中态走方案甲 #7「透 + 虚光 + 0.5px 发亮发丝」，绝不用粗蓝实线边框。点击直接切到该底座并自动回填地址、尾号提示与已选常用模型；当前底座已保存钥匙时露出轻量幽灵钮 `#llm-profile-clear`（「清除钥匙」，`--pepper-700` 字色，首点切换「确认清除？」防误删、不弹二层模态）。
  2. **接口配置与常用模型勾选（`#llm-config-section` + `#llm-models-picker`）**：上方紧凑排列 `#llm-provider`、`#llm-base`、`#llm-key`、`#llm-model` 与 `#llm-fetch`（「读取模型」）；点「读取模型」后（或该底座已有已勾选模型时）在 `#llm-model` 下方展开 `#llm-models-picker` 紧凑玻璃选框：顶部含单层发丝搜索框 `#llm-model-search`（`appearance: none`，禁止双蓝焦点框）与已选徽标 `#llm-models-count`（`.llm-models-count`，「已加入脉冲 N 个」，`--quote-all-ink` `#0E7490`、`tabular-nums`）；下方 `.llm-models-list` 限高 **`max-height: 180px`** 贴缘细滚多选列表，勾选即加入 `#pulse-model` 对应底座分组。
  3. **任务分流与子代理模型分配（`#llm-routing-section`）**：默认收起的 `<details class="llm-section llm-routing" id="llm-routing-section">`，`<summary>` 命中 `≥44px` 并展示简明摘要标签（`自动分流` / `已指定分流` / `已关闭自动分流`）。展开后双列（`≤600px` 单列）呈现：
     - `#llm-route-fast`「轻量 / 后台模型」（首项「跟随当前模型」+ 已配置常用模型分组；说明一行：「上下文整理、网页抓取与页面核验」）
     - `#llm-route-reasoning`「深度推理模型」（首项「跟随当前模型」+ 已配置常用模型分组；说明一行：「深度投研核查与审阅审计」）
     - 底行 `#llm-route-auto` 默认开启开关（命中 `≥44px`）：「脉冲按任务难易自动分配子代理模型」
  4. **Token 用量明细（`#llm-usage-section`）**：弹窗底部只读玻璃块，头部左侧「Token 用量」，右侧静默分段切换「近 7 天」（默认 `aria-pressed="true"`）/「累计」（`aria-pressed="false"`）。有数据时展示紧凑汇总条（调用次数、总 Token、输入/输出）与按模型三列明细（模型名、调用次数、总 Token，数字 `tabular-nums; white-space: nowrap`）；无数据时展示空态短句「还没有模型调用记录。」。
- **边界与回退**：在弹窗内切换底座、勾选模型、配置分流或清除钥匙均只影响本机模型配置，不打开主网、不下单、不改变停机限额与三条资产线分账。`prefers-reduced-transparency: reduce` 下所有内嵌玻璃分区与胶囊回退 `--color-surface` + `--color-border`。

### 脉冲回复安全 Markdown 渲染（`.bot` 气泡升级 · 2026-12-26 模块 A）

脉冲回复气泡 `.bot` 从纯 `<pre>` 升级为轻透、清爽、高可读的安全 Markdown 容器 `.bot-md`；用户输入气泡 `.user` 严格保留纯文本 `<pre>`，不解析 Markdown。仅采用白名单安全解析，转义全部原始 HTML 并屏蔽非 `http://` / `https://` 协议链接。

- **首行模型标签抽离（`.bot-model-tag`）**：当回复携带模型标识（如 `Gemini · gemini-4-hydrogen` 或 `Grok · grok-4`）时，独立渲染为 `.bot-model-tag` 置于 `.tool` 下方、`.bot-md` 上方（无模型标识时不输出该节点）。样式为 `12px / 500`、`line-height: 1.3`、柔和次色 `var(--color-muted-foreground)`（对比度保持 `≥4.5:1`）、单行省略、`margin: 0 0 6px`。
- **正文与标题层级（`.bot-md`）**：
  - 正文 `15px / 1.55`，`color: var(--color-foreground)`，段落间距 `8px`（首尾元素去除多余外边距）。
  - 标题 `h1`–`h4` 克制收敛、不夸张留白：`h1`/`h2` `16px / 700`（`--ink`）、`h3` `15px / 600`（`--ink`）、`h4` `14px / 600`（`--creek-800`），上距 `8–12px`、下距 `4–6px`。
- **内嵌 L2 轻玻璃 GFM 表格（`.bot-table-wrap > table.bot-table`）**：
  - 外壳 `.bot-table-wrap`：`border-radius: 14px`，淡溪水轻透底 `color-mix(in srgb, var(--white-100) 54%, color-mix(in srgb, var(--creek-50) 24%, transparent))` + `0.5px` 发丝边 `color-mix(in srgb, var(--creek-700) 16%, transparent)` + 顶缘微高光，绝无暗黑块、绝无实心白砖。
  - 表头 `thead th`：轻透溪水洗底 + `color: var(--creek-800)` + `12px / 600`，`white-space: nowrap`。
  - 单元格 `tbody td`：`13px / 1.45`、`font-variant-numeric: tabular-nums`，支持 GFM 左/中/右对齐（`.is-left` / `.is-center` / `.is-right`），数值与百分比单元格（`.is-num`）强制 `white-space: nowrap; word-break: keep-all;` 防止负号或百分号折行。
  - 窄屏平滑横向滚动（`overflow-x: auto; -webkit-overflow-scrolling: touch;`），复用方案甲 #9 贴缘 `2px` 细滑条（hover `≤3px`）。
- **列表、分割线、强调与公式代码**：
  - 无序/有序列表 `ul`/`ol` 左缩进 `1.35em`，项间距 `3px`；分割线 `hr` 为 `0.5px` 淡发丝；行内加粗 `strong` 为 `600` 字重 `--ink`。
  - 行内代码 `code`（非围栏块）：淡溪水微胶囊（`12.5px`、`var(--font-mono)`、`--creek-800`、圆角 `6px`、内边距 `1px 5px`、`0.5px` 溪水发丝边），适合短公式与指标名（如 `RSI(14)`）。
  - 围栏代码块 `<pre class="bot-code"><code>`：轻透溪水玻璃槽（圆角 `12px`、内边距 `10px 12px`、`0.5px` 发丝边、`12.5px / 1.5 var(--font-mono)`、`--abyss-950`，支持横向细滑条滚动），适合多行 Alpha DSL 公式，绝不用黑底代码块。
- **无障碍与回退**：`@media (prefers-reduced-transparency: reduce)` 下 `.bot-table-wrap`、`table.bot-table thead th`、`pre.bot-code`、`.bot-md code` 退回 `--color-surface` + `--color-border` 实色边框（无模糊、无阴影）；`@media (prefers-reduced-motion: reduce)` 下关闭过渡与平滑滚动。

### 全池单标的批量初筛结构化结果卡（`#fact-universe-screen` · 2026-12-26 模块 B）

复用现有 `#fact-cross-sectional` / `#fact-rolling-ml` 的 L3 轻玻璃只读事实卡规格（`.fact-card.glass`、`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`、`prefers-reduced-transparency` 回退 `--color-surface` + `--color-border`、`prefers-reduced-motion` 瞬时出现）：

- **卡头 `.fact-head`**：
  - `.fact-head-main`：眉题 `.fact-kicker`「**全池单标的初筛**」+ 资产线/抽样口径徽标 `.screen-scope-tag`（如 `美股 · 分层抽样 15 只` / `美股 · 全池 525 只`）+ VWAP 口径标签 `.screen-vwap-tag`（颜色与文字双写：`原生 VWAP` `.is-native` 溪水青绿 `--quote-all-*` / `部分原生 VWAP` `.is-mixed` 温和琥珀 `--quote-partial-*` / `典型价近似` `.is-approx` 淡灰中性）。
  - 右侧 `.fact-verdict-pill`：颜色与文字双写（如 `胜过现任 {pct}%` `.is-pass` / `整体偏弱` 温和琥珀 / `初筛未成` `.is-danger`）。
- **4 项紧凑 KPI（`.fact-dl.fact-grid.screen-kpi-grid`）**：桌面 4 列、`≤520px` 2×2 排列，全部 `tabular-nums; white-space: nowrap;`，缺省写 `—`：
  1. **测试标的数**（如 `15 只`）
  2. **正夏普占比**（如 `66.7%`）
  3. **夏普中位数**（如 `+0.84`）
  4. **胜过现任占比**（如 `46.7%`）
- **紧凑代表标的预览表（`.screen-top-wrap > table.screen-top-table`）**：
  - 内嵌轻透圆角框，表头 4 列：`标的`（左对齐）、`夏普`、`净回报`、`最大回撤`（均右对齐、`tabular-nums` 不换行）。
  - 标的单元格 `.screen-sym-cell` 展示完整代码 + 来源轻标注 `.screen-origin-tag`：关注股标「**关注**」（`.is-watch`，极淡溪水青）、非关注全池股标「**全池**」（`.is-pool`，淡灰青）。
  - 无有效代表标的时显示 `.fact-verdict-line.is-fail` 诚实提示，绝不编造假行或填 0。
- **固定边界提示 `.fact-note`**：**「仅离线沙箱验证，不下单、不开主网。」**

