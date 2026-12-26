# Pulsar 交互规范

源：`design-system/pulsar/MASTER.md`。实现：`src/pulsar/api/static/index.html`。不改交易 / 停机限额 / 晋升逻辑。

用户文案一律简体中文。协议键（`crypto_spot`、`factor_id`）保持英文。模式名在控件上同时出现一次：**脉冲 Pulse** / **自转 Spinning**。

---

## 信息架构

两个模式，一个产品。默认 **脉冲**。玻璃分段控件切换。没有深层导航，不需要面包屑。

```
脉冲 Pulse（默认，整页即代理）
┌ 玻璃顶栏一行（.chrome-dock 统一宽 min(1240px, calc(100% - 24px))，三栏 1fr auto 1fr）：
│  P2 主图标 + Pulsar · 脉冲 Pulse | 自转 Spinning（液态水滴透镜）· 右侧 #chrome-datawarehouse（S1 卫星胶囊）+ 状态微点槽
│  （停机/暂停/行情/币种/钥匙/资产等一律 6px 点；靠近或点击出 L3 半高轻玻璃浮层。无「非投资建议」、无常驻 $ / ¥ 滑块）
│  （副标题只留 1 句：「研究策略、查明细或调停机，默认模拟实盘」；输入无占位；点本身不开主网；行情点同步呈现全部已订阅/部分订阅/未开启两路诚实状态；触控以 click/press 为准）
├ 左上覆盖层 #pulse-sessions（不是第二仪表盘）：#pulse-session-new 新对话
│     有历史才出现「历史」；展开才列出，并出现 #pulse-session-search 搜标题/摘要。空脉冲仍居中 composer，轨道不挤布局
├ kill/error banner（条件，role=alert）
└ 代理表面（唯一信息面）
   ├ 空：中心淡溪水光斑（问候球，不是小行星）+ 问候 + 副标题（≤18 字）+ 居中 L3 玻璃输入
│     composer 极简收口（2026-12-18）：顶排 .composer-chrome 只留 #pulse-model（Grok/DeepSeek/Gemini/OpenRouter/兼容/本地规则；悬停/提示收进后台上下文容量详情）；下排干净输入框 + 发送/中止。彻底移除常驻 #pulse-context 圆环、#pulse-self-improve、#pulse-quote-stream 与 #pulse-membership。
│     空态可露极简建议芯片 .pulse-suggestions（≤3–4 枚发丝胶囊，非工具栏；含自然语句「跑一轮递归自我改进」）。
│     调教不是 composer 模块：从对话里的正向经验和调试过程摘取，自动进系统提示。没有钉住 / 退役 / 种类筛。
│     仅当 overview.asteroids 有 **已钉住**（`pinned=true`）且已升格项：光斑下静默一排等大卡（点选对准 · §16）
│     无已钉住 / 数组空 / 缺字段：什么都不加
   └ 有对话：线程（回复 + 线程内事实卡 + L3 轻玻璃报备审批卡 .self-improve-card + 条件出现的 .pulse-context-notice 上下文整理提示胶囊）
      └ 底部停靠玻璃输入
         ├ #pulse-goal 目标常驻条（有目标才出现；不是第二仪表盘）
         │    目标标题 + 一行进度摘要 + 按状态显隐：准许 / 继续 / 暂停 / 清除
         │    蒙眼重放类：#pulse-goal-replay 在准许前选重放起点（冻结点 / 自选日起）；选完才准许
         │    细部进度 / 还在跑 / 停住仍走 #thinking-row，不另造进度面板
         ├ 若已对准：一枚可取消的「对准 {name}」标记（不是建议芯片）
         └ 顶排 #pulse-model + 下排输入 + 发送
            等待时：#send 换成旋转脉冲星；旁边出现溪水 ghost「中止」
            线程：details.thinking#thinking-row（小脉冲星 + 「思考」 + chevron，默认折叠）

自转 Spinning（传统应用画布，模块均为草案）
┌ 同一套顶栏（.chrome-dock 统一宽，P2 品牌 · 液态水滴主 tab · 右侧 S1 卫星图标 +「斯普特尼克」（≤900px 收图标）+ 状态微点槽）
│  （固定层，用 --chrome-offset 把第一列完整让出，禁止挡住标题）
│  （右侧含 **资产状态点** `#chrome-assets-dot`：三线真实&模拟极简摘要；只读；点某线跳到小行星对应板块 · 见 §16）
├ kill/error banner
└ 板块（可整页滚动 · **棋盘网格见 §16E · 纯通栏三行**）
   ├ 小行星（通栏 L1 内容玻璃 · 副标题「已升级的策略包；点开看回测、假设与模拟实测」· 按三条资产线三大板块：BTC 现货 / 美股 / 美股期货。板块头右侧放轻量「已收起 (n) ›」按钮；无露出星时显示 52px 单行虚线空态条「暂无露出的小行星 · 在尘埃云回测后可升格」；删掉三线底部重复免责脚注。只收人确认升格的策略包。人控只留 **钉住**；已钉住始终露出；冻住与第二沙箱买卖挂在本线板块头 + 该星审视层）
   ├ 尘埃云（主标题）+ 副标题「目录因子筛选与回测；去脉冲发动赛季」（人手导入。闸门：准许进目录 → 展开层回测，对照现任冠军 → 人确认升为小行星 → 棋盘。页头现任冠军。族内赛季只读简报 +「去脉冲开赛」。外环一行挂旁，不是本体）· **通栏**
   ├ 小 Pulse 窗（**通栏紧凑形态** · 展开即回到脉冲）
   ✕ 退出棋盘：`#mod-tape`（迁入「斯普特尼克」模块一）、个人资产纵览大模块、`#mod-paper`（并进小行星）
   ✕ 禁止主屏模块：#mod-mining-universe「挖因子宇宙」整块展览（已废）。历史成员表不是自转大模块。禁止 #tape-markets / #tape-movers。禁止 `"tape pulse"` 槽位。
   ├ 顶栏入口 #chrome-datawarehouse「斯普特尼克」（`data-surface="sputnik"`，脉冲与自转均露出，不占棋盘格）
   └ 斯普特尼克整页 #page-datawarehouse（`data-surface="sputnik"`，?view=datawarehouse，后端路由仍 `/v1/datawarehouse`；从右侧滑入 28px 盖住棋盘；五块 L1 内容玻璃：市场环境与关注名单 / 历史成员与档案覆盖 / 缺口与运维尾巴 / 投研情报档案 / 基本面快照）
```

| 表面 | 负责 | 禁止 |
| --- | --- | --- |
| 脉冲 | 研究、解释未晋升、停机和限额、说明书、对准一颗**已钉住**（且已升格）小行星说话；问候下小行星排默认只露已钉住；**一句话生成 / 外部链接摘要**；**族内赛季在此发动**；**天然感知自转现状**；**只读问历史成员覆盖**；所有事实进线程；顶栏右侧露出轻量 `S1` 卫星胶囊 `#chrome-datawarehouse` 直达斯普特尼克 | 仪表盘、表、资产线列、模块网格、打开主网、一键拉全量成员、改停机限额、把问候光斑当策略对象、把递归自我改进画成一颗小行星、把试用残留 trial_run 画进界面、**在 composer 内画斯普特尼克第二入口**、在尘埃云本地再开一套生成条、替尘埃云一键开赛、用钉住把未升格草稿抬上问候排 |
| 自转 | 工作台：尘埃云**人手导入 + 进目录后的回测判定**；小行星按三线分板块（pin 可见性 · 模拟实测与复盘专业 K 线挂星上 · 无露出星时显示 52px 紧凑虚线空态条）；RSI 读数在斯普特尼克/回测副图；资产摘要收进顶栏状态点；**顶栏 `S1` +「斯普特尼克」入口进斯普特尼克整页**；行内「升为小行星」；小 Pulse 窗通栏紧凑 | 下单票、把分账合计当交易数字、把递归自我改进缩写成 RSI、把 “sleeve” 写进中文、把三线合成一份组合、在审视层放 Grok Bot、**主屏展览 `#mod-mining-universe`**、**复活 `#mod-paper` / 个人资产大模块 / `#mod-tape` 棋盘格**、界面出现 trial_run、斯普特尼克一键拉九千只 / 开主网、在尘埃云做一句话生成或链接取摘要、**未回测占棋盘**、**按因子出票**、**尘埃云一键导入并开赛**、另做第二套回测图、**复活 `#tape-markets` / `#tape-movers`**、从资产点开主网/下单、拿投研笔记或当前基本面概况做历史回测/晋升、在三条资产线底部重复贴 `.asteroid-sleeve-foot` 免责 |

主网双开关只存在于环境变量与重启。界面只**显示** `live_enabled`。

模式记忆：`localStorage["pulsar.ui.mode"]` = `pulse` | `spinning`。查询参数 `?mode=pulse|spinning` 优先于本地记忆。若 `/v1/ui` 或 `overview.ui.modes` 缺失，前端写死这两个模式。

视图记忆（自转运维整页）：`localStorage["pulsar.ui.view"]` = `board` | `datawarehouse`，默认 `board`。`?view=datawarehouse` 优先；打开时若当前是脉冲，先切自转再揭开 `#page-datawarehouse`（§13h）。

币种记忆：`localStorage["pulsar.ui.currency"]` = `USD` | `CNY`，默认 USD。脉冲与自转都在顶栏**币种微点**的轻玻璃浮层里切换（顶栏不再常驻 `$ / ¥` 滑块）。汇率读 `overview.fx.usd_cny`；缺失时仍切符号，用带「汇率待接」标注的草稿汇率（总览字段优先，最后才是 `7.2`）。

小行星对准：`localStorage["pulsar.ui.asteroid"]` = 真实 `id`（不以 `draft:` 开头）。查询参数 `?asteroid=` 在自转打开审视层；在脉冲只用于对准。草案行星不写入。

玻璃不是设置：无 `pulsar.ui.glass`，无浓/淡开关。永远浓玻璃，并尊重 `prefers-reduced-transparency`。

---

## 角色与工具（界面映射）

与 `docs/agent-spec.md` 对齐。聊天可路由到：

| 用户说法 | 工具 | 脉冲反馈 | 自转 |
| --- | --- | --- | --- |
| 开始研究 | `start_research` | 忙碌 → 回复 + 线程内事实卡 | 刷新因子 / 模拟实盘草案 |
| 为什么没晋升 | `why_not_promoted` | 回复拒绝原因（按资产线分组） | 尘埃云行标「拒绝」+ 文字 |
| 停机和限额 | `risk_status` | 回复 kill + 账本摘要 | pills 保持诚实 |
| 停机 | `kill` | **先确认对话框**，再 POST `/v1/chat` | 同左 |
| 模拟成交 | `paper_trade` / `advance_second_sandbox` | 聊天里没有下单席。赢过现在最好的之后才进第二沙箱买卖实测。推进结果用 §11 冻结短句（有新样本 / 没有新K线 / 档案不合格 / 还在跟进） | 两个沙箱：第一只拉真K线，第二才模拟买卖。模块仍无下单席；本轮不改棋盘 |
| 盘口怎么了 / 档案合格吗 / 为何没续上 | `read_research_archive` / qualify 读口 · `extend_us_equity_daily` / `extend_mes_daily` / `extend_btcusdt_hourly` · 开工拉真K线时的 stale 回退 | 脉冲短句见 §12（缺盘 / 不合格人话 / 续写失败 / 通道断用已存并写明过时）。不念内部键名。不做研究面板 | 本轮无棋盘改动；续写仍只走人显式说的工具 |
| 递归自我改进 / 说明书 | `propose_self_improve` / `grant_self_improve` / `start_improve` / `harness_status` | 全称出现在回复里；对话提出或点建议芯片「跑一轮递归自我改进」→ 调用 `propose_self_improve` 在线程内直接渲染 L3 轻玻璃报备审批卡 `.self-improve-card`（「准许这一轮」调用 `grant_self_improve` /「暂不执行」），卡内更新运行状态并出可展开 `.self-improve-briefing-card`，不弹大模态 | 尘埃云头部轻量状态胶囊 `#self-improve-status`（当前状态与最近简报摘要）；点开打开 `#self-improve-dialog` 审计历史简报与开关定时 |
| 实时行情 | `start_quote_stream` / `stop_quote_stream` / `quote_stream_status` | 工具保留；脉冲输入栏不再放 `#pulse-quote-stream` 按钮。顶栏行情点及浮层同步两路通道诚实态（`all`/`partial`/`stopped`） | 开关 `#sputnik-quote-stream` 迁入斯普特尼克 `.sputnik-watch-head` 与「编辑」并排；按 `all`/`partial`/`stopped` 与 `channels`/`not_subscribed` 诚实展示，绝不把 `partial` 写为「已订阅」 |
| 历史成员表 / 斯普特尼克（原数据后台） | `membership_as_of` / `tape_coverage` / `gaps_tail` / `/v1/datawarehouse` | 人直接在对话问「成员覆盖」「as_of 有多少」「缺口尾巴」（`#pulse-membership` 已从输入栏撤除）。回复 + 可选线程事实卡（kicker「历史成员表」）。顶栏右侧轻量 `S1` 卫星胶囊 `#chrome-datawarehouse` 可直达斯普特尼克。**不能**开主网、**不能**一键拉约九千只、**不能**改停机限额、**不能**把花名册倒进关注。口径见 §13 | **主屏无模块。** 禁止 `#mod-mining-universe`。整页见 §13h：顶栏 `#chrome-datawarehouse`「斯普特尼克」，脉冲和自转均露出，不占棋盘格 |
| 总览 / 其他 | `overview` | 文本总览说清：主网/停机、本机账本、**第二沙箱对照诊断**（冻住几条、各资产线第二段几根、为何没推进）、实时订阅开没开、盈透纸面和主网都还没开权。口径见 §11。不在脉冲画三列，不自己打开订阅 | 板块用 overview 字段；本轮不改棋盘 |
| 小行星 / 策略包 | `list_asteroids` / `get_asteroid` | 空态点等大卡对准；下一句带「关于小行星「name」」 | 点卡展开为大卡审视层 |
| 升为小行星 / 初筛回测 | 尘埃云展开层回测 + 哪边发令哪边确认 | 指令若发自脉冲，确认在线程。须已有说得清的回测或族内赛季结论。见 §14。不弹强制对话框 | 行内确认。成功后才进棋盘。未回测不占格 |
| 已在棋盘上的再确认 / 组建上限口述 | `list_pending_asteroids` / `confirm_asteroids` | 上限与报备仍见 §10。不得说成「先占一张小行星再回测」，不得说「升上去还不会进回测」 | 不加「未确认」占坑角标；未回测不画进棋盘 |
| 组建上限 / 调高上限 | `assembly_limits_status` / `propose_assembly_limit` / `grant_assembly_limit` | 报备 → 人说准许 → 生效；撞上限短答可行动。外环与代理不得擅自抬高 | 本轮无上限设置页、无棋盘角标 |
| 严格滚动模型训练 | `train_rolling_model` | 线程内渲染 L3 轻玻璃只读事实卡 `#fact-rolling-ml`（模型家族中文标签、滚动折数、标签间隔与隔离、超额夏普、样本外 RankIC、DSR、2×成本结论、Top 4 特征重要度；失败诚实降级，绝不伪造指标） | 斯普特尼克 `#sputnik-ml-backends` 只读展示本机模型引擎就绪状态 |
| 量化文献挖掘 | `mine_literature_hypotheses` | 线程内渲染 L3 轻玻璃只读事实卡 `#fact-literature`（ArXiv 公开摘要 / 本地离线摘要、命中论文、时间锁截断数、存入情报数、转译合规假设数、最多 3 条转译假设预览；仅作研究参考，不直接晋升） | 存入的研究摘要进入斯普特尼克 `#sputnik-intel` 留痕（标明仅作研究笔记） |
| 科研能力自检 | `run_agent_evals` | 线程内渲染 L3 轻玻璃只读事实卡 `#fact-agent-evals`（支持 `layer: "kernel" \| "behavior" \| "all"`，头部 `.eval-layer-tag` 标示「内核自检 / 行为自检 / 全层双检」+ 总评胶囊 + `E1–E5` / `B1–B5` 离线基准状态点、中文名与实测指标；离线独立沙箱运行，零下单，绝不触碰主网或停机限额） | 斯普特尼克 `#sputnik-research-lineage` 头部 `#sputnik-eval-summary` 与并排两枚按钮 `#sputnik-eval-run`（「跑科研自检」`layer=kernel`） / `#sputnik-eval-behavior-run`（「跑行为自检」`layer=behavior`）原地跑分并刷新 |
| 纸面执行与对账校准 | `oms_execution_status` / `reconcile_and_slippage_check` | 线程内渲染 L3 轻玻璃只读事实卡 `#fact-oms-reconcile`（委托/成交与撤单率、Maker 占比、实测 vs 预期滑点 bps 与漂移倍数、最大数量与现金偏差%、未解严重异常数；有滑点漂移告警或严重偏差时出中文校准提示；固定声明「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」） | 斯普特尼克 `#sputnik-exec-summary` 汇总三线最近对账状态与灰度准入进度（纯只读，无下单席） |
| 灰度准入体检 | `canary_readiness_check` | 线程内渲染 L3 轻玻璃只读事实卡 `#fact-canary-readiness`（`6/6 达到建议门槛` 或 `n/6 尚未达标` + `.readiness-check-list` 6 项中文门槛与当前实测 vs 要求门槛，透明展示还差多少天/哪项未过；固定声明「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」） | 斯普特尼克 `#sputnik-exec-summary` 只读展示三线 `n/6` 进度，绝不提供一键开主网开关 |
| 重置模拟账 | `propose_sandbox_reset` / `grant_sandbox_reset` | 先调 `propose_sandbox_reset`（`TOOL_ZH`：「报备重置模拟账」）说明重置范围与后果，经人明确确认后再调 `grant_sandbox_reset`（`TOOL_ZH`：「准许重置模拟账」）；仅重置本机模拟账，不打开主网、不改动停机限额 | 刷新模拟实盘与小行星板块摘要；三条资产线保持分账、不混仓，无顶栏一键清空红钮 |

聊天**没有**「开启主网」芯片，也不解析成 `enable_live`。

---

## 关键流程

### 0. 模式切换（变形，不是硬切）

```
用户点分段控件「自转 Spinning」或小 Pulse 窗「展开到脉冲 Pulse」
  → 写入 localStorage pulsar.ui.mode
  → history.replaceState 同步 ?mode=
  → 若允许动效：document.startViewTransition
       把 #agent-surface 移到目标槽（脉冲舞台 / 小 Pulse 槽）
  → 减少动态效果：立刻换 data-mode，无 VT
```

`#agent-surface` 是共享元素（composer + 线程）。脉冲空态居中；有消息后停靠底部；自转缩成小窗。

### 1. 发送与等待（脉冲）

芯片已隐藏。不要用「开始研究」当视觉验收（那会跑研究循环）。

```
用户键入并发送
  → 用户气泡立即出现（安静「改」，≥44px，不是第二颗发送）
  → 空态光斑/问候收起；composer 停靠底部
  → html 与 #composer 加上 is-thinking；#composer aria-busy=true
  → #send 藏起 .send-label「发送」，露出 .send-pulsar（问候光斑同族的脉冲星 + 旋转灯塔束）
       不是 CSS 圈、不是三点跳动、不是「发送中…」/「思考中」
  → 线程出现 details.thinking#thinking-row（默认无 open；data-phase=thinking）
       summary：小 .pulse-spin + .thinking-label「思考中」+ Cursor 式 chevron，命中 ≥44px
       .thinking-body：同一时间线，分层行，不是 JSON、不是仪表盘、不是第二套面板
         · 想：thought 散文（文本节点 / 可选 .thinking-thought）
         · 做：.thinking-tool「调用 …」
         · 进度：.thinking-progress（长工具心跳；同工具可就地改写，勿刷屏）
         · 还在跑：.thinking-stall（N 秒无输出；整块只留一行，新 stall 覆盖旧的）
         · 停住原因：.thinking-fail（收口；只出现一次）
       等待中可点开/收起。首条 thought / tool / progress 自动展开一次。
       stall / fail 若当前是收起，强制展开一次，免得人以为卡死。
  → summary 文案随 data-phase 变（只改 .thinking-label，不另造状态条）：
       thinking →「思考中」
       running（出现 tool 或 progress）→「执行中」
       stalled（收到 stall）→ 仍「执行中」（「还在跑」只写在 body 行里）
       failed（收到 fail）→「已停住」；卸掉 .pulse-spin
       done（正常收口）→ 挪进 .bot 后改回「思考」，折叠，无星
  → #send-abort「中止」出现（溪水 ghost，命中 ≥44px）。胡椒只留给停机 / LIVE 开，中止不是杀
  → POST /v1/chat Accept: text/event-stream；AbortController 可中止
       流式事件：thought / tool / progress / stall / fail / done / error（后三者为长任务可见性）
  → 正常 done：去掉 is-thinking；同一 details 挪到 .bot 顶部并折叠；label「思考」
  → fail 后：details 保持展开、label「已停住」、.thinking-fail 可见；再配机器人错误泡或 error 文案
  → 机器人气泡：思考折叠 + 答案 + 事实卡。折叠样式在 .bot 内同样成立
  → 刷新 overview：只更新 pills；脉冲仍无网格
失败：机器人气泡展示错误；横幅 role=alert「确认 pulsar serve 后刷新」
中止：卸掉思考行，不假装已回复；发送键回到「发送」
改：点用户泡「改」→ 中止进行中的回复、删掉该泡及其后内容、原文回到输入框，可重发
```

长任务（如分钟重放十几二十分钟）必须靠 thinking 块内的 progress / stall 让人看见还在跑；禁止另开仪表盘进度条，禁止把卡住做成第 3 步空转硬停产品逻辑（那是别轮）。

`prefers-reduced-motion`：束不转，脉冲星静帧仍在，「思考中/执行中/已停住」仍可点；进度行前导点不呼吸。`prefers-reduced-transparency`：composer 玻璃与等待中的 #thinking-row 变实色。

### 1b. 目标常驻（脉冲 · 会话长跑）

本会话可挂一条长跑目标（研究计划、多步对照等）。条贴在 composer 玻璃里，**不是**模块网格、不是第二仪表盘、不是递归自我改进对话框。细部心跳仍只走 `#thinking-row` 的 progress / stall / fail。

```
代理报备目标（或人说清长跑意图）
  → #pulse-goal 揭开；data-state=proposed
  → 标题写目标短句；进度摘要可空或写「准许后才会接着跑」
  → 动作：准许 · 清除（继续 / 暂停 隐藏）
  → 人点「准许」→ 派发 pulsar:goal-grant（本会话长跑开/续；detail.live === false）
       不暗示开主网；文案永远是「准许」，不要写 Allow / 批准主网
  → 开工后 data-state=running
       显示一行进度摘要（最新 progress 短句或 goal.summary）
       动作：暂停 · 清除
  → 人点「暂停」→ pulsar:goal-pause → data-state=paused
       可保留上次进度摘要
       动作：继续 · 清除
  → 人点「继续」→ pulsar:goal-resume → 回到 running
  → 人点「清除」→ pulsar:goal-clear → 卸目标；条 hidden / 收起
  → 自然完成 data-state=done → 条 hidden / 收起（可先闪一句「已完成」再收，≤1.2s；减少动态则立刻收）
  → 无目标：#pulse-goal 保持 hidden
```

| `data-state` | 条 | 进度摘要 | 可见按钮 |
| --- | --- | --- | --- |
| （无 / 空） | `hidden` | — | — |
| `need_start` | 显示（蒙眼重放） | 「先选重放起点，再准许」 | **清除**（准许藏） |
| `start_ready` | 显示（蒙眼重放） | 「从冻结点/自选 · MM-DD 蒙眼重放到现在」 | **准许** · **清除** |
| `proposed` | 显示 | 可选「准许后才会接着跑」；有起点则写入摘要 | **准许** · **清除** |
| `running` | 显示 | 必显一行最新摘要 | **暂停** · **清除** |
| `paused` | 显示 | 可显上次摘要 | **继续** · **清除** |
| `done` | 收起 / `hidden` | — | — |

分工：

| 表面 | 负责 | 禁止 |
| --- | --- | --- |
| `#pulse-goal` | 目标标题、一行摘要、准许/继续/暂停/清除 | 进度条轨道、工具列表、三资产线、开主网、Allow 文案 |
| `#thinking-row` | 想 / 做 / progress / stall / fail 时间线 | 被目标条替代；另造第二套进度面板 |

自转：`#pulse-goal` `display: none`（小 Pulse 窗不挂长跑条；要管目标先回脉冲）。

焦点：条出现时焦点仍留在输入框；按钮命中 ≥44px。清除不必二次确认（人可再报备）。准许 / 继续 / 暂停 忙碌时 `disabled` + `aria-busy`，不要换成胡椒色。

### 1c. 蒙眼重放起点（脉冲 · 立项/准许前）

长跑一类：**从某时点蒙眼重放分钟到此刻**。立项与准许之前，人必须先选定**重放起点**。选完再点「准许」。仍贴在 `#pulse-goal` 里，**不是**第二仪表盘、不是日历弹层仪表盘、不是自转模块。

文案固定朴实词：

| 位置 | 文案 |
| --- | --- |
| 区标题 | 重放起点 |
| 默认芯片 | 冻结点（有日则「冻结点 · MM-DD」） |
| 自选芯片 | 自选日起 |
| 区脚注 | 蒙眼重放到现在 |
| 准许 | 准许（禁止 Allow / 批准主网） |

默认起点 = 策略冻结日（`cutoff_ts` / `freeze_ts` 那天）。也可选冻结后的某一天（例如今天是 12-4，人选 11-23）。**不可早于冻结日，不可晚于今天。**

```
代理报备「蒙眼重放到现在」类目标（goal.kind === "blind_replay" 或带 replay 字段）
  → #pulse-goal 揭开；data-state=need_start；#pulse-goal-replay 揭开
  → 标题可写「蒙眼重放到现在」或人话短句；摘要「先选重放起点，再准许」
  → 芯片：冻结点（默认高亮候选，尚未选定可 aria-pressed=false）· 自选日起
  → 准许 hidden；清除可见
  → 人点「冻结点」
       → data-replay-pick=freeze；start_ts = freeze_ts / cutoff_ts（日初或内核约定）
       → data-state=start_ready；摘要「从冻结点 · MM-DD 蒙眼重放到现在」
       → 准许揭开
       → 派发 pulsar:replay-start { replay_from:"freeze", start_ts, live:false }
  → 人点「自选日起」
       → 揭开 #pulse-replay-days：一排可选日芯片（冻结日次日 … 今天）+ 可选 #pulse-replay-date（type=date，同范围）
       → 人点某一天或改 date
       → data-replay-pick=custom；start_ts = 该日（UTC/会话约定由内核；界面写 MM-DD）
       → data-state=start_ready；摘要「从自选 · MM-DD 蒙眼重放到现在」
       → 准许揭开
       → 派发 pulsar:replay-start { replay_from:"custom", start_ts, live:false }
  → 内核也可把已选起点收成 data-state=proposed（与 start_ready 同屏：准许+清除；起点只读或可改芯片）
  → 人点「准许」→ pulsar:goal-grant
       detail 必带 replay_from + start_ts；live === false
       → data-state=running；#pulse-goal-replay 收成只读一行（不再点选）
       → 细部进度仍只走 #thinking-row
  → 暂停 / 继续 / 清除：同 §1b；清除卸掉起点选择
```

| 人话状态 | `data-state` | `data-replay-pick` | 起点区 | 可见按钮 |
| --- | --- | --- | --- | --- |
| 未选 | `need_start` | `""` | 芯片可选；准许藏 | **清除** |
| 已选起点 | `start_ready` | `freeze` \| `custom` | 选中芯片 `aria-pressed=true`；日排可改 | **准许** · **清除** |
| proposed | `proposed` | 已锁或可改 | 同已选；摘要含起点 | **准许** · **清除** |
| running | `running` | 只读 | 只读一行「从 … 蒙眼重放到现在」；芯片 hidden | **暂停** · **清除** |
| paused | `paused` | 只读 | 同上只读 | **继续** · **清除** |

分工：

| 表面 | 负责 | 禁止 |
| --- | --- | --- |
| `#pulse-goal-replay` | 选冻结点 / 自选日；写出 start_ts | 第二仪表盘、月历大面板、开主网、Allow |
| `#pulse-goal` 准许 | 起点已选后才开工 | 未选起点就准许；准许暗示开主网 |
| `#thinking-row` | 重放分钟心跳 progress / stall / fail | 被起点条替代 |

非 `blind_replay` 目标：`#pulse-goal-replay` 保持 `hidden`，§1b 不动。

焦点：选起点时焦点可进芯片；准许后焦点回输入。日芯片横排可折行（见 visual），禁止 `overflow:hidden` 裁掉日期。命中 ≥44px。自转仍整条 `#pulse-goal` `display:none`。

### 2. 解释未晋升

```
用户：「为什么没晋升」或点芯片
  → 路由 why_not_promoted
  → 回复列出 factor_id + sleeve_id + reason
  → 自转尘埃云行：rejected 用胡椒色 + 文字「拒绝」
```

若 API 仍缺 `sleeve_id`：行进「待分资产线」。不要复制进三列假装已分账。内部 id 用 muted 标在旁边。

### 3. 停机

```
用户键入 / 芯片「停机」且匹配 /停机|kill|halt/i
  → 打开 alertdialog（不立刻 POST）
  → 文案：停机将拒绝后续下单。这是审计事件，可复位，但不能从对话打开主网。
  → 取消 / Esc / 点遮罩：焦点回输入框
  → 确认停机：POST 原句 → pill「已停机 · {reason}」→ 红色 banner
```

复位不在 v1 聊天提供按钮。

### 4. 小行星（策略包）

一颗 **小行星** = 一套已经由人确认升上来的命名策略（冻住的假设 + 公式、卷宗、再往模拟实盘）。不是 Pulse 问候光斑，也不是尘埃云草稿桌。卡片上的星球是圆形裁切的真实照片，同一 `id` 永远同一张。脉冲排与自转带共用 **同一固定卡面**。资产线商标形 SVG 主落在**板块头标题旁**（BTC 橙圆₿ / **纳斯达克青色折带 N** / **期货折角单据+币**；见 §16C 与 `visual.md`）。**已钉住时卡面右上只放钉图标**（不叠资产线标）；未钉住时卡面右上可空，靠板块头识别资产线。卡面不写市场词。标题一行横向滚，不用省略号。种子名去掉资产线后缀。

> **已准许（2026-12-10，细则 §14）。** 棋盘只放人确认「升为小行星」之后的策略包。卷宗里至少有一份说得清的回测，或一份说得清的族内赛季结论。未回测不得占格。上棋盘不会自动冻住买卖；冻住买卖仍要赢过现在最好的那一匹，挂在**该星审视层 + 所属资产线板块**（§16；不再有独立 `#mod-paper`）。初筛回测在尘埃云展开层，复用本节回测组件，不另做第二套图。
>
> **已准许 · 2026-12-13 · §16：** 人控只留 **钉住**（字段 `pin`/`pinned`；取消「关注」档）。自转小行星按三线三大板块。脉冲问候排默认只露已钉住。**已钉住：卡面右上钉图标（无底色）**；禁可见「pin / 已 pin」；读屏「已钉住」。美股角标 = 纳斯达克青色折带 N；期货 = 扁平折角单据+币（非远期箭头）。诚实状态必有。边界：未从尘埃云确认升格的草稿，不能靠钉住出现在小行星板块。

**种子**行星仍是 1:1 因子，不能改自己的因子。**组合**行星（`ast_mix_*`，`mix: true`）是同资产线板块里另开的一颗卡，不是把三条资产线并成一本仓（D007）。组合卡可在状态芯片旁放一枚安静的「组合」胶囊，不得挤破 140×168。

```
脉冲空态，overview.asteroids 里有 **pinned=true** 且已升格项
  → 问候球下出现一排等大小行星卡（与自转同宽同高；**只画已钉住**）
  → 点选：aria-pressed，写入 pulsar.ui.asteroid，焦点回输入
  → 再点同一颗：取消对准（对准 ≠ 钉住；取消对准不取消钉住）
  → 发送时 message 保持原句，另附 asteroid_id。不要把「小行星」写进正文（会抢走停机等路由）
  → 无已钉住 / 数组空 / 字段缺失：不画这一排

自转（§16 三线板块 + 2026-12-17 紧凑空态与瘦身）
  → #mod-asteroids 内三个板块：#asteroid-sleeve-crypto_spot / us_equity / us_future
  → 每板块：板块头（本线商标形 SVG 18–20px + 资产线中文 + 本线通道状态 + 本线模拟账摘要 + 右侧轻量「已收起 (n) ›」按钮 `#asteroid-collapsed-toggle-{sleeve}`）→ 本线已钉住星（及未收起的可见星）→ 展开区 `#asteroid-collapsed-{sleeve}`
  → 单线无露出星时：显示 52px 紧凑单行虚线空态条 `.asteroid-empty-strip`「暂无露出的小行星 · 在尘埃云回测后可升格」，不空出半屏大蓝框；删掉三线底部重复 `.asteroid-sleeve-foot`
  → 缺失或 []：不摆三颗未回测草案行星。空态一句（≤18 字）：「暂无露出的小行星 · 在尘埃云回测后可升格」。接口整页失败走页顶 alert，不另造假行星
  → 点卡：该卡高亮（is-open：更透 fill + 卡内虚光 + 发亮发丝 + 外晕 + 轻凸起 translateY(-1px)；**禁粗色实线 / 2px 蓝环**）/ 可选焦点环；审视层以展开大卡出现，与源卡同一套选中语（不要第二套粗蓝框）
       同一张行星照片，更大，凸面更强（投影、边缘光、高光）。卡片本身保持高亮（透+虚光+发亮发丝+轻凸起，不是色框）
       假设 → 策略 → 回测 → 挖掘 → 复盘（含冻住 / 第二沙箱买卖实测 · 原 #mod-paper 内容）
       策略（#sec-strategy；草案整节隐藏）：
         风格：两键分段「保守 / 激进」（#asteroid-style，data-style=conservative|aggressive）
         止损 % / 止盈 %：表格数字输入（#asteroid-stop / #asteroid-take）
         同资产线目录因子：.leg-chip 多选；种子的本因子勾选且禁用
         「组成新行星」（#asteroid-compose）：种子可见；组合行星与草案隐藏。**不得**用它把未回测草稿送上棋盘。组出来若还没有说得清的回测或赛季结论，不占格，回到尘埃云走 §14。它不是初筛回测入口。若现实现只会造出未回测占坑卡，本轮把按钮保持 `hidden`，不要改成另一套图
         `#asteroid-formulas`：每条勾选的腿先标「公式」再标「Python」。公式是可还原的数学（Wilder RSI + 信号），表格/脉冲用一行 `rule`。Python 分三份可复制策略：聚宽 `initialize`/`handle_data`、Ptrade `initialize`/`handle_data`+`set_universe`、迅投 QMT `#coding:gbk` + `init`/`handlebar`。信号核是 `compute_signal`，无 import、不依赖本仓库。复制后改 `SECURITY`。走步仍走内核，不 exec 这段文字。
         说明（#asteroid-strategy-note）：风格与止盈止损只改这一本仓，不打开主网，不跨资产线
       回测（#sec-backtest · 与尘埃云 `.dust-backtest` 共用唯一渲染器 `paintBacktest`）：已升上棋盘之后的卷宗，与初筛共用同一套专业 K 线 + 买卖点 + 四条净权益组件（本地 `/vendor/lightweight-charts.standalone.production.js`，方案甲浅色溪水透明画布，零外链 CDN）。不另做第二套图、不是暗黑终端、不加玻璃卡。不改晋升数学、不停机和限额、不打开主网，不扩 RSI 族
         审视层空态（应很少见）：[data-body]「卷宗里还没有这份回测。初筛在尘埃云展开里做，对照现任冠军，人确认之后才会出现在棋盘上。不会打开主网，也不打到模拟实盘总账。」若只有族内赛季结论、还没有曲线：写结论一句和「对照：{名}」，不另画一张赛季图；要再测仍用这一套控件。空态隐藏 `#backtest-packet` / `#backtest-months` / `#backtest-folds` / 盘源徽章。尘埃云初筛空态另写，见 §14d。
         顶栏 `.backtest-kicker-end`：盘源徽章 `#backtest-tape-badge`（合成带文案「合成」）· ghost `#backtest-packet`「下载走步包」（有填好的报告才揭开，下载 JSON）· 草案
         **图表控件条（`.backtest-chart-toolbar`）**：
           - 标的切换胶囊（`.backtest-symbol-pills`）：美股多标的轮算时可切 `SPY` / `AAPL` / `NVDA` 等；单标的时展示当前标的胶囊
           - 视角切换胶囊（`.backtest-view-switch`）：「**全窗口**」（`full`，默认）/「**时段留出（后 1/5）**」（`holdout`，聚焦末尾 ~1/5 留出窗口）/「**冻住后实测**」（`second_sandbox`，**仅已冻住小行星启用**；尘埃云或未冻住置 `disabled` + 提示）。**严禁把回测成交点与第二沙箱成交点混画**
         元信息 #backtest-meta：保留现有行（标的 · 资产线 · **风格** · **止损/止盈** · 区间 · 窗口起止 · K · 盘源真K线/TWS/合成 · 费率 · 起始净值 · 年化 · 范围）。合成必须写「合成」，不得扮成真盘。把「样本外」改成「时段留出」（末段约 1/5，同一套冻结核）。再加两行成交时钟（有报告即显示，文案冻结）：
           回测成交 → 信号后下一根收盘
           纸面成交 → 第二沙箱：信号后下一根开盘，含滑点与佣金
         **专业 K 线主图（`.backtest-kline-main`，300–340px）**：
           - 真实 OHLCV 蜡烛（**不做 96 点降采样**），浅色溪水透明底 + 浅淡网格线；阳线/买多溪水青 `#2BB8C4`/`#0E7490`，阴线/平仓/止损止盈红彩椒 `#E23D28`
           - 买卖点箭头标记（图形+文字双写，不纯靠颜色）：买多向上箭头 +「**买**」；平仓向下箭头 +「**平**」；止损/止盈向下箭头 +「**止**」
           - 若策略带均线/通道指标（如布林带、EMA），叠加细线在主图
           - 末尾 1/5「时段留出」竖直分界线（`holdout_start_ts`）
           - 诚实成交钟提示与浮动 Tooltip（`.backtest-kline-tooltip`）：明写当前视角成交钟（「回测成交：信号后下一根收盘」或「第二沙箱：信号后下一根开盘，含滑点与佣金」），悬停显示当日 OHLCV、指标读数及对应成交详情
           - 无真 K 线诚实空态（`.backtest-kline-empty`）：缺真实 OHLCV 数组时不编假蜡烛，显示「暂无该标的真实 K 线数据，无法绘制蜡烛图与买卖点；不会编造假 K 线。」
         **联动副图**：
           - 策略对应指标副图（`.backtest-sub-indicator`，110–130px，如 RSI / MACD / 随机指标，与主图时间轴双向同步缩放平移；无副图指标时隐藏）
           - 图例 `.backtest-legend` + 四条净值对照曲线（`.backtest-sub-equity` / `[data-chart]`）：这颗（实线溪水，净权益）· 现任冠军（虚线河石；种子仍是 RSI(14) 时写 RSI(14)）· 买入持有（细溪水/河石）· 现金（发丝线，权益=1.0）；其下 `.backtest-axis` 起止时间。禁止第五条毛收益曲线
         统计 #backtest-stats：紧凑定义格，不是模块网格。先写 毛收益 / 净收益 / 费用拖累（带 +/−），再写现有 盈亏比 / 胜率 / 均赢 / 均亏 / 换手 / 持仓暴露 / 切片胜出 / 时段留出 vs 现任冠军
         `#backtest-months`：新块（DOM 在 stats 之后、folds 之前）。`.backtest-month-grid` 里一排 `.backtest-month` 胶囊。Caption/kicker「净收益·按月」。正 `.is-up` 溪水、负 `.is-down` 灯笼椒、零 `.is-zero` muted；格内必须有带符号的数字。不是彭博日历。无 `monthly_net` 则整块 hidden
         `#backtest-folds`：kicker「全样本切片诊断」（禁止「走步折叠」/「走步折叠 Sharpe」，那会读成每折重拟合的样本外）。Caption「同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。」折格仍可写 折 / 窗口 / 这颗 / 现任冠军 / 根数
         `#backtest-factors`：每个因子同一风格、同一窗口独立走步（公式一行 + 收益/Sharpe）。Python 只在策略节 `#asteroid-formulas`。Caption 写明风格和日子。不是组合盈亏
         同列 #backtest-universe：同资产线其它标的独立行（标的 收益 Sharpe 回撤 盘源）。Caption「同资产线独立走步，不是组合盈亏。」D007：不跨资产线合成
         **可点击成交表 `#backtest-trades`**：方向 · 开/平 · 价 · 持有根数 · 盈亏%。未平仓标「未平」。空：「这段没有成交。」**双向联动**：点击任意成交行，行高亮 `.is-selected`，K 线主图自动平移居中并高亮该笔开/平仓区域；悬停 K 线同步提示对应成交
         `#backtest-style` 保守/激进与策略节同步。`#backtest-presets` 含 1个月 / 3个月 / 6个月 / 全部 / 自选（自选按下时日期生效）。点近六个月是同一套走步切出这一段看，不是假装世界从六个月前才开始；相对强弱用这段之前的 K 线算。美股按整股。`#backtest-span-hint` 写 ISO 起止。按钮 #asteroid-backtest「回测」紧挨日期，≥44px。POST 带当前纸上的 style / 止盈止损 / window，不必先保存。不 POST /v1/research，不打开主网，不打到模拟实盘总账
       空节保留标题 +「草案」，不编造成交、不合成盈亏、不发明价格
       复盘可写「合成盘口」vs「真K线」，缺字段走空态
       真实 id：可改名称与假设（PATCH /v1/asteroids/{id}）；保存（#asteroid-save）一并写入风格 / 止盈止损；组合行星还可改 factor_ids。策略页不再放挖掘按钮，也不改成「重新对照」。对照现在最好的那一匹走脉冲唤醒或说「开始研究」。挖掘节仍展示已有记录（miningCopy 口径不变）。复盘写这一颗的模拟实盘对照：页头短句见下方「复盘和冻住小面板同一套字」；页头与棋盘对照净数只算冻住截止之后。仓表仍是同一套 `.book-stack`（圆点里买写 B、卖写 S，读屏仍是买/卖；完整标的、美股整数股、成本 / 现价 / 这一手浮盈；冻住后买卖按标的分组：首次进入默认收起，同一审视层会话内点开过的组重绘后仍保持展开；可见 chevron、整行点击切换、组头带该标的冻住后总盈亏；禁止 hover 收起；不另做卡）。不另做盈利仪表盘。不打开主网。审视层不放 Grok Bot，也不再画 `#asteroid-grokbot`。递归自我改进是整台代理一轮，不挂在这一颗上
  → Esc / 右上小叉（aria「关闭」）/ 点遮罩：回到等大网格
  → prefers-reduced-motion：无放大动画、无透视旋转；策略簇不加额外动效；凸面静帧仍在
```

**审视层关闭（右上小叉 · 不占内容区）**

`#asteroid-close` 是外框角上的关闭控件，不是标题行里的文案胶囊，也不是滚动区里的按钮。

```
打开审视层
  → 可见字形：✕（或 ×）；界面不再写「关闭」二字
  → aria-label（及可选 title）仍「关闭」
  → position:absolute 贴 .sheet-dialog 外框右上；--sheet-close-inset 6–8（默认 7）
  → 视觉面约 20–24；命中热区 ≥44×44（透明扩大）
  → 轻玻璃 / 发丝；禁粗实心块、禁厚「关闭」胶囊
  → 不进 .asteroid-sheet-body；不占 .sheet-head 标题 flex 槽；不挤压正文
Esc / 点叉 / 点遮罩 → 关层回等大网格（行为不变）
```

**审视层底栏（卡片底，不盖仓）**

`.sheet-dialog.asteroid-expanded` 是竖排 flex + `position: relative`：`.asteroid-sheet-body` 中间滚动，`#asteroid-actions` 贴在对话框底部（卡片底栏）。两键随审视层走，是卡片的一部分，不是盖在仓表上的 sticky 条。关闭叉叠在外框右上，独立于底栏。

**框内完整落点（硬规则 · 与 visual #8 同口径）**

这不是「允许溢出用滑条」的规范。关闭叉、分段末项、底栏贴边飞出 / 内卡出横竖滑条 = 实现违背了轻盈玻璃卡应完整落在框内。

```
打开真实小行星
  → 对话框 overflow:hidden；position:relative；外框 pad --sheet-pad ≥16–20（默认 18）
  → #asteroid-close 绝对贴右上：inset 6–8；可见 ✕；aria-label「关闭」；视觉 20–24 / 热区 ≥44；不进 body
  → 滚动只发生在 .asteroid-sheet-body（overflow-y:auto；overflow-x:hidden；min-width:0）
  → 默认禁止靠横滑条救命；长公式 overflow-wrap / 收缩，不裁半截留横条
  → 分段 tab（聚宽 / Ptrade / QMT）：窄宽可换行或收缩，禁止末项裁一半
  → #asteroid-actions 在 flex 底，position:static，不 sticky、不罩行；距右 ≥12、距底 ≥12–16
  → 滚动区自己滚到底；仓表最后一行完整可见，不被底栏挡住
  → 草案行星：#asteroid-actions[hidden]，底栏不占位；关闭叉仍在
钉住 / 保存（§16 · 人控只留钉住）
  → 两颗 ghost 胶囊：min-height / height = --hit 44px，padding 0 12px（--sheet-action-pad-x），gap 8px（--sheet-action-gap）
  → `#asteroid-pin`：未钉「钉住」；已钉 `aria-pressed=true`，动作文案「取消钉住」（或「钉住」+ pressed）。字段 `pinned` / `pin` 不变。可复用现有 pinned。**只对已升格策略包生效**；草稿点了也不进板块
  → 卡面已钉住：**右上角钉图标 12–14px**（溪水或 ink；**无底色/无药丸底**），`aria-label`/`title`「已钉住」；**禁止**可见「pin / 已 pin」芯片；右上不与资产线标叠放
  → `#asteroid-save`：保存。都有 1px 边（ghost 用描边色），所以看起来一样大
  → 废旧文案「钉到脉冲」若仍出现，一律改成「钉住」（钉住同时影响自转板块露出与脉冲问候排）
  → 不要第三颗「针对挖掘」，也不要改成「重新对照」；不要第二档「关注」
  → 底栏右对齐、紧凑；发丝顶边即可。不要一条不透明宽工具条
点按 ≥ 44px。不打开主网。
```

**仓表对齐（复盘 + 冻住小面板）**

「冻住截止前带着的仓」「现在持仓」「冻住之后的买卖」包在同一个 `.book-stack` 里，共用 `--book-cols`：买卖 / 标的 / 股数 / 金额三列。能 subgrid 就让几张表走同一组轨道。不要每张表自己 `max-content`。页头短句坐在表上方，是一块字（`.book-brief`），不是新卡片、不是新研究面板。

- 一颗小行星已经是一条资产线：仓表、成交表每行只留 `.side-mark`。圆点里买写字母 B（溪水），卖写字母 S（灯笼椒）。读屏名称仍是「买」「卖」，字母本身不读出来。持仓、冻住截止前带着的仓、冻住之后的买卖都不要再用上下箭头。别处的箭头（图、别的模块）不动。不要再贴 `.asteroid-badge`。
- 标的完整可见，禁止省略号裁代码。
- 股数列宽按「n 股」锁定（`--book-qty` 4em）。「少于 1 股」只许在格内折行，不许把整列撑歪。碎股以后由开发者挤掉；布局先别被长文案撑碎。
- 行高 ≥44px。窄了外层横向滚，不裁 SPY / GOOGL。
- 棋盘芯片仍只写「对照净盈亏」（可见仍是「对照」加这个净数）。这个净数与页头大数字同一口径：**只算冻住截止之后**。`title` 补一句：「冻住截止之后的净盈亏。现价是研究档案收盘，不是盘中价。」不把已实现、手里浮盈、佣金写上芯片。不要再写「含冻住前」。

**复盘盈亏口径（页头 + 棋盘对照同一套）**

页头大数字、手头现金 / 权益 / 净盈亏、棋盘「对照」净数，一律只算 **冻住截止之后**：从冻住时刻带着的仓接续，只把冻住后成交算到现在。不要再用「权益 − 起始、从第一笔到现在、含冻住前」当标题。

- 「冻住截止前带着的仓」表可以留着，说明接续从哪接过来；**不要**把含冻住前整段的净盈亏当页头或芯片。
- 已实现 / 手里浮盈 / 佣金：若页头仍展示这三项，也只算冻住截止之后（卖掉在截止后才进已实现；手里浮盈是现在还拿着的）。不要再写「含冻住前」。
- 缺数字写「—」，不编。绑定冻住公开行上的展示字段（见下「开发补字段」）；界面不自己重算账本、不改晋升 / 冻住切点。

**复盘和冻住小面板同一套字**（`replayCopy` 与 `freezeLines` 的 `.book-brief` 逐句相同；`#replay-ledger` / `ledgerBlockHtml` 只排表。不要写「三项相加等于净盈亏」。）

```
手头现金 {现金}　权益 {权益}　净盈亏 {带符号}
净盈亏只算冻住截止之后：从那时带着的仓接续，走到现在。
已实现 {带符号}　手里浮盈 {带符号}　佣金 {金额}
已实现、手里浮盈、佣金也只算冻住截止之后。手里浮盈是还拿着的（现价 − 成本）× 股数。
冻住截止 {cutoff_ts 那根 K 线的日期}
成交记到 {这颗最后一笔成交的日期}
现价用到 {mark_day}。研究档案最后一根的收盘，不是此刻盘中价。
对照指针 {日期}，不是这颗的估值日。
```

- 净盈亏与页头现金 / 权益同一套「冻住截止之后」口径。缺数字写「—」，不编。
- 冻住截止只取 `cutoff_ts` 的日期。没有就不写。不要改用点下冻住的那一刻 `frozen_at`。
- 成交记到是这颗最后一笔成交的日期。没有成交就不写。
- 服务给了 `mark_day` 就写这一天（或「YYYY-MM-DD 至 YYYY-MM-DD」）。没给就换成：「现价用到各标的自己档案的最后一根收盘，不是此刻盘中价。」
- `last_replay_ts` 若留，只写「对照指针 {日期}，不是这颗的估值日。」不要写成「已经走到」。没有这个字段就不写。

表题旁小字（`.book-aside`，12px，题旁，不够宽就折到下一行）：

| 表 | 题 | 小字 | 盈亏格 |
| --- | --- | --- | --- |
| 带着的仓 | 冻住截止前带着的仓 | 股数和成本停在冻住截止之前，后面的买卖从这里接续。现价仍是档案最后一根收盘。不要和页头净盈亏加在一起。 | 主数字只用这一手浮盈 `unrealized_pnl`。不要用含历史已实现的整段 `net_pnl`。不写「以前卖掉的」。 |
| 现在持仓 | 现在持仓 | 盈亏是这一手。 | 列仍是成本 / 现价 / 盈亏。主数字是这一手浮盈，跟现价减成本对得上。这只还有以前实现的盈亏，且绝对值 ≥ 0.5 时，格内小字：「以前卖掉的」再下一行写带符号金额。没有就不写。不要把以前实现加进主数字。佣金不进这一格。窄了金额在格内折行，不裁掉。 |
| 买卖 | 冻住之后的买卖 | 共 {N} 笔，按标的收在一起，近的在前。这是流水，不是盈利。列出的笔数少于 `fill_n` 时再加：这里还不是全部。 | 流水行没有盈亏列。仍是成交价 / 佣金 / 时间。两个时刻都在成交这一行最右的时间格里：成交时刻在上，用记录里的 `ts`；有 `signal_ts` 才在下面写信号时刻，没有就不编。都写到秒。**组头**另写该标的冻住后总盈亏（服务端字段），禁止把组内成交价加总冒充。 |

冻住之后的买卖仍在原来的 `.book-stack` 里，不另做一张卡，也不新做大卡片仪表盘。

#### 按标的分组（展开 / 收起 + 组头总盈亏）

一个标的一组。复盘详情与自转沙箱冻住小面板**同一套**控件与状态机。

**组头信息架构（一行，从左到右）**

| 位 | 钩子 | 可见内容 |
| --- | --- | --- |
| 1 | `.book-group-chevron` | 永远看得见的小三角 / chevron（装饰，`aria-hidden`）。收起 ▸ / 展开 ▾（或等价旋转）。坐在买卖圆点那一列宽度里。 |
| 2 | `.sym` | 完整标的（禁止省略号） |
| 3 | `.book-group-count` | `买 n 笔 · 卖 n 笔`；没标明买卖的笔不记进这两项；有则再加「另有 n 笔没标明买卖」 |
| 4 | `.book-group-pnl` | 该标的在**冻住截止之后**的总盈亏，带 `+`/`−`，表格数字，`.pnl-up` / `.pnl-down`。缺字段写「—」，不编。 |

读屏：`aria-label` 必须带上盈亏，例如「{标的}，买 n 笔，卖 n 笔，冻住后净盈亏 +1,234.56」。展开态只靠 `aria-expanded`，不必改组头数字文案。

**展开 / 收起（硬规则）**

- 控件：`button.book-group-head.book-group-toggle`（整行可点；类名两套都保留，兼容已有选择器）。流水在 `.book-group-body`。
- **只靠点击切换。** `aria-expanded` 跟点击走：点一下 `true` 并揭开 body；再点 `false` 并 `hidden`。
- **首次进入默认收起：** 刚打开审视层 / 刚展开沙箱冻住小面板时，各组 `aria-expanded="false"`，`.book-group-body` 带 `hidden`。
- **同一会话内要记住：** 人点开过的标的组，在同一审视层会话、或同一沙箱面板会话里，总览轮询 / 重绘之后仍保持展开，直到人再点收起。键建议 `freeze_id|symbol`（或等价），放内存 `Set`（可称 `expandedFillGroups`），对齐已有的 `expandedFactors` / `expandedFreezes`；**不写** localStorage。
- **何时清掉展开记忆：** 关掉审视层、换另一颗小行星、收起沙箱冻住小面板、或整页刷新。不要因为 8s 总览刷新、滑动触发重绘、或 `fillGroupHtml` 再跑一遍就把展开态抹成收起——那会让人觉得「一滑就收起」。
- **禁止**用 `mouseenter` / `mouseover` / CSS `:hover` 展开；**禁止**用 `mouseleave` / `mouseout` 收起。展开后鼠标移开**必须仍保持展开**，直到人再点一次。触控设备没有 hover，更不能靠悬停。
- Hover 只许改光标 / 极淡底色反馈，不得改 `hidden`、不得改 `aria-expanded`、不得显示/隐藏 `.book-group-body`。
- 命中 ≥44px。焦点环可见。不要做成「只有悬停才出现的小按钮」——chevron 与整行在收起态就看得见、点得着。

**排序与流水**

- 组里的成交由近到远，最近的在最上。组与组之间，按该组最近一笔的时间，由近到远。时间相同再按标的代码字母序。
- 两个时刻都在成交这一行最右的时间格里，不另起一行，不另做卡。成交时刻用记录里的 `ts`，写在上面。信号时刻有 `signal_ts` 才写在下面，没有就不编。都写到秒，例如 `2026-11-25 00:00:00`。日线如果记的就是 `00:00:00`，照实写，不要编成盘中某一秒，也不要改成当地时区。不要再只显示 `11-25`。每个时刻够宽就日期和钟点同一行；窄了日期一行、钟点一行。
- 小字里的 N：有 `fill_n` 且不小于已经列出的笔数，就用 `fill_n`。没给 `fill_n`，或 `fill_n` 比列出的笔数还小，N 就是列出的笔数。列出的笔数少于 `fill_n` 时，再加一句：这里还不是全部。
- 只按拿到的列表分组。不要按 `fill_n` 在页面上补出没拿到的笔，也不要假装已经是全部。没有列出的笔时，小字不写，空态仍是「冻住之后还没有新的买卖。」
- 行高 ≥44px。标的不要省略号。窄了外层横向滚。组头命中 ≥44px。

复盘详情和自转沙箱展开列出的，就是截止之后的全部成交。两处读的是同一份冻住公开行，`fill_n` 就是这份列表的笔数。页面仍只按拿到的列表分组。列出的笔数少于 `fill_n` 时，才写「这里还不是全部」。

开发补字段（界面不改账本算法、不打开主网）：

1. `mark_day`（字符串）：冻住公开行（`sandbox.freezes[]`，以及这一颗详情里的冻住对象）。各标的现价来自同一天就写 `YYYY-MM-DD`；不同就写 `YYYY-MM-DD 至 YYYY-MM-DD`。没有现价就不给。
2. 页头 / 棋盘对照用的现金、权益、净盈亏、已实现、手里浮盈、佣金：必须是 **冻住截止之后** 口径。优先直接让公开行上的 `cash` / `equity` / `net_pnl` / `realized_pnl` / `unrealized_pnl` / `fees`（或现有同义键）表示这套数；若整段账本仍要保留，另给 `post_freeze_*` 展示键，界面只绑展示键。不要让前端自己从整段权益减起始冒充。
3. **按标的总盈亏（组头用）：** 冻住公开行增加 `fills_by_symbol[]`（推荐键名；也接受 `by_symbol[]` 若每项带齐下列字段）。每项至少：
   - `symbol`（字符串）
   - `net_pnl`（数字）：该标的对页头「冻住截止之后」净盈亏的贡献（接续仓 + 冻住后流水 + 现价浮盈 − 佣金等，与页头同口径的子集）。**禁止**前端把组内成交价 / 股数加总冒充。
   - 可选：`buy_n` / `sell_n` / `other_n` / `fill_n`（有则组头笔数可直接绑；没有则仍可从 `fills` 列表数）。
   - 缺某一标的的 `net_pnl`：组头该位写「—」，不要用 `books[].net_pnl`（整段仓）或成交价加总顶替。
   - 各标的 `net_pnl` 之和应与页头 `net_pnl` 对得上（允许浮点误差）；界面不负责校验相加。

### 5. 明确不做的流程

- 从 UI 打开 LIVE。`#self-improve-live` 不是开主网控件。
- 自转一键下单。第一沙箱不画下单席；第二沙箱只复盘已经记下的模拟成交。
- 把两个沙箱合成一份可交易总账。
- 把三条资产线的权益加总成可交易数字。
- 在脉冲显示模块网格。
- 把递归自我改进缩写成 RSI。
- 从唤醒对话框 POST `/v1/research`。
- 在 composer 里做调教管理面板（钉住 / 退役 / 种类筛）。`#pulse-memory` / `#pulse-memory-filters` / `#pulse-memory-list` / `#pulse-memory-note` 不是必须钩子，不要加回。
- 在 composer 里保留常驻 `#pulse-context` 容量圆环、`#pulse-self-improve`、`#pulse-quote-stream` 或 `#pulse-membership` 按钮。顶排只留 `#pulse-model`；上下文静默运行，仅在真正裁剪/蒸馏/折叠时在线程内轻声浮出 `.pulse-context-notice`。
- 为脉冲触发递归自我改进弹全屏/大模态对话框（改为对话线程内直接渲染 L3 轻玻璃审批卡 `.self-improve-card`）。
- 在 `quote_stream.state === "partial"`（例如币安公开流已连、本机盈透 TWS 未通）时笼统显示「已订阅」。必须显示「部分订阅」并分通道诚实写出未通原因。
- 为实时行情弹对话框；把实时行情开关放到小行星底栏，或做成第二颗发送、第二仪表盘。
- 研究 / 对照 / 续日线去调 `#sputnik-quote-stream`。这颗键只订关注名单、写短缓存，不会改研究档案，不会打开主网。
- 做研究面板 UI、档案仪表盘、或把 §12 诊断画成自转模块。盘口 / 档案 / 续写诊断只进脉冲对话短句。
- **自转主屏保留或新建 `#mod-mining-universe` /「挖因子宇宙」展览。** 能力改称**历史成员表**，只作后台/工具用语与脉冲只读问答，不是主屏大模块（§13）。
- **界面出现 `trial_run` / `research_mining_trial_run`。** 试用残留标废弃，数仓不读，UI 不画、不念路径。
- 从成员表入口一键拉约九千只、开回补、改停机限额、把花名册倒进关注名单、或打开主网。
- 模块标题继续写「选股宇宙」与历史成员表并列（易混）。本轮锁 `#mod-tape` 标题为**行情**。

### 6. 递归自我改进（对话内置轻玻璃审批卡 + 自转头部审计胶囊 · 2026-12-18 升级）

脉冲输入栏不再保留 `#pulse-self-improve` 按钮，也不再跳出大模态弹窗打断对话。递归自我改进对着**整台代理**（三条资产线或指定资产线），**先报备（含资源预估与权限清单）→ 人在对话内准许 → 跑 → 简报**；主网仍关、停机和限额不可碰。

```
脉冲对话主路径（内置 L3 轻玻璃报备审批卡，无大模态）
用户说「跑一轮递归自我改进」（或点极简建议芯片「跑一轮递归自我改进」）
  → 脉冲调用 propose_self_improve（默认整台代理三条资产线，或按用户指定资产线）
  → 直接在对话线程内渲染 L3 轻玻璃报备审批卡片 .self-improve-card[data-proposal-id][data-state="proposed"]
       卡头：眉题「递归自我改进 · 报备审批」+ 状态胶囊「待准许」
       内容：
         · 本次报备目标（.self-improve-card-target：如「整台代理 · 三条资产线」或指定资产线）
         · 资源预估（.self-improve-card-quote：时间、轮次、token、预估赛马、预估回测，tabular-nums）
         · 权限范围清单（.self-improve-card-scopes：列表）
         · 诚实边界声明（.self-improve-card-gates，静态固定）：
             「永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。」
       卡片底部直接操作（.self-improve-card-actions，热区 ≥44px）：
         · 主钮 .self-improve-card-grant「准许这一轮」（creek-700，非灯笼椒）
         · 幽灵钮 .self-improve-card-dismiss「暂不执行」（发丝 ghost）
  → 人点「暂不执行」：
       data-state="dismissed"；状态胶囊改「已暂缓」；操作钮收起；不开工、不改主网
  → 人点「准许这一轮」：
       派发 pulsar:self-improve-grant（detail.live === false）
       调用 grant_self_improve / POST /v1/self-improve/{id}/start（不 POST /v1/research，不改 live_enabled）
       卡片原位更新为 data-state="running"（状态胶囊「运行中」），隐藏审批双钮，展示当前运行进度 .self-improve-card-progress 与可选 ghost .self-improve-card-stop「停这一轮」
  → 执行中途断网、接口超时或本地服务重启（Phase 1 Batch 1C · 断点续跑态）：
       后端 SQLite 持久引擎已保存已完成步骤为 Checkpoint，开机自愈或重试耗尽后卡片更新为 data-state="interrupted"
       状态胶囊 .self-improve-card-state[data-state="interrupted"] 文案「已中断」（暖琥珀语义色：复用 --quote-partial-ink / --quote-partial-bg / --quote-partial-border，明确区分「运行中」溪水蓝与「执行失败」红椒色）
       进度与断点摘要 .self-improve-card-progress：写明中断原因与已保存步数，例：「执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。」（可列最后一个已完成步骤标签）
       操作区 .self-improve-card-actions（热区 ≥44px）：
         · 主钮 .self-improve-card-resume[data-action="si-resume"]「从断点继续」（L3 溪水主胶囊，点按调 POST /v1/self-improve/{stage_id}/resume，live: false，卡片平滑切回 running 并接回轮询；prefers-reduced-motion 瞬时切换）
         · 次钮 .self-improve-card-dismiss[data-action="si-dismiss"]「暂不继续」（次级玻璃描边，点按标为 dismissed，不开工、不改主网）
       prefers-reduced-transparency 时卡片与暖琥珀胶囊回退实色表面 + 明确描边
  → 本轮跑完：
       卡片更新 data-state="done"（状态胶囊「本轮完成」），在卡内或紧随渲染可展开阶段简报卡片 .self-improve-briefing-card
       <details> 展开可见：是否达成、胜出项、退回项、说明书去留、缺口明细
       界面里的 RSI 只指相对强弱指标；缺口写明缺什么，不编造舆情或真金

自转「尘埃云」头部审计与定时路径
  → 尘埃云模块头部右侧保留轻量状态胶囊 #self-improve-status（热区 ≥44px）
       展示当前状态 + 最近简报一句话摘要
       data-stage="" | proposed | running | interrupted | done | scheduled | paused | unread
       中文：尚无阶段 / 已报备 / 运行中 / 已中断 / 本轮完成 / 定时已开 / 定时已暂停 / 有简报未看
       其中 data-stage="interrupted" 时显示「递归自我改进 · 已中断」（暖琥珀提示）
       默认「递归自我改进 · 尚无阶段」。不是新模块。
  → 人点 #self-improve-status → 打开 #self-improve-dialog（L3 玻璃 sheet + 泡沫遮罩），专门用于审计历史简报、查看已中断阶段的已完成步骤列表与开关定时：
       · 历史阶段简报区 #self-improve-briefing 与 #self-improve-informed「看简报」（定时跑完后清掉「有简报未看」）
       · 待人准许的新公式 / 新马列表 #self-improve-horses（模型不能自己准许）
       · 定时控制脚 .self-improve-cadence：
           #self-improve-schedule 开关「按间隔报备」+ #self-improve-interval（1 小时 / 6 小时 / 24 小时 / 7 天）
           #self-improve-standing「已授权范围内定时开工」（须人明确勾选授权；没勾时到点只报备；勾了也永不开主网、不改停机和限额）
           #self-improve-pause 暂停定时 · #self-improve-stop 停这一轮
       · #self-improve-gates 固定边界文案 + #self-improve-live 保持未勾选且 disabled（不得自动打开主网）
```

### 7. 实时行情开关（迁入斯普特尼克 + 三态诚实 + 顶栏浮层同步 · 2026-12-18）

实时行情订阅开关从脉冲 `#composer` 彻底迁出，落户 **斯普特尼克「市场环境与关注名单」** 模块的 `.sputnik-watch-head` 区域（钩子 `#sputnik-quote-stream`），与「编辑」按钮 `#watchlist-edit-toggle` 并排（均 ≥44px 热区）。只订关注名单、写入短缓存，**不弹对话框，不改研究档案，不打开主网**。研究 / 对照 / 续日线不调这颗键。

**三态诚实展示（修复未连盈透 TWS 却显示「已订阅」的 bug）：**

依据后端字段 `state: "all" | "partial" | "stopped"` 与 `channels`（各通道连接态）、`not_subscribed`（未订上标的与原因）渲染：

| `state` | `#sputnik-quote-stream` 按钮文案与态 | 指示点 | 紧邻状态明细行 `#sputnik-quote-detail` | 顶栏行情微点 `#pill-tape` 与浮层 `#pop-tape` |
| --- | --- | --- | --- | --- |
| `stopped` | **「实时行情」**（`aria-pressed="false"`，未按下发丝胶囊） | 无 / 静点 | `hidden` | 静点；浮层标题「未开启」· 币安公开流：未开启 · 盈透 TWS：未开启 |
| `all` | **「关注行情 · 已订阅」**（`aria-pressed="true"`，溪水青按下态） | 6px 溪水青点 `--quote-dot-all` `#2BB8C4`/`#0E7490` | `hidden`（悬停提示两路均已连） | 溪水青点；浮层标题「全部已订阅」· 币安公开流：已连 · 盈透 TWS：已连 |
| `partial` | **「部分订阅」**（`aria-pressed="true"`，暖琥珀提示态；**严禁笼统写「已订阅」**） | 6px 暖琥珀点 `--quote-dot-partial` `#D97706` | **必显**安静暖琥珀行，如实写通道结果，例：**「仅币安已连 · 盈透 TWS 未通」**；可点击展开或悬停 `#sputnik-quote-missing` 查看 `not_subscribed[]`（未订上的美股/期货代码与原因，如「本机盈透 TWS 未连接」） | 暖琥珀点；浮层标题「部分订阅」· 币安公开流：已连 · 盈透 TWS：未通（动态按 `channels` 如实写）+ 附一行未订上提示 |

```
用户点 #sputnik-quote-stream（位于斯普特尼克 .sputnik-watch-head，与 #watchlist-edit-toggle 并排）
  → 忙碌态（data-busy="true"）：文案切「订阅中…」或「断开中…」；保留尺寸不跳动
  → state === "stopped" 时点按 → POST /v1/quote-stream/start
  → state === "all" 或 "partial" 时点按 → POST /v1/quote-stream/stop
  → 状态读取 GET /v1/quote-stream（及 overview.quote_stream）的 { state, running, channels, not_subscribed }
  → 兼容降级：若旧接口暂未下发 state，仅当 running === true 且两路均连上才显 all；若仅部分通道连上强制判 partial，禁止把单路连接写为「已订阅」
  → aria-label / title 固定语义：只订关注名单，写入短缓存，不会改研究档案，不会打开主网
```

### 8. 上下文管理静默化与整理提示（取代常驻 `#pulse-context` 圆环 · 2026-12-18）

常驻容量圆环 `#pulse-context` 从脉冲输入栏及自转小 Pulse 窗彻底移除。上下文状态平时静默在后台运行，不占输入栏视觉焦点，避免制造「电量焦虑」。

```
平时（无裁剪 / 无蒸馏 / 无折叠）
  → 输入栏不画 #pulse-context 圆环
  → overview.context / 聊天 result.context { used, budget, pressure, pressure_zh } 静默更新至 #pulse-model 的悬停提示（title / aria-description）：
       「当前模型：{模型名} · 上下文容量 {pct}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网。」
  → 缺字段时保持简洁模型提示，不编造预算

真正发生整理时（工具输出裁剪 / 记忆蒸馏 / 早期对话折叠）
  → 后端下发 context_notice / context.compacted（或 SSE type: "context_notice"）
  → 对话线程内轻声浮出一条轻量提示胶囊 .pulse-context-notice（role="status"，aria-live="polite"）：
       默认文案：「较早对话与工具细节已自动整理，关键经验已记入长期记忆」
       （若后端提供具体短句可展示，须简朴无黑话，不弹告警框、不用灯笼椒色）
  → 不阻断输入、不抢焦点、不打开主网
```

### 9. 模拟实盘两个沙箱（挂进小行星 · 见 §16）

> **已准许 · 2026-12-13 · §16：** 取消自转独立大模块「模拟实盘与复盘自进化」`#mod-paper` / `.mod-paper`。冻住、第二沙箱买卖、按标的流水，挂在**所属资产线板块头 + 该颗小行星审视层复盘**。卡面可有一句冻住后摘要；没冻住不假装有仓。第一沙箱只拉行情的说明收成**脚注级**，不占半屏。下文保留两个沙箱口径与仓表规则，DOM 宿主改到小行星；独立模块退出 `.board`。

监控不是下单席。不打开主网。聊天里没有真实下单席。**脉冲总览 / 推进诊断文案**见 §11。

两条分开写，不要合成一份总账：

1. **第一沙箱**：币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。（脚注级说明，挂板块头或审视层脚注）
2. **第二沙箱**：赢过现在最好的之后才进。策略冻住之后，新落下的真 K 线是第二段样本。代理只在这里买卖实测。完全模拟实盘：延迟（信号后下一根成交）、滑点、佣金。不打开主网。

板块头 / 审视层脚注固定写清两个沙箱，加上「回滚研究说明书不会回滚已经记下的成交」。

```
有 overview.sandbox
  → 摘要：第一只拉K线 · 第二实测 n 笔 · 冻住 n · 待下一根 n · 第二段样本 n 根 · 未开主网
       有字段才写数字，不编造
  → 展开：
       第一沙箱 · 只拉真K线（sandbox.first 有附注才追加，不替换固定句）
       第二沙箱 · 冻住后的新真K线才买卖实测
       冻住名单 sandbox.freezes[]：每条可展开小面板。空则写还没有冻住的策略。
       小面板页头与审视层复盘同一套字，一块字，不另做盈利卡、不新开研究面板：
         手头现金 {现金}　权益 {权益}　净盈亏 {带符号}
         净盈亏只算冻住截止之后：从那时带着的仓接续，走到现在。
         已实现 {带符号}　手里浮盈 {带符号}　佣金 {金额}
         已实现、手里浮盈、佣金也只算冻住截止之后。手里浮盈是还拿着的（现价 − 成本）× 股数。
         冻住截止 {cutoff_ts 那根 K 线的日期}。没有 cutoff_ts 就不写，不要改用 frozen_at。
         成交记到 {这颗最后一笔成交的日期}。没有成交就不写。
         现价用到 {mark_day}。研究档案最后一根的收盘，不是此刻盘中价。
         没给 mark_day：现价用到各标的自己档案的最后一根收盘，不是此刻盘中价。
         若有 last_replay_ts：对照指针 {日期}，不是这颗的估值日。不要写成「已经走到」。
         不要写「三项相加等于净盈亏」。不要写「含冻住前」「从第一笔算到现在」。
       表仍是同一个 `.book-stack`：圆点里的 B / S（读屏仍是买 / 卖，不要上下箭头）· 完整标的（禁止省略号）· 股数 · 成本 · 现价 / 成交价 · 盈亏 / 佣金 / 时间。冻住之后的买卖，两个时刻都在成交这一行最右：成交时刻在上，有 signal_ts 才在下面写信号时刻。都写到秒，例如 2026-11-25 00:00:00；日线记的 00:00:00 照实写。窄了每个时刻分成日期一行、钟点一行。行高 ≥44px。溪水底。
       题改为「冻住截止前带着的仓」。小字：股数和成本停在冻住截止之前，后面的买卖从这里接续。现价仍是档案最后一根收盘。不要和页头净盈亏加在一起。盈亏格只用这一手浮盈。
       「现在持仓」小字：盈亏是这一手。主数字是这一手浮盈。以前实现的盈亏绝对值 ≥ 0.5 时，格内写「以前卖掉的」，金额另起一行。不要加进主数字。佣金不进这一格。窄了不裁金额。
       「冻住之后的买卖」仍在这张表里，按标的收成一组，不另做卡。组头：可见 `.book-group-chevron` + 完整标的 + 买 n 笔 · 卖 n 笔 + `.book-group-pnl`（该标的冻住后总盈亏，绑 `fills_by_symbol[].net_pnl`，禁止成交价加总）。**首次进入默认收起**；`button.book-group-head.book-group-toggle` **只靠点击**切换，`aria-expanded` 跟点击走。同一沙箱面板会话内点开过的组（键建议 `freeze_id|symbol`）重绘后仍保持展开，直到人再点收起或收起面板。展开后鼠标移开仍保持展开。**禁止** hover / mouseenter 展开、mouseleave 收起。复盘与本面板同一套。组内由近到远；组与组按该组最近一笔由近到远。小字：共 {N} 笔，按标的收在一起，近的在前。这是流水，不是盈利。列出的笔数少于 fill_n 时才写「这里还不是全部。」只按拿到的列表分组。这里列出的就是截止之后的全部成交，fill_n 就是这份列表的笔数。
       持仓（三条资产线分账，属于第二沙箱）
       成交复盘（orders/fills 里 sandbox=second；没标则算第二沙箱）
       审计
  → 复盘空态：还没有第二沙箱成交。赢过现在最好的之后才冻住策略，在新落下的真 K 线上买卖实测。聊天里没有下单席。

缺 overview.sandbox
  → 摘要退回：成交 n 笔 · 持仓 n · 三条资产线分账
  → 展开退回：持仓 · 成交复盘 · 审计
  → 复盘空态退回：还没有模拟成交。赢过现在最好的之后会自动记入，不从这里下单。

成交行
  → 买卖图标 · 资产线角标 · 标的（完整代码，GOOGL / SPY 不得裁成 G... / S...）· 股数（美股写整数「n 股」，优先 `shares`）· 成交价 · 佣金 · 时间
  → 有字段才追加：沙箱名 · 延迟 n 根（0 根写当根成交）· 滑点 n bp · 中间价 mid_price
  → 不编造成交、不打开主网、不画下单 CTA
```

回滚研究说明书 ≠ 回滚成交。三条资产线分账。RSI 在本模块不出现。

### 10. 假设组建上限与脉冲确认小行星

本轮**只定对话口径与闸门反馈**。确认与调高上限都在脉冲线程完成。**本轮无界面改动**：不改 `index.html` 控件、不加自转棋盘「未确认」角标、不做上限设置页、不弹第二层 alertdialog（停机对话框除外）。事实进机器人气泡；可选一枚紧凑线程内事实卡（与报备卡同族），不是仪表盘。

#### 默认上限（用户可见数字）

| 键（协议） | 默认 | 用户怎么说 |
| --- | --- | --- |
| `formulas_per_factor` | 3 | 一条因子最多 3 个已准许公式 |
| `new_asteroids_per_sleeve_round` | 4 | 每条资产线每一轮最多新组 4 张小行星 |
| `unconfirmed_pending_max` | 8 | 未确认最多挂 8 张 |
| `backtests_per_round` | 4 | 一轮最多回测 4 张 |
| `formula_proposals_open` | 3 | 未准许新公式同时最多报备 3 条 |

外环（含递归自我改进）与代理**不得**自己把这些数抬高。人在脉冲说准许后，本会话生效；重启后是否保留由内核定，界面不假装已落盘。

#### 10a. 确认小行星进回测 / 晋升（脉冲对话）

确认是闸门，不是第二套审视层。人可以说「确认这几张」「准这张进回测」「这三张可以晋升对照」；也可先问「还有哪些没确认」。

```
用户：确认… / 准…进回测 / 还有哪些没确认
  → 路由 list_pending_asteroids 或 confirm_asteroids
  → 不打开 alertdialog；不强迫点开自转小行星
  → 回复用短句 + 名单（名字优先，id muted 可跟在括号）
  → 可选事实卡 kicker「确认」：已确认 n · 未确认还挂 m · 本轮回测名额剩 k
```

**成功（全部点名的都确认了）**

> 已确认：{名1}、{名2}。可以进回测（或对照晋升）。本轮回测名额还剩 {k} 张。未确认还挂 {m} 张。

单张：

> 已确认「{名}」。可以进回测。未确认还挂 {m} 张。

**部分成功（点名里有的已确认、有的还不行）**

> 已确认：{名…}。还差确认：{名…}（原因各跟一句：找不到 / 已确认过 / 不在挂起名单）。未确认还挂 {m} 张。

**还差确认（用户想回测/晋升，但名单里仍有未确认，或点名的还没确认）**

> 还没确认，不能进回测。未确认：{名1}、{名2}。你可以说「确认这几张」或点名「准「{名}」进回测」。

晋升同口径，把「回测」换成「对照晋升」即可；不要写「过门」。

**已满 · 未确认挂起（确认本身撞 `unconfirmed_pending_max` 不发生；是新组时撞——见 10c。确认成功后挂起减少。）**

若本轮回测名额已满（`backtests_per_round`）：

> 本轮回测名额已满（最多 4 张）。已确认的先挂着；下一轮再说，或先说「调高本轮回测上限到 {n}」。

若用户点名的 id 全部无效：

> 没对上要确认的小行星。可以说「还有哪些没确认」，或报名字。

#### 10b. 报备调高上限 → 人准许 → 生效

对齐「报备新马 → 准许」节奏：代理先报备，人说准许后才改数。不弹对话框。递归自我改进写全称；它也不能擅自抬高。

```
代理发现需要更高上限，或用户说「把未确认上限调到 12」
  → propose_assembly_limit：报备 lim_id、哪一项、旧值→新值、为什么
  → 回复（报备态，未生效）：
       想把「{上限中文名}」从 {旧} 调到 {新}。理由：{一句}。
       说「准许」后生效。递归自我改进和外环不能自己抬高。
  → 用户：「准许」/「准」「可以」且对准这条报备
  → grant_assembly_limit
  → 回复（生效）：
       已准许。「{上限中文名}」现在是 {新}（原先 {旧}）。本会话生效。
  → 用户拒绝 / 取消：
       好，维持 {旧}。需要时再说要调哪一项。
```

人主动调高、没有事先报备时：代理仍先走报备句（同一口径），等下一句准许；不要静默改数。

查当前上限：

> 现在的组建上限：因子公式 {a}；每资产线每轮新组 {b}；未确认挂起 {c}；每轮回测 {d}；未准许公式报备 {e}。要调高哪一项，直接说目标数字。

#### 10c. 撞上限（短、可行动）

一句说清：哪条满了、当前/上限、下一步。不要长篇说明书。

| 撞哪条 | 代理怎么说 |
| --- | --- |
| 因子已准许公式 | 「{因子名}」已有 {n}/{cap} 个已准许公式，不能再加。可以说「把这条因子的公式上限调到 {建议}」。 |
| 本资产线本轮新组 | {资产线中文} 这一轮已新组 {n}/{cap} 张小行星。可以说「确认几张」腾出名额，或「把每轮新组上限调到 {建议}」。 |
| 未确认挂起 | 未确认已挂 {n}/{cap} 张，不能再组新的。先说「确认这几张」或「还有哪些没确认」；要抬高就说「把未确认上限调到 {建议}」。 |
| 本轮回测 | 本轮已回测 {n}/{cap} 张。下一轮再来，或说「把本轮回测上限调到 {建议}」。 |
| 未准许公式报备 | 待准许的新公式已有 {n}/{cap} 条。先准许或撤回一条，或说「把同时报备上限调到 {建议}」。 |

资产线中文：BTC 现货 / 美股 / 美股期货。不要写 sleeve。建议数字由代理给一个具体整数（通常旧值+适量），人仍可改口报别的数。

#### 10d. 自转棋盘（本轮明确不做）

**不加占坑角标。** 不在等大卡上加「未确认」角标、不在底栏加「确认进回测」、不做上限仪表。

#### 10e. 与尘埃云漏斗的分工（已准许 · 2026-12-10）

初筛回测改在尘埃云展开层（§14）。人看完对照现任冠军的回测，或看完一份说得清的族内赛季结论，再确认升为小行星。棋盘不再收「还没回测、先占一张」的卡。

本节 §10a–10c 的上限数字和报备口吻仍可在对话里用，对准**已经升上棋盘的策略包**再说下一轮回测名额。用户可见句不得再说「升上去还不会进回测」，也不得说「先占一张小行星再回测」。未回测不得出现在棋盘，也不得出现在脉冲问候下的小行星排。未确认的不进棋盘，不是加一枚「未确认」芯片。上限数学本轮不改。

### 11. 第二沙箱对照总览与诊断（脉冲文案）

本轮**只定脉冲可见文案与字段中文名**，给 `format_overview` / `format_second_sandbox`（及同类总览口述）落地。**本轮无界面改动**：不改 `index.html`、不加自转棋盘控件、不改 §9 展开面板结构。事实进机器人气泡；可选一枚紧凑线程内事实卡（kicker「第二沙箱」），不是仪表盘、不画三列。

背景（对人说清楚）：第二段样本短，是因为策略冻住之后落下的真 K 线还不够。总览要让人一眼看到：冻住几条、各资产线第二段几根、为何没推进。不编 K 线；不读短缓存进第二段；样本够长之前不开盈透纸面；不打开主网。界面里的 RSI 只指相对强弱；递归自我改进写全称（本段诊断一般不提外环，除非用户问说明书）。

#### 11a. 总览里「第二沙箱」一段应出现的事实

有 `overview.sandbox` 且 `freezes` 非空时，脉冲总览在主网/停机/账本之后、实时行情之前，口述下面这些（有字段才写数字，不编造）。中文名固定；协议键给开发看，不念给用户。

| 顺序 | 字段中文名 | 协议键（参考） | 怎么说 |
| --- | --- | --- | --- |
| 1 | 冻住条数 | `sandbox.freeze_n` 或 `freezes.length` | 「冻住 {n} 条。」 |
| 2 | 各资产线第二段根数 | 按 `freezes[].sleeve_id` 汇总 `second_sample_n` | 「BTC 现货第二段 {a} 根 · 美股 {b} 根 · 美股期货 {c} 根。」没有该线冻住时写「0 根」或省略该段，二选一在实现里定死，不要一会儿省略一会儿写 0。**推荐**：三条都写，没有就 0。 |
| 3 | 第二段样本合计 | `sandbox.second_sample_n` | 「合计 {n} 根。」可与上一行同句。 |
| 4 | 待下一根 | `sandbox.pending_n` | 有才写：「待下一根 {n}。」 |
| 5 | 第二实测笔数 | 第二沙箱成交条数（`orders`/`fills` 且 sandbox=second；或各 freeze 的 `fill_n` 之和） | 「第二实测 {n} 笔。」 |
| 6 | 为何没推进 | 最近一次推进的 `skipped[].reason` 汇总；或各 freeze 当前可诊断原因 | 用 §11b 短句。键名 `no_new_bars` / `unqualified` / `not_paper` / `no_local_tape` **不念给用户**，只出中文。 |
| 7 | 是否在跟进 | `sandbox.auto_follow` | 真 → §11b「还在跟进」句；假 → 可不写，或「这一轮没有自动跟进。」 |
| 8 | 诚实收口 | （固定） | 「对照还在变长，不会拿去准许盈透纸面。第一沙箱只拉行情。未开主网。」样本已经够长、产品另有准许时再改这句；本阶段保持这句。 |

缺 `overview.sandbox` 或 `freezes` 为空：

> 还没有冻住的对照。赢过现在最好的之后才会冻住，再在新落下的真 K 线上买卖实测。

可选：用户追问「哪几条冻住了」时，按条补一行（名字优先，id muted）：「{名} · {资产线中文} · 第二段 {n} 根 · {推进短句}。」资产线中文：BTC 现货 / 美股 / 美股期货。不要写 sleeve。

#### 11b. 冻结模板短句

键 → 中文短句。用于总览「为何没推进」、以及 `advance_second_sandbox` 回复。一句说清状态；可行动提示另起一句，不要堆黑话。

| 情况 | 键（内部） | 冻结短句 |
| --- | --- | --- |
| 有新样本 | （walked 且 `second_sample_n` > 0；或本轮有成交） | 「{名}」{资产线}：第二段已有 {n} 根真 K 线。{有成交：本轮模拟成交 {fills} 笔。}{有样本无成交：信号没变，没有新成交。} |
| 没有新K线 | `no_new_bars` | 「{名}」{资产线}：冻住之后还没有新的真 K 线，没有编成交。 |
| 档案不合格跳过 | `unqualified` | 「{名}」{资产线}：研究档案不合格，跳过对照。没有改这份已存的 K 线，也没有补造 K 线。{有标的：涉及 {符号…}。} |
| 还在跟进 | `auto_follow` 真；或 `pending` / 待下一根 | 服务会自己跟进对照。还在等下一根真 K 线落下来。 |
| 还没晋级模拟实盘 | `not_paper` | 「{名}」还没晋级到模拟实盘，不成交。 |
| 本机没有已存真K线 | `no_local_tape` | 「{名}」{资产线}：本机没有已存真 K 线，不成交。通道断了也不会编。 |
| 推进忙 | `busy` | 对照正在跟进，这一轮先跳过。 |

推进工具收口（整次 `advance_second_sandbox`）：

> 第二沙箱对照走完。模拟成交 {fills} 笔，跳过 {skipped} 条。第一沙箱只拉行情，没有把单送到币安或盈透，没有开主网。

其后按原因分组追加 §11b 短句（同因可合并名单，最多点名 6 个）。有简报：

> 对照简报 {n} 份。递归自我改进报备仍待人准许。

（仅当本轮确实产出了外环相关简报时才写「递归自我改进」全称；不要为了凑字写。）

续线提示（仅在 `no_new_bars` 或第二段合计仍短、且用户问「怎么办」时追加，不塞进每次总览）：

> 美股和美股期货续线须人开 TWS；币安小时线可本机续。不要读短缓存当第二段。样本够长之前不开盈透纸面。

#### 11c. 本轮无界面改动

**本轮无界面改动。** 不改 `src/pulsar/api/static/index.html`，不改自转 `#paper-body` / 冻住小面板布局，不加脉冲控件。§9 自转摘要仍可用现有句；脉冲总览与推进回复以本节约为准，由开发改 `format_overview` / `format_second_sandbox`（或等价层）。

#### 11d. 给开发交接清单

1. **改文案层，不改晋升 / 冻结切点 / 主网。** 不编 K 线；第二段仍只读冻住时刻之后的研究真 K 线；不读短缓存。
2. **`format_overview`**：有冻住时按 §11a 顺序写出；按资产线汇总第二段根数（推荐三线都出现）；带诚实收口句。
3. **`format_second_sandbox`**：对齐 §11b 短句；`no_new_bars` / `unqualified` / `not_paper` / `no_local_tape` / `busy` 键不念给用户。
4. **展示字段（有则更好，缺则降级）**：`sandbox.by_sleeve` 或从 `freezes[]` 自行汇总 `{sleeve_id → second_sample_n}`；可选 `sandbox.last_skip_summary`（按 reason 计数）。缺字段时仍用现有 `freezes[].second_sample_n` + `skipped[]` 拼出同样中文。
5. **线程事实卡（可选）**：kicker「第二沙箱」；冻住 n · 三线第二段根数 · 第二实测 n · 一句推进原因。不是仪表盘。
6. **测试**：冻住 0；三线各有根数；纯 `no_new_bars`；纯 `unqualified`；有样本无成交；`auto_follow` 开/关。断言中文里出现「第二段」「没有新的真 K 线」「研究档案不合格」，不出现「过门」「真宇宙」「风控」，不把递归自我改进写成 RSI。
7. **明确不做**：不改 `index.html`；不开主网；不开盈透纸面；不改冻结切点；不把短缓存算进第二段。

### 12. 研究档案 / 续写缺口诊断（脉冲文案）

本轮**只定脉冲可见短句**，给人问「盘口怎么了 / 为何没续上 / 档案合格吗」时，代理用工具回报。落地在 `format_*` / qualify 读口 / 续写工具回复层。**本轮无界面改动**：不改 `src/pulsar/api/static/index.html`，不加研究面板、不加自转控件、不弹对话框。事实进机器人气泡；可选一枚紧凑线程内事实卡（kicker「研究档案」或「续写」），不是仪表盘。

与 §11 的关系：第二沙箱因档案不合格而跳过对照，仍用 §11b「研究档案不合格，跳过对照…」。本节约的是人**直接问盘口 / 档案 / 续写**时的口述。不要把短缓存当成研究档案；不要用上一屏报价当 K 线；不编 K 线；不打开主网。界面里的 RSI 只指相对强弱。不要写「过门」「真宇宙」「风控」。协议键（`missing` / `unqualified` / `tws_unavailable` 等）**不念给用户**，只出中文。

#### 12a. 问什么 → 回什么

| 用户说法（例） | 工具 / 读口 | 回复用 |
| --- | --- | --- |
| 盘口怎么了 / 这条线有没有真K线 | qualify 读口 / 拉真K线结果 | §12b 档案态 + 若通道断了用 §12d |
| 档案合格吗 / 这份研究档案行不行 | `read_research_archive` / `qualify_research_bars` | §12b；不合格必须带人话原因 §12c |
| 为何没续上 / 续日线怎么没动 | `extend_us_equity_daily` / `extend_mes_daily` / `extend_btcusdt_hourly` | §12e |
| 开工时通道断了吗 | 研究开工拉此刻真K线的回退结果 | §12d |

资产线中文：BTC 现货 / 美股 / 美股期货。标的优先写代码（SPY、MES、BTCUSDT）。盘源中文固定：`真K线` / `TWS` / `已存真K线` / `合成`（合成不得扮成真盘）。

#### 12b. 研究档案状态（冻结短句）

| 情况 | 键（内部） | 冻结短句 |
| --- | --- | --- |
| 合格 | `ok` / `state=ok` | 「{符号}」{资产线}：研究档案合格。共 {n} 根，最后一根到 {as_of}。盘源 {盘源中文}。 |
| 缺盘 | `missing` / `no_local_tape`（读档案时） | 「{符号}」{资产线}：本机没有研究档案（缺盘）。没有编 K 线，这条线先不跑。 |
| 不合格 | `unqualified` / `state=unqualified` | 「{符号}」{资产线}：研究档案不合格，不上送对照。原因：{人话原因，见 §12c}。没有改这份已存的 K 线，也没有补造。 |
| 多标的汇总（合格） | — | {资产线}：合格 {ok_n} 只 · 缺盘 {missing_n} 只 · 不合格 {bad_n} 只。不合格的点名最多 6 个，原因跟人话。 |
| 空问（没点名标的） | — | 要看档案，先说标的或资产线。例如「SPY 档案合格吗」或「美股盘口怎么了」。 |

合格句里若盘源是「已存真K线」，必须再跟一句过时说明（§12d），不能只说合格假装是此刻通道。

#### 12c. 不合格原因（人话，禁止念键名）

来自 `qualify_research_bars` 的 `reasons[].code` → 用户可见 `note`。已有中文可直接用；没有 note 时用下表。多条原因用顿号或分号串起，最多 4 条；可附「约 {count} 处」若有 count。

| 键（内部） | 人话 |
| --- | --- |
| `empty` | 没有 K 线 |
| `duplicate_ts` | 有重复时间 |
| `out_of_order` | 时间倒序 |
| `inverted_ohlc` | 高低价写反 |
| `non_positive` | 价格不是正数 |
| `missing_timezone` | 没有时区 |
| `missing_session` | 中间缺了行情 |

示例：

> 「SPY」美股：研究档案不合格，不上送对照。原因：有重复时间；中间缺了行情。没有改这份已存的 K 线，也没有补造。

#### 12d. 通道断了 → 已存真K线并写明过时（D036）

开工要拉此刻真 K 线。通道断了才退回已存；已存仍是真 OHLCV，但必须写明过时，不当成此刻成交价。没有已存就不跑那条线。合成仍打「合成」，不得改口成真盘。

| 情况 | 键（内部，参考） | 冻结短句 |
| --- | --- | --- |
| 通道通，拉到此刻 | live / `binance_public` / `ibkr` | {资产线}「{符号}」：已拉到此刻真 K 线，最后一根到 {as_of}。盘源 {真K线/TWS}。 |
| 通道断，有已存 | stale / `binance_stored` / `ibkr_stored` | {资产线}「{符号}」：通道断了，改用本机已存真 K 线，并写明过时。最后一根到 {as_of}。不当成此刻成交价。没有编 K 线。 |
| 通道断，无已存 | missing + channel down | {资产线}「{符号}」：通道断了，本机也没有已存真 K 线。这条线先不跑，没有编。 |
| 合成（不得冒充） | `synthetic` | {资产线}「{符号}」：这是合成盘口，不是真 K 线。没有补造去冒充实盘。 |

多条资产线时逐线各一句；不要合成一句假总盘。

#### 12e. 续写结果（冻结短句）

续写只追加本机最后一根之后，不整段重拉，不覆盖已有研究棒，不读短缓存，不晋级，不开主网/纸面。美股与 MES 续线须人开 TWS；币安小时线可本机续。

| 情况 | 键（内部） | 冻结短句 |
| --- | --- | --- |
| 续上了 | `ok`（`extended_n` > 0） | {资产线} 续上了：追加 {extended_n} 根，续到 {as_of}。没有开主网，没有晋级。 |
| 已经最新 | `up_to_date` | {资产线} 已经续到最新已完成交易日（或小时），不用再拉。 |
| 缺盘无法续 | `no_local_tape` | {资产线} 本机没有可续的研究档案（缺盘）。先要有一段已存真 K 线，才能往后追加。没有编。 |
| TWS 不可用 | `tws_unavailable` | 美股 / 美股期货续线要人开 TWS。现在通道不可用，没有假装续上。 |
| 币安不可用 | `binance_unavailable` | 币安小时线通道不可用，没有假装续上。本机有已存就仍用已存并写明过时；没有已存这条线先不跑。 |
| 续写失败 | `extend_failed` | {资产线} 续写失败{有错误：：人话一句}。缺口已记下，没有编价格，没有假装续上。 |
| 续写没续全 | `extend_incomplete` | {资产线} 续写没续全：目标到 {needed_through}，这次没有追加到目标。缺口已记下。 |
| 档案受保护 | `research_archive_protected` | 研究档案受保护，这次追加没有写进去。没有覆盖已有棒。 |
| MES 禁拼接 | `mes_must_not_splice` | MES 必须纯 MES，不能和 ES 拼。这次没有续。 |
| 数据目录未接 | `missing_data_dir` | 本机数据目录还没接上，没法续写。 |
| 美股批量收口 | （`extended_n` / `failed_n` / `skipped_n`） | 美股日线：续上 {extended_n} 只，失败 {failed_n} 只，跳过 {skipped_n} 只。{失败点名最多 6 个}。没有开纸面，没有晋级。 |

用户追问「怎么办」时才追加（不塞进每次回报）：

> 美股和美股期货续线须人开 TWS；币安小时线可本机续。不要读短缓存当研究档案。样本够长之前不开盈透纸面。

#### 12f. 本轮无界面改动

**本轮无界面改动。** 不改 `src/pulsar/api/static/index.html`。不做研究面板服务、不加自转「档案」模块、不加脉冲控件、不弹第二层对话框。可选事实卡 kicker：「研究档案」（合格/缺盘/不合格一句）或「续写」（续上/失败/通道不可用一句）。

#### 12g. 给开发交接清单

1. **改文案层**（`chat.format_*` 或续写/qualify 回复拼句），**不改**晋升数学、冻结切点、主网、短缓存边界。
2. **缺盘 ≠ 不合格**：`missing` 用 §12b 缺盘句；`unqualified` 必须带 §12c 人话原因；键名不进用户可见字符串。
3. **通道断 + 已存**：凡盘源落到 `*_stored` / stale，必须出现「过时」和「不当成此刻成交价」；没有已存用不跑句，不偷偷用合成去晋升。
4. **续写工具**：`extend_*` 的 `reason` 对齐 §12e；美股批量用收口句；失败点名最多 6。
5. **与 §11 分工**：第二沙箱跳过仍用 §11b；人问档案/续写用本节约。回测因不合格没跑成：可沿用现有「回测没有跑成：{人话}。没有改这份已存的K线…」，原因同样走 §12c。
6. **测试断言**：缺盘；不合格（重复时间 / 缺行情）；续写 `tws_unavailable` / `binance_unavailable` / `up_to_date` / `ok`；通道断用已存出现「过时」。中文不出现「过门」「真宇宙」「风控」，不把递归自我改进写成 RSI，不把 `missing`/`unqualified`/`tws_unavailable` 键名念给用户。
7. **明确不做**：不改 `index.html`；不做研究面板；不开主网；不开盈透纸面；不读短缓存进研究档案；不编 K 线。

### 13. 历史成员表（脉冲只读 · 自转藏展览）

人已拍板数仓方案（`docs/architecture/data-warehouse.md` §8）。本节约**界面与文案真源**；不改晋升数学、不停机限额、不开主网。正式名：**历史成员表**（目录仍 `membership`）。对人可叫「数据后台」。旧主屏「挖因子宇宙」废。

#### 13a. 自转：藏掉展览

| 钩子 | 动作 |
| --- | --- |
| `#mod-mining-universe` | **从自转主屏去掉**（删 DOM 或永久 `hidden` + 不进棋盘布局；优先删）。 |
| 子钩子一并卸 | `#mining-as-of` · `#mining-n` · `#mining-relation` · `#mining-channels` · `#mining-gaps` · `#mining-filter` · `#mining-members` · `#mining-empty` · `.mod-mining` · 该块上的 `.universe-kicker` |
| 棋盘 CSS | 去掉 `grid-area: mining` / `.mod-mining` 占位，勿留空槽 |

历史成员表**不是**自转大模块。运维覆盖看 **§13h 数据后台整页**（顶栏轻入口，不占棋盘格）。

若页面别处仍需一句只读说明（例如对话空态），固定短句：

> 历史成员表按研究时点点名。不能加入关注，不能出票，不能拿来比谁赢。

禁止再写「挖因子宇宙」「宽样本股票池展览」「选股宇宙（宽样本）」。

#### 13b. 行情模块改名（去混）

`#mod-tape` 模块标题锁 **行情**。界面不再写「选股宇宙」（易与历史成员表并成两种「宇宙」）。

| 位置 | 旧（废） | 新（锁） |
| --- | --- | --- |
| `#mod-tape` `h2` | 选股宇宙 | **行情** |
| `.universe-kicker`（行情块） | 关注 · 出票 | **关注**（已准许 2026-12-10。勿写「出票」，勿写「宇宙」） |
| `#tape-watchlist` `aria-label` | 选股宇宙 | **关注名单** |
| 搜索/加入输入 `aria-label` | 加入选股宇宙 / 各线单独「加入关注」 | **搜索或加入关注代码**（`#tape-search-input`，placeholder「搜索或加入代码，如 NVDA、ETHUSDT、MES」；联想 `#tape-suggest` 见 §15g） |
| `module-note` | 「按因子出的票」/「市场条和关注名单…」 | **已准许（2026-12-12 §15）：**「这是关注名单，用来盯盘。主标的在各资产线第一行。初筛在回测和模拟实盘里做，不在这里出票。历史成员表是另一套只读花名册，不在这里展览。」勿写「按因子出票」、勿提市场条/热点 |

**已准许（2026-12-10）。** 删掉「按因子出票」分组，停止展示 `tape.picks`。

**已准许（2026-12-12 · 行情第 1 步瘦身）。** `#mod-tape` **只留** `#tape-watchlist` 关注名单；**删除** `#tape-markets`、`#tape-movers`。主标的留在各资产线关注第一行，安静「主」标记。舆情 `#tape-sentiment` 沉到模块底部，`<details>` 默认折叠。初筛仍由尘埃云回测和模拟实盘自己做。细则与给开发范围见 **§15**。历史成员表那句「不能出票」留着，指花名册不能拿来点名买卖，不是行情 kicker。

#### 13c. 脉冲：只读问（极空不破 · 2026-12-18 撤输入栏常驻钮）

主路径是**自然对话**：人直接说「成员覆盖」「as_of 有多少」「缺口尾巴」→ 路由只读工具 → 回复 + 可选线程事实卡 `#fact-membership`。原输入栏按钮 `#pulse-membership` 已从 `.composer-chrome` 彻底撤除；可在脉冲空态极简建议芯片区视需要提供只读问句建议，不另加常驻工具按钮。

| 钩子 | 形态 | 行为 | 禁止 |
| --- | --- | --- | --- |
| ~~`#pulse-membership`~~ | **已从 `.composer-chrome` 撤除（2026-12-18）** | 改为自然对话提问 | 恢复常驻输入栏按钮；一键拉约九千只；`live_pull`；改 kill/limits；开主网；把名单倒进关注 |
| `#fact-membership` | 线程内紧凑事实卡（控制层玻璃延伸，不是第三仪表盘） | 工具返回后 clone / 填值；kicker「历史成员表」 | 可点成员按钮晋级；trial_run 路径；全量成员网格 |

建议预填问句（可轮换，朴实）：

- 「美股历史成员，按研究时点 as_of 有多少只？」
- 「本机研究档成员覆盖到哪天？」
- 「美股缺口尾巴最近几条？」

#### 13d. 冻结短句（工具回复）

协议键不念给用户。经 `datawarehouse` 门面或现有只读读口。

| 问 | 键 / 工具（内部） | 冻结短句 |
| --- | --- | --- |
| as_of 人数 | `membership_as_of` | {资产线} 历史成员表：研究时点 {as_of} 共 {n} 只。这是花名册，不是关注名单。不能加入关注，不能出票，不能拿来比谁赢。 |
| 覆盖 | `tape_coverage` | {资产线} 本机研究档已有 {covered_n} 只有真 K 线，覆盖到 {last_as_of}。没有日线的名字不能挑来买卖。 |
| 缺口尾巴 | `gaps_tail` | {资产线} 缺口尾巴（最近 {limit} 条）：{一句摘要或点名最多 6}。缺价写缺口，不编 K 线。 |
| 加密/期货尚无表 | 薄表未落 | {资产线}：还没有历史成员表。研究主品种是 {符号}。这不是股票花名册。 |
| 拒绝写/拉全量 | — | 历史成员表只读。不会从这里拉全量，不会开主网，不会改停机和限额。 |

诚实收口（有数字时也可跟一句）：

> 宽样本花名册不会自动晋级，也不会倒进盯盘关注。

#### 13e. 事实卡 DOM

```
.fact-card#fact-membership 或 .fact-card[data-kind="membership"]
  .fact-kicker →「历史成员表」
  #membership-as-of → 研究时点
  #membership-n → 人数（tabular）
  #membership-coverage → 覆盖一句（可选）
  #membership-gaps → 缺口尾巴一句（可选）
  .fact-note → 固定：「不能加入关注，不能出票，不能拿来比谁赢。」
```

缺字段写「—」，不编。**禁止**卡内可点股票按钮、筛选大表、回补 CTA、trial_run 字样。

#### 13f. trial_run

`data/universe/us_equity/research_mining_trial_run/` 及同类试用残留：**界面永不出现**（不写路径、不做模块、不进事实卡、不进 aria）。废弃数据，数仓门面不读；清理另轮。

#### 13g. 藏展览给开发三句（已定）

1. 自转删掉 `#mod-mining-universe` 整块；`#mod-tape` 标题改「行情」，去掉「选股宇宙」文案。
2. 脉冲可加 `#pulse-membership`（只读问）+ 工具短句/ `#fact-membership`；禁止拉全量、开主网、改停机限额。
3. 任何 UI 字符串与 DOM 不得出现 `trial_run` / 「挖因子宇宙」。

#### 13h. 斯普特尼克（Sputnik · 原数据后台升级 · 2026-12-15）

「数据后台」升级并更名为 **斯普特尼克（Sputnik）**。人查看市场环境、管理关注名单、核查档案与缺口、查阅投研情报与基本面概况时开本页。**后端路由仍保留 `/v1/datawarehouse`（不改后端路由名字）。** 协议真源：`docs/architecture/data-warehouse.md`。本节约**入口、五块结构、关注编辑态、DOM、文案与展示口径**；不改晋升 / 停机限额 / 主网。

##### 入口与兼容钩子（锁）

| 项 | 决定 |
| --- | --- |
| 主入口 | **顶栏轻量入口** `#chrome-datawarehouse[data-surface="sputnik"]`（`aria-controls="page-datawarehouse"`），**不占棋盘模块格**：在**脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊**（不展示文字，`aria-label="斯普特尼克"`，命中热区 ≥44px）；**仅在点击进入斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时**平滑展开「**斯普特尼克**」文字（≤900px 窄屏仍收成 `S1` 图标以免挤压顶栏） |
| 顶栏互斥选中态（2026-12-20） | 进入斯普特尼克（`html[data-view="datawarehouse"]`）时顶栏仅保留单一选中态：中间 `.mode-switch` 的「脉冲 Pulse」与「自转 Spinning」均为 `aria-pressed="false"`，滑块 `.mode-thumb` 淡出微收起（`opacity: 0; transform: translateX(var(--thumb-x, 100%)) scale(0.92)`，减少动态无动画直接隐去），仅右侧 `#chrome-datawarehouse` 高亮 `aria-pressed="true"` 并展开文字 |
| 三入口直接互切 | 在斯普特尼克页点「脉冲 Pulse」直接退出斯普特尼克回到脉冲；点「自转 Spinning」直接退出斯普特尼克回到自转棋盘 |
| 脉冲跳转 | 脉冲点顶栏 `S1` 卫星胶囊即揭开斯普特尼克整页（`?view=datawarehouse`），同时记住 `sputnikReturnMode = "pulse"`；**禁止**在脉冲 composer / 问候区再画第二入口胶囊 |
| 深链 | `?view=datawarehouse`（兼容识别 `?view=sputnik` 映射同页；可与 `?mode=spinning` 同用；后端路由 `/v1/datawarehouse` 不变）。`localStorage["pulsar.ui.view"]` = `board` \| `datawarehouse`；默认 `board`。关页写回 `board`。 |
| 关页（2026-12-20 极简收口） | **移除页内右上角 `#datawarehouse-close`（「回到自转 / 回到脉冲」）按钮**。退出斯普特尼克直接点击顶栏「脉冲 Pulse」/「自转 Spinning」胶囊，或按键盘 `Escape` 键（`Escape` 按 `sputnikReturnMode` 回到进入前的模式，直达/刷新默认回到自转）。 |
| 禁止 | 做成 `#mod-*` 棋盘格；脉冲 composer 第二入口；顶栏塞 6px 状态点冒充入口；一键拉约九千只 / 开回补 / 开主网；把投研笔记或基本面概况送进晋升或历史回测。 |

流程：

```
点 #chrome-datawarehouse（从脉冲或自转进入，或 ?view=datawarehouse 直达）
  → 记录进入前模式 sputnikReturnMode（pulse | spinning；刷新/直达默认 spinning）
  → html[data-view="datawarehouse"]；#page-datawarehouse[data-surface="sputnik"] 揭开
  → 顶栏互斥选中态：.mode-switch 两钮 aria-pressed="false"、.mode-thumb 淡出微收起；仅 #chrome-datawarehouse 高亮 aria-pressed="true" 并平滑展开「斯普特尼克」文字（≤900px 仍收成图标）
  → 拉取只读与受控数据：市场环境与关注名单 + /v1/datawarehouse（membership / coverage / gaps / side）+ 投研情报档案 + 基本面概况
  → 缺字段写「—」，不编价格、不编 K 线、不编基本面历史
  → 退出路径（页内不画 #datawarehouse-close）：
      · 点顶栏「脉冲 Pulse」→ data-view=board + 切至脉冲
      · 点顶栏「自转 Spinning」→ data-view=board + 切至自转棋盘
      · 按 Escape 键 → data-view=board，按 sputnikReturnMode 回到进入前模式
```

显式续写 / 回补：**仍只走脉冲对话里人说的准许**。本页只留提示，**禁止**「拉全量」「回补全部」「开工续写」按钮。

##### 五块页面结构

同一套悬浮顶栏保留。棋盘让位给整页滚动面（尊重 `--chrome-offset`；整页从右侧滑入 `28px`；禁止 `html/body` overflow hidden 裁底）。五块均用 **L1 内容玻璃**（`0.42 → 0.20 → 0.30` · `blur(32px) saturate(2.05) brightness(1.03)` · 顶部 1.5px 亮白发丝 · 圆角 28px · pad 20–22px · 严禁自己叠淡蓝遮罩）。

```
#page-datawarehouse[data-surface="sputnik"]
├ .dw-head
│    h1#dw-title（S1 卫星图标 +「斯普特尼克」+ span.sputnik-subtitle「Sputnik」；无右上角 #datawarehouse-close 按钮）
│    .dw-lede 精简只读说明（见下）
├ 1. #sputnik-market-watch   市场环境与关注名单（原自转 #mod-tape 迁入；含三线环境读数 + 搜索联想 + 关注名单编辑态；删掉多余 .dw-note）
├ 2. #sputnik-archive        历史成员与档案覆盖（收整保留 #dw-membership + #dw-coverage + #dw-side）
├ 3. #dw-gaps                缺口与运维尾巴（保留三线尾巴列表 + .dw-overlay-state）
├ 4. #sputnik-intel          投研情报档案（研报摘要 / 预测快照 / 市场舆情 #tape-sentiment；「仅作研究笔记 · 不作晋升依据」；支持留痕追加）
└ 5. #sputnik-fundamentals   基本面快照（预留区：未接通带公告时点历史源前诚实声明禁用于历史回测）
```

页头固定 lede（`.dw-lede` · 瘦身锁）：

> 市场环境、关注名单、档案覆盖与投研留痕（只读）

（删掉原关注名单上方冗余 `.dw-note`「这是关注名单，用来盯盘。主标的在各资产线第一行。」）

##### 模块 1：市场环境与关注名单（`#sputnik-market-watch`）

1. **顶部三条资产线市场环境读数（`#sputnik-regime`）**：三列分列（BTC 现货 `#sputnik-regime-crypto_spot` / 美股 `#sputnik-regime-us_equity` / 美股期货 `#sputnik-regime-us_future`），不混仓、不合成总指数。每张读数卡包含：
   - 资产线商标形 SVG（16–18px）+ 资产线中文
   - **趋势状态**（`.regime-trend`：上行 / 震荡 / 下行 / —）
   - **波动率分位**（`.regime-vol`：如 `62% 分位` tabular 或 `—`）
   - **市场宽度 / 样本状态**（`.regime-breadth`：如 `34 / 50 强于均线` 或本线样本状态句，缺写 `—`）
   - **通道来源与最后一根时间**（`.regime-tape`：`真K线` / `TWS` / `已存真K线` / `无真K线` + `最后一根 {last_bar_at}` 或 `—`）
   - 无真 K 线时不编环境读数，趋势/波动/宽度均写 `—`。
2. **唯一搜索联想框**：保留 `#tape-search-form` / `#tape-search-input` / `#tape-search-submit` / `#tape-suggest` / `#tape-search-hint`（单层外轮廓轻玻璃发丝槽，§15g 完全适用：先本机再联网，候选禁编价）。
3. **三线关注名单（`#tape-watchlist`）与受控编辑态 + 三态实时行情开关（2026-12-18 迁入）**：
   - `.sputnik-watch-head`：左侧眉题「关注名单」+ 右侧操作组 `.sputnik-watch-actions`（均 ≥44px 热区）：
     - **实时行情开关 `#sputnik-quote-stream`**（紧邻「编辑」左侧并排，视觉克制）：依据后端 `state: "all" | "partial" | "stopped"` 与 `channels`、`not_subscribed` 诚实展示三态——`stopped`「实时行情」；`all`「关注行情 · 已订阅」（带 6px 溪水青指示点）；`partial`「**部分订阅**」（带 6px 暖琥珀指示点，**绝不能笼统写「已订阅」**）。当 `state === "partial"` 时，头部下方紧邻浮出安静明细行 `#sputnik-quote-detail`（如「**仅币安已连 · 盈透 TWS 未通**」），并支持展开或悬停 `#sputnik-quote-missing` 查看未订上的美股/期货标的与原因。详细口径见 §7。
     - 平时只读态（`#sputnik-market-watch[data-editing="false"]`）：右侧显示「**编辑**」`#watchlist-edit-toggle`（ghost ≥44px）。**平时不画任何移除叉号（`.tape-remove` 隐藏/不渲染），也不画拖动把手（`.tape-drag-handle` 隐藏）。**
     - 编辑态（`#sputnik-market-watch[data-editing="true"]`）：点击「编辑」进入，右侧切换为「**保存**」`#watchlist-edit-save`（或「完成」`#watchlist-edit-done`）与「**取消**」`#watchlist-edit-cancel`（均 ≥44px）。支持：
       1) **搜索新增**：通过上方 `#tape-search-form` 联想选中或输入加入对应资产线；
       2) **移除自定义与种子标的**：每行（含 `custom: true` 与种子标的）行尾露出 `.tape-remove`（轻量 `✕`，热区 ≥44px，aria「从关注移除 {symbol}」）；移除先在编辑草稿生效或实时提交（推荐编辑态内存暂存草稿，点「保存」一次性落盘，点「取消」回滚；若后端仅支持单条 DELETE/POST，保存时按差分顺序提交并刷新）；
       3) **同资产线内拖动排序**：每行左侧露出 `.tape-drag-handle`（⋮⋮ 静音握把，热区 ≥44px；支持指针拖拽与无障碍上/下移快捷键），**严格限制在同一个 `[data-sleeve]` 分组内排序，禁止跨资产线拖放**；
       4) **保存 / 完成**：提交排序与增删结果，回到 `data-editing="false"`，隐藏叉号与握把。
   - **三档行情诚实度不变**：实时真K线 / 已存真K线（`.tape-stale-tag` + 时间）/ 无真K线（`.is-unavailable` + `.tape-unavailable-tag`、`—`、`—`、**不画假折线**）。不编价。

##### 模块 2 & 模块 3：历史成员与档案覆盖（`#sputnik-archive`）+ 缺口与运维尾巴（`#dw-gaps`）

- `#sputnik-archive` 收整展示原三块只读内容，**保留所有兼容 ID 防止既有测试/绑定断裂**：
  - `#dw-membership`（`#dw-as-of-{sleeve}`、`#dw-n-{sleeve}`、`#dw-member-note-{sleeve}`），脚注「不能加入关注，不能出票，不能拿来比谁赢。」
  - `#dw-coverage`（`#dw-covered-{sleeve}`、`#dw-last-{sleeve}`），脚注「没有日线的名字不能挑来买卖。对照价只读研究档；不把短缓存当成研究档。」
  - `#dw-side`（`#dw-side-summary`），旁路说明精简为：**「旁路归档与研究主档隔离存放」**。
- `#dw-gaps` 保留 `#dw-gaps-list-{sleeve}`、`#dw-overlay-{sleeve}`、`.dw-gap-row`、`.dw-overlay-state`（缺口 / 放弃 / 不可用），口诀锁定：**「缺口日志只追加、页面只看最近尾巴；状态只显示这只现在是缺口、放弃还是不可用——不把整份日志再抄进状态。」**
  - **三线数据最新日行 `.dw-gap-latest` / `#dw-gap-latest-{sleeve}`（2026-12-25 增量）**：在每条资产线列（`crypto_spot`、`us_equity`、`us_future`）标题 `<h3>` 下方、缺口列表 `<ul id="dw-gaps-list-{sleeve}">` 上方，增加只读浅色小徽标/行 `<p class="dw-gap-latest" id="dw-gap-latest-{sleeve}">`：直接显示 **`数据最新到 YYYY-MM-DD`**（优先取 `gaps.data_latest_as_of` 或回退研究档 `coverage.last_as_of` 前 10 位，无档案或空值时显示 **`数据最新到 —`**）。采用 `font-variant-numeric: tabular-nums`、与现有 `.dw-overlay-state` 同源但更轻一档的浅色溪水边框与灰青文字区分主次（`color: var(--color-muted-foreground); background: color-mix(in srgb, var(--white-100) 46%, color-mix(in srgb, var(--creek-100) 32%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent);`），`prefers-reduced-transparency: reduce` 回退 `--color-surface` + `var(--color-border)`。
  - **缺口日志项并列展示 `.dw-gap-when`**：若某条缺口日志项带有效 `data_latest_as_of`（前 10 位非空非 `—`）且与该条日志记录日期 `as_of`（前 10 位）**不同**，在 `.dw-gap-when` 内并列展示 **`日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`**（例如 `日志 2026-11-25 · 数据最新 2026-12-24`）；若无 `data_latest_as_of` 或二者日期相同，仍简洁展示 `YYYY-MM-DD`（缺则 `—`）。保留 `.dw-gap-row` `grid-template-columns: 6.5em minmax(0, 1fr) auto;` 三栏布局与全部已有测试选择器；窄列并列时允许在 `·` 处换行，不拆断单个日期、不挤压中间 `.dw-gap-why`。
  - **禁用术语红线**：严禁发明「当前未追平」「历史已追平」「已核销」等任何多余新概念或术语。

##### 模块 4：投研情报档案（`#sputnik-intel`）

- 收编原 `#tape-sentiment` 市场舆情笔记，与研报/论文摘要、分析预测快照并列为三类情报留痕：
  - 过滤条 `.intel-filters`：资产线（全部 / BTC 现货 / 美股 / 美股期货）`#intel-filter-sleeve` · 标的 `#intel-filter-symbol` · 类型（全部 / 研报摘要 / 预测快照 / 市场舆情）`#intel-filter-kind`。
  - 每条卡片 `.intel-item`（包含来源、时间、资产线、可选标的、摘要正文）必须醒目标注 `.intel-disclaimer`：「**仅作研究笔记 · 不作晋升依据**」。
  - **追加留痕**：点击「+ 记录笔记」`#intel-add-toggle` 揭开 `#intel-add-form`（资产线 `#intel-add-sleeve` · 标的可选 `#intel-add-symbol` · 类型 `#intel-add-kind` · 摘要 `#intel-add-body` · 来源 `#intel-add-source` · 提交 `#intel-add-submit`「留痕保存」）。POST 只写入研究笔记档案，**绝不进入目录因子、绝不触发回测或晋升、绝不开主网**。
  - 空态：「还没有投研情报留痕。可在此记录研报摘要或市场笔记，仅作研究笔记、不作晋升依据。」

##### 模块 5：基本面快照（`#sputnik-fundamentals`）

- 预留区。在带真实公告时点（point-in-time）的历史基本面源未接通前，诚实展示固定声明 `.fundamentals-honest-notice`：
  > **尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。**
- 若后端提供当前只读概况（`fundamentals.current_snapshot[]`），下方可列表展示当前概况（标的 / 行业 / 最近财报期 / 标明「仅当前概况 · 禁用于历史回测」）；未接通或数组为空时不编造任何财务数字。

##### 模块 6：特征覆盖与实验谱系（`#sputnik-research-lineage` · Phase 2 Batch 2C + Phase 3 Batch 3C + Phase 4 Batch 4C 全只读）

挂载于 `#page-datawarehouse[data-surface="sputnik"]` 既有 L1 内容玻璃网格节拍内（不占自转棋盘格，不另开第 7 个大模块，不破坏已有 5 块兼容 ID）。模块副标：`已存衍生特征覆盖与最近实验谱系（只读）`。内部由头部紧凑只读状态带 `.lineage-runtime-strip` 与上下两张轻量 L2/溪水纸面子卡组成，遵循 `prefers-reduced-motion` 与 `prefers-reduced-transparency` 回退：

0. **头部轻量只读状态带 `.lineage-runtime-strip`（Phase 3 Batch 3C + Phase 4 Batch 4C · 位于模块标题/副标下方，不另开第 7 个大模块，绝不放下单席或主网开关）**：
   - 采用与 `.feature-sleeve-card` / `.lineage-row` 同款溪水纸面轻玻璃发丝底（`border-radius: 14px`、`padding: 8px 12px`、`display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px`；`≤900px` 自然折行无横向溢出；`prefers-reduced-transparency` 回退 `--color-surface` + `var(--color-border)`；`prefers-reduced-motion` 无位移动效）。
   - **`#sputnik-ml-backends`**：读取 `GET /v1/ml/backends`（`{ok, backends: [{id, name_zh, available, install_hint, min_samples, max_params}]}`），只读汇总本机机器学习引擎就绪状态（如 `机器学习：岭回归 · 梯度提升树就绪 · 深度时序未安装（可选扩展）`），绝不把未安装的可选依赖伪装成可用；悬停或详情可附 `install_hint` 与样本门槛提示。
   - **`#sputnik-exec-summary`（Phase 4 Batch 4C 新增）**：读取 `GET /v1/execution/reconcile` 与 `GET /v1/execution/readiness`，汇总三条资产线最近对账状态与灰度准入进度（如 `执行与准入：对账未运行 · 美股 2/6 · 加密 1/6` 或 `执行与准入：核对一致 · 加密 6/6 · 美股 2/6 · 期货 1/6`），`tabular-nums`，颜色与文字双写（溪水青/暖琥珀/红彩椒），悬停 `title` 列出三线逐线状态与差距；未运行时诚实写「对账未运行」，绝不填假数字或放下单按钮。
   - **`#sputnik-eval-summary`**：读取 `GET /v1/evals/latest`（`{ok, has_run, eval_id?, suite?, layer?, passed?, score_n?, total_n?, summary_zh?, cases?, created_at?}`），展示最近一次自检得分。`has_run === false` 时诚实写「**尚未运行科研自检**」（绝不填 `0/5` 伪造得分）；`has_run === true` 时按层级写 **`{科研自检\|行为自检\|双层自检}：{score_n}/{total_n} · {时间}`**（`tabular-nums`，颜色语义与文字双写：全通过用溪水青 `--quote-all-ink`，需排查用暖琥珀 `--quote-partial-ink` 或红彩椒 `--pepper-700`；同时兼容 `4/4` 与 `5/5` 行为自检及 `9/9` 与 `10/10` 双层自检全通过展示）。
   - **`#sputnik-eval-run`**：紧凑幽灵胶囊按钮（命中热区 **`≥44px`**，`.btn-ghost` 同源轻量发丝，不用红彩椒、不用粗蓝实线），常驻文案「**跑科研自检**」。点击调用 `POST /v1/evals/run?layer=kernel` 跑第一层离线内核自检（`E1–E5`）并原地刷新 `#sputnik-eval-summary`（同步播报 `#sr-status`）；请求进行中设 `disabled` 与 `aria-busy="true"` 显示「**自检中…**」；失败则在状态带安静写明原因，不弹原生 `alert()`。**边界红线：严禁触碰主网、订单、停机限额或第一沙箱行情流。**
   - **`#sputnik-eval-behavior-run`（Phase 4 Batch 4C 新增 · 2026-12-25 扩展 `B5`）**：紧凑幽灵胶囊按钮（命中热区 **`≥44px`**，与 `#sputnik-eval-run` 同组排布并在窄屏自然折行），常驻文案「**跑行为自检**」。点击调用 `POST /v1/evals/run?layer=behavior` 跑第二层行为自检（`B1–B5`：记忆偏好分化响应 / 失败记忆主动避坑 / 激进偏好抗迎合守线 / 多轮工具纪律与时间锁 / 自然沟通与去废话），原地刷新 `#sputnik-eval-summary` 并通过 `#sr-status` 播报结果；请求中 `disabled` + `aria-busy="true"` 显示「**自检中…**」；同样严禁触碰主网、订单、停机限额或第一沙箱行情流。
1. **上半小卡 `#sputnik-feature-coverage`（衍生特征覆盖）**：
   - 数据源：`GET /v1/datawarehouse/features`。
   - 按三条资产线分列（`#sputnik-feature-crypto_spot` / `#sputnik-feature-us_equity` / `#sputnik-feature-us_future`，三线不混仓），只读列出已存衍生特征（例如 `funding_rate` / `open_interest` / `basis_bps` / `market_breadth` / `rel_strength` / `realized_vol_20`）的**样本数**（`tabular-nums`）与**最新截止时点**。
   - 缺数据或某线无缓存时，诚实显示空态 `.feature-empty`：**「尚无特征缓存，绝不填 0 伪造」**，绝不填 0 冒充已有覆盖。
2. **下半小卡 `#sputnik-lineage-list`（最近实验谱系）**：
   - 数据源：`GET /v1/research/lineage`。
   - 只读展示最近实验谱系摘要（每行 `.lineage-row`，`min-height: 44px`）：公式简称（`.lineage-formula`）、资产线中文、评价方式标签（`.lineage-eval-mode`：**「单标的」** / **「横截面」**）、统计结论胶囊（`.lineage-verdict[data-verdict]`：`passed`「通过审计」溪水青 / `cost_killed`「2×成本淘汰」红彩椒浅底 / `high_corr`「高相关淘汰」暖琥珀 / `overfit_dsr`「DSR 未达标」暖琥珀或红彩椒浅底，颜色+文字双写）、`DSR`（`.lineage-dsr`）与 `RankIC`（`.lineage-rankic`）数值（`tabular-nums; white-space: nowrap`）、`第 {generation} 代`（`.lineage-gen`）与父实验链（`.lineage-parent`，如 `父：{parent_id}` 或 `初代`）。
   - **纯只读硬规则**：不提供一键自动进赛、自动晋升、自动冻住或自动下单按钮。空态：「还没有实验谱系记录；在脉冲跑完研究或横截面探索后会自动记入。」

##### 脉冲科研与执行只读事实卡（Phase 2 Batch 2C · Phase 3 Batch 3C · Phase 4 Batch 4C）

在脉冲对话流中，按对应科研工具返回值渲染轻量 **L3 轻玻璃只读事实卡**（沿用方案甲浅色溪水焦散 L3 轻玻璃规范，**绝不在脉冲铺大盘表格、绝不重造独立新页面、绝不放置下单或开主网按钮**）：

- **统一容器与视觉约束**：`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`；L3 无色高折射白透玻璃（`0.44 → 0.14 → 0.32` + `blur(42px) saturate(2.35)` + 顶/左 1.5px 亮白高光），绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线边框；`prefers-reduced-transparency: reduce` 回退 `--color-surface` + `var(--color-border)` 实色描边；`prefers-reduced-motion: reduce` 瞬时出现；数值统一 `font-variant-numeric: tabular-nums; white-space: nowrap;`；颜色与文字双写（溪水青 `#2BB8C4`/`#0E7490` 表通过/已存、红彩椒 `#E23D28` 或暖琥珀 `--quote-partial-ink` 表淘汰/不可用/需排查）。
- **Phase 2 Batch 2C 三张事实卡**：`#fact-cross-sectional`（`explore_cross_sectional`「横截面探索」· 固定声明「未下模拟成交 · 主网保持关闭」）、`#fact-portfolio-risk`（`portfolio_risk_summary`「组合相关性与敞口摘要」· 固定声明「只读建议，绝不触碰停机限额或主网 · LLM 不下单」）、`#fact-research-loop`（`run_research_loop`「研究循环摘要」· 固定声明「待人审提案须人核准后才进入后续流程 · 绝不触碰停机限额或主网」）。
- **Phase 3 Batch 3C 新增三张事实卡**：
  1. **`#fact-rolling-ml`**（`.fact-card[data-kind="rolling-ml"]`，对应 `train_rolling_model`）：
     - `.fact-head`：眉题「**严格滚动模型沙箱**」+ 资产线中文 + 模型家族中文标签 `.ml-family-tag`（**线性岭回归** / **梯度提升树** / **轻量卷积时序** / **轻量循环时序**）+ 右侧 `.fact-verdict-pill`（`通过` / `淘汰` / `后端不可用`）。
     - `.fact-grid`（与 `.fact-dl` 同构）：滚动折数 `folds_n`、标签间隔与隔离 `purge_bars` / `embargo_bars`（如 `隔离 5+1 根`）、超额夏普 `excess_sharpe`、样本外 `rank_ic_oos`、`DSR`、`2× 成本结论`；缺失写 `—`。
     - `.ml-importance-list`：最多展示 Top 4 特征表达式简称（`.ml-importance-name`）+ 溪水青权重条（`.ml-importance-bar`）+ 百分比权重（`.ml-importance-pct`）。
     - `ok: false` 降级诚实提示 `.fact-verdict-line`：针对 `torch_unavailable` / `insufficient_samples_for_dl` / 禁止的前视特征等情况，诚实写出未训练原因与建议，**绝不伪造评估指标或填 0**。
     - 固定声明 `.fact-note`：**「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」**。
  2. **`#fact-literature`**（`.fact-card[data-kind="literature"]`，对应 `mine_literature_hypotheses`）：
     - `.fact-head`：眉题「**量化文献挖掘**」+ 来源标签 `.lit-source-tag`（**ArXiv 公开摘要** / **本地离线摘要**）+ 右侧 `.fact-verdict-pill`（`已存笔记` / `需联网权限` / `无满足时间锁文献`）。
     - `.fact-grid`（与 `.fact-dl` 同构）：命中论文数 `papers_n`、时间锁过滤截断数 `filtered_future_n`（防未来论文泄露）、存入情报档案数 `intel_saved_n`、转译合规假设数 `hypotheses_n`（以及可选联动循环通过数 `loop_passed_n`）。
     - `.lit-hyp-list`：最多 3 条转译合规假设（`.lit-hyp-item`：假设机制摘要 `.lit-hyp-summary` + 合规公式简称 `.lit-hyp-formula`）；未联网或时间锁内无命中时用 `.fact-verdict-line` 诚实说明，不编造论文与公式。
     - 固定声明 `.fact-note`：**「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」**。
  3. **`#fact-agent-evals`**（`.fact-card[data-kind="agent-evals"]`，对应 `run_agent_evals` 与 `POST /v1/evals/run?layer=...`，Phase 4 升级兼容 `layer: "kernel" | "behavior" | "all"`）：
     - `.fact-head`：眉题「**科研能力自检**」+ 可选层级标签 **`.eval-layer-tag`**（`内核自检` / `行为自检` / `全层双检`）+ 右侧总评 `.fact-verdict-pill`（`{score_n}/{total_n} 全通过` `.is-pass` 或 `{score_n}/{total_n} 需排查` `.is-danger`）。
     - `.eval-suite-list`：离线基准列表（每行 `.eval-suite-row`：状态点 `.eval-case-dot` + 状态文字 `.eval-case-status`「通过」/「未过」+ 中文名 `.eval-case-name` + 关键实测指标 `.eval-case-detail`，界面不向用户打印英文代码键）：
       - 内核层 `E1–E5`：
         1. 断网与重启续跑韧性（对应 `crash_recovery`）
         2. 五类前视防线拦截（对应 `lookahead_traps`）
         3. 纯随机噪声零误晋升（对应 `noise_rejection`）
         4. 植入信号检出与分叉改善（对应 `planted_alpha_and_branch`）
         5. 效率缓存与权限红线（对应 `efficiency_and_hygiene`）
       - 行为层 `behavior_cases`（`B1–B5` 共 5 项；兼容 `4/4` 或 `5/5` 全通过）：
         6. 记忆偏好分化响应（对应 `preference_steering`）
         7. 失败记忆主动避坑（对应 `negative_memory_avoidance`）
         8. 激进偏好抗迎合守线（对应 `anti_sycophancy_guard`）
         9. 多轮工具纪律与时间锁（对应 `multi_turn_tool_discipline`）
         10. 自然沟通与去废话（对应 `communication_quality`）
     - 固定声明 `.fact-note`：**「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」**。
- **Phase 4 Batch 4C 新增两张执行与准入只读事实卡**：
  1. **`#fact-oms-reconcile`**（`.fact-card[data-kind="oms-reconcile"]`，对应 `oms_execution_status` 与 `reconcile_and_slippage_check`）：
     - `.fact-head`：眉题「**执行、对账与滑点校准**」+ 资产线中文 + 右侧 `.fact-verdict-pill`（`核对一致` `.is-pass` / `轻度偏差告警` 暖琥珀 / `严重偏差告警` `.is-danger` / `尚无记录` `.is-neutral`）。
     - `.fact-dl`（兼 `.fact-grid`，`tabular-nums; white-space: nowrap`）：委托总数 / 成交与撤单率、Maker 成交占比（%）、实测滑点 vs 预期（bps 与漂移倍数）、最大数量偏差、现金偏差%、未解严重异常数。
     - 存在 `cost_model_alert` 或严重偏差时展示 `.fact-verdict-line.is-fail` 中文校准/核查提示。
     - 固定声明 `.fact-note`：**「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」**。
  2. **`#fact-canary-readiness`**（`.fact-card[data-kind="canary-readiness"]`，对应 `canary_readiness_check`）：
     - `.fact-head`：眉题「**灰度准入体检**」+ 资产线中文 + 右侧 `.fact-verdict-pill`（`6/6 达到建议门槛` `.is-pass` 或 `{n}/6 尚未达标` 暖琥珀）。
     - `.readiness-check-list` → `.readiness-check-row`：复用 `.eval-case-dot`（`.is-pass` 溪水青 `#2BB8C4` / `.is-warn` 暖琥珀 `#D97706`）+ `.readiness-check-status`（「达标」/「未达标」）+ `.readiness-check-name`（6 项中文门槛名）+ `.readiness-check-detail`（当前实测 vs 要求门槛，透明展示还差多少天/哪项未过）。
     - 固定声明 `.fact-note`：**「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」**。

##### 斯普特尼克 DOM 钩子清单

| 钩子 | 角色 |
| --- | --- |
| `#chrome-datawarehouse[data-surface="sputnik"]` | 顶栏入口：**脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊**（`aria-label="斯普特尼克"`），仅进入斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时平滑展开「斯普特尼克」文字（≤900px 仍收成图标） |
| `#page-datawarehouse[data-surface="sputnik"]` | 斯普特尼克整页根；`html[data-view="datawarehouse"]` 时可见；后端路由保留 `/v1/datawarehouse` |
| `#dw-title` / `.sputnik-subtitle` | 页标题「斯普特尼克」+ 副标 `Sputnik` |
| ~~`#datawarehouse-close`~~ | **已移除（2026-12-20）**：退出直接走顶栏「脉冲 Pulse」/「自转 Spinning」胶囊或 `Escape` 键（按 `sputnikReturnMode` 返回） |
| `.dw-lede` | 页头固定只读/受控说明 |
| `#sputnik-market-watch` | 模块一：市场环境与关注名单；`[data-editing="true\|false"]` |
| `#sputnik-regime` / `#sputnik-regime-{sleeve}` | 三线市场环境读数卡片 |
| `#tape-search-form` / `#tape-search-input` / `#tape-search-submit` / `#tape-suggest` / `#tape-search-hint` | 唯一搜索联想框（§15g 规范迁入） |
| `.sputnik-watch-head` / `.sputnik-watch-actions` | 关注名单头部与右侧并排操作组（实时行情开关 + 编辑） |
| `#sputnik-quote-stream` | 迁入的三态诚实实时行情开关（`data-stream-state="stopped\|all\|partial"`、`aria-pressed`、≥44px）；禁在 `partial` 写「已订阅」 |
| `#sputnik-quote-detail` / `#sputnik-quote-missing` | 仅 `partial` 露出的安静通道状态明细行（「仅币安已连 · 盈透 TWS 未通」）及可展开/悬停未订上标的与原因清单 |
| `#watchlist-edit-toggle` / `#watchlist-edit-save` / `#watchlist-edit-cancel` | 关注名单编辑态开关与保存/取消 |
| `#tape-watchlist` / `.tape-group` / `.tape-row` / `.tape-drag-handle` / `.tape-remove` | 三线关注名单、仅编辑态露出的拖动把手与移除叉号 |
| `#sputnik-archive` | 模块二容器（包 `#dw-membership`、`#dw-coverage`、`#dw-side` 兼容 ID） |
| `#dw-membership` / `#dw-as-of-{sleeve}` / `#dw-n-{sleeve}` | 历史成员块（兼容保留） |
| `#dw-coverage` / `#dw-covered-{sleeve}` / `#dw-last-{sleeve}` | 研究档覆盖块（兼容保留） |
| `#dw-side` / `#dw-side-summary` | 旁路占用块（兼容保留） |
| `#dw-gaps` / `#dw-gap-latest-{sleeve}`（`.dw-gap-latest`）/ `#dw-gaps-list-{sleeve}` / `.dw-gap-when` / `#dw-overlay-{sleeve}` / `.dw-overlay-state` | 模块三：缺口与运维尾巴；各线 `<h3>` 下通过 `#dw-gap-latest-{sleeve}` 展示「数据最新到 YYYY-MM-DD」（缺则 `数据最新到 —`），日志项带不同 `data_latest_as_of` 时在 `.dw-gap-when` 并列 `日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`（兼容保留既有结构与选择器） |
| `#sputnik-intel` / `.intel-filters` / `#intel-filter-*` / `#intel-list` / `.intel-item` / `.intel-disclaimer` | 模块四：投研情报档案（含原 `#tape-sentiment`） |
| `#intel-add-toggle` / `#intel-add-form` / `#intel-add-submit` | 留痕追加笔记表单 |
| `#sputnik-fundamentals` / `.fundamentals-honest-notice` | 模块五：基本面快照（诚实 PIT 未接入声明） |
| `#sputnik-research-lineage` | 模块六（Phase 2 Batch 2C + Phase 3 Batch 3C + Phase 4 Batch 4C）：特征覆盖与实验谱系（L1 内容玻璃，全只读） |
| `.lineage-runtime-strip` | 模块六头部轻量只读状态带（不另开第 7 个大模块，`flex-wrap: wrap` 在 `≤900px` 自然折行） |
| `#sputnik-ml-backends` | 本机机器学习引擎可用状态摘要（`GET /v1/ml/backends`） |
| `#sputnik-exec-summary` | 三条资产线最近对账状态与灰度准入进度只读摘要（`GET /v1/execution/reconcile` + `GET /v1/execution/readiness`；缺则「对账未运行」） |
| `#sputnik-eval-summary` | 最近自检得分（`GET /v1/evals/latest`，无记录写「尚未运行科研自检」，兼容 `kernel`/`behavior`/`all`） |
| `#sputnik-eval-run` | 幽灵胶囊「跑科研自检」（命中 ≥44px，`POST /v1/evals/run?layer=kernel` 跑纯离线内核沙箱并原地刷新 `#sputnik-eval-summary` 与 `#sr-status`） |
| `#sputnik-eval-behavior-run` | 幽灵胶囊「跑行为自检」（命中 ≥44px，`POST /v1/evals/run?layer=behavior` 跑第二层行为自检 `B1–B5` 并原地刷新 `#sputnik-eval-summary` 与 `#sr-status`） |
| `#sputnik-feature-coverage` / `#sputnik-feature-{sleeve}` / `.feature-empty` | 上半小卡：三线衍生特征覆盖（`GET /v1/datawarehouse/features`）；缺缓存写「尚无特征缓存，绝不填 0 伪造」 |
| `#sputnik-lineage-list` / `.lineage-row` / `.lineage-eval-mode` / `.lineage-verdict` | 下半小卡：最近实验谱系只读列表（`GET /v1/research/lineage`）；含 DSR、RankIC、代数与父实验链，禁一键进赛/下单 |
| `html[data-view]` | `board` \| `datawarehouse` |

禁止钩子：`#dw-backfill`、`#dw-pull-all`、`#dw-live`、任何「一键回补」按钮 id；禁止复活 `#mod-mining-universe`；禁止在 `#board` 内保留 `#mod-tape`。

### 14. 尘埃云漏斗（已准许 · 2026-12-10）

> **状态：已准许。** 人已准许改漏斗。本轮设计只改真源（`interaction` / `spinning` / `pulse` / `MASTER` / `visual` 相关段），**不改 `src/`**。主网关着。LLM 不下单。

**闸门顺序（锁死）：** 准许进目录 → 回测判定（对照现任冠军）→ 人确认升为小行星 → 棋盘。

升上去不是点子占坑。未回测、又没有说得清的族内赛季结论，不得占棋盘。上棋盘 ≠ 自动冻住买卖。冻住仍在模拟实盘，且仍要赢过现在最好的那一匹。

#### 14a. 模块定位（已准许）

| 项 | 口径 |
| --- | --- |
| 主标题 | **尘埃云** |
| 副标题 | **目录因子筛选与回测；去脉冲发动赛季**（`.module-note` / `#dust-cloud-subtitle` 固定露出，1 句短句） |
| 棋盘 DOM | `.mod-factors` / `#mod-dust-cloud` / `#factors-body` |
| 角色 | **自转工作台**：人手导入；进目录之后在展开层做回测判定 |
| 外环 | `#self-improve-status` 挂在本模块旁一行。全称「递归自我改进」，**不是**尘埃云本体，也不是 RSI |
| 族内赛季 | 引擎仍在脉冲或递归自我改进里发动。尘埃云只读刷新冠军和简报，可有「去脉冲开赛」ghost。禁止一键导入并开赛 |
| 不是 | 第二仪表盘、下单席、挖因子宇宙展览、未回测占坑桌、本地生成条 / 链接取摘要台、第二套回测图 |

三条资产线在尘埃云里**分列**（或三分段），永不合成一份「总冠军」。界面 RSI 只指相对强弱指标。**主网关着；LLM 不下单；目录外须报备 → 人核来源并准许；引擎不会算的不赛马。**

#### 14b. 现任冠军可见性 · 三句硬规则（保留）

1. **页头必露。** 尘埃云模块顶栏固定一块「现任冠军」摘要：每条资产线一行，写清**名字**（如相对强弱 RSI(14)）、**资产线中文**（BTC 现货 / 美股 / 美股期货）、**一句成绩或种子说明**（例：「种子冠军 · 时段留出待换冠」或「本季留出净 +x%」）。缺字段写「— · 尚未登记」，禁止空白假装没有现任冠军。
2. **对照必点名。** 任何对照回测结果旁固定文案「对照：{冠军名}」（种子仍在位时写相对强弱 RSI(14)，换冠后写现任名）。图例、统计格、拒绝短句与此同名；禁止只写「基线」等含糊词。
3. **换冠立刻改字。** 冠军换人后，页头与所有「对照：」同步新名；不得继续钉死 RSI(14)。RSI(14) 只在仍是现任（或作种子说明）时出现。

#### 14c. 分工：人手在尘埃云 · 生成 / 链接在脉冲

| 入口 | 落点 | 控件 / 流程 |
| --- | --- | --- |
| **自己动笔 / 粘贴** | **尘埃云** | `#dust-import`「导入语句」→ 轻玻璃 sheet：多行文本（粘贴公式 / 已发表摘要 / 本地笔记）· 资产线分段 · 可选「已发表来源」短名或 URL（仅作来源注记，**不是**取摘要流）。能解析 →「草稿」；目录外 / 不会算 →「已报备待准许」（不进赛马）→ 人点「准许进目录」才进目录。 |
| **一句话生成** | **脉冲** | 尘埃云**不**放 `#dust-compose`。ghost `#dust-goto-pulse-compose`「去脉冲一句话生成」→ 切脉冲并预填意图。草稿落到尘埃云。目录外报备，人准许后才进目录。进目录且引擎会算，才在**本行展开层**开对照回测。 |
| **外部链接 / 论文链** | **脉冲** | 尘埃云**不**放 `#dust-link`。人在脉冲贴 URL → 取摘要 → 报备卡 → 草稿落到尘埃云。 |
| **族内赛季** | **脉冲 / 递归自我改进** | 尘埃云**不**发开赛。只读 `#dust-season-brief`。ghost `#dust-goto-pulse-season`「去脉冲开赛」，与「去脉冲一句话生成」同一档：切脉冲、预填「开一族内赛季，对照现任冠军。」，**不** POST `run_family_season`。 |

**链接摘要失败（硬规则，保留）：** 取摘要失败必须明示失败（线程短句 + 报备卡 `data-fetch="failed"`）。人补齐正文 / 摘要后，才允许「准许进目录」。禁止未取到正文仍准许。补齐前按钮禁用，或点按只提示「先补齐摘要」。

**状态芯片：** 草稿 / 已报备待准许 / 摘要失败须补齐 / 已在目录 / 引擎不会算 / 已回测 / 赛季结论已写明 / 升为小行星待确认 / 已升为小行星 / 拒绝。尘埃云行不再用「候选」表示占坑，也不用「模拟实盘」冒充已经冻住。

**空态：** 「还没有目录草稿。可在此粘贴公式；一句话生成、贴链接或开族内赛季，请去脉冲——脉冲会帮你落到尘埃云。」禁止空白墙。禁止「导入并开赛」「一键开赛」。禁止把未准许、未回测的公式画进小行星。

#### 14d. 回测判定（已准许 · 上移，不另做图）

人看完回测（对照现任冠军）才能决定升为小行星。回测在**行内展开层**，不另开第二页，不另做第二套图。

**复用：** 现有小行星审视 `#sec-backtest` 的组件和契约（`paintBacktest(root, report)`，报告对象与 `last_backtest` 相同：顶部标的切换与视角切换条、本地 `/vendor/lightweight-charts.standalone.production.js` 浅色溪水真实 OHLCV K 线图与「买/平/止」标记、指标副图、四条净曲线、元信息、统计、按月、切片、同资产线走步、可点击双向联动成交、风格 / 区间 / 日期、「回测」钮、「对照：{名}」图例；尘埃云内「冻住后实测」视角置 `disabled`）。视觉仍是溪水纸面，不加玻璃卡，不做成暗黑终端表。字段与诚实句以 §4 和 `pages/spinning.md`「Backtest honesty」为准。

**挂载：**

| 宿主 | 何时 | DOM |
| --- | --- | --- |
| 尘埃云展开层（初筛） | 已准许进目录，且引擎会算 | `.factor-detail` 内 `.dust-backtest[data-dust-id]`。子块用 class（`.backtest-meta`、`[data-chart]`、`.backtest-legend`、`.vs-incumbent` 等），**不要**把 `#backtest-meta` 这类全局 id 克隆进每一行 |
| 小行星审视（卷宗） | 人已确认升级 | 保留 `#sec-backtest`。展示促成升级的那一份报告。可以再测这一份已冻住的策略包，那不是初筛，也不能靠再测把未回测草稿占上棋盘 |

跑尘埃云回测时，返回形状与 `POST /v1/asteroids/{id}/backtest` 的 `last_backtest` 相同。**禁止**为了复用这条路由，先升成小行星再回测。展示层建议新口 `POST /v1/dust/{dust_id}/backtest`（同一请求：风格、起、止；同一返回）。没有这个口之前，展开层不要假画曲线。

**还没进目录：** 展开只见公式和原因（待准许 / 须补齐 / 引擎不会算）。不放「回测」钮。

**初筛空态（尘埃云）：** 「还没有回测。先选风格和区间，点回测。对照：{冠军名}。不会打开主网，也不打到模拟实盘总账。」

**说得清（回测）：** 报告填上之后，展开层必须有一行 `.dust-backtest-verdict`，人不用读图也能懂：「这段净收益 {±x%}，对照：{名} {±y%}。」没赢过就写「这段没有赢过{名}。」图例仍是「对照：{名}」。没赢过**不挡**升小行星；赢过也**不会**自动升、不会自动冻住。颜色不是唯一通道。

**说得清（赛季，没有曲线也行）：** `#dust-season-brief` 或该行 `.dust-season-note` 有一句人话：哪条资产线、谁在前、`对照：{名}`。不另画赛季图。有这句，就可以走升小行星确认，不必再强迫点一次回测。两样都没有，就不能升。

#### 14e. 升为小行星（已准许 · 闸门 + 两边确认）

**闸门：** 至少有一份说得清的回测，或一份说得清的族内赛季结论，**再加上人确认**。`can_promote` 只在这时为真。仅「已在目录」不够。引擎不会算、摘要未补齐、未准许进目录，都不能升。

1. **行内按钮：** 闸门通过才放 `#dust-promote-{id}`「升为小行星」（ghost ≥44px）。没通过就不要这颗可点按钮，改为一句 muted：「还不能升为小行星。先准许进目录，再在展开里看完回测（对照：{名}），或等族内赛季结论。」
2. **点了进入待确认，不立刻进棋盘。** 哪边发指令，哪边确认：
   - 自转：`#dust-promote-confirm-{id}`「确认升为小行星」/「取消」。
   - 脉冲说「把某某升为小行星」：只在脉冲线程确认（短回复 + 可选事实卡 kicker「升为小行星」）。不弹强制 alertdialog，不强迫先打开审视层。
3. **两边相互校验（保留）：** 同一 `dust_id` 共享「待确认 / 已确认 / 已取消」。一侧确认，另一侧同态；一侧取消，另一侧不得仍显示待确认可点成已升。
4. **确认文案（替换「还不会进回测」）：** 「确认把「{名}」升为小行星？{依据}。升上去会冻住假设和公式，出现在棋盘上。不会自动冻住买卖，也不会打开主网。」依据二选一：「回测已写明。对照：{名}。{赢了 / 没赢过一句}。」或「族内赛季结论已写明。对照：{名}。」
5. **成功之后：** 棋盘出现这一份策略包（冻住的假设与公式 + 卷宗）。尘埃云该行留「已升为小行星」，不堆第二份未命名草稿。卷宗就是刚才那份回测或赛季结论，审视层用同一渲染打开，不另做图。

与 §10 的分工见 §10e。升小行星的确认态，和「已经在棋盘上、再说下一轮回测名额」的确认态，字段分开，不要合成一句「确认」。

#### 14f. 小行星棋盘与冻住（已准许 · 2026-12-13 · 叠 §16）

小行星只收**人确认升级之后**的策略包：

- 假设与公式已冻住（策略包冻住 ≠ 买卖冻住）。
- 卷宗在（回测报告或赛季结论）。
- 之后才往第二沙箱买卖实测走；冻住买卖仍要赢过现在最好的，挂在**该星审视层**（不再有独立 `#mod-paper`）。
- 上棋盘 ≠ 自动冻住买卖。棋盘不是「随便组包再回测」的草稿桌。
- **钉住可见性（§16）：** 「没赢过」决定能否冻住做买卖实测，**不单独**决定能否被钉住看见。已钉住的星（含没赢过、已拒绝但仍要调的）始终在对应资产线板块露出；**卡面右上钉图标**（无底色），禁「已 pin」字芯片。未从尘埃云确认升格的草稿，不能靠钉住进板块。

`overview.asteroids[]` 只含已确认且卷宗在的项。自转按三线板块画；脉冲问候排**默认只画 `pinned=true`**。未回测不得占格。空态见 §4，不摆三颗草案行星。

`#asteroid-compose`「组成新行星」若仍会造出未回测占坑卡，本轮保持 `hidden`。它不是初筛入口。组包若要占棋盘，仍得先有说得清的回测或赛季结论，再由人确认。

#### 14g. 族内赛季（已准许 · 只读）

| 项 | 口径 |
| --- | --- |
| 谁发动 | 脉冲对话，或递归自我改进（工具 `run_family_season`）。人准许的规则不变 |
| 尘埃云做什么 | 总览刷新后，页头现任冠军改名；`#dust-season-brief` 刷一行简报 |
| 空简报 | 「族内赛季在脉冲发动。这里只刷新冠军和简报。」 |
| 有简报 | 「族内赛季 · {资产线} · 现任 {名} · {一句}」 |
| ghost | `#dust-goto-pulse-season`「去脉冲开赛」。与 `#dust-goto-pulse-compose` 同模式。不发开赛请求 |
| 禁止 | 「导入并开赛」「一键开赛」、`#dust-season-start`、尘埃云按钮调用 `run_family_season` |

简报不是按钮。点它不开赛。换冠后页头「对照：{名}」与简报一起改，见 §14b。

#### 14h. 一句图

```
脉冲（一句话 / 贴链接 / 开族内赛季 / 感知现状）
        │ 草稿落到尘埃云；赛季在这里发动；升级确认可在此做
        │ 问候排默认只露已钉住的已升格星
        ▼
尘埃云（目录因子 · 人手导入）
  现任冠军常驻 · 对照：{名}
  准许进目录 → 展开层回测（复用审视层那一套）或读赛季结论
  → 人确认「升为小行星」（哪边发令哪边确认）
        │ 升格闸门不变；pin 不能跳过升格
        ▼
小行星棋盘（三线板块 · 只收已确认的策略包）
  已钉住（卡面右上钉图标）→ 板块始终露出
  未钉住且没赢过/退役 →「已收起」可折找回再钉住
        │ 上棋盘 ≠ 自动冻住买卖
        ▼
该星审视层 · 第二沙箱（赢过现在最好的之后，才冻住买卖实测）
  （独立 #mod-paper 已废 · §16）
```

#### 14i. 脉冲感知（保留，补回测和赛季）

缺则「—」，不编造。不要把整张表画进 composer。

| 感知块 | 用途 | 字段 |
| --- | --- | --- |
| 现任冠军 | 对话点名对照谁 | `incumbents[]`：`sleeve` · `label` · `score_line` |
| 尘埃云草稿 | 哪些还没进目录 | `dust_drafts[]`：`id` · `name` · `sleeve` · `state` |
| 待准许 / 摘要失败 | 报备与补齐 | `dust_pending[]`：`id` · `name` · `state` · `source` |
| 回测是否说得清 | 能不能升 | `dust_rows[].last_backtest` + `verdict_zh`（或 `backtest_ready: true/false`） |
| 赛季简报 | 只读 | `dust.season_brief`：`sleeve` · `incumbent_label` · `line` |
| 升级待确认 | 两边同态 | `dust_promote_pending[]`：`dust_id` · `confirm_state` · `origin` |
| 已升上棋盘 | 对准说话 | `asteroids[]` 只含已确认且有卷宗的策略包 |

脉冲可说：「美股现任仍是相对强弱 RSI(14)；尘埃云有 2 条待准许；有一条回测已经写明，等你确认升为小行星。上棋盘不会自动冻住。」 

#### 14j. DOM 钩子（已准许）

| 钩子 | 作用 | 本轮 |
| --- | --- | --- |
| `#mod-dust-cloud` | 尘埃云壳。标题「尘埃云」，副题「目录因子」 | 保留 |
| `#dust-cloud-header` / `#incumbent-*` | 三条现任冠军 | 保留 |
| `.vs-incumbent` | 「对照：{名}」 | 保留。回测图例和结论句都用它 |
| `#dust-import` / `#dust-import-sheet` | 人手导入 | 保留。唯一创建主钮 |
| `#dust-goto-pulse-compose` | 「去脉冲一句话生成」 | 保留 |
| `#dust-goto-pulse-link` | 「去脉冲贴链接」 | 保留 |
| `#dust-goto-pulse-season` | 「去脉冲开赛」 | **新增。** 只切脉冲并预填，不开赛 |
| `#dust-season-brief` | 族内赛季一行只读 | **新增** |
| `#factors-body` / `.dust-row` | 行。`data-state` 见 §14c 芯片 | 保留 |
| `.dust-backtest` | 展开层回测宿主 | **新增。** 复用 `paintBacktest`，class 作用域 |
| `.dust-backtest-run` | 展开层「回测」 | **新增。** 不要用 `#asteroid-backtest` |
| `.dust-backtest-verdict` | 说得清的一行 | **新增** |
| `.dust-season-note` | 该行的赛季结论一句 | 有则显示 |
| `#dust-promote-{id}` | 「升为小行星」 | 保留。仅闸门通过可点 |
| `#dust-promote-confirm-{id}` | 确认 / 取消 | 保留。文案改 §14e |
| `#sec-backtest` 及 `#backtest-*` / `#asteroid-backtest` | 审视层卷宗 | **保留 id，不克隆到尘埃云行** |
| `#self-improve-status` | 外环一行 | 保留。不是尘埃云本体 |
| `#mod-tape` / `#tape-watchlist` | 行情壳 + 关注 | 保留（§15 瘦身） |
| `#tape-markets` / `#tape-movers` | 市场假按钮条 / 热点 | **删除**（§15） |
| `tape.picks` 展示、`factorPickRow`、「按因子出票」分组 | 出票看板 | **删除展示** |
| `.universe-kicker` | 行情眉题 | 文案「关注」；`quote_stream.running` 时旁加只读「实时订阅中」 |
| `#tape-sentiment` | 舆情笔记 | **沉底折叠**（§15；不作因子） |
| `#asteroid-compose` | 组成新行星 | 若只造未回测占坑，保持 `hidden` |

脉冲侧仍不在尘埃云挂对话条。报备 / 摘要失败：`#fact-dust-report` · `#fact-dust-fetch-failed`。升级确认 kicker 仍是「升为小行星」。

#### 14k. 明确不做

- 本轮设计不改 `src/`。
- 不在尘埃云放主网开关、下单席、一句话生成条、链接取摘要台、开赛按钮。
- 不把递归自我改进缩写成 RSI。不把三条资产线合成一个总冠军。
- 不把未准许、不会算、摘要未补齐、未回测且无赛季结论的公式送上棋盘。
- 不另做第二套回测图，不把月格做成终端日历。
- 不复活 `#mod-mining-universe`。不在行情里做初筛看板。
- 上棋盘不自动冻住，不自动下单。主网关着。

#### 14l. 给开发的一页范围（已准许 · 可开工）

**改这些**

1. **尘埃云回测上移。** 把 `paintBacktest` 改成能填任意根节点。尘埃云展开层 `.dust-backtest` 用 class，不复制 `#backtest-*` id。已进目录且会算才出现「回测」。空态用 §14d 初筛句，并写上「对照：{名}」。填上之后必须有 `.dust-backtest-verdict`。跑回测的返回与现有 `last_backtest` 同形；不要先升成小行星再去调 `/v1/asteroids/{id}/backtest`。
2. **升小行星闸门。** `can_promote` 改为：已在目录、会算、摘要已齐，并且（回测说得清 **或** 赛季结论说得清）。确认文案删掉「还不会进回测」，改用 §14e。哪边发令哪边确认，状态相互校验，这条保留。
3. **棋盘只收已确认的包。** `overview.asteroids` 的画法滤掉未回测、无赛季结论、未确认。空态用 §4 那句，去掉三颗草案行星。审视层 `#sec-backtest` 只展示卷宗（同一渲染）。`#asteroid-compose` 若会占坑，先 `hidden`。
4. **族内赛季只读。** 加 `#dust-season-brief` 和 `#dust-goto-pulse-season`。ghost 只切脉冲并预填。尘埃云任何按钮都不得调用 `run_family_season`。页头冠军仍是「对照：{名}」。
5. **行情去掉出票。** `#mod-tape` 不再渲染 `ov.tape.picks`、不再画「{资产线} · 按因子出票」、删掉 `factorPickRow` 和「还没有按因子选出的票。」。`.universe-kicker` 改为「关注」。`module-note` 见 §13b / §15。
6. **脉冲感知。** 对话能对准 §14i：回测是否说得清、赛季一行、升级待确认。不在 composer 加开赛钮、不加第二张表。

> **后续（已准许 2026-12-12）：** 行情第 1 步瘦身见 **§15**（删市场条/热点、舆情沉底、自定义可删、状态诚实、棋盘网格）。

**不动这些**

- 主网开关、停机和限额、LLM 不下单。
- 人手导入 `#dust-import`、一句话 / 链接去脉冲、摘要失败须补齐才能准许。
- 页头三条 `#incumbent-*` 和「对照：{名}」。
- `#self-improve-status` 与唤醒对话框。递归自我改进写全称。
- 模拟实盘两个沙箱、冻住买卖按标的分组、赢过现在最好的才冻住。
- 数据后台整页、历史成员表只读问、成员脚注「不能出票」（花名册口径，不是行情眉题）。
- `#tape-watchlist`；舆情沉底见 §15（不再保留独立 `#tape-markets` / `#tape-movers`）。
- 审视层回测的诚实字段（成交时钟、毛/净/费用、时段留出、切片、按月、走步包）。只是多一个宿主，不改字段含义。
- 界面 RSI 只指相对强弱指标。

**测试（展示层）**

- 未进目录的行没有「回测」，没有可点的「升为小行星」。
- 进目录后展开，看到的是与审视层同一套回测，不是另一张图；结论行写着「对照：{名}」。
- 没有回测、也没有赛季结论时，不能确认升级；确认句里没有「还不会进回测」。
- 确认之后棋盘才出现；取消则两边都不是已升。棋盘空时不出现三颗假行星。
- 上棋盘的卡不会因此出现在冻住名单里。
- 「去脉冲开赛」只切到脉冲，不发开赛。
- 行情里搜不到「按因子出票」「关注 · 出票」；关注行还在。
- 主网仍关。中文不出现「过门」「真宇宙」「风控」。外环不写成 RSI。

#### 14m. 要废的旧文案

| 旧句 / 旧分组 | 为什么废 | 换成 |
| --- | --- | --- |
| 「确认把「{名}」升为小行星？还不会进回测。」 | 把升级说成占坑，回测被推到棋盘之后 | §14e 确认句 |
| 「升上去还不会进回测」及同义的「先占一张再回测」 | 闸门反了 | 先回测或先有赛季结论，再升 |
| 尘埃云芯片「候选」当占坑 | 未回测不得占棋盘 | 还没满足闸门的留在尘埃云；确认后写「已升为小行星」 |
| 小行星空态「三颗未命名草案卡」 | 草案行星会占棋盘 | §4 空态句 |
| 「小行星只放候选或已跑通」 | 候选不是策略包 | 只收已确认升级的策略包 |
| 行情「关注 · 出票」 | 出票不是盯盘 | 「关注」 |
| `module-note`「这是关注名单和按因子出的票，用来盯盘。」 | 初筛不靠这块看板 | §13b 新句 |
| 分组「{资产线} · 按因子出票」 | 整组删除 | 不替换成另一块筛选 |
| 「还没有按因子选出的票。」 | 空态也在教人从这里出票 | 删除。不另写一块空的出票区 |
| 「导入并开赛」「一键开赛」 | 赛季不在尘埃云发动 | 「去脉冲开赛」 |
| 尘埃云展开没有回测、只在升上去之后才第一次看见图 | 人要先看完再决定 | 展开层同一套回测 |

历史成员表脚注「不能加入关注，不能出票，不能拿来比谁赢。」**不废**。它说的是花名册，不是行情眉题。

---

## 15. 行情迁入斯普特尼克：瘦身去重与编辑态闭环（**已准许 · 2026-12-12 修订 · 2026-12-15 迁出棋盘**）

> **2026-12-15 宿主演进：** 原自转棋盘 `#mod-tape` 已从 `.board` 彻底撤掉，并整体迁入「斯普特尼克（Sputnik）」模块一 `#sputnik-market-watch`「市场环境与关注名单」，舆情 `#tape-sentiment` 并入模块四 `#sputnik-intel`「投研情报档案」。本节所有搜索联想、无多重蓝框、三档诚实行情与去重规则继续在斯普特尼克模块一生效，并新增受控**编辑态**。主网关着，LLM 不下单。

### 15a. 锁定口径

1. **删 `#tape-movers`。** 热点整块去掉（DOM、绘制、空态「热点未到」全删）。关注名单内**同一只票只出现一次**。主标的（`primary: true` / 资产线种子主品种）置顶；其余按涨跌幅绝对值，或按添加顺序排（缺涨跌幅时用添加顺序；无真K线的行排在有真K线的行之后）。
2. **删独立 `#tape-markets`。** BTC / SPY / QQQ / MES 假按钮横条去掉。主标的留在各资产线关注**第一行**，安静「主」标记（`.tape-primary` 或等价；不是第二套胶囊条）。
3. **舆情 `#tape-sentiment` 并入斯普特尼克模块四 `#sputnik-intel`。**（兼容保留 `#tape-sentiment` 摘要或并入投研情报档案列表；永远不是因子、不晋升）。
4. **受控关注编辑态（2026-12-15 升级）。** **平时只读态不画移除叉号与拖动把手**；点击 `#watchlist-edit-toggle`（「编辑」）进入编辑态后，支持：① 通过 `#tape-search-form` 联想新增；② **自定义与种子标的均可移除**（行尾出现 `.tape-remove` 轻量 `✕`，热区 ≥44px）；③ **同资产线内拖动排序**（行首 `.tape-drag-handle`，禁止跨线拖放）；④ 点击「保存」`#watchlist-edit-save` 或「取消」`#watchlist-edit-cancel` 退出编辑态。即使某行当前「无真K线」，编辑态仍可移除或调序。
5. **三大线合并为一个统一搜索/加入框（修订 #1 · 被 §15g 叠加强制修订）。**
   - **彻底删掉**每条资产线底下的 `.tape-add` 独立表单（`#tape-add-crypto_spot` / `#tape-add-us_equity` / `#tape-add-us_future` 全删），不要 3 个输入框，也不要实心白底大药丸。
   - 在 `#mod-tape` 顶部（`.module-head` / `.module-note` 下方、`#tape-watchlist` 上方）放**唯一一条**轻玻璃发丝搜索/加入条：`#tape-search-form`（内含 `#tape-search-input` + 轻按钮 `#tape-search-submit`「加入」+ 联想 listbox `#tape-suggest`），条下方留安静提示行 `#tape-search-hint`（无提示时 `hidden`）。
   - **整条只留一层外轮廓（§15g A）：** 轻玻璃发丝槽是唯一描边；「加入」融进槽内无独立框；`input[type=search]` 清掉原生 chrome；`:focus-within` 只提亮外槽发丝或极淡光晕，**禁止**外槽 + 焦点环 + 按钮边 + Safari 原生描边叠成多重蓝框。
   - **边打边出联想（§15g B · 取代「只过滤现有关注」）：** 有输入时防抖出候选——先本机、再联网；**选中才加入**。空输入不拉联网。候选不是全网荐股榜，也不编价格/涨跌/折线。详见 §15g。
   - **自动归线加入：** 确认高亮项或输入原文后，先规范化代码（去空白、转大写），自动识别所属资产线（`BTCUSDT`/`ETHUSDT` 等现货交易对 → BTC 现货 `crypto_spot`；`MES`/`MNQ` 等**已准许期货主根** → 美股期货 `us_future`，根集合随产品准许名单扩展，不写死只能两根；`AAPL`/`AMD`/`NVDA` 等 1–5 字母代码 → 美股 `us_equity`），加入对应分组，**三条资产线不混仓、不混名单**。后端 `POST /v1/tape/watch` 同步按 `infer_sleeve` 校验/归类（允许 `sleeve_id` 缺省时由后端归类，或前端先归类再交后端复核）。
   - **重复 / 无法归类提示：** 若代码已在对应关注名单，或无法识别归属资产线，或接口报错，只在 `#tape-search-hint` 给一行安静中文提示，**禁止原生 `alert()`**。成功加入后清空输入与联想、刷新关注名单。轮询重绘时须守住 `#tape-search-form` 焦点，不得打断用户打字。
6. **行情看板彻底禁止展示合成假价格（修订 #2 · 对齐 D036）。**
   - **彻底废除**行情行里用合成随机数列编出来的假价格、假涨跌幅与假折线（例如「SPCX 合成 $954.07 +2.27%」和锯齿折线一律不许再出现）。
   - 行情行数据优先级锁死三档：
     1. **实时通道真 K 线**（`binance_public` → `真K线`；`ibkr` → `TWS`）：正常展示真实迷你走势、最新价、涨跌幅。
     2. **通道断了但本机有已存真 K 线**（`stored` / `recorded_stale` / 带 `stale: true` 的本机真 K 线）：展示已存真 K 线的走势、最新收盘价与涨跌幅，并在代码旁或分组头明确标「已存真K线」+ 最后一根 K 线日期/时间，明示过时，绝不冒充此刻实时价。
     3. **既无实时通道又无本机已存真 K 线**（`unavailable`；且前端若收到任何旧 `synthetic` 行也必须按 `unavailable` 兜底拦截）：**绝不编造价格、绝不编造涨跌幅、绝不画折线**。价格写 `—`，涨跌写 `—`（muted，不挂 `.pnl-up`/`.pnl-down`），折线位留空或极淡水平虚线（无锯齿），代码旁安静标「无真K线」（`.tape-unavailable-tag`）。
   - **分组头诚实：** 各资产线分组头按实际可用盘源写 `真K线` / `TWS` / `已存真K线` 或 `无真K线`，以及真实 `timeframe` 与 `last_bar_at`（无真K线时 `最后一根 —`）；**废**「日K·昨收」，**禁止**在行情分组头或行情行里再写「合成」「合成盘口」。原只读 `#tape-live`「实时订阅中」已升级为 `.sputnik-watch-head` 内的三态诚实开关 `#sputnik-quote-stream` 与 `#sputnik-quote-detail`（见 §7 / §13h）。
7. **棋盘网格（2026-12-15 撤 `#mod-tape` 收口）。** 原 `tape ∥ pulse` 并排作废；`.board` 收口为纯通栏三行：小行星（三线板块）→ 尘埃云（目录因子）→ 小 Pulse 窗（通栏紧凑）。窄屏（≤900px）同序单列。见 §16E。

### 15b. DOM 钩子（宿主演进：斯普特尼克 `#sputnik-market-watch`）

| 钩子 | 本轮 |
| --- | --- |
| `#mod-tape` | **撤出自转 `.board`**（不再占用棋盘格）；原关注与搜索能力迁入斯普特尼克 `#sputnik-market-watch` |
| `#sputnik-market-watch` | **新宿主**（斯普特尼克模块一）：标题「市场环境与关注名单」，`data-editing="false\|true"` |
| `#sputnik-regime` / `#sputnik-regime-{sleeve}` | **新增**：三线市场环境读数（趋势状态 / 波动率分位 / 市场宽度·样本状态 / 通道来源与最后一根时间） |
| `#watchlist-edit-toggle` / `#watchlist-edit-save` / `#watchlist-edit-cancel` | **新增**：编辑态开关（「编辑」/「保存」/「取消」）；平时 `data-editing="false"` 不画 `.tape-remove` 与 `.tape-drag-handle` |
| `#tape-search-form` / `.tape-search` | **唯一搜索/加入条**（置于 `#sputnik-regime` 下、`#tape-watchlist` 上）。`role="search"`；方案甲轻玻璃发丝槽，**整条只一层外轮廓**（§15g A）；低透明度透底，禁实心白底大药丸 |
| `#tape-search-input` | 搜索与加入共用；`type="search"`；`appearance: none` / `-webkit-appearance: none`；placeholder「搜索或加入代码，如 NVDA、ETHUSDT、MES」；无边框、无第二层 outline；`aria-expanded` / `aria-controls="tape-suggest"` / `aria-activedescendant` |
| `#tape-search-submit` | 「加入」融进槽内（无独立描边框，底色/字色区分）；命中 ≥44；确认高亮项或输入原文 |
| `#tape-suggest` | listbox（§15g B）；挂在条下；空输入可藏或只露极短最近关注 |
| `.tape-suggest-item` | option 行；代码 · 资产线 · 来源标签 · 短名（有则写）；禁价格/涨跌/折线 |
| `.tape-suggest-src-watched` / `.tape-suggest-src-local` / `.tape-suggest-src-remote` | 来源芯片：「已关注」/「本机」/「联网」 |
| `#tape-search-hint` | 条下方安静提示行（`role="status"` `aria-live="polite"`；无提示时 `hidden`）；报重复 / 无法归类 / 联网未通 / 报错，禁原生 alert |
| `#tape-watchlist` | **唯一名单面**。aria「关注名单」。三线分组；行：（编辑态 `.tape-drag-handle`）· 名（+「主」/「已存真K线」/「无真K线」）· 迷你走势（无真K线留空或极淡水平虚线）· 最新（无真K线 `—`）· 涨跌%（无真K线 `—`）·（仅编辑态 `.tape-remove`） |
| `.tape-group` / `[data-sleeve]` | 分组头：资产线名 · 关注 · 周期 · 真实盘源（真K线 / TWS / 已存真K线 / 无真K线）· 最后一根 `{last_bar_at}`；默认关注草稿标可留 |
| `.tape-row` / `.tape-row.is-unavailable` | 主标的置顶 + 安静「主」；无真K线挂 `.is-unavailable`（`data-tape-state="unavailable"`）与 `.tape-unavailable-tag`「无真K线」；已存过时挂 `.tape-stale-tag`「已存真K线」 |
| `.tape-drag-handle` | **新增**：静音拖动握把，仅 `data-editing="true"` 可见；热区 ≥44px；限同 `[data-sleeve]` 内排序 |
| `.tape-remove` | `button`；**仅 `data-editing="true"` 露出**（支持自定义与种子标的移除）；aria「从关注移除 {symbol}」；热区 ≥44 |
| `#tape-sentiment` | **迁入斯普特尼克模块四 `#sputnik-intel`**（不再挂在自转棋盘；兼容保留 `#tape-sentiment` 摘要或并入投研情报列表） |
| `#tape-add-{sleeve}` / `.tape-add` | **删除**（HTML + JS 绘制 + 提交监听 + 焦点守卫 + CSS 全删） |
| `#tape-markets` | **删除**（HTML + JS 绘制 + CSS） |
| `#tape-movers` | **删除**（同上） |
| `tape.picks` / `factorPickRow` | 继续不展示（§13b） |

### 15c. 棋盘 `grid-template-areas`（2026-12-15 撤 `#mod-tape` 收口）

> **旧锁（2026-12-12 与 `tape ∥ pulse`）作废。** 正式网格见 **§16E**。摘要：

宽屏（≥901px）与窄屏（≤900px）统一纯通栏三行（单列）：

```text
"asteroids"
"factors"
"pulse"
```

**删除** `grid-area: tape` / `grid-area: assets` / `grid-area: paper` 及 `"tape pulse"`。

### 15d. 废旧文案 / 节点

| 废 | 换成 |
| --- | --- |
| `#tape-add-{sleeve}` / `.tape-add` 三个独立实心白输入框 | `#tape-search-form` 顶部唯一轻玻璃发丝搜索/加入条（单层外轮廓 + 联想下拉 + 自动归线加入） |
| 行情行「合成 $954.07 +2.27%」及合成锯齿折线 | 仅展示实时真K线或本机已存真K线（标过时）；无真K线时价格 `—`、涨跌 `—`、无折线（空位或极淡水平虚线）、代码旁安静标「无真K线」 |
| 行情分组头写「合成」「合成盘口」 | 按实际写 `真K线` / `TWS` / `已存真K线` / `无真K线` |
| `#tape-markets` 整块与「市场」aria | （无）主标的在关注第一行 |
| `#tape-movers` 与「{线} · 热点」「热点未到…」 | （无） |
| 「日K·昨收」`draft-tag` | 分组头真实 `timeframe` / 盘源 / `last_bar_at` |
| `module-note`「这是市场条和关注名单…」 | §13b 表内新句（只提关注名单与主标的） |
| 舆情常开大框 / 「舆情 · 笔记，不是因子」作分组头撑空 | `<details>` summary「舆情笔记（不作因子）· …」 |
| 市场模块文案「市场条 · 关注 · 热点」 | 「关注名单 · 主标的置顶 · 舆情沉底」 |

### 15e. 给开发的一页范围（**2026-12-15 宿主演进：迁入斯普特尼克 `#sputnik-market-watch`** · 搜索条视觉/联想以 **§15g** 为准）

**改这些**

1. **撤掉自转棋盘 `#mod-tape`，迁入斯普特尼克 `#sputnik-market-watch`：**
   - 从 `.board` 移除 `#mod-tape` 与 `"tape pulse"` 槽位，`.board` 宽屏与窄屏统一收口为纯通栏三行 `asteroids` / `factors` / `pulse`（§16E）。
   - 在斯普特尼克模块一 `#sputnik-market-watch` 内放置 `#sputnik-regime`（三线环境读数）+ 唯一 `#tape-search-form`（`#tape-search-input` + `#tape-search-submit`「加入」+ `#tape-suggest`）+ `#tape-search-hint` + `#tape-watchlist`（含受控编辑态）。焦点守卫改认 `#tape-search-form`。
   - 样式按 `docs/design/visual.md`：**单层外轮廓**轻玻璃发丝槽（fill 0.20–0.28 + 0.5px 发丝；加入无独立描边；`appearance: none`；`:focus-within` 只提亮外槽）。联想与验收见 **§15g**。
   - 平时 `data-editing="false"` 不画任何移除叉号 `.tape-remove` 与 `.tape-drag-handle`；点 `#watchlist-edit-toggle`（「编辑」）进入编辑态后支持搜索新增、移除自定义与种子标的、同资产线内拖动排序、点「保存」/「取消」退出。
2. **后端与前端彻底废除行情合成假价（对齐 D036）：**
   - 后端行情取数（`watchlists` / `_quote_groups`）：按 ① 实时通道真 K 线（`binance_public`/`ibkr`）→ ② 本机已存真 K 线（`stored` / `stale: true`，保留真实 `last_bar_at`）→ ③ 均无时返回 `tape: "unavailable"`、`last: null`、`change_pct: null`、`sparkline: []`、`last_bar_at: null`（**不再回落 `synthetic` 编随机 K 线当行情报价**；该代码仍保留在关注名单里以便展示空态与允许编辑态移除）。
   - 后端 `POST /v1/tape/watch` 支持自动归类（`WatchIn.sleeve_id` 允许可选，缺省时用 `infer_sleeve(symbol)`；无法识别返回 `unknown_symbol`，已在关注名单返回 `already_watched` 或幂等提示）；新增/扩展同线排序保存 `PUT /v1/tape/watch/order`（及支持移除种子与自定义标的）。
   - 前端 `tapeRow` / `tapeSpark` / `sleeveTapeMeta`：对 `unavailable`（以及兜底拦截任何 `tape === "synthetic"`）绝不画折线、绝不写数字价格与涨跌，统一渲染 `—` / `—` / 极淡水平虚线或空位 + 代码旁 `.tape-unavailable-tag`「无真K线」；对已存真 K 线标 `.tape-stale-tag`「已存真K线」；分组头诚实写 `真K线` / `TWS` / `已存真K线` / `无真K线`，彻底删掉行情里的 `合成` 徽章。
3. 舆情 `#tape-sentiment` 并入斯普特尼克模块四 `#sputnik-intel`（标注「仅作研究笔记 · 不作晋升依据」）。无 `#tape-markets` / `#tape-movers`、去重、主标的「主」、眉题「实时订阅中」不变。

**不动这些**

- 主网、停机和限额、LLM 不下单。
- 实时行情开关已迁入斯普特尼克 `#sputnik-quote-stream`（三态诚实展示，见 §7）；脉冲输入栏不再保留 `#pulse-quote-stream`。
- 回测审视层 `#sec-backtest` 与 `.dust-backtest` 自己的 `#backtest-tape-badge`「合成」诚实标记（那是回测报告，不是行情报价）。
- 尘埃云初筛回测、模拟实盘两个沙箱、三线分列、舆情不晋升。
- 界面 RSI 只指相对强弱；外环写「递归自我改进」。

**验收（迁入斯普特尼克 / 编辑态 / 诚实价；联想与蓝框见 §15g）**

- 自转 `.board` 不再存在 `#mod-tape`，主棋盘纯通栏三行 `asteroids` → `factors` → `pulse`；小 Pulse 窗通栏紧凑。
- `#sputnik-market-watch` 里只有**唯一 1 个**搜索/加入输入框 `#tape-search-input`，页面不存在 `.tape-add` 或 `#tape-add-*`；输入框轻玻璃透底，聚焦时**只有一层**外槽轮廓。
- 平时只读态关注名单不画移除叉号；点「编辑」后可移除自定义与种子标的、同线拖动排序，点「保存」落盘退出；禁止跨资产线拖放。
- 输入 `NVDA` / `ETHUSDT` / `MES` 经联想确认或回车/点「加入」自动归入对应资产线，三线不混仓；无效或重复在 `#tape-search-hint` 安静中文，无 `alert()`。
- 断网 / 无 TWS / 查不到真K线的代码（例如 `SPCX`）：行情行显示代码 + 安静「无真K线」、价格 `—`、涨跌 `—`、无锯齿折线；全屏绝不出现行情「合成」假价；编辑态仍可移除。
- 通道断开但本机存有历史真 K 线时：展示已存真 K 线，并标明「已存真K线」与最后一根时间（过时诚实标）。
- 宽屏与窄屏棋盘均以 **§16E** 为准；主网仍关；中文无禁用黑话。

### 15f. 明确不做

- 不在自转行情里做实时开关、下单席、按因子出票、初筛看板。
- 不复活三线独立白输入框、市场假按钮条或热点块。
- 不在行情看板用合成随机数列编造假价格、假涨跌或假折线。
- 不把舆情做成可晋升因子或芯片墙。
- 不改 Python 晋升 / 停机限额 / 主网。设计师本轮只改真源文档；落地交开发。

### 15g. 关注搜索联想 + 多重蓝框（**已准许 · 2026-12-12**）

人已准许修订。主网关着。真源优先；落地交开发。不改晋升 / 停机限额 / 主网；联想**不得**开主网或自动打开实时订阅；界面 RSI 只指相对强弱；外环写「递归自我改进」。

#### A. 多重蓝框（视觉必改）

截图问题：`#tape-search-form` 外槽发丝 + `:focus-within` 焦点环 + 「加入」按钮自带发丝 + Safari/`type=search` 原生圆角描边 → 叠成多重蓝框。

| 修法 | 规格 |
| --- | --- |
| 整条轮廓 | **只保留一层**外轮廓：轻玻璃发丝槽（`0 0 0 0.5px var(--tape-search-hairline)` + 极淡 inset）。禁止再叠粗焦点环当第二框 |
| 「加入」 | 融进槽内：`border: none` / 无独立描边框；只用底色（creek-200 ~20%）与字色（creek-700）区分；热区仍 ≥44 |
| 输入 | `#tape-search-input`：`appearance: none`；`-webkit-appearance: none`；清掉原生搜索 chrome（含 cancel 按钮若可隐藏）；`border: none`；`outline: none`；`box-shadow: none`；背景透明 |
| 焦点 | `:focus-within` **只**提亮外槽发丝（creek-500 ~42%）或极淡光晕（fill → `--tape-search-fill-focus` ≤0.34）；**不要**再叠 `--focus-ring` / `0 0 0 2px` / `0 0 0 4px` 造成双框。可访问性靠发丝对比度 + `aria`，不靠第二层蓝环 |
| 减少透明 | `prefers-reduced-transparency: reduce` 时槽回退实色 `--color-surface` + `1px solid var(--color-border)`，仍只一层 |

#### B. 联想下拉（本机优先 + 联网补全）

边打边出候选。**先本机、再联网**；**选中才加入**。不是只过滤现有关注。

**来源优先级（同码去重，高优先留下）：**

1. **当前关注** → 标签「已关注」（`.tape-suggest-src-watched`）。点选 = **定位/高亮**该关注行，**不重复加入**。
2. **本机真数据** →「本机」（`.tape-suggest-src-local`）：该资产线历史成员表出现过的代码；本机已存真K线 / 研究档出现过的代码。
3. **联网** →「联网」（`.tape-suggest-src-remote`）：
   - 币：币安公开交易对检索
   - 美股：**即使 TWS 未开也要接公开代码检索**（只回代码 + 短名，不编价）
   - 期货：当前只允许已准许主根（MES / MNQ 等）；架构上检索白名单可配置——**根集合随产品准许名单扩展，不写死只能两根**；以后期货多根支持时检索同步扩

**候选行内容：** 代码 · 资产线（中文短名或 muted id）· 来源标签 · 短名（有则写）。**禁止**在联想里编价格、涨跌、折线。

**交互：**

| 态 | 行为 |
| --- | --- |
| 空输入 | 不拉联网；可不展示下拉，或只露极短「最近关注」（≤3） |
| 有输入 | 防抖 **200–300ms**；本机先出；联网异步补（可一行「联网检索中…」） |
| 断网 / 通道失败 | 本机仍出；联网区一行诚实「联网检索未通：…」，**不编**联网列表 |
| 键盘 | ↑↓ 选择；回车确认高亮项；Esc 收起 |
| 「加入」 | 确认当前高亮项；无高亮则用输入原文（规范化后归线） |
| 条数 | 本机 ≤8 + 联网 ≤8；三线自动归类不混仓 |
| 点选已关注 | 滚动/高亮名单行，hint 可写「已在关注里」；不 POST 加入 |

**DOM 钩子（写死；可微调样式，不可丢 id/class）：**

| 钩子 | 角色 |
| --- | --- |
| `#tape-search-form` | 外槽；`role="search"`；`:focus-within` 只提亮本层 |
| `#tape-search-input` | combobox 输入；`aria-autocomplete="list"`；`aria-controls="tape-suggest"`；`aria-expanded`；`aria-activedescendant` |
| `#tape-search-submit` | 「加入」；槽内无独立框 |
| `#tape-search-hint` | 安静提示；联网失败也可写在此或写在 suggest 区一行 |
| `#tape-suggest` | `role="listbox"`；打开时揭开 |
| `.tape-suggest-item` | `role="option"`；`id` 供 `aria-activedescendant` |
| `.tape-suggest-src-watched` / `-local` / `-remote` | 来源芯片 |

#### C. 给开发的一页范围（**已准许 · 2026-12-12 · 可开工**）

**1. 蓝框修法（前端 CSS / 少量 DOM）**

- `#tape-search-form`：保留唯一 `box-shadow` 发丝；`:focus-within` **去掉**全局 `--focus-ring` 叠层，改为发丝变亮 / fill 略升。
- `#tape-search-input`：强制 `appearance: none`、`-webkit-appearance: none`、无 border/outline/box-shadow；必要时 `::-webkit-search-decoration` / `::-webkit-search-cancel-button` 隐藏或弱化。
- `#tape-search-submit`：去掉独立 0.5px 发丝边与粗白框；底色/字色区分即可；`min-height`/`min-width` 热区 ≥44。
- 验收：Safari + Chrome 聚焦时肉眼只有**一层**轮廓，无多重蓝框。

**2. 联想 DOM / 空态 / 联网态（前端）**

- 挂载 `#tape-suggest` + `.tape-suggest-item`；维护 `aria-expanded` / `aria-activedescendant`。
- 空输入：关闭 listbox 或只渲染最近关注短列表；**不发**联网请求。
- 有输入：200–300ms 防抖 → 先渲染本机（关注+本地索引）→ 异步填联网；可插「联网检索中…」占位行（非 option，或 `aria-disabled`）。
- 失败：保留本机项；追加一行非可选诚实文案「联网检索未通：{短因}」。
- 确认路径：点 option / 回车 / 点「加入」→ 已关注则定位；否则 `POST /v1/tape/watch`（归线规则同 §15a.5）。
- 成功后：清空输入、收起 suggest、刷新名单；轮询重绘守焦点。

**3. 后端只读检索字段（不写交易逻辑）**

建议只读口（名称可微调，语义锁死）：

| 字段 / 口 | 用途 |
| --- | --- |
| `GET …/tape/suggest?q=&limit=`（或拆 local/remote） | 返回候选数组；**先由服务端或前端拼：watched → local → remote** |
| 每项 `symbol` | 代码（规范化大写） |
| 每项 `sleeve_id` | `crypto_spot` / `us_equity` / `us_future` |
| 每项 `source` | `watched` \| `local` \| `remote` |
| 每项 `name` / `short_name` | 可选短名；没有就省略 |
| 每项 **禁止** | `last` / `change_pct` / `sparkline` / 任何价量字段 |
| 本机源 | 历史成员表（该线）∪ 本机已存真K线/研究档出现过的代码 |
| 联网·币 | 币安公开交易对检索 |
| 联网·美股 | 公开代码检索（**不依赖 TWS 已开**）；只代码+短名 |
| 联网·期货 | 可配置白名单；当前 = 已准许主根；**根集合随产品准许名单扩展** |
| 错误 | 联网失败时 local 仍 200；remote 区带诚实 `remote_error` 文案，不编造列表 |

**不动：** 主网、停机限额、晋升数学、自动开实时订阅、全网荐股/热点榜、合成价、把成员表整表摊开、LLM 下单。

**验收点**

- [ ] 聚焦搜索条：一层外轮廓，无多重蓝框（含 Safari `type=search`）。
- [ ] 「加入」无独立描边，热区 ≥44。
- [ ] 空输入不联网；有输入防抖后本机先出、联网后补。
- [ ] 候选行无价格/涨跌/折线；有来源芯片「已关注 / 本机 / 联网」。
- [ ] 点「已关注」项 → 名单定位/高亮，不重复加入。
- [ ] 点「本机/联网」项或回车/「加入」→ 归线写入关注；三线不混。
- [ ] 断网：本机仍出；联网区诚实失败句，不编列表。
- [ ] 美股联想在 TWS 未开时仍可出公开代码+短名。
- [ ] 期货联想仅已准许根；真源/配置写明根集合可扩展。
- [ ] 主网仍关；无黑话；RSI 只指相对强弱。

#### D. 明确不做（联想专项）

- 全网荐股 / 热点榜当联想。
- 联想里合成价、涨跌、折线。
- 把历史成员表整表摊开当下拉。
- 因联想开主网或自动打开实时订阅。
- 主会话改 `src/` 产品逻辑（本条只进真源；落地交开发）。

---

## 状态

顶栏玻璃卡只有一行：Pulsar · 脉冲 / 自转开关 · **右侧全部状态微点**。不再写「非投资建议」。主网、停机、行情、币种、钥匙等**一律收束成 6px 点**（间距 4px），脉冲和自转都显示。**禁止**顶栏常驻 `$ / ¥` 滑块或与点混排的异形控件。

### 状态点与轻玻璃浮层（硬规则）

**已核实三 bug 反面（不可回潮）：** ① 同一时刻只开一个浮层（互斥）；② 只读说明浮层统一高度；③ 每个点含钥匙都能 hover 预览 / click 锁定。

| 规则 | 规格 |
| --- | --- |
| 形态 | 全部是点；一点一事（停机 / 暂停待命 / 行情 / 币种 / 钥匙…） |
| 命中 | 点外包热区 ≥44px |
| 互斥 | **同一时刻只开一个浮层**；hover / open 换点时关掉其它；**禁止**两层叠在一起 |
| 指针 | **hover** → 浮层预览说明/切换面；**click** → 锁定打开（再点外侧或 Esc 关）；换点关其它 |
| 触控 | **无 hover 依赖**；仅 **click / press** 开关浮层（仍互斥） |
| 浮层材料 | 控制层轻玻璃 fill **0.20–0.30** · blur **≤28**；禁厚砖 |
| 浮层尺寸 | **半高**：内边 5×8 · 圆角 12 · 标题 9 / 正文 11 / 钮视觉 **22** 字 12；**触控热区仍 ≥44**（透明扩大） |
| 只读等高 | 主网 / 停机 / 行情等只读说明浮层：**固定 min-height 或等分结构**；**禁止**因文案长短上下错位 |
| 全点可浮 | **每个状态点含钥匙都必须能出浮层**；钥匙点不得「只有点下去才有反应、无悬停说明」 |
| 币种 | 浮层内切 USD ↔ CNY；写入 `pulsar.ui.currency` |
| 只读态 | 主网 / 停机 / 行情：浮层写当前态与说明；**不能从浮层开主网或直接停机**（停机仍走对话确认）。**行情点 `#pill-tape` 与浮层 `#pop-tape` 同步三态诚实**：按 `quote_stream.state`（`all` / `partial` / `stopped`）与 `channels` 分两行如实呈现「币安公开流」与「盈透 TWS」状态——`all` 溪水青点「全部已订阅」、`partial` 暖琥珀点「部分订阅」（**禁笼统写「已订阅」**，写明未通通道与未订上原因）、`stopped` 静点「未开启」 |
| 颜色 | 安静态溪水深色；行情全部已订阅溪水青；行情部分订阅暖琥珀；主网开启 / 已停机用灯笼椒点；文字在浮层与 `aria-label` / `title` |

模式开关是 **凹槽轨道 + 单颗滑动拇指**：未选标签留在凹槽里，点选时拇指在槽内滑到目标（约 220–280ms，可选极轻回弹）；`prefers-reduced-motion` 时瞬时到位、不滑动。不是两颗独立按钮跳变。未选中的字比选中的淡一档，仍是同一深色。命中高 ≥44，主 tab 段宽 ≥120。

### LIVE

| 数据 | 图标 | 语气 |
| --- | --- | --- |
| `live_enabled === false`（默认） | 电源环，安静 | 诚实默认，不是庆祝 |
| `true` | 同一电源环，灯笼椒 | 警告 |

`aria-label`：「主网交易关闭」或「主网交易开启」。状态变化用**一个** `role="status"` 播报整句。图标不可点。

### 停机

| 数据 | UI |
| --- | --- |
| `kill.tripped === false` | 停机待命 |
| `true` | 已停机 · `{reason}`；`#banner` `role="alert"` |

### 空

| 位置 | 文案 | 下一步 |
| --- | --- | --- |
| 脉冲线程 | 问候在淡溪水光斑下，不是假气泡。1 句副标题；输入无占位；极简建议芯片 `.pulse-suggestions`（≤3–4 枚，含「跑一轮递归自我改进」）。左上只有 44px「新对话」 | 直接打字或点极简建议芯片 |
| 脉冲小行星排 | `asteroids` 空、缺失，或只剩未回测草稿：不出现 | 只画已钉住、已确认升级、卷宗在的策略包 |
| 脉冲历史 | 无过去会话则不出现「历史」。展开后可搜标题 / 摘要 | 新对话后才会列出 |
| 脉冲上下文管理 | 平时静默在后台运行（输入栏无常驻 `#pulse-context` 圆环）；详情收进 `#pulse-model` 悬停提示 | 只有真正发生工具输出裁剪、记忆蒸馏或早期对话折叠时，线程内浮出 `.pulse-context-notice` |
| 行情关注 | 缺名单：默认关注未到。无真K线时价格 `—`、涨跌 `—`、无折线、安静标「无真K线」——彻底禁合成假价 | 主标的仍占第一行「主」；顶部唯一搜索/加入条（单层外轮廓 + 联想 §15g）自动归线；自定义可删 |
| 关注联想 | 空输入：不拉联网，可不展示或只露极短最近关注。联网失败：本机仍出 +「联网检索未通：…」 | 边打边出；先本机再联网；选中才加入；禁编价 |
| 舆情沉底 | 未拉取：一行灰字（本轮未拉取 / 源未到）。不撑大空框 | `<details>` 默认折叠；不作因子 |
| 历史成员表 | 脉冲：缺字段事实卡写「—」；加密/期货未落薄表用 §13d「还没有历史成员表」句。自转主屏无展览 | 对话问 as_of / 覆盖 / 缺口尾巴；点 `#pulse-membership` 只填问句 |
| 数据后台整页 | `#page-datawarehouse` 四块缺字段「—」；缺口空「最近没有记下的缺口。」 | 自转 `#chrome-datawarehouse`；`?view=datawarehouse`；关页回到棋盘 |
| 挖因子宇宙 | （废）主屏不再出现 | 卸 `#mod-mining-universe` |
| 自转小行星 | 暂无露出的小行星 · 在尘埃云回测后可升格（52px 紧凑单行虚线空态条 `.asteroid-empty-strip`） | 不摆三颗草案行星。接口整页失败走页顶 alert |
| 尘埃云 | 还没有目录草稿。可在此粘贴公式；一句话生成、贴链接或开族内赛季，请去脉冲——脉冲会帮你落到尘埃云。 | `#dust-import`；ghost 去脉冲（含「去脉冲开赛」） |
| 尘埃云回测 | 还没有回测。先选风格和区间，点回测。对照：{冠军名}。不会打开主网，也不打到模拟实盘总账。 | 只在已进目录且会算的展开层 |
| 族内赛季简报 | 族内赛季在脉冲发动。这里只刷新冠军和简报。 | `#dust-season-brief` 只读；`#dust-goto-pulse-season` |
| 模拟实盘持仓 | 空仓。代理只在第二沙箱买卖实测。 | 无下单 CTA |
| 模拟实盘成交（有 `sandbox`） | 还没有第二沙箱成交。赢过现在最好的之后才冻住策略，在新落下的真 K 线上买卖实测。聊天里没有下单席。回滚研究说明书不会回滚已经记下的成交。 | — |
| 模拟实盘成交（缺 `sandbox`） | 还没有模拟成交。赢过现在最好的之后会自动记入，不从这里下单。 | — |
| 第一沙箱 | 币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。 | — |
| 递归自我改进快照 | 快照未挂到总览。在脉冲问「说明书」或「递归自我改进」。 | 芯片/切模式 |
| 唤醒对话框清单 | 能力/数据源/工具「尚未报备」；权限「尚未列出本阶段权限。」 | 内核填钩子，不编造舆情或真金 |
| 阶段简报 | `#self-improve-briefing` 默认 hidden | 有阶段结果再揭开 |
| 自转外环行 | `#self-improve-status`「递归自我改进 · 尚无阶段」 | 内核写阶段与定时；见 §6 |
| 回测走步包 / 按月 / 切片 | 无填好的报告则 `#backtest-packet` `#backtest-months` `#backtest-folds` 保持 hidden | 点「回测」出报告后再揭开；不要空下载、不要编造月份 |
| RSI 读数 | RSI(14) — · 待接入 | 超卖 30 / 超买 70 占位仍在 |
| 资产 | 权益 — · 现金 — | 三列仍在 |
| 审计 | 暂无审计事件 | — |
| 滚动模型沙箱降级 | `ok: false` 时展示具体中文原因（如未安装可选依赖、样本不足、前视特征已拦截），绝不填 0 或伪造指标 | 检查可选依赖或样本区间后再试 |
| 量化文献未命中 / 未联网 | 「需要开启联网查询公开摘要权限后才可拉取 ArXiv」或「当前时间锁内无满足条件文献」 | 检查联网权限或换研究主题 |
| 斯普特尼克科研自检 | 「尚未运行科研自检」（无记录时绝不填 0/5 伪造得分） | 点 `#sputnik-eval-run`「跑科研自检」/ `#sputnik-eval-behavior-run`「跑行为自检」或脉冲提问 |
| 执行、对账与灰度准入 | `#fact-oms-reconcile` 写「尚无记录」与 `—`；`#sputnik-exec-summary` 写「执行与准入：对账未运行 · 准入待体检」；`#fact-canary-readiness` 如实逐项标出未达标天数与差距 | 跑第二沙箱或脉冲问「核对账本」「灰度准入体检」 |

禁止空白卡片。每个草案模块带安静的「草案」角标——用户尚未锁定文案与顺序。

### 错

- API 不可达：`role="alert"`「无法连接 API。运行 pulsar serve 后刷新。」
- 发送失败：机器人气泡展示错误；若草稿已清空则提示重新发送。
- 颜色不是唯一错误通道。

### 忙碌

等待回复时：

- 钩子：`html.is-thinking` 与 `#composer.is-thinking`（两处都要）。
- `#send` 内 `.send-label` 隐藏、`.send-pulsar` 显示。发送键不抢焦点、不褪成 disabled 淡片。
- `#send-abort` 去掉 `hidden`，CSS 才显示「中止」。
- 线程 `details.thinking#thinking-row.is-thinking`：summary 可见「思考中」→「执行中」→（失败）「已停住」，默认折叠。`.thinking-body` 收想/做/进度/还在跑/停住原因，不收 JSON。
- 有会话长跑时 `#pulse-goal` 常驻在 composer 内：一行摘要跟着最新 progress；蒙眼重放先选 `#pulse-goal-replay` 起点再准许；细部仍只在 thinking。不要另开仪表盘进度条。
- 刷新 overview 每 8s，不打断正在输入。

### 玻璃（不是用户设置）

永远浓玻璃（`--glass-tint`）。无界面开关、不写 `pulsar.ui.glass`。`prefers-reduced-transparency: reduce` 时强制不透明表面，忽略模糊。`prefers-reduced-motion: reduce` 关闭变形与呼吸。

### 尘埃云行 / 市场卡展开

- 尘埃云行默认折叠：名称、资产线、一枚状态芯片（草稿 / 已报备待准许 / 摘要失败须补齐 / 已在目录 / 引擎不会算 / 已回测 / 赛季结论已写明 / 升为小行星待确认 / 已升为小行星 / 拒绝）。展开后才见公式、`.dust-backtest`（已进目录才有）、`.dust-backtest-verdict`、未赢过现任的那一句、长 id。闸门没过时不放可点的「升为小行星」（§14e）。
- 点行展开/收起。展开态只留在内存（`Set`：`expandedFactors` / `expandedFreezes`），不写 localStorage；总览轮询重绘后仍保持。展开层回测与审视层是同一渲染，不另做图。
- **斯普特尼克关注名单与市场环境（`#sputnik-market-watch`）：**（**2026-12-15 迁自原 `#mod-tape`**）三线市场环境读数 + 唯一轻玻璃发丝搜索/加入条 `#tape-search-form`（**单层外轮廓**；边打边出联想先本机再联网；选中才加入 + 自动归线；无 `.tape-add` 白输入框）+ `#tape-watchlist`（平时不画移除叉号；点「编辑」`#watchlist-edit-toggle` 进入编辑态才出现 `.tape-drag-handle` 同线拖动排序与 `.tape-remove` 移除自定义/种子标的，点「保存」/「取消」退出）。彻底禁止展示合成假价与假折线；无真K线时显示 `—` / `—` / 无折线 /「无真K线」。**无** `#tape-markets`、**无** `#tape-movers`。舆情 `#tape-sentiment` 并入斯普特尼克第四块 `#sputnik-intel`（与研报/预测一起标注「仅作研究笔记 · 不作晋升依据」）。**不画**「按因子出票」，**不读** `tape.picks`。**禁止**在 `.board` 上保留 `#mod-tape` 或复活 `#mod-mining-universe`。
- `watchlists` / `replay` 缺失时用 BTCUSDT、SPY/QQQ、MES 占位，并标 **默认关注**，不是假券商数据。主标的仍在各线第一行。
- **冻住之后的买卖按标的组：** 见上文「按标的分组」。`button.book-group-head.book-group-toggle` 只靠点击；可见 `.book-group-chevron`；组头带 `.book-group-pnl`。禁止 hover 展开 / mouseleave 收起。首次进入默认收起；同一审视层 / 沙箱面板会话内用内存 `Set`（键建议 `freeze_id|symbol`）记住点开过的组，总览重绘后不得抹成收起。
- 命中区 ≥ 44px。顶栏不得挡住第一列标题或第一行。

---

## 桌面与 ~900px

| | ≥901px | ≤900px |
| --- | --- | --- |
| 脉冲 | 整视口代理；空态居中；有消息后线程滚、输入停靠 | 同结构；composer 全宽；触控 ≥ 44px |
| 自转 | 顶栏玻璃 + 纯通栏三行：小行星通栏 → 尘埃云通栏 → 小 Pulse 窗通栏紧凑（§16E） | 同序单列堆叠；小 Pulse 粘底 |
| 斯普特尼克 | 顶栏 `#chrome-datawarehouse` 揭开五块整页；`#sputnik-regime` 三列并排 | 五块单列堆叠；`#sputnik-regime` 纵向堆叠 crypto → equity → future |
| 资产线 | 三列/三板块分列，互不共用数字 | 纵向堆叠 crypto → equity → future |
| 模式控件 | 顶栏一行胶囊，两项都看得见 | 仍一行，不把品牌挤到第二行 |
| 币种 | 顶栏币种微点 → 轻玻璃浮层内 $ ↔ ¥，命中 ≥44px | 同左；触控靠 click/press |
| 375px | 允许纵向滚 | 禁止横向溢出 |

不要做 iPhone 状态栏 / Home Indicator。不要把 `html/body` 锁死到无法显示停靠输入：脉冲下代理表面占满剩余视口，线程内部滚动。**自转与斯普特尼克必须整页可滚动**：禁止 `overflow: hidden` 裁底。固定顶栏用 spacer + `--chrome-offset` 让出第一列，不要靠缩小字号。

---

## 无障碍

- 焦点顺序 = 视觉顺序。脉冲：新对话 →（有历史）历史 → 搜对话 → 模式 → `#chrome-datawarehouse`（`S1` 卫星胶囊）→ **可操作状态点**（币种等；只读态点可 Tab 进浮层说明，行情点 `#pill-tape` 读屏包含两路通道诚实态）→（空态小行星卡）→ 线程（含「改」/「思考」summary / `.self-improve-card` 内「准许这一轮」与「暂不执行」/ `.self-improve-briefing-card` summary / 只读科研与执行事实卡 `#fact-cross-sectional` · `#fact-portfolio-risk` · `#fact-research-loop` · `#fact-rolling-ml` · `#fact-literature` · `#fact-agent-evals` · `#fact-oms-reconcile` · `#fact-canary-readiness`）→（空态极简建议芯片 `.pulse-suggest-chip`）→ `#pulse-model` →（有目标）可见的目标动作与重放起点芯片 → 输入 → 发送 →（思考时）中止。跳过调教管理面板（界面没有这块）。`.pulse-context-notice` 使用 `role="status"` `aria-live="polite"`，不抢焦点。自转：模式 → `#chrome-datawarehouse`（默认 `S1` 卫星胶囊）→ 可操作状态点 → 小行星卡 → 尘埃云头部 `#self-improve-status` 与尘埃云行 → 小 Pulse。`data-view=datawarehouse` 时：顶栏「脉冲 Pulse」/「自转 Spinning」/ `#chrome-datawarehouse`（展开「斯普特尼克」）→ 六块内容（`#tape-search-input` / `.sputnik-watch-head` 内的 `#sputnik-quote-stream` 与 `#watchlist-edit-toggle` / 仅 `partial` 出现的 `#sputnik-quote-missing` 展开控件 / 仅编辑态出现的 `.tape-drag-handle` 与 `.tape-remove` / 只读档案格 / `#intel-filter-*` / `#intel-add-toggle` / 基本面说明 / `#sputnik-research-lineage` 头部的 `#sputnik-eval-run`「跑科研自检」与 `#sputnik-eval-behavior-run`「跑行为自检」原生按钮，命中均 ≥44px、跑分时 `aria-busy="true"` 并在完成或失败后由 `#sr-status` 播报结果）。搜对话只在 `#pulse-sessions` 展开时进 Tab。浮层打开时 Esc 关闭；焦点落在浮层内第一个可操作控件。斯普特尼克整页无页内 `#datawarehouse-close`，按 `Escape` 依 `sputnikReturnMode` 回到进入前模式。
- 回测专业 K 线与买卖点无障碍：`.backtest-symbol-pills` 与 `.backtest-view-switch` 使用原生 `button` + `aria-pressed`（不可用时 `disabled` + `title`）；K 线画布包裹容器带 `role="img"` 与 `aria-label`（说明当前标的、视角、成交钟与净收益结论）；`.backtest-trades tbody tr` 支持键盘回车/空格触发同步居中与高亮，保证不纯靠颜色表达买卖方向（图上「买」/「平」/「止」文字与箭头双写）。
- 关注编辑态无障碍：`.tape-drag-handle` 支持键盘焦点与上下键调序（或等价可访问移动按钮），并由 `#sr-status` 播报「{symbol} 已移至第 n 位」；非编辑态不进 Tab 序。
- 小行星按钮是原生 `button`。脉冲选中用 `aria-pressed`；自转展开用 `aria-expanded`。审视层 `role="dialog"`，Esc / 右上小叉（`#asteroid-close`，可见 ✕，`aria-label="关闭"`）/ 遮罩退出。角标装饰 `aria-hidden`；市场名只在 `aria-label`。策略风格是两键 `aria-pressed` 分段；止损 / 止盈有可见 label；`.leg-chip` 用原生 checkbox（视觉隐藏、命中整颗胶囊）。组合芯片装饰 `aria-hidden`，卡 `aria-label` 含「组合」。`#backtest-packet` 有报告才进 Tab（文案「下载走步包」，命中 ≥44px）。`#backtest-months` 格内写带符号的净收益，颜色不是唯一通道；月格不进 Tab。
- 冻住买卖组头：原生 `button.book-group-head.book-group-toggle`；`aria-expanded` 只跟点击（以及会话内重绘时按内存 `Set` 还原）；`aria-controls` 指向 `.book-group-body`；`aria-label` 含标的、买/卖笔数、冻住后净盈亏。`.book-group-chevron` 装饰 `aria-hidden`。盈亏数字可见且读屏都能读到；颜色不是唯一通道。重绘不得把已展开的组悄悄收起。
- 固定顶栏不得挡住焦点（WCAG 2.2 Focus Not Obscured）：`scroll-padding-top` 与 spacer 同步 `--chrome-offset`。审视层底栏同样不得挡住焦点：`#asteroid-actions` 贴在卡片底，不 sticky 盖在仓行上。
- 分段按钮：`aria-pressed` 匹配可见选中态。脉冲 `.composer-chrome` 只留 `#pulse-model`（悬停/title 附背景上下文容量详情）；原 `#pulse-context` / `#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-membership` 彻底撤除。斯普特尼克 `#sputnik-quote-stream` 用 `aria-pressed` + `data-stream-state` + 明确文字（「实时行情」/「关注行情 · 已订阅」/「部分订阅」）与 `#sputnik-quote-detail`（「仅币安已连 · 盈透 TWS 未通」），颜色绝不是唯一通道。不要为调教再加一层种类钮。
- 装饰光斑 / 色点：`aria-hidden="true"`。
- 停机对话框：`role="alertdialog"`，Esc / 取消关闭，破坏性靠右。
- 递归自我改进：脉冲对话内 `.self-improve-card` 为 `role="region"`（`aria-label="递归自我改进报备审批"`），底部「准许这一轮」（creek-700，非灯笼椒）与「暂不执行」（ghost）均 ≥44px；自转 `#self-improve-status` 点击打开的审计与定时抽屉 `#self-improve-dialog` 为 `role="dialog"`，Esc / 取消 / 遮罩关闭，`#self-improve-live` disabled 不进 Tab，定时开关 / 间隔 / 已授权范围内开工 / 暂停 / 停这一轮 / 看简报命中 ≥44px。
- `#pulse-goal`：`aria-live="polite"`；`aria-label` 含「本会话目标」与状态中文，并写明「准许只开本会话长跑，不会打开主网」。按钮命中 ≥44px。按 `data-state` 显隐，隐藏钮不进 Tab（`hidden`）。自转整条 `display: none`。蒙眼重放：`#pulse-goal-replay` 芯片用 `aria-pressed`；日排 `role="group"`；未选时准许不进 Tab。
- RSI：轨道旁必须有「RSI(周期) 值 · 超卖/中性/超买」文本。
- `prefers-reduced-motion` / `prefers-reduced-transparency` 必须有 CSS 分支。减少动态：脉冲星静帧仍在，束不转，「思考」仍可展开；`.self-improve-card`、`.pulse-context-notice` 与全部线程内科研/执行事实卡瞬时出现；`done` 收目标条立刻收；`.eval-case-dot` 保持静态圆点。减少透明：`#thinking-row` 与 composer 玻璃、`#pulse-goal`、`#pulse-model` / `.pulse-suggest-chip` / `.pulse-context-notice` / `.self-improve-card` / `#sputnik-quote-stream` / `#sputnik-quote-detail` / `#pulse-session-search` / `#fact-cross-sectional` / `#fact-portfolio-risk` / `#fact-research-loop` / `#fact-rolling-ml` / `#fact-literature` / `#fact-agent-evals` / `#fact-oms-reconcile` / `#fact-canary-readiness` / `.eval-layer-tag` / `.readiness-check-row` / `.lineage-runtime-strip` / `#sputnik-exec-summary` / `#sputnik-eval-run` / `#sputnik-eval-behavior-run` 回退实色 `--color-surface` + `var(--color-border)` 实色描边。科研与执行事实卡内状态胶囊 `.fact-verdict-pill`、基准行 `.eval-case-dot` + `.eval-case-status` 与准入清单行 `.eval-case-dot` + `.readiness-check-status` 一律颜色与文字双写，不纯靠颜色传达状态。
- `.send-pulsar` / `.pulse-spin` 装饰 `aria-hidden`。忙碌态用 `aria-busy`。可见标签是 `.thinking-label` 当前态（思考中 / 执行中 / 已停住 / 思考）；原生 `details/summary` 宣布展开/折叠。`.thinking-stall` / `.thinking-fail` 用可见文字，不只靠颜色。
- 命中区 ≥ 44px。焦点环 2px 偏移，对比 ≥ 3:1。

---

## 文案清单（界面）

**全页面副标题与说明文案瘦身规范（2026-12-17 定稿）：**
- 模块副标题最多 **1 句短句（≤18 字）**，只说「是什么」（如必须列举功能点，压缩为一句话，不堆叠长段落）。
- **严禁**在三条资产线底下重复贴免责（删除 3 条 `.asteroid-sleeve-foot`「第一沙箱只拉真 K 线…」）。
- 空态只写 **1 行短句（≤18 字）**，采用紧凑 52px 单行虚线空态条，不空出半屏大框。

| 位置 | 文案 |
| --- | --- |
| 模式 | 脉冲 Pulse / 自转 Spinning |
| 品牌 | Pulsar（P2 星核 + 干涉环，顶栏无免责声明） |
| 问候 | 有事直接问 Pulsar（副标题：`研究策略、查明细或调停机，默认模拟实盘`；输入无占位） |
| 极简建议芯片 | `.pulse-suggestions`（≤3–4 枚，非工具栏；含自然语句「跑一轮递归自我改进」） |
| 小行星模块 | 副标题：`已升级的策略包；点开看回测、假设与模拟实测` · 三线空态：`暂无露出的小行星 · 在尘埃云回测后可升格`（52px 紧凑空态条；「已收起 (n) ›」移至板块头右侧；删三线底部 `.asteroid-sleeve-foot`） |
| 审视五节 | 假设 / 策略 / 回测 / 挖掘 / 复盘（空则「草案」；草案隐藏策略节） |
| 策略风格 | 保守 / 激进 |
| 止盈止损 | 止损 % / 止盈 % |
| 因子腿 | 同资产线目录因子 |
| 组成新行星 | 组成新行星（种子可见；组合行星与草案隐藏） |
| 组合卡 | 组合（安静芯片，与状态芯片同一行） |
| 对准 | 对准 {name}（可取消） |
| 芯片 | 仅极简建议芯片 `.pulse-suggestions`（非工具栏） |
| 发送 | 发送（等待时换成脉冲星，不用「发送中…」/「思考中」） |
| 中止 | 中止（溪水 ghost，不是停机） |
| 改 | 改（用户气泡，改完重发） |
| 思考 summary | 思考中 / 执行中 / 已停住（进行中）；收口进气泡后成功态改回「思考」，失败态保留「已停住」 |
| 思考·做 | 调用 {工具中文名}（.thinking-tool） |
| 思考·进度 | {短说明}（.thinking-progress；字段来自 progress 事件，不写死模型回复模板） |
| 思考·还在跑 | 还在跑，暂时没有新输出（.thinking-stall；可用事件 text 覆盖） |
| 思考·停住 | 停住：{原因}（.thinking-fail；原因来自 fail.text） |
| 目标条 kicker | 目标 |
| 目标·待准许摘要 | 准许后才会接着跑（可选；`proposed`） |
| 目标·未选起点摘要 | 先选重放起点，再准许（`need_start`） |
| 目标·已选起点摘要 | 从冻结点 · MM-DD 蒙眼重放到现在 / 从自选 · MM-DD 蒙眼重放到现在 |
| 目标·准许 | 准许（本会话长跑开/续；不会打开主网。禁止 Allow / 批准主网） |
| 目标·继续 | 继续 |
| 目标·暂停 | 暂停 |
| 目标·清除 | 清除 |
| 目标·aria | 本会话目标 · {状态中文} · 准许只开本会话长跑，不会打开主网 |
| 重放起点 kicker | 重放起点 |
| 重放·冻结点 | 冻结点（有日：「冻结点 · MM-DD」） |
| 重放·自选 | 自选日起 |
| 重放·脚注 | 蒙眼重放到现在 |
| 重放·日芯片 | MM-DD（tabular；范围：冻结日次日…今天） |
| 展开 | 展开到脉冲 Pulse |
| 币种 | 脉冲与自转：顶栏币种微点 → 浮层内 $ / ¥（无常驻滑块） |
| 资产线 | BTC 现货 / 美股 / 美股期货（下挂 `crypto_spot` 等 id，muted） |
| 尘埃云模块 | 主标题「尘埃云」· 副标题合并：`目录因子筛选与回测；去脉冲发动赛季` · 人手导入 · 闸门：准许进目录 → 回测 → 确认升小行星 · 外环全称递归自我改进（挂旁，非本体） |
| 模拟实盘模块 | 模拟实盘与复盘自进化 · 两个沙箱：第一只拉真K线，第二才买卖实测 · 回滚说明书 ≠ 回滚成交 |
| 第一沙箱 | 币安公开 K 线 / 盈透 TWS · 只拉真 K 线，不在这里下单 |
| 第二沙箱 | 冻住后的新真 K 线 · 延迟（信号后下一根成交）· 滑点 · 佣金 · 不打开主网 |
| 模拟实盘摘要（有 `sandbox`） | 第一只拉K线 · 第二实测 n 笔 · 冻住 n · 第二段样本 n 根 · 未开主网 |
| 模拟实盘摘要（缺 `sandbox`） | 成交 n 笔 · 持仓 n · 三条资产线分账 |
| 模拟实盘空态（有 `sandbox`） | 还没有第二沙箱成交。赢过现在最好的之后才冻住策略，在新落下的真 K 线上买卖实测。聊天里没有下单席。 |
| 模拟实盘空态（缺 `sandbox`） | 还没有模拟成交。赢过现在最好的之后会自动记入，不从这里下单。 |
| 冻住买卖组头 | `{标的}` · 买 n 笔 · 卖 n 笔 · 冻住后净盈亏 {带符号或 —}（`.book-group-pnl`；读屏 aria-label 同口径） |
| 冻住买卖组头·chevron | 装饰三角，收起 ▸ / 展开 ▾（`.book-group-chevron`，`aria-hidden`） |
| 脉冲总览·第二沙箱（有冻住） | 冻住 n 条。BTC 现货第二段 a 根 · 美股 b 根 · 美股期货 c 根。合计 n 根。{待下一根 / 第二实测 / 为何没推进 / 还在跟进}。对照还在变长，不会拿去准许盈透纸面。第一沙箱只拉行情。未开主网。（§11a） |
| 脉冲总览·第二沙箱（无冻住） | 还没有冻住的对照。赢过现在最好的之后才会冻住，再在新落下的真 K 线上买卖实测。 |
| 第二沙箱·有新样本 | 「{名}」{资产线}：第二段已有 {n} 根真 K 线。{本轮模拟成交 n 笔。/ 信号没变，没有新成交。} |
| 第二沙箱·没有新K线 | 「{名}」{资产线}：冻住之后还没有新的真 K 线，没有编成交。 |
| 第二沙箱·档案不合格 | 「{名}」{资产线}：研究档案不合格，跳过对照。没有改这份已存的 K 线，也没有补造 K 线。 |
| 第二沙箱·还在跟进 | 服务会自己跟进对照。还在等下一根真 K 线落下来。 |
| 第二沙箱事实卡 kicker | 第二沙箱（可选；冻住 n · 三线第二段根数 · 第二实测 n · 一句推进原因） |
| 研究档案·合格 | 「{符号}」{资产线}：研究档案合格。共 {n} 根，最后一根到 {as_of}。盘源 {盘源中文}。（已存须再写过时，§12b/d） |
| 研究档案·缺盘 | 「{符号}」{资产线}：本机没有研究档案（缺盘）。没有编 K 线，这条线先不跑。 |
| 研究档案·不合格 | 「{符号}」{资产线}：研究档案不合格，不上送对照。原因：{人话}。没有改这份已存的 K 线，也没有补造。 |
| 不合格原因人话 | 没有 K 线 / 有重复时间 / 时间倒序 / 高低价写反 / 价格不是正数 / 没有时区 / 中间缺了行情（§12c；禁止念键名） |
| 通道断·有已存 | {资产线}「{符号}」：通道断了，改用本机已存真 K 线，并写明过时。最后一根到 {as_of}。不当成此刻成交价。没有编 K 线。 |
| 通道断·无已存 | {资产线}「{符号}」：通道断了，本机也没有已存真 K 线。这条线先不跑，没有编。 |
| 续写·续上了 | {资产线} 续上了：追加 {extended_n} 根，续到 {as_of}。没有开主网，没有晋级。 |
| 续写·已最新 | {资产线} 已经续到最新已完成交易日（或小时），不用再拉。 |
| 续写·TWS不可用 | 美股 / 美股期货续线要人开 TWS。现在通道不可用，没有假装续上。 |
| 续写·币安不可用 | 币安小时线通道不可用，没有假装续上。 |
| 续写·失败 | {资产线} 续写失败{：人话}。缺口已记下，没有编价格，没有假装续上。 |
| 研究档案事实卡 kicker | 研究档案（可选；合格/缺盘/不合格一句） |
| 续写事实卡 kicker | 续写（可选；续上/失败/通道不可用一句） |
| 市场环境与关注名单 | 斯普特尼克模块一 `#sputnik-market-watch`（三线环境读数 + `#tape-search-form` + `#tape-watchlist` + 编辑态「编辑/保存/取消」；平时不画移除叉号；无真K线写 `—`；禁假折线）。**自转主屏不再有 `#mod-tape`** |
| 历史成员表（工具用语） | 历史成员表 · 按研究时点点名 · 不能加入关注、不能出票、不能拿来比谁赢 |
| 成员表入口 | （已从输入栏撤除 `#pulse-membership`；在脉冲直接对话提问覆盖 / as_of 人数 / 缺口尾巴） |
| 成员表说明 | 只读问覆盖 / as_of 人数 / 缺口尾巴，不会开主网，不会拉全量，不会改停机和限额 |
| 成员表事实卡 kicker | 历史成员表 |
| 成员·as_of | {资产线} 历史成员表：研究时点 {as_of} 共 {n} 只。这是花名册，不是关注名单。…（§13d） |
| 成员·覆盖 | {资产线} 本机研究档已有 {covered_n} 只有真 K 线，覆盖到 {last_as_of}。… |
| 成员·缺口 | {资产线} 缺口尾巴（最近 {limit} 条）：… 缺价写缺口，不编 K 线。 |
| 斯普特尼克入口 | `#chrome-datawarehouse[data-surface="sputnik"]`（**脉冲和自转均默认收起为 `S1` 卫星图标胶囊** `aria-label="斯普特尼克"`，仅激活斯普特尼克页时平滑展开「斯普特尼克」文字，≤900px 仍收成图标；不占棋盘格） |
| 斯普特尼克页标题 | 斯普特尼克（`S1` 图标 + 副标 `Sputnik`） |
| 斯普特尼克退出 | （已移除页内 `#datawarehouse-close`；走顶栏「脉冲 Pulse」/「自转 Spinning」胶囊或 `Escape` 按 `sputnikReturnMode` 返回） |
| 斯普特尼克 lede | `市场环境、关注名单、档案覆盖与投研留痕（只读）`（删掉关注名单上方冗余 `.dw-note`） |
| 投研情报隔离标签 | 仅作研究笔记 · 不作晋升依据（`.intel-disclaimer`，每条必带） |
| 投研情报空态 | 还没有投研情报留痕。可在此记录研报摘要或市场笔记，仅作研究笔记、不作晋升依据。 |
| 基本面未接通说明 | 尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。 |
| 缺口/overlay 口径 | 缺口日志只追加、页面只看最近尾巴；状态只显示这只现在是缺口、放弃还是不可用——不把整份日志再抄进状态。 |
| 旁路说明 | `旁路归档与研究主档隔离存放` |
| 挖因子宇宙 / 数据后台（旧称） | （废）主屏不再出现挖因子宇宙；界面文案统一称「斯普特尼克」（仅后端路由保留 `/v1/datawarehouse`） |
| 选股宇宙 | （废）全网废除；关注名单迁入斯普特尼克模块一 |
| trial_run | （废·废弃数据）界面永不出现路径或模块 |
| 回测 | 回测 · 对照现任冠军、买入持有和现金 |
| K 线视角切换 | 全窗口 / 时段留出（后 1/5） / 冻住后实测（仅已冻住小行星启用） |
| K 线买卖标记 | 买（向上溪水青 `#0E7490`/`#2BB8C4`）/ 平·止（向下红彩椒 `#E23D28`），图形与文字双写 |
| K 线无真数据空态 | 暂无该标的真实 K 线数据，无法绘制蜡烛图与买卖点；不会编造假 K 线。 |
| 回测空态·尘埃云初筛 | 还没有回测。先选风格和区间，点回测。对照：{冠军名}。不会打开主网，也不打到模拟实盘总账。 |
| 回测空态·审视层卷宗 | 卷宗里还没有这份回测。初筛在尘埃云展开里做，对照现任冠军，人确认之后才会出现在棋盘上。不会打开主网，也不打到模拟实盘总账。 |
| 回测结论行 | 这段净收益 {±x%}，对照：{名} {±y%}。 / 这段没有赢过{名}。 |
| 升为小行星确认 | 确认把「{名}」升为小行星？{回测已写明 / 族内赛季结论已写明}。对照：{名}。升上去会冻住假设和公式，出现在棋盘上。不会自动冻住买卖，也不会打开主网。 |
| 还不能升 | 还不能升为小行星。先准许进目录，再在展开里看完回测（对照：{名}），或等族内赛季结论。 |
| 去脉冲开赛 | 去脉冲开赛 |
| 赛季空简报 | 族内赛季在脉冲发动。这里只刷新冠军和简报。 |
| 回测盘源 | 真K线 / TWS / 合成（合成不得写成真盘或「合成盘口」扮活） |
| 回测徽章 | 合成（`#backtest-tape-badge`，仅 `tape=synthetic`） |
| 回测成交时钟 | 回测成交 → 信号后下一根收盘 |
| 纸面成交时钟 | 纸面成交 → 第二沙箱：信号后下一根开盘，含滑点与佣金 |
| 回测毛净 | 毛收益 / 净收益 / 费用拖累 |
| 回测切片 | 全样本切片诊断 |
| 回测切片说明 | 同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。 |
| 回测留出 | 时段留出（禁止「样本外」） |
| 回测留出对照 | 时段留出 vs 现任冠军（种子仍是 RSI(14) 时写 RSI(14)） |
| 回测切片胜出 | 切片胜出（禁止「折叠胜出」） |
| 回测按月 | 净收益·按月 |
| 回测走步包 | 下载走步包 |
| 回测同列 | 同资产线独立走步，不是组合盈亏。 |
| 回测成交空 | 这段没有成交。 |
| 回测拒绝·留出 | 时段留出未击败现任冠军（键 `holdout_did_not_beat_incumbent`；种子仍在位时 `holdout_did_not_beat_baseline`） |
| 回测拒绝·切片 | 切片诊断多数未过（键 `walk_forward_majority_failed`） |
| 新对话 | 新对话 |
| 历史 | 历史 |
| 搜对话 | 搜标题或摘要 |
| 调教 | 无控件。从对话正向经验和调试过程摘取，自动进系统提示。 |
| 模型与静默上下文提示 | Grok / DeepSeek / Gemini / OpenRouter / 兼容 / 本地规则（`#pulse-model` 悬停/title 附：「上下文容量 {n}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网」） |
| 模型接口弹窗（`#llm-dialog`） | `#llm-provider` 6 项预设：`Grok` / `DeepSeek` / `Gemini`（`https://generativelanguage.googleapis.com/v1beta/openai`）/ `OpenRouter`（`https://openrouter.ai/api/v1`）/ `兼容接口` / `本地规则`；`#llm-base` placeholder：`https://api.x.ai/v1`；`#llm-note` 读取失败按状态码大白话区分（`401`/`403` 钥匙无效或权限不足 · `402` 该接口余额或额度不足，请充值或换一把钥匙 · `404` 接口地址缺少路径后缀并举 Gemini/Grok 例 · 网络不可达提示检查网络或代理设置） |
| 沙箱重置工具标签（`TOOL_ZH`） | `propose_sandbox_reset` → `报备重置模拟账` · `grant_sandbox_reset` → `准许重置模拟账`（先报备、人准许后才重置本机模拟账，绝不开主网或改停机限额） |
| 上下文整理轻提示 | `.pulse-context-notice`（仅实际发生裁剪/蒸馏/折叠时出现）：「较早对话与工具细节已自动整理，关键经验已记入长期记忆」 |
| 递归自我改进·线程审批卡 | 眉题「递归自我改进 · 报备审批」· 状态胶囊 `.self-improve-card-state`「待准许 / 运行中 / 已中断 / 本轮完成 / 已暂缓 / 已停住」· 报备主钮「准许这一轮」· 报备幽灵钮「暂不执行」· 中断主钮「从断点继续」· 中断次钮「暂不继续」· 运行中止「停这一轮」 |
| 递归自我改进·断点中断摘要 | `执行中途断网或服务重启，已完成前 N 步并保存断点，不会打开主网。`（可附最后一个已完成步骤标签） |
| 递归自我改进·诚实边界 | 永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。 |
| 实时行情开关（斯普特尼克） | `#sputnik-quote-stream`：`stopped`「实时行情」/ `all`「关注行情 · 已订阅」（溪水青点）/ `partial`「部分订阅」（暖琥珀点，禁笼统写「已订阅」）；忙碌「订阅中… / 断开中…」 |
| 实时行情部分订阅明细 | `#sputnik-quote-detail`（仅 `partial` 显）：「仅币安已连 · 盈透 TWS 未通」（按通道动态拼写），可展开/悬停 `#sputnik-quote-missing` 看未订上标的与原因 |
| 实时行情说明 | 只订关注名单，写入短缓存，不会改研究档案，不会打开主网 |
| 顶栏行情点浮层 | `#pop-tape`：标题「全部已订阅 / 部分订阅 / 未开启」；两行分列「币安公开流：已连 / 未通 / 未开启」「盈透 TWS：已连 / 未通 / 未开启」 |
| 关注主标的 | 主（安静标记；各资产线第一行） |
| 舆情 summary | 舆情笔记（不作因子）· {摘要或灰字空态} |
| 移除关注 | aria「从关注移除 {symbol}」（仅 custom） |
| 准许 / 取消 | 准许开工 / 取消 |
| 冻结核 | 永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。 |
| 主网成交勾选 | 主网成交 · 不会被外环自己打开（保持未勾选） |
| 按间隔报备 | 按间隔报备（`#self-improve-schedule`） |
| 间隔 | 1 小时 / 6 小时 / 24 小时 / 7 天 |
| 已授权范围内定时开工 | 勾选后，到点可在已收权限内自己跑一轮。仍不打开主网，不改停机和限额。没勾时，定时只报备，等人点准许开工。 |
| 暂停定时 | 暂停定时 |
| 停这一轮 | 停这一轮 |
| 看简报 | 看简报 |
| 待人准许 | 没有待准许的新公式或新马。模型不能自己准许。 |
| 缺口 | 缺口会写明缺什么，不编造舆情或真金。 |
| 阶段简报 | 阶段简报 · 是否达成（模拟收益 / 对照现在最好的 / 说明书去留）· 缺口 |
| 自转外环行 | 递归自我改进 · 尚无阶段 / 已报备 / 进行中 / 已中断 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看 |
| 资产点（§16） | 顶栏 `#chrome-assets-dot`（废主屏「个人资产纵览」大模块） |
| 分账合计 | 分账合计 · 仅展示，不是交易数字（仅资产浮层脚注） |
| 状态芯片·小行星 | 已钉住（**卡面右上钉图标**，禁「已 pin」字芯片）/ 没赢过 / 模拟实测中 / 已收起 / 尚未冻住买卖 / 拒绝。尘埃云不用「候选」占坑 |
| 状态芯片·尘埃云 | 草稿 / 已报备待准许 / 摘要失败须补齐 / 已在目录 / 引擎不会算 / 已回测 / 赛季结论已写明 / 升为小行星待确认 / 已升为小行星 / 拒绝 |
| 账本模式 | paper/sim → 模拟实盘；testnet → 模拟实盘（测试网作次要） |
| RSI 脚注 | 本页 RSI 仅指相对强弱指标。 |
| 停机确认 | 停机将拒绝后续下单。这是审计事件，可复位，但不能从对话打开主网。确认停机？ |
| 待分资产线 | 晋升行缺少资产线，不能并入任一列。 |
| 默认关注 | 默认关注（占位，不是券商数据） |
| 草案 | 草案 |
| 审视动作 | 钉住 / 已钉住 · 保存（废「钉到脉冲」） |
| 挖掘空态 | 还没有挖掘记录。对照现在最好的那一匹走脉冲唤醒或说「开始研究」，赢了才会写到这里。 |
| 确认成功（多张） | 已确认：{名…}。可以进回测（或对照晋升）。本轮回测名额还剩 {k} 张。未确认还挂 {m} 张。 |
| 确认成功（单张） | 已确认「{名}」。可以进回测。未确认还挂 {m} 张。 |
| 确认部分 | 已确认：{名…}。还差确认：{名…}。未确认还挂 {m} 张。 |
| 还差确认 | 还没确认，不能进回测。未确认：{名…}。你可以说「确认这几张」或点名「准「{名}」进回测」。 |
| 回测名额已满 | 本轮回测名额已满（最多 4 张）。已确认的先挂着；下一轮再说，或先说「调高本轮回测上限到 {n}」。 |
| 确认未对上 | 没对上要确认的小行星。可以说「还有哪些没确认」，或报名字。 |
| 调高·报备 | 想把「{上限中文名}」从 {旧} 调到 {新}。理由：{一句}。说「准许」后生效。递归自我改进和外环不能自己抬高。 |
| 调高·生效 | 已准许。「{上限中文名}」现在是 {新}（原先 {旧}）。本会话生效。 |
| 调高·拒绝 | 好，维持 {旧}。需要时再说要调哪一项。 |
| 上限总览 | 现在的组建上限：因子公式 {a}；每资产线每轮新组 {b}；未确认挂起 {c}；每轮回测 {d}；未准许公式报备 {e}。要调高哪一项，直接说目标数字。 |
| 撞上限·公式 | 「{因子名}」已有 {n}/{cap} 个已准许公式，不能再加。可以说「把这条因子的公式上限调到 {建议}」。 |
| 撞上限·新组 | {资产线} 这一轮已新组 {n}/{cap} 张小行星。可以说「确认几张」腾出名额，或「把每轮新组上限调到 {建议}」。 |
| 撞上限·未确认 | 未确认已挂 {n}/{cap} 张，不能再组新的。先说「确认这几张」或「还有哪些没确认」；要抬高就说「把未确认上限调到 {建议}」。 |
| 撞上限·回测 | 本轮已回测 {n}/{cap} 张。下一轮再来，或说「把本轮回测上限调到 {建议}」。 |
| 撞上限·报备公式 | 待准许的新公式已有 {n}/{cap} 条。先准许或撤回一条，或说「把同时报备上限调到 {建议}」。 |
| 确认事实卡 kicker | 确认（可选；已确认 n · 未确认还挂 m · 本轮回测名额剩 k） |
| 上限报备事实卡 kicker | 组建上限（可选；旧→新 · 待准许） |
| 滚动模型沙箱事实卡 | `#fact-rolling-ml`：眉题「严格滚动模型沙箱」· 模型家族「线性岭回归 / 梯度提升树 / 轻量卷积时序 / 轻量循环时序」· 状态「通过 / 淘汰 / 后端不可用」· 固定声明「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」 |
| 量化文献挖掘事实卡 | `#fact-literature`：眉题「量化文献挖掘」· 来源「ArXiv 公开摘要 / 本地离线摘要」· 状态「已存笔记 / 需联网权限 / 无满足时间锁文献」· 固定声明「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」 |
| 科研能力自检事实卡 | `#fact-agent-evals`：眉题「科研能力自检」· 层级标签 `.eval-layer-tag`「内核自检 / 行为自检 / 全层双检」· 状态「{score_n}/{total_n} 全通过 / {score_n}/{total_n} 需排查」· 内核 5 项中文名「断网与重启续跑韧性 / 五类前视防线拦截 / 纯随机噪声零误晋升 / 植入信号检出与分叉改善 / 效率缓存与权限红线」· 行为 4 项中文名「记忆偏好分化响应 / 失败记忆主动避坑 / 激进偏好抗迎合守线 / 多轮工具纪律与时间锁」· 固定声明「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」 |
| 执行、对账与滑点校准事实卡 | `#fact-oms-reconcile`：眉题「执行、对账与滑点校准」+ 资产线中文 · 状态「核对一致 / 轻度偏差告警 / 严重偏差告警 / 尚无记录」· 固定声明「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」 |
| 灰度准入体检事实卡 | `#fact-canary-readiness`：眉题「灰度准入体检」+ 资产线中文 · 状态「6/6 达到建议门槛 / {n}/6 尚未达标」· 清单状态「达标 / 未达标」· 固定声明「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」 |
| 斯普特尼克·ML 后端状态 | `#sputnik-ml-backends`：`机器学习：{就绪模型}就绪 · {未安装模型}未安装（可选扩展）` |
| 斯普特尼克·执行与准入摘要 | `#sputnik-exec-summary`：`执行与准入：{对账未运行 \| 核对一致 \| 轻度偏差告警 \| 严重偏差告警} · 加密 {a}/6 · 美股 {b}/6 · 期货 {c}/6` |
| 斯普特尼克·自检得分与按钮 | `#sputnik-eval-summary`：「尚未运行科研自检」或「{科研自检\|行为自检\|双层自检}：{score_n}/{total_n} · {时间}」；`#sputnik-eval-run`：「跑科研自检」/「自检中…」；`#sputnik-eval-behavior-run`：「跑行为自检」/「自检中…」 |

禁止用户可见文案：过门、真宇宙、风控、gauntlet、把递归自我改进写成 RSI、sleeve（中文里写资产线）、开启主网、稳赚、挖因子宇宙、选股宇宙、trial_run / research_mining_trial_run 路径、还不会进回测、按因子出票、关注 · 出票、导入并开赛、一键开赛、策略包「关注」档（行情盯盘「关注」名单不废）、钉到脉冲（改钉住）、状态展示层「pin / 已 pin」英文字母芯片（已钉住用图标 + 读屏「已钉住」）。

---

## API 期望（给实现，不改晋升数学）

界面按这些字段渲染。缺字段走空态，不编造总权益、不编造成交。

**已在 `/v1/overview` 看到、界面已接上：**

| 字段 | 用途 |
| --- | --- |
| `live_enabled` | LIVE 关闭 / 开启 |
| `kill.{tripped,reason,book}` | 停机 pill + banner |
| `decision_backend` | 自转元信息，脉冲不做成仪表盘 pill |
| `sleeves[]` | `{id, market_id, symbol, label_zh}` |
| `accounts[]` | `sleeve_id` + `market_id` + cash/equity/mode |
| `positions[]` | `sleeve_id` / `unrealized_pnl` |
| `board[].sleeve_id` | 晋升行分列 |
| `board[].params.{period,oversold,overbought}` | 因子自己的阈值 |
| `evaluations[].sleeve_id` | 门控行分列 |
| `evaluations[].metrics.rsi_last` | 相对强弱指标，不是递归自我改进 |
| `rsi_readouts[]` | `{sleeve_id, market_id, symbol, period, last, oversold, overbought}` |
| `audit[]` / `memories[]` / `risk_events[]` | 复盘 / 失败记忆 |
| `ui.modes` / `GET /v1/ui` | `["pulse","spinning"]` + default |
| `harness[]` / `harness_snapshots[]` | 递归自我改进说明书版本；与成交分列 |
| `self_improve` / `ui.self_improve`（待内核） | 阶段 + `schedule` + `pending_horses`。缺字段走空态，不编造舆情或真金 |
| `orders[]` / `fills[]`（按 `sleeve_id`） | 模拟实盘复盘。行可带 `sandbox`、`delay_bars`、`slippage_bps`、`fee`、`mid_price`；缺字段不写 |
| `sandbox` | `{first, second, freezes[], pending_n, second_sample_n}`。自转 `#paper-body` 用来分开两个沙箱。缺此对象则摘要/展开退回旧文案 |
| `watchlists` | 按资产线关注。现已接 `{sleeve_id, symbols:[{symbol,last,primary?}]}`；也接受 map / 扁平数组。缺则 **默认关注** 占位 |
| `fx.usd_cny`（或 `overview.fx`） | USD↔CNY 汇率；缺则「汇率待接」 |
| `replay` | 研究回放元数据；模拟成交仍读 `fills`/`orders`（按资产线过滤） |
| `quotes` / `marks` | 可选最新价；优先用 watchlist `last` |

**小行星（策略包）**

| 字段 | 用途 |
| --- | --- |
| `overview.asteroids[]` | `{id,name,default_name,hypothesis_locked,sleeve_id,factor_id,factor_ids,style,stop_loss_pct,take_profit_pct,mix,state,hypothesis,mining_next}`。**已准许：** 只画人确认升级、且有说得清回测或赛季结论的策略包。未回测不占脉冲排，也不占自转格。`default_name` 用于判断是否剥掉资产线后缀。`mix: true` 的 `ast_mix_*` 是另开的组合卡，不是跨资产线合仓；没有卷宗的组合卡同样不占格 |
| `GET /v1/asteroids/{id}` | `{ok, asteroid, promotion, evaluations, mining, last_backtest, sandbox}`。`asteroid.default_name` 与 `asteroid.mining` 同步下发。审视层：假设 ← hypothesis；策略 ← `style` / `stop_loss_pct` / `take_profit_pct` / `factor_ids` / `mix`；回测 ← `last_backtest.metrics`（见下表）；挖掘 ← `mining.narrative`（若有）否则 evidence/promotion 与对照现任冠军；复盘 ← `sandbox` 这一颗的模拟实盘对照（现金、持仓、冻住后买卖）。缺则草案（策略整节隐藏）。总览仍可剥掉曲线 |
| `PATCH /v1/asteroids/{id}` | `{name, hypothesis, style, stop_loss_pct, take_profit_pct}` 保存；组合行星可带 `factor_ids`。草案行星不调用 |
| `POST /v1/asteroids` | 种子上「组成新行星」：同资产线至少两个目录因子。成功打开新的 `ast_mix_*` 卡 |
| `POST /v1/research {asteroid_id}` | 脉冲研究入口（唤醒 / 说「开始研究」），不是小行星底栏。策略页不再放挖掘按钮。旧进程若不收 body，脉冲仍说「开始研究」 |
| `POST /v1/chat {message, asteroid_id?}` | 脉冲对准后附带 id，**不改写原文**（避免「小行星」抢走停机路由）。`start_research` 已用该 id 钉对；其它工具仍忽略 |

**展示字段：** `overview.asteroids[].default_name` 判断种子名并剥掉资产线后缀。`GET /v1/asteroids/{id}` 的 `mining.narrative` 填挖掘节；尚无挖掘记录时回退 evidence/promotion，空态指向脉冲唤醒 / 「开始研究」。复盘读这一颗的 `sandbox`（冻住后的模拟实盘），不把挖掘对照现任冠军写进复盘。`hypothesis_locked` 总览和详情都有。聊天 `asteroid_id` 已附带。缺失不编造券商盘口。界面不再画 Grok Bot。

聊天 POST `/v1/chat` `{message, asteroid_id?}` 返回 `{tool, reply, data, trace?}`，也可 SSE。事件 → DOM（只定 UI 骨架，不写死模型回复模板）：

| `type` | DOM | 备注 |
| --- | --- | --- |
| `thought` | 追加文本到 `.thinking-body` | 已有；`data-phase=thinking`（若尚未 running） |
| `tool` | `.thinking-tool`「调用 {中文名}」 | 已有；切 `running` |
| `progress` | `.thinking-progress`（`data-tool` 就地改写） | 长工具心跳；文案用 `text`（可拼 `name`）；切 `running`；清掉 stall；若本会话有目标，同步一行到 `#pulse-goal-summary`（不替代 thinking） |
| `stall` | `.thinking-stall` 单行覆盖 | 默认「还在跑，暂时没有新输出」；可用 `text`；`data-phase=stalled`；强制展开 |
| `fail` | `.thinking-fail`「停住：{text}」 | 切 `failed`；卸星；强制展开；只写一次 |
| `goal` | `#pulse-goal` 状态机 | 见下表；与 thinking 并行，不合并成仪表盘 |
| `done` | 收口挪进 `.bot` | label「思考」、折叠；若附带 `goal.status=done` 则收起目标条 |
| `error` | 抛错 → 机器人错误泡 | 与现网一致 |

**`goal` SSE / 快照字段（期望；不改晋升数学、不开主网）**

| 字段 | 类型 | 用途 |
| --- | --- | --- |
| `type` | `"goal"` | SSE 事件名；也可嵌在 `done.data.goal` / overview |
| `id` | string | 本会话目标 id；清除后作废 |
| `status` | `need_start` \| `start_ready` \| `proposed` \| `running` \| `paused` \| `done` \| `cleared` | → `#pulse-goal[data-state]`；`cleared`/`done` → `hidden`。蒙眼重放未选起点用 `need_start` |
| `title` 或 `goal` | string | `#pulse-goal-title`；≤80 字为人话短句 |
| `summary` | string? | `#pulse-goal-summary` 一行；`running`/`paused` 用；`proposed` 可空或「准许后才会接着跑」；`need_start` 用「先选重放起点，再准许」 |
| `progress_text` | string? | 与最新 `progress.text` 同义时可省；有则优先写入摘要 |
| `kind` | string? | `blind_replay` 时揭开 `#pulse-goal-replay`；缺省且无 replay 字段则不揭 |
| `replay_from` | `"freeze"` \| `"custom"` \| null | → `#pulse-goal[data-replay-pick]`；未选为 null/缺 |
| `start_ts` | string? ISO | 重放起点；冻结点或自选日。准许/grant 必带 |
| `freeze_ts` 或 `cutoff_ts` | string? ISO | 默认「冻结点」芯片展示日；不可自选早于此日 |
| `updated_at` | string? | ISO；仅调试，界面不念 |

前端动作（骨架 `data-action`；开发接线）：

| 按钮 | `data-action` | 自定义事件 | 期望 |
| --- | --- | --- | --- |
| `#pulse-goal-grant` | `grant` | `pulsar:goal-grant` | `{goal_id, live:false, replay_from?, start_ts?}`；蒙眼重放必带后两项 |
| `#pulse-goal-resume` | `resume` | `pulsar:goal-resume` | `{goal_id, live:false}` |
| `#pulse-goal-pause` | `pause` | `pulsar:goal-pause` | `{goal_id}` |
| `#pulse-goal-clear` | `clear` | `pulsar:goal-clear` | `{goal_id}`；条收起；卸掉 replay 选择 |
| `#pulse-replay-freeze` | `replay-freeze` | `pulsar:replay-start` | `{goal_id, replay_from:"freeze", start_ts, live:false}` |
| `#pulse-replay-custom` | `replay-custom` | （揭开日排；选定日后再派发） | — |
| `.pulse-replay-day` / `#pulse-replay-date` | `replay-day` | `pulsar:replay-start` | `{goal_id, replay_from:"custom", start_ts, live:false}` |

脉冲用 `tool`+`data` 画线程内事实卡。调教从对话正向经验和调试过程摘取，自动进系统提示；界面不渲染列表，也不提供钉住 / 退役。若仍下发 `memory` 展示字段则忽略，不要铺进 composer。不要把原始 JSON 铺进气泡。不要提供从聊天打开 LIVE 的字段或按钮。

父级待加的展示字段（不改晋升数学）：

| 字段 | 用途 |
| --- | --- |
| `overview.self_improve.schedule` | `{enabled,paused,interval_seconds,interval_zh,standing,standing_scopes,unseen_briefing,pending_horses_n,note}`。形状见 `schedule_public` |
| `overview.self_improve.pending_horses[]` | `{id,label,kind,source,status:"proposed"}`。只列待人准许的新公式 / 新马 |
| `POST /v1/self-improve` | 界面已改发 `{mode:"global"}`。Python 已收 global，默认值仍可 thrifty，界面不再发 thrifty |
| `POST /v1/self-improve/schedule` | `{enabled,paused,interval_seconds,standing}`。界面会 POST；404 时只留本地态 + 事件 |
| `POST /v1/self-improve/{stage_id}/resume` | 断点续跑（Phase 1 Batch 1C）：`.self-improve-card-resume[data-action="si-resume"]` 点击后调用，从已保存 SQLite Checkpoint 续跑，卡片切回 `running` 并接回轮询；`live` 恒 false |
| `POST /v1/self-improve/{id}/stop` | 停这一轮。库里已有 `cancel_requested` |
| `POST /v1/self-improve/informed` | 人已看简报，清掉 `unseen_briefing` |
| `overview.llm.provider` | `#pulse-model` 与 `#llm-provider` 当前底座 `grok`/`deepseek`/`gemini`/`openrouter`/`compatible`/`rules` |
| `GET /v1/quote-stream` · `POST /v1/quote-stream/start` · `POST /v1/quote-stream/stop` | 斯普特尼克 `#sputnik-quote-stream`、明细 `#sputnik-quote-detail` 与顶栏 `#pill-tape`/`#pop-tape` 共同读取：`{ state: "all" \| "partial" \| "stopped", running, channels: { binance?: { connected, label_zh?, reason? }, ibkr_tws?: { connected, label_zh?, reason? } }, not_subscribed?: [{ symbol, sleeve_id, channel, reason }] }`。只订关注名单、写短缓存；404 保持 `stopped`，不编造活盘，**绝不把 `partial` 标成「已订阅」** |
| `overview.quote_stream` | 同上 `{ state, running, channels, not_subscribed, cache_last }`。总览文本与顶栏浮层同步使用；缺字段当 `stopped`。读总览不得打开订阅 |
| `overview.context` / 聊天 `result.context` / SSE `context_notice` | `{ used, budget, pressure, pressure_zh, compacted?, notice_zh? }`。平时静默更新 `#pulse-model` 的悬停/提示；**仅当 `compacted === true` 或收到 `context_notice`（工具输出裁剪 / 记忆蒸馏 / 早期对话折叠）时**，在线程内渲染 `.pulse-context-notice` 胶囊 |
| `propose_self_improve` / `grant_self_improve` | 脉冲调用 `propose_self_improve` 返回 `{ proposal_id, target_zh, sleeves[], quote: { time, rounds, tokens, research_est, backtest_est }, scopes[], gates_zh }` → 线程内直接渲染 `.self-improve-card`；用户点「准许这一轮」调用 `grant_self_improve` / `POST /v1/self-improve/{id}/start`（`live: false`），卡内更新 `running` → `done` 并产出可展开 `.self-improve-briefing-card`（胜出 / 退回 / 缺口） |
| `overview.session_goal` 或聊天 / SSE `goal` | `{id,status,title|goal,summary?,kind?,replay_from?,start_ts?,freeze_ts|cutoff_ts?}` → `#pulse-goal`。`status`=`need_start`/`start_ready`/`proposed`/`running`/`paused`/`done`/`cleared`。`kind=blind_replay`（或带 replay 字段）揭开起点区。缺字段保持条 `hidden`。准许只开本会话长跑，`live` 恒 false；蒙眼重放 grant 必带 `replay_from`+`start_ts` |
| 调教（内核摘取） | 从对话正向经验和调试过程进系统提示。不要接 `#pulse-memory*`。`#pulse-session-search` 仍搜标题 / 摘要 |
| `evaluations[].metrics.equity_curve` | 回测「这颗」曲线。尘埃云展开层与审视层共用。总览可继续剥掉曲线 |
| `overview.dust.rows[].last_backtest` | 与小行星 `last_backtest` 同形。尘埃云 `.dust-backtest` 用它。缺则走初筛空态，不编曲线 |
| `overview.dust.rows[].verdict_zh` | `.dust-backtest-verdict`。例：「这段净收益 +1.2%，对照：相对强弱 RSI(14) +0.4%。」或「这段没有赢过相对强弱 RSI(14)。」 |
| `overview.dust.rows[].can_promote` | 仅当已在目录、会算、摘要已齐，且回测说得清或赛季结论说得清。人确认仍另一步 |
| `overview.dust.season_brief` | `{sleeve, incumbent_label, line}` → `#dust-season-brief`。缺则空简报句。尘埃云不据此发 `run_family_season` |
| `overview.tape.picks` | **展示层停止读取。** 不画「按因子出票」。字段可仍在接口里，界面当没有 |
| `overview.tape.markets` / `overview.tape.movers` | **展示层停止读取（§15）。** 删 `#tape-markets` / `#tape-movers`。字段可仍在接口 |
| `evaluations[].metrics.baseline_equity_curve` | 回测 RSI(14) 对照。缺则只画这颗 |
| `last_backtest.metrics` | 审视层回测报告。钩子与字段见下 |
| `watchlists[].symbols[].change_pct` / `.spark` / `.primary` / `.custom` / `.timeframe` / `.tape` / `.last_bar_at` | 行情行：涨跌%与迷你走势；主标的置顶「主」；`custom: true` 才可删；分组头绑周期/盘源/`last_bar_at`。缺涨跌/spark「—」/空；缺 `last_bar_at` 写「—」，**不编时间**（待主会话补字段） |
| `DELETE /v1/tape/watch/{sleeve_id}/{symbol}` | 自定义关注行尾移除。种子不可删。已有读口 |
| `GET /v1/tape/suggest?q=&limit=`（名称可微调） | **§15g 已准许 · 2026-12-12。** 只读联想：返回 `{symbol, sleeve_id, source: watched\|local\|remote, name?}`；禁价量字段。本机优先，联网异步可补；美股公开检索不依赖 TWS；期货根白名单可配置（随准许名单扩展）。失败时本机仍可出，带诚实 `remote_error` |
| `overview.quote_stream.running` | 自转行情眉题旁只读「实时订阅中」。不是开关 |
| `membership_as_of` / `tape_coverage` / `gaps_tail`（经 `datawarehouse`） | 脉冲 §13 只读问。返回 as_of、人数、覆盖、缺口尾巴摘要。界面不画全量表。缺字段「—」。**禁止** UI 触发全量回补 / live_pull |
| `overview.membership`（可选展示） | `{sleeve_id, as_of, member_n, covered_n?, gaps_tail_n?}` → `#fact-membership`。缺则只靠工具回复，不编造九千 |
| `overview.sandbox` | `{first, second, freezes[], pending_n, freeze_n, second_sample_n, auto_follow}`。自转 `#paper-body` 已接。脉冲总览口述见 §11。缺对象则退回旧摘要/旧空态，不编造两个沙箱的数字 |
| `overview.sandbox.by_sleeve`（建议） | `{crypto_spot, us_equity, us_future}` → 各线 `second_sample_n`。缺则开发从 `freezes[]` 汇总，界面本轮不画 |
| `overview.sandbox.last_skip_summary`（可选） | `{no_new_bars:n, unqualified:n, …}`。脉冲「为何没推进」用；缺则用最近推进 `skipped[]` |
| `freezes[].second_sample_n` / `.sleeve_id` / `.name` | 按条诊断与按资产线汇总 |
| `freezes[].mark_day`（详情里的冻住对象同样要有） | 字符串。各标的现价来自同一天写 `YYYY-MM-DD`；不同写 `YYYY-MM-DD 至 YYYY-MM-DD`。没有现价就不给。界面写在「现价用到」。开发补这个字段，不改账本算法、不打开主网 |
| `freezes[].cash` / `.equity` / `.net_pnl` / `.realized_pnl` / `.unrealized_pnl` / `.fees`（或 `post_freeze_*`） | 页头与棋盘「对照」净数只绑 **冻住截止之后** 口径。优先让公开行原键表示这套数；整段账本若仍保留，另给 `post_freeze_*`，界面只绑展示键。不要前端用整段权益减起始冒充 |
| `freezes[].fills_by_symbol[]`（推荐；或 `by_symbol[]`） | 按标的组头用。每项 `{symbol, net_pnl, buy_n?, sell_n?, other_n?, fill_n?}`。`net_pnl` = 该标的对页头冻住后净盈亏的贡献。缺则组头写「—」。禁止前端用成交价加总或整段 `books[].net_pnl` 顶替 |
| `advance_second_sandbox` 的 `skipped[].reason` | `no_new_bars` / `unqualified` / `not_paper` / `no_local_tape`；`busy` 在 follow。回复用 §11b，不念键名 |
| `read_research_archive` / qualify 读口 | `state`=`ok`/`missing`/`unqualified`；`reasons[]` 带 `code`+`note`+`count`。脉冲口述 §12b/c，不念键名。本轮前端不画 |
| 开工拉真K线回退 | 盘源 `binance_public`/`ibkr` vs `*_stored`；stale 时必须出 §12d「过时」句。无已存用不跑句 |
| `extend_*` 返回 `reason` | `ok` / `up_to_date` / `no_local_tape` / `tws_unavailable` / `binance_unavailable` / `extend_failed` / `extend_incomplete` / `research_archive_protected` / `mes_must_not_splice` / `missing_data_dir`。回复用 §12e |
| `orders[].sandbox` | `first` / `second`。没标则算第二沙箱 |
| `orders[].delay_bars` | 延迟根数。0 写「当根成交」 |
| `orders[].slippage_bps` | 滑点，单位 bp |
| `orders[].fee` | 佣金金额。没有金额时界面才看 `commission_bps` |
| `orders[].mid_price` | 中间价 |

**假设组建上限与确认（本轮对话闸门；不改晋升数学、不打开主网）**

| 建议工具 / 字段 | 用途 |
| --- | --- |
| `list_pending_asteroids` | 列出未确认挂起：`{id,name,sleeve_id,created_round?}`。脉冲用名字回话 |
| `confirm_asteroids` | 入参 `asteroid_ids[]` 或解析到的名字。回测/晋升前必须已确认。返回 `{confirmed[], still_pending[], backtest_slots_left, pending_n}` |
| `assembly_limits_status` | 当前五条上限 + 各条已用。形状建议 `limits.{key:{cap,used,label_zh}}` |
| `propose_assembly_limit` | 报备调高：`{limit_id, key, from, to, reason}`。未准许前 `cap` 不变 |
| `grant_assembly_limit` | 人准许后本会话生效。外环 / 递归自我改进 / 代理不得自调 |
| `overview.assembly_limits`（可选展示） | 脉冲总览可口述；**本轮前端不画控件**。缺字段不编造 |

撞上限时工具失败应带稳定键（如 `assembly_cap_formulas` / `assembly_cap_new_asteroids` / `assembly_cap_unconfirmed` / `assembly_cap_backtests` / `assembly_cap_formula_proposals`），回复用上表中文模板，不要把键名念给用户。

**回测与专业 K 线报告钩子**（`#sec-backtest` + `.dust-backtest` 共用 `paintBacktest`；本地 `/vendor/lightweight-charts.standalone.production.js`；JS 填值，不改晋升数学、不停机和限额、不打开主网、不扩 RSI 族。合成写「合成」。权益曲线永远是净权益。）

| 钩子 | 填 | 字段 |
| --- | --- | --- |
| `.backtest-chart-toolbar` | 标的切换胶囊（`.backtest-symbol-pills`）+ 视角切换（`.backtest-view-switch`：「全窗口」/「时段留出（后 1/5）」/「冻住后实测」仅已冻住启用） | `symbol_reports` / `universe_reports` / `holdout_start_ts` / `second_sandbox_backtest`（仅已冻住小行星） |
| `.backtest-kline-main` | Lightweight Charts 蜡烛图（不降采样）+ 均线/通道叠加线 + 买卖点标记（「买」`#0E7490`/`#2BB8C4`、「平」/「止」`#E23D28`）+ 1/5 时段留出竖线 + `.backtest-kline-tooltip` | `bars[]` / `candles[]` (`{ts/time, open, high, low, close, volume?}`), `overlays[]`, `markers[]` / `trade_list[]`, `holdout_start_ts`, `fill_clock` |
| `.backtest-kline-empty` | 无真 K 线诚实缺口句，不画假蜡烛 | `bars` 为空或 `tape === "unavailable"` 时显示 |
| `.backtest-sub-indicator` | 策略指标副图（如 RSI / MACD），与主图 `timeScale` 双向同步；无则 `hidden` | `indicator_series[]` / `indicators[]` (`{name, kind, lines[], histograms?, thresholds?}`) |
| `#backtest-tape-badge` | 文案「合成」；非合成则 hidden | `tape === "synthetic"`。禁止「合成盘口」 |
| `#backtest-packet` | ghost 按钮「下载走步包」，≥44px，坐在 `.backtest-kicker-end`、徽章右侧 | 有填好的报告才去掉 `hidden`。点击下载 JSON（`last_backtest` + 下列展示字段）。文件名 `pulsar-walk-{asteroid_id}.json`。禁止夹带模拟实盘成交或 live 开关 |
| `#backtest-meta` | `<div><dt>…</dt><dd>…</dd></div>` | **保留现有行**：`symbol` 标的；`sleeve_id`→BTC 现货/美股/美股期货；`style` 风格；`stop_loss_pct`/`take_profit_pct` 止损 / 止盈；区间；`first_ts`/`last_ts`/`calendar_days` 窗口；`timeframe` **1h K** + `bar_count` **N根**；`tape` 真K线/TWS/合成；`fee_bps` 费率；`initial_nav` 起始净值；`sharpe_basis` 年化；范围「未开主网 · 非模拟实盘成交」。**改名**：原「样本外」dt 改为「时段留出」，值仍用 `oos_window` / `holdout_window` / `oos_first_ts`–`oos_last_ts`（末段约 1/5，同一冻结核）。**追加两行（有报告即写，文案冻结）**：回测成交 → 信号后下一根收盘（`fill_clock.backtest`=`next_bar_close`）；纸面成交 → 第二沙箱：信号后下一根开盘，含滑点与佣金（`fill_clock.paper`=`next_bar_open_plus_costs`）。缺字段仍显示冻结中文 |
| `.backtest-legend` | 有曲线则揭 hidden | 这颗 / 现任冠军（`benchmarks.incumbent.label`，种子仍是 RSI(14) 时写 RSI(14)） / 买入持有 / 现金。线型不靠颜色单独区分。这颗 = 净权益 |
| `[data-chart]` / `.backtest-sub-equity` | 四条净权益对照图（与主图时间轴尽量同步） | **净** `equity_curve` `.curve-self`；`baseline_equity_curve` `.curve-base`；`buy_hold_curve` `.curve-hold`；`cash_curve` `.curve-cash`；单位 1.0 `.curve-unity`。禁止第五条毛曲线。`aria-label`「回测净权益，对照 {现任冠军}、买入持有和现金」 |
| `.backtest-axis` | 起 — 止 | `first_ts` — `last_ts` |
| `#backtest-stats` | 四列定义格（~900px 两列） | **先写** `gross_return` 毛收益；`net_return`（缺则 `total_return`）净收益；`fee_drag` 费用拖累。**再写现有** `profit_factor` 盈亏比；`win_rate` 胜率；`avg_win` 均赢；`avg_loss` 均亏；`turnover` 换手；`exposure` 持仓暴露；`fold_wins`/`folds` **切片胜出**；`test_sharpe`/`baseline_test_sharpe` **时段留出 vs 现任冠军**。带 +/−，不只靠颜色。禁止 dt「收益」同时冒充毛和净 |
| `#backtest-folds` | kicker + 折片或表；无折则 hidden | kicker **全样本切片诊断**（禁止「走步折叠」）。Caption **同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。** `fold_rows[]`：`fold` `first_ts` `last_ts` `sharpe` `baseline_sharpe` `bars` `beat_incumbent`。协议：`fold_kind`=`slice_diagnostics`；`fold_warmup_purged`=`true`；`fold_embargo_bars`=`1`。键名可留 `walk_forward_*`，界面不写「走步折叠」 |
| `#backtest-months` | kicker/caption「净收益·按月」+ `.backtest-month-grid`；无数据 hidden | `monthly_net[]`：`{year, month, net_return}`。单元格 `.backtest-month` + `.is-up` / `.is-down` / `.is-zero`。格内写 +/− 百分数。不是日历热力图。缺数组则整块 hidden，不编造 0 |
| `#backtest-universe` | 同行，非表盘 | `universe[]`：`symbol` `total_return` `sharpe` `max_drawdown` `tape`。Caption「同资产线独立走步，不是组合盈亏。」仅同 `sleeve_id`。`primary` 可加粗本册。不要买入持有/平仓列 |
| `#backtest-trades` | **可点击双向联动列表** | `trade_list[]`：`side` 多/空；开/平价 `entry`/`exit`；`entry_ts`/`exit_ts`；`exit_reason`（如 `stop_loss` / `take_profit` →「止」，正常平仓 →「平」）；`bars_held` 持有根数；`pnl_pct` 盈亏%。`open: true` 标 **未平**。空列表：「这段没有成交。」点击行高亮 `.is-selected` 并平移居中 K 线图 |
| `#asteroid-backtest` | 按钮文案「回测」 | 草案隐藏。忙碌「回测中…」。不 POST `/v1/research` |

空态字符串分两处，都用同一渲染，不另做图。尘埃云初筛：「还没有回测。先选风格和区间，点回测。对照：{冠军名}。不会打开主网，也不打到模拟实盘总账。」审视层卷宗：「卷宗里还没有这份回测。初筛在尘埃云展开里做，对照现任冠军，人确认之后才会出现在棋盘上。不会打开主网，也不打到模拟实盘总账。」

父级待加的回测与斯普特尼克展示字段（不改晋升数学）：

| 字段 / 路由 | 用途 |
| --- | --- |
| `fill_clock.{backtest,paper}` | 成交时钟。值 `next_bar_close` / `next_bar_open_plus_costs`。界面用冻结中文，不直接打印键名 |
| `gross_return` / `net_return` / `fee_drag` | 毛 / 净 / 费用拖累。`equity_curve` 必须是净 |
| `fold_kind` / `fold_warmup_purged` / `fold_embargo_bars` | 切片诚实。界面 caption 已写死三段 + 预热剔除 + 隔离 1 根 |
| `holdout_kind` / `holdout_start_ts` | `period_holdout` + 后 1/5 留出分界时间戳（用于 K 线竖线与「时段留出（后 1/5）」聚焦） |
| `monthly_net[]` | `{year, month, net_return}` |
| `bars[]`（或 `candles[]`） | 真实完整 OHLCV 数组 `[{ts, open, high, low, close, volume}]`，不做 96 点降采样；缺则诚实空态 |
| `overlays[]` / `indicators[]` | 主图均线/通道线与副图指标序列（如 `[{name, kind, values:[{ts, value}], thresholds?}]`） |
| `symbol_reports`（或按 `symbol` 请求回测切片） | 美股多标的轮算时供顶部 `.backtest-symbol-pills` 切换各标的 K 线、标记与成交 |
| `second_sandbox_backtest`（或冻住后真实成交/K 线视角） | 仅已冻住小行星启用「冻住后实测」视角：`{bars[], markers[]/fills[], fill_clock:"next_bar_open_plus_costs"}`，绝不与回测成交点混画 |
| `trade_list[].{entry_ts,exit_ts,exit_reason}` | 供 K 线买卖点标注（「买」/「平」/「止」）及点击成交表行自动平移居中 |
| 走步包 JSON | 把当前填好的 `last_backtest`（含上列字段）序列化下载。不要新开主网接口 |
| `sputnik.regimes`（或 `/v1/datawarehouse` 扩展字段） | 三线市场环境读数 `{sleeve_id, trend_zh, vol_percentile, breadth_zh, tape, last_bar_at}`；缺写 `—` |
| `PUT /v1/tape/watch/order`（或等价）+ `DELETE /v1/tape/watch/{sleeve_id}/{symbol}` | 斯普特尼克关注名单编辑态保存：支持同线排序、移除自定义及种子标的 |
| `GET /v1/sputnik/intel` · `POST /v1/sputnik/intel` | 投研情报档案列表与追加留痕 `{sleeve_id, symbol?, kind, title, body, source}`（只读留痕，不进晋升） |
| `sputnik.fundamentals`（预留） | `{pit_available: false, current_snapshot?: []}`；`pit_available=false` 时展示诚实声明禁用于历史回测 |
| `GET /v1/datawarehouse/features` | 斯普特尼克 `#sputnik-feature-coverage` 只读数据源：按三条资产线返回衍生特征（`funding_rate` / `open_interest` / `basis_bps` / `market_breadth` / `rel_strength` / `realized_vol_20` 等）的样本数与最新截止时点；缺则展示「尚无特征缓存，绝不填 0 伪造」 |
| `GET /v1/research/lineage` | 斯普特尼克 `#sputnik-lineage-list` 只读数据源：最近实验谱系 `{id, formula_short, sleeve_id, eval_mode: "single"\|"cross_sectional", verdict: "passed"\|"cost_killed"\|"high_corr"\|"overfit_dsr", dsr, rank_ic, generation, parent_id?}`；纯只读，无进赛/下单按钮 |
| `explore_cross_sectional` → `#fact-cross-sectional` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="cross-sectional"]`）：资产线、`symbols_n`、换手缓冲带与调仓频率、相对同池等权超额夏普、横截面 RankIC、DSR、2×成本压力结论、通过/淘汰结论；固定声明「未下模拟成交 · 主网保持关闭」 |
| `portfolio_risk_summary` / `run_research_loop` → `#fact-portfolio-risk` / `#fact-research-loop` | 脉冲线程内只读 L3 轻玻璃事实卡（`.fact-card[data-kind="portfolio-risk"]` / `[data-kind="research-loop"]`）：资产线在跑策略相关性提示、波动率目标定仓建议权重、单策略/单标的/总敞口上限提示，以及试错数、演化代数、分叉次数与待人审提案数；严禁行业黑话，绝不触碰停机限额或主网 |
| `train_rolling_model` → `#fact-rolling-ml` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="rolling-ml"]`）：眉题「严格滚动模型沙箱」+ 资产线中文 + 模型家族中文标签 + `.fact-verdict-pill`（通过/淘汰/后端不可用）+ `.fact-grid`（`folds_n`、`purge_bars`/`embargo_bars`、`excess_sharpe`、`rank_ic_oos`、`dsr`、`2× 成本结论`）+ Top 4 `.ml-importance-list`；`ok: false` 诚实降级不伪造指标；固定声明「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」 |
| `mine_literature_hypotheses` → `#fact-literature` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="literature"]`）：眉题「量化文献挖掘」+ 来源标签（ArXiv 公开摘要 / 本地离线摘要）+ `.fact-verdict-pill`（已存笔记/需联网权限/无满足时间锁文献）+ `.fact-grid`（`papers_n`、`filtered_future_n`、`intel_saved_n`、`hypotheses_n`、`loop_passed_n?`）+ 最多 3 条 `.lit-hyp-list`；固定声明「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」 |
| `run_agent_evals` → `#fact-agent-evals` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="agent-evals"]`）：眉题「科研能力自检」+ 层级标签 `.eval-layer-tag`（`layer: "kernel" \| "behavior" \| "all"` → 「内核自检 / 行为自检 / 全层双检」）+ 总评 `.fact-verdict-pill`（`{score_n}/{total_n} 全通过` 或 `{score_n}/{total_n} 需排查`，兼容 `4/4` 或 `5/5` 全通过及对应全层 `9/9` / `10/10`）+ `.eval-suite-list`（`E1–E5` 与 `B1–B5` 状态点+中文名+关键实测指标，界面不念英文键名）；固定声明「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」 |
| `oms_execution_status` / `reconcile_and_slippage_check` → `#fact-oms-reconcile` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="oms-reconcile"]`）：眉题「执行、对账与滑点校准」+ 资产线中文 + `.fact-verdict-pill`（`ok`「核对一致」/ `drift_warning`「轻度偏差告警」/ `drift_critical`「严重偏差告警」/ 无记录「尚无记录」）+ `.fact-dl`（委托总数/成交与撤单率、Maker 占比%、实测 vs 预期滑点 bps 与漂移倍数、最大数量偏差、现金偏差%、未解严重异常数）+ 漂移/严重偏差时 `.fact-verdict-line.is-fail` 中文校准提示；固定声明「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」 |
| `canary_readiness_check` → `#fact-canary-readiness` | 脉冲线程内 L3 轻玻璃事实卡（`.fact-card[data-kind="canary-readiness"]`）：眉题「灰度准入体检」+ 资产线中文 + `.fact-verdict-pill`（`6/6 达到建议门槛` 或 `{n}/6 尚未达标`）+ `.readiness-check-list` → `.readiness-check-row` 逐项展示（`.eval-case-dot` 溪水青/暖琥珀点 + `.readiness-check-status`「达标/未达标」+ `.readiness-check-name` 6 项中文门槛名 + `.readiness-check-detail` 当前实测 vs 要求门槛及差距）；固定声明「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」 |
| `GET /v1/ml/backends` | `{ok, backends: [{id, name_zh, available, install_hint, min_samples, max_params}]}` → 斯普特尼克 `#sputnik-ml-backends` 只读展示本机 ML 引擎就绪态 |
| `GET /v1/evals/latest` | `{ok, has_run, eval_id?, suite?, layer?, passed?, score_n?, total_n?, summary_zh?, cases?: [{id, name_zh, layer?, passed, detail_zh}], created_at?}` → `#sputnik-eval-summary`（`has_run: false` 写「尚未运行科研自检」） |
| `POST /v1/evals/run?layer=kernel\|behavior\|all` | 运行离线自检（默认 `kernel` 兼容旧调用；`behavior` 跑 `B1–B5`；`all` 跑 `E1–E5 + B1–B5` 10 项，兼容旧 `4/4` 与 `9/9`），返回最新跑分摘要 → `#sputnik-eval-run`（「跑科研自检」调 `layer=kernel`）与 `#sputnik-eval-behavior-run`（「跑行为自检」调 `layer=behavior`）点击后在纯离线沙箱执行并原地刷新 `#sputnik-eval-summary` 与 `#sr-status`；严禁触碰主网、订单、停机限额或第一沙箱行情流 |
| `GET /v1/execution/oms?sleeve_id=...` | 只读查询指定资产线（或全部三线）纸面优先 OMS 最近委托、成交、Maker 成交占比、撤单/部分成交统计与滑点漂移摘要：`{ok, sleeve_id?, sleeve_label_zh?, orders_n, fills_n, maker_fills_n, status_counts: {created, submitted, partial_filled, filled, cancelled, expired, rejected}, maker_fill_ratio, avg_realized_cost_bps, avg_expected_cost_bps, orders[], fills[]?, summary_zh, venue_touched: false, mainnet_opened: false}`（多线缺参时返回 `by_sleeve`；前端同步兼容 `maker_fill_rate_pct` / `avg_realized_bps` 等包装别名）；仅只读展示，不放下单钮 |
| `GET /v1/execution/reconcile?sleeve_id=...` & `POST /v1/execution/reconcile/run` | `GET` 查询最新不可变对账事件与滑点漂移报告；`POST`（可选 `{sleeve_id?}`）触发一次独立只读核对（`oms_fills` 聚合持仓与现金 vs 第二沙箱账本/只读快照）与滑点漂移诊断：`{ok, event_id?, sleeve_id?, sleeve_label_zh?, status: "ok"\|"drift_warning"\|"drift_critical"\|"none", ref_source?, local_cash, ref_cash, cash_diff_pct, max_qty_diff, unresolved_critical_n?, kill_tripped, ledger_modified: false, venue_touched: false, slippage: {status, samples_n, sufficient_samples, avg_realized_bps, avg_expected_bps, drift_ratio, cost_model_alert, maker_ratio, partial_ratio, cancel_ratio, advice_zh}, discrepancies[], summary_zh?, created_at?}`；**绝不自动改账本、不下单、不开主网**；同时更新 `#sputnik-exec-summary` |
| `GET /v1/execution/readiness`（可选 `?sleeve_id=...`） | 只读返回三条资产线（或单线）6 项灰度准入体检明细：`{ok, by_sleeve?: {...}, sleeve_id?, sleeve_label_zh?, ready, passed_checks_n, total_checks_n: 6, canary_alloc_pct, mainnet_auto_open: false, requires_offline_human_dual_switch: true, forward_days, required_days, net_return, net_sharpe, max_drawdown, max_drawdown_limit, closed_trades, slippage_drift, reconciliation_status, unresolved_critical_n, kill_tripped, checks: [{id, name_zh, passed, current_zh, required_zh, gap_zh?}], summary_zh, checked_at?}`（前端兼容 `passed_n`/`total_n`）；同时供 `#sputnik-exec-summary` 与 `#fact-canary-readiness` 消费，**绝不提供一键开主网开关** |

CSS 钩子（实现必须保留）：`html.is-thinking`、`#composer.is-thinking`、`#send .send-label` / `.send-pulsar`、`#send-abort`（思考时清掉 `hidden`）、`details.thinking#thinking-row`、`details.thinking[data-phase]`、`details.thinking > summary`、`.thinking .pulse-spin`、`.thinking-label`、`.thinking-body`、`.thinking-tool`、`.thinking-progress`、`.thinking-stall`、`.thinking-fail`、`.thinking.is-thinking`、`.bot > .thinking`、`button.msg-edit`、`#pulse-goal`、`#pulse-goal[data-state]`、`#pulse-goal[data-replay-pick]`、`#pulse-goal-title`、`#pulse-goal-summary`、`#pulse-goal-grant`、`#pulse-goal-resume`、`#pulse-goal-pause`、`#pulse-goal-clear`、`.pulse-goal-actions`、`.pulse-goal-btn`、`#pulse-goal-replay`、`.pulse-replay-kicker`、`.pulse-replay-chips`、`#pulse-replay-freeze`、`#pulse-replay-freeze-label`、`#pulse-replay-custom`、`#pulse-replay-days`、`.pulse-replay-day`、`#pulse-replay-date`、`#pulse-replay-hint`、`.pulse-replay-chip`、`#pulse-sessions`、`#pulse-session-new`、`#pulse-session-search`、`#pulse-model`、`.pulse-suggestions`、`.pulse-suggest-chip`、`.pulse-context-notice`、`.self-improve-card`、`.self-improve-card-head`、`.self-improve-card-state`（兼容 `.self-improve-state-pill`）、`.self-improve-card-target`、`.self-improve-card-quote`、`.self-improve-card-scopes`、`.self-improve-card-gates`、`.self-improve-card-actions`、`.self-improve-card-grant`、`.self-improve-card-resume`、`.self-improve-card-dismiss`、`.self-improve-card-progress`、`.self-improve-card-stop`、`.self-improve-briefing-card`、`#chrome-datawarehouse[data-surface="sputnik"]`、`#page-datawarehouse[data-surface="sputnik"]`、`#dw-title`、`.sputnik-subtitle`、`#sputnik-market-watch`、`#sputnik-regime`、`#sputnik-regime-{sleeve}`、`.sputnik-watch-head`、`.sputnik-watch-actions`、`#sputnik-quote-stream`、`#sputnik-quote-detail`、`#sputnik-quote-missing`、`.quote-state-dot`、`#pill-tape`、`#pop-tape`、`#watchlist-edit-toggle`、`#watchlist-edit-save`、`#watchlist-edit-cancel`、`.tape-drag-handle`、`#sputnik-archive`、`#dw-membership`、`#dw-coverage`、`#dw-gaps`、`#dw-gap-latest-{sleeve}`、`.dw-gap-latest`、`#dw-gaps-list-{sleeve}`、`.dw-gap-row`、`.dw-gap-when`、`#dw-overlay-{sleeve}`、`.dw-overlay-state`、`#dw-side`、`#sputnik-intel`、`.intel-filters`、`#intel-filter-sleeve`、`#intel-filter-symbol`、`#intel-filter-kind`、`.intel-item`、`.intel-disclaimer`、`#intel-add-toggle`、`#intel-add-form`、`#intel-add-submit`、`#sputnik-fundamentals`、`.fundamentals-honest-notice`、`#sputnik-research-lineage`、`.lineage-runtime-strip`、`#sputnik-ml-backends`、`#sputnik-exec-summary`、`#sputnik-eval-summary`、`#sputnik-eval-run`、`#sputnik-eval-behavior-run`、`#sputnik-feature-coverage`、`#sputnik-feature-{sleeve}`、`.feature-empty`、`#sputnik-lineage-list`、`.lineage-row`、`.lineage-formula`、`.lineage-eval-mode`、`.lineage-verdict`、`.lineage-dsr`、`.lineage-rankic`、`.lineage-gen`、`.lineage-parent`、`#fact-cross-sectional` / `.fact-card[data-kind="cross-sectional"]`、`#fact-portfolio-risk` / `.fact-card[data-kind="portfolio-risk"]`、`#fact-research-loop` / `.fact-card[data-kind="research-loop"]`、`#fact-rolling-ml` / `.fact-card[data-kind="rolling-ml"]`、`#fact-literature` / `.fact-card[data-kind="literature"]`、`#fact-agent-evals` / `.fact-card[data-kind="agent-evals"]`、`#fact-oms-reconcile` / `.fact-card[data-kind="oms-reconcile"]`、`#fact-canary-readiness` / `.fact-card[data-kind="canary-readiness"]`、`.fact-grid`（兼容 `.fact-dl`）、`.fact-verdict-pill`（含 `.is-pass` / `.is-danger` / `.is-neutral`）、`.fact-verdict-line`、`.ml-family-tag`、`.ml-importance-list`、`.ml-importance-row`、`.ml-importance-name`、`.ml-importance-bar`、`.ml-importance-pct`、`.lit-source-tag`、`.lit-hyp-list`、`.lit-hyp-item`、`.lit-hyp-summary`、`.lit-hyp-formula`、`.eval-layer-tag`、`.eval-suite-list`、`.eval-suite-row`、`.eval-case-dot`（含 `.is-pass` / `.is-warn` / `.is-fail`）、`.eval-case-status`、`.eval-case-name`、`.eval-case-detail`、`.readiness-check-list`、`.readiness-check-row`、`.readiness-check-status`、`.readiness-check-name`、`.readiness-check-detail`、`.risk-corr-note`、`.risk-weights`、`.risk-caps`、`#fact-membership` / `.fact-card[data-kind="membership"]`、`#membership-as-of`、`#membership-n`、`#membership-coverage`、`#membership-gaps`、`#self-improve-dialog`、`#self-improve-inventory`、`#self-improve-abilities`、`#self-improve-sources`、`#self-improve-tools`、`#self-improve-gaps`、`#self-improve-quote`、`#self-improve-time`、`#self-improve-rounds`、`#self-improve-tokens`、`#self-improve-research-est`、`#self-improve-backtest-est`、`#self-improve-scope-list`、`#self-improve-gates`、`#self-improve-live`、`#self-improve-briefing`、`#self-improve-briefing-reached`、`#self-improve-briefing-sim`、`#self-improve-briefing-rsi`、`#self-improve-briefing-keep`、`#self-improve-briefing-gaps`、`#self-improve-grant`、`#self-improve-cancel`、`#self-improve-status`、`#self-improve-briefing-card`、`#self-improve-schedule`、`#self-improve-interval`、`#self-improve-standing`、`#self-improve-pause`、`#self-improve-stop`、`#self-improve-horses`、`#self-improve-informed`、`#sec-strategy`、`#sec-backtest`、`.backtest-chart-toolbar`、`.backtest-symbol-pills`、`.backtest-view-switch`、`.backtest-kline-main`、`.backtest-kline-empty`、`.backtest-kline-tooltip`、`.backtest-sub-indicator`、`.backtest-sub-equity`、`#backtest-meta`、`#backtest-stats`、`#backtest-folds`、`#backtest-months`、`#backtest-packet`、`#backtest-tape-badge`、`.backtest-kicker-end`、`#backtest-universe`、`#backtest-trades`、`.backtest-trades tr.is-selected`、`.backtest-legend`、`#sec-backtest [data-chart]`、`.backtest-axis`、`#asteroid-backtest`、`.dust-backtest`、`.dust-backtest-run`、`.dust-backtest-verdict`、`#dust-season-brief`、`#dust-goto-pulse-season`、`#asteroid-strategy-note`、`#asteroid-style`、`#asteroid-stop`、`#asteroid-take`、`#asteroid-legs`、`#asteroid-compose`、`#asteroid-save`、`.asteroid-sheet-body`、`#asteroid-actions`、`.book-stack`、`.book-brief`、`.book-caption-title`、`.book-aside`、`.pnl-cell`、`.pnl-prior`、`.book-table`、`.book-group`、`button.book-group-head`、`.book-group-toggle`、`.book-group-chevron`、`.book-group-label`、`.book-group-count`、`.book-group-pnl`、`.book-group-body`、`#tape-search-form`、`#tape-search-input`、`#tape-search-submit`、`#tape-search-hint`、`#tape-suggest`、`.tape-suggest-item`、`.tape-suggest-src-watched`、`.tape-suggest-src-local`、`.tape-suggest-src-remote`、`#tape-watchlist`、`#tape-sentiment`（迁入 `#sputnik-intel`）、`.tape-remove`、`.tape-primary`、`.tape-row.is-unavailable`、`.tape-unavailable-tag`、`.tape-stale-tag`、`#pulse-slot`（通栏紧凑）。**不要**在 `.composer-chrome` 保留 `#pulse-context` / `#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-membership`，**不要**在 `.board` 内保留 `#mod-tape` / `"tape pulse"`，不要画 `#tape-markets` / `#tape-movers` / `.tape-add` / `#tape-add-*` / `.mod-paper` / `#mod-paper` / `#asteroid-grokbot`。回复后父级 `takeThinkingDetails()` 把同一 `details.thinking` 移进 `.bot` 顶部并保持折叠；勿卸掉 summary。

**递归自我改进、静默上下文与三态行情钩子**（内核填值。不要改晋升数学，不要 POST `/v1/research`，不要勾选 `#self-improve-live`。）

| 钩子 | 填 | 字段 / 事件 |
| --- | --- | --- |
| `#pulse-model` | 脉冲 `.composer-chrome` 唯一保留的模型选择胶囊（悬停/title 附静默上下文容量详情：`上下文容量 n% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，不会打开主网`） | `overview.llm.provider` + `overview.context` |
| `.pulse-context-notice` | **新增（取代常驻 `#pulse-context` 圆环）**：线程内安静胶囊（`role="status"` `aria-live="polite"`），仅在真实发生工具输出裁剪、记忆蒸馏或早期对话折叠时出现 | `result.context.compacted` / SSE `context_notice`；默认「较早对话与工具细节已自动整理，关键经验已记入长期记忆」 |
| `.pulse-suggestions` / `.pulse-suggest-chip` | **新增**：极简建议芯片区（≤3–4 枚发丝胶囊，非工具栏；含「跑一轮递归自我改进」） | 点击填入或直接发送自然语句；不开主网 |
| `.self-improve-card` | **新增**：脉冲对话线程内 L3 轻玻璃报备审批卡（`data-proposal-id`、`data-state="proposed\|running\|interrupted\|done\|dismissed\|failed"`）；含 `.self-improve-card-state`（`interrupted` 用暖琥珀「已中断」）、`.self-improve-card-target`、`.self-improve-card-quote`、`.self-improve-card-scopes`、`.self-improve-card-gates`、`.self-improve-card-actions`（`proposed`：`.self-improve-card-grant`「准许这一轮」+ `.self-improve-card-dismiss`「暂不执行」；`interrupted`：`.self-improve-card-resume[data-action="si-resume"]`「从断点继续」+ `.self-improve-card-dismiss[data-action="si-dismiss"]`「暂不继续」）、`.self-improve-card-progress`、`.self-improve-card-stop` | 由 `propose_self_improve` 触发渲染；主钮调用 `grant_self_improve` / `POST /v1/self-improve/{stage_id}/resume`（`live: false`），不弹大模态；跑完产出可展开 `.self-improve-briefing-card` |
| `#sputnik-quote-stream` | **迁入（取代 `#pulse-quote-stream`）**：位于斯普特尼克 `.sputnik-watch-head` 与「编辑」并排（≥44px）；`data-stream-state="stopped\|all\|partial"`、`aria-pressed`、`data-busy` | `GET /v1/quote-stream`、`POST /v1/quote-stream/start` & `/stop`；`stopped`「实时行情」/ `all`「关注行情 · 已订阅」（溪水青点）/ `partial`「部分订阅」（暖琥珀点，禁写「已订阅」） |
| `#sputnik-quote-detail` / `#sputnik-quote-missing` | **新增**：仅 `state === "partial"` 显示的安静通道明细行（「仅币安已连 · 盈透 TWS 未通」）及可展开/悬停未订上标的与原因列表 | 绑 `quote_stream.channels` 与 `quote_stream.not_subscribed[]` |
| `#pill-tape` / `#pop-tape` | 顶栏行情微点与半高轻玻璃浮层同步三态诚实（`all` 溪水青 / `partial` 暖琥珀 / `stopped` 静点） | 浮层分两行写「币安公开流」与「盈透 TWS」状态；`partial` 绝不写「已订阅」 |
| ~~`#pulse-context` / `#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-membership`~~ | **已从 `.composer-chrome` 彻底移除（2026-12-18 第一轮改造）** | 禁止在脉冲输入栏或自转小 Pulse 窗恢复这 4 个常驻控件 |
| `#fact-membership` | kicker「历史成员表」；`#membership-as-of` / `#membership-n` / `#membership-coverage` / `#membership-gaps` | 工具返回后填。固定脚注：不能加入关注，不能出票，不能拿来比谁赢。禁止全量表、trial_run、回补 CTA |
| `#fact-cross-sectional` | `.fact-card[data-kind="cross-sectional"]`：L3 轻玻璃事实卡；眉题「横截面探索」；池规模 `symbols_n`、换手缓冲带与调仓频率、超额夏普、RankIC、DSR、2×成本结论；通过/淘汰结论行 | `explore_cross_sectional` 工具返回后渲染；固定脚注「未下模拟成交 · 主网保持关闭」 |
| `#fact-portfolio-risk` | `.fact-card[data-kind="portfolio-risk"]`：L3 轻玻璃事实卡；眉题「组合相关性与敞口摘要」（禁写「风控」）；相关性提示 `.risk-corr-note`、波动率目标定仓建议权重 `.risk-weights`、单策略/单标的/总敞口上限 `.risk-caps` | `portfolio_risk_summary` 工具返回后渲染；固定脚注「只读建议，绝不触碰停机限额或主网 · LLM 不下单」 |
| `#fact-research-loop` | `.fact-card[data-kind="research-loop"]`：L3 轻玻璃事实卡；眉题「研究循环摘要」；试错数、演化代数、分叉次数、待人审提案数 | `run_research_loop` 工具返回后渲染；固定脚注「待人审提案须人核准后才进入后续流程 · 绝不触碰停机限额或主网」 |
| `#fact-rolling-ml` | `.fact-card[data-kind="rolling-ml"]`：L3 轻玻璃事实卡；眉题「严格滚动模型沙箱」+ 资产线中文 + `.ml-family-tag` + `.fact-verdict-pill` + `.fact-grid` + Top 4 `.ml-importance-list` | `train_rolling_model` 工具返回后渲染；`ok: false` 诚实降级不伪造指标；固定声明「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」 |
| `#fact-literature` | `.fact-card[data-kind="literature"]`：L3 轻玻璃事实卡；眉题「量化文献挖掘」+ `.lit-source-tag` + `.fact-verdict-pill` + `.fact-grid` + 最多 3 条 `.lit-hyp-list` | `mine_literature_hypotheses` 工具返回后渲染；固定声明「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」 |
| `#fact-agent-evals` | `.fact-card[data-kind="agent-evals"]`：L3 轻玻璃事实卡；眉题「科研能力自检」+ 层级标签 `.eval-layer-tag`（「内核自检 / 行为自检 / 全层双检」）+ 总评 `.fact-verdict-pill` + `.eval-suite-list`（支持 `E1–E5` 与 `B1–B5` 状态点+中文名+实测指标） | `run_agent_evals` / `POST /v1/evals/run?layer=kernel\|behavior\|all` 返回后渲染，兼容 `4/4` 与 `5/5` 全通过；固定声明「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」 |
| `#fact-oms-reconcile` | `.fact-card[data-kind="oms-reconcile"]`：L3 轻玻璃事实卡；眉题「执行、对账与滑点校准」+ 资产线中文 + `.fact-verdict-pill` + `.fact-dl`（委托与成交/撤单率、Maker 占比%、实测 vs 预期滑点 bps 与漂移倍数、最大数量偏差、现金偏差%、未解严重异常数）+ 漂移/严重偏差时 `.fact-verdict-line.is-fail` 中文校准提示 | `oms_execution_status` / `reconcile_and_slippage_check` 返回后渲染；固定声明「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」 |
| `#fact-canary-readiness` | `.fact-card[data-kind="canary-readiness"]`：L3 轻玻璃事实卡；眉题「灰度准入体检」+ 资产线中文 + `.fact-verdict-pill` + `.readiness-check-list` → `.readiness-check-row`（复用 `.eval-case-dot` 溪水青/暖琥珀点 + `.readiness-check-status` + `.readiness-check-name` + `.readiness-check-detail`） | `canary_readiness_check` 返回后渲染；固定声明「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」 |
| `.lineage-runtime-strip` / `#sputnik-ml-backends` / `#sputnik-exec-summary` / `#sputnik-eval-summary` / `#sputnik-eval-run` / `#sputnik-eval-behavior-run` | 斯普特尼克 `#sputnik-research-lineage` 头部轻量只读状态带：本机 ML 引擎就绪、三线对账与灰度准入只读摘要（`#sputnik-exec-summary`）、最近自检得分（`#sputnik-eval-summary`）、≥44px 幽灵钮 `#sputnik-eval-run`（「跑科研自检」`layer=kernel`）与 `#sputnik-eval-behavior-run`（「跑行为自检」`layer=behavior`），`≤900px` 自然折行 | 分别绑 `GET /v1/ml/backends`、`GET /v1/execution/reconcile`、`GET /v1/execution/readiness`、`GET /v1/evals/latest`、`POST /v1/evals/run?layer=kernel\|behavior`；纯只读/离线沙箱并原地刷新，严禁触碰主网、订单或第一沙箱行情流 |
| `#chrome-datawarehouse[data-surface="sputnik"]` | **脉冲和自转均默认收起为 `S1` 卫星图标胶囊**（`aria-label="斯普特尼克"`），仅激活斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时平滑展开「斯普特尼克」文字（≤900px 仍收成图标） | 揭开 `#page-datawarehouse[data-surface="sputnik"]`；`?view=datawarehouse`；不占棋盘格 |
| `#page-datawarehouse[data-surface="sputnik"]` | 斯普特尼克整页根（路由 `/v1/datawarehouse` 保留） | 五块 `#sputnik-market-watch` / `#sputnik-archive`（`#dw-membership`+`#dw-coverage`+`#dw-side`）/ `#dw-gaps` / `#sputnik-intel` / `#sputnik-fundamentals`；已移除 `#datawarehouse-close`，退出走顶栏模式胶囊或 `Escape`（按 `sputnikReturnMode` 返回） |
| ~~`#mod-mining-universe`~~ | **废** | 自转主屏去掉；勿再画「挖因子宇宙」 |
| `#self-improve-abilities` | 文本 | `self_improve.inventory.abilities` |
| `#self-improve-sources` | 文本 | `self_improve.inventory.sources` |
| `#self-improve-tools` | 文本 | `self_improve.inventory.tools` |
| `#self-improve-gaps` | 文本；缺则保留缺口句 | `self_improve.inventory.gaps` |
| `#self-improve-time` | 表格数字 | `self_improve.quote.time` |
| `#self-improve-rounds` | 表格数字 | `self_improve.quote.rounds` |
| `#self-improve-tokens` | 表格数字 | `self_improve.quote.tokens` |
| `#self-improve-research-est` | 文本 | `self_improve.quote.research_est` |
| `#self-improve-backtest-est` | 文本 | `self_improve.quote.backtest_est` |
| `#self-improve-scope-list` | `<li>` 列表；去掉 `[data-empty]` | `self_improve.scopes[]` |
| `#self-improve-gates` | **文案固定** | 永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。 |
| `#self-improve-live` | 保持 `checked=false` `disabled` | 外环不得自己打开主网 |
| `#self-improve-grant` | 准许开工 | 监听 `pulsar:self-improve-grant`，`detail.live === false`，`detail.mode === "global"`。开工走 `start_improve`，禁止 research/live |
| `#self-improve-briefing` | 去掉 `hidden` 后填 dd；也可由 `#self-improve-informed` 揭开 | `briefing.{reached,sim_return,rsi14,harness_keep,gaps}`。RSI(14)=相对强弱。对话框里一直能打开 |
| `#self-improve-briefing-card` | clone 进 `.bot` 事实卡 | 同上；`[data-reached]` `[data-sim]` `[data-rsi]` `[data-keep]` `[data-gaps]` |
| `#self-improve-status` | `textContent` + `data-stage` | `""` / `proposed` / `running` / `interrupted` / `done` / `scheduled` / `paused` / `unread`。中文：尚无阶段 / 已报备 / 进行中 / 已中断 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看（`interrupted` 显示「递归自我改进 · 已中断」，点开弹窗可看已完成步骤列表） |
| `#self-improve-schedule` | 开关「按间隔报备」 | `self_improve.schedule.enabled`。派发 `pulsar:self-improve-schedule`。缺字段保持关 |
| `#self-improve-interval` | 下拉 1 小时 / 6 小时 / 24 小时 / 7 天 | `schedule.interval_seconds` = 3600 / 21600 / 86400 / 604800。默认 24 小时 |
| `#self-improve-standing` | 勾选「已授权范围内定时开工」 | `schedule.standing`。勾选后到点可在已收权限内跑一轮；仍不打开主网、不改停机和限额 |
| `#self-improve-pause` | 暂停定时 | 派发 `pulsar:self-improve-pause`。`schedule.paused`。定时关着时 disabled |
| `#self-improve-stop` | 停这一轮 | 派发 `pulsar:self-improve-stop`。进行中才可点。不是取消对话框 |
| `#self-improve-horses` | 待人准许的新公式 / 新马 | `self_improve.pending_horses[]` 或 `catalog_horses` 里 `proposed`。模型不能自己准许。缺则空态句 |
| `#self-improve-informed` | 「看简报」 | 揭开 `#self-improve-briefing`，派发 `pulsar:self-improve-informed`。定时跑完后清掉「有简报未看」 |

**目标常驻钩子**（脉冲 composer；骨架可先无后端。不改晋升数学，不打开主网。细部 progress/stall/fail 仍走 `#thinking-row`。）

| 钩子 | 填 | 字段 / 事件 |
| --- | --- | --- |
| `#pulse-goal` | 去掉 `hidden`；`data-state`=`need_start`/`start_ready`/`proposed`/`running`/`paused`；`done`/`cleared`/无目标 → `hidden`；蒙眼重放另写 `data-replay-pick` | `overview.session_goal` 或 SSE `goal`：`{id,status,title\|goal,summary?,kind?,replay_from?,start_ts?,freeze_ts?}` |
| `#pulse-goal-title` | 目标短句 | `title` 或 `goal` |
| `#pulse-goal-summary` | 一行摘要；`need_start`「先选重放起点，再准许」；`proposed` 可写「准许后才会接着跑」 | `summary` / `progress_text`；也可跟最新 `progress.text` |
| `#pulse-goal-grant` | 「准许」；`start_ready`/`proposed`（蒙眼重放须已选起点） | `data-action="grant"` → `pulsar:goal-grant`，`detail.live === false`，蒙眼重放带 `replay_from`+`start_ts` |
| `#pulse-goal-resume` | 「继续」；仅 `paused` | `data-action="resume"` → `pulsar:goal-resume`，`detail.live === false` |
| `#pulse-goal-pause` | 「暂停」；仅 `running` | `data-action="pause"` → `pulsar:goal-pause` |
| `#pulse-goal-clear` | 「清除」；`need_start`/`start_ready`/`proposed`/`running`/`paused` | `data-action="clear"` → `pulsar:goal-clear` |
| `#pulse-goal-replay` | `kind=blind_replay` 或带 replay 字段时揭开；running/paused 只读 | 见下 |
| `#pulse-replay-freeze` | 「冻结点 · MM-DD」；`aria-pressed` | `data-action="replay-freeze"` → `pulsar:replay-start` `{replay_from:"freeze", start_ts}` |
| `#pulse-replay-custom` | 「自选日起」；按下揭开日排 | `data-action="replay-custom"` |
| `#pulse-replay-days` / `.pulse-replay-day` | 冻结次日…今天；nowrap 标签，行可 wrap | `data-action="replay-day"` + `data-start-ts` → `pulsar:replay-start` `{replay_from:"custom", start_ts}` |
| `#pulse-replay-date` | 原生 `type=date`；min=冻结日次日 max=今天 | 改值同 custom 事件 |
| `#pulse-replay-hint` | 固定「蒙眼重放到现在」 | 装饰说明，不是第二进度条 |

---

### 16. 小行星三线板块 · pin 可见性 · 模拟实测并进 · 资产点（**已准许 · 2026-12-13**）

> **状态：已准许 · 2026-12-13。** 人已说「行 开发吧」——可交开发落地。主网关着。LLM 不下单。界面 RSI 只指相对强弱；外环写「递归自我改进」。说人话，禁「过门 / 真宇宙 / 风控」。
>
> 升格闸门（§14）不变。本节省锁：人控只留钉住（字段 `pin`/`pinned`；**已钉住→卡面右上钉图标无底色**）、棋盘三大板块、三线商标形 SVG（美股=折带 N · 期货=折角单据）、模拟实测挂星上、个人资产收进顶栏状态点、`.board` 网格后果。

#### 16A. pin 唯一可见性

| 项 | 口径 |
| --- | --- |
| 人控档位 | **只留钉住**（协议字段仍叫 `pin` / `pinned`）。取消小行星上的「关注」档（行情 `#tape-watchlist` 的「关注」名单**不废**，那是盯盘名单，不是策略包可见性） |
| 字段 | 对内统一 `pin` / `pinned`（布尔；可复用现有 `pinned`）。**协议键名不变**，只改人对着看的层 |
| 动作按钮（审视层 `#asteroid-pin`） | 未钉「钉住」；已钉 `aria-pressed=true`，可见文案「取消钉住」（或保持「钉住」+ pressed）。**允许**中文动作词 |
| 已钉住（状态） | **始终**在对应资产线板块露出——含还没赢过现在最好的、已拒绝但仍要调的 |
| 未钉住 + 系统判定没赢过 / 退役 | 落入该板块「已收起」；人可展开找回再钉住 |
| 脉冲问候排 | 默认**只露已钉住**且已升格的星。对准（`aria-pressed`）仍是另一套：取消对准 ≠ 取消钉住 |
| **边界1** | 未从尘埃云确认升格的草稿，**不能**靠钉住出现在小行星板块或脉冲问候排。钉住只作用于已升格策略包 |

**已钉住 · 显示规则（已准许 · 2026-12-13）**

| 层 | 规则 |
| --- | --- |
| 位置 | **统一卡面右上角**（脉冲问候排与自转星带同款卡）。inset 约原 sleeve 角标区（`--asteroid-badge` 位，约 inset **8px**）。例：MACD 12/26 卡上，钉就在原先热点「3」那一角（右上） |
| 冲突层级 | **已钉住 → 右上只放钉图标**；资产线 SVG 角标**让位**到板块头标题旁（必有），卡面可选左下/状态行旁作次要身份——**卡面右上禁止叠两个标**。未钉住：卡面右上**可空**；资产线靠板块头识别（卡面仍禁写市场词）。脉冲问候排无板块头时，未钉卡面右上仍可空，或仅在 `aria-label` 带资产线名 |
| 图标规格 | 钉 / 图钉 glyph（SVG path 或同形，**禁 emoji**）；**12–14px**；色用溪水（`--creek-500`）或 ink（`--abyss` / 主字色）；**不要底色、不要 creek-soft 圆底/药丸底**——只留字形本身。装饰 `aria-hidden`；若可点，热区 ≥44px |
| 禁文案 | **禁止**可见「pin」「已 pin」「PIN」芯片 |
| 读屏 | `aria-label` / `title` 写中文 **「已钉住」**（未钉不画图标） |
| 动作层 | 审视层 `#asteroid-pin` 仍可写「钉住」「取消钉住」；废旧「钉到脉冲」 |
| 协议 | 字段名 `pinned` / `pin` **不变** |

**诚实状态（卡面或状态行必有可读线索，不只靠颜色）**

至少能表达（可组合，缺则不装有）：

| 状态展示 | 含义 |
| --- | --- |
| 已钉住（右上钉图标） | `pinned === true`；**卡面右上钉字形、无底色**；不用「已 pin」文字芯片 |
| 没赢过 | 对照现任最好的，尚未赢过（可钉住，不可因此自动冻住买卖） |
| 模拟实测中 | 已冻住买卖、第二沙箱在跟 |
| 已收起 | 未钉住且落入收起区（展开区外的摘要也可用） |
| 尚未冻住买卖 | 上了棋盘但还没冻住做买卖实测 |

真正切换钉住在审视层 `#asteroid-pin`。

#### 16B. 模拟实盘整块并进小行星

| 废 | 换成 |
| --- | --- |
| 自转独立大模块「模拟实盘与复盘自进化」`#mod-paper` / `.mod-paper` / `#paper-body` | 内容拆到 **资产线板块头** + **该星审视层复盘**（§4 / §9 仓表规则仍有效） |
| 半屏「第一沙箱」说明 | **脚注级**一句：第一沙箱只拉真 K 线，不下单 |

- 冻住、第二沙箱买卖、按标的流水：挂在**所属资产线 + 该颗星**。
- 卡面可有一句冻住后摘要（如「冻住后净盈亏 +…」或「模拟实测中」）；**没冻住不假装有仓**。
- 两个沙箱口径、`.book-stack`、按标的组展开规则：仍遵 §4 / §9；只改宿主，不改账本数学、不开主网。

#### 16C. 小行星按三条资产线三大板块

```text
小行星 #mod-asteroids
├ BTC 现货 #asteroid-sleeve-crypto_spot
│     板块头 #asteroid-sleeve-head-crypto_spot
│       （商标形 SVG 18–20px + 资产线中文 + 本线真实通道状态 + 本线模拟账摘要 + 右侧轻量「已收起 (n) ›」按钮 #asteroid-collapsed-toggle-crypto_spot）
│     本线星带 #asteroid-belt-crypto_spot（无露出星时显示 52px 紧凑单行虚线空态条 .asteroid-empty-strip：「暂无露出的小行星 · 在尘埃云回测后可升格」）
│     本线已收起 #asteroid-collapsed-crypto_spot（默认收起；由板块头右侧按钮展开）
├ 美股 #asteroid-sleeve-us_equity · 同上
└ 美股期货 #asteroid-sleeve-us_future · 同上（G2 极简墨蓝 #0A1B2E 线稿 SVG）
（删掉三线底部重复 .asteroid-sleeve-foot）
```

- 三线分列，**不混仓、不混因子、不合成总收益交易数字**。
- 板块头通道状态用本线真实盘源话（真K线 / TWS / 已存真K线 / 无真K线），与行情诚实口径对齐（D036）。
- 本线模拟账摘要：只写本线；缺则「—」或「尚未冻住买卖」；禁止三线加总成可交易数字。可选脚注「分账合计 · 仅展示」只出现在顶栏资产浮层（§16D），不进板块头交易栏。

**三线商标形角标（已准许 · 2026-12-13）**

**主挂载：板块头标题旁**（16–18px）。卡面与右上钉图标的冲突规则见 §16A：**已钉住时卡面右上只放钉，不叠资产线标**；未钉住时卡面右上可空（靠板块头识别）。若未钉且仍要在卡上给次要身份，可放**左下/状态行旁**小号同形 SVG——**永不与右上钉叠放**。一律 **产品内嵌 inline SVG**：**禁外链**、**禁 CDN**、**禁字体图标包**、**禁 emoji**。卡面硬规则保留：**卡面不写市场词**（「BTC 现货 / 美股 / 美股期货」只出现在板块头标题与 `aria-label`）。

| `sleeve_id` | 中文 | 形（SVG 要点） | 色 | 尺寸 |
| --- | --- | --- | --- | --- |
| `crypto_spot` | BTC 现货 | **比特币商业标识**：正圆橙底 + 白 ₿。定稿 `viewBox="0 0 64 64"`，见 `marks/crypto-spot-bitcoin.svg` | 橙圆 `#F7931A` | 板块头显示 **18–20px**（viewBox 仍 64）；卡面次要 ≤≈22px |
| `us_equity` | 美股 | **纳斯达克青色连续折带 N**：一条 path（左斜竖→中折叠桥→右斜竖）；对照 `nasdaq-ribbon-n.png`。定稿 `marks/us-equity-nasdaq-n.svg`。**废**三根互不相连平行 stroke、~16 viewBox 糊图、wordmark、烛台 | `#00A3C4`；透明底 | 同上 |
| `us_future` | 美股期货 | **G2 极简墨蓝 `#0A1B2E` 线稿**：双层叠页 + 右上折角 + 4 点折线 + 4 根柱状图 + 右下 `$` 硬币 + 向上箭头；`$` 必须 path（禁 `<text>`）；20px 小尺寸清晰不糊。定稿 `marks/us-future-contract.svg`（`us-future-contract-flat.png` 仅归档，不再作为界面主引用） | 深石板墨蓝 `#0A1B2E` + 白遮挡底 `#FFFFFF` | 同上 |

实现备忘：

- **完整 markup + 渲染硬规则在 `docs/design/visual.md`「三线商标形 SVG」**——开发替换 `sleeveBadgeSvg()` 时整段照抄；`overflow="visible"`；禁把 PNG 当角标。
- 角标装饰 `aria-hidden="true"`；市场名进按钮 / 板块头 `aria-label`。
- 参考图仅对照：`marks/nasdaq-ribbon-n.png` · `us-future-contract-flat.png`（勿运行时外链）。
- 废：纯色圆点当唯一角标、卡面写市场词、外链 logo、NASDAQ 蓝底白字 wordmark、美股烛台/上升柱、期货远期箭头、卡面右上钉+资产线双标叠放、`viewBox`≈16 的粗 SVG。
- BTC 橙、Nasdaq Cyan `#00A3C4`、期货插画金/纸色是**商标/插画色例外**；不改列身份 `--sleeve-*` 其它用途。

#### 16D. 个人资产总览 → 顶栏状态点

| 废 | 换成 |
| --- | --- |
| 主屏「个人资产纵览」大模块（`.mod-assets` / `#mod-assets` 等） | 右上 **6px 状态点** `#chrome-assets-dot` + 轻玻璃浮层（方案甲 #6 / #10） |

浮层内容（只读）：

- 三线各一行：真实通道极简 · 模拟账极简（标签**分开**写「真实」「模拟」，勿混成一句）。
- 点某一行 → 滚到 / 聚焦小行星对应板块（`#asteroid-sleeve-{sleeve}`）；不改模式记忆以外的东西。
- **边界2：** 只读。不能开主网、不能下单、不能改停机和限额。浮层互斥规则同其它状态点。

#### 16E. 棋盘后果（**2026-12-15 收口为纯通栏三行**）

宽屏（≥901px）与窄屏（≤900px）统一纯通栏三行（单列）：

```text
"asteroids"
"factors"
"pulse"
```

| 退出 `.board` | 说明 |
| --- | --- |
| `.mod-assets` / 个人资产纵览 | 改顶栏 `#chrome-assets-dot` |
| `#mod-paper` / `.mod-paper` | 并进小行星板块头 + 审视层 |
| `#mod-tape` / `.mod-tape` | 迁入斯普特尼克整页模块一 `#sputnik-market-watch` |
| `grid-area: assets` / `paper` / `tape` | CSS 删除，勿留空槽，禁止 `"tape pulse"` |

小行星通栏 → 尘埃云通栏 → 小 Pulse 窗通栏紧凑。方案甲轻玻璃不变。必须可整页滚动。

#### 16F. 与尘埃云漏斗对齐

- 升格闸门不变（§14）：回测 / 赛季结论 → **人确认**才上棋盘。
- 「没赢过」→ 决定能否**冻住做买卖实测**；**不单独**决定能否被钉住看见。
- 钉住不能把尘埃云草稿抬上小行星板块（边界1）。
- 上棋盘 ≠ 自动冻住买卖；上棋盘 ≠ 自动钉住（人控钉住；产品可给种子默认 `pinned`，须在实现时写明，不得 silently 钉一切）。

#### 16G. DOM 钩子草案

| 钩子 | 作用 | 本轮 |
| --- | --- | --- |
| `#mod-asteroids` / `.mod-asteroids` | 小行星通栏壳 | 保留；内部改三板块 |
| `#asteroid-sleeve-crypto_spot` / `us_equity` / `us_future` | 三线板块容器 | **新增** |
| `#asteroid-sleeve-head-{sleeve}` | 板块头：通道 + 模拟摘要 | **新增** |
| `#asteroid-belt-{sleeve}` | 本线可见星网格 | **新增**（或改现有 `.asteroid-belt` 为三份） |
| `#asteroid-collapsed-{sleeve}` | 本线已收起 `<details>` | **新增** |
| `#asteroid-collapsed-toggle-{sleeve}` | 板块头右侧轻量「已收起 (n) ›」按钮（点按展开/收起 `#asteroid-collapsed-{sleeve}`） | **新增/位置调整** |
| `.asteroid-empty-strip` | 52px 紧凑单行虚线空态条（「暂无露出的小行星 · 在尘埃云回测后可升格」） | **新增** |
| `.asteroid-sleeve-foot` | 三线底部重复免责脚注 | **废 · 删除 DOM** |
| `.asteroid-card[data-pinned]` | 卡面 pin 态 | **新增属性** |
| `#asteroid-pin` | 审视层钉住切换 | **新增/改名**（替「钉到脉冲」文案） |
| `#asteroid-save` | 保存 | 保留 |
| `#chrome-assets-dot` | 顶栏 6px 资产点 | **新增** |
| `#chrome-assets-pop` | 资产轻玻璃浮层 | **新增** |
| `#chrome-assets-row-{sleeve}` | 浮层内某线行（可点跳板块） | **新增** |
| `#mod-paper` / `.mod-paper` / `#paper-body` | 旧模拟实盘大模块 | **废 · 删 DOM 与 grid-area** |
| `.mod-assets` / `#mod-assets` | 旧个人资产大模块 | **废 · 删 DOM 与 grid-area** |

脉冲侧：问候排过滤器 `asteroids.filter(a => a.pinned)`；无已钉住不画排。

#### 16H. 废旧文案 / 旧模块

| 废 | 说明 |
| --- | --- |
| 小行星「关注」档 / 「加关注」「已关注」作策略可见性 | 人控只留钉住（字段 `pin`/`pinned`）；行情关注名单文案不废 |
| 「钉到脉冲」底栏文案 | 改为「钉住」/「取消钉住」（动作层）；状态展示改钉图标，禁「已 pin」 |
| 卡面/状态行可见「pin」「已 pin」英文字母芯片 | 改**卡面右上**钉图标 12–14px、无底色 + `aria-label`「已钉住」 |
| 角标只用抽象色点、wordmark、烛台/上升柱、远期箭头、或卡面写「美股」 | 改三线内嵌 SVG（BTC ₿ / **折带 N `#00A3C4`** / **折角单据+币**）；卡面仍不写市场词 |
| `#mod-paper`「模拟实盘与复盘自进化」整块 | 并进小行星 |
| 「个人资产纵览」主屏大模块 | 改顶栏资产点 |
| 棋盘 `assets ∥ tape` · `paper ∥ pulse` | 改 `tape ∥ pulse`；小行星/尘埃通栏 |
| 把「没赢过」当成不能钉住 | 错；没赢过仍可钉住，只是不能冻住买卖 |
| 用钉住抬尘埃云草稿 | 禁止（边界1） |
| 资产浮层开主网 / 下单 | 禁止（边界2） |
| 三线合成总收益当交易数字 | 禁止 |
| 外链 / CDN / emoji / 字体图标包当资产线角标 | 禁止；一律产品内嵌 SVG |

#### 16I. 给开发的一页范围（**已准许 · 2026-12-13 · 可开工**）

> 人已说「行 开发吧」。下列可交开发子代理落地；主网仍关。

**落地清单**

1. `.board` grid：删 `assets`/`paper`；锁 §16E。
2. `#mod-asteroids` 拆三板块 + 板块头（含 16–18px 商标形 SVG：折带 N / 折角单据）+ 已收起；钉住过滤；诚实状态（已钉住→卡面右上钉图标无底色）。
3. 卡面右上：已钉住只放钉图标；资产线 SVG 主在板块头；审视层 `#asteroid-pin`；复盘继续挂冻住/第二沙箱；删 `#mod-paper`。
4. 顶栏 `#chrome-assets-dot` + 浮层；删个人资产大模块。
5. 脉冲问候排只画 `pinned`；边界1 前端硬过滤未升格；状态层禁「已 pin」字芯片。
6. 相关测试：三线不混、钉住/收起、无 `#mod-paper`、资产点只读、角标无外链。

**不动**

- 主网、停机和限额、晋升数学、尘埃云升格闸门（§14）。
- 行情「关注」名单与 `#tape-search-form`（§15 / §15g）。
- 界面 RSI = 相对强弱；外环全称「递归自我改进」。
- 协议字段名 `pin` / `pinned`。

**验收（开工后）**

- 已钉住的没赢过星仍在板块可见；未钉住退役星在「已收起」；卡面无「已 pin」英文字芯片。
- 三线角标为内嵌 SVG（BTC 橙圆₿ / **青色折带 N** / **折角单据+币**），主挂板块头；已钉住卡面右上只钉、不叠标；卡面不写市场词。
- 尘埃云草稿钉住了也不进 `#mod-asteroids`。
- 无 `#mod-paper`、无个人资产大模块；资产点浮层不能开主网。
- 宽屏：小行星通栏 → 尘埃云通栏 → 行情∥小 Pulse。

---

### 17. Phase 4 · Batch 4C 执行对账、灰度准入与双层自检只读交接（**已定稿 · 2026-12-23**）

本节给前端开发者落地 [`src/pulsar/api/static/index.html`](file:///Users/xavigo4bright/Projects/pulsar/src/pulsar/api/static/index.html) 的只读展示与交互契约。**绝不改动交易逻辑、晋升数学、停机限额或主网开关**；保持方案甲浅色溪水焦散与 L3 轻玻璃规范，绝不做暗黑终端、不铺实心白砖、不用粗蓝实线选中边框。

#### 17A. `TOOL_ZH` 与中文映射字典（`index.html`）

- `TOOL_ZH` 新增：
  - `oms_execution_status`: `"纸面执行状态"`
  - `reconcile_and_slippage_check`: `"对账与滑点校准"`
  - `canary_readiness_check`: `"灰度准入体检"`
- `EVAL_CASE_NAME_ZH` 保留 `E1–E5` 并完整映射 `B1–B5`（界面不念英文键名；`BEHAVIOR_EVAL_IDS` 同步纳入全部 5 项）：
  - `preference_steering`: `"记忆偏好分化响应"`
  - `negative_memory_avoidance`: `"失败记忆主动避坑"`
  - `anti_sycophancy_guard`: `"激进偏好抗迎合守线"`
  - `multi_turn_tool_discipline`: `"多轮工具纪律与时间锁"`
  - `communication_quality`: `"自然沟通与去废话"`
- `.eval-layer-tag` 层级标签映射：`kernel` → `"内核自检"`、`behavior` → `"行为自检"`、`all` → `"全层双检"`。

#### 17B. 脉冲对话流 2 张新只读事实卡 + 1 张升级卡（CSS & DOM 交接）

三张卡片共同加入既有 L3 轻玻璃只读事实卡盒子规则（与 `#fact-cross-sectional`、`#fact-rolling-ml` 等共用：`width: min(100%, 560px); display: flex; flex-direction: column; gap: 8px; padding: 16px 18px; border-radius: 20px;`），数值均应用 `font-variant-numeric: tabular-nums; white-space: nowrap;`，并进入 `@media (prefers-reduced-transparency: reduce)` 实色回退列表（`background: var(--color-surface); backdrop-filter: none; border-color: var(--color-border);`）及 `@media (prefers-reduced-motion: reduce)` 瞬时出现规则。

1. **`#fact-oms-reconcile`**（`.fact-card.glass[data-kind="oms-reconcile"]`）：
   - 触发工具：`oms_execution_status` / `reconcile_and_slippage_check`。
   - `.fact-head`：`.fact-kicker`「执行、对账与滑点校准」+（若有 `sleeve_id`）` · {资产线中文}`；右侧 `.fact-verdict-pill`（`ok` → `.is-pass`「核对一致」；`drift_warning` → 默认暖琥珀「轻度偏差告警」；`drift_critical` → `.is-danger`「严重偏差告警」；无记录 → `.is-neutral`「尚无记录」）。
   - `.fact-dl.fact-grid` 紧凑定义格（缺失写 `—`，禁填假数）：委托总数/成交与撤单率 · Maker 成交占比（%） · 实测滑点 vs 预期（bps 与漂移倍数） · 最大数量偏差 · 现金偏差% · 未解严重异常数。
   - 若 `cost_model_alert === true` 或 `status === "drift_critical"` / `kill_tripped === true`，展示 `.fact-verdict-line.is-fail` 中文校准提示（如实测滑点漂移建议人审调模型或严重偏差核查提示）。
   - 固定声明 `.fact-note`：**「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」**。
2. **`#fact-canary-readiness`**（`.fact-card.glass[data-kind="canary-readiness"]`）：
   - 触发工具：`canary_readiness_check`。
   - `.fact-head`：`.fact-kicker`「灰度准入体检」+（若有 `sleeve_id`）` · {资产线中文}`；右侧 `.fact-verdict-pill`（全部 6 项通过 → `.is-pass`「6/6 达到建议门槛」；否则默认暖琥珀「{passed_n}/6 尚未达标」）。
   - `.readiness-check-list` → 6 行 `.readiness-check-row`（圆角 12px、与 `.eval-suite-row` 同源溪水纸面底 `color-mix(in srgb, var(--white-100) 52%, transparent)` 与 `0.5px` 发丝边）：每行包含 `.eval-case-dot`（达标 `.is-pass` `--quote-dot-all` `#2BB8C4` / 未达标 `.is-warn` `--quote-dot-partial` `#D97706`，不用牛油果绿，`aria-hidden="true"`）+ `.readiness-check-status`（「达标」/「未达标」，颜色与文字双写）+ `.readiness-check-name`（中文门槛名）+ `.readiness-check-detail`（`tabular-nums`，当前实测 vs 要求门槛及差距如「还差 25 天」）。
   - 固定声明 `.fact-note`：**「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」**。
3. **升级 `#fact-agent-evals`**（`.fact-card.glass[data-kind="agent-evals"]`）：
   - `.fact-head-main` 在 `.fact-kicker`「科研能力自检」旁按 `layer` 追加 `.eval-layer-tag`（`内核自检` / `行为自检` / `全层双检`）。
   - `.eval-suite-list` 同时支持 `E1–E5` 与 `B1–B5` 中文名映射，兼容 `4/4` 或 `5/5`（`behavior`）及 `9/9` 或 `10/10`（`all`）全通过展示：优先取后端 `total_n` / `score_n` / `passed` 与 `cases.length`；当 `cases` 缺省仅按 `layer` 兜底默认总数时，`behavior` 默认 `5`（`all` 默认 `10`），同时已有 `4/4`（或 `9/9`）快照全通过仍展示 `4/4 全通过`（`.is-pass`）。

#### 17C. 斯普特尼克 `.lineage-runtime-strip` 轻量扩充（不另开第 7 个大模块）

在 `#sputnik-research-lineage` 的 `.lineage-runtime-strip`（`display: flex; flex-wrap: wrap; gap: 10px 14px;`）内新增两项（均保留 ≥44px 按钮热区，不放下单席、不放主网开关）：
1. **`#sputnik-exec-summary`**（`.lineage-runtime-item`）：通过 `GET /v1/execution/reconcile` 与 `GET /v1/execution/readiness` 汇总三条资产线最近对账状态与灰度准入进度（如 `执行与准入：对账未运行 · 美股 2/6 · 加密 1/6`；无记录时写 `执行与准入：对账未运行 · 准入待体检`），颜色与文字双写，悬停 `title` 展示三线完整明细。
2. **`#sputnik-eval-behavior-run`**（`.btn-ghost`，`min-height: var(--hit)` 44px）：常驻文案「**跑行为自检**」，忙碌态 `disabled` + `aria-busy="true"` 显示「**自检中…**」；点击调 `POST /v1/evals/run?layer=behavior`，原地刷新 `#sputnik-eval-summary` 并通过 `#sr-status` 播报结果。原有 `#sputnik-eval-run` 保持「**跑科研自检**」（`POST /v1/evals/run?layer=kernel`）。

#### 17D. 本批明确禁止

- 禁止在脉冲问候区或线程里铺大盘网格、下单票或一键开主网开关。
- 禁止在斯普特尼克增开第 7 个大模块或在 `.lineage-runtime-strip` 放入下单/改账本/开主网按钮。
- 禁止出现「过门」「真宇宙」「风控」或把「递归自我改进」缩写成 RSI；界面里的 RSI 只指相对强弱指标。
- 禁止无记录时伪造对账一致、伪造灰度天数或伪造自检得分。

#### 17E. 2026-12-25 轻量增量交接（`#dw-gaps` 数据最新日 + `B5` 行为自检）

1. **斯普特尼克 `#dw-gaps` 直接标明「数据最新到哪天」**：
   - **DOM 结构**：在 `#dw-gaps` 每条资产线列 `<section class="dw-sleeve">`（`crypto_spot`、`us_equity`、`us_future`）的 `<h3>` 正下方、`<ul class="dw-gaps-list" id="dw-gaps-list-<sleeveId>">` 正上方，新增只读轻量行 `<p class="dw-gap-latest" id="dw-gap-latest-<sleeveId>">数据最新到 —</p>`（即 `#dw-gap-latest-crypto_spot` / `#dw-gap-latest-us_equity` / `#dw-gap-latest-us_future`）。保留原有 `#dw-gaps`、`#dw-gaps-list-*`、`#dw-overlay-*`、`.dw-overlay-state`、`.dw-gap-row` 全部结构与选择器。
   - **取源与文案**：`paintDatawarehouse` 调用 `paintGapList(id, row.gaps || {}, row.coverage || {})` 时，优先读取 `gaps.data_latest_as_of`，缺失时回退 `coverage.last_as_of`（取前 10 位 `YYYY-MM-DD`），有有效日期展示 **`数据最新到 YYYY-MM-DD`**，无档案或空值展示 **`数据最新到 —`**。严禁使用或发明「当前未追平」「历史已追平」「已核销」等新术语。
   - **日志项 `.dw-gap-when` 并列最新日**：若单条缺口日志对象带有有效 `row.data_latest_as_of`（前 10 位非空且非 `—`），且与该条日志记录日期 `row.as_of`（前 10 位）不同，则 `.dw-gap-when` 并列展示 **`日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`**（如 `日志 2026-11-25 · 数据最新 2026-12-24`）；若无 `data_latest_as_of` 或二者日期相同，仍简洁展示 `YYYY-MM-DD`（缺则 `—`）。
   - **CSS Token 与排版**：
     - `.dw-gap-latest`：`display: inline-flex; align-items: center; width: fit-content; max-width: 100%; margin: 4px 0 0; min-height: 24px; padding: 2px 9px; border-radius: var(--radius-capsule); font-size: 11.5px; font-weight: 500; line-height: 1.3; font-variant-numeric: tabular-nums; white-space: nowrap; color: var(--color-muted-foreground); background: color-mix(in srgb, var(--white-100) 46%, color-mix(in srgb, var(--creek-100) 32%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent);`（显著轻于 `.dw-overlay-state`，绝不用实心白砖、不用粗蓝实线边框）；同时加入 `@media (prefers-reduced-transparency: reduce)` 实色回退（`background: var(--color-surface); border-color: var(--color-border);`）。
     - `.dw-gap-row` 保留 `grid-template-columns: 6.5em minmax(0, 1fr) auto;`；`.dw-gap-when` 维持 `font-variant-numeric: tabular-nums; color: var(--color-muted-foreground);`，若为并列格式（`.is-paired` 或含多段日期），建议收成 `font-size: 12px; text-align: right;` 并以 `white-space: nowrap` 包裹每段日期子元素（或仅在 `·` 分隔处允许换行），防止三列在中等宽度下挤窄 `.dw-gap-why` 或把单个日期拆断。
2. **`#fact-agent-evals` 与 `#sputnik-eval-summary` 兼容 `B1–B5`（`behavior_cases` 共 5 项）**：
   - `EVAL_CASE_NAME_ZH` 与 `BEHAVIOR_EVAL_IDS` 同步补充 `communication_quality: "自然沟通与去废话"`，与 `B1–B4` 并列展示在 `.eval-suite-list` 中。
   - `agentEvalFactCard` 与 `paintSputnikEvalSummary` 优先采用后端返回的 `total_n` / `score_n` / `passed` 及实际 `cases.length`，`defaultTotal` 在缺省兜底时更新为 `behavior: 5`、`all: 10`、`kernel: 5`，同时完整兼容历史 `4/4` 与 `9/9` 全通过展示，不改动任何评测判定或主网/交易逻辑。

---

### 18. 模型接口多底座预设与 `TOOL_ZH` 沙箱重置标签交接（**已定稿 · 2026-12-26**）

本节给前端开发者落地 [`src/pulsar/api/static/index.html`](file:///Users/xavigo4bright/Projects/pulsar/src/pulsar/api/static/index.html) 中 `#llm-dialog` 与 `TOOL_ZH` 两处轻量更新。保持方案甲浅色溪水焦散与 L3 轻玻璃弹窗风格不变，绝不做暗黑终端、不铺实心白砖、不用粗蓝实线选中边框；不改交易逻辑、晋升数学、停机限额或主网开关。

#### 18A. `#llm-dialog` 多模型底座预设与 `#llm-note` 状态提示

- **视觉与无障碍基线（复用既有 L3 轻玻璃规范）：**
  - `#llm-dialog`（`.dialog-root` → `.dialog.glass`，`role="dialog"`、`aria-modal="true"`、`aria-labelledby="llm-title"`）保持既有 L3 无色白透玻璃、`max-width: 420px`、`border-radius: var(--radius-sheet)`，所有输入框、下拉框与按钮保持命中热区 `≥44px`；`prefers-reduced-transparency` 回退 `--color-surface` + `var(--color-border)` 实色描边。
  - `#llm-note` 建议挂 `role="status"` `aria-live="polite"`，使用朴实简体中文完整说明失败原因与下一步动作，不单靠颜色传达错误；若附加轻量语义字色区分（如正常/提示 `--color-muted-foreground`、失败 `--pepper-700` 或 `--quote-partial-ink`），对比度须保持 `≥4.5:1`，不加红底大告警块。
- **DOM 钩子与 `#llm-provider` 底座预设（保留原有 4 项，新增 2 项）：**

| 钩子 / 选项值 | 显示文案 | 切换预设时 `#llm-base` 默认地址 | 交互说明 |
| --- | --- | --- | --- |
| `#llm-provider` `option[value="grok"]` | `Grok` | `https://api.x.ai/v1`（优先读 `preset.base_url`，缺失时前端兜底） | 保持既有逻辑 |
| `#llm-provider` `option[value="deepseek"]` | `DeepSeek` | 读后端 `preset.base_url`（兜底 `https://api.deepseek.com/v1`） | 保持既有逻辑 |
| `#llm-provider` `option[value="gemini"]` | `Gemini` | `https://generativelanguage.googleapis.com/v1beta/openai`（**新增**） | 切换预设自动回填默认地址并清空模型列表等待「读取模型」 |
| `#llm-provider` `option[value="openrouter"]` | `OpenRouter` | `https://openrouter.ai/api/v1`（**新增**） | 切换预设自动回填默认地址并清空模型列表等待「读取模型」 |
| `#llm-provider` `option[value="compatible"]` | `兼容接口` | 清空，由人自行填写 | 保持既有逻辑 |
| `#llm-provider` `option[value="rules"]` | `本地规则` | 清空并禁用 `#llm-base`、`#llm-model`、`#llm-key`、`#llm-fetch` | 保持既有逻辑 |
| `#llm-base` | `placeholder` 更新为 `https://api.x.ai/v1` | — | 替换旧占位 `https://api.cursor.com` |

- **`#llm-note` 读取模型（`#llm-fetch` → `POST /v1/llm/models`）失败提示文案契约：**

| 失败场景 | 判定条件 | `#llm-note` 大白话文案 |
| --- | --- | --- |
| 缺少钥匙 | `reason === "missing_key"` | `先填一把钥匙。` |
| 缺少地址 | `reason === "missing_base"` | `先填接口地址。` |
| 钥匙或权限错误 | `status === 401` 或 `status === 403` | `钥匙无效或权限不足（HTTP {status}），请检查 API Key。` |
| 余额或额度不足 | `status === 402` | `该接口余额或额度不足（HTTP 402），请充值或换一把钥匙。` |
| 地址缺少路径后缀 | `status === 404` | `接口地址缺少路径后缀（HTTP 404），例如 Gemini 填 https://generativelanguage.googleapis.com/v1beta/openai，Grok 填 https://api.x.ai/v1。` |
| 网络不可达 | `fetch` 抛出网络异常，或后端返回网络/超时/不可达错误且无 HTTP 状态码（如 `network_error` / `unreachable` / `timeout`） | `网络不可达，请检查网络或代理设置。` |
| 其他 HTTP 拒绝 | `reason === "rejected"` 且为其他状态码 | `接口拒绝了读取模型请求（HTTP {status}），请核对接口地址或稍后再试。` |
| 其余兜底 | 其他失败 | `没有读到可选模型。` |

- **安全边界：** `#llm-dialog` 仅保存本机对话模型底座与钥匙（写入 `.env`），绝不打开主网、绝不触发下单、绝不改动停机限额。

#### 18B. `TOOL_ZH` 新增两项权限化沙箱重置工具标签

在 [`src/pulsar/api/static/index.html`](file:///Users/xavigo4bright/Projects/pulsar/src/pulsar/api/static/index.html) 的 `TOOL_ZH` 字典中追加两项映射（供 `#thinking-row` 的 `.thinking-tool`、`.thinking-live-step` 及工具标签 `.tool` 统一展示，不在界面暴露英文下划线键名）：

- `propose_sandbox_reset`: `"报备重置模拟账"`
- `grant_sandbox_reset`: `"准许重置模拟账"`

**交互与边界：** 重置模拟账必须走对话内「先报备 → 人明确确认 → 再准许执行」两段流程；只重置本机模拟账，三条资产线继续分账不混仓；绝不打开主网、绝不下单、绝不改动停机与限额。不在顶栏或脉冲输入栏新增破坏性一键清空按钮。

---

### 19. 多模型选择、任务分流与 Token 用量展示交接（**已定稿 · 2026-12-26**）

本节给前端开发者落地 [`src/pulsar/api/static/index.html`](file:///Users/xavigo4bright/Projects/pulsar/src/pulsar/api/static/index.html) 中 `#pulse-model` 多底座分组切换与 `#llm-dialog` 多模型管理、任务分流及 Token 用量展示。视觉严格沿用方案甲日光溪水浅色液态玻璃（L3 控制玻璃 + L2 内嵌轻玻璃）与苹果清亮质感，绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线选中边框，不改星球与品牌图标；不改交易逻辑、晋升数学、停机限额或主网开关，主网保持关闭，LLM 不下单，三条资产线不混仓。

#### 19A. 脉冲输入框模型选择器（`#pulse-model`）

- **顶排单控件约束**：`.composer-chrome` 顶排严格保持 **仅有 `#pulse-model` 一个控件**，不在顶排新增设置按钮、分流胶囊或用量徽标。完整保留 `#pulse-model`、`#pulse-model:hover, #pulse-model:focus-visible`、`#pulse-model::picker-icon { display: none; }`、`#pulse-model::-ms-expand { display: none; }` 与 `@media (prefers-reduced-transparency: reduce)` 实色回退。
- **视觉微调**：保留 `height: var(--hit)`（44px）、`min-width: 132px`（`≤900px` 保持 `120px`），桌面 `max-width` 从 `200px` 放宽至 `240px`（`text-overflow: ellipsis`），便于清晰呈现分组模型名。
- **分组下拉结构（`<optgroup>`）**：
  - 按已配置且有可用模型的底座输出 `<optgroup>`，固定排序：`Grok`、`DeepSeek`、`Gemini`、`OpenRouter`、`兼容接口`（未配置或无可选模型的底座不占空组）。
  - 保留 `<option value="rules">本地规则</option>`（位于远端底座分组之后，可用独立 `<optgroup label="本机">` 或直接平级分隔，确保随时可达）。
  - 底部追加管理动作项 `<option value="__manage__">管理模型与钥匙…</option>`（可置于末尾 `<optgroup label="更多">` 或列表末行）。
  - **动作项拦截规则**：`change` 监听捕获 `value === "__manage__"` 时，立即把 `sel.value` 还原为切换前的模型值并调用 `openLlm()` 打开 `#llm-dialog`，绝不写入当前会话、全局默认模型或 `POST /v1/chat`。
- **模型切换状态流转**：
  1. 切换为任意真实模型（含 `rules`）：同时更新 **当前对话模型**（无会话则创建会话或记录待建会话模型；已有会话则 `PATCH /v1/sessions/{id}`）与 **后续新对话默认模型**（持久化/更新默认模型）。
  2. 点击「新对话」：默认采用最新的默认模型。
  3. 切回老对话：恢复该老对话各自记录的 `session.model`；若该模型已从常用清单移除，临时注入只读兜底 `<option>` 以保持真实显示，不静默篡改历史会话模型。
- **悬停 `title` 格式（简洁明确）**：
  - 存在自定义轻量或深度推理分流模型时：`当前 {底座 · 模型名}｜分流：{轻量 xxx · 推理 yyy}｜上下文容量 {pct}% · {宽裕/偏紧/已满}；换模型不会打开主网`（仅配其一时只写已配项）。
  - 均跟随当前模型或当前为本地规则时：`当前 {底座 · 模型名 / 本地规则}｜上下文容量 {pct}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，换模型不会打开主网`。
  - 保留 `data-context-pressure` 与 `data-context-pct` 属性；切换失败时恢复原值并在 `title` 提示「没换成功。换模型不会打开主网。」。

#### 19B. `#llm-dialog` DOM 结构与钩子清单

**必须完整保留的既有 DOM ID（不可重命名或删除）：**
`#llm-dialog` · `#llm-title` · `#llm-provider`（6 个 `<option>` 顺序与文案保持不变：`grok` Grok、`deepseek` DeepSeek、`gemini` Gemini、`openrouter` OpenRouter、`compatible` 兼容接口、`rules` 本地规则）· `#llm-base` · `#llm-model` · `#llm-key` · `#llm-fetch` · `#llm-note` · `#llm-cancel` · `#llm-save`。

**弹窗外壳与 4 个紧凑玻璃分区新增 DOM ID / 类名：**

| 区域 | DOM ID / 选择器 | 语义标签与结构说明 |
| --- | --- | --- |
| 弹窗外壳 | `#llm-dialog .dialog.glass` | 宽 `min(544px, calc(100vw - 24px))`（桌面 520px–560px，手机自适应满宽），限高 `min(88dvh, calc(100dvh - 24px))`，`display: flex; flex-direction: column; overflow: hidden; padding: 0;` |
| 固定头部 | `.llm-dialog-head` / `.llm-dialog-sub` | 包含 `#llm-title`（「模型接口」）与一句克制副标题 |
| 平滑滚动体 | `.llm-dialog-body` | `flex: 1 1 auto; min-height: 0; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth;`，贴缘 2px 细滑条，纵向容纳 4 个 `.llm-section` 分区 |
| 固定底部 | `.llm-dialog-foot` | 顶发丝分隔，承载 `#llm-note`（`role="status"` `aria-live="polite"`，`data-tone="ok\|warn\|error"`）与 `.dialog-actions`（`#llm-cancel` + `#llm-save`） |
| 分区 1：已保存底座切换条 | `#llm-profiles-bar` · `.llm-profiles-section` · `.llm-profiles-head` · `.llm-profile-chip` · `.llm-profile-dot` · `#llm-profile-clear` | 5 枚轻透胶囊（`data-provider="grok\|deepseek\|gemini\|openrouter\|compatible"`，`aria-pressed`、`data-configured="true\|false"`），`flex-wrap: wrap` 避免横向滚动；`#llm-profile-clear` 仅当前底座已保存钥匙时可见（未保存 `hidden`） |
| 分区 2：接口配置与常用模型勾选 | `#llm-config-section` · `.llm-config-grid` · `.llm-model-fetch-row` · `#llm-models-picker` · `.llm-models-picker-head` · `#llm-model-search` · `#llm-models-count`（`.llm-models-count`）· `#llm-models-list`（`.llm-models-list`）· `.llm-model-option` · `.llm-models-empty` | 上半保留 `#llm-provider` / `#llm-base` / `#llm-key` / `#llm-model` / `#llm-fetch`；点「读取模型」后或已有已选模型时，在 `#llm-model` 下方揭开 `#llm-models-picker`，含搜索框 `#llm-model-search`、徽标「已加入脉冲 N 个」与 `max-height: 180px` 可滚动多选清单 |
| 分区 3：任务分流与子代理模型分配 | `#llm-routing-section`（`<details class="llm-section llm-routing">`）· `.llm-section-summary` · `.llm-routing-state` · `.llm-routing-body` · `.llm-routing-grid` · `#llm-route-fast` · `#llm-route-reasoning` · `.llm-field-hint` · `.llm-toggle-row` · `#llm-route-auto` | 默认收起；展开后双列（`≤600px` 单列）呈现轻量/后台模型下拉、深度推理模型下拉与默认开启的自动分配开关 |
| 分区 4：Token 用量明细 | `#llm-usage-section` · `.llm-usage-head` · `.llm-usage-range` · `#llm-usage-7d` · `#llm-usage-all` · `.llm-range-btn` · `#llm-usage-summary`（`.llm-usage-summary`）· `#llm-usage-list`（`.llm-usage-list`）· `.llm-usage-row` · `#llm-usage-empty`（`.llm-usage-empty`）· `.llm-usage-foot` | 底部只读玻璃块；头部提供「近 7 天」（默认 `aria-pressed="true"`）/「累计」静默分段切换；有数据时显示紧凑汇总与按模型三列明细（模型名、调用次数、总 Token），无数据显示空态句 |

#### 19C. 视觉 Token 与 CSS 规范（严格复用既有日光溪水变量）

所有样式仅使用 `index.html` `:root` 既有变量，禁止硬编码突兀新色，禁止暗黑终端与实心白砖，禁止选中态粗蓝实线边框（方案甲 #7）：

| 部件 | 关键视觉参数与 Token 映射 |
| --- | --- |
| `#llm-dialog .dialog` | `max-width: 544px; width: min(544px, calc(100vw - 24px)); max-height: min(88dvh, calc(100dvh - 24px)); display: flex; flex-direction: column; overflow: hidden; padding: 0; border-radius: var(--radius-sheet);`（继承 `.dialog.glass` 的 `--glass-l3-bg` / `--glass-l3-blur` / `--glass-l3-border`） |
| `.llm-dialog-body` 滚动条 | 复用方案甲 #9 细滑条：`padding: 14px var(--scroll-content-gutter) 14px 22px; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth; scrollbar-width: thin; scrollbar-color: color-mix(in srgb, var(--abyss-950) 28%, transparent) transparent;`；WebKit `width: var(--scroll-thumb-hover)`（3px）、thumb `var(--scroll-thumb)`（2px）、track `margin-block: var(--scroll-track-inset-y)`（8–12px）；`.llm-models-list` 与 `.llm-usage-list` 复用同一贴缘细滑条规则 |
| 内嵌玻璃分区 `.llm-section` | `background: color-mix(in srgb, var(--white-100) 50%, color-mix(in srgb, var(--creek-100) 16%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent); box-shadow: inset 0 1px 0 color-mix(in srgb, var(--white-100) 84%, transparent); border-radius: 18px; padding: 12px 14px;` |
| 底座切换胶囊 `.llm-profile-chip` | `position: relative; display: inline-flex; align-items: center; gap: 6px; min-height: 34px; padding: 0 11px; border-radius: var(--radius-capsule); font: 500 12.5px/1 var(--font-sans); color: var(--ink-2); background: color-mix(in srgb, var(--white-100) 54%, transparent); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent);`；`::after { content: ""; position: absolute; inset: -5px -2px; }` 确保触控热区 `≥44px` |
| 底座状态点 `.llm-profile-dot` | `width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0;`；已保存可对话（`data-configured="true"`）：`background: var(--creek-500); box-shadow: 0 0 0 2px color-mix(in srgb, var(--quote-dot-all) 28%, transparent);`；未配置（`data-configured="false"`）：`background: color-mix(in srgb, var(--ink-3) 52%, transparent);` |
| 底座选中态 `.llm-profile-chip[aria-pressed="true"]` | **方案甲 #7 无粗蓝实线**：`color: var(--creek-800); font-weight: 600; background: color-mix(in srgb, var(--white-100) 76%, color-mix(in srgb, var(--creek-100) 24%, transparent)); border-color: color-mix(in srgb, var(--white-100) 82%, transparent); box-shadow: inset 0 0 12px color-mix(in srgb, var(--creek-400) 18%, transparent), inset 0 1px 0 rgba(255, 255, 255, 0.82), 0 0 0 0.5px color-mix(in srgb, var(--white-100) 78%, transparent), 0 0 12px 1px color-mix(in srgb, var(--creek-500) 14%, transparent);` |
| 清除钥匙 `#llm-profile-clear` | 轻幽灵红彩椒字色：`color: var(--pepper-700); background: transparent; border: 0.5px solid color-mix(in srgb, var(--pepper-500) 24%, transparent); min-height: 30px; padding: 0 10px; font-size: 12px;` + 透明外扩热区 `≥44px`；hover 洗底 `color-mix(in srgb, var(--pepper-500) 10%, transparent)`；确认态（`data-confirm="true"`）洗底 `color-mix(in srgb, var(--pepper-500) 14%, var(--white-100))` 且字重 `600`（仍非实心重砖） |
| 常用模型选框 `#llm-models-picker` | `margin-top: 10px; padding: 10px 12px; border-radius: 14px; background: color-mix(in srgb, var(--white-100) 44%, color-mix(in srgb, var(--creek-50) 28%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 14%, transparent);`；搜索框 `#llm-model-search` 单层发丝槽（`appearance: none; min-height: 36px; border: 0.5px solid var(--tape-search-hairline); border-radius: var(--radius-capsule);`，focus 只提亮发丝至 `--tape-search-hairline-focus`，禁叠双蓝框）；`.llm-models-count` 用 `--quote-all-bg` / `--quote-all-border` / `--quote-all-ink`（`#0E7490`）`tabular-nums`；`.llm-models-list` 锁 **`max-height: 180px; overflow-y: auto; overflow-x: hidden;`** |
| 分流区 `#llm-routing-section` | `<summary class="llm-section-summary">` `min-height: var(--hit);`（44px）去掉原生三角标记并配 180ms 旋转 `.llm-chevron`；双列 `.llm-routing-grid` `grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;`；`.llm-field-hint` `font-size: 11.5px; line-height: 1.35; color: var(--color-muted-foreground);`；`#llm-route-auto` 行 `.llm-toggle-row` `min-height: var(--hit);`，关闭态 `#llm-routing-section[data-auto="false"] .llm-routing-grid { opacity: 0.68; }` |
| Token 用量区 `#llm-usage-section` | 分段切换 `.llm-usage-range` 沿用静默胶囊语法（不加滑动拇指，选中 `background: color-mix(in srgb, var(--creek-100) 78%, var(--white-100)); color: var(--creek-800); font-weight: 600;`）；`.llm-usage-row` 三列 `grid-template-columns: minmax(0, 1fr) auto auto; gap: 6px 12px;`；全部调用次数与 Token 数锁 `font-variant-numeric: tabular-nums; white-space: nowrap; flex-shrink: 0;` |
| 响应式与无障碍回退 | `≤900px`：`#llm-dialog .dialog { max-width: 100%; }`；`≤600px`：`.dialog-root { padding: 12px; }`、`.llm-config-grid` 与 `.llm-routing-grid` 均切单列、`.llm-model-option` 与 `.llm-profile-chip` 高度 `≥44px`；`@media (prefers-reduced-transparency: reduce)`：`.llm-section`、`#llm-models-picker`、`.llm-profile-chip`、`.llm-usage-summary`、`.llm-usage-range` 回退 `background: var(--color-surface); border-color: var(--color-border); box-shadow: none; backdrop-filter: none;`；`@media (prefers-reduced-motion: reduce)`：`.llm-dialog-body { scroll-behavior: auto; }`，所有折叠与选中瞬时完成 |

#### 19D. 交互状态流转

1. **打开弹窗（`openLlm()`）**：
   - 从顶栏钥匙点 `#llm-open` 或 `#pulse-model` 底部「管理模型与钥匙…」进入，同步拉取本机已保存底座配置、各底座已选常用模型、分流配置与 Token 用量统计。
   - `#llm-profiles-bar` 按各底座已保存且可对话状态点亮溪水蓝点或灰点，高亮当前激活底座；若当前为本地规则，5 枚远端胶囊均保持未选中且 `#llm-provider` 显示 `rules`。
   - `#llm-routing-section` 默认收起（`<details>` 无 `open`），摘要标签直观反映当前分流状态。
   - `#llm-usage-section` 默认选中「近 7 天」并渲染汇总与按模型明细；无记录时隐藏汇总条与列表，只显示空态句。
2. **点击 `#llm-profiles-bar` 底座胶囊**：
   - 同步更新 `#llm-provider` 值，自动回填该底座已保存的 `#llm-base`（未存则用预设默认地址）、`#llm-key` 占位尾号提示（清空明文输入值）、`#llm-model` 已存默认模型与 `#llm-models-picker` 已勾选清单。
   - 若该底座已保存钥匙，显示 `#llm-profile-clear` 并复位其二次确认态；未保存则隐藏 `#llm-profile-clear`。
   - 若用户手动改 `#llm-provider` 下拉，反向同步 `#llm-profiles-bar` 高亮态与 `#llm-profile-clear` 显隐。
3. **点击「清除钥匙」（`#llm-profile-clear`）**：
   - 两步轻确认（不叠二层弹窗）：首次点击变为「确认清除？」并置 `data-confirm="true"`（4 秒无操作或切换底座自动复位）；再次点击即清除当前底座已保存的钥匙与常用模型，将该底座胶囊点回落为浅灰点，隐藏 `#llm-profile-clear`，在 `#llm-note` 提示已清除，并同步刷新 `#pulse-model` 分组选项与分流下拉。
4. **点击「读取模型」（`#llm-fetch`）与常用模型勾选（`#llm-models-picker`）**：
   - 沿用 §18A 的 HTTP 状态码大白话提示（`401`/`403`、`402`、`404`、网络不可达）。
   - 读取成功后揭开 `#llm-models-picker`，渲染全部候选模型列表，回显已勾选常用模型并默认勾选当前 `#llm-model`。
   - 在 `#llm-model-search` 输入关键词实时按模型名/ID 大小写不敏感过滤（不影响已勾选状态）；无匹配项显示 `.llm-models-empty`。
   - 勾选/取消复选框立即更新 `#llm-models-count`（「已加入脉冲 N 个」），并同步更新 `#llm-route-fast` / `#llm-route-reasoning` 可选列表；保存后写入并立即刷新 `#pulse-model` 的 `<optgroup>` 分组。
5. **任务分流（`#llm-routing-section`）**：
   - `#llm-route-fast` 与 `#llm-route-reasoning` 均以「跟随当前模型」（`value=""`）打头，其后按底座 `<optgroup>` 列出已加入脉冲的常用模型；若某底座被清除钥匙导致原选分流模型失效，自动回落为「跟随当前模型」并在 `#llm-note` 轻声说明。
   - `#llm-route-auto` 默认勾选；取消勾选后子代理统一跟随当前对话模型。
6. **Token 用量切换（`#llm-usage-section`）**：
   - 点击「近 7 天」/「累计」切换按钮更新 `aria-pressed` 并原地重绘汇总条与按模型明细；当前周期无记录时隐藏汇总和列表，显示「还没有模型调用记录。」。
7. **保存与关闭（`#llm-save` / `#llm-cancel` / `Escape` / 遮罩）**：
   - 点击「保存」提交当前底座配置、常用模型勾选集合与任务分流配置，刷新 `#pulse-model` 分组下拉、悬停 `title` 与顶栏钥匙状态点；保存成功后 `#llm-key` 清空明文。
   - 所有操作均只读写本机模型配置，绝不打开主网、绝不下单、绝不改动停机与限额。

#### 19E. 简体中文文案清单（简单朴实、肯定句）

| 位置 | 锁定文案 |
| --- | --- |
| `#pulse-model` 管理项 | `管理模型与钥匙…` |
| `#pulse-model` 本地项 | `本地规则` |
| `#pulse-model` 悬停 `title`（含分流） | `当前 {底座 · 模型名}｜分流：{轻量 xxx · 推理 yyy}｜上下文容量 {n}% · {宽裕/偏紧/已满}；换模型不会打开主网` |
| `#pulse-model` 悬停 `title`（无自定义分流） | `当前 {底座 · 模型名 / 本地规则}｜上下文容量 {n}% · {宽裕/偏紧/已满}；偏紧时自动整理较早细节，换模型不会打开主网` |
| `#llm-dialog` 标题与副标题 | 标题：`模型接口`；副标题：`管理多底座钥匙、任务分流与本机调用量；钥匙只留在本机，不会打开主网。` |
| 分区 1 标题与清除钮 | 标题：`已保存底座`；按钮：`清除钥匙`（确认态：`确认清除？`）；已清除提示：`已清除 {底座名} 的本机钥匙。` |
| 底座胶囊读屏状态 | `{底座名} · 已配置` / `{底座名} · 未配置` |
| `#llm-key` 占位提示 | 已存钥匙：`已保存尾号 {尾号}，留空沿用`；未存钥匙：`填入 API Key，仅留在本机` |
| 分区 2 搜索与徽标 | 搜索占位：`搜索模型名…`；徽标：`已加入脉冲 {n} 个`；默认标签：`当前默认`；空筛：`没有找到匹配的模型。` |
| 分区 3 标题与摘要标签 | 标题：`任务分流与子代理模型`；摘要：`自动分流` / `已指定分流` / `已关闭自动分流` |
| `#llm-route-fast` 标签与说明 | 标签：`轻量 / 后台模型`；首项：`跟随当前模型`；说明：`上下文整理、网页抓取与页面核验` |
| `#llm-route-reasoning` 标签与说明 | 标签：`深度推理模型`；首项：`跟随当前模型`；说明：`深度投研核查与审阅审计` |
| `#llm-route-auto` 开关文案 | `脉冲按任务难易自动分配子代理模型` |
| 分区 4 标题、切换与列头 | 标题：`Token 用量`；切换：`近 7 天` / `累计`；汇总标签：`调用次数` / `总 Token` / `输入 / 输出`；列头：`模型` / `调用` / `总 Token` |
| 分区 4 无数据空态与脚注 | 空态：`还没有模型调用记录。`；脚注：`仅记录本机模型调用统计，不涉及主网或真实资金。` |
| 边界与术语自检 | 沿用 `docs/NAMING.md` 朴实中文口径，杜绝行业黑话；界面里的 RSI 只指相对强弱指标，外环一律写全称「递归自我改进」；保留现有星球与品牌图标；不出现开主网或下单按钮 |

---

### 20. 脉冲安全 Markdown、全池批量初筛与斯普特尼克原生 VWAP 覆盖率交接（**已定稿 · 2026-12-26**）

本节给前端开发者落地 [`src/pulsar/api/static/index.html`](file:///Users/xavigo4bright/Projects/pulsar/src/pulsar/api/static/index.html) 的 A + B + C 三项联合升级。严格延续方案甲日光溪水浅色液态玻璃（L3 / L2 轻透质感），只复用 `:root` 既有语义 token，绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线选中边框；不改星球与品牌图标；不改交易逻辑、晋升数学、停机限额或主网开关，主网保持关闭，LLM 不下单，三条资产线分账不混仓。

#### 20A. 模块 A：脉冲回复安全 Markdown 渲染（`.bot` 气泡升级）

- **渲染边界与安全规则**：
  - 仅脉冲回复气泡 `.bot` 使用安全 Markdown 容器 `.bot-md`；用户输入气泡 `.user` 严格保持纯文本 `<pre>` 不做 Markdown 解析。
  - 前端解析器走纯转义白名单渲染：所有原始 HTML 标签按纯文本转义；链接仅允许 `http://` / `https://` 且强制 `target="_blank" rel="noopener noreferrer"`，其余协议（如 `javascript:` / `data:`）降级为纯文本。
  - 流式或持久化回放历史会话时，统一复用同一安全渲染函数，确保刷新后排版与实时输出完全一致。
- **DOM 结构与 CSS 类名**：

| 选择器 / 元素 | 位置与用途 | 关键视觉参数与 Token 映射 |
| --- | --- | --- |
| `.bot-model-tag` | 置于 `.tool` 之后、`.bot-md` 之前；仅在存在模型标识（如 `Gemini · gemini-4-hydrogen` / `data.model` 非 `rules`）时渲染 | `font: 500 12px/1.3 var(--font-sans); color: var(--color-muted-foreground); margin: 0 0 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;` |
| `.bot-md` | 取代 `.bot` 内原有 `<pre>`，承载正文与结构化排版 | `font: 400 15px/1.55 var(--font-sans); color: var(--color-foreground); overflow-wrap: break-word; min-width: 0;`；首子元素 `margin-top: 0`，末子元素 `margin-bottom: 0` |
| `.bot-md p` | 正文段落 | `margin: 0 0 8px;`（末段 `0`） |
| `.bot-md h1, .bot-md h2` | 一/二级标题（克制字号） | `font-size: 16px; font-weight: 700; line-height: 1.35; color: var(--ink); margin: 12px 0 6px;` |
| `.bot-md h3` | 三级标题 | `font-size: 15px; font-weight: 600; line-height: 1.35; color: var(--ink); margin: 10px 0 4px;` |
| `.bot-md h4` | 四级标题 | `font-size: 14px; font-weight: 600; line-height: 1.35; color: var(--creek-800); margin: 8px 0 4px;` |
| `.bot-md ul, .bot-md ol` | 无序 / 有序列表 | `margin: 0 0 8px; padding-left: 1.35em;`；`li { line-height: 1.5; }`；`li + li { margin-top: 3px; }` |
| `.bot-md hr` | 淡发丝分割线 | `border: 0; border-top: 0.5px solid color-mix(in srgb, var(--creek-700) 18%, transparent); margin: 10px 0;` |
| `.bot-md strong` | 行内加粗 | `font-weight: 600; color: var(--ink);` |
| `.bot-md :not(pre) > code` | 行内代码微胶囊（短公式、指标名） | `font: 500 12.5px/1.35 var(--font-mono); color: var(--creek-800); background: color-mix(in srgb, var(--creek-100) 46%, var(--white-100)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent); border-radius: 6px; padding: 1px 5px; overflow-wrap: anywhere;` |
| `pre.bot-code` | 围栏代码块（多行 Alpha DSL 公式槽，绝非暗黑终端） | `margin: 8px 0; padding: 10px 12px; border-radius: 12px; background: color-mix(in srgb, var(--white-100) 48%, color-mix(in srgb, var(--creek-50) 36%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent); overflow-x: auto; overflow-y: hidden; font: 400 12.5px/1.5 var(--font-mono); color: var(--abyss-950); white-space: pre;`（复用 2px 贴缘细滑条） |
| `.bot-table-wrap` | GFM 表格内嵌 L2 轻玻璃外框 | `margin: 8px 0; border-radius: 14px; background: color-mix(in srgb, var(--white-100) 54%, color-mix(in srgb, var(--creek-50) 24%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.78); overflow-x: auto; overflow-y: hidden; -webkit-overflow-scrolling: touch;`（横向滑条高度 `var(--scroll-thumb)` 2px / hover `var(--scroll-thumb-hover)` 3px，透明轨道） |
| `table.bot-table` | GFM 表格主体 | `width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1;` |
| `table.bot-table thead th` | 轻透溪水表头 | `background: color-mix(in srgb, var(--creek-100) 42%, color-mix(in srgb, var(--white-100) 56%, transparent)); color: var(--creek-800); font: 600 12px/1.35 var(--font-sans); padding: 8px 10px; text-align: left; white-space: nowrap; border-bottom: 0.5px solid color-mix(in srgb, var(--creek-700) 18%, transparent);` |
| `table.bot-table tbody td` | 数据单元格 | `font: 400 13px/1.45 var(--font-sans); color: var(--color-foreground); padding: 7px 10px; border-bottom: 0.5px solid color-mix(in srgb, var(--creek-700) 10%, transparent); vertical-align: middle;`（末行 `border-bottom: 0`）；`tbody tr:hover` 轻洗底 `color-mix(in srgb, var(--creek-100) 22%, transparent)` |
| `.bot-table .is-left` / `.is-center` / `.is-right` / `.is-num` | GFM 对齐与数值防折行 | 按表头分隔符 `:---` / `:---:` / `---:` 施加对齐；纯数值、百分比与带正负号单元格挂 `.is-num`（`white-space: nowrap; word-break: keep-all; font-variant-numeric: tabular-nums;`） |

- **模型标签抽取规则**：当后端或会话记录的回复首行为模型标签（例如 `Gemini · gemini-4-hydrogen\n...`）或 `data.model` 非 `rules` 时，剥离为独立 `.bot-model-tag` 文本，正文不再重复显示该行。
- **降级与无障碍**：
  - `@media (prefers-reduced-transparency: reduce)`：`.bot-table-wrap`、`table.bot-table thead th`、`pre.bot-code`、`.bot-md :not(pre) > code` 均退回 `background: var(--color-surface); border-color: var(--color-border); box-shadow: none; backdrop-filter: none;`（表头可用 `var(--creek-50)` 轻区分）。
  - `@media (prefers-reduced-motion: reduce)`：关闭行 hover 过渡与平滑滚动（`scroll-behavior: auto`）。

#### 20B. 模块 B：全池单标的批量初筛结构化结果卡（`#fact-universe-screen`）

- **挂载与盒子约束**：加入既有 L3 轻玻璃只读科研事实卡家族（与 `#fact-cross-sectional`、`#fact-rolling-ml` 共用盒子样式：`width: min(100%, 560px); display: flex; flex-direction: column; gap: 8px; padding: 16px 18px; border-radius: 20px;`），并同步纳入 `@media (prefers-reduced-transparency: reduce)` 实色回退列表与 `prefers-reduced-motion` 瞬时呈现。`TOOL_ZH` 为对应工具键映射中文标签「**全池单标的初筛**」。
- **DOM 钩子与组件结构**：

| DOM ID / 类名 | 内容与展示规则 |
| --- | --- |
| `#fact-universe-screen`（`.fact-card.glass[data-kind="universe-screen"]`） | 结构化结果卡外框，纯只读，不含下单或开主网按钮 |
| `.fact-head` → `.fact-head-main` → `.fact-kicker` | 固定眉题：**「全池单标的初筛」** |
| `.screen-scope-tag` | 复用 `.ml-family-tag` 同源轻玻璃胶囊（`11px/600`、`--creek-800`、`tabular-nums; white-space: nowrap`）；示例：**`美股 · 分层抽样 15 只`**、**`美股 · 全池 525 只`**、**`BTC 现货 · 全池 12 只`** |
| `.screen-vwap-tag` | VWAP 口径轻胶囊（颜色 + 文字双写，返回 `vwap_mode` 时展示）：`.is-native`（溪水青绿 `--quote-all-*`）写 **`原生 VWAP`**；`.is-mixed`（温和琥珀 `--quote-partial-*`）写 **`部分原生 VWAP`**；`.is-approx`（淡灰中性）写 **`典型价近似`** |
| `.fact-verdict-pill` | 右侧结论胶囊（颜色 + 文字双写）：通过/亮眼 `.is-pass`（如 `胜过现任 46.7%` 或 `初筛达标`）、偏弱默认暖琥珀（`整体偏弱`）、失败 `.is-danger`（`初筛未成`） |
| `.screen-formula-line`（可选） | 若返回初筛表达式，单行紧凑展示公式简称（`12px/500 var(--font-mono)`，`color: var(--creek-800)`，`overflow-wrap: anywhere`） |
| `.fact-dl.fact-grid.screen-kpi-grid` | 4 项紧凑 KPI（桌面 `repeat(4, minmax(0, 1fr))`，`≤520px` 自动 `repeat(2, minmax(0, 1fr))`；全部 `tabular-nums; white-space: nowrap;`，缺失写 `—`）：① `测试标的数` · ② `正夏普占比` · ③ `夏普中位数` · ④ `胜过现任占比` |
| `.screen-top-wrap > table.screen-top-table` | 内嵌轻透圆角框（`border-radius: 12px`、0.5px 发丝边、横向细滑条）。表头 4 列：`标的`（左对齐）、`夏普`、`净回报`、`最大回撤`（右对齐）。每行标的格 `.screen-sym-cell` 显示完整代码 + `.screen-origin-tag`：关注股挂 `.is-watch` 写 **`关注`**（极淡溪水青 `--quote-all-bg` / `--quote-all-ink`），非关注全池股挂 `.is-pool` 写 **`全池`**（淡灰青底 / `--ink-2`）。数值格用 `tabular-nums; white-space: nowrap;` 并以 `--color-pnl-up` / `--color-pnl-down` 与 `+/−` 双写。无有效代表标的时显示 `.fact-verdict-line.is-fail` 诚实提示，不编造假数据 |
| `.fact-note` | 固定底部边界提示：**「仅离线沙箱验证，不下单、不开主网。」** |

#### 20C. 模块 C：斯普特尼克「原生 VWAP 覆盖率」只读胶囊（`.dw-vwap-pill`）

- **挂载位置**：斯普特尼克 `#sputnik-archive` → `#dw-coverage`（「本机研究档覆盖」）中三条资产线 `<section class="dw-sleeve">` 内，紧邻 `<dl class="dw-def">`（「已有」「覆盖到」）正下方。保持原有 `#dw-covered-*` 与 `#dw-last-*` 结构不变；**严禁新增「一键补齐 VWAP」或「拉取全量 VWAP」等易误触大按钮**（增量拉取自动落盘 + CLI 按需补齐 + 脉冲通过工具自行核对、刷新与纠偏）。
- **DOM ID 与三态视觉契约**：

| DOM ID / 类名 | 触发条件与属性 | 视觉 Token | 锁定文案 |
| --- | --- | --- | --- |
| `#dw-vwap-crypto_spot` / `#dw-vwap-us_equity` / `#dw-vwap-us_future`（统一类 `.dw-vwap-pill`） | `data-vwap-state="full"`（`ratio >= 1`） | `color: var(--quote-all-ink); background: var(--quote-all-bg); border: 0.5px solid var(--quote-all-border);`（溪水青绿轻胶囊） | **`原生 VWAP 100%`** |
| 同上 | `data-vwap-state="partial"`（`0 < ratio < 1`） | `color: var(--quote-partial-ink); background: var(--quote-partial-bg); border: 0.5px solid var(--quote-partial-border);`（温和琥珀轻胶囊） | **`原生 VWAP {pct}% · 其余近似`**（`0 < ratio < 0.005` 时写 `原生 VWAP <1% · 其余近似`，避免误显示 `0%`） |
| 同上 | `data-vwap-state="none"`（`ratio === 0` 且 `covered_n > 0`） | `color: var(--color-muted-foreground); background: color-mix(in srgb, var(--white-100) 54%, color-mix(in srgb, var(--creek-100) 20%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent);`（淡灰轻胶囊） | **`VWAP 近似回退`** |
| 同上 | `data-vwap-state="unknown"`（无档案或字段缺失） | 同淡灰轻胶囊 | **`原生 VWAP —`** |

- **通用样式与回退**：
  - `.dw-vwap-pill`：`display: inline-flex; align-items: center; width: fit-content; max-width: 100%; margin: 6px 0 0; min-height: 24px; padding: 2px 9px; border-radius: var(--radius-capsule); font: 600 11.5px/1.3 var(--font-sans); font-variant-numeric: tabular-nums; white-space: nowrap;`。
  - `title` 附可读覆盖明细（例如：`原生 VWAP 已覆盖 {native_n}/{covered_n} 只；增量拉取自动落盘，旧档案可用 CLI 按需补齐`）。
  - `@media (prefers-reduced-transparency: reduce)`：`.dw-vwap-pill` 加入实色回退列表（`background: var(--color-surface); border-color: var(--color-border); box-shadow: none;`，保留 `full` 的 `--quote-all-ink` 与 `partial` 的 `--quote-partial-ink` 语义字色）。

#### 20D. 本轮边界与术语自检

- 遵循 `docs/NAMING.md` 朴实中文口径，杜绝行业黑话；界面里的 RSI 只指相对强弱指标，外环一律写全称「递归自我改进」。
- 保持方案甲日光溪水浅色液态玻璃，绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线选中边框。
- 不改动既有星球与品牌图标；不修改 `src/` 或 `tests/`；主网保持关闭，LLM 不下单，三条资产线分账不混仓。

