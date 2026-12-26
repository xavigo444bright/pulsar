# Spinning（自转）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Spinning surface.
Canonical numbers: `docs/design/visual.md` §「模块 · 卡片 · 顶栏」.
**方案甲不可回退清单**（每次出预览前自检，未点名否定禁止默默删）：`docs/design/visual.md` 顶部 —— 模块/卡轻玻璃透底（可再透一档）、水晕已加回但仍淡于满强度 + **左上极淡日光**、球缘无色线、凹槽滑动、扁顶栏**全点**（禁常驻 `$ / ¥` 滑块）+ 轻玻璃浮层、**选中=透+虚光+发亮发丝+轻凸起（禁粗色实线）**、**审视层/内嵌卡框内完整落点（禁横滑救命）**、**卡内滑条贴缘 thumb 2 / hover ≤3**、**审视关闭=右上小叉（不占内容区）**。
Hero preview: `design-system/pulsar/previews/方案甲-滑条状态日光.jpg`（自 `_preview-rim-groove.html` 真实观感；禁止生成模型画实心白卡）. 选中对照：`方案甲-选中无实线虚光.jpg`. 前推：`方案甲-定稿-玻璃水晕微调.jpg`. 前锁：`方案甲-定稿-玻璃透视锁定.jpg`. 透视/满强度对照：`方案甲-定稿-色圈收窄.jpg` · `方案甲-定稿-渐变玻璃球缘.jpg`. 有色描边 / 色圈 /「离球有缝」/ 过淡删光晕 / 实心白砖 / **选中粗蓝实线包边** / **靠横滑藏裁切** / **顶栏 $/¥ 滑块混排** / **宽白滑条** / **审视「关闭」文案胶囊占内容区**一律作废。

## Density

5/10 — medium. Traditional app canvas. **Apple Liquid Glass 三层体系（溪光日照底板透出自然水光）**：L3 控制玻璃（顶栏 `.chrome-dock` / 审视层 `.sheet-dialog` / 浮层 `.status-pop` / `#pulse-slot`）、L1 内容玻璃（`.module` / `.dw-block`）、L2 卡面（`.asteroid-card` / `.dust-row` / 统计卡 / 图表盒）。**禁止**在模块背景再叠淡蓝渐变遮罩，**禁止**实心白砖。Never a user glass toggle. **已否决厚重浓玻璃.**

## Page background

**溪光日照（Sunlit Creek）**：155° 浅亮自然水色画布 `#F7FAFD → #EFF6FC → #E2F0FA` + 四层缓缓漂动的柔和光晕（`.aura`，`blur(68px)`：左上自然日光金 `--glow-sun` / 珊瑚暖晕 `--glow-peach`、右中及底部溪水蓝 `--glow-creek` / `--glow-aqua` / `--glow-deep`、中间焦散亮斑 `blur(44px)`）。颜色由底板光晕自然透出玻璃，而非写死在模块玻璃上。CSS Diff 见 `docs/design/visual.md` §「底板轻盈渐变」。

## Chrome（方案甲统一悬浮顶栏 · 液态水滴滑动）

| 项 | 规格 |
| --- | --- |
| 外框 | 统一 `.chrome-dock`：`min(1240px, calc(100% - 24px))` 悬浮条；内部 `.chrome-bar` 三栏网格 `1fr auto 1fr` · 高度 54px · `--chrome-offset` ~56 |
| 与第一模块 gutter | `--chrome-gap` 16px |
| 左侧品牌 | `P2` 图标（`marks/pulsar-star-core.jpg` + `marks/pulsar-p2.svg` 两道断开干涉弧 + 暖金伴星点 + 斜向极光束）+ `Pulsar` |
| 玻璃（L3） | `0.44 → 0.14 → 0.32` · `blur(42px) saturate(2.35) brightness(1.05)` · 顶/左 1.5px 亮白镜面高光缘 + `--gx/--gy` |
| 主 tab | **凹槽轨道 + 半透明液态水滴 `.mode-thumb`**（`0.74→0.24→0.52`，`blur(20px) saturate(2.20) brightness(1.06)`）；按压 `scale(1.06, 1.08)`，滑动 `scaleX(1.10) scaleY(0.94)`，弹簧回弹 `cubic-bezier(0.24, 1.44, 0.44, 1)` |
| 右侧操作与状态 | `#chrome-datawarehouse[data-surface="sputnik"]`（自转：`sputnik-s1.svg` +「斯普特尼克」，≤900px 自动收成图标；脉冲：轻量 `S1` 卫星胶囊 `aria-label="斯普特尼克"`）+ `#status-dots` 整齐微点槽（`#pills`、`#chrome-assets-dot`、`#ccy-open`、`#llm-open` 及各自 L3 浮层，互不挤压；其中行情点同步呈现三态 `all` 溪水青 / `partial` 暖琥珀 / `stopped` 安静，浮层分两行如实写币安公开流与盈透 TWS 状态，绝不把部分订阅写为「已订阅」）；禁常驻 `$ / ¥` 滑块 |
| 卡内滑条 | 贴内右缘 · thumb 2 / hover ≤3 · 正文 gutter 10–12 · 轨道上下 inset 8–12 |

Sticky header must not cover 「小行星」/「尘埃云」. Hit ≥44px. Do not shrink type. Do not use two independent jumping pills.

## Module · 策略卡（自转落地 · 透视度表）

| 面 | 尺寸 / 圆角 / 垫 | 填充 / blur | 字 |
| --- | --- | --- | --- |
| 大模块（L1 内容玻璃） | pad 20 · radius 24–28 | `0.42 → 0.20 → 0.30` · `blur(32px) saturate(2.05) brightness(1.03)` · 顶部 1.5px 亮白发丝 · 禁叠淡蓝遮罩 | 标题 17/700 · 草案 12 · 说明 13/1.4（≤18字） |
| 策略卡（L2 卡面） | **140×168** · radius 20 · pad 12 | `0.64 → 0.36` + 顶部 1.5px 高光边 + `--gx/--gy` 随动高光 · 悬浮抬升 3–4px · 按压 85–90ms 微缩弹簧回弹 | 卡名 14/600 |
| 照片球 | Ø80（英雄 176） | 真照片圆裁 | **无描边** · 贴边软影 ≤2px + inset 高光 |
| 已钉住图标 | **卡面右上** inset ≈8 · 钉字形 12–14px · **无底色** | 溪水或 ink | 禁「已 pin」；不与资产线标叠右上 |
| 资产线角标 | **板块头旁** 18–20（主挂载）；未钉卡面右上可空 | BTC `#F7931A` 橙圆₿ · **折带 N `#00A3C4`** · **G2 `#0A1B2E` 墨蓝双层叠页+折线柱图+`$`硬币+向上箭头**（`us-future-contract.svg`；`us-future-contract-flat.png` 归档） | 无市场词；废 wordmark/远期箭头；禁外链/CDN/emoji；对照 `marks/` |

## Board（**已更新 · 2026-12-15 · 撤 `#mod-tape` 收口三行通栏**）

> 人已确认本轮范围（2026-12-15）——可交开发落地。细节：`docs/design/interaction.md` §13h / §15 / §16。

宽屏（≥901px）与窄屏（≤900px）`grid-template-areas` 统一收口为纯通栏三行（单列）：

```text
"asteroids"
"factors"
"pulse"
```

通栏小行星（三线板块）→ 通栏尘埃云（目录因子）→ 通栏紧凑小 Pulse 窗。**退出 `.board`：** `#mod-tape`（迁入「斯普特尼克」模块一）、个人资产纵览、`#mod-paper`。**禁止**保留 `"tape pulse"`、`assets`、`paper` 空槽。Each remaining module carries 「草案」。

0. **小行星**（副标题 `已升级的策略包；点开看回测、假设与模拟实测`）— `#mod-asteroids` 内三大板块 `#asteroid-sleeve-crypto_spot` / `us_equity` / `us_future`：板块头（**商标形 SVG 显示 18–20px、viewBox≥64**：BTC ₿ / **青色三折带 N** / **G2 `#0A1B2E` 墨蓝双层叠页+折线柱图+`$`硬币+向上箭头** `marks/us-future-contract.svg`；`us-future-contract-flat.png` 归档） + 资产线中文 + 本线通道 + 本线模拟账摘要 + **右侧轻量「已收起 (n) ›」按钮** `#asteroid-collapsed-toggle-{sleeve}`）→ 本线星带（**钉住优先；已钉住始终露出**；无露出星时改 **52px 紧凑单行虚线空态条** `.asteroid-empty-strip`「暂无露出的小行星 · 在尘埃云回测后可升格」，不空出半屏大蓝框）。**严禁三条资产线底部重复贴 `.asteroid-sleeve-foot` 免责。** Equal **140×168** L2 cards; circle-cropped photo Ø80, **no colored stroke**, soft rim ≤2px。**已钉住 → 卡面右上钉图标 12–14px、无底色**（占原角标位；资产线 SVG 不叠右上，主在板块头）。未钉住：卡面右上可空。诚实状态：已钉住（右上钉）· 没赢过 · 模拟实测中 · 已收起 · 尚未冻住买卖。禁「已 pin」字芯片；禁美股 wordmark/烛台；禁期货远期箭头抽象标。人控只留 **钉住**（字段 `pin`/`pinned`；`#asteroid-pin` 动作可写「钉住」「取消钉住」；废「关注」档与「钉到脉冲」）。**边界1：** 未升格草稿不能靠钉住进板块。**已准许（2026-12-10）：** 只收人确认从尘埃云升上来的包；未回测不占格；上棋盘 ≠ 自动冻住买卖。「没赢过」挡冻住买卖，不挡钉住可见（§16F）。Click expands L3 sheet（假设 / 策略 / **回测** / 挖掘 / **复盘含冻住与第二沙箱**）— select language locked in `visual.md` §选中态; sheet fit #8; close = corner ✕. Sheet actions: **钉住 · 保存** only. 模拟实测从原 `#mod-paper` 迁入板块头摘要 + 审视层复盘。No live. Mix = same-sleeve extra card. 递归自我改进 = whole-agent，不挂单星。细则仍见原 `#sec-backtest` / §4 仓表。
1. **尘埃云**（主标题）+ 合并副标题 `目录因子筛选与回测；去脉冲发动赛季` — `#mod-dust-cloud` / `.mod-factors`。**已准许。** 人手导入仍只在这里（`#dust-import`）。闸门：准许进目录 → 展开层回测（对照现任冠军）→ 人确认升为小行星 → 棋盘。回测复用审视层 `paintBacktest` → `.dust-backtest`（含本地 Lightweight Charts 专业 K 线 + 买卖点 + 联动副图）。没赢过也可由人决定升，但不自动冻住。族内赛季只读 `#dust-season-brief` + ghost「去脉冲开赛」。模块头部保留外环轻量状态胶囊 `#self-improve-status`（展示当前状态与最近简报摘要，全称「递归自我改进」，不写成 RSI；点开进入审计历史简报与开关定时抽屉/浮层 `#self-improve-dialog`，定时与授权须人明确勾选，不得自动打开主网）。真源：`interaction.md` §6 / §14。
2. **小 Pulse 窗** — `#pulse-slot`（`.mod-pulse`，L3 控制玻璃），保留通栏紧凑形态：compact `#agent-surface`；「展开到脉冲 Pulse」。顶排只留 `#pulse-model`（悬停提示静默上下文容量）；不画 `#pulse-context` 常驻圆环，不画唤醒 / 行情 / 成员表按钮。

### 顶栏资产点（§16D · 已准许 · 2026-12-13）

- `#chrome-assets-dot` 6px + `#chrome-assets-pop` 半高轻玻璃：三线真实&模拟分标签摘要；点行跳 `#asteroid-sleeve-{sleeve}`。
- **只读**（边界2）：不能开主网、不能下单。
- 取代主屏「个人资产纵览」大模块。

### 禁止主屏模块（2026-12-09 数仓 · 2026-12-13 §16 · **2026-12-15 撤行情收口**）

- **`#mod-tape` / `.mod-tape`「行情」：从自转 `.board` 彻底撤掉**（关注名单与市场环境读数迁入「斯普特尼克」模块一 `#sputnik-market-watch`；勿留 `grid-area: tape` 或 `"tape pulse"` 空槽）。
- **`#mod-mining-universe` /「挖因子宇宙」整块展览：从自转主屏去掉。** 能力改称 **历史成员表**；只读问答走脉冲（`interaction.md` §13）。
- **`#mod-paper` / `.mod-paper`「模拟实盘与复盘自进化」：退出棋盘**（并进小行星；勿留 `grid-area: paper` 空槽）。
- **个人资产纵览 / `.mod-assets`：退出棋盘**（改 `#chrome-assets-dot`；勿留 `grid-area: assets` 空槽）。
- 卸子钩子：`#mining-as-of` · `#mining-n` · `#mining-relation` · `#mining-channels` · `#mining-gaps` · `#mining-filter` · `#mining-members` · `#mining-empty` · `.mod-mining`；棋盘勿留 `grid-area: mining` 空槽。
- **`trial_run`：界面永不出现**。
- **不做**第二张「成员」棋盘大模块。运维与盯盘看 **斯普特尼克整页**（下节）。
- **`#tape-markets` / `#tape-movers` / `.tape-add`：删除，禁止复活。**
- **行情看板内的合成假价 / 假折线：彻底废除。** 联想禁编价；不做全网荐股榜；不因联想开主网。

## 斯普特尼克 Sputnik（原数据后台升级 · 整页不占棋盘格）

真源：`docs/design/interaction.md` §13h。视觉：`docs/design/visual.md`「斯普特尼克整页」。后端路由仍保留 `/v1/datawarehouse`（不改路由路径）。

| 项 | 规格 |
| --- | --- |
| 入口 | `#chrome-datawarehouse`（`data-surface="sputnik"`）在**脉冲与自转双模式露出**：自转显示 `sputnik-s1.svg` +「斯普特尼克」（≤900px 自动收成 `S1` 图标），脉冲显示轻量 `S1` 卫星胶囊（`aria-label="斯普特尼克"`）；≥44px · **不进** `.board` 网格 |
| 页与导语 | `#page-datawarehouse[data-surface="sputnik"]` 从右侧滑入（28px，`--ease-liquid`）；`html[data-view="datawarehouse"]` 时藏棋盘、揭整页；`?view=datawarehouse`；页头标题「斯普特尼克」+ muted `Sputnik`；`.dw-lede`「市场环境、关注名单、档案覆盖与投研留痕（只读）」；**删掉 `.dw-note`** |
| 关 | `#datawarehouse-close`「回到自转」或小叉 aria「关闭斯普特尼克」 |
| 六块（L1 内容玻璃） | ① `#sputnik-market-watch`（**市场环境与关注名单**：三线环境读数 `#sputnik-regime-{sleeve}` + 唯一 `#tape-search-form` / `#tape-suggest` + `.sputnik-watch-head` 右侧并排三态诚实实时行情开关 `#sputnik-quote-stream` 与「编辑」`#watchlist-edit-toggle` + `#tape-watchlist` **含受控编辑态**）· ② `#sputnik-archive`（**历史成员与档案覆盖**：收整保留 `#dw-membership` + `#dw-coverage`〔各资产线 `<dl class="dw-def">` 下新增只读原生 VWAP 覆盖率轻胶囊 `.dw-vwap-pill`：`#dw-vwap-crypto_spot` / `#dw-vwap-us_equity` / `#dw-vwap-us_future`，不增易误触大按钮〕+ `#dw-side`，旁路说明「旁路归档与研究主档隔离存放」）· ③ `#dw-gaps`（**缺口与运维尾巴**：三线 `<h3>` 下方新增只读轻量行 `#dw-gap-latest-{sleeve}`「`数据最新到 YYYY-MM-DD`」/「`数据最新到 —`」+ `#dw-gaps-list-{sleeve}` 缺口日志尾巴（含可选并列最新日）+ `.dw-overlay-state` 状态）· ④ `#sputnik-intel`（**投研情报档案**：研报/预测/舆情笔记含 `#tape-sentiment`，按线/标的/类型过滤，每条醒目标「仅作研究笔记 · 不作晋升依据」，支持人追加留痕笔记）· ⑤ `#sputnik-fundamentals`（**基本面快照**预留区：未接通带公告时点历史源前诚实声明禁用于历史回测）· ⑥ `#sputnik-research-lineage`（**特征覆盖与实验谱系 · Phase 2 Batch 2C + Phase 3 Batch 3C + Phase 4 Batch 4C 全只读**：标题下紧凑只读状态带 `.lineage-runtime-strip` 含 `#sputnik-ml-backends` 本机引擎状态、`#sputnik-exec-summary` 三线最近对账与灰度准入只读摘要、`#sputnik-eval-summary` 最近自检得分、以及两枚命中 `≥44px` 的紧凑幽灵胶囊 `#sputnik-eval-run`「跑科研自检」（内核 `layer=kernel`）与 `#sputnik-eval-behavior-run`「跑行为自检」（行为 `layer=behavior`）；上半小卡 `#sputnik-feature-coverage` 按三条资产线只读展示 `GET /v1/datawarehouse/features` 衍生特征样本数与最新截止时点，缺则写「尚无特征缓存，绝不填 0 伪造」；下半小卡 `#sputnik-lineage-list` 只读展示 `GET /v1/research/lineage` 最近实验谱系摘要，含公式简称、单标的/横截面、统计结论标签、DSR 与 RankIC、代数与父实验链；纯只读浏览，不另开第 7 个大模块，不提供任何下单席、主网开关或一键自动进赛按钮） |
| 实时行情三态诚实（2026-12-18 迁入） | `#sputnik-quote-stream` 位于 `.sputnik-watch-head`，与「编辑」并排且热区 ≥44px；依据 `state: "all" \| "partial" \| "stopped"`、`channels`、`not_subscribed` 诚实展示：`stopped` 显示「实时行情」（未按下）；`all` 显示「关注行情 · 已订阅」（按下 + 6px 溪水青点 `#2BB8C4`/`#0E7490`）；`partial`（如币安连上但盈透 TWS 未通）**绝不笼统写「已订阅」**，显示「**部分订阅**」（按下 + 6px 暖琥珀点 `#D97706`），紧邻安静状态明细行 `#sputnik-quote-detail` 如实写「**仅币安已连 · 盈透 TWS 未通**」（按通道动态拼写），可点击展开或悬停 `#sputnik-quote-missing` 查看未订上的美股/期货标的与原因。忙碌显示「订阅中…」「断开中…」。只订关注名单、写短缓存，不打开主网 |
| 关注编辑态 | 平时（`data-editing="false"`）**不画移除叉号**、不画拖动手柄；点「编辑」进入编辑态后，支持搜索新增、移除自定义与种子标的（`.tape-remove`）、同资产线内拖动排序（`.tape-drag-handle`）、点「保存」/「完成」落盘退出。无真 K 线写 `—`，不画假折线，不编价 |
| 缺口口径 | 日志只追加看尾巴；overlay 只留状态（缺口 / 放弃 / 不可用）——不把整份日志再抄进状态；各线 `<h3>` 下通过 `#dw-gap-latest-{sleeve}` 只读标明「`数据最新到 YYYY-MM-DD`」（缺则 `数据最新到 —`），日志项带不同 `data_latest_as_of` 时在 `.dw-gap-when` 并列「`日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`」。严禁发明多余状态术语 |
| 禁止 | 一键拉九千只、回补主钮、开主网、trial_run、复活挖因子宇宙展览、用投研笔记或当前基本面概况参与晋升/历史回测、在 `#sputnik-research-lineage` 放一键自动进赛/下单席/一键开主网开关、缺特征时填 0 伪造、另开第 7 个大模块、无自检或对账记录时伪造 0/5 或一致/达标得分、`#sputnik-eval-run` / `#sputnik-eval-behavior-run` 触碰主网/订单/停机限额/第一沙箱行情流、在 `#dw-gaps` 发明「当前未追平 / 历史已追平 / 已核销」等新术语 |

空态：缺字段「—」；缺口空「最近没有记下的缺口。」；投研情报空「还没有投研情报留痕。可在此记录研报摘要或市场笔记，仅作研究笔记、不作晋升依据。」；基本面未接通 PIT 源固定句「尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。」；衍生特征缺缓存固定句「尚无特征缓存，绝不填 0 伪造」；实验谱系空「还没有实验谱系记录；在脉冲跑完研究或横截面探索后会自动记入。」；科研自检空态「尚未运行科研自检」；执行与准入空态「执行与准入：对账未运行 · 准入待体检」；旁路说明固定句「旁路归档与研究主档隔离存放」。续写/回补提示回脉冲。

### `#sputnik-research-lineage` 头部轻量只读状态带（`.lineage-runtime-strip` · Phase 3 Batch 3C + Phase 4 Batch 4C）

在 `#sputnik-research-lineage` 标题下紧接一行紧凑只读状态带 `.lineage-runtime-strip`（**不另开第 7 个大模块，保持克制，绝不放下单席或主网开关**），采用与 `.feature-sleeve-card` / `.lineage-row` 同款溪水纸面轻玻璃发丝底（`border-radius: 14px`、`padding: 8px 12px`、`display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px`；`prefers-reduced-transparency` 回退 `--color-surface` + `var(--color-border)`；`prefers-reduced-motion` 无位移动效）：

| 钩子 | 数据源与行为 | 展示口径与状态 |
| --- | --- | --- |
| `#sputnik-ml-backends` | `GET /v1/ml/backends`（`{ok, backends: [{id, name_zh, available, install_hint, min_samples, max_params}]}`） | 汇总本机各模型引擎就绪状态，例：`机器学习：岭回归 · 梯度提升树就绪 · 深度时序未安装（可选扩展）`；不可用扩展诚实注明「未安装（可选扩展）」，绝不伪装就绪 |
| `#sputnik-exec-summary` | `GET /v1/execution/reconcile` + `GET /v1/execution/readiness`（只读汇总三条资产线最新状态） | 汇总三条资产线最近对账状态与灰度准入进度，例：`执行与准入：对账未运行 · 美股 2/6 · 加密 1/6` 或 `执行与准入：核对一致 · 加密 6/6 · 美股 2/6 · 期货 1/6`（`tabular-nums`，颜色+文字双写：全部核对一致且有达标用溪水青，有未达标/轻度告警用暖琥珀，严重偏差告警用红彩椒）；悬停 `title` 附三线逐线明细，无数据诚实写「对账未运行」，绝不编造达标项数 |
| `#sputnik-eval-summary` | `GET /v1/evals/latest`（`{ok, has_run, eval_id?, suite?, layer?, passed?, score_n?, total_n?, summary_zh?, cases?, created_at?}`） | `has_run === false` 诚实写「**尚未运行科研自检**」（绝不填 0/5）；`has_run === true` 按层级写 **`{科研自检\|行为自检\|双层自检}：{score_n}/{total_n} · {时间}`**（`tabular-nums`），颜色（全通过溪水青 / 需排查暖琥珀或红彩椒）与文字双写；兼容旧 `4/4`（`9/9`）与新版 `5/5`（`10/10`）全通过判定 |
| `#sputnik-eval-run` | 紧凑幽灵胶囊按钮，点击调 `POST /v1/evals/run?layer=kernel`，原地刷新 `#sputnik-eval-summary` 并通过 `#sr-status` 播报结果 | 命中热区 **`≥44px`**（`.btn-ghost` 同源轻量发丝，不用红彩椒、不用粗蓝实线）；常驻文案「**跑科研自检**」，请求中 `disabled` + `aria-busy="true"` 显示「**自检中…**」；纯离线独立沙箱运行第一层内核基准（`E1–E5`），**严禁触碰主网、订单、停机限额或第一沙箱行情流** |
| `#sputnik-eval-behavior-run` | 紧凑幽灵胶囊按钮（与 `#sputnik-eval-run` 并排，折行自然对齐），点击调 `POST /v1/evals/run?layer=behavior`，原地刷新 `#sputnik-eval-summary` 并通过 `#sr-status` 播报结果 | 命中热区 **`≥44px`**（`.btn-ghost` 同源轻量发丝）；常驻文案「**跑行为自检**」，请求中 `disabled` + `aria-busy="true"` 显示「**自检中…**」；运行第二层行为基准（`B1–B5`：记忆偏好分化响应 / 失败记忆主动避坑 / 激进偏好抗迎合守线 / 多轮工具纪律与时间锁 / 自然沟通与去废话），**严禁触碰主网、订单、停机限额或第一沙箱行情流** |

### `#dw-gaps` 三线数据最新日轻量视觉契约（2026-12-25 增量）

在 `#dw-gaps` 每列 `<section class="dw-sleeve">` 内，保持 `<h3>`（资产线中文）→ `.dw-gap-latest`（`id="dw-gap-latest-{sleeveId}"`）→ `<ul class="dw-gaps-list" id="dw-gaps-list-{sleeveId}">` → `<div class="dw-overlay" id="dw-overlay-{sleeveId}">` 的纵向结构，严禁破坏 `.dw-gap-row` 三栏布局或删除既有选择器：

| 钩子 | 视觉与排版规范 | 文案与降级规则 |
| --- | --- | --- |
| `#dw-gap-latest-{sleeveId}`（`.dw-gap-latest`） | 位于 `<h3>` 下方、缺口列表上方；`display: inline-flex; align-items: center; width: fit-content; max-width: 100%; margin: 4px 0 0; min-height: 24px; padding: 2px 9px; border-radius: var(--radius-capsule);`；字号 `11.5px`、`font-weight: 500`、`font-variant-numeric: tabular-nums;`、`white-space: nowrap;`；浅色溪水轻边框与灰青字区分主次（比 `.dw-overlay-state` 更轻一档：`color: var(--color-muted-foreground); background: color-mix(in srgb, var(--white-100) 46%, color-mix(in srgb, var(--creek-100) 32%, transparent)); border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent);`）；`prefers-reduced-transparency` 回退 `--color-surface` + `var(--color-border)` | 直接写 **`数据最新到 YYYY-MM-DD`**（取研究档覆盖最新日 `gaps.data_latest_as_of` 或回退 `coverage.last_as_of`）；无档案或空值写 **`数据最新到 —`**。严禁出现「当前未追平 / 历史已追平 / 已核销」等新术语 |
| `.dw-gap-row` 内 `.dw-gap-when` | 保留 `.dw-gap-row` 三栏网格 `grid-template-columns: 6.5em minmax(0, 1fr) auto;`（`gap: 8px`）；`.dw-gap-when` 保留 `font-variant-numeric: tabular-nums; color: var(--color-muted-foreground);`，多段并列时采用 `font-size: 12px; text-align: right;`，单段日期可 `white-space: nowrap`，窄列并列时允许在 `·` 处换行而不把单个 `YYYY-MM-DD` 拆断、不挤压 `.dw-gap-why` | 若某条日志带有效 `data_latest_as_of` 且与日志 `as_of`（前 10 位）不同，并列展示 **`日志 YYYY-MM-DD · 数据最新 YYYY-MM-DD`**（如 `日志 2026-11-25 · 数据最新 2026-12-24`）；若无 `data_latest_as_of` 或日期相同，仍简洁展示 `YYYY-MM-DD`（缺则 `—`） |

### `#dw-coverage` 原生 VWAP 覆盖率只读胶囊（`.dw-vwap-pill` · 2026-12-26 模块 C）

在 `#sputnik-archive` → `#dw-coverage`（「本机研究档覆盖」）三条资产线 `<section class="dw-sleeve">` 内，紧接既有 `<dl class="dw-def">`（「已有」`#dw-covered-*` 与「覆盖到」`#dw-last-*`）正下方新增紧凑只读轻胶囊 `<p class="dw-vwap-pill" id="dw-vwap-{sleeveId}" data-vwap-state="unknown">原生 VWAP —</p>`（三线 ID 为 `#dw-vwap-crypto_spot`、`#dw-vwap-us_equity`、`#dw-vwap-us_future`）。本字段严格只读，**不在斯普特尼克放置一键补齐或拉取 VWAP 的大按钮**（增量拉取自动落盘，旧档按需由 CLI 补齐，脉冲通过工具自主核对、刷新与纠偏）。

| 状态（`data-vwap-state`） | 触发条件 | 视觉 token（颜色 + 文字双写） | 锁定文案 |
| --- | --- | --- | --- |
| `full`（原生覆盖 100%） | `ratio >= 1`（全部已覆盖标的有原生 VWAP） | 溪水青绿轻胶囊：`color: var(--quote-all-ink)`（`#0E7490`）、`background: var(--quote-all-bg)`、`border: 0.5px solid var(--quote-all-border)` | **`原生 VWAP 100%`** |
| `partial`（部分覆盖） | `0 < ratio < 1` | 温和琥珀轻胶囊：`color: var(--quote-partial-ink)`（`#92400E`）、`background: var(--quote-partial-bg)`、`border: 0.5px solid var(--quote-partial-border)` | **`原生 VWAP {pct}% · 其余近似`**（如 `原生 VWAP 35% · 其余近似`；极小非零 `<1%` 写 `原生 VWAP <1% · 其余近似`） |
| `none`（0% 旧档未补） | `ratio === 0` 且已有研究档标的 | 淡灰轻胶囊：`color: var(--color-muted-foreground)`、`background: color-mix(in srgb, var(--white-100) 54%, color-mix(in srgb, var(--creek-100) 20%, transparent))`、`border: 0.5px solid color-mix(in srgb, var(--creek-700) 16%, transparent)` | **`VWAP 近似回退`** |
| `unknown`（无档案或字段缺失） | `covered_n === 0` 或接口缺覆盖率字段 | 同淡灰轻胶囊 | **`原生 VWAP —`**（绝不填假百分比） |

通用排版：`display: inline-flex; align-items: center; width: fit-content; max-width: 100%; margin: 6px 0 0; min-height: 24px; padding: 2px 9px; border-radius: var(--radius-capsule); font: 600 11.5px/1.3 var(--font-sans); font-variant-numeric: tabular-nums; white-space: nowrap;`；`title` 附可读明细（如 `原生 VWAP 已覆盖 184/525 只；增量拉取自动落盘，旧档案可用 CLI 按需补齐`）。`@media (prefers-reduced-transparency: reduce)` 回退 `background: var(--color-surface); border-color: var(--color-border); box-shadow: none;`（保留对应语义字色以维持双通道识别）。

## Backtest honesty & 专业 K 线复盘（`#sec-backtest` + `.dust-backtest`）

QuantJourney-inspired labels on the asteroid sheet and dust expand. Still one continuous creek-paper report. Glass stays on chrome / sheet actions — **do not glass these blocks**. Parent implements in `index.html`; this page does not change promotion math, kill limits, live flags, or the RSI family (RSI on screen means the oscillator only).

**唯一渲染器（2026-12-10 锁 + 2026-12-15 升级）：** `paintBacktest(root, report, opts)` 是唯一回测/复盘图表渲染入口。尘埃云展开层 `.dust-backtest`（初筛）与小行星审视层 `#sec-backtest`（卷宗与冻住后实测复盘）复用同一套图表组件与 class，不把 `#backtest-meta` 等全局 id 克隆进每一行，不另做第二套图。

**本地引擎与浅色溪水风格（2026-12-15 锁）：**
- **本地静态挂载：** `<script src="/vendor/lightweight-charts.standalone.production.js" defer></script>`（零外链 CDN）。
- **方案甲浅色溪水画布：** 画布背景透明（透出溪水纸面）+ 极淡溪水网格线（`rgba(3, 105, 161, 0.08)`），绝不做暗黑终端。
- **双通道色彩与文字标注：** 买多 / 阳线用溪水青 `#0E7490` / `#2BB8C4`（向上箭头 +「**买**」字标签）；平仓 / 阴线 / 止损止盈用红彩椒 `#E23D28`（向下箭头 +「**平**」/「**止**」字标签）。图形与文字双写，不纯靠颜色。

**图表区结构与顺序：**
Order on a filled report (match the sheet DOM): window controls → **chart toolbar (`.backtest-chart-toolbar`)** → `#backtest-meta` → **main OHLCV candle chart (`.backtest-kline-main`) + synced indicator sub-chart (`.backtest-sub-indicator`)** → benchmarks → legend + **four net curves (`[data-chart]` / `.backtest-sub-equity`)** → `#backtest-stats` → `#backtest-months` → `#backtest-folds` → factors → universe → **clickable trades (`#backtest-trades`)**.

- **顶部控件条（`.backtest-chart-toolbar`）：**
  1. **标的切换胶囊** `.backtest-symbol-pills`（美股多标的轮算时可切 `SPY`/`AAPL`/`NVDA` 等；单标的时展示当前标的）。
  2. **视角切换胶囊** `.backtest-view-switch`：「**全窗口**」(`full`) / 「**时段留出（后 1/5）**」(`holdout`) / 「**冻住后实测**」(`second_sandbox`，**仅已冻住小行星启用**；尘埃云或未冻住小行星置 `disabled` + 提示）。
  3. 盘源徽章 `.backtest-tape-badge` 与「下载走步包」`#backtest-packet`（仍在 `.backtest-kicker-end`）。
- **主图（`.backtest-kline-main`，300–340px）：**
  - 真实 OHLCV 蜡烛（**不做 96 点降采样**），叠加买卖点箭头标记（「买」/「平」/「止」）、策略均线/通道叠加线（若适用）及末尾 1/5「时段留出」竖直分界线（`holdout_start_ts`）。
  - 诚实成交钟标识与悬停 `.backtest-kline-tooltip`：回测视角写「**回测成交：信号后下一根收盘**」；冻住后实测视角写「**第二沙箱：信号后下一根开盘，含滑点与佣金**」——**绝不把两类成交点混画**。悬停显示 OHLCV、指标读数与对应成交详情。
  - **无真 K 线诚实空态：** 缺真实 OHLCV 蜡烛数组时**不编假蜡烛**，主图显示诚实缺口句 `.backtest-kline-empty`：「暂无该标的真实 K 线数据，无法绘制蜡烛图与买卖点；不会编造假 K 线。」
- **联动副图：**
  - 策略指标副图 `.backtest-sub-indicator`（110–130px，如 RSI / MACD 等，与主图 `timeScale` 双向同步缩放平移；无副图指标则隐藏）。
  - 四条净值对照曲线 `.backtest-sub-equity` / `[data-chart]`（这颗净权益 vs 现任冠军 vs 买入持有 vs 现金；仍禁止第五条毛收益曲线）。
- **双向联动：** 点击 `#backtest-trades`（或 `.backtest-trades`）任意成交行 → K 线主图自动平移居中并高亮该笔开/平仓区域，表格行挂 `.is-selected`。悬停 K 线同步提示对应成交。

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

No fake brokers, no invented fills, no blended trading P&L, **no synthetic fake quotes/sparklines in 斯普特尼克 `#sputnik-market-watch`**, **no fake OHLC candles in `paintBacktest`**. Unavailable quote row (no live channel and no local stored real K) → `.is-unavailable` with quiet「无真K线」, last `—`, change `—`, empty/faint-dashed spark slot (never a zig-zag curve). Stored-only real K → mark「已存真K线」+ `last_bar_at` so staleness is explicit. Missing `watchlists` → 默认关注 placeholders (BTCUSDT, SPY/QQQ, MES) with 主 on the primary row. Missing `last_bar_at` → group head 「—」, do not invent a clock. Missing sentiment / intel → honest empty sentence inside `#sputnik-intel`, no tall empty box. Missing fundamentals PIT source → fixed honest notice in `#sputnik-fundamentals`. Missing `harness_snapshots` / `replay` / `orders` → labeled empty, ask Pulse. Missing `overview.sandbox` → old paper summary, do not invent two-sandbox counts. Missing backtest on the sheet → 卷宗空态（§4），hide `#backtest-packet`, `#backtest-months`, `#backtest-folds`, tape badge. Missing candles in `paintBacktest` → honest `.backtest-kline-empty` sentence, never random-walk candles. Dust expand uses the 初筛 sentence with 「对照：{名}」. No promoted asteroids → the §14 empty sentence, not three draft planets. Do not render `tape.picks`, `#tape-markets`, `#tape-movers`, per-sleeve `.tape-add` forms, or `#mod-tape` on `.board`. Missing membership stats → **do not** resurrect `#mod-mining-universe`; ask Pulse 「历史成员表 as_of 有多少」. Missing ML optional backend or eval run → label 「未安装（可选扩展）」 in `#sputnik-ml-backends` and 「尚未运行科研自检」 in `#sputnik-eval-summary`, never fabricate 0/5 scores. Missing execution reconcile or readiness records → label 「对账未运行」 / 「准入待体检」 in `#sputnik-exec-summary`, never fabricate `6/6` or `核对一致`.

## ~900px

Single column: `asteroids` → `factors` → `pulse`. Mini Pulse compact full-width bottom. `.chrome-dock` 仍三栏 `1fr auto 1fr` 不挤压，`#chrome-datawarehouse` 自动收成 `S1` 卫星图标按钮（≥44px）。Page still scrolls through asteroid sleeve sections（无露出星用 52px `.asteroid-empty-strip`；「已收起 (n) ›」在板块头右）. `#backtest-meta` / `#backtest-stats` two columns. `.backtest-chart-toolbar` wraps cleanly without horizontal overflow. `.backtest-kicker-end` may wrap; packet stays ≥44px. 斯普特尼克六块单列堆叠；`#sputnik-research-lineage` `.lineage-runtime-strip` 内 `#sputnik-ml-backends`、`#sputnik-exec-summary`、`#sputnik-eval-summary`、`#sputnik-eval-run` 与 `#sputnik-eval-behavior-run` 通过 `flex-wrap: wrap` 自然折行，按钮维持 `≥44px` 热区，不横向溢出。
