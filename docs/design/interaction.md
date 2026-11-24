# Pulsar 交互规范

源：`design-system/pulsar/MASTER.md`。实现：`src/pulsar/api/static/index.html`。不改交易 / 停机限额 / 晋升逻辑。

用户文案一律简体中文。协议键（`crypto_spot`、`factor_id`）保持英文。模式名在控件上同时出现一次：**脉冲 Pulse** / **自转 Spinning**。

---

## 信息架构

两个模式，一个产品。默认 **脉冲**。玻璃分段控件切换。没有深层导航，不需要面包屑。

```
脉冲 Pulse（默认，整页即代理）
┌ 玻璃顶栏一行：Pulsar · 脉冲 Pulse | 自转 Spinning
│  其下一枚玻璃簇：状态图标 + $ | ¥（两模式都在。无「非投资建议」）
│  （无副文案、无芯片、输入无占位。状态图标不可点）
├ 左上覆盖层 #pulse-sessions（不是第二仪表盘）：#pulse-session-new 新对话
│     有历史才出现「历史」；展开才列出，并出现 #pulse-session-search 搜标题/摘要。空脉冲仍居中 composer，轨道不挤布局
├ kill/error banner（条件，role=alert）
└ 代理表面（唯一信息面）
   ├ 空：中心淡溪水光斑（问候球，不是小行星）+ 问候 + 居中玻璃输入
│     composer 上一行安静 chrome：溪水玻璃胶囊 #pulse-model（Grok/DeepSeek/兼容/本地规则）+ #pulse-context 溪水描边圆环（role=meter，只读）+ #pulse-self-improve「唤醒递归自我改进」+ #pulse-quote-stream「实时行情」
│     唤醒靠右（margin-left: auto），实时行情紧贴唤醒右侧。唤醒是整台代理一轮（默认 mode=global），不是一颗小行星。换模型、读容量、唤醒或订实时行情都不会打开主网。实时行情只订关注名单、写短缓存，不是准许流、不弹对话框。圆环不是按钮、不是设置页、不是 RSI 轨道。不要第二仪表盘。
   │     调教不是 composer 模块：从对话里的正向经验和调试过程摘取，自动进系统提示。没有钉住 / 退役 / 种类筛。
   │     仅当 overview.asteroids 有项：光斑下静默一排等大小行星卡（点选对准）
   │     数组空 / 缺字段：什么都不加
   └ 有对话：线程（回复 + 线程内事实卡）
      └ 底部停靠玻璃输入
         ├ 若已对准：一枚可取消的「对准 {name}」标记（不是建议芯片）
         └ 输入 + 发送
            等待时：#send 换成旋转脉冲星；旁边出现溪水 ghost「中止」
            线程：details.thinking#thinking-row（小脉冲星 + 「思考」 + chevron，默认折叠）

自转 Spinning（传统应用画布，模块均为草案）
┌ 同一套：顶栏一行（品牌 · 模式）+ 其下状态图标与 $ | ¥
│  （固定层，用 --chrome-offset 把第一列完整让出，禁止挡住标题）
├ kill/error banner
└ 板块（可整页滚动）
   ├ 小行星（等大卡；点开展开为大卡：假设 / 策略 / 回测 / 挖掘 / 复盘）
   ├ 因子挖掘与自迭代（行默认折叠；#self-improve-status 一行阶段：尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看。不是新模块，点开对话框）
   ├ 个人资产纵览（可含「分账合计 · 仅展示」）
   ├ 行情 #mod-tape（Apple Stocks：市场条 BTC/SPY/QQQ/MES · 关注行 · 热点；三条资产线分列，永不合成交易数字）
   ├ 模拟实盘与复盘自进化（点开展开；两个沙箱：第一只拉真K线，第二才买卖实测）
   └ 小 Pulse 窗 → 展开即回到脉冲（共享元素变形；#pulse-context 缩小圆环，不拆成模块卡）
```

| 表面 | 负责 | 禁止 |
| --- | --- | --- |
| 脉冲 | 研究、解释未晋升、停机和限额、说明书、对准一颗小行星说话；所有事实进线程 | 仪表盘、表、资产线列、模块网格、打开主网、把问候光斑当策略对象、把递归自我改进画成一颗小行星 |
| 自转 | 小行星审视（含回测）、分资产线行情、RSI 读数、模拟实盘、资产、草案模块 | 下单票、把分账合计当交易数字、把递归自我改进缩写成 RSI、把 “sleeve” 写进中文、把三线合成一份组合、在审视层放 Grok Bot |

主网双开关只存在于环境变量与重启。界面只**显示** `live_enabled`。

模式记忆：`localStorage["pulsar.ui.mode"]` = `pulse` | `spinning`。查询参数 `?mode=pulse|spinning` 优先于本地记忆。若 `/v1/ui` 或 `overview.ui.modes` 缺失，前端写死这两个模式。

币种记忆：`localStorage["pulsar.ui.currency"]` = `USD` | `CNY`，默认 USD。脉冲与自转都在顶栏下方的玻璃簇里切换。汇率读 `overview.fx.usd_cny`；缺失时仍切符号，用带「汇率待接」标注的草稿汇率（总览字段优先，最后才是 `7.2`）。

小行星对准：`localStorage["pulsar.ui.asteroid"]` = 真实 `id`（不以 `draft:` 开头）。查询参数 `?asteroid=` 在自转打开审视层；在脉冲只用于对准。草案行星不写入。

玻璃不是设置：无 `pulsar.ui.glass`，无浓/淡开关。永远浓玻璃，并尊重 `prefers-reduced-transparency`。

---

## 角色与工具（界面映射）

与 `docs/agent-spec.md` 对齐。聊天可路由到：

| 用户说法 | 工具 | 脉冲反馈 | 自转 |
| --- | --- | --- | --- |
| 开始研究 | `start_research` | 忙碌 → 回复 + 线程内事实卡 | 刷新因子 / 模拟实盘草案 |
| 为什么没晋升 / 未过门 | `why_not_promoted` | 回复拒绝原因（按资产线分组） | 因子模块标「拒绝」+ 文字 |
| 风控 / 限额 | `risk_status` | 回复 kill + 账本摘要 | pills 保持诚实 |
| 停机 | `kill` | **先确认对话框**，再 POST `/v1/chat` | 同左 |
| 模拟成交 | `paper_trade` | 聊天里没有下单席。赢过现在最好的之后才进第二沙箱买卖实测。 | 两个沙箱：第一只拉真K线，第二才模拟买卖。模块仍无下单席 |
| 递归自我改进 / 说明书 | `start_improve` / `harness_status` | 全称出现在回复里；一键唤醒走 `#self-improve-dialog`，报备整台代理一轮，准许后才开工 | 因子模块 `#self-improve-status`；无数据则「尚无阶段」 |
| 实时行情 | `start_quote_stream` / `stop_quote_stream` / `quote_stream_status` | 工具保留。composer `#pulse-quote-stream` 点一下开关，不弹对话框。研究路径不许自己打开订阅 | 自转隐藏这颗键。行情模块仍只读关注名单 |
| 总览 / 其他 | `overview` | 文本总览说清：主网/停机、本机账本、冻住对照根数、实时订阅开没开、盈透纸面和主网都还没开权。不在脉冲画三列，不自己打开订阅 | 板块用 overview 字段 |
| 小行星 / 策略包 | `list_asteroids` / `get_asteroid` | 空态点等大卡对准；下一句带「关于小行星「name」」 | 点卡展开为大卡审视层 |
| 确认小行星进回测/晋升 | `list_pending_asteroids` / `confirm_asteroids` | **只走脉冲对话**；成功 / 已满 / 还差确认见 §10。不弹对话框，不必逐个点开小行星 | 本轮无棋盘改动；确认不依赖审视层按钮 |
| 组建上限 / 调高上限 | `assembly_limits_status` / `propose_assembly_limit` / `grant_assembly_limit` | 报备 → 人说准许 → 生效；撞上限短答可行动。外环与代理不得擅自抬高 | 本轮无上限设置页、无棋盘角标 |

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
  → 线程出现 details.thinking#thinking-row（默认无 open）
       summary：小 .pulse-spin + 「思考」 + Cursor 式 chevron，命中 ≥44px
       .thinking-body：muted 散文，white-space: pre-wrap；不是 JSON，不是工具 ol
       等待中可点开/收起；父级把 thought 文本追加进 .thinking-body
  → #send-abort「中止」出现（溪水 ghost，命中 ≥44px）。胡椒只留给停机 / LIVE 开，中止不是杀
  → POST /v1/chat Accept: text/event-stream；AbortController 可中止
  → 去掉 is-thinking；父级把同一 details.thinking 挪到 .bot 顶部并保持折叠
  → 机器人气泡：思考折叠 + 答案 + 事实卡。折叠样式在 .bot 内同样成立
  → 刷新 overview：只更新 pills；脉冲仍无网格
失败：机器人气泡展示错误；横幅 role=alert「确认 pulsar serve 后刷新」
中止：卸掉思考行，不假装已回复；发送键回到「发送」
改：点用户泡「改」→ 中止进行中的回复、删掉该泡及其后内容、原文回到输入框，可重发
```

`prefers-reduced-motion`：束不转，脉冲星静帧仍在，「思考」仍可点。`prefers-reduced-transparency`：composer 玻璃与等待中的 #thinking-row 变实色。

### 2. 解释未晋升

```
用户：「为什么没晋升」或点芯片
  → 路由 why_not_promoted
  → 回复列出 factor_id + sleeve_id + reason
  → 自转因子模块：rejected 用胡椒色 + 文字「拒绝」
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

一颗 **小行星** = 一套命名策略（假设 + 策略 + 挖掘 + 复盘）。不是 Pulse 问候光斑。卡片上的星球是圆形裁切的真实照片，同一 `id` 永远同一张。脉冲排与自转带共用 **同一固定卡面**。资产线只在右上角标（BTC / 美股 K 线 / 期货远期），卡面不写市场词。标题一行横向滚，不用省略号。种子名去掉资产线后缀。

**种子**行星仍是 1:1 因子，不能改自己的因子。**组合**行星（`ast_mix_*`，`mix: true`）是网格上另开的一颗卡，不是把三条资产线并成一本仓（D007）。组合卡可在状态芯片旁放一枚安静的「组合」胶囊，不得挤破 140×168。

```
脉冲空态，overview.asteroids 有项
  → 问候球下出现一排等大小行星卡（与自转同宽同高）
  → 点选：aria-pressed，写入 pulsar.ui.asteroid，焦点回输入
  → 再点同一颗：取消对准
  → 发送时 message 保持原句，另附 asteroid_id。不要把「小行星」写进正文（会抢走风控等路由）
  → 数组空或字段缺失：不画这一排

自转
  → 有 asteroids[]：固定网格等大卡（种子 + 同资产线组合卡，若有）
  → 缺失或 []：三颗草案卡（未命名 · 角标仍分三条资产线），点开仍是空的五节
  → 点卡：该卡高亮（is-open / 焦点环），审视层以展开大卡出现
       同一张行星照片，更大，凸面更强（投影、边缘光、高光）。卡片本身保持高亮
       假设 → 策略 → 回测 → 挖掘 → 复盘
       策略（#sec-strategy；草案整节隐藏）：
         风格：两键分段「保守 / 激进」（#asteroid-style，data-style=conservative|aggressive）
         止损 % / 止盈 %：表格数字输入（#asteroid-stop / #asteroid-take）
         同资产线目录因子：.leg-chip 多选；种子的本因子勾选且禁用
         「组成新行星」（#asteroid-compose）：种子可见；组合行星与草案隐藏
         `#asteroid-formulas`：每条勾选的腿先标「公式」再标「Python」。公式是可还原的数学（Wilder RSI + 信号），表格/脉冲用一行 `rule`。Python 分三份可复制策略：聚宽 `initialize`/`handle_data`、Ptrade `initialize`/`handle_data`+`set_universe`、迅投 QMT `#coding:gbk` + `init`/`handlebar`。信号核是 `compute_signal`，无 import、不依赖本仓库。复制后改 `SECURITY`。走步仍走内核，不 exec 这段文字。
         说明（#asteroid-strategy-note）：风格与止盈止损只改这一本仓，不打开主网，不跨资产线
       回测（#sec-backtest）：审视层里的一份走步报告，不是第二套应用、不是 Bloomberg 格网、不加玻璃卡。QuantJourney 式诚实标注，不改晋升 / 风控 / 主网，不扩 RSI 族
         空态：[data-body]「还没有回测。先选风格和区间，点回测。每个因子同一窗口独立走步。公式 / Python 在上面策略节。不会打开主网，也不打到模拟实盘总账。」空态隐藏 `#backtest-packet` / `#backtest-months` / `#backtest-folds` / 盘源徽章
         顶栏 `.backtest-kicker-end`：盘源徽章 `#backtest-tape-badge`（合成带文案「合成」）· ghost `#backtest-packet`「下载走步包」（有填好的报告才揭开，下载 JSON）· 草案
         元信息 #backtest-meta：保留现有行（标的 · 资产线 · **风格** · **止损/止盈** · 区间 · 窗口起止 · K · 盘源真K线/TWS/合成 · 费率 · 起始净值 · 年化 · 范围）。合成必须写「合成」，不得扮成真盘。把「样本外」改成「时段留出」（末段约 1/5，同一套冻结核）。再加两行成交时钟（有报告即显示，文案冻结）：
           回测成交 → 信号后下一根收盘
           纸面成交 → 第二沙箱：信号后下一根开盘，含滑点与佣金
         图例 .backtest-legend：这颗（实线溪水）· 现任冠军（虚线河石；种子仍是 RSI(14) 时写 RSI(14)）· 买入持有（细溪水/河石）· 现金（发丝线，权益=1.0）。这颗 = **净**权益。禁止第五条毛收益曲线
         图 [data-chart] 约 200px：四条净序列 + 可选单位线；其下 .backtest-axis 起止时间。`aria-label`「回测净权益，对照 {现任冠军}、买入持有和现金」
         统计 #backtest-stats：紧凑定义格，不是模块网格。先写 毛收益 / 净收益 / 费用拖累（带 +/−），再写现有 盈亏比 / 胜率 / 均赢 / 均亏 / 换手 / 持仓暴露 / 切片胜出 / 时段留出 vs 现任冠军
         `#backtest-months`：新块（DOM 在 stats 之后、folds 之前）。`.backtest-month-grid` 里一排 `.backtest-month` 胶囊。Caption/kicker「净收益·按月」。正 `.is-up` 溪水、负 `.is-down` 灯笼椒、零 `.is-zero` muted；格内必须有带符号的数字。不是彭博日历。无 `monthly_net` 则整块 hidden
         `#backtest-folds`：kicker「全样本切片诊断」（禁止「走步折叠」/「走步折叠 Sharpe」，那会读成每折重拟合的样本外）。Caption「同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。」折格仍可写 折 / 窗口 / 这颗 / 现任冠军 / 根数
         `#backtest-factors`：每个因子同一风格、同一窗口独立走步（公式一行 + 收益/Sharpe）。Python 只在策略节 `#asteroid-formulas`。Caption 写明风格和日子。不是组合盈亏
         同列 #backtest-universe：同资产线其它标的独立行（标的 收益 Sharpe 回撤 盘源）。Caption「同资产线独立走步，不是组合盈亏。」D007：不跨资产线合成
         成交 #backtest-trades：方向 · 开/平 · 价 · 持有根数 · 盈亏%。未平仓标「未平」。空：「这段没有成交。」
         `#backtest-style` 保守/激进与策略节同步。`#backtest-presets` 含 1个月 / 3个月 / 6个月 / 全部 / 自选（自选按下时日期生效）。点近六个月是同一套走步切出这一段看，不是假装世界从六个月前才开始；相对强弱用这段之前的 K 线算。美股按整股。`#backtest-span-hint` 写 ISO 起止。按钮 #asteroid-backtest「回测」紧挨日期，≥44px。POST 带当前纸上的 style / 止盈止损 / window，不必先保存。不 POST /v1/research，不打开主网，不打到模拟实盘总账
       空节保留标题 +「草案」，不编造成交、不合成盈亏、不发明价格
       复盘可写「合成盘口」vs「真K线」，缺字段走空态
       真实 id：可改名称与假设（PATCH /v1/asteroids/{id}）；保存（#asteroid-save）一并写入风格 / 止盈止损；组合行星还可改 factor_ids。策略页不再放挖掘按钮，也不改成「重新对照」。对照现在最好的那一匹走脉冲唤醒或说「开始研究」。挖掘节仍展示已有记录（miningCopy 口径不变）。复盘写这一颗的模拟实盘对照（现金、持仓用同一套 `.book-table`：买卖标记、完整标的、美股整数股、成本 / 现价 / 盈亏；冻住后买卖同样只留买卖标记），由服务自行跟着研究日线/小时线推进。不打开主网。审视层不放 Grok Bot，也不再画 `#asteroid-grokbot`。递归自我改进是整台代理一轮，不挂在这一颗上
  → Esc / 关闭 / 点遮罩：回到等大网格
  → prefers-reduced-motion：无放大动画、无透视旋转；策略簇不加额外动效；凸面静帧仍在
```

**审视层底栏（卡片底，不盖仓）**

`.sheet-dialog.asteroid-expanded` 是竖排 flex：`.asteroid-sheet-body` 中间滚动，`#asteroid-actions` 贴在对话框底部（卡片底栏）。两键随审视层走，是卡片的一部分，不是盖在仓表上的 sticky 条。

```
打开真实小行星
  → 对话框 overflow:hidden；滚动只发生在 .asteroid-sheet-body
  → #asteroid-actions 在 flex 底，position:static，不 sticky、不罩行
  → 滚动区自己滚到底；仓表最后一行完整可见，不被底栏挡住
  → 草案行星：#asteroid-actions[hidden]，底栏不占位
钉到脉冲 / 保存
  → 两颗 ghost 胶囊：min-height / height = --hit 44px，padding 0 12px（--sheet-action-pad-x），gap 8px（--sheet-action-gap）
  → 都有 1px 边（ghost 用描边色），所以看起来一样大
  → 不要第三颗「针对挖掘」，也不要改成「重新对照」
  → 底栏右对齐、紧凑；发丝顶边即可。不要一条不透明宽工具条
点按 ≥ 44px。不打开主网。
```

**仓表对齐（复盘 + 冻住小面板）**

「冻住时带着的仓」「现在持仓」「冻住之后的买卖」包在同一个 `.book-stack` 里，共用 `--book-cols`：买卖 / 标的 / 股数 / 金额三列。能 subgrid 就让几张表走同一组轨道。不要每张表自己 `max-content`。

- 一颗小行星已经是一条资产线：仓表、成交表每行只留 `.side-mark` 买/卖。不要再贴 `.asteroid-badge`（美股角标也是向上折线，会看成两个箭头）。
- 标的完整可见，禁止省略号裁代码。
- 股数列宽按「n 股」锁定（`--book-qty` 4em）。「少于 1 股」只许在格内折行，不许把整列撑歪。碎股以后由开发者挤掉；布局先别被长文案撑碎。
- 行高 ≥44px。窄了外层横向滚，不裁 SPY / GOOGL。

### 5. 明确不做的流程

- 从 UI 打开 LIVE。`#self-improve-live` 不是开主网控件。
- 自转一键下单。第一沙箱不画下单席；第二沙箱只复盘已经记下的模拟成交。
- 把两个沙箱合成一份可交易总账。
- 把三条资产线的权益加总成可交易数字。
- 在脉冲显示模块网格。
- 把递归自我改进缩写成 RSI。
- 从唤醒对话框 POST `/v1/research`。
- 在 composer 里做调教管理面板（钉住 / 退役 / 种类筛）。`#pulse-memory` / `#pulse-memory-filters` / `#pulse-memory-list` / `#pulse-memory-note` 不是必须钩子，不要加回。
- 把 `#pulse-context` 画成 RSI 轨道、灯笼椒饼图、OLED 底，或拆成自转模块卡。容量圆是必须钩子，只读。
- 为实时行情弹对话框。订阅不是准许流；点 `#pulse-quote-stream` 一下就开关。
- 在 chips 里再加一颗「开始订阅」。对话工具仍可说「开始订阅」，界面不另做芯片。
- 把实时行情开关放到小行星底栏，或做成第二颗发送、第二仪表盘。
- 研究 / 对照 / 续日线去调 `#pulse-quote-stream`。这颗键只订关注名单、写短缓存，不会改研究档案，不会打开主网。

### 6. 唤醒递归自我改进（整台代理一轮）

一键唤醒是 composer chrome，不是第二仪表盘。自转只显示一行阶段。递归自我改进对着**整台代理**，不是一颗小行星。默认报备 `mode: "global"`。点唤醒仍是先 POST 报备，再等人准许开工。

```
用户点 #pulse-self-improve「唤醒递归自我改进」，或点自转 #self-improve-status
  → 打开 #self-improve-dialog（浓玻璃 + 泡沫遮罩，同停机对话框材料）
  → 派发 pulsar:self-improve-open（detail.mode === "global"，detail.live === false）
  → 若已有已报备 / 进行中 / 刚完成的阶段：GET 现有；否则 POST /v1/self-improve { mode: "global" }
  → 人在对话框里：
       滚动区先报价再权限：#self-improve-quote（时间、轮次、token、预估赛马、预估回测）· #self-improve-scope-list。清单 / 进度 / 简报排在后面。
       控制页脚（始终看得见，不是设置页）：
         开定时：#self-improve-schedule 开关「按间隔报备」+ #self-improve-interval 下拉 1 小时 / 6 小时 / 24 小时 / 7 天（值 3600 / 21600 / 86400 / 604800）
         没勾 #self-improve-standing：到点只报备，等人点准许开工
         勾了「已授权范围内定时开工」：到点可在人已收权限内自己跑一轮；仍不打开主网，不改停机和限额
         待人准许的新公式 / 新马列在 #self-improve-horses。模型不能自己准许。
         点 #self-improve-grant「准许开工」
       中途介入：#self-improve-pause 暂停定时；#self-improve-stop 停这一轮
       知情：#self-improve-informed「看简报」一直能打开 #self-improve-briefing
  → 冻结核文案固定：永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。
  → #self-improve-live 保持未勾选且 disabled。文案：主网成交 · 不会被外环自己打开
  → 取消 / Esc / 点遮罩：关闭，不开工
  → 准许开工 #self-improve-grant：派发 pulsar:self-improve-grant（detail.live === false，mode === "global"）
       再 POST /v1/self-improve/{id}/start。不 POST /v1/research，不改 live_enabled
  → 阶段结束后内核揭开 #self-improve-briefing，或 clone #self-improve-briefing-card 进线程
       阶段简报 · 是否达成（模拟收益 / 对照现在最好的 / 说明书去留）· 缺口
       界面里的 RSI 只指相对强弱指标。缺口写明缺什么，不编造舆情或真金。
       若这一轮是定时跑完的：状态行写「有简报未看」，直到人点 #self-improve-informed
自转
  → #self-improve-status 一行，可点开对话框
  → data-stage="" | proposed | running | done | scheduled | paused | unread
  → 中文：尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看
  → 一行只说最要紧的：进行中 → 已报备 → 有简报未看 → 定时已暂停 → 定时已开 → 本阶段完成 → 尚无阶段
  → 默认「递归自我改进 · 尚无阶段」。不是新模块。
```

### 7. 实时行情开关（脉冲 composer）

`#pulse-quote-stream` 是唤醒的玻璃同伴胶囊，不是第二颗发送，不是仪表盘，不是准许流。自转 `display: none`，与唤醒一样只留在脉冲。研究 / 对照 / 续日线不调这颗键。

```
用户点 #pulse-quote-stream
  → 未订：可见「实时行情」，aria-pressed=false
  → 已订：可见「已订阅」，aria-pressed=true，凹面按下，字 600 + creek-700，不用灯笼椒、不用活盘绿
  → 忙碌：订阅中… / 断开中…，同一套凹面，不另加进度条
  → POST /v1/quote-stream/start 或 /stop；状态 GET /v1/quote-stream 的 running
  → 不弹对话框，不 POST /v1/research，不打开主网
  → title / aria-label 固定：只订关注名单，写入短缓存，不会改研究档案，不会打开主网
唤醒仍 margin-left: auto 靠右；订阅键紧贴唤醒右侧，同一套 inset 高光 / creek-700 / 13px 600 / --hit 44px
Tab：唤醒之后是实时行情
减少透明：与 #pulse-self-improve 一起变实色
```

### 8. 上下文容量圆（脉冲 composer）

`#pulse-context` 是必须钩子。坐在 `#pulse-model` 与 `#pulse-self-improve` 之间。不是第二仪表盘，不是 RSI 轨道，不是按钮。

```
overview.context 或聊天 result.context {used, budget, pressure, pressure_zh}
  → paintPulseContext
  → --pulse-context-pct = used/budget（0–100）
  → data-pressure = ok | tight | full
  → aria-label / aria-valuetext = 「上下文容量 12% · 宽裕」
  → title 固定「偏紧会让出较早工具结果，不会打开主网。」
缺字段：保持 0% · 宽裕，不编造预算
Tab：模型 →（跳过容量圆 tabindex=-1）→ 唤醒 → 实时行情
自转小窗：圆环缩到 16px，命中仍 44px，不拆成模块卡
减少动态：不转圈。减少透明：描边变实色，不填灯笼椒 / OLED
```

### 9. 模拟实盘两个沙箱（自转模块）

模块 `.mod-paper`「模拟实盘与复盘自进化」。点 `.paper-summary` 展开 `#paper-body`。监控不是下单席。不打开主网。聊天里没有真实下单席。

两条分开写，不要合成一份总账：

1. **第一沙箱**：币安公开 K 线 / 盈透 TWS。只拉真 K 线，不在这里下单。
2. **第二沙箱**：赢过现在最好的之后才进。策略冻住之后，新落下的真 K 线是第二段样本。代理只在这里买卖实测。完全模拟实盘：延迟（信号后下一根成交）、滑点、佣金。不打开主网。

`.module-note` 固定写这两个沙箱，加上「回滚研究说明书不会回滚已经记下的成交」。

```
有 overview.sandbox
  → 摘要：第一只拉K线 · 第二实测 n 笔 · 冻住 n · 待下一根 n · 第二段样本 n 根 · 未开主网
       有字段才写数字，不编造
  → 展开：
       第一沙箱 · 只拉真K线（sandbox.first 有附注才追加，不替换固定句）
       第二沙箱 · 冻住后的新真K线才买卖实测
       冻住名单 sandbox.freezes[]：每条可展开小面板，看手头现金/权益、冻住时带着的仓、现在持仓、冻住之后的买卖（空则写还没有冻住的策略）。持仓与冻住时带着的仓、审视层复盘共用 `.book-stack` + `.book-table`：买卖图标 · **完整标的**（禁止省略号裁成 S...）· **股数**（自己的列，不塞进标的）· 成本 · 现价 / 成交价 · 盈亏 / 佣金 / 时间。不要每行再贴资产线角标。美股优先行上 `shares`，没有则把 `quantity` 四舍五入成整数，单位「股」；绝对值 < 0.5 的碎股写「少于 1 股」，只在股数列内折行，不撑列宽。行高 ≥44px。溪水底，不是黑底终端。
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

**本轮无界面改动。** 不在等大卡上加「未确认」角标、不在底栏加「确认进回测」、不做上限仪表。未确认名单只在脉冲对话里用 `list_pending_asteroids` 说清楚。若以后要棋盘可见态，另开一轮：安静状态芯片「未确认」（溪水 muted，不是灯笼椒），与现有「模拟实盘 / 拒绝 / 候选」同一行，仍不强迫点开才能确认。

---

## 状态

顶栏玻璃卡只有一行：Pulsar，和脉冲 / 自转开关。不再写「非投资建议」。主网、停机、券商与盘口是三个图标，和 $ / ¥ 坐在顶栏正下方的同一枚玻璃簇里，脉冲和自转都显示。图标不是按钮：不能开主网，也不能停机。安静态用溪水深色，主网开启和已停机用灯笼椒。文字只留在 `aria-label` 和 `title`。滑块用略带回弹的阻尼曲线；`prefers-reduced-motion` 时不滑动。未选中的字比选中的淡一档，仍是同一深色。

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
| 脉冲线程 | 问候在淡溪水光斑下，不是假气泡。无副文案、无芯片、输入无占位。左上只有 44px「新对话」 | 直接打字 |
| 脉冲小行星排 | `asteroids` 空或缺失则不出现 | 有项才可点选对准（等大卡） |
| 脉冲历史 | 无过去会话则不出现「历史」。展开后可搜标题 / 摘要 | 新对话后才会列出 |
| 脉冲容量圆 | 缺 context：0% · 宽裕，安静细环 | 内核写入 used/budget；偏紧只加深描边 |
| 行情热点 | 缺涨跌幅：热点未到。缺涨跌幅时不编造 | — |
| 自转小行星 | 接口未到：三颗等大草案卡，点开五节皆草案（策略整节隐藏） | 点开展开大卡；有数据后替换草案 |
| 因子模块 | 还没有目录研究循环。回到脉冲，问「开始研究」。 | 「去脉冲」切模式 |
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
- 线程 `details.thinking#thinking-row.is-thinking`：summary 可见「思考」，默认折叠。`.thinking-body` 收散文，不收 JSON。
- 刷新 overview 每 8s，不打断正在输入。

### 玻璃（不是用户设置）

永远浓玻璃（`--glass-tint`）。无界面开关、不写 `pulsar.ui.glass`。`prefers-reduced-transparency: reduce` 时强制不透明表面，忽略模糊。`prefers-reduced-motion: reduce` 关闭变形与呼吸。

### 因子行 / 市场卡展开

- 因子默认折叠：名称、资产线、一枚状态芯片（模拟实盘 / 拒绝 / 候选）。RSI 参数、门控原因、长 id 只在展开后出现。
- 点行展开/收起。展开态只留在内存（`Set`），不写 localStorage。
- 行情 `#mod-tape` 取代三列市场卡。`#tape-markets` 是 BTC / SPY / QQQ / MES 市场条（每枚标资产线，不是合成指数）。`#tape-watchlist` 是关注行：名称 · 迷你走势 · 最新价 · 涨跌%。`#tape-movers` 是分资产线热点；缺涨跌幅走空态，不编造。模拟实盘模块仍点开展开。
- `watchlists` / `replay` 缺失时用 BTCUSDT、SPY/QQQ、MES 占位，并标 **默认关注**，不是假券商数据。
- 命中区 ≥ 44px。顶栏不得挡住第一列标题或第一行。

---

## 桌面与 ~900px

| | ≥901px | ≤900px |
| --- | --- | --- |
| 脉冲 | 整视口代理；空态居中；有消息后线程滚、输入停靠 | 同结构；composer 全宽；触控 ≥ 44px |
| 自转 | 顶栏玻璃 + 板块：因子\|资产 / 三资产线 / 模拟实盘\|小 Pulse | 单列堆叠；小 Pulse 粘底 |
| 资产线 | 三列并排，互不共用数字 | 纵向堆叠 crypto → equity → future |
| 模式控件 | 顶栏一行胶囊，两项都看得见 | 仍一行，不把品牌挤到第二行 |
| 币种 | 顶栏下玻璃簇 $ ↔ ¥，≥44px | 同左，与状态图标同一簇 |
| 375px | 允许纵向滚 | 禁止横向溢出 |

不要做 iPhone 状态栏 / Home Indicator。不要把 `html/body` 锁死到无法显示停靠输入：脉冲下代理表面占满剩余视口，线程内部滚动。**自转必须整页可滚动**：禁止 `overflow: hidden` 裁掉「模拟实盘与复盘自进化」。固定顶栏用 spacer + `--chrome-offset` 让出第一列，不要靠缩小字号。

---

## 无障碍

- 焦点顺序 = 视觉顺序。脉冲：新对话 →（有历史）历史 → 搜对话 → 模式 → 币种 → 模型 → 容量圆（`#pulse-context`，`tabindex="-1"`，Tab 跳过）→ 唤醒递归自我改进 → 实时行情 →（空态小行星图标）→ 线程（含「改」/「思考」summary）→ 输入 → 发送 →（思考时）中止。跳过调教管理面板（界面没有这块）。自转：模式 → 币种 → 小行星卡 → 模块（行情行、可展开行）→ 小 Pulse。状态图标不进 Tab。容量圆只读，不进 Tab。唤醒钮和实时行情在自转 `display: none`，不进 Tab。搜对话只在 `#pulse-sessions` 展开时进 Tab。
- 小行星按钮是原生 `button`。脉冲选中用 `aria-pressed`；自转展开用 `aria-expanded`。审视层 `role="dialog"`，Esc / 关闭 / 遮罩退出。角标装饰 `aria-hidden`；市场名只在 `aria-label`。策略风格是两键 `aria-pressed` 分段；止损 / 止盈有可见 label；`.leg-chip` 用原生 checkbox（视觉隐藏、命中整颗胶囊）。组合芯片装饰 `aria-hidden`，卡 `aria-label` 含「组合」。`#backtest-packet` 有报告才进 Tab（文案「下载走步包」，命中 ≥44px）。`#backtest-months` 格内写带符号的净收益，颜色不是唯一通道；月格不进 Tab。
- 固定顶栏不得挡住焦点（WCAG 2.2 Focus Not Obscured）：`scroll-padding-top` 与 spacer 同步 `--chrome-offset`。审视层底栏同样不得挡住焦点：`#asteroid-actions` 贴在卡片底，不 sticky 盖在仓行上。
- 分段按钮：`aria-pressed` 匹配可见选中态。Composer chrome 是 `#pulse-model` + `#pulse-context` + `#pulse-self-improve` + `#pulse-quote-stream`。容量圆 `role="meter"`，不是按钮，不要 `aria-pressed`。实时行情用 `aria-pressed` 表示已订。不要为调教再加一层种类钮。
- 装饰光斑 / 色点：`aria-hidden="true"`。
- 停机对话框：`role="alertdialog"`，Esc / 取消关闭，破坏性靠右。
- 递归自我改进对话框：`role="dialog"`，Esc / 取消 / 遮罩关闭。准许开工靠右，溪水填充，不是灯笼椒。`#self-improve-live` disabled，不进 Tab。定时开关 / 间隔 / 已授权范围内开工 / 暂停 / 停这一轮 / 看简报命中 ≥44px。焦点顺序：标题 → 看简报 → 清单与报价 → 权限 → 定时条 → 待准许名单 → 暂停 / 停这一轮 → 取消 → 准许开工。
- RSI：轨道旁必须有「RSI(周期) 值 · 超卖/中性/超买」文本。
- `prefers-reduced-motion` / `prefers-reduced-transparency` 必须有 CSS 分支。减少动态：脉冲星静帧仍在，束不转，「思考」仍可展开；`#pulse-context` 不要转圈。减少透明：`#thinking-row` 与 composer 玻璃、`#pulse-model` / `#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-session-search` 变实色；`#pulse-context` 圆环变实色描边，不填灯笼椒底。
- `.send-pulsar` / `.pulse-spin` 装饰 `aria-hidden`。忙碌态用 `aria-busy`。可见标签是「思考」（原生 `details/summary` 宣布展开/折叠）。
- 命中区 ≥ 44px。焦点环 2px 偏移，对比 ≥ 3:1。

---

## 文案清单（界面）

| 位置 | 文案 |
| --- | --- |
| 模式 | 脉冲 Pulse / 自转 Spinning |
| 品牌 | Pulsar（一行，顶栏无免责声明） |
| 问候 | 有事直接问 Pulsar（无副文案、无芯片、输入无占位） |
| 小行星模块 | 小行星 · 一颗小行星是一套命名策略：假设、策略、挖掘、复盘 |
| 审视五节 | 假设 / 策略 / 回测 / 挖掘 / 复盘（空则「草案」；草案隐藏策略节） |
| 策略风格 | 保守 / 激进 |
| 止盈止损 | 止损 % / 止盈 % |
| 因子腿 | 同资产线目录因子 |
| 组成新行星 | 组成新行星（种子可见；组合行星与草案隐藏） |
| 组合卡 | 组合（安静芯片，与状态芯片同一行） |
| 对准 | 对准 {name}（可取消） |
| 芯片 | 隐藏。不在脉冲出现 |
| 发送 | 发送（等待时换成脉冲星，不用「发送中…」/「思考中」） |
| 中止 | 中止（溪水 ghost，不是停机） |
| 改 | 改（用户气泡，改完重发） |
| 思考 | 思考（details.thinking 默认折叠；点开看模型思路散文） |
| 展开 | 展开到脉冲 Pulse |
| 币种 | 脉冲与自转：顶栏下玻璃簇 $ / ¥ |
| 资产线 | BTC 现货 / 美股 / 美股期货（下挂 `crypto_spot` 等 id，muted） |
| 因子模块 | 因子挖掘与自迭代 · 目录因子 · 外环是递归自我改进 |
| 模拟实盘模块 | 模拟实盘与复盘自进化 · 两个沙箱：第一只拉真K线，第二才买卖实测 · 回滚说明书 ≠ 回滚成交 |
| 第一沙箱 | 币安公开 K 线 / 盈透 TWS · 只拉真 K 线，不在这里下单 |
| 第二沙箱 | 冻住后的新真 K 线 · 延迟（信号后下一根成交）· 滑点 · 佣金 · 不打开主网 |
| 模拟实盘摘要（有 `sandbox`） | 第一只拉K线 · 第二实测 n 笔 · 冻住 n · 第二段样本 n 根 · 未开主网 |
| 模拟实盘摘要（缺 `sandbox`） | 成交 n 笔 · 持仓 n · 三条资产线分账 |
| 模拟实盘空态（有 `sandbox`） | 还没有第二沙箱成交。赢过现在最好的之后才冻住策略，在新落下的真 K 线上买卖实测。聊天里没有下单席。 |
| 模拟实盘空态（缺 `sandbox`） | 还没有模拟成交。赢过现在最好的之后会自动记入，不从这里下单。 |
| 市场模块 | 行情（关注 · 市场条 · 热点；三条资产线分列） |
| 回测 | 回测 · 对照现任冠军、买入持有和现金 |
| 回测空态 | 还没有回测。先选风格和区间，点回测。每个因子同一窗口独立走步。公式 / Python 在上面策略节。不会打开主网，也不打到模拟实盘总账。 |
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
| 模型 | Grok / DeepSeek / 兼容 / 本地规则（换模型不会打开主网） |
| 上下文容量 | `#pulse-context` aria-label「上下文容量 12% · 宽裕」（pressure_zh：宽裕 / 偏紧 / 已满） |
| 容量说明 | 偏紧会让出较早工具结果，不会打开主网。 |
| 唤醒 | 唤醒递归自我改进 |
| 唤醒说明 | 这一轮对着整台代理。先看资源和权限，准许后才开工。不是针对一颗小行星。 |
| 实时行情 | 未订「实时行情」；已订「已订阅」 |
| 实时行情忙碌 | 订阅中… / 断开中… |
| 实时行情说明 | 只订关注名单，写入短缓存，不会改研究档案，不会打开主网 |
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
| 自转外环行 | 递归自我改进 · 尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看 |
| 资产模块 | 个人资产纵览 |
| 分账合计 | 分账合计 · 仅展示，不是交易数字 |
| 状态芯片 | 模拟实盘 / 拒绝 / 候选 |
| 账本模式 | paper/sim → 模拟实盘；testnet → 模拟实盘（测试网作次要） |
| RSI 脚注 | 本页 RSI 仅指相对强弱指标。 |
| 停机确认 | 停机将拒绝后续下单。这是审计事件，可复位，但不能从对话打开主网。确认停机？ |
| 待分资产线 | 晋升行缺少资产线，不能并入任一列。 |
| 默认关注 | 默认关注（占位，不是券商数据） |
| 草案 | 草案 |
| 审视动作 | 钉到脉冲 · 保存 |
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

禁止用户可见文案：过门、真宇宙、风控、gauntlet、把递归自我改进写成 RSI、sleeve（中文里写资产线）、开启主网、稳赚。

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
| `overview.asteroids[]` | `{id,name,default_name,hypothesis_locked,sleeve_id,factor_id,factor_ids,style,stop_loss_pct,take_profit_pct,mix,state,hypothesis,mining_next}`。脉冲空态画等大卡排；自转画等大卡网格。`default_name` 用于判断是否剥掉资产线后缀。`mix: true` 的 `ast_mix_*` 是另开的组合卡，不是跨资产线合仓 |
| `GET /v1/asteroids/{id}` | `{ok, asteroid, promotion, evaluations, mining, last_backtest, sandbox}`。`asteroid.default_name` 与 `asteroid.mining` 同步下发。审视层：假设 ← hypothesis；策略 ← `style` / `stop_loss_pct` / `take_profit_pct` / `factor_ids` / `mix`；回测 ← `last_backtest.metrics`（见下表）；挖掘 ← `mining.narrative`（若有）否则 evidence/promotion 与对照现任冠军；复盘 ← `sandbox` 这一颗的模拟实盘对照（现金、持仓、冻住后买卖）。缺则草案（策略整节隐藏）。总览仍可剥掉曲线 |
| `PATCH /v1/asteroids/{id}` | `{name, hypothesis, style, stop_loss_pct, take_profit_pct}` 保存；组合行星可带 `factor_ids`。草案行星不调用 |
| `POST /v1/asteroids` | 种子上「组成新行星」：同资产线至少两个目录因子。成功打开新的 `ast_mix_*` 卡 |
| `POST /v1/research {asteroid_id}` | 脉冲研究入口（唤醒 / 说「开始研究」），不是小行星底栏。策略页不再放挖掘按钮。旧进程若不收 body，脉冲仍说「开始研究」 |
| `POST /v1/chat {message, asteroid_id?}` | 脉冲对准后附带 id，**不改写原文**（避免「小行星」抢走停机路由）。`start_research` 已用该 id 钉对；其它工具仍忽略 |

**展示字段：** `overview.asteroids[].default_name` 判断种子名并剥掉资产线后缀。`GET /v1/asteroids/{id}` 的 `mining.narrative` 填挖掘节；尚无挖掘记录时回退 evidence/promotion，空态指向脉冲唤醒 / 「开始研究」。复盘读这一颗的 `sandbox`（冻住后的模拟实盘），不把挖掘对照现任冠军写进复盘。`hypothesis_locked` 总览和详情都有。聊天 `asteroid_id` 已附带。缺失不编造券商盘口。界面不再画 Grok Bot。

聊天 POST `/v1/chat` `{message, asteroid_id?}` 返回 `{tool, reply, data, trace?}`，也可 SSE：`thought` 文本追加进 `.thinking-body`，`tool` 写成句子（如「调用 …」）而不是列表。脉冲用 `tool`+`data` 画线程内事实卡。调教从对话正向经验和调试过程摘取，自动进系统提示；界面不渲染列表，也不提供钉住 / 退役。若仍下发 `memory` 展示字段则忽略，不要铺进 composer。不要把原始 JSON 铺进气泡。不要提供从聊天打开 LIVE 的字段或按钮。

父级待加的展示字段（不改晋升数学）：

| 字段 | 用途 |
| --- | --- |
| `overview.self_improve.schedule` | `{enabled,paused,interval_seconds,interval_zh,standing,standing_scopes,unseen_briefing,pending_horses_n,note}`。形状见 `schedule_public` |
| `overview.self_improve.pending_horses[]` | `{id,label,kind,source,status:"proposed"}`。只列待人准许的新公式 / 新马 |
| `POST /v1/self-improve` | 界面已改发 `{mode:"global"}`。Python 已收 global，默认值仍可 thrifty，界面不再发 thrifty |
| `POST /v1/self-improve/schedule` | `{enabled,paused,interval_seconds,standing}`。界面会 POST；404 时只留本地态 + 事件 |
| `POST /v1/self-improve/{id}/stop` | 停这一轮。库里已有 `cancel_requested` |
| `POST /v1/self-improve/informed` | 人已看简报，清掉 `unseen_briefing` |
| `overview.llm.provider` | `#pulse-model` 当前底座 grok/deepseek/compatible/rules |
| `GET /v1/quote-stream` · `POST /v1/quote-stream/start` · `POST /v1/quote-stream/stop` | `#pulse-quote-stream` 读 `running`。只订关注名单，写短缓存。404 时保持未订，不编造活盘 |
| `overview.quote_stream` | `{running, cache_last}`。总览文本用：开没开、短缓存续到哪。缺字段当没打开、短缓存为空。读总览不得打开订阅 |
| `overview.context` / 聊天 `result.context` | `{used,budget,pressure,pressure_zh}` → `#pulse-context`。`pressure` = `ok`/`tight`/`full`；`pressure_zh` = 宽裕/偏紧/已满。缺字段保持 0% · 宽裕，不编造预算 |
| 调教（内核摘取） | 从对话正向经验和调试过程进系统提示。不要接 `#pulse-memory*`。`#pulse-session-search` 仍搜标题 / 摘要 |
| `evaluations[].metrics.equity_curve` | 回测「这颗」曲线。只在 `GET /v1/asteroids/{id}` 下发即可，总览可继续剥掉 |
| `evaluations[].metrics.baseline_equity_curve` | 回测 RSI(14) 对照。缺则只画这颗 |
| `last_backtest.metrics` | 审视层回测报告。钩子与字段见下 |
| `watchlists[].symbols[].change_pct` / `.spark` | 行情行涨跌%与迷你走势。缺则「—」/空 spark，不编造 |
| `overview.sandbox` | `{first, second, freezes[], pending_n, second_sample_n}`。自转 `#paper-body` 已接。缺对象则退回旧摘要/旧空态，不编造两个沙箱的数字 |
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

**回测报告钩子**（`#sec-backtest`；JS 填值，不改晋升数学、不停机和限额、不打开主网、不扩 RSI 族。合成写「合成」。权益曲线永远是净权益。）

| 钩子 | 填 | 字段 |
| --- | --- | --- |
| `#backtest-tape-badge` | 文案「合成」；非合成则 hidden | `tape === "synthetic"`。禁止「合成盘口」 |
| `#backtest-packet` | ghost 按钮「下载走步包」，≥44px，坐在 `.backtest-kicker-end`、徽章右侧 | 有填好的报告才去掉 `hidden`。点击下载 JSON（`last_backtest` + 下列展示字段）。文件名 `pulsar-walk-{asteroid_id}.json`。禁止夹带模拟实盘成交或 live 开关 |
| `#backtest-meta` | `<div><dt>…</dt><dd>…</dd></div>` | **保留现有行**：`symbol` 标的；`sleeve_id`→BTC 现货/美股/美股期货；`style` 风格；`stop_loss_pct`/`take_profit_pct` 止损 / 止盈；区间；`first_ts`/`last_ts`/`calendar_days` 窗口；`timeframe` **1h K** + `bar_count` **N根**；`tape` 真K线/TWS/合成；`fee_bps` 费率；`initial_nav` 起始净值；`sharpe_basis` 年化；范围「未开主网 · 非模拟实盘成交」。**改名**：原「样本外」dt 改为「时段留出」，值仍用 `oos_window` / `holdout_window` / `oos_first_ts`–`oos_last_ts`（末段约 1/5，同一冻结核）。**追加两行（有报告即写，文案冻结）**：回测成交 → 信号后下一根收盘（`fill_clock.backtest`=`next_bar_close`）；纸面成交 → 第二沙箱：信号后下一根开盘，含滑点与佣金（`fill_clock.paper`=`next_bar_open_plus_costs`）。缺字段仍显示冻结中文 |
| `.backtest-legend` | 有曲线则揭 hidden | 这颗 / 现任冠军（`benchmarks.incumbent.label`，种子仍是 RSI(14) 时写 RSI(14)） / 买入持有 / 现金。线型不靠颜色单独区分。这颗 = 净权益 |
| `[data-chart]` | SVG `.backtest-chart` ~200px | **净** `equity_curve` `.curve-self`；`baseline_equity_curve` `.curve-base`；`buy_hold_curve` `.curve-hold`；`cash_curve` `.curve-cash`；单位 1.0 `.curve-unity`。禁止第五条毛曲线。`aria-label`「回测净权益，对照 {现任冠军}、买入持有和现金」 |
| `.backtest-axis` | 起 — 止 | `first_ts` — `last_ts` |
| `#backtest-stats` | 四列定义格（~900px 两列） | **先写** `gross_return` 毛收益；`net_return`（缺则 `total_return`）净收益；`fee_drag` 费用拖累。**再写现有** `profit_factor` 盈亏比；`win_rate` 胜率；`avg_win` 均赢；`avg_loss` 均亏；`turnover` 换手；`exposure` 持仓暴露；`fold_wins`/`folds` **切片胜出**；`test_sharpe`/`baseline_test_sharpe` **时段留出 vs 现任冠军**。带 +/−，不只靠颜色。禁止 dt「收益」同时冒充毛和净 |
| `#backtest-folds` | kicker + 折片或表；无折则 hidden | kicker **全样本切片诊断**（禁止「走步折叠」）。Caption **同一套规则切三段连续窗口；折初预热已剔除；折间隔离 1 根；不是每折重拟合。** `fold_rows[]`：`fold` `first_ts` `last_ts` `sharpe` `baseline_sharpe` `bars` `beat_incumbent`。协议：`fold_kind`=`slice_diagnostics`；`fold_warmup_purged`=`true`；`fold_embargo_bars`=`1`。键名可留 `walk_forward_*`，界面不写「走步折叠」 |
| `#backtest-months` | kicker/caption「净收益·按月」+ `.backtest-month-grid`；无数据 hidden | `monthly_net[]`：`{year, month, net_return}`。单元格 `.backtest-month` + `.is-up` / `.is-down` / `.is-zero`。格内写 +/− 百分数。不是日历热力图。缺数组则整块 hidden，不编造 0 |
| `#backtest-universe` | 同行，非表盘 | `universe[]`：`symbol` `total_return` `sharpe` `max_drawdown` `tape`。Caption「同资产线独立走步，不是组合盈亏。」仅同 `sleeve_id`。`primary` 可加粗本册。不要买入持有/平仓列 |
| `#backtest-trades` | 紧凑列表 | `trade_list[]`：`side` 多/空；开/平价 `entry`/`exit`；`bars_held` 持有根数；`pnl_pct` 盈亏%。`open: true` 标 **未平**。空列表：「这段没有成交。」 |
| `#asteroid-backtest` | 按钮文案「回测」 | 草案隐藏。忙碌「回测中…」。不 POST `/v1/research` |

空态字符串（`[data-body]` 与 `fillSheetSection` emptyCopy 应对齐）：还没有回测。先选风格和区间，点回测。每个因子同一窗口独立走步。公式 / Python 在上面策略节。不会打开主网，也不打到模拟实盘总账。

父级待加的回测展示字段（不改晋升数学）：

| 字段 | 用途 |
| --- | --- |
| `fill_clock.{backtest,paper}` | 成交时钟。值 `next_bar_close` / `next_bar_open_plus_costs`。界面用冻结中文，不直接打印键名 |
| `gross_return` / `net_return` / `fee_drag` | 毛 / 净 / 费用拖累。`equity_curve` 必须是净 |
| `fold_kind` / `fold_warmup_purged` / `fold_embargo_bars` | 切片诚实。界面 caption 已写死三段 + 预热剔除 + 隔离 1 根 |
| `holdout_kind` | 建议 `period_holdout`。界面只写「时段留出」 |
| `monthly_net[]` | `{year, month, net_return}` |
| 走步包 JSON | 把当前填好的 `last_backtest`（含上列字段）序列化下载。不要新开主网接口 |

CSS 钩子（实现必须保留）：`html.is-thinking`、`#composer.is-thinking`、`#send .send-label` / `.send-pulsar`、`#send-abort`（思考时清掉 `hidden`）、`details.thinking#thinking-row`、`details.thinking > summary`、`.thinking .pulse-spin`、`.thinking-label`、`.thinking-body`、`.thinking-tool`、`.thinking.is-thinking`、`.bot > .thinking`、`button.msg-edit`、`#pulse-sessions`、`#pulse-session-new`、`#pulse-session-search`、`#pulse-model`、`#pulse-context`、`#pulse-self-improve`、`#pulse-quote-stream`、`#self-improve-dialog`、`#self-improve-inventory`、`#self-improve-abilities`、`#self-improve-sources`、`#self-improve-tools`、`#self-improve-gaps`、`#self-improve-quote`、`#self-improve-time`、`#self-improve-rounds`、`#self-improve-tokens`、`#self-improve-research-est`、`#self-improve-backtest-est`、`#self-improve-scope-list`、`#self-improve-gates`、`#self-improve-live`、`#self-improve-briefing`、`#self-improve-briefing-reached`、`#self-improve-briefing-sim`、`#self-improve-briefing-rsi`、`#self-improve-briefing-keep`、`#self-improve-briefing-gaps`、`#self-improve-grant`、`#self-improve-cancel`、`#self-improve-status`、`#self-improve-briefing-card`、`#self-improve-schedule`、`#self-improve-interval`、`#self-improve-standing`、`#self-improve-pause`、`#self-improve-stop`、`#self-improve-horses`、`#self-improve-informed`、`#sec-strategy`、`#sec-backtest`、`#backtest-meta`、`#backtest-stats`、`#backtest-folds`、`#backtest-months`、`#backtest-packet`、`#backtest-tape-badge`、`.backtest-kicker-end`、`#backtest-universe`、`#backtest-trades`、`.backtest-legend`、`#sec-backtest [data-chart]`、`.backtest-axis`、`#asteroid-backtest`、`#asteroid-strategy-note`、`#asteroid-style`、`#asteroid-stop`、`#asteroid-take`、`#asteroid-legs`、`#asteroid-compose`、`#asteroid-save`、`.asteroid-sheet-body`、`#asteroid-actions`、`.book-stack`、`.book-table`、`#mod-tape`、`#tape-watchlist`、`#tape-markets`、`#tape-movers`、`.mod-paper`、`#paper-body`、`.paper-summary`、`.paper-detail`、`.sandbox-block`。不要画 `#asteroid-grokbot`。回复后父级 `takeThinkingDetails()` 把同一 `details.thinking` 移进 `.bot` 顶部并保持折叠；勿卸掉 summary。

**递归自我改进钩子**（内核填值。不要改晋升数学，不要 POST `/v1/research`，不要勾选 `#self-improve-live`。）

| 钩子 | 填 | 字段 / 事件 |
| --- | --- | --- |
| `#pulse-context` | `role="meter"` 只读圆；`--pulse-context-pct`、`data-pressure`、`aria-label`「上下文容量 n% · {pressure_zh}」 | `overview.context` 与聊天 `result.context`：`used`/`budget`/`pressure`/`pressure_zh`。`tabindex="-1"`。title 固定「偏紧会让出较早工具结果，不会打开主网。」不是按钮，不打开主网，不是 RSI |
| `#pulse-self-improve` | 文案固定「唤醒递归自我改进」 | 点击已打开对话框并派发 `pulsar:self-improve-open`（`detail.mode === "global"`，`detail.live === false`） |
| `#pulse-quote-stream` | 未订「实时行情」；已订 `aria-pressed=true`「已订阅」；忙碌「订阅中…」/「断开中…」 | 点一下开关，不弹对话框。GET `/v1/quote-stream`；POST `/v1/quote-stream/start` 与 `/stop`。读 `running`。不 POST `/v1/research`，不打开主网。研究 / 对照 / 续日线不调这颗键。自转 `display: none` |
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
| `#self-improve-status` | `textContent` + `data-stage` | `""` / `proposed` / `running` / `done` / `scheduled` / `paused` / `unread`。中文：尚无阶段 / 已报备 / 进行中 / 本阶段完成 / 定时已开 / 定时已暂停 / 有简报未看 |
| `#self-improve-schedule` | 开关「按间隔报备」 | `self_improve.schedule.enabled`。派发 `pulsar:self-improve-schedule`。缺字段保持关 |
| `#self-improve-interval` | 下拉 1 小时 / 6 小时 / 24 小时 / 7 天 | `schedule.interval_seconds` = 3600 / 21600 / 86400 / 604800。默认 24 小时 |
| `#self-improve-standing` | 勾选「已授权范围内定时开工」 | `schedule.standing`。勾选后到点可在已收权限内跑一轮；仍不打开主网、不改停机和限额 |
| `#self-improve-pause` | 暂停定时 | 派发 `pulsar:self-improve-pause`。`schedule.paused`。定时关着时 disabled |
| `#self-improve-stop` | 停这一轮 | 派发 `pulsar:self-improve-stop`。进行中才可点。不是取消对话框 |
| `#self-improve-horses` | 待人准许的新公式 / 新马 | `self_improve.pending_horses[]` 或 `catalog_horses` 里 `proposed`。模型不能自己准许。缺则空态句 |
| `#self-improve-informed` | 「看简报」 | 揭开 `#self-improve-briefing`，派发 `pulsar:self-improve-informed`。定时跑完后清掉「有简报未看」 |
