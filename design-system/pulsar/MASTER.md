# Design System Master File

> **LOGIC:** When building a specific page, first check `design-system/pulsar/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file.
> If not, strictly follow the rules below.

---

**Project:** Pulsar
**Generated:** 2026-10-22
**Refined:** 2026-12-26 A+B+C 联合升级（**已定稿 · 2026-12-26**：① **模块 A 脉冲回复安全 Markdown 渲染**：`.bot` 正文升级为 `.bot-md`（用户输入 `.user` 保持纯文本 `<pre>` 不解析），首行模型标识抽离为 `.bot-model-tag`（12px 柔和次色、单行轻排、下距 6px），支持克制标题层级（`h1`–`h4`）、GFM 表格（`.bot-table-wrap > table.bot-table`，14px 圆角 L2 轻玻璃框 + 0.5px 溪水发丝边 + 轻透表头 `--creek-800` 12px/600 + 单元格 13px `tabular-nums` + 左右中对齐与数值不换行 + 贴缘 2px 横滑条）、列表、0.5px 分割线、行内加粗、`code` 淡溪水微胶囊、`<pre class="bot-code">` 轻透公式槽，完整兼容 `prefers-reduced-transparency` 与 `prefers-reduced-motion`；② **模块 B 全池单标的批量初筛结构化结果卡 `#fact-universe-screen`**：沿用 `min(100%, 560px)` `.fact-card.glass` 规范，含「全池单标的初筛」顶栏、资产线/抽样口径徽标 `.screen-scope-tag` 与 VWAP 口径标签 `.screen-vwap-tag`（`原生 VWAP` / `部分原生 VWAP` / `典型价近似`）、4 项紧凑 KPI（测试标的数、正夏普占比、夏普中位数、胜过现任占比）、代表标的预览表（`.screen-top-wrap > table.screen-top-table`，标注「关注」/「全池」）与固定边界提示「仅离线沙箱验证，不下单、不开主网。」；③ **模块 C 斯普特尼克「原生 VWAP 覆盖率」只读胶囊**：`#dw-coverage` 三条资产线各增只读 `.dw-vwap-pill`（`#dw-vwap-crypto_spot` / `#dw-vwap-us_equity` / `#dw-vwap-us_future`），三态诚实展示 100% 溪水青绿「原生 VWAP 100%」、部分覆盖暖琥珀「原生 VWAP {n}% · 其余近似」、0% 淡灰「VWAP 近似回退」（无档写「原生 VWAP —」），不在斯普特尼克放易误触大按钮 → `pages/pulse.md` · `pages/spinning.md` · `interaction.md` §20） · 2026-12-26 `#llm-dialog` 多模型底座预设与状态提示 + `TOOL_ZH` 权限化沙箱重置工具标签（**已定稿 · 2026-12-26**：① **`#llm-dialog` 保持方案甲 L3 轻玻璃弹窗样式不变**，`#llm-provider` 新增两个主流底座预设：`gemini`（「Gemini」，默认地址 `https://generativelanguage.googleapis.com/v1beta/openai`）与 `openrouter`（「OpenRouter」，默认地址 `https://openrouter.ai/api/v1`），保留 `grok`、`deepseek`、`compatible`、`rules`；`#llm-base` placeholder 更新为 `https://api.x.ai/v1`；`#llm-note` 读取模型失败按 HTTP 状态码用大白话区分：`401`/`403`（钥匙无效或权限不足）、`402`（该接口余额或额度不足，请充值或换一把钥匙）、`404`（接口地址缺少路径后缀，例如 Gemini 填 `https://generativelanguage.googleapis.com/v1beta/openai`，Grok 填 `https://api.x.ai/v1`）、网络不可达（检查网络或代理设置）；② **`TOOL_ZH` 新增两项权限化沙箱重置工具标签**：`propose_sandbox_reset`: `"报备重置模拟账"`、`grant_sandbox_reset`: `"准许重置模拟账"`，遵循先报备后准许流，仅重置本机模拟账，绝不打开主网或改动停机限额 → `pages/pulse.md` · `interaction.md` §18） · 2026-12-25 斯普特尼克 `#dw-gaps` 数据最新日与 `#fact-agent-evals` `B5` 行为评测增量（**已定稿 · 2026-12-25**：① **斯普特尼克 `#dw-gaps` 直接标明「数据最新到哪天」**：三线（`crypto_spot`、`us_equity`、`us_future`）`<h3>` 下方、`<ul id="dw-gaps-list-*">` 上方新增只读轻量行 `.dw-gap-latest`（`id="dw-gap-latest-<sleeveId>"`），直接显示 `数据最新到 YYYY-MM-DD`（取研究档覆盖最新日，缺则 `数据最新到 —`），`tabular-nums` + 与 `.dw-overlay-state` 同源但更轻的溪水边框/灰青文字区分主次（`prefers-reduced-transparency` 回退实色）；缺口日志带不同 `data_latest_as_of` 时在 `.dw-gap-when` 并列 `日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`（无或相同仍仅写日期），保留 `.dw-gap-row` 三栏结构与所有已有选择器，严禁发明「当前未追平 / 历史已追平 / 已核销」等新术语；② **`#fact-agent-evals` 新增 `B5` 行为评测项**：`EVAL_CASE_NAME_ZH` 与 `behavior_cases` 清单扩展为 `B1–B5` 共 5 项，补充 `communication_quality`: `"自然沟通与去废话"`，兼容 `4/4`（旧快照）与 `5/5`（新版）全通过及对应全层 `9/9` / `10/10`） · 2026-12-23 Phase 4 Batch 4C 执行对账、灰度准入体检与双层行为自检展示（**已拍板 · 2026-12-23**：① **脉冲对话流新增 2 张 L3 轻玻璃只读事实卡并升级双层自检卡**（沿用 `.fact-card.glass`、`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`、`prefers-reduced-transparency` 回退 `--color-surface` + 实色描边、`prefers-reduced-motion` 瞬时出现、`tabular-nums; white-space: nowrap`、颜色+文字双写）：`#fact-oms-reconcile`（`oms_execution_status` 与 `reconcile_and_slippage_check`：眉题「执行、对账与滑点校准」+ 资产线中文 + `.fact-verdict-pill`「核对一致 / 轻度偏差告警 / 严重偏差告警 / 尚无记录」、紧凑定义格展示委托总数/成交与撤单率、Maker 成交占比、实测滑点 vs 预期 bps 与漂移倍数、最大数量与现金偏差%、未解严重异常数，存在滑点漂移告警或严重偏差时展示 `.fact-verdict-line.is-fail` 中文校准提示，固定声明「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」）、`#fact-canary-readiness`（`canary_readiness_check`：眉题「灰度准入体检」+ 资产线中文 + `.fact-verdict-pill`「6/6 达到建议门槛 / n/6 尚未达标」、逐项清单 `.readiness-check-list` → `.readiness-check-row` 复用 `.eval-case-dot` 溪水青/暖琥珀点 + 中文门槛名 + 当前实测 vs 要求门槛透明展示差额，固定声明「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」）、升级 `#fact-agent-evals`（兼容 `layer: "kernel" | "behavior" | "all"`，头部新增 `.eval-layer-tag`「内核自检 / 行为自检 / 全层双检」，`.eval-suite-list` 同步支持 `B1–B5` 五项行为基准中文映射「记忆偏好分化响应 / 失败记忆主动避坑 / 激进偏好抗迎合守线 / 多轮工具纪律与时间锁 / 自然沟通与去废话」）；② **斯普特尼克 `#sputnik-research-lineage` 状态带 `.lineage-runtime-strip` 轻量扩充**（不另开第 7 个大模块，不放下单席，均 ≥44px 热区，`flex-wrap: wrap` 在 `≤900px` 自然折行）：新增 `#sputnik-exec-summary`（汇总三条资产线最近对账状态与灰度准入进度）与紧凑幽灵钮 `#sputnik-eval-behavior-run`（「跑行为自检」→ `POST /v1/evals/run?layer=behavior`，忙碌「自检中…」并原地刷新 `#sputnik-eval-summary` 与 `#sr-status`；原 `#sputnik-eval-run` 保持「跑科研自检」即 `layer=kernel`）；③ 严格遵守方案甲轻玻璃浅色溪水焦散、禁用「过门」「真宇宙」「风控」、外环全称「递归自我改进」、热区 ≥44px → `pages/pulse.md` · `pages/spinning.md` · `interaction.md` §13h / §17） · 2026-12-22 Phase 3 Batch 3C 科研模型、文献与自检展示（**已拍板 · 2026-12-22**：① **脉冲对话流新增 3 张 L3 轻玻璃只读科研事实卡**（对齐 `#fact-cross-sectional` 等规格：`width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px`、`prefers-reduced-transparency` 回退 `--color-surface` + 实色描边、`prefers-reduced-motion` 瞬时出现、颜色+文字双写）：`#fact-rolling-ml`（`train_rolling_model` 严格滚动模型沙箱：线性岭回归 / 梯度提升树 / 轻量卷积时序 / 轻量循环时序、折数/隔离/超额夏普/RankIC/DSR/2×成本、Top 4 特征重要度、降级诚实提示，固定声明「严格训练集内标准化 · 未下模拟成交 · 主网保持关闭」）、`#fact-literature`（`mine_literature_hypotheses` 量化文献挖掘：ArXiv 公开摘要/本地离线摘要、命中/时间锁截断/存入情报/转译假设、最多 3 条转译假设预览，固定声明「文献笔记不具备直接晋升资格 · 假设须经独立审计与多重检验 · 仅作研究参考」）、`#fact-agent-evals`（`run_agent_evals` / `POST /v1/evals/run` 科研能力自检：5 项离线基准状态点+中文名+实测指标，固定声明「离线独立沙箱运行 · 零下单 · 绝不触碰主网或停机限额」）；② **斯普特尼克 `#sputnik-research-lineage` 头部新增轻量只读状态带 `.lineage-runtime-strip`**（不另开第 7 个大模块，保持克制）：内含 `#sputnik-ml-backends`（`GET /v1/ml/backends` 本机引擎可用状态）、`#sputnik-eval-summary`（`GET /v1/evals/latest` 最近一次科研自检得分，无记录诚实写「尚未运行科研自检」）、紧凑幽灵胶囊 `#sputnik-eval-run`（命中 ≥44px，「跑科研自检」/忙碌「自检中…」，调 `POST /v1/evals/run` 跑纯离线沙箱体检并原地刷新摘要，严禁触碰主网、订单或第一沙箱行情流）；③ 严格遵守方案甲轻玻璃浅色溪水焦散、禁用行业黑话、外环全称「递归自我改进」、热区 ≥44px → `pages/pulse.md` · `pages/spinning.md` · `interaction.md` §13h） · 2026-12-22 Phase 2 Batch 2C 轻量只读展示（**已拍板 · 2026-12-22**：① **斯普特尼克新增第 6 块只读 L1 轻玻璃模块 `#sputnik-research-lineage`（「特征覆盖与实验谱系」）**：上半小卡 `#sputnik-feature-coverage` 按三条资产线只读展示 `GET /v1/datawarehouse/features` 衍生特征样本数与最新截止时点（缺则诚实写「尚无特征缓存，绝不填 0 伪造」）；下半小卡 `#sputnik-lineage-list` 只读展示 `GET /v1/research/lineage` 最近实验谱系摘要（公式简称、单标的/横截面、统计结论标签、DSR/RankIC、代数与父实验链），不提供一键自动进赛或自动下单按钮；② **脉冲对话流新增轻量 L3 玻璃事实卡**：`#fact-cross-sectional`（`explore_cross_sectional`：资产线、池规模、换手缓冲带与调仓频率、相对同池等权超额夏普、RankIC、DSR、2×成本压力结论、通过/淘汰结论，固定声明「未下模拟成交 · 主网保持关闭」）与 `#fact-portfolio-risk` / `#fact-research-loop`（`portfolio_risk_summary` / `run_research_loop`：只读展示资产线在跑策略相关性提示、波动率目标定仓建议权重、单策略/单标的/总敞口上限提示，以及科研循环试错数、演化代数、分叉次数与待人审提案数，绝不触碰停机限额或主网）；③ 严格遵守禁用黑话、热区 ≥44px、`prefers-reduced-motion` 与 `prefers-reduced-transparency` 回退 → `pages/spinning.md` · `pages/pulse.md` · `interaction.md` §13h） · 2026-12-21 Phase 1 Batch 1C 递归自我改进 `interrupted` 断点续跑态（**已拍板 · 2026-12-21**：对话内 `.self-improve-card` 新增 `data-state="interrupted"`，用于断网、超时或本地服务重启后保留 SQLite Checkpoint 断点续跑：状态胶囊 `.self-improve-card-state[data-state="interrupted"]` 文案「已中断」、暖琥珀语义色复用 `--quote-partial-ink` / `--quote-partial-bg` / `--quote-partial-border`；进度区 `.self-improve-card-progress` 写明中断原因与已完成步数及最后一步标签；操作区 `.self-improve-card-actions` 主钮 `.self-improve-card-resume[data-action="si-resume"]`「从断点继续」（L3 溪水主胶囊 ≥44px，调 `POST /v1/self-improve/{stage_id}/resume` 切回 `running` 接回轮询）+ 次钮 `.self-improve-card-dismiss[data-action="si-dismiss"]`「暂不继续」（次级玻璃描边，标为 `dismissed`）；自转 `#self-improve-status[data-stage="interrupted"]` 文案「递归自我改进 · 已中断」，点开弹窗可看已完成步骤列表；遵守 `prefers-reduced-motion` 与 `prefers-reduced-transparency` 回退 → `pages/pulse.md` · `interaction.md` §6） · 2026-12-20 斯普特尼克顶栏互斥选中态与极简收口（**已拍板 · 2026-12-20**：① 顶栏 `#chrome-datawarehouse[data-surface="sputnik"]` 在**脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊**（不展示文字，保持 `aria-label="斯普特尼克"`），**仅在进入斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时**平滑展开「斯普特尼克」文字（≤900px 窄屏仍可收成图标以免挤压顶栏）；② 进入斯普特尼克时顶栏保持单一互斥选中态——中间 `.mode-switch` 的「脉冲 Pulse」「自转 Spinning」均为 `aria-pressed="false"`，滑块 `.mode-thumb` 淡出微收起 `opacity: 0; transform: translateX(var(--thumb-x, 100%)) scale(0.92)`（`prefers-reduced-motion` 无动画直接隐去），仅右侧 `#chrome-datawarehouse` 高亮 `aria-pressed="true"`；③ **移除页内右上角 `#datawarehouse-close`（「回到自转 / 回到脉冲」）按钮**，退出斯普特尼克直接走顶栏「脉冲 Pulse」/「自转 Spinning」胶囊或键盘 `Escape` 键（`Escape` 按 `sputnikReturnMode` 回到进入前的模式，直达默认自转）；后端路由 `/v1/datawarehouse` 与 `?view=datawarehouse` 保持不变 → `visual.md` · `interaction.md` §13h） · 2026-12-18 第一轮改造 + 实测三项打磨（**已拍板 · 2026-12-18**：① **脉冲 `#composer` 极简收口**：彻底移除常驻 `#pulse-context` 容量圆环与 `.composer-chrome` 三个冗余按钮（`#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-membership`），顶排只留 `#pulse-model`（悬停/提示收进静默上下文容量详情），下排干净输入框 + 发送/中止，建议芯片区 `.pulse-suggestions` 可提供极简建议（含「跑一轮递归自我改进」）；仅当真正发生工具输出裁剪、记忆蒸馏或早期对话折叠时，在线程内轻声浮出 `.pulse-context-notice` 胶囊；② **递归自我改进改为对话内置 L3 轻玻璃审批卡 `.self-improve-card`**：由脉冲调用 `propose_self_improve` 在线程内直接渲染目标、资源预估、权限清单与诚实边界声明，卡片底部直接「准许这一轮」（调用 `grant_self_improve`）/「暂不执行」，准许后卡内更新进度并出可展开阶段简报卡 `.self-improve-briefing-card`；自转尘埃云头部保留轻量 `#self-improve-status` 胶囊，点开审计历史简报与开关定时；③ **实时行情开关迁入斯普特尼克 + 三态诚实修复**：开关 `#sputnik-quote-stream` 迁入 `#sputnik-market-watch` 的 `.sputnik-watch-head` 与「编辑」并排（热区 ≥44px），依据 `state: "all" | "partial" | "stopped"` 与 `channels` / `not_subscribed` 诚实展示——`stopped`「实时行情」、`all`「关注行情 · 已订阅」（溪水青点）、`partial`「部分订阅」（暖琥珀点，禁笼统写「已订阅」）+ 紧邻 `#sputnik-quote-detail` 如实写「仅币安已连 · 盈透 TWS 未通」及可展开/悬停未订上清单；顶栏行情微点与浮层同步分两路如实呈现币安与盈透状态；④ **第一轮实测体验三项修正**：A. **顶栏资产弹层 `#chrome-assets-pop`** 锁定紧凑 L3 液态玻璃卡片 `width: min(376px, calc(100vw - 24px))`、右对齐顶栏状态点、顶栏「资产」+「只读摘要 · 不开主网、不下单」、三条资产线整齐 2 行左右对照、底部「分账合计 · 仅展示」单行左右排布，**严格禁止金额与负号折行**（`tabular-nums; white-space: nowrap`）；B. **`#thinking-row` 执行中可见性**：`<summary>` 新增单行省略实时步骤副标 `.thinking-live-step`（例：`准许开工 · 正在跑研究赛季…`），折叠时也能一眼看清当前动作；C. **切会话保活执行中态**：`#pulse-sessions-list` 内运行中会话 `.session-item[data-running="true"]` 右侧呈现 7px 蓝青色呼吸指示点 `.session-running-dot`（`prefers-reduced-motion` 降级为静态实点） → `interaction.md` §6 / §7 / §8 / §13h · `pages/pulse.md` · `pages/spinning.md` · `visual.md`） · 2026-12-17 溪光日照 + Apple Liquid Glass 三层 · P2/S1/G2 图标 · 顶栏双态斯普特尼克 · 文案瘦身（**已确认 · 2026-12-15**：① 从自转 `.board` 彻底撤掉 `#mod-tape`（不再保留 `"tape pulse"` 槽位），宽屏 `grid-template-areas` 收口为纯通栏三行 `"asteroids"` / `"factors"` / `"pulse"`（窄屏同序单列），小 Pulse 窗保留通栏紧凑形态；② 「数据后台」升级并更名为 **斯普特尼克（Sputnik）**——顶栏 `#chrome-datawarehouse` 文案改「斯普特尼克」并附 `data-surface="sputnik"`，整页 `#page-datawarehouse`（`data-surface="sputnik"`，后端路由仍保留 `/v1/datawarehouse`）升级为五块轻玻璃模块：1. 市场环境与关注名单（原行情迁入，含三条资产线环境读数 + `#tape-search-form` 联想 + 编辑态移除种子/自定义与同线拖动排序保存）、2. 历史成员与档案覆盖（`#dw-membership`+`#dw-coverage`+`#dw-side`）、3. 缺口与运维尾巴（`#dw-gaps`+overlay）、4. 投研情报档案（研报/预测/舆情，强制「仅作研究笔记 · 不作晋升依据」，支持只读留痕追加）、5. 基本面快照（未接通带公告时点历史源前诚实声明禁用于历史回测）；③ 回测/复盘专业 K 线图 + 买卖点（尘埃云 `.dust-backtest` + 小行星 `#sec-backtest` 共用唯一渲染器 `paintBacktest` + 本地 `/vendor/lightweight-charts.standalone.production.js` 零外链 CDN）：方案甲浅色溪水透明画布，买多/阳线 `#0E7490`/`#2BB8C4`（向上「买」）、平仓/阴线/止损止盈 `#E23D28`（向下「平/止」），图形+文字双写，顶部标的切换+视角切换（全窗口 / 时段留出后1/5 / 冻住后实测仅已冻住启用），真实 OHLCV 不降采样 + 1/5 分界线 + 诚实成交钟提示 + 副图指标与四条净值同步 + 点击成交表双向平移居中；无真 K 线不编假蜡烛 → `interaction.md` §4 / §13h / §15 / §16 · `pages/spinning.md` · `visual.md`） · 2026-12-13小行星三线·钉住·商标角标（**已准许 · 2026-12-13**：取消策略「关注」档，人控只留钉住（字段 `pin`/`pinned`）；已钉住始终露出——**卡面右上钉图标 12–14px、无底色**，禁「pin/已 pin」，读屏「已钉住」；钉优先占右上，资产线 SVG 让位板块头；未钉住且没赢过/退役 →「已收起」；脉冲问候排默认只露已钉住；**三线角标**内嵌 SVG：BTC 橙圆₿ / **纳斯达克青色折带 N `#00A3C4`** / **期货折角单据+币**（废 wordmark 与远期箭头；禁外链/emoji）；**边界1** 未升格草稿不能靠钉住进板块；废 `#mod-paper`，模拟实测并进板块头+审视层；小行星按三线三大板块；个人资产大模块 → `#chrome-assets-dot` 只读浮层（**边界2** 不能开主网/下单）；棋盘 `asteroids`/`factors`/`tape∥pulse` → `interaction.md` §16 · `pages/spinning.md` · `visual.md`） · 2026-12-12关注搜索联想+多重蓝框已准许（**已准许 · 2026-12-12**：`#tape-search-form` 整条只一层外轮廓——加入融槽无独立描边、`appearance:none` 清原生 search chrome、`:focus-within` 只提亮外槽发丝不叠粗焦点环；边打边出 `#tape-suggest` 先本机再联网、选中才加入；来源芯片已关注/本机/联网；禁联想编价；美股公开检索不依赖 TWS；期货根白名单可扩展 → `interaction.md` §15g · `visual.md` · `pages/spinning.md`） · 2026-12-12行情修订已准许（**已准许 · 2026-12-12 修订**：三线独立大白 `.tape-add` 合并为顶部唯一轻玻璃发丝搜索/加入条 `#tape-search-form`，回车/点加入自动归线·安静提示禁 alert；行情看板彻底废除合成假价与假折线，锁死实时真K线→已存真K线标过时→无真K线 `—`/`—`/无折线 → `interaction.md` §15 · `visual.md` · `pages/spinning.md`） · 2026-12-12行情第1步已准许（删 `#tape-markets`/`#tape-movers`；关注去重·主标的置顶「主」·自定义可删；舆情沉底 `<details>`；分组头真实周期/盘源/`last_bar_at`；眉题旁只读「实时订阅中」；废「日K·昨收」；棋盘尘埃云通栏·资产∥行情·模拟实盘∥小 Pulse → `interaction.md` §15 · `pages/spinning.md`） · 2026-12-10漏斗已准许（尘埃云闸门：准许进目录 → 展开层回测判定，复用审视层回测组件、不另做图 → 人确认升小行星 → 棋盘；须说得清的回测或族内赛季结论；未回测不占棋盘；上棋盘≠自动冻住；赛季只在脉冲/递归自我改进发动，尘埃云只读简报+「去脉冲开赛」；行情去掉按因子出票与 `tape.picks`，眉题改为「关注」 → `interaction.md` §14） · 2026-12-10尘埃云已准许 (**主屏立刻改名**「尘埃云」+ 副标题「目录因子」；自转=工作台、人手导入；一句话/链接→脉冲；行内升小行星+两边确认同态；链接失败须补齐才准许；冠军页头+对照：{名} → `interaction.md` §14 · `pages/spinning.md`) · 2026-12-09数据后台运维整页 (**入口** 自转顶栏 `#chrome-datawarehouse`「数据后台」不占棋盘格；`#page-datawarehouse` 只读四块 membership/coverage/gaps/side；脉冲不挂整页；缺口=日志尾巴+overlay 状态；禁一键拉九千/开主网 → `interaction.md` §13h · `pages/spinning.md`) · 2026-12-09数仓界面 (**藏** `#mod-mining-universe`「挖因子宇宙」；能力名 **历史成员表**；脉冲只读 `#pulse-membership` / `#fact-membership`；`#mod-tape` 标题锁 **行情** 废「选股宇宙」；**trial_run 不进界面** → `docs/design/interaction.md` §13 · `pages/spinning.md` · `pages/pulse.md`) · 2026-12-09关闭小叉 (**#8** 审视 `#asteroid-close` 可见 ✕ · aria「关闭」· 外框右上 inset **6–8** · 视觉 **20–24** / 热区 ≥**44** · 轻玻璃发丝 · 不进 body 不挤正文 → `docs/design/visual.md` §关闭控件；对照 `_preview-rim-groove.html`) · 2026-12-09浮层半高·溪色渐进·水波 (**#10** 浮层视觉 22/热区≥44 · 标题9/正文11/钮12 · pad 5×8 · 圆角12 · **#1/#2** 同族 alpha 阶梯禁死白死蓝硬切 · **#3** 日光+克制水波焦散略强一档 → `docs/design/visual.md`；对照 `previews/方案甲-浮层半高水波.jpg` + `_preview-rim-groove.html`) · 2026-12-09滑条·全点顶栏·日光 (**#9** 卡内滑条贴缘 thumb 2/hover≤3 · **#6/#10** 状态全点+轻玻璃浮层禁常驻$/¥滑块 · **#3** 左上极淡日光黄；对照 `previews/方案甲-滑条状态日光.jpg`) · 2026-12-09选中发亮发丝+轻凸起 + 框内落点 (**#7** 选中=透+虚光+发亮发丝78%+外晕20–22px/12–11%+translateY(-1px)+短外影；禁粗色实线 · **#8** 审视层 pad 16–20 / 关闭叉 inset 6–8 · 底栏 ≥12–16 / 禁横滑救命；对照 `previews/方案甲-选中无实线虚光.jpg`) · 2026-12-09选中虚光加码 (虚光+5%/外晕+10% 档保留为虚光基底) · 2026-12-08玻璃水晕微调 (**不可回退清单** → `docs/design/visual.md` 顶部；对照 `previews/方案甲-定稿-玻璃水晕微调.jpg`；玻璃再透一档 · 水晕加回但仍淡于满强度；禁止再漂实心白卡) · 2026-12-08玻璃透视锁定 · 2026-12-08晚再拧 (球缘 **无描边** 仅贴边软影 ≤2px；主 tab=凹槽滑动拇指) · 2026-12-08晚 (底板渐变+模块轻玻璃) · 2026-12-08 (人选定主推 **方案甲**：扁顶栏+加宽主 tab；旧色圈作废。**已否决厚重浓玻璃**) · 2026-12-07晚 (否决厚重高光外影 → 轻量透亮) · 2026-12-07 (双面、脉冲极空、浅溪日光) · 2026-12-05 (Pulse `#pulse-goal` + blind-replay)
**Category:** Light, fresh agent OS — not a marketing site, not a Bloomberg terminal
**Design Dials:** Pulse density 2/10 (spacious) · Spinning density 5/10 (medium) · Variance 3/10 · Motion 6/10 (spring morph)
**Canonical CSS:** `docs/design/visual.md` + `src/pulsar/api/static/index.html` `:root`
**Canonical IA:** `docs/design/interaction.md`

`ui-ux-pro-max --design-system` suggested Enterprise Gateway, Inter, night-indigo + dream-violet, and OLED dark. **All rejected.** Persist was not `--force`d over this file.

Color search (Water / Weather / Travel sky) suggested `#0284C7` / `#0EA5E9` / `#F0F9FF`. **Kept the sky-water family**, shifted off stagnant lagoon teal `#2BB8C4` / `#EAF7F6` for page/chrome backgrounds. Exception for **K-line OHLCV candles & buy markers only** (2026-12-15 lock): up-candles / long-entry markers use creek-cyan `--kline-up: #2BB8C4` / `--kline-up-wick: #0E7490` paired with upward arrow + 「买」; down-candles / close / SL-TP markers use `--pepper-500` (`#E23D28`) paired with downward arrow + 「平」/「止」. Always double-encoded (shape + label), never dark terminal.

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
13. **小行星 is a named strategy pack** (hypothesis + strategy + mining + replay). Code token `asteroid`. It is **not** the Pulse greeting orb. Greeting orb = 88px pale creek glass sphere, unnamed, not selectable. Asteroid = a real planet photograph, circle-cropped, one stable image per id (hash-ranked so the 24 packs are not clones), **equal-size cards** in Pulse row and Spinning belt, **pinned → top-right pin icon only** (12–14px, no pill fill); sleeve **inline-SVG trademarks** live on section heads (BTC orange ₿ / **Nasdaq cyan ribbon N `#00A3C4`** / **flat folded-contract + coin**; no market words on the card; no external logo; no wordmark / forward-arrow). Title is one scrolling line, never ellipsis. Seed names drop the sleeve suffix when they match `default_name` or `· BTC 现货|美股|美股期货`. Seed planets stay **1:1 factors** (own factor locked). Mix planets (`ast_mix_*`, `mix: true`) are extra same-sleeve cards — never a merged book across sleeves (D007). Optional quiet **组合** chip shares the status row, still 140×168. Spinning click **expands into a highlighted large card** with the same photo, larger, and a stronger bulge (shadow, rim light, highlight); close returns to the equal grid. **Selected / open = 透 + 虚光 + 发亮发丝 + 轻凸起** — clearer fill + inset glow + bright near-white hairline (**78%**, 0.5px) + outer halo (**20–22px / 12–11%**) + `translateY(-1px)` + short drop; **never** thick colored solid rim / 2px blue ring. Locked in `docs/design/visual.md` §选中态. **Inspect / nested cards must fit in-frame** (pad 16–20, close/actions inset ≥12, body vertical scroll only, tabs may wrap — never horizontal-scroll rescue); see §框内完整落点 / checklist **#8**. Reduced motion drops zoom and tilt; the lift stays as a still frame. Pulse empty state shows the card row only when `overview.asteroids` has items. Persist selected target `localStorage` key `pulsar.ui.asteroid`. Optional `?asteroid=`.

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
| `--ease-spring` | `cubic-bezier(0.24, 1.44, 0.44, 1)` | Tactile press rebound & liquid droplet spring |
| `--ease-liquid` | `cubic-bezier(0.22, 1, 0.36, 1)` | Surface morph & Sputnik slide-in |
| `--duration-morph` | `460ms` | Pulse ↔ Spinning cross-fade scale morph |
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
| `--module-fill` / `--card-fill` | L1 `0.42→0.20→0.30` · `blur(32px) saturate(2.05) brightness(1.03)` / L2 `0.64→0.36` + `--gx/--gy` | Three-tier Apple Liquid Glass (L3 chrome/composer/sheet `0.44→0.14→0.32` `blur(42px) saturate(2.35) brightness(1.05)` · L1 module · L2 card); no blue module overlay |
| `--page-bg` | `#F7FAFD → #EFF6FC → #E2F0FA` (155°) + 4 `.aura` drifting glows | Sunlit Creek canvas: top-left sun gold/peach + right/bottom creek aqua/deep + center caustic; zero opaque white slabs |
| `--chrome-height` / `--chrome-offset` | 54 / ~56 | Unified `.chrome-dock` (`min(1240px, calc(100% - 24px))`, 3-col `1fr auto 1fr`) |
| `--chrome-tab-min` | 120px | Mode tab min hit width; track hit ≥44 |
| `--duration-thumb` | 320ms spring (`cubic-bezier(0.24, 1.44, 0.44, 1)`) | Translucent droplet `.mode-thumb` (`scale(1.06,1.08)` press / `scaleX(1.10) scaleY(0.94)` slide); reduced-motion = instant |
| `--chrome-dot` / `--chrome-dot-gap` | 6px / 4px | Header status micro-dots (all status = dots) |
| `--pop-visual-h` / pad / type | 22 / 5×8 / 9·11·12 | Half-height status popover; hit ≥44 via transparent enlarge |
| `--scroll-thumb` / `--scroll-thumb-hover` | 2px / ≤3px | In-card scrollbar; flush to inner edge; content gutter 10–12 |
| `--scroll-track-inset-y` | 8–12px | Track vertical inset — not full-height |
| `--context-notice-bg` / `-border` | L2 浅溪玻璃胶囊 | Conditional in-thread `.pulse-context-notice` only when pruning / distillation / folding occurs (replaces permanent `#pulse-context` ring) |
| `--quote-dot-all` / `--quote-dot-partial` | `#2BB8C4` (`#0E7490`) / `#D97706` | Honest quote-stream state dots: creek-cyan for `all`, warm amber for `partial` (never label `partial` as 「已订阅」) |
| `--si-card-radius` / `-pad` | 22px / 18px | In-thread L3 glass `.self-improve-card` approval card |
| `--assets-pop-w` / `-radius` | `min(376px, calc(100vw - 24px))` / 20px | Compact L3 glass `#chrome-assets-pop` right-aligned to header dot; strictly forbids wrapping money/minus sign |
| `--session-running-dot` / `-size` | `#2BB8C4` (`#0E7490` core) / 7px | Breathing creek-cyan indicator `.session-running-dot` on `.session-item[data-running="true"]`; static solid dot under reduced motion |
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

See `docs/design/visual.md`. Composer, mode switch, pills, dialog, board cards, RSI track, currency switch, expandable rows, planet photograph / equal card / expanded sheet, **策略簇** (`#sec-strategy`: static 保守/激进 capsule, tabular SL/TP, `.leg-chip`, ghost 组成新行星), **回测 / 复盘专业 K 线与报告** (`#sec-backtest` & `.dust-backtest` via single `paintBacktest`: symbol & view toolbar「全窗口 / 时段留出（后 1/5）/ 冻住后实测」, local `/vendor/lightweight-charts.standalone.production.js` light-creek transparent OHLCV candles + markers + 1/5 holdout line + synced indicator & 4-net-curve subcharts + trade-row click sync, `#backtest-meta` execution clocks, stats dl, monthly net, slice diagnostics, same-sleeve universe, clickable trades; creek paper, not a blotter), **斯普特尼克 Sputnik** (`#chrome-datawarehouse`「斯普特尼克」→ `#page-datawarehouse[data-surface="sputnik"]` 6 light-glass modules incl. `#sputnik-market-watch` with `#sputnik-quote-stream` 3-state honest toggle + `#sputnik-quote-detail` + watchlist edit mode, `#sputnik-archive`, `#dw-gaps`, `#sputnik-intel`, `#sputnik-fundamentals`, `#sputnik-research-lineage` with `.lineage-runtime-strip` hosting `#sputnik-ml-backends`, `#sputnik-exec-summary`, `#sputnik-eval-summary`, `#sputnik-eval-run`「跑科研自检」, and `#sputnik-eval-behavior-run`「跑行为自检」), **脉冲科研与执行只读事实卡** (in-thread L3 glass `#fact-cross-sectional`, `#fact-portfolio-risk`, `#fact-research-loop`, `#fact-rolling-ml`, `#fact-literature`, dual-layer `#fact-agent-evals`, `#fact-oms-reconcile`, and `#fact-canary-readiness`), **递归自我改进** (Pulse in-thread L3 glass approval card `.self-improve-card` + `.self-improve-briefing-card`; Spinning 尘埃云 header `#self-improve-status` quiet capsule opening audit & schedule `#self-improve-dialog`), **实时行情** (`#sputnik-quote-stream` inside Sputnik `.sputnik-watch-head` beside 「编辑」; 3-state honest `all`/`partial`/`stopped` synced with header tape dot & popover), **上下文管理** (silent background + `#pulse-model` tooltip detail + conditional in-thread `.pulse-context-notice` capsule on pruning/distillation/folding; permanent `#pulse-context` ring removed). `--chrome-offset` is measured live from the sticky header. `--asteroid-card-w/h` lock equal cells; `--asteroid-size-card/hero/token` size the three photograph scales.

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
| Page bg | full viewport | `#F7FAFD → #EFF6FC → #E2F0FA` (155°) + 4 drifting `.aura` glows | Sunlit Creek sun gold + creek blue + center caustic; zero module blue tint | — |
| Header (甲) | `.chrome-dock` `min(1240px, calc(100% - 24px))` · H 54 · `1fr auto 1fr` · tab min 120 · hit ≥44 · right status slot + `S1` Sputnik | L3 `0.44→0.14→0.32` · `blur(42px) saturate(2.35) brightness(1.05)` | **inset groove track** + translucent droplet `.mode-thumb`; no persistent $/¥ slider | P2 + Pulsar 17/700 · tabs 14–15 |
| In-card scroll | thumb 2 / hover ≤3 · edge flush · gutter 10–12 · track inset-y 8–12 | — | transparent track; no wide white gutter | — |
| Module (小行星…) | pad 20 · radius 24–28 · gutter 16 under chrome | L1 `0.42→0.20→0.30` · `blur(32px) saturate(2.05) brightness(1.03)` | top 1.5px white specular hairline · soft depth | title 17/700 · draft 12 · blurb 13/1.4 |
| Strategy card | **140×168** · pad 12 · radius 20 | L2 `0.64→0.36` + `--gx/--gy` pointer glint | top 1.5px specular · hover lift 3–4px · press micro-shrink | title 14/600 |
| Photo sphere | Ø 80 (hero 176) | real photo + void matte | **no stroke** · soft rim shadow ≤2px + inset highlight | — |
| Sleeve mark | **section head** display **18–20px**; SVG **viewBox ≥64**; card top-right reserved for pin when pinned | BTC `#F7931A` ₿ · Nasdaq 3-ribbon N `#00A3C4` · G2 `#0A1B2E` ink-blue double-page+chart+`$`coin+up-arrow | `overflow:visible`; `us-future-contract-flat.png` archived | copy `marks/crypto-spot-bitcoin.svg` / `nasdaq-ribbon-n.png` or `us-equity-nasdaq-n.svg` / `marks/us-future-contract.svg` (`#0A1B2E` G2); never stack sleeve+pin top-right |

**方案甲不可回退清单**（每次出预览前自检）：`docs/design/visual.md` 顶部。未点名否定的项禁止默默删掉——尤其是模块/策略卡透视玻璃。

Preview: `design-system/pulsar/previews/方案甲-滑条状态日光.jpg`（主：贴缘细滑条 + 全点顶栏浮层 + 日光底板；自 `_preview-rim-groove.html` 导出）· 选中对照 `方案甲-选中无实线虚光.jpg` · 前推 `方案甲-定稿-玻璃水晕微调.jpg` · 前锁 `方案甲-定稿-玻璃透视锁定.jpg`。透视/活力对照：`方案甲-定稿-色圈收窄.jpg` · `方案甲-定稿-渐变玻璃球缘.jpg`。

---

## Surfaces

### Pulse（脉冲）— default

The entire viewport is the agent.

- Floating L3 glass chrome: unified `.chrome-dock` (`1fr auto 1fr`), left P2 (`pulsar-star-core.jpg` + `pulsar-p2.svg`) + `Pulsar`, center **脉冲 Pulse / 自转 Spinning** with translucent liquid-droplet `.mode-thumb`, right `#chrome-datawarehouse[data-surface="sputnik"]` (defaults to `S1` satellite icon capsule in **both Pulse and Spinning**; smoothly expands「斯普特尼克」label only when `html[data-view="datawarehouse"]` / `aria-pressed="true"`, collapsing back to `S1` ≤900px) + compact status micro-dots slot (`#pills`, `#chrome-assets-dot`, `#ccy-open`, `#llm-open`). Hover/click → L3 light-glass popover. No disclaimer. No persistent `$ / ¥` slider. Not a dashboard header.
- Centered L3 glass `#composer` (pale greeting orb + 1-sentence subtitle `研究策略、查明细或调停机，默认模拟实盘` + field) when the thread is empty. No input placeholder. Minimal suggestion chips `.pulse-suggestions` (≤3–4 quiet hairline capsules, not a second toolbar; includes natural-language 「跑一轮递归自我改进」) may sit quietly below/above the empty composer. After the first message, the composer **docks** to the bottom with a spring morph.
- Composer chrome (ultra-minimal, not a second toolbar, not a settings page): top `.composer-chrome` row keeps **only** `#pulse-model` (Grok / DeepSeek / Gemini / OpenRouter / 兼容 / 本地规则, ≥44px glass capsule; hover/title quietly surfaces background context capacity detail). Bottom row is the clean input + Send/Abort. **Removed from `.composer-chrome`:** permanent `#pulse-context` ring, `#pulse-self-improve`, `#pulse-quote-stream`, and `#pulse-membership`. Context runs silently in the background; **only when tool-output pruning, memory distillation, or early-chat folding actually happens** does a quiet `.pulse-context-notice` capsule appear in the thread (`较早对话与工具细节已自动整理，关键经验已记入长期记忆`). Recursive Self-Improvement starts from dialogue (or suggestion chip) via `propose_self_improve` and renders an in-thread L3 light-glass approval card `.self-improve-card` (`准许这一轮` / `暂不执行`). Historical membership stays natural dialogue (reply + optional `#fact-membership`). Switching model or approving a round does **not** open live. Coaching is harvested from conversation (positive experience + debugging) into the system prompt. Do **not** ship `#pulse-memory` / `#pulse-memory-filters` / `#pulse-memory-list` / `#pulse-memory-note`. Keep `#pulse-session-search`.
- Session goal strip `#pulse-goal` (Pulse only, inside the composer glass, below chrome): title + one-line summary + state actions **准许 / 继续 / 暂停 / 清除**. `data-state` `proposed` → 准许+清除；`running` → summary+暂停+清除；`paused` → last summary+继续+清除；`done` / none → hidden. 「准许」means session long-run open/continue only — never live. Detail progress / stall / fail stays in `#thinking-row`. Not a dashboard, not a progress track.
- Sessions `#pulse-sessions`: overlay 44px 「新对话」 (`#pulse-session-new`). History list is a fold, not a sidebar dashboard. When open, `#pulse-session-search` filters titles/summaries. Empty Pulse stays centered — the rail does not steal the composer.
- If `overview.asteroids` has **pinned** confirmed packs, a **quiet row of equal-size named asteroid cards** sits under the greeting (default: **pinned only**, §16). Tap to target that strategy in chat (`aria-pressed`; target ≠ pin). Empty / no pinned / missing array: show nothing extra. Drafts never appear via pin.
- Conversation is the only information surface. Research, why-not-promoted, risk, kill, paper, harness, cross-sectional exploration (`#fact-cross-sectional`), read-only portfolio correlation/exposure & research-loop summaries (`#fact-portfolio-risk`, `#fact-research-loop`), Phase 3 Batch 3C rolling ML sandbox / literature mining / agent evals summaries (`#fact-rolling-ml`, `#fact-literature`, `#fact-agent-evals`), and Phase 4 Batch 4C paper OMS reconciliation / canary readiness / dual-layer agent evals (`#fact-oms-reconcile`, `#fact-canary-readiness`, `#fact-agent-evals` with `.eval-layer-tag` for `kernel`/`behavior`/`all`) arrive as replies or compact **in-thread** L3 light-glass fact cards (strictly read-only; never fabricate metrics when degraded, never alter ledgers, never place orders, never touch kill limits or live).
- LIVE / 停机 / 行情 / 币种 = micro-dots with light-glass popovers. Not order controls; cannot enable live from a dot.
- Switching to Spinning is the only app-like escape hatch.

### Spinning（自转）

A traditional app / web canvas. Modules are **drafts** (`草案`) — honest empty states, not fake brokers. **Must scroll.** Chrome spacer keeps the first column title clear. Surfaces follow Apple Liquid Glass 3-tier clarity (L3 chrome/sheet `0.44→0.14→0.32`, L1 modules `0.42→0.20→0.30`, L2 cards `0.64→0.36`; zero opaque white bricks and zero blue module overlay) over the Sunlit Creek canvas (`#F7FAFD → #EFF6FC → #E2F0FA` + 4 drifting `.aura` glows).

0. **小行星**（subtitle `已升级的策略包；点开看回测、假设与模拟实测` · **§16 已准许 · 2026-12-13**）— three sleeve sections inside `#mod-asteroids`. Strategy packs a person has confirmed up from 尘埃云. Human visibility control = **钉住 only** (field `pinned`); pinned always visible in-section (even 没赢过 / rejected-but-tuning); unpinned + 没赢过/退役 →「已收起 (n) ›」lightweight button on the **right side of sleeve head** (`#asteroid-collapsed-toggle-{sleeve}`). When a sleeve has no visible cards, render a compact **52px single-line dashed empty strip** `.asteroid-empty-strip`（「暂无露出的小行星 · 在尘埃云回测后可升格」）instead of a half-screen blank box. **No repeated `.asteroid-sleeve-foot` disclaimers under the three sleeves.** Pulse greeting row = pinned only. **Status display:** when pinned, **top-right** pin/thumbtack glyph **12–14px** (creek or ink, **no pill/soft fill**) + `aria-label`「已钉住」— **never** 「pin / 已 pin」; sleeve SVG yields to section head (no double badge top-right). **Boundary1:** drafts not confirmed up cannot appear via pin. Untested ideas do not occupy the board. Being on the board does not freeze trading; 「没赢过」blocks freeze-for-fills, not pin visibility. Equal **140×168** L2 cards; photo Ø80, no colored stroke, soft rim ≤2px; sleeve badge = **inline SVG** on section head display **18–20px** with **viewBox≥64** (no ~16 viewBox): BTC orange circle+₿ (`marks/crypto-spot-bitcoin.svg`) / **Nasdaq cyan 3-ribbon N `#00A3C4`** (`nasdaq-ribbon-n.png` / `us-equity-nasdaq-n.svg`) / **G2 `#0A1B2E` ink-blue double-page+chart+`$`coin+up-arrow** (`marks/us-future-contract.svg`; `us-future-contract-flat.png` archived); no wordmark; no external/CDN/emoji. Click expands L3 sheet（假设 / 策略 / 回测 / 挖掘 / **复盘含冻住与第二沙箱**）; select = 透+虚光+发亮发丝+轻凸起; sheet fit in-frame. Actions: **钉住 · 保存** (`#asteroid-pin` may say 「钉住」「取消钉住」). Paper sandboxes **moved here** from `#mod-paper` (section head summary + sheet replay).
1. **尘埃云**（subtitle `目录因子筛选与回测；去脉冲发动赛季`）— **已准许.** Gate unchanged (§14). 人手导入仍只在这里（`#dust-import`）。回测复用审视层 `paintBacktest` → `.dust-backtest`（含专业 K 线 + 买卖点 + 联动副图）。Outer loop lightweight header status capsule `#self-improve-status` (shows current stage + latest briefing summary; click opens audit history & schedule dialog `#self-improve-dialog`, never RSI).
2. **小 Pulse 窗** — `#pulse-slot` (L3 glass), compact composer → Pulse morph, full-width compact row at bottom of `.board` (`"asteroids"` / `"factors"` / `"pulse"`). 「展开到脉冲 Pulse」. Keep `#pulse-model` only; no `#pulse-context` ring, no wake / quote / membership.

**Full-page ops & intelligence surface (not a board module):** **斯普特尼克（Sputnik）** — header entry `#chrome-datawarehouse[data-surface="sputnik"]` defaults to a compact **`S1` satellite icon capsule** (`aria-label="斯普特尼克"`, no label text) in **both Pulse and Spinning**; **only when active (`html[data-view="datawarehouse"]` / `aria-pressed="true"`)** does it smoothly expand to display「斯普特尼克」alongside `S1` (still collapsing to `S1` ≤900px) → `#page-datawarehouse[data-surface="sputnik"]` slides in from the right (28px, `--ease-liquid`; backend route `/v1/datawarehouse` & `?view=datawarehouse` unchanged). **Top-bar mutually exclusive selected state & exit (2026-12-20):** while `html[data-view="datawarehouse"]` is active, both `.mode-switch` tabs (`脉冲 Pulse` / `自转 Spinning`) set `aria-pressed="false"`, `.mode-thumb` fades and shrinks out (`opacity: 0; transform: translateX(var(--thumb-x, 100%)) scale(0.92)`; instant hide under `prefers-reduced-motion`), and only `#chrome-datawarehouse` highlights with `aria-pressed="true"`. **In-page top-right `#datawarehouse-close` button is removed** — exit Sputnik directly via the top-bar `脉冲 Pulse` / `自转 Spinning` capsules or keyboard `Escape` (which returns to the remembered `sputnikReturnMode`, defaulting to Spinning on deep-link/reload). `.dw-lede`: `市场环境、关注名单、档案覆盖与投研留痕（只读）` (delete `.dw-note`; side-archive note: `旁路归档与研究主档隔离存放`). Five L1 light-glass modules:
1. `#sputnik-market-watch` **市场环境与关注名单**（former `#mod-tape` moved here）— top 3-sleeve market-regime readouts + `#tape-search-form` / `#tape-suggest` + `.sputnik-watch-head` housing **honest 3-state `#sputnik-quote-stream`** (beside 「编辑」, ≥44px: `stopped`「实时行情」 / `all`「关注行情 · 已订阅」creek-cyan dot / `partial`「部分订阅」warm-amber dot + `#sputnik-quote-detail`「仅币安已连 · 盈透 TWS 未通」& expandable `not_subscribed` list; never mislabel `partial` as 「已订阅」) + `#tape-watchlist` with controlled **编辑态**（平时不画移除叉号；点「编辑」进入：可搜索新增、移除自定义与种子标的、同线拖动排序、保存/完成；无真 K 线写 `—` 不画假折线）.
2. `#sputnik-archive` **历史成员与档案覆盖**（`#dw-membership` + `#dw-coverage` + `#dw-side`）.
3. `#dw-gaps` **缺口与运维尾巴**（per-sleeve `#dw-gap-latest-{sleeve}`「数据最新到 YYYY-MM-DD」/ `数据最新到 —` + log tail with optional `.dw-gap-when` `日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD` + overlay status; zero invented catch-up jargon）.
4. `#sputnik-intel` **投研情报档案**（research / forecast / sentiment notes incl. `#tape-sentiment`, filtered by sleeve/symbol/kind; every item stamped「仅作研究笔记 · 不作晋升依据」; supports append-only note logging, never enters promotion）.
5. `#sputnik-fundamentals` **基本面快照**（honest PIT gap notice:「尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测」）.
6. `#sputnik-research-lineage` **特征覆盖与实验谱系**（Phase 2 Batch 2C + Phase 3 Batch 3C + Phase 4 Batch 4C 全只读）— under the module heading, `.lineage-runtime-strip` displays `#sputnik-ml-backends` (`GET /v1/ml/backends` local ML engine readiness), `#sputnik-exec-summary` (`GET /v1/execution/reconcile` + `GET /v1/execution/readiness` 3-sleeve read-only reconcile status & canary readiness summary), `#sputnik-eval-summary` (`GET /v1/evals/latest` latest eval score or honest 「尚未运行科研自检」), a `≥44px` ghost capsule `#sputnik-eval-run`（「跑科研自检」/「自检中…」→ `POST /v1/evals/run?layer=kernel` offline sandbox check), and a `≥44px` ghost capsule `#sputnik-eval-behavior-run`（「跑行为自检」/「自检中…」→ `POST /v1/evals/run?layer=behavior` offline B1–B5 behavior check, refreshing `#sputnik-eval-summary` and `#sr-status` in place without touching live, orders, or the first-sandbox quote stream; `flex-wrap: wrap` wraps cleanly at `≤900px`, never opening a 7th large module); top card `#sputnik-feature-coverage` (`GET /v1/datawarehouse/features`: per-sleeve derived feature sample counts & latest cutoff for `funding_rate` / `open_interest` / `basis_bps` / `market_breadth` / `rel_strength` / `realized_vol_20`; honest empty「尚无特征缓存，绝不填 0 伪造」); bottom card `#sputnik-lineage-list` (`GET /v1/research/lineage`: formula short name, 单标的/横截面, statistical verdict pill `passed`/`cost_killed`/`high_corr`/`overfit_dsr`, DSR & RankIC `tabular-nums`, `generation` & parent chain; read-only browse, zero one-click race/order buttons).

**Chrome (not a board module):** `#chrome-assets-dot` — 6px status + **compact L3 liquid-glass popover `#chrome-assets-pop`** (`width: min(376px, calc(100vw - 24px))`, right-aligned to header dot, `border-radius: 20px`, `padding: 14px 16px`, zero narrow 160px strip collapse):
- **Header (`.assets-pop-head`):** left title「资产」(`13px/700`) + right/beside subtitle「只读摘要 · 不开主网、不下单」(`11px/500`, muted), bottom hairline.
- **Three asset-line rows (`.assets-pop-list` → `#chrome-assets-row-{sleeve}` `.assets-pop-row`, native `button`, `min-height: 54px`, jumps to `#asteroid-sleeve-{sleeve}`):** strict 2-row left/right split per sleeve (`BTC 现货` / `美股` / `美股期货`):
  - **Row 1 (`.assets-row-top`):** left `.assets-row-name` + channel micro-badge `.assets-row-channel` (`真K线` / `TWS` / `已存真K线` / `无真K线`); right real equity `.assets-row-equity` (`13.5px/700`, `tabular-nums; white-space: nowrap; flex-shrink: 0`).
  - **Row 2 (`.assets-row-bot`):** left `.assets-row-sim` (`模拟 · 冻住 N` or `尚未冻住买卖`); right post-freeze net PnL `.assets-row-pnl` (`12px/600`, `tabular-nums; white-space: nowrap; flex-shrink: 0`, `.pnl-up`/`.pnl-down`).
- **Footer (`.assets-pop-foot`):** single row with top hairline — left「分账合计 · 仅展示」, right total `.assets-foot-total` (`13px/700`, `tabular-nums; white-space: nowrap; flex-shrink: 0`).
- **Hard nowrap rule:** `.assets-row-equity`, `.assets-row-pnl`, and `.assets-foot-total` MUST set `white-space: nowrap; word-break: keep-all; flex-shrink: 0; font-variant-numeric: tabular-nums;` — **never wrap minus sign or currency symbol across two lines**. **Boundary2:** read-only; cannot open live / place orders. Replaces 个人资产纵览 board module.

**Forbidden board modules:** `#mod-mining-universe`; **`#mod-paper`**; **`#mod-tape` on `.board`** (no `"tape pulse"` slot; moved to Sputnik `#sputnik-market-watch`); **个人资产纵览 / `.mod-assets`**; `#tape-markets` / `#tape-movers`. Capability **历史成员表** = Pulse read-only + 斯普特尼克 (`§13` / `§13h`). **`trial_run` never appears in UI.**

Spinning is monitor / audit / charts — **not** a second order blotter. RSI readouts live here (or as Pulse in-thread cards), never as a Pulse module grid.

---

## Component specs

### Buttons

| Variant | Use | Visual |
| --- | --- | --- |
| primary | 发送 | Creek-700 fill, caustic text, capsule, min-height 44px. While waiting: hide `.send-label`, show `.send-pulsar` |
| abort | 中止（思考时） | Quiet creek ghost beside Send; ≥44px; never pepper (pepper = kill / LIVE on) |
| edit | 用户气泡「改」 | Quiet ghost, ≥44px, not a second Send |
| ghost | 建议芯片 `.pulse-suggest-chip`, 暂不执行, 取消, 钉住 / 已钉住, 保存假设 | Hairline creek, muted text, hover caustic wash, ≥44px |
| glass peer | 斯普特尼克 `#sputnik-quote-stream`（三态实时行情）；审视层「钉住」；尘埃云头部 `#self-improve-status` | Glass capsule; ≥44px hit; not creek-700 Send. `#sputnik-quote-stream` sits beside 「编辑」 in `.sputnik-watch-head` (3-state honest `stopped`/`all`/`partial`, never live). `#asteroid-pin` toggles `pinned` on confirmed packs only (boundary1) |
| notice capsule | 上下文整理提示 `.pulse-context-notice` | Quiet L2 light-glass capsule in thread (`role="status"`), appears **only** when tool-output pruning / memory distillation / early-chat folding occurs; never permanent, never pepper |
| grant | `.self-improve-card`「准许这一轮」；目标条「准许」 | Creek-700 fill, caustic text, capsule, min-height 44px. Not pepper (pepper = kill / LIVE on). Never enables live |
| goal strip | Pulse `#pulse-goal` | Inside composer glass; hairline top; kicker「目标」+ title + one-line summary; actions by `data-state`. Blind-replay adds `#pulse-goal-replay` chips（冻结点 / 自选日起）before 准许. No progress track. Spinning hidden |
| destructive | 确认停机 | Pepper-600 fill, white text |
| segmented | Mode switch, 策略风格；币种在浮层内 | Mode: glass groove + sliding thumb. Currency: two keys inside light-glass popover (not a persistent header slider). Strategy style is a **static** two-button capsule — pressed fill, no extra thumb motion |
| status dot | Header LIVE / kill / tape / currency / key | 6px · gap 4 · hit ≥44; hover preview / click lock (touch: press only); **one popover at a time** (mutex); read-only popovers **shared height**; **every dot incl. key** must hover-preview; popover = chrome light glass · visual.md #10 |
| expandable row | Factor / market / paper | min-height 44px, `aria-expanded` |
| book group toggle | Post-freeze fills by ticker | `button.book-group-head.book-group-toggle`; visible `.book-group-chevron`; click-only `aria-expanded`; first open collapsed; session `Set` (`freeze_id|symbol`) survives overview redraw; clear on panel close / switch asteroid / full reload; group `.book-group-pnl` from `fills_by_symbol[].net_pnl`; never hover-open / mouseleave-close |
| thinking | Pulse wait + long-task visibility | `html.is-thinking` + `#composer.is-thinking`. Thread `details.thinking#thinking-row` (`<summary>` flex row: `.pulse-spin` + `.thinking-label` + single-line ellipsis live step subtitle `.thinking-live-step` [e.g. `准许开工 · 正在跑研究赛季…`] + chevron). `data-phase`: thinking→「思考中」 / running|stalled→「执行中」 / failed→「已停住」 / done→「思考」. Even while collapsed, `.thinking-live-step` shows what the agent is doing right now (`flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap`). Body one timeline: thought · `.thinking-tool` · `.thinking-progress` · `.thinking-stall` · `.thinking-fail` (each step clear and readable when expanded). Default collapsed; first content opens; stall/fail force-open once. After success: fold inside `.bot` collapsed (clear `.thinking-live-step`); after fail: stay open with 「已停住」. No dashboard progress bar |
| session running dot | Background keep-alive indicator in `#pulse-sessions-list` | `.session-item[data-running="true"]` renders a 7px creek-cyan breathing dot `.session-running-dot` (`--session-running-dot: #2BB8C4`, `aria-hidden="true"`, `title`/`aria-label` includes 「后台执行中」) on the right edge; switching back seamlessly resumes the live stream & `#thinking-row`. `prefers-reduced-motion: reduce` keeps a crisp static dot |
| disabled | Busy | Send fades to 0.45 only when actually disabled at rest |

Hover: fill/border only, 180ms. Focus: 2px creek ring, 2px offset. No translateY.

### Pills (status, not nav)

| State | Label | Color | Where |
| --- | --- | --- | --- |
| live off | 微点 · 主网交易关闭 | quiet abyss | header dots → light-glass popover |
| live on | 同一微点 · 主网交易开启 | pepper | same |
| kill armed | 微点 · 停机待命 | quiet abyss | same |
| kill tripped | 微点 · 已停机 · {reason} | pepper + banner | same + `role=alert` |
| quote all | 微点 · 关注行情 · 全部已订阅 | creek-cyan `#2BB8C4`/`#0E7490` | header tape dot + popover（币安已连 + 盈透 TWS 已连） |
| quote partial | 微点 · 关注行情 · 部分订阅 | warm amber `#D97706` | header tape dot + popover（分两行如实写币安/盈透状态，禁写「已订阅」） |
| quote stopped | 微点 · 关注行情 · 未开启 | quiet abyss | header tape dot + popover |
| currency | 微点 · USD/CNY | quiet abyss | popover switch; no header slider |
| sim | 模拟实盘 / 模拟实测中 | creek wash chip | 已冻住买卖的策略包（板块头/卡面/审视层）。尘埃云未升的行不用这枚芯片冒充已冻住。独立 `#mod-paper` 已废 |
| pinned | 已钉住（右上钉图标） | pin/thumbtack **12–14px** top-right, creek or ink, **no fill/pill**; **no** 「pin / 已 pin」; `aria-label`/`title`「已钉住」 | Confirmed packs only; Pulse greeting + sleeve belt. Sleeve SVG on section head when pinned. Action copy on `#asteroid-pin` OK |
| rejected | 拒绝 | pepper wash chip | 尘埃云行或复盘，必须带文字 |
| promote pending | 升为小行星待确认 | muted wash + weight, not color-only | 只在尘埃云行；不是棋盘卡 |
| promoted | 已升为小行星 | quiet chip | 确认之后的尘埃云行 |

Status marks are **dots** (not a mixed icon+slider strip). Interactive dots (currency) open a light-glass popover; readout dots explain state only — cannot enable live or trip kill from the chrome. Words live in the popover, `aria-label`, and `title`. Do not encode status with color alone. Tape / kill / live use quiet vs pepper fill on the same 6px dot language.

### Dialog (kill)

Glass sheet on a foam scrim. `role="alertdialog"`. Confirm is pepper, on the right. Esc / 取消 / backdrop closes without POSTing.

### Dialog (`#llm-dialog` 模型接口 · 2026-12-26)

L3 light-glass `.dialog.glass` on the same foam scrim (`max-width: 420px`, `border-radius: var(--radius-sheet)`, `role="dialog"`, `aria-modal="true"`, ≥44px controls, `prefers-reduced-transparency` falls back to `--color-surface` + solid border; zero dark terminal or opaque brick).

- **`#llm-provider` 底座预设（6 项）：** `grok`（「Grok」，默认 `https://api.x.ai/v1`）· `deepseek`（「DeepSeek」）· `gemini`（「Gemini」，默认 `https://generativelanguage.googleapis.com/v1beta/openai`）· `openrouter`（「OpenRouter」，默认 `https://openrouter.ai/api/v1`）· `compatible`（「兼容接口」）· `rules`（「本地规则」）。切换主流预设时自动回填默认地址，切换 `compatible` 清空地址，切换 `rules` 禁用地址/模型/钥匙/读取按钮。
- **`#llm-base` placeholder：** 更新为 `https://api.x.ai/v1`。
- **`#llm-note` 读取模型失败大白话提示（`role="status"` `aria-live="polite"`，文字为主、不单靠颜色）：**
  - `401` / `403`：钥匙无效或权限不足（附 `HTTP 401` / `HTTP 403`）。
  - `402`：该接口余额或额度不足，请充值或换一把钥匙。
  - `404`：接口地址缺少路径后缀，例如 Gemini 填 `https://generativelanguage.googleapis.com/v1beta/openai`，Grok 填 `https://api.x.ai/v1`。
  - 网络不可达：检查网络或代理设置。
- **边界声明与工具标签：** 换底座或保存钥匙只写本机 `.env`，绝不打开主网或改动停机限额。脉冲思考流与工具标签 `TOOL_ZH` 同步纳入权限化沙箱重置：`propose_sandbox_reset` → `"报备重置模拟账"`、`grant_sandbox_reset` → `"准许重置模拟账"`（两步报备与人审准许，仅作用于模拟账，三条资产线不混仓）。

### In-thread approval card & audit dialog (Recursive Self-Improvement)

- **Pulse in-thread L3 glass approval card (`.self-improve-card`):** Triggered via dialogue or suggestion chip（「跑一轮递归自我改进」）→ Pulse calls `propose_self_improve` and renders `.self-improve-card` directly in the thread (no large modal dialog). Shows: target scope (three asset lines or named line), resource estimate (time / rounds / tokens / research / backtest), permission scope list, and static honest boundary (`永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。`). Footer actions directly on card: primary **「准许这一轮」** (`.self-improve-card-grant`, creek-700, calls `grant_self_improve`, `live: false`) and ghost **「暂不执行」** (`.self-improve-card-dismiss`). After approval, card updates in-place to `running` (with optional 「停这一轮」) and outputs an expandable stage briefing card `.self-improve-briefing-card` (wins / rejects / gaps). **Checkpoint resume state (`data-state="interrupted"`, Phase 1 Batch 1C):** if interrupted by network loss, timeout, or local restart after SQLite checkpointing, status pill `.self-improve-card-state[data-state="interrupted"]` displays **「已中断」** in warm amber (`--quote-partial-ink` / `--quote-partial-bg` / `--quote-partial-border`, distinct from creek-blue `running` and pepper `failed`), `.self-improve-card-progress` states the interrupt reason + saved steps & last completed step (never opening live), and `.self-improve-card-actions` shows primary **「从断点继续」** (`.self-improve-card-resume[data-action="si-resume"]`, L3 creek primary capsule ≥44px, `POST /v1/self-improve/{stage_id}/resume` → smooth transition back to `running` + resume polling) alongside ghost **「暂不继续」** (`.self-improve-card-dismiss[data-action="si-dismiss"]`, sets `dismissed`). Honors `prefers-reduced-motion` (instant state swap) and `prefers-reduced-transparency` (solid surface fallback). Never POST `/v1/research` from this card. Never label the loop RSI.
- **Spinning 尘埃云 header `#self-improve-status` & audit/schedule sheet (`#self-improve-dialog`):** `#self-improve-status` sits quietly in 尘埃云 header showing current state + latest briefing summary (including `data-stage="interrupted"` →「`递归自我改进 · 已中断`」in warm amber). Clicking it opens the L3 glass sheet `#self-improve-dialog` (`role="dialog"`) for **auditing historical briefings, viewing completed checkpoint steps on interrupted stages, and toggling scheduled runs**: `.self-improve-cadence` (`#self-improve-schedule`「按间隔报备」+ `#self-improve-interval` 1 小时 / 6 小时 / 24 小时 / 7 天 + explicit human opt-in `#self-improve-standing`「已授权范围内定时开工」), `#self-improve-pause` / `#self-improve-stop`, `#self-improve-horses` (pending horses, human grant only), `#self-improve-briefing` history. `#self-improve-live` stays **unchecked + disabled** — never a live-enable control. Never draw Grok Bot here or on the asteroid sheet.

### Charts (RSI)

Oscillator 0–100 per 资产线. Labels 超卖 / 中性 / 超买 required. Recursive Self-Improvement is never a ring or a sparkline. Background context capacity never uses an RSI oscillator or a permanent composer ring.

---

## Motion

- Pulse ↔ Spinning: View Transitions / cross-fade scale morph (`460ms --ease-liquid`). Fallback: 280ms opacity if API missing.
- Tactile spring (`--ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1)`): all buttons, capsules, `.mode-thumb`, and `.asteroid-card` press-shrink quickly (`85–90ms`) and spring-rebound on release; hover lifts `.asteroid-card` `3–4px`.
- `.mode-thumb` translucent droplet: press swells `scale(1.06, 1.08)`; slide stretches `scaleX(1.10) scaleY(0.94)` then springs into place (`320ms`).
- Sputnik `#page-datawarehouse[data-surface="sputnik"]` slides in from the right (`28px`, `--ease-liquid`); sheet `.sheet-dialog` scales up centered (`--ease-spring`).
- Empty Pulse → first message: composer docks (same named element).
- Thinking pulsar: orb core still; lighthouse beam 1.8s `--ease-liquid`. Not a spinner ring. Thread wait is a **「思考中 / 执行中 / 已停住」 disclosure** with progress/stall/fail rows inside, not an orb alone and not a dashboard bar.
- Expand/collapse: 180ms chevron; instant if reduced motion. `details.thinking` collapsed by default (wait and after reply).
- `prefers-reduced-motion: reduce` → no VT, no aura drift, no orb breathe, pulsar beams freeze (star stays), RSI needle sits at last; `.self-improve-card` and `.pulse-context-notice` appear instantly; `.session-running-dot` stops breathing and stays a crisp static creek-cyan dot.
- `prefers-reduced-transparency: reduce` → glass becomes opaque `--color-surface`; ignore blur (including `.self-improve-card`, `.pulse-context-notice`, and `#sputnik-quote-stream`).
- Animate at most the morph + the orb + ambient `.aura` drift. Do not stagger the board.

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
- ❌ Emoji as icons; external/CDN sleeve logos; visible status chip 「pin / 已 pin」; procedural rocks or candy CSS spheres as 小行星; painting the photograph with sleeve color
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
- ❌ Keeping permanent `#pulse-context` ring, `#pulse-self-improve`, `#pulse-quote-stream`, or `#pulse-membership` buttons on `#composer` / `.composer-chrome`; forcing a full modal dialog for Pulse recursive self-improvement proposals instead of in-thread `.self-improve-card`
- ❌ Labeling `quote_stream.state === "partial"` (e.g., Binance connected while IBKR TWS is disconnected) as 「已订阅」 in Sputnik or header status popover; hiding channel disconnect truth; live-green or pepper "on" lamp for quote stream
- ❌ Squeezing `#chrome-assets-pop` into a narrow ~160px vertical strip or letting minus signs / currency values wrap onto two lines; hiding current running step when `#thinking-row` is collapsed; omitting `.session-running-dot` on background-running sessions in `#pulse-sessions-list`
- ❌ Spinning board module `#mod-mining-universe` / 「挖因子宇宙」exhibition; `#mod-tape` on `.board` (migrated to Sputnik); `"tape pulse"` / `assets` / `paper` grid areas; historical membership as a main-board module
- ❌ UI copy 「选股宇宙」「关注 · 出票」「按因子出票」「数据后台」（UI unified to 斯普特尼克 while backend route keeps `/v1/datawarehouse`）; rendering `tape.picks`; three per-sleeve solid-white `.tape-add` inputs; stacked multi blue frames on `#tape-search-form`; rendering synthetic fake prices / change% / sparklines in watchlist **or** inside `#tape-suggest`; fake OHLC candles when real bars are missing; mixing backtest fills (`next_bar_close`) and second-sandbox fills (`next_bar_open_plus_costs`) on the same chart view; dark terminal chart theme or external CDN script for Lightweight Charts; hotspot/荐股榜 as suggest; opening live or auto quote-stream from suggest; native `alert()` for watch errors; a second backtest chart; 「还不会进回测」; untested asteroids occupying the board; dust one-click 「导入并开赛」; `trial_run` paths on any surface
- ❌ Watchlist remove buttons visible at rest (must stay hidden until 编辑 mode); cross-sleeve drag reorder; using `#sputnik-intel` notes or `#sputnik-fundamentals` for promotion or historical backtesting
- ❌ Membership entry that one-click pulls ~9000 names, opens live, or changes kill/limits
- ❌ Waiting as an orb with no clickable 「思考」
- ❌ Pepper abort (abort is not kill)
- ❌ JSON dump / tool-list `ol` for 思考; body is readable prose
- ❌ Invisible focus, missing `cursor: pointer`, hit targets &lt; 44px
- ❌ Pirated Netflix Sans / SF font files

---

## Pre-delivery checklist

- [ ] Pulse wait = small rotating pulsar + clickable collapsed 「思考中/执行中/已停住」 + single-line ellipsis live step `.thinking-live-step` in `<summary>` + clear progress/stall/fail rows when expanded + 中止 + 改; background-running sessions in `#pulse-sessions-list` show `.session-running-dot` (`[data-running="true"]`, static under reduced motion); no module grid / no dashboard progress bar
- [ ] Header `#chrome-assets-pop` = compact L3 liquid-glass card (`width: min(376px, calc(100vw - 24px))`, right-aligned to dot), header「资产」+「只读摘要 · 不开主网、不下单」, 3 sleeves in clean 2-row left/right layout, bottom single-row「分账合计 · 仅展示」, all amounts & minus signs strictly `tabular-nums; white-space: nowrap` (never wrap)
- [ ] Pulse has **no** module grid / market columns / tables / input placeholder; subtitle is 1 short sentence (`研究策略、查明细或调停机，默认模拟实盘`); minimal suggestion chips `.pulse-suggestions` (not a toolbar) may include 「跑一轮递归自我改进」
- [ ] Pulse greeting orb ≠ asteroid photos (creek glass sphere vs circle-cropped planet)
- [ ] Pulse empty: orb + composer still centered; sessions overlay only 新对话; `.composer-chrome` keeps `#pulse-model` only (tooltip surfaces silent context capacity); permanent `#pulse-context` ring, `#pulse-self-improve`, `#pulse-quote-stream`, `#pulse-membership` removed; `.pulse-context-notice` appears in-thread **only** on real pruning / distillation / folding; `#pulse-goal` hidden until session goal; no coaching panel
- [ ] Pulse goal strip: proposed/start_ready shows 准许+清除; need_start (blind replay) shows start chips only +清除; running shows summary+暂停+清除; paused shows 继续+清除; done/none hidden; 准许 never means live; replay chips = 冻结点 / 自选日起 / 蒙眼重放到现在; thinking still owns progress/stall/fail
- [ ] Recursive Self-Improvement: Pulse dialogue / suggestion chip calls `propose_self_improve` → in-thread L3 glass `.self-improve-card` (target + resource quote + scopes + static `永不赋予：改停机和限额…` + direct 「准许这一轮」 / 「暂不执行」, no large modal) → updates in-card running state → supports `data-state="interrupted"` warm-amber checkpoint resume (`.self-improve-card-state`「已中断」, `.self-improve-card-progress` saved step summary, `.self-improve-card-resume[data-action="si-resume"]`「从断点继续」→ `POST /v1/self-improve/{stage_id}/resume`, `.self-improve-card-dismiss[data-action="si-dismiss"]`「暂不继续」) → expandable `.self-improve-briefing-card`; Spinning 尘埃云 header `#self-improve-status` (incl. `data-stage="interrupted"`「递归自我改进 · 已中断」) opens `#self-improve-dialog` for historical briefing audit, completed checkpoint steps & human-consented schedule (`#self-improve-live` unchecked + disabled)
- [ ] Spinning **尘埃云**: gate 准许进目录 → `.dust-backtest` (same renderer `paintBacktest` as `#sec-backtest`, incl. local Lightweight Charts OHLCV + markers + synced subcharts, no second chart) → confirm 升为小行星; readable backtest or season line required; 「对照：{名}」; `#dust-goto-pulse-season` does not start a season; `#self-improve-status` capsule in header, full name 递归自我改进
- [ ] Backtest / replay K-line (`paintBacktest`): local `/vendor/lightweight-charts.standalone.production.js` (no CDN); light-creek transparent canvas (no dark terminal); `#0E7490`/`#2BB8C4` up/buy (`买`) & `#E23D28` down/exit (`平`/`止`) shape+text double encoding; top symbol pills + view switch (`全窗口` / `时段留出（后 1/5）` / `冻住后实测` frozen-only); full OHLCV (no 96-bar downsampling) + 1/5 holdout line + honest execution-clock tooltip (never mix clocks); synced indicator & 4-net-curve subcharts; clicking trade row centers & highlights chart; missing candles show honest gap sentence (no fake candles)
- [ ] Asteroid sheet actions: **钉住** · 保存 only (`#asteroid-pin` action copy OK; card top-right pin glyph no fill; no 「已 pin」). No `#asteroid-mine`, no 重新对照, no `#asteroid-grokbot`, no second「关注」tier
- [ ] Pulse empty: asteroid cards only for **pinned** confirmed packs; **top-right pin icon** (no fill) not 「已 pin」 text; untested drafts / unpinned do not render in greeting row; else orb + composer
- [ ] Spinning asteroids: three sleeve sections (`已升级的策略包；点开看回测、假设与模拟实测`); pinned always visible (top-right pin); collapsed `已收起 (n) ›` on sleeve head right; empty sleeve = 52px dashed strip `.asteroid-empty-strip` (`暂无露出的小行星 · 在尘埃云回测后可升格`); zero `.asteroid-sleeve-foot` disclaimers; sleeve badges = BTC ₿ / Nasdaq ribbon N / G2 `#0A1B2E` double-page+chart+`$`coin+up-arrow (`us-future-contract.svg`) on section heads; no `#mod-paper`; no 个人资产 board module; `#chrome-assets-dot` read-only
- [ ] Board grid: three full-width rows `asteroids` → `factors` → `pulse` (no `#mod-tape`, no `tape pulse`, no `assets`/`paper` areas); compact `#pulse-slot` full-width
- [ ] Asteroid cards equal 140×168 (L2 glass + `--gx/--gy`); pinned → top-right pin only (no fill; no stacked sleeve mark); sleeve SVG on section head; title scrolls, no ellipsis; **photo rim = no stroke, soft shadow ≤2px only**
- [ ] Mode switch = inset groove + translucent droplet `.mode-thumb` (hit ≥44, tab ≥120, press `scale(1.06,1.08)`, slide `scaleX(1.10) scaleY(0.94)`, spring `--ease-spring`; reduced-motion instant)
- [ ] Sunlit Creek + Liquid Glass L3/L1/L2 (no opaque white bricks, no blue module tint); unified `.chrome-dock` (`1fr auto 1fr`) in both Pulse and Spinning with P2 brand (`pulsar-star-core.jpg` + `pulsar-p2.svg`) and `#chrome-datawarehouse[data-surface="sputnik"]` (collapsed `S1` icon capsule by default in both Pulse and Spinning; smoothly expands「斯普特尼克」only while `html[data-view="datawarehouse"]` / `aria-pressed="true"`, collapsing to `S1` ≤900px)
- [ ] Spinning click expands L3 sheet (same planet, stronger bulge still within **2px** rim cap + 假设 / 策略 / 回测卷宗 / 挖掘 / 复盘); selected/open uses soft select (glow +5% / halo +10%, no colored solid rim); reduced motion keeps the bulge still; empty sleeve uses 52px `.asteroid-empty-strip`; page still scrolls
- [ ] Header `#chrome-datawarehouse[data-surface="sputnik"]` → `#page-datawarehouse[data-surface="sputnik"]` (route `/v1/datawarehouse` & `?view=datawarehouse` kept; **mutually exclusive top-bar state & minimal exit**: in `html[data-view="datawarehouse"]`, both `.mode-switch` tabs have `aria-pressed="false"`, `.mode-thumb` fades/shrinks out `opacity: 0; scale(0.92)` [instant under reduced motion], only `#chrome-datawarehouse` is `aria-pressed="true"` and expands「斯普特尼克」label; no in-page `#datawarehouse-close` button — exit via top-bar Pulse/Spinning capsules or `Escape` returning to `sputnikReturnMode`; `.dw-lede` `市场环境、关注名单、档案覆盖与投研留痕（只读）`; zero `.dw-note`; side note `旁路归档与研究主档隔离存放`): L1 light-glass modules (`#sputnik-market-watch` with 3-sleeve regime + `#tape-search-form` + `#tape-suggest` + `.sputnik-watch-head` hosting 3-state honest `#sputnik-quote-stream` beside 「编辑」 [`stopped`「实时行情」 / `all`「关注行情 · 已订阅」creek-cyan dot / `partial`「部分订阅」warm-amber dot + `#sputnik-quote-detail`「仅币安已连 · 盈透 TWS 未通」+ expandable `not_subscribed`] + `#tape-watchlist` edit mode [no remove `✕` until 编辑; supports custom+seed removal & intra-sleeve drag reorder & save]; `#sputnik-archive` [`#dw-membership` + `#dw-coverage` + `#dw-side`]; `#dw-gaps` [each sleeve `<h3>` → `#dw-gap-latest-{sleeve}` (`.dw-gap-latest`, `数据最新到 YYYY-MM-DD` / `数据最新到 —`, `tabular-nums`, lighter creek hairline than `.dw-overlay-state`) → `#dw-gaps-list-{sleeve}` + `#dw-overlay-{sleeve}`, and `.dw-gap-when` side-by-side `日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD` when `data_latest_as_of !== as_of` without inventing new catch-up jargon]; `#sputnik-intel` with「仅作研究笔记 · 不作晋升依据」& append note; `#sputnik-fundamentals` honest PIT gap notice); strict 3-tier tape honesty (no synthetic quotes/sparklines); no `#tape-markets` / `#tape-movers`; no Sputnik module inside Pulse composer; no one-click backfill / live from page
- [ ] Header tape micro-dot & popover sync two-channel honesty (all / partial / stopped; Binance public stream & IBKR TWS listed separately; never label `partial` as 「已订阅」)
- [ ] Historical membership stays read-only dialogue ask (`#pulse-membership` removed from composer); `#fact-membership` kicker「历史成员表」; no trial_run; no full-roster pull from UI
- [ ] Phase 2 Batch 2C read-only surfaces: Sputnik `#sputnik-research-lineage` (`#sputnik-feature-coverage` from `GET /v1/datawarehouse/features` with honest empty「尚无特征缓存，绝不填 0 伪造」; `#sputnik-lineage-list` from `GET /v1/research/lineage` read-only with zero one-click race/order buttons) + Pulse in-thread L3 glass fact cards `#fact-cross-sectional` (`未下模拟成交 · 主网保持关闭`), `#fact-portfolio-risk` & `#fact-research-loop` (read-only, never touch kill limits or live, zero forbidden jargon, ≥44px interactive targets, reduced-motion & reduced-transparency honored)
- [ ] Phase 3 Batch 3C read-only surfaces: Pulse in-thread L3 glass fact cards `#fact-rolling-ml` (`train_rolling_model`), `#fact-literature` (`mine_literature_hypotheses`), `#fact-agent-evals` (`run_agent_evals`) aligned with `width: min(100%, 560px)`, `border-radius: 20px`, `padding: 16px 18px`, color+text double encoding, honest degraded messages without fake metrics, fixed statements; Sputnik `#sputnik-research-lineage` header `.lineage-runtime-strip` (`#sputnik-ml-backends` via `GET /v1/ml/backends`, `#sputnik-eval-summary` via `GET /v1/evals/latest` with honest 「尚未运行科研自检」, and `≥44px` ghost capsule `#sputnik-eval-run` 「跑科研自检」 via `POST /v1/evals/run` in offline sandbox without touching live, orders, or quote stream); reduced-motion & reduced-transparency honored
- [ ] Phase 4 Batch 4C + 2026-12-25 read-only surfaces: Pulse in-thread L3 glass fact cards `#fact-oms-reconcile` (`oms_execution_status` / `reconcile_and_slippage_check`, fixed note「第二沙箱只读对账 · 绝不私改账本、不下单、不开主网」), `#fact-canary-readiness` (`canary_readiness_check`, 6-item `.readiness-check-list` → `.readiness-check-row` reusing `.eval-case-dot`, fixed note「只读准入体检 · 初始灰度建议 1%–5% · 主网双开关仍须线下人工开启」), and dual-layer `#fact-agent-evals` (`layer: "kernel" | "behavior" | "all"`, `.eval-layer-tag`「内核自检 / 行为自检 / 全层双检」, `B1–B5` Chinese labels incl. `communication_quality`: `"自然沟通与去废话"`, compatible with both `4/4` & `5/5` passing); Sputnik `.lineage-runtime-strip` adds read-only `#sputnik-exec-summary` (`GET /v1/execution/reconcile` + `GET /v1/execution/readiness`) and `≥44px` ghost capsule `#sputnik-eval-behavior-run`（「跑行为自检」→ `POST /v1/evals/run?layer=behavior`）with zero 7th large module, zero order ticket, zero mainnet toggle, clean `≤900px` flex wrap, and full `prefers-reduced-motion` / `prefers-reduced-transparency` fallback
- [ ] `#llm-dialog` & `TOOL_ZH` (2026-12-26): L3 light-glass `#llm-dialog` keeps `#llm-provider` presets `grok` / `deepseek` / `gemini` (`https://generativelanguage.googleapis.com/v1beta/openai`) / `openrouter` (`https://openrouter.ai/api/v1`) / `compatible` / `rules`; `#llm-base` placeholder = `https://api.x.ai/v1`; `#llm-note` distinguishes `401`/`403` (钥匙无效或权限不足), `402` (该接口余额或额度不足，请充值或换一把钥匙), `404` (接口地址缺少路径后缀，附 Gemini / Grok 示例), and network unreachable (检查网络或代理设置); `TOOL_ZH` maps `propose_sandbox_reset`: `"报备重置模拟账"` & `grant_sandbox_reset`: `"准许重置模拟账"` (two-step human consent, paper-only, never opens live)
- [ ] Factor rows start collapsed; paper fills live on asteroid sheet / sleeve head (no `#mod-paper`)
- [ ] Freeze 复盘 headline + 「对照」 = post-cutoff PnL only; no 「含冻住前」 / 「从第一笔算到现在」
- [ ] Post-freeze fills: `button.book-group-head.book-group-toggle` + visible `.book-group-chevron`; first open `aria-expanded=false`; click-only; session memory `Set` (`freeze_id|symbol`); group `.book-group-pnl` from `fills_by_symbol[].net_pnl`; same in asteroid 复盘 (former Spinning freeze panel host)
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
- [ ] 多模型选择、任务分流与 Token 用量（2026-12-26）：`.composer-chrome` 顶排仅留 `#pulse-model`（保留 `#pulse-model::picker-icon` / `#pulse-model::-ms-expand`），按已配置底座 `<optgroup>` 分组 +「本地规则」+ 底部「管理模型与钥匙…」直唤 `#llm-dialog`，悬停 `title` 含当前模型、分流摘要、上下文容量百分比与「换模型不会打开主网」；`#llm-dialog` 升级为 520px–560px 限高平滑滚动 L3 轻玻璃弹窗，完整保留所有既有 DOM ID，内置 `#llm-profiles-bar`（含亮溪水蓝点/浅灰点与 `#llm-profile-clear`）、`#llm-models-picker`（含 `#llm-model-search`、最多 180px 列表与「已加入脉冲 N 个」徽标）、`#llm-routing-section`（`#llm-route-fast` / `#llm-route-reasoning` / `#llm-route-auto`）与只读 `#llm-usage-section`（近 7 天 / 累计切换，空态「还没有模型调用记录。」）；遵循方案甲日光溪水浅色液态玻璃与 `prefers-reduced-transparency` / `prefers-reduced-motion` 回退，绝不做暗黑终端、不铺实心白砖、不用粗蓝实线选中边框
- [ ] A+B+C 联合升级（2026-12-26）：`.bot` 启用安全 Markdown 容器 `.bot-md` 并抽离首行 `.bot-model-tag`（`.user` 保留纯文本 `<pre>`），GFM 表格采用 14px 圆角 L2 轻玻璃 `.bot-table-wrap > table.bot-table`（`tabular-nums`、数值不换行、贴缘 2px 横滑条）；线程新增只读 L3 轻玻璃结果卡 `#fact-universe-screen`（「全池单标的初筛」、4 项 KPI、代表标的预览表与「关注」/「全池」标注、固定边界提示「仅离线沙箱验证，不下单、不开主网。」）；斯普特尼克 `#dw-coverage` 三条资产线新增只读 `.dw-vwap-pill`（`#dw-vwap-crypto_spot` / `#dw-vwap-us_equity` / `#dw-vwap-us_future`）三态诚实展示原生 VWAP 覆盖率，不增易误触大按钮；完整兼容 `prefers-reduced-transparency` 与 `prefers-reduced-motion`

---

## 多模型选择、任务分流与 Token 用量（2026-12-26 增量定稿）

面向 Pulsar 脉冲模式与 `#llm-dialog` 的轻量化增量规范，严格延续方案甲日光溪水浅色液态玻璃（L3 控制玻璃 + L2 内嵌轻玻璃）与苹果清亮质感，不改既有星球与品牌图标，不造突兀新色，不改交易逻辑、晋升数学、停机限额或主网开关。详规见 `pages/pulse.md` 与 `docs/design/interaction.md` §19。

### 脉冲模型选择器（`#pulse-model`）

- `.composer-chrome` 顶排严格保持 **仅有 `#pulse-model` 一个控件**，不在顶排新增齿轮、分流或用量按钮；保留 `#pulse-model`、`#pulse-model::picker-icon`、`#pulse-model::-ms-expand` 选择器与既有轻玻璃胶囊样式（桌面 `max-width` 放宽至 `240px`，命中高 `var(--hit)` 44px）。
- 下拉选项按已配置底座 `<optgroup>` 分组（`Grok` / `DeepSeek` / `Gemini` / `OpenRouter` / `兼容接口`），保留「本地规则」，底部提供「管理模型与钥匙…」直接打开 `#llm-dialog` 并还原下拉选中值。
- 切换模型同时更新当前对话与后续新对话默认模型；切回老对话时保留该老对话各自记录的模型。
- 悬停 `title` 简明呈现当前模型、已配置分流摘要（轻量/推理）与上下文容量百分比，并写明「换模型不会打开主网」。

### 模型接口与多模型管理弹窗（`#llm-dialog`）

- **保留全部既有 DOM ID**：`#llm-dialog`、`#llm-title`、`#llm-provider`（6 个 `<option>` 顺序与文案不变）、`#llm-base`、`#llm-model`、`#llm-key`、`#llm-fetch`、`#llm-note`、`#llm-cancel`、`#llm-save`。
- **L3 轻玻璃限高滚动框架**：宽 `min(544px, calc(100vw - 24px))`（桌面 520px–560px，手机自适应满宽），最大高 `min(88dvh, calc(100dvh - 24px))`；固定头尾 + 中部平滑滚动体 `.llm-dialog-body`（贴缘 2px 细滑条，遵循方案甲 #8 / #9），内部垂直排布 4 个紧凑 L2 轻玻璃分区（`.llm-section`）：
  1. **已保存底座切换条（`#llm-profiles-bar`）**：一行轻透胶囊（Grok / DeepSeek / Gemini / OpenRouter / 兼容接口），已保存且可对话亮溪水蓝点（`--creek-500` 配 `--quote-dot-all` `#2BB8C4` 轻晕），未配置浅灰点（`--ink-3`）；选中态走方案甲 #7 透+虚光+发亮发丝，绝不用粗蓝实线边框；已保存底座时显示轻量「清除钥匙」（`#llm-profile-clear`，`--pepper-700` 幽灵字色）。
  2. **接口配置与常用模型勾选（`#llm-models-picker`）**：点「读取模型」后在 `#llm-model` 下方展开紧凑玻璃选框，内置单层发丝搜索框 `#llm-model-search`、已选数量徽标（`已加入脉冲 N 个`，`--quote-all-ink` `#0E7490`）与 `max-height: 180px` 可滚动多选清单，勾选即同步加入 `#pulse-model` 下拉分组。
  3. **任务分流与子代理模型分配（`#llm-routing-section`）**：默认收起的紧凑 `<details>` 玻璃卡，展开双列（窄屏单列）包含 `#llm-route-fast`（轻量 / 后台模型，说明「上下文整理、网页抓取与页面核验」）、`#llm-route-reasoning`（深度推理模型，说明「深度投研核查与审阅审计」）与默认开启的 `#llm-route-auto`（「脉冲按任务难易自动分配子代理模型」）。
  4. **Token 用量明细（`#llm-usage-section`）**：底部紧凑只读玻璃明细块，默认展示近 7 天汇总与按模型明细（模型名、调用次数、总 Token，`tabular-nums; white-space: nowrap`），支持「近 7 天 / 累计」静默分段切换；无数据时展示「还没有模型调用记录。」。
- **视觉与无障碍回退**：全部新分区沿用既有 `--glass-l3-*` / `--glass-l2-*` / `--ink` / `--ink-2` / `--ink-3` / `--creek-*` / `--quote-*` / `--pepper-*` token；`prefers-reduced-transparency: reduce` 回退实色 `--color-surface` + `--color-border`；`prefers-reduced-motion: reduce` 关闭平滑滚动与弹性过渡；交互控件热区保持 ≥44px。

---

## 脉冲安全 Markdown、全池批量初筛与斯普特尼克原生 VWAP 覆盖率（2026-12-26 A+B+C 增量定稿）

本轮三项前端视觉与交互升级严格延续方案甲日光溪水浅色液态玻璃（L3 / L2 清亮轻透质感），只复用既有 `:root` 语义 token，绝不做暗黑终端、不铺满实心白砖、不用粗蓝实线选中边框，不改动既有星球与品牌图标，主网保持关闭，LLM 不下单，三条资产线分账不混仓。详规见 `pages/pulse.md`、`pages/spinning.md` 与 `docs/design/interaction.md` §20。

- **模块 A · 脉冲回复安全 Markdown 渲染（`.bot` → `.bot-md`）**：
  - 仅脉冲回复气泡 `.bot` 解析白名单安全 Markdown（禁止原始 HTML 与不安全协议链接）；用户输入 `.user` 仍保持纯文本 `<pre>` 不解析。
  - 首行模型标识抽离为 `.bot-model-tag`（12px 柔和次色、单行轻排、下距 6px）。
  - 支持克制字号标题（`h1`–`h4`，其中 `h3` 15px/600、`h4` 14px/600）、有序与无序列表、0.5px 淡发丝分割线、行内加粗、行内淡溪水 `code` 微胶囊、轻透 `<pre class="bot-code">` 多行公式槽，以及内嵌 L2 轻玻璃圆角 **GFM 表格（`.bot-table-wrap > table.bot-table`）**（`border-radius: 14px`、0.5px 溪水发丝边、轻透表头 `--creek-800` 12px/600、单元格 13px `tabular-nums`、左/中/右对齐、数值与百分比不换行、窄屏贴缘 2px 横滑条）。
  - 兼容 `prefers-reduced-transparency: reduce`（退回 `--color-surface` + `--color-border`）与 `prefers-reduced-motion: reduce`。
- **模块 B · 全池单标的批量初筛结构化结果卡（`#fact-universe-screen`）**：
  - 沿用 `.fact-card.glass` 与 `width: min(100%, 560px)`、`border-radius: 20px`、`padding: 16px 18px` 规格。
  - 顶栏显示「全池单标的初筛」+ 资产线/抽样口径徽标 `.screen-scope-tag`（如 `美股 · 分层抽样 15 只` / `美股 · 全池 525 只`）+ VWAP 口径标签 `.screen-vwap-tag`（`原生 VWAP` 溪水青绿 / `部分原生 VWAP` 温和琥珀 / `典型价近似` 淡灰）。
  - 主体包含 4 项紧凑 KPI（测试标的数、正夏普占比、夏普中位数、胜过现任占比，`tabular-nums`）、代表标的预览表 `.screen-top-wrap > table.screen-top-table`（标的、夏普、净回报、最大回撤，按来源轻标「关注」或「全池」）与固定底部边界提示「仅离线沙箱验证，不下单、不开主网。」。
- **模块 C · 斯普特尼克「原生 VWAP 覆盖率」只读胶囊（`.dw-vwap-pill`）**：
  - 置于斯普特尼克 `#dw-coverage` 三条资产线 `<dl class="dw-def">` 正下方，独立 ID：`#dw-vwap-crypto_spot`、`#dw-vwap-us_equity`、`#dw-vwap-us_future`。
  - 三态颜色与文字双写：100% 溪水青绿（`原生 VWAP 100%`）、部分覆盖温和琥珀（`原生 VWAP {n}% · 其余近似`）、0% 旧档淡灰（`VWAP 近似回退`），无档写 `原生 VWAP —`。
  - 纯只读展示，不在斯普特尼克放置易误触的大补齐按钮。

