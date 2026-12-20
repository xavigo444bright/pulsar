# Pulsar 视觉规范

实现时只引用 CSS 变量，禁止在组件里写死 hex。三层结构见 `design-system/pulsar/MASTER.md`。

## 方案甲不可回退清单

**每次出预览 / 改视觉前自检。未被人点名否定的项，迭代时禁止默默删掉。**

对照图（玻璃透视已准，人从未否定）：
- `design-system/pulsar/previews/方案甲-定稿-色圈收窄.jpg` — 模块/策略卡透视玻璃看得见
- `design-system/pulsar/previews/方案甲-定稿-渐变玻璃球缘.jpg` — 浅溪底板活力 + 玻璃透底（满强度水晕基准）
- `design-system/pulsar/previews/方案甲-定稿-玻璃水晕微调.jpg` — 当前主推：再透一档 + 水晕加回一档

| # | 不可回退项 | 规格 |
| --- | --- | --- |
| 1 | L1 内容玻璃透底（`.module` / `.dw-block`） | 无色白透磨砂 `0.42 → 0.20 → 0.30` + `blur(32px) saturate(2.05) brightness(1.03)` + 顶 1.5px 亮白发丝；**严禁模块自己再叠淡蓝渐变遮罩**，底板光晕自然透出，禁止实心白砖 |
| 2 | L2 卡面轻玻璃透底（`.asteroid-card` / 尘埃行） | 透亮珍珠光感 `0.64 → 0.36` + 顶 1.5px 高光边 + `--gx`/`--gy` 指针随动高光；禁止实心白砖；禁止死白/死蓝硬切 |
| 3 | 溪光日照底板 + 四层漂动光晕 | `#F7FAFD → #EFF6FC → #E2F0FA`（155°）+ 四层 `blur(68px)` 漂动光晕（左上自然日光金 `--glow-sun` / 珊瑚暖晕 `--glow-peach`、右中及底部溪水蓝 `--glow-creek` / `--glow-aqua` / `--glow-deep`、中间焦散亮斑）；禁止暗黑终端、禁止绿叶/脏灰/紫 |
| 4 | 球缘无有色描边 | 仅贴边软影（blur ≤2px）+ 极淡 inset 高光 + 接触影；禁止色圈 / 色线 / 离球有缝 |
| 5 | 主 tab = 凹槽滑动 + 液态水滴透镜 | inset 凹槽轨道 + 半透明液态水滴透镜 `.mode-thumb`（按压 `scale(1.06, 1.08)` + 滑动 `scaleX(1.10) scaleY(0.94)` + 弹簧回弹 `cubic-bezier(0.24, 1.44, 0.44, 1)`）；不是实心纯白贴片或两颗跳变 pill |
| 6 | 三栏悬浮顶栏 + `#chrome-datawarehouse` 按态展开 | `.chrome-dock` 统一宽度 `min(1240px, calc(100% - 24px))`、`.chrome-bar` 三栏网格 `1fr auto 1fr`（高 54px）；右侧 `#chrome-datawarehouse[data-surface="sputnik"]` 在脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊，仅进入斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时平滑展开「斯普特尼克」文字（≤900px 仍收成图标）；`#pills`、`#chrome-assets-dot`、`#ccy-open`、`#llm-open` 收进右侧整齐的状态胶囊/微点槽（禁常驻 `$ / ¥` 滑块），靠近/点击出 L3 半高轻玻璃浮层（见 #10） |
| 7 | 选中 = 透 + 虚光 + 发亮发丝 + 轻凸起；禁粗色实线 | 小行星 `is-open` 与审视层展开态 **同一套**：更透 fill + 卡内 inset 虚光 + **发亮近白/溪水发丝**（0.5px，不是粗实线）+ 极淡外晕 + **轻 3D 凸起**（短外影 + `translateY(-1px)` 或等价 inset 高光加强）。**禁止**粗色描边、`border: Npx solid` 溪水蓝、`0 0 0 Npx` 实体色环 / 2px 亮蓝环、第二套粗蓝框。锁定数字见「选中态」 |
| 8 | 审视层 / 内嵌卡框内完整落点 | **默认不许靠横滑条救命**。关闭叉、分段 tab、底栏动作必须落在外框内、完整可见。长内容只滚内容区；窄宽 tab 可换行或收缩，禁止裁掉末项还留横条。关闭改 **右上小叉**（见「关闭控件」）；数字见「框内完整落点」 |
| 9 | 卡片内滑条贴缘且细 | 纵滑条 **紧贴滚动容器内右缘**；**不挤正文**（正文与滑条 gutter ≥10–12px）；thumb 默认 **2px**、hover **≤3px**（约为旧 4–6 的一半）；轨道竖直 **克制**（上下 inset，勿顶天立地占满感）。数字见「滚动条样式」 |
| 10 | 状态点 → **半高**轻玻璃小浮层 | 点开/靠近才出说明或切换（币种等）；浮层走 **控制层轻玻璃**（fill 0.20–0.30 · blur ≤28），禁厚砖。**视觉半高**：浮层内边 **5×8** · 圆角 **12** · 标题 **9px** · 正文 **11px** · 动作钮视觉高 **22px** / 字 **12px**（旧 ~44 砍半）；**触控热区仍 ≥44**（透明扩大，视觉不胀）。指针：**hover 预览 · click 锁定**；触控：**仅 click/press**。**硬规则（已核实 bug 反面）**：① **同一时刻只开一个浮层**（互斥）——hover/open 换点时关掉其它，禁止两层叠在一起；② **只读说明浮层统一高度**（主网/停机/行情等）——固定 min-height 或等分结构，禁止因文案长短上下错位；③ **每个状态点含钥匙都必须能出浮层**——hover 预览 / click 锁定；钥匙点不得「只有点下去才有反应、无悬停说明」。见「状态点浮层」表 / interaction |

旁注（2026-12-08 晚微调）：**玻璃/边缘可再透一档；水晕已加回但仍淡于满强度基准。**  
旁注（2026-12-09）：**选中/展开去实线包边**——人认为亮蓝实线与轻盈玻璃背道；改用光与透，不用色框。同日人准许加码：虚光再增强约 5%、外晕再增强约 10%。同日续迭代：人选中仍看不清 → 在禁粗色实线前提下加强 **发亮发丝 + 外晕再抬 + 轻凸起**。对照 `方案甲-选中无实线虚光.jpg`（须与 HTML 同批导出）。  
旁注（2026-12-09 · 框内）：审视层打开后关闭 / QMT / 底栏「飞出」、内卡出横竖滑条——**不是允许溢出的规范**，是实现/现样式违背了轻盈玻璃卡应完整落在框内。  
旁注（2026-12-09 · 滑条/状态/日光）：人继续拧——① 卡内滑条贴内缘、thumb 半宽、轨道别顶天立地；② 顶栏状态 **全是点**，`$ / ¥` 等收进轻玻璃浮层；③ 底板再加一点左上日光照耀感（暖近白 / 极淡日光黄，仍克制）。对照 `方案甲-滑条状态日光.jpg` + `_preview-rim-groove.html`。  
旁注（2026-12-09 · 浮层半高 / 溪色渐进 / 水波）：人继续拧——① 状态浮层仍太大 → **视觉高度与按钮砍半（~22）**、字缩小，触控用透明热区 ≥44；② 卡与模块之间 **同族渐变 / alpha 阶梯**，缝隙透出连续溪色，禁止死白/死蓝硬切；③ 底板在日光+浅溪上再试 **更可见但仍克制的水波/焦散**（略强一档，不脏不绿）。对照 `方案甲-浮层半高水波.jpg` + `_preview-rim-groove.html`。  
旁注（2026-12-09 · 状态点浮层三 bug）：已核实——① 叠层互斥；② 只读浮层等高；③ 钥匙点同样 hover 预览。写入 #10 /「状态点浮层」硬规则，实现不得再回潮。  
旁注（2026-12-09 · 关闭小叉）：人要审视层「关闭」文案胶囊改成 **右上边缘小叉号**——可见 ✕/×、`aria-label` 仍「关闭」；贴外框右上 inset **6–8**；视觉 **20–24** / 热区 **≥44**；轻玻璃发丝，禁粗实心块；**不进** sheet-body、不占标题行、不挤正文。数字见「关闭控件」。
旁注（2026-12-12 · 行情搜索多重蓝框 + 联想）：人准许——`#tape-search-form` **整条只一层**外轮廓；「加入」无独立描边；`input[type=search]` `appearance:none` 清原生 chrome；`:focus-within` 只提亮外槽发丝，**禁止**再叠 `--focus-ring` 双框。联想 `#tape-suggest` 本机优先再联网，候选禁编价。真源：`interaction.md` §15g。
旁注（2026-12-13 · 小行星三线 + 钉住 + 资产点 · **已准许 · 2026-12-13**）：① 取消策略「关注」档，人控只留 **钉住**（字段 `pin`/`pinned`）；**已钉住→卡面右上钉图标（12–14px，无底色/无药丸）**，禁「pin / 已 pin」；与资产线标冲突时钉优先占右上，资产线 SVG 让位板块头；② 模拟实盘大模块并进小行星（废 `#mod-paper`）；③ 小行星按三线三大板块 + 板块头；三线角标内嵌 SVG（BTC 橙圆₿ / **纳斯达克青色折带 N `#00A3C4`** / **期货折角单据+币**；废 wordmark 与远期箭头）；④ 个人资产大模块 → 顶栏 `#chrome-assets-dot`；⑤ 棋盘 `tape ∥ pulse`。真源：`interaction.md` §16。可交开发落地。
旁注（2026-12-15 · 撤自转行情 · 斯普特尼克五块 · 专业 K 线）：① 自转 `.board` 撤掉 `#mod-tape`，棋盘收口为纯通栏三行 `asteroids` / `factors` / `pulse`（无 `"tape pulse"` 槽位）；② 「数据后台」升级更名 **斯普特尼克（Sputnik）**（`#chrome-datawarehouse`「斯普特尼克」 / `#page-datawarehouse[data-surface="sputnik"]`，后端路由仍 `/v1/datawarehouse`），内部五块均用模块轻玻璃：`#sputnik-market-watch`（原行情迁入 + 三线市场环境 + 受控编辑态：平时不画叉号，点「编辑」才出移除/拖动排序/保存）、`#sputnik-archive`、`#dw-gaps`、`#sputnik-intel`（「仅作研究笔记 · 不作晋升依据」）、`#sputnik-fundamentals`（PIT 诚实占位）；③ 回测/复盘共用 `paintBacktest` 挂载本地 `/vendor/lightweight-charts.standalone.production.js`：浅色溪水透明画布（禁暗黑终端），阳线/买多 `#0E7490`/`#2BB8C4`（向上+「买」），阴线/平仓/止损止盈 `#E23D28`（向下+「平/止」），副图指标与四条净值同步，成交表双向居中联动。真源：`interaction.md` §4 / §13h / §15 / §16 · `pages/spinning.md`。  
旁注（2026-12-17 · 全局 UI 重设计定稿 · 溪光日照 + Apple Liquid Glass 三层材质 + P2/S1/G2 图标 + 顶栏修复 + 文案瘦身）：  
① **底板与三层无色高折射玻璃**：底板采用溪光日照（Sunlit Creek：`#F7FAFD → #EFF6FC → #E2F0FA`）+ 四层缓缓漂动的柔和光晕（`.a-sun` 左上自然日光金 `--glow-sun` / 珊瑚暖晕 `--glow-peach`、`.a-creek` 右中溪水蓝 `--glow-creek` / `--glow-deep`、`.a-aqua` 底部浅溪清透青 `--glow-aqua`、`.a-caustic` 中间焦散亮斑）。**严禁**模块自己再叠淡蓝渐变遮罩。玻璃走三层无色高折射白透：L3 控制玻璃（`0.44→0.14→0.32`、`blur(42px) saturate(2.35) brightness(1.05)`、顶/左 1.5px 亮白镜面高光 + `--gx`/`--gy` 指针随动高光）、L1 内容玻璃（`0.42→0.20→0.30`、`blur(32px) saturate(2.05) brightness(1.03)`、顶部 1.5px 亮白发丝）、L2 卡面（`0.64→0.36`、顶 1.5px 高光 + `--gx`/`--gy` 指针随动高光）。仍保留 `prefers-reduced-transparency` 回退实色。  
② **顶栏修复与结构**：统一 `.chrome-dock` 在脉冲与自转下均为 `min(1240px, calc(100% - 24px))`，`.chrome-bar` 采用三栏网格 `1fr auto 1fr`（高 54px），彻底修掉脉冲态状态点左溢压住「自转 Spinning」的问题。`.mode-thumb` 改为**半透明液态水滴透镜**，支持按压微胀 `scale(1.06, 1.08)` + 滑动横向弹性拉伸 `scaleX(1.10) scaleY(0.94)` + 弹簧回弹 `cubic-bezier(0.24, 1.44, 0.44, 1)`。左侧品牌升级为 **P2**（`pulsar-star-core.jpg` + `pulsar-p2.svg` + `Pulsar`）；右侧 `#chrome-datawarehouse[data-surface="sputnik"]` 在**脉冲和自转两种模式下均露出**（自转：`S1` 图标 +「斯普特尼克」，≤900px 自动收成图标；脉冲：轻量 `S1` 卫星胶囊 `aria-label="斯普特尼克"`）；保留 `#pills`、`#chrome-assets-dot`、`#ccy-open`、`#llm-open` 与各自半高浮层，整齐收进右侧状态胶囊/微点槽内，不互相挤压。  
③ **新图标资产定稿**：新增 `marks/pulsar-star-core.jpg`（512×512 高清裁切）+ `marks/pulsar-p2.svg`、新增 `marks/sputnik-s1.svg`（`currentColor` / `24×24` / `stroke-width="1.7"`）、更新 `marks/us-future-contract.svg` 为 **G2 极简墨蓝 `#0A1B2E` 线稿**（双层叠页+右上折角+4点折线+4根柱状图+右下 `$` 硬币+向上箭头；`us-future-contract-flat.png` 保留归档，不再作为界面主引用）。原有 `crypto-spot-bitcoin.svg`、`nasdaq-ribbon-n.png`、`us-equity-nasdaq-n.svg` 与 `planets/*.jpg` 保持不动。  
④ **布局、弹簧动效与文案瘦身**：小行星三线板块无露出星时改为 `52px` 紧凑单行虚线空态条；「已收起 (n) ›」移至板块头右侧作轻量按钮；删掉三线底部重复 `.asteroid-sleeve-foot` 与斯普特尼克 `.dw-note`。统一弹簧曲线 `cubic-bezier(0.24, 1.44, 0.44, 1)`，按钮/胶囊/小行星卡按压微缩 85–90ms、松手弹簧回弹，悬浮卡轻抬 3–4px（`is-open` 仍禁粗色实线）。全页面副标题最多 1 句短句（≤18 字，只说「是什么」），空态 1 行短句（≤18 字）。  
旁注（2026-12-18 · 第一轮改造 · 输入栏极简收口 · 线程内轻玻璃审批卡 · 斯普特尼克三态诚实行情）：  
① **脉冲输入栏 `#composer` 极简收口**：彻底移除常驻 `#pulse-context` 容量圆环与 `.composer-chrome` 三个冗余按钮（`#pulse-self-improve`、`#pulse-quote-stream`、`#pulse-membership`）。顶排只留 `#pulse-model`（悬停/title 收进静默上下文容量详情）；下排干净输入框 + 发送/中止；空态/安静处可放极简建议芯片 `.pulse-suggestions`（≤3–4 枚发丝胶囊，含「跑一轮递归自我改进」）。只有真正发生工具输出裁剪、记忆蒸馏或早期对话折叠时，才在线程内浮出轻量 L2 提示胶囊 `.pulse-context-notice`（非告警、非灯笼椒）。  
② **递归自我改进线程内 L3 轻玻璃审批卡 `.self-improve-card`**：调用 `propose_self_improve` 后直接在对话线程内渲染 L3 玻璃卡（半径 22px、内边距 18px），展示目标、资源预估格、权限清单、诚实边界声明与底部直接操作钮（「准许这一轮」creek-700 /「暂不执行」ghost），无需跳大模态；准许后卡内更进运行态，跑完出可展开 `.self-improve-briefing-card`。自转尘埃云头部保留轻量状态胶囊 `#self-improve-status`，点开用于审计历史简报与开关定时。  
③ **实时行情三态诚实迁入斯普特尼克 + 顶栏浮层同步**：`#sputnik-quote-stream` 迁入 `.sputnik-watch-head` 与「编辑」并排（热区 ≥44px）。依据 `state: "all" | "partial" | "stopped"` 与 `channels`、`not_subscribed`：`stopped`「实时行情」；`all`「关注行情 · 已订阅」+ 6px 溪水青点 `--quote-dot-all` `#2BB8C4`/`#0E7490`；`partial`「部分订阅」+ 6px 暖琥珀点 `--quote-dot-partial` `#D97706`（绝不写「已订阅」）+ 紧邻安静行 `#sputnik-quote-detail`「仅币安已连 · 盈透 TWS 未通」+ 可展开/悬停 `#sputnik-quote-missing`。顶栏行情点及半高浮层同步分两行如实呈现币安公开流与盈透 TWS 状态。

**漂移教训（2026-12-08）：** 拧淡晕 / 去色线 / 凹槽时，把 3:55–4:09 已准的**透视玻璃**漂成实心白卡。再拧单项反馈时，必须先过本清单，禁止「只记住最新一句」。

可交互真源预览：`design-system/pulsar/previews/_preview-rim-groove.html`（含半高浮层 · 溪色渐进 · 水波底板 · 贴缘细滑条 · 全点顶栏 · `is-open` 虚光+轻凸起 · 审视右上小叉 · 框内落点）  
当前主推静图：`design-system/pulsar/previews/方案甲-浮层半高水波.jpg`（须从 HTML 真实观感导出；币种浮层半高可见）  
上一版对照：`方案甲-滑条状态日光.jpg`  
选中无实线对照：`design-system/pulsar/previews/方案甲-选中无实线虚光.jpg`  
前一主推（仍可对照）：`方案甲-定稿-玻璃水晕微调.jpg` · `方案甲-定稿-玻璃透视锁定.jpg`

---

这是一次**换肤**：浅色溪水焦散（Figma Water Caustic：流动浅溪 + 日光近白高光）+ 苹果式控制层玻璃。不是潟湖死水青绿，不是牛油果，也不是给旧终端涂一层绿。

**2026-12-07 人已定（只谈审美）：** 仍双面脉冲+自转；脉冲极空；浅溪日光底；不要紫/黑底 Bloomberg。

**同日否决（厚重高光外影）：** 上一轮三套预览（溪底深影 / 嵌条一体 / 焦散厚盏）玻璃过重，高光 + 外影太抢眼。人要求对齐 **iOS 最新 HIG / Liquid Glass 方向：轻量透亮**，不是厚重磨砂砖。浓玻璃口号若与「轻量透亮」冲突，以本次否决为准。

**2026-12-08 人已选定主推：** 方案甲精修（状态并进扁顶栏 + 加宽主 tab + 浅溪日光）。

**同日再拧（未准许开发前只改真源+预览）：** ① 底板以 `方案甲-定稿-渐变玻璃球缘.jpg` 的浅溪活力为满强度基准；经「淡约 35%」锁定后，人说基本可以，再把**水晕加回一档**（约 −20–28%，仍低于满强度）；② 照片球 **取消一切有色描边 / 色圈**；球缘 = **贴边软影发光**（软影 blur **≤2px** + 极淡 inset 高光 + 接触影），3D 体积来自阴影不是线；③ 主 tab = **凹槽轨道 + 滑动拇指**（未选在凹槽里，点选拇指在槽内滑到目标）；④ **玻璃/边缘再透一档**（fill 再降、发丝更见底板），仍克制可读。**玻璃透视（模块/卡透底）从未被否定**——见上方不可回退清单。最新对照：`方案甲-定稿-玻璃水晕微调.jpg`（主，自 HTML 导出）· `_preview-rim-groove.html`（验收）；前锁：`方案甲-定稿-玻璃透视锁定.jpg`；可选拇指在脉冲：`方案甲-定稿-凹槽在脉冲.jpg`。构图仍锁甲：扁顶栏+加宽主 tab。旁注：**已否决厚重浓玻璃**（blur 48 / fill ≥0.7 / 抢眼高光外影一律不回）。作废：有色描边 / 色圈图、`方案甲-定稿-淡晕贴缘凹槽.jpg`（过淡且曾漂实心白卡）、「离球有缝」画法。

**前序可对照（不再作主推）：** `方案甲-定稿-渐变玻璃球缘.jpg`（底板活力基准）· `方案甲-定稿-色圈收窄.jpg`（玻璃透视基准）· `方案甲-定稿-淡晕球影凹槽.jpg`（曾漂实心，勿当透视样板）· `方案甲-定稿-淡晕贴缘凹槽.jpg`（过淡，勿回）· `方案甲-定稿-渐变玻璃球缘-抽象底.jpg` · `方案甲-精修-主tab加宽.jpg` · `方案甲-精修-主tab加宽-分段更醒.jpg` · `方案甲-精修-轻盈顶栏.jpg` · `方案甲-精修-更扁.jpg` · `方案甲-状态并进顶栏.jpg` · `方案乙-设置半屏收纳.jpg` · `方案丙-需要时胶囊.jpg`。

---

## 模块 · 卡片 · 顶栏（落地数字表）

数字优先。实现只走 CSS 变量；下列是真源上限，不是「再浓一点」的建议。

### 透视度（L3 控制 · L1 内容 · L2 卡面 · 三层无色高折射玻璃）

颜色由底板「溪光日照」四层柔和光晕自然透出；**严禁模块自己再叠淡蓝渐变遮罩**。

| 层 | 角色 | 无色白透渐变 | blur / saturate / brightness | 高光缘与外影 |
| --- | --- | --- | --- | --- |
| **L3 控制玻璃** | 顶栏 `.chrome-bar`、输入框 `#composer`、审视层 `.sheet-dialog`、浮层 `.status-pop`、小脉冲 `#pulse-slot` | 指针随动光斑 `radial-gradient(240px circle at var(--gx, 22%) var(--gy, 18%), rgba(255,255,255,.52), transparent 65%)` + `linear-gradient(155deg, rgba(255,255,255,.44) 0%, rgba(255,255,255,.14) 48%, rgba(255,255,255,.32) 100%)` | `blur(42px) saturate(2.35) brightness(1.05)` | `border: 1px solid rgba(255,255,255,.78)`；顶/左 **1.5px** 亮白镜面高光缘 + 短接触影 `0 22px 52px -18px hsla(205,55%,24%,.24)` |
| **L1 内容玻璃** | 自转大模块 `.module`（小行星、尘埃云）、斯普特尼克块 `.dw-block` | `linear-gradient(160deg, rgba(255,255,255,.42) 0%, rgba(255,255,255,.20) 55%, rgba(255,255,255,.30) 100%)`（**禁叠**淡蓝渐变遮罩） | `blur(32px) saturate(2.05) brightness(1.03)` | `border: 1px solid rgba(255,255,255,.68)`；顶部 **1.5px** 亮白发丝 `inset 0 1.5px 0 rgba(255,255,255,.92)`；`0 16px 38px -22px hsla(205,50%,24%,.22)` |
| **L2 卡面** | 策略卡 `.asteroid-card`、尘埃行 `.dust-row`、图表盒 `.chartbox`、统计卡 `.stat`、环境卡 `.sputnik-regime-card` | 指针随动光斑 `radial-gradient(180px circle at var(--gx, 28%) var(--gy, 20%), rgba(255,255,255,.68), transparent 62%)` + 透亮珍珠光感 `linear-gradient(168deg, rgba(255,255,255,.64) 0%, rgba(255,255,255,.36) 100%)` | 按容器层透出（需独立磨砂时 `blur(16px) saturate(1.8)`） | `border: 1px solid rgba(255,255,255,.86)`；顶部 **1.5px** 高光边 `inset 0 1.5px 0 rgba(255,255,255,.98)`；`0 12px 28px -16px hsla(205,50%,24%,.24)` |

**已否决：** 暗黑终端、铺满实心白砖（fill ≥0.7 死白）、模块自己叠淡蓝遮罩、选中态粗蓝实线包边。`prefers-reduced-transparency: reduce` → 三层均回退实色 `--color-surface`（`#F8FBFF`），关 `backdrop-filter`。

### 顶栏 / 主 tab（凹槽滑动 · 液态水滴透镜）

| 项 | 规格 |
| --- | --- |
| 悬浮容器 `.chrome-dock` | **脉冲与自转模式统一宽度** `min(1240px, calc(100% - 24px))`（取消旧脉冲窄版 720px，彻底修复脉冲态状态点左溢压住「自转 Spinning」的问题） |
| 三栏网格 `.chrome-bar` | `grid-template-columns: 1fr auto 1fr`；高 **54px**（`--chrome-height: 54px`，`--chrome-offset: ~56px`）；圆角胶囊 `999px`；**L3 控制玻璃** |
| 与模块 gutter | `--chrome-gap` **16px**（顶栏底 → 第一模块顶） |
| 左侧品牌 `.brand` | **P2 主图标**（`pulsar-star-core.jpg` 圆形星核 + `pulsar-p2.svg` 干涉环/金伴星点，顶栏实寸 20px）+ `Pulsar`（16–17px / 700 / `--ink` `#0A1B2E`） |
| 主 tab 最小宽 | 每枚命中宽 **≥120px**（默认 124px；含「脉冲 Pulse」「自转 Spinning」双语一次）；高 **≥44px**（内钮 38px + 轨道垫 3px×2） |
| 凹槽轨道 `.mode-switch` | **inset 凹面**：`background: rgba(255,255,255,.18)` + `border: 1px solid rgba(255,255,255,.42)` + `inset 0 1.5px 3px hsla(205,45%,22%,.08)`；两项标签常驻槽内 |
| 滑动拇指 `.mode-thumb` | **半透明液态水滴玻璃透镜**（不再是实心纯白塑料贴片）：`linear-gradient(155deg, rgba(255,255,255,.74) 0%, rgba(255,255,255,.24) 48%, rgba(255,255,255,.52) 100%)`、`backdrop-filter: blur(20px) saturate(220%) brightness(1.06)`、`border: 1px solid rgba(255,255,255,.92)`；字 13.5–15px / 600–700 `--ink` |
| 拇指水滴弹性动效 | 按压（`.is-pressing`）微胀放大 **`scale(1.06, 1.08)`** + 滑动横向弹性拉伸 **`scaleX(1.10) scaleY(0.94)`** + 弹簧回弹 `380ms cubic-bezier(0.24, 1.44, 0.44, 1)`；**进入斯普特尼克 `html[data-view="datawarehouse"]` 时互斥收起**：`opacity: 0; transform: translateX(var(--thumb-x, 100%)) scale(0.92)`（两项主 tab 均为 `aria-pressed="false"`）；`prefers-reduced-motion` → **瞬时到位 / 无动画直接隐去** |
| 右侧 `#status-dots` | 收进右侧整齐的状态胶囊/微点槽（`.chrome-trail`），不与中间主 tab 挤压：包含 **斯普特尼克入口 `#chrome-datawarehouse[data-surface="sputnik"]`** + `#pills` + `#chrome-assets-dot` + `#ccy-open` + `#llm-open`。微点直径 **6px** · 间距 **4px**，每点热区 **≥44px**，靠近/点击出 **L3 半高轻玻璃浮层 `.status-pop`**（互斥、只读等高、全点可浮；禁常驻 `$ / ¥` 滑块） |
| 斯普特尼克入口 `#chrome-datawarehouse` | **脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊**（不显示「斯普特尼克」文字，`aria-label="斯普特尼克"`、`title="斯普特尼克"`，命中 ≥44px）；与中间两枚主 tab 保持**顶栏单一互斥选中态**——**仅在进入斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时**高亮并平滑展开「**斯普特尼克**」文字（≤900px 窄屏仍收成 `S1` 图标以免挤压顶栏），中间主 tab 滑块淡出微收起 |
| 资产状态点 `#chrome-assets-dot` | 同 6px 语法；浮层 `#chrome-assets-pop` 半高只读：三线「真实」与「模拟」分标签摘要；点某线跳小行星对应板块；**不能开主网、不能下单** |

### 模块容器（自转大模块 · L1 内容玻璃）

| 项 | 规格 |
| --- | --- |
| 外宽 | 跟棋盘列走满（`max-width: 1200px`）；左右与棋盘边对齐 |
| 圆角 | **28px**（`--radius-sheet`）或列内嵌套时用 **24px**（`--radius-card`） |
| 内边距 | **20–22px**（窄屏 ≥16px） |
| 底色 / 玻璃 | **L1 内容玻璃**：无色透明白磨砂 `0.42 → 0.20 → 0.30` · `backdrop-filter: blur(32px) saturate(2.05) brightness(1.03)`；**严禁模块自己再叠淡蓝渐变遮罩** |
| 边 | `1px solid rgba(255,255,255,.68)` + 顶部 **1.5px** 亮白发丝 `inset 0 1.5px 0 rgba(255,255,255,.92)` |
| 阴影 | `inset 0 -1px 2px hsla(205,50%,24%,.06), 0 16px 38px -22px hsla(205,50%,24%,.22)`；优先让日光溪水光晕透出 |
| 标题 | 「小行星」「尘埃云」等 · **17–19px / 700** · `--ink` · 行高 1.2 |
| 草案芯片 | 标题同行右侧 · **12px** 字 · 胶囊 · muted 底 · 不抢标题 |
| 副标题（瘦身锁） | **13px / 400** · 行高 **1.4** · `--ink-2`（`#3A5268`）· 最多 **1 句短句（≤18 字）只说「是什么」** |

### 小行星资产线板块头与紧凑空态（§16 + 2026-12-17 瘦身）

三线板块嵌在 `#mod-asteroids` 内，不是三个独立大模块玻璃砖。板块之间 gutter 透出底板日光与溪水光晕。

| 项 | 规格 |
| --- | --- |
| 板块容器 | `#asteroid-sleeve-{sleeve}`；内边距上 **18px**；相邻板块之间浅发丝分隔 `1px solid hsla(205, 30%, 28%, .08)` |
| 板块头 | `#asteroid-sleeve-head-{sleeve}`：单行水平排列——**商标形 SVG（18–20px）** + **资产线中文**（15.5px / 650）+ 本线通道状态胶囊 + 本线模拟账摘要 + 右侧自动推开 `.spacer` + **「已收起 (n) ›」轻量按钮**（`#asteroid-collapsed-toggle-{sleeve}`，高 32–44px 命中、capsule ghost）。标题旁 SVG 是资产线标**主挂载**（已钉住时卡面右上让给钉） |
| 模拟摘要 | 有冻住才写净盈亏等；无则「尚未冻住买卖」；**不假装有仓** |
| 严禁底部重复免责 | **删除**三条资产线底部的重复 `.asteroid-sleeve-foot`（「第一沙箱只拉真 K 线…」）；仅在单行空态右侧必要时留极简 12px 灰字或挂审视层 |
| **52px 紧凑空态条** | 无露出小行星时，**禁止空出半屏大蓝框**——渲染 **52px 紧凑单行虚线空态条** `.asteroid-empty-strip`（`height: 52px; border-radius: 16px; padding: 0 16px; background: rgba(255,255,255,.42); border: 1px dashed hsla(205,35%,35%,.18);`），空态文案锁死 1 行短句：**`暂无露出的小行星 · 在尘埃云回测后可升格`** |
| 星带 | `#asteroid-belt-{sleeve}`：仍 `140×168` 等大卡（或 152×184 宽裕栅格）；钉住优先 |
| 已收起 | 「已收起 (n) ›」移到板块头右侧作轻量按钮，点按展开 `#asteroid-collapsed-{sleeve}`（同卡语法，默认收起） |
| 诚实状态 | 「已钉住（右上钉图标）」「没赢过」「模拟实测中」「已收起」「尚未冻住买卖」——可读线索必有，颜色不是唯一通道。**已钉住禁「已 pin」文字芯片** |
| 禁止 | 三线合成总收益交易数字；板块头开主网/下单；未升格草稿因钉住出现；角标外链/CDN/emoji；三线底部重复免责脚注 |

### 策略卡（小行星卡 · L2 卡面玻璃 + 弹簧触感）

| 项 | 规格 |
| --- | --- |
| 固定外尺寸 | **140×168**（`--asteroid-card-w/h`，容器宽裕时上限 152×184）；网格定高定宽，不随名收缩 |
| 圆角 | **20px**（卡面；嵌在 28 模块内） |
| 底色 / 玻璃 | **L2 卡面**：`radial-gradient(180px circle at var(--gx, 28%) var(--gy, 20%), rgba(255,255,255,.68), transparent 62%)` + `linear-gradient(168deg, rgba(255,255,255,.64) 0%, rgba(255,255,255,.36) 100%)`；`border: 1px solid rgba(255,255,255,.86)`；顶部 1.5px 高光边 |
| 悬停与按压触感 | 悬浮轻抬 **3–4px**（`translateY(-3.5px) scale(1.015)` + 柔和外影 `0 20px 36px -16px hsla(205,52%,24%,.34)`）；按压 `:active` 快速微缩（`scale(.955)`，`90ms`）；松手弹簧回弹 `340ms cubic-bezier(0.24, 1.44, 0.44, 1)` |
| **选中 `is-open` / 审视展开** | **禁粗色实线**；选中 = **透 + 虚光 + 发亮发丝 + 轻凸起**。fill 更透 + 卡内 inset 虚光 + 发亮近白发丝 + 外晕 + `translateY(-1px)` + 短外影。**锁定数字见下「选中态」表**。禁止 `border: 2px solid`、禁止 `box-shadow: 0 0 0 2px` 色环、禁止审视层另画一套粗蓝框。键盘焦点仍可用 `--focus-ring`，与选中态分层 |
| 内边距 | **12px**（上下可 10–12） |
| 照片球直径 | 卡内 **80px**（`--asteroid-size-card`）；展开英雄 **176px**；对准标记 **22px** |
| 裁切 | `border-radius: 50%` + `object-fit: cover`；垫底 `--planet-void`（不得露出成宽暗井） |
| **球缘（rim light）** | **无有色描边 / 色圈**。体积 = 贴边软影发光（`--asteroid-rim-glow` **≤2px**）+ 极淡 inset 高光 + 底部接触影。**禁止** `box-shadow: 0 0 0 Npx` 实体色线、分离圆环、离球有缝、宽暗环。对照：`方案甲-定稿-淡晕球影凹槽.jpg` |
| 已钉住图标（优先） | **卡面右上** · inset **≈8px**（原 sleeve 角标位）。钉/图钉 glyph **12–14px**；溪水或 ink；**无底色、无 creek-soft 圆底/药丸**——只留字形。仅 `pinned`；`aria-label`/`title`「已钉住」。**禁止**「pin / 已 pin」。脉冲问候排同款 |
| 资产线角标 | **主挂板块头**标题旁 16–18px（内嵌 SVG，见「三线商标形 SVG」）。已钉住时**不得**再占卡面右上（与钉冲突层级：钉优先）。未钉住：卡面右上可空；可选左下/状态行旁小号同形 ≤22px。`aria-hidden`，市场名进 `aria-label`。卡面**不写**市场词 |
| 卡标题 | 球下 · **14px / 600** · abyss · 一行横滚 · **禁止省略号** |
| 状态芯片 | 可选；`mix: true` 时同行安静「组合」11px 胶囊 |

### 选中态（`is-open` / 审视展开 · 发亮发丝 + 轻凸起）

相对初版「更透 + inset 虚光 + 近白发丝 + 极淡外晕」：已准许虚光约 **+5%** / 外晕约 **+10%**。本轮再加码可辨认：**发亮近白发丝**、**外晕再抬一档**、**轻 3D 凸起**（短外影 + 略上浮）。卡与审视层共用语法；审视层虚光半径略大一档，仍同一语。**仍禁粗色实线 / 2px 蓝环。**

| 层 | 项 | 锁定值（本轮） | 等价 rgba / 备注 |
| --- | --- | --- | --- |
| 共用 | fill | `rgba(248, 251, 255, 0.30)` | 区间约 **0.28–0.36**；再透一档，仍可读 |
| 共用 | 发亮发丝 | `0 0 0 0.5px` · `color-mix(white-100 **78%**, transparent)` | ≈ `rgba(248, 251, 255, 0.78)`；溪水感靠发亮近白，**不是**蓝粗线（旧 58% → 78%） |
| 共用 | 顶缘高光 | `inset 0 1.5px 0 rgba(255, 255, 255, **0.72**)` | 旧 `1px / 0.55` → 加强凸起高光 |
| 共用 | 轻凸起 | `transform: translateY(-1px)` | 仅选中/展开；**hover 仍禁止**位移。`prefers-reduced-motion`：保留静帧抬升，去掉过渡 |
| 共用 | 短外影 | `0 4px 12px` · abyss **11%** | 3D 落地影；≠ 厚砖大影 |
| 卡 `is-open` | 虚光 creek | `inset 0 0 21px` · creek-400 **15%** | `rgba(137, 212, 255, 0.15)`（虚光档保留） |
| 卡 `is-open` | 虚光 caustic | `inset 0 0 29px` · caustic **23%** | `rgba(242, 249, 255, 0.23)` |
| 卡 `is-open` | 外晕 | `0 0 **20px** **3px**` · creek-500 **12%** | `rgba(47, 154, 230, 0.12)` ← 上一档 15px / 9% |
| 审视展开 | 虚光 creek | `inset 0 0 25px` · creek-400 **13%** | `rgba(137, 212, 255, 0.13)` |
| 审视展开 | 虚光 caustic | `inset 0 0 34px` · caustic **21%** | `rgba(242, 249, 255, 0.21)` |
| 审视展开 | 外晕 | `0 0 **22px** **3px**` · creek-500 **11%** | `rgba(47, 154, 230, 0.11)` ← 上一档 18px / 8% |
| 上限摘要 | 发丝 | **0.5px** · 近白 **≤78%** | 禁止 ≥1.5px 有色实线、禁止 `0 0 0 2px` 色环 |
| 上限摘要 | 外晕 | blur **20–22px** · spread **3px** · creek-500 **≤12%** | 仍极淡；可辨认，不抢戏 |
| 上限摘要 | 凸起 | 上浮 **1px** · 外影 blur **≤12px** · abyss **≤11%** | 禁止大块 drop shadow / 厚凸砖 |

禁止：`border: 2px solid`、`box-shadow: 0 0 0 2px` 色环、审视层第二套粗蓝框。

### 框内完整落点（审视层 / 内嵌内容卡 · 硬规则）

**说明：** 这不是「允许溢出再用滑条」的规范。关闭叉、底栏动作、分段末项贴边或裁切、内卡靠横/竖滑条救命——是实现违背了轻盈玻璃卡应**完整落在框内**。

| 规则 | 规格 |
| --- | --- |
| 默认禁横滑救命 | 审视层对话框与内嵌内容卡（策略公式卡、分段区等）**不得**靠 `overflow-x: auto` 藏裁切。控件必须完整可见 |
| 外框内容距 | `--sheet-pad` / 内容区距外框 **≥16–20px**（默认 **18px**；窄屏可 16，宽屏可 20） |
| 关闭控件 | 右上 **小叉**（详见下表「关闭控件」）；贴外框，**不进**滚动 body、不占标题 flex 位 |
| 底栏动作 | `#asteroid-actions` / 内卡底栏：距右 **≥12px**、距底 **≥12–16px**；发丝顶边；按钮完整可见，禁止贴底裁切 |
| 分段 tab | 聚宽 / Ptrade / QMT 等轨道左右落在内容区内；窄宽允许 **换行**（`flex-wrap`）或 **收缩**，**禁止**把末项裁掉一半还留横条 |
| 长内容纵滚 | 只滚 **内容区**（`.asteroid-sheet-body` / 内卡 body）；外卡框 + 关闭叉 + 底栏固定在框内；**禁止**整卡飞出视口靠页级滑条找控件 |
| 纵滑条位置 | 若出现，只在内容区内、**贴滚动容器内右缘**；正文与滑条之间留 gutter，不得挤进正文；不得压住关闭/底栏，也不得被圆角裁成「半截滑条」。细度与 hover 上限见「滚动条样式」 |

实现提示：`.sheet-dialog.asteroid-expanded { overflow: hidden; display: flex; flex-direction: column; position: relative; }` + body `overflow-y: auto; overflow-x: hidden; min-width: 0;`；关闭 `position: absolute` 贴外框；内嵌卡同构。`min-width: 0` / `overflow-wrap` 吃住长公式，勿靠横滚。

### 关闭控件（审视层 / 展开大卡 · `#asteroid-close`）

**人要：** 文案胶囊「关闭」→ **右上边缘小叉**；不占内部内容区、不挤压正文。

| Token / 项 | 锁定值 | 备注 |
| --- | --- | --- |
| 可见字形 | **✕**（U+2715）优先；×（U+00D7）可 | 界面不再写可见「关闭」二字 |
| `aria-label` | **关闭** | 读屏 / title 仍说「关闭」；可见字与 label 分离 |
| `--sheet-close-inset` | **6–8px**（默认 **7px**） | 贴外框右上；可略压圆角内侧；**旧 ≥12 文案钮 inset 作废** |
| 视觉面 | **20–24px** | 叉号字号约 14–16 / 行高居中；轻圆面可选 |
| 命中热区 | **≥44×44**（`--hit`） | 透明扩大（padding / min 尺寸）；视觉不胀到 44 |
| 定位 | `absolute` · `top`/`right` = inset | 相对 `.sheet-dialog` 外框；**禁止**放进 `.asteroid-sheet-body`；**禁止**占 `.sheet-head` 标题行的 flex 槽挤标题 |
| 材料 | 轻玻璃 / 发丝 | fill 透明或极淡（≤0.12）；`0 0 0 0.5px` 发丝或近无边；hover 极淡 creek wash；**禁**粗实心块、厚胶囊、重描边 |
| 颜色 | `--creek-800` / abyss | 叉号安静溪水字；不是灯笼椒毁坏钮 |
| 布局目标 | 不挤正文 | 标题与内容区全宽可用；关闭叠在外框角上，不推开 hero / 假设段 |

```css
/* #asteroid-close · 右上小叉 · 不进 body */
.sheet-dialog.asteroid-expanded { position: relative; }
#asteroid-close {
  position: absolute;
  top: var(--sheet-close-inset);    /* 6–8 · 默认 7 */
  right: var(--sheet-close-inset);
  z-index: 4;
  width: var(--hit);                /* ≥44 热区 */
  height: var(--hit);
  margin: 0;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;          /* 或极淡轻玻璃 ≤0.12 */
  box-shadow: 0 0 0 0.5px color-mix(in srgb, var(--creek-700) 14%, transparent);
  color: var(--creek-800);
  font-size: 15px;                  /* 视觉叉 ~20–24 圆面内 */
  line-height: 1;
  display: grid;
  place-items: center;
  cursor: pointer;
}
/* 可见：✕ ；aria-label="关闭"；禁止再写「关闭」文案胶囊 */
```

### 滚动条样式（卡片内纵滚 · 清单 #9）

**硬规则三句：** ① 滑条贴滚动容器**内右缘**，不挤正文（gutter ≥10–12px）；② thumb 默认 **2px**、hover **≤3px**（约为旧 4–6 的一半，上限写死）；③ 轨道竖直克制（上下 inset），不要顶天立地占满感。

| Token / 项 | 锁定值 | 备注 |
| --- | --- | --- |
| `--scroll-thumb` | **2px** | 默认可见拇指宽；旧约 4–6 → 半宽 |
| `--scroll-thumb-hover` | **3px** | hover 上限写死；禁止再胀到 6–8 |
| `--scroll-track` | 透明或极淡 | 勿画宽白槽；hover 也不许整条白砖 |
| `--scroll-edge-inset` | **0–2px** | 紧贴内右缘；禁止「浮在正文旁一大块 gutter」把拇指推离边 |
| `--scroll-content-gutter` | **10–12px** | 正文右内边距：文字与拇指之间的空气；滑条占边，正文退开 |
| `--scroll-track-inset-y` | **8–12px** | 轨道上下缩进；长度跟内容区，读成克制短条，不是整卡通高 |
| 位置 | 只在可滚 body | 关闭 / 底栏固定区不进滚动条；勿被圆角裁半截 |
| Firefox | `scrollbar-width: thin` + `scrollbar-color` | 拇指 abyss ~28% / 轨道透明 |
| 减少动态 | 仍细仍贴边 | 无额外动画 |

```css
/* 卡片 / 审视 body 纵滚 · WebKit */
.asteroid-sheet-body,
.scroll-pane {
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: var(--scroll-content-gutter); /* 10–12 · 正文不挤 */
  scrollbar-width: thin;
  scrollbar-color: color-mix(in srgb, var(--abyss-950) 28%, transparent) transparent;
}
.asteroid-sheet-body::-webkit-scrollbar {
  width: var(--scroll-thumb-hover); /* 预留 hover 上限 3px 槽，默认拇指仍 2 */
}
.asteroid-sheet-body::-webkit-scrollbar-track {
  background: transparent;
  margin-block: var(--scroll-track-inset-y); /* 8–12 · 勿顶天立地 */
}
.asteroid-sheet-body::-webkit-scrollbar-thumb {
  width: var(--scroll-thumb); /* 2px */
  border-radius: 999px;
  background: color-mix(in srgb, var(--abyss-950) 28%, transparent);
  border: 0;
  /* 贴右：勿再加横向 margin 把拇指推离内缘 */
}
.asteroid-sheet-body::-webkit-scrollbar-thumb:hover {
  background: color-mix(in srgb, var(--abyss-950) 42%, transparent);
  /* 视觉宽 ≤ --scroll-thumb-hover 3px；禁止胀到旧 6–8 */
}
```

禁止：宽白轨道、拇指离右缘一大段、hover 白条胀到 ≥6px、整卡通高「顶天立地」滑条、靠横滑条救命（仍归 #8）。

### 状态点浮层（顶栏 · 清单 #6 / #10 · 半高）

顶栏右侧**全部是点**。浮层材料 = **控制层轻玻璃**（三档里最透那档），禁厚砖。**视觉砍半，触控不砍。**

**硬规则（半高 + 三 bug 反面）：**
1. 浮层整体与内钮视觉高约 **22px**（旧 ~44 砍半），字号同步缩小；触控/指针命中仍 **≥44px**（透明扩大热区，视觉高度不跟着胀）；材料仍是控制层轻玻璃，禁止厚砖回潮。
2. **同一时刻只开一个浮层（互斥）**：hover / open 换到另一点时，立刻关掉其它浮层；**禁止**两层（或多层）叠在一起。
3. **只读说明浮层统一高度**（主网 / 停机 / 行情等）：固定 `min-height` 或等分结构；**禁止**因文案长短导致上下错位、高度跳动。
4. **每个状态点含钥匙都必须能出浮层**：一律 **hover 预览 · click 锁定**；钥匙点不得「只有点下去才有反应、无悬停说明」。触控仍无 hover，仅 click/press。

| 项 | 规格 |
| --- | --- |
| 点直径 | `--chrome-dot` **6px** · 间距 `--chrome-dot-gap` **4px** |
| 点命中 | 每点外包透明命中 **≥44px**（点本身 6px，扩大热区） |
| 浮层互斥 | **同一时刻只开一个**；换点（hover 或 open）关其它；禁止叠层 |
| 浮层玻璃 | fill **0.20–0.30** · blur **≤28**（默认 24）· saturate ≤1.45 · 发丝边；**禁止** fill ≥0.7 / blur 48 / 大外影 |
| 浮层圆角 | `--pop-radius` **12px**（半高后略收；旧 16 偏肥） |
| 浮层内边 | `--pop-pad-y/x` **5 × 8**（旧 10–12 砍半） |
| 标题字 | `--pop-title` **9px** / 600（旧 ~11） |
| 正文字 | `--pop-body` **11px** / 行高 1.3（旧 ~13） |
| 动作钮视觉 | `--pop-visual-h` **22px** · 字 **12px** / 600–700（旧 min-height 44 / 14px） |
| 动作钮命中 | 透明热区 **≥44px**（`::after` 或等价扩大；视觉仍 22） |
| 币种 | 点开浮层内 `$` / `¥` 两键（或短列表）；**顶栏不再常驻滑块** |
| 只读态 | 主网 / 停机 / 行情等：浮层写说明 + 当前态；**仍不可点开主网**；只读浮层同样半高字号；**统一高度**（固定 min-height 或等分），禁止文案长短错位。其中**行情点（`#pill-tape`）及浮层（`#pop-tape`）同步两路通道诚实态**：`stopped` 安静点「未开启」、`all` 溪水青点「全部已订阅」、`partial` 暖琥珀点 `--quote-dot-partial`「部分订阅」（**禁写「已订阅」**）；浮层内分两行如实列出「币安公开流：已连 / 未通 / 未开启」与「盈透 TWS：已连 / 未通 / 未开启」，`partial` 时可附一行未订上通道原因（如「美股 / 期货未订上 · 盈透 TWS 未通」） |
| 全点可浮 | 停机 / 暂停 / 行情 / 币种 / **钥匙** / **资产 `#chrome-assets-dot`** 等**每一个点**都能出浮层；钥匙不得仅 click、无 hover 预览 |
| 资产浮层 | `#chrome-assets-pop`：三行 `#chrome-assets-row-{sleeve}`；每行「真实 … · 模拟 …」分标签；点行跳小行星板块；**只读**（边界2）；等高只读浮层规则适用 |
| 指针 | **hover** 出浮层预览；**click** 锁定打开（再 click 外 / Esc 关）；换点关其它 |
| 触控 | **无 hover**；仅 **click / press** 开关浮层（仍互斥，只开一个） |
| 减少透明 | 浮层回退实色 `--color-surface`，关 blur |

```css
/* 半高动作钮 · 视觉 22 · 热区 ≥44 */
.pop-action {
  position: relative;
  height: var(--pop-visual-h); /* 22 */
  min-height: var(--pop-visual-h);
  font-size: var(--pop-action); /* 12 */
}
.pop-action::after {
  content: "";
  position: absolute;
  inset-inline: -2px;
  top: 50%;
  height: var(--hit); /* 44 */
  transform: translateY(-50%);
}
```

### 层间透明阶梯（无色白透 · 透出底板光晕）

**硬规则三句：** ① L3 控制、L1 内容、L2 卡面三层均用**无色白透渐变**，色彩完全由底板「溪光日照」四层光晕自然透出，**严禁** `.module` 再叠一层淡蓝渐变遮罩；② 模块与模块、卡与卡之间的间隙透出连续日光与溪水光晕，禁止死白/死蓝硬切；③ 审视层与内嵌卡走 L3/L2 语法，禁止实心白砖。

| 层 | fill 意图 | 典型 |
| --- | --- | --- |
| 底板 | 溪光日照 `#F7FAFD → #EFF6FC → #E2F0FA` + 四层漂动光晕 | 见「底板」CSS |
| L1 内容（`.module` / `.dw-block`） | 无色白透磨砂 `0.42 → 0.20 → 0.30` + `blur(32px) saturate(2.05) brightness(1.03)` | **禁叠淡蓝遮罩**，透出底光 |
| L2 卡面（`.asteroid-card` / `.dust-row`） | 透亮珍珠光感 `0.64 → 0.36` + 顶 1.5px 高光 + `--gx`/`--gy` 随动高光 | 禁止 `#FFF` 实心白砖 |
| L3 控制（`.chrome-bar` / `#composer` / `.sheet-dialog` / `.status-pop`） | 无色高折射白透 `0.44 → 0.14 → 0.32` + `blur(42px) saturate(2.35) brightness(1.05)` + 顶/左 1.5px 镜面高光 | 与内容自然分层，非实心块 |

### 字体阶梯（本轮对齐）

族：**Plus Jakarta Sans + Noto Sans SC**（全体 UI）。数字：`tabular-nums`。

| 角色 | 字号 | 字重 | 行高 |
| --- | --- | --- | --- |
| 词标 Pulsar | 17 | 700 | 1 |
| 模块标题 | 17 | 700 | 1.2 |
| 卡标题 | 14 | 600 | 1.2 |
| 主 tab 标签 | 14–15 | 600–700 | 1 |
| 中文正文 / 气泡 | 15 | 400 | 1.45 |
| 说明 / 草案旁注 | 13 | 400 | 1.4 |
| 草案芯片 | 12 | 500–600 | 1 |
| 数字（权益 / RSI / 时间） | 13–22 | 600 + tabular | 1.2 |

### 颜色（底板与品牌）

| 角色 | Token / hex | 用法 |
| --- | --- | --- |
| 页面底板 | `--creek-50` `#EEF6FF` + `--page-bg` 叠层渐变 | 浅溪日光 + **克制水波/焦散**（扁椭圆涟漪，略可见）；近白高光 → 淡溪蓝；不要写实大波 / 绿叶脏纹 / 紫渐变 |
| 白髓 / 表面 | `--white-100` `#F8FBFF` | 减少透明回退、选中拇指 |
| 正文 abyss | `--abyss-950` `#082F49` | 标题与正文 |
| 说明 muted | `--creek-800` `#0C4A6E` | caption |
| 溪水品牌 | `--creek-500` `#2F9AE6` | 选中、光斑、品牌点 |
| 禁止 | — | 厚重外影、抢眼 specular、紫 SaaS、黑底 Bloomberg、牛油果绿 |

### 底板轻盈渐变（溪光日照 Sunlit Creek · 四层漂动光晕）

底板采用浅亮自然水色画布 `#F7FAFD → #EFF6FC → #E2F0FA`（`155deg`）+ **四层缓缓漂动的柔和光晕**（`.aura` 独立装饰层或等价径向叠层，`blur(68px)`、`drift` 24s `ease-in-out infinite alternate`）。严禁暗黑终端、严禁模块自己再叠淡蓝渐变遮罩。减少动态（`prefers-reduced-motion: reduce`）：光晕停在静帧。

```css
/* 画布底板：溪光日照（Sunlit Creek） */
html, body, .app-shell {
  background-color: var(--canvas-mid); /* #EFF6FC 回退 */
  background-image: linear-gradient(155deg,
    var(--canvas-top) 0%,   /* #F7FAFD */
    var(--canvas-mid) 48%,  /* #EFF6FC */
    var(--canvas-bot) 100%  /* #E2F0FA */
  );
}

/* 四层柔和光晕（pointer-events: none; aria-hidden="true"） */
.aura {
  position: fixed; /* 或相对视口舞台 */
  border-radius: 50%;
  pointer-events: none;
  filter: blur(68px);
  animation: creek-aura-drift 24s ease-in-out infinite alternate;
}
/* 1. 左上自然日光金 + 珊瑚暖晕 */
.aura-sun {
  width: 520px; height: 420px; left: -110px; top: -150px;
  background: radial-gradient(circle, var(--glow-sun) 0%, var(--glow-peach) 48%, transparent 74%);
}
/* 2. 右中溪水蓝主光带 */
.aura-creek {
  width: 640px; height: 520px; right: -120px; top: 40px;
  background: radial-gradient(circle, var(--glow-creek) 0%, var(--glow-deep) 52%, transparent 74%);
  animation-delay: -7s;
}
/* 3. 底部浅溪清透水波光晕 */
.aura-aqua {
  width: 580px; height: 380px; left: 18%; bottom: -140px;
  background: radial-gradient(circle, var(--glow-aqua) 0%, var(--glow-creek) 48%, transparent 74%);
  animation-delay: -13s;
}
/* 4. 中间水波焦散亮斑 */
.aura-caustic {
  width: 340px; height: 260px; left: 46%; top: 18%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.86) 0%, rgba(255, 244, 214, 0.28) 50%, transparent 72%);
  filter: blur(44px);
  animation-delay: -4s;
}
@keyframes creek-aura-drift {
  0%   { transform: translate3d(0, 0, 0) scale(1); }
  100% { transform: translate3d(36px, 24px, 0) scale(1.07); }
}
```

角度 **155°**。起止：`#F7FAFD` → `#EFF6FC` → `#E2F0FA`。四层光晕透过无色三层玻璃自然透出暖冷交汇，禁止模块自己再叠淡蓝遮罩、禁止脏灰/绿叶/紫渐变。

---

## 字体

Netflix 气质的合法配对。不要托管或热链 Netflix Sans / SF 字体文件。

拉丁：Plus Jakarta Sans（几何新无衬线，Graphik 近亲，Google Fonts）。
中文：Noto Sans SC（思源黑体家族，Netflix CJK 邻近）。

```css
--font-sans: "Plus Jakarta Sans", "Noto Sans SC", sans-serif;
--font-display: "Plus Jakarta Sans", "Noto Sans SC", sans-serif;
--font-mono: "Plus Jakarta Sans", "Noto Sans SC", ui-monospace, monospace;
```

全体界面文字走这套栈。金额、权益、RSI 数字加 `font-variant-numeric: tabular-nums` + `font-feature-settings: "tnum" 1`。

| 角色 | 字体 | 字重 | 大小 | 行高 |
| --- | --- | --- | --- | --- |
| 词标 Pulsar | display | 700 | 17px | 1 | tracking `0.02em` |
| 脉冲问候 | display | 600 | 22px | 1.25 |
| 模块标题 | display | 700 | 17px | 1.2 |
| 卡标题（小行星名） | sans | 600 | 14px | 1.2 |
| 主 tab 标签 | sans | 600–700 | 14–15px | 1 |
| 中文正文 / 聊天气泡 | sans | 400 | 15px | 1.45 |
| 说明 / 空态 / caption | sans | 400 | 13px | 1.4 · `--color-muted-foreground` |
| 草案芯片 | sans | 500–600 | 12px | 1 |
| 权益、RSI、代码、时间 | sans + tabular | 600 | 13–22px | 1.2 |
| 按钮 / 芯片 | sans | 600 | 14px | 1 · 最小高度 44px |

对比：正文与说明在泡沫底与玻璃上均 ≥ 4.5:1。不要用 Inter、IBM Plex、系统 ui-serif。不要把字号缩到不可读来给顶栏让位。

---

## CSS 变量（贴进 `:root`）

```css
:root {
  /* === primitives · sunlight on a flowing creek === */
  --creek-50: #EEF6FF;
  --creek-100: #D7ECFF;
  --creek-200: #B5DBFB;
  --creek-400: #89D4FF;
  --creek-500: #2F9AE6;
  --creek-700: #0369A1;
  --creek-800: #0C4A6E;
  --abyss-950: #082F49;
  --pepper-500: #E23D28;
  --pepper-600: #C43322;
  --pepper-700: #A12B1C;
  --sunshaft-400: #FDE68A;
  --stone-600: #3B6F8C;
  --white-100: #F8FBFF;
  --caustic: #F2F9FF;

  /* === 2026-12-17 Sunlit Creek 溪光日照底板与光晕 === */
  --canvas-top: #F7FAFD;
  --canvas-mid: #EFF6FC;
  --canvas-bot: #E2F0FA;
  --glow-sun: rgba(255, 214, 138, 0.62);
  --glow-peach: rgba(255, 168, 128, 0.36);
  --glow-creek: rgba(24, 178, 232, 0.48);
  --glow-aqua: rgba(45, 212, 191, 0.34);
  --glow-deep: rgba(12, 108, 178, 0.26);
  --ink: #0A1B2E;
  --ink-2: #3A5268;
  --ink-3: #7A8FA3;
  --brand: #0B84B8;
  --brand-deep: #075985;
  --brand-soft: rgba(11, 132, 184, 0.12);
  --tint-hue: 205;

  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 12px;
  --space-lg: 16px;
  --space-xl: 24px;
  --space-2xl: 32px;
  --space-3xl: 48px;
  --space-4xl: 64px;

  --font-sans: "Plus Jakarta Sans", "Noto Sans SC", sans-serif;
  --font-display: "Plus Jakarta Sans", "Noto Sans SC", sans-serif;
  --font-mono: "Plus Jakarta Sans", "Noto Sans SC", ui-monospace, monospace;

  --duration-fast: 140ms;
  --duration-press: 85ms;
  --duration-base: 320ms;
  --duration-morph: 460ms;
  --duration-thumb: 380ms;
  --ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1);
  --ease-liquid: cubic-bezier(0.26, 1.34, 0.42, 1);
  --ease-out: cubic-bezier(0.2, 0.8, 0.2, 1);

  --radius-sheet: 28px;
  --radius-card: 24px;
  --radius-control: 16px;
  --radius-capsule: 999px;

  /* === semantic === */
  --color-background: var(--canvas-mid);
  --color-background-shade: var(--canvas-bot);
  --color-surface: var(--white-100);
  --color-foreground: var(--ink);
  --color-muted-foreground: var(--ink-2);
  --color-border: color-mix(in srgb, var(--creek-700) 22%, transparent);
  --color-brand: var(--brand);
  --color-cta: var(--creek-700);
  --color-on-cta: var(--caustic);
  --color-destructive: var(--pepper-600);
  --color-destructive-text: var(--pepper-700);
  --color-on-destructive: #fff;
  --color-live-off: var(--creek-700);
  --color-live-on: var(--pepper-500);
  --color-kill-armed: var(--creek-800);
  --color-pnl-up: var(--creek-800);
  --color-pnl-down: var(--pepper-700);
  --color-focus: var(--creek-500);

  /* 2026-12-17 Apple Liquid Glass 三层无色高折射（颜色由底板光晕自然透出） */
  /* L3 控制玻璃：.chrome-bar / #composer / .sheet-dialog / .status-pop / #pulse-slot */
  --glass-l3-bg: linear-gradient(155deg, rgba(255, 255, 255, 0.44) 0%, rgba(255, 255, 255, 0.14) 48%, rgba(255, 255, 255, 0.32) 100%);
  --glass-l3-blur: 42px;
  --glass-l3-saturate: 2.35;
  --glass-l3-brightness: 1.05;
  --glass-l3-border: rgba(255, 255, 255, 0.78);
  /* L1 内容玻璃：.module / .dw-block（禁止叠淡蓝渐变遮罩） */
  --glass-l1-bg: linear-gradient(160deg, rgba(255, 255, 255, 0.42) 0%, rgba(255, 255, 255, 0.20) 55%, rgba(255, 255, 255, 0.30) 100%);
  --glass-l1-blur: 32px;
  --glass-l1-saturate: 2.05;
  --glass-l1-brightness: 1.03;
  --glass-l1-border: rgba(255, 255, 255, 0.68);
  /* L2 卡面：.asteroid-card / .dust-row / .chartbox / .stat */
  --glass-l2-bg: linear-gradient(168deg, rgba(255, 255, 255, 0.64) 0%, rgba(255, 255, 255, 0.36) 100%);
  --glass-l2-border: rgba(255, 255, 255, 0.86);
  /* 兼容别名 */
  --glass-tint: rgba(255, 255, 255, 0.30);
  --glass-clear: rgba(255, 255, 255, 0.20);
  --glass-fill: var(--glass-tint);
  --glass-blur: var(--glass-l3-blur);
  --glass-saturate: var(--glass-l3-saturate);
  --glass-spec: rgba(255, 255, 255, 0.92);
  --glass-refraction: rgba(137, 212, 255, 0.10);
  --module-fill: rgba(255, 255, 255, 0.30);
  --module-blur: var(--glass-l1-blur);
  --card-fill: rgba(255, 255, 255, 0.48);
  --card-blur: 16px;

  --sleeve-crypto: var(--creek-500);
  --sleeve-equity: var(--sunshaft-400);
  --sleeve-future: var(--stone-600);

  --rsi-line: var(--creek-800);
  --rsi-oversold: var(--stone-600);
  --rsi-overbought: var(--pepper-500);

  /* === component === */
  --chrome-dock-max: 1240px;   /* 脉冲与自转统一宽度：min(1240px, calc(100% - 24px)) */
  --chrome-offset: 56px;       /* 实测含安全边 */
  --chrome-height: 54px;       /* 三栏悬浮胶囊顶栏 */
  --chrome-gap: 16px;
  --chrome-tab-min: 124px;     /* 主 tab 最小命中宽（≥120px） */
  --chrome-dot: 6px;
  --chrome-dot-gap: 4px;
  --pop-visual-h: 22px;          /* 浮层行/按钮视觉高 · 旧 ~44 砍半 */
  --pop-pad-y: 5px;
  --pop-pad-x: 8px;
  --pop-title: 9px;
  --pop-body: 11px;
  --pop-action: 12px;
  --pop-radius: 12px;
  --scroll-thumb: 2px;           /* 卡内纵滚默认拇指；旧 4–6 → 半宽 */
  --scroll-thumb-hover: 3px;     /* hover 上限写死；禁止 ≥6 */
  --scroll-edge-inset: 0px;      /* 贴内右缘 */
  --scroll-content-gutter: 12px; /* 正文与滑条空气 */
  --scroll-track-inset-y: 10px;  /* 轨道上下缩进 · 勿顶天立地 */
  --module-pad: 20px;
  --composer-max: 640px;
  --hit: 44px;
  --pulsar-size-send: 20px;
  --pulsar-size-thread: 40px;
  --pulsar-size-think: 18px;
  --duration-pulsar: 1.8s;
  --button-bg: var(--color-cta);
  --button-fg: var(--color-on-cta);
  --input-bg: color-mix(in srgb, var(--white-100) 78%, transparent);
  --focus-ring: 0 0 0 2px var(--color-background), 0 0 0 4px var(--color-focus);
  --kill-banner-bg: color-mix(in srgb, var(--pepper-500) 12%, var(--creek-50));

  --asteroid-card-w: 140px;
  --asteroid-card-h: 168px;
  --asteroid-card-radius: 20px;
  --asteroid-card-pad: 12px;
  --asteroid-size-card: 80px;
  --asteroid-size-pulse: var(--asteroid-size-card);
  --asteroid-size-spin: var(--asteroid-size-card);
  --asteroid-size-hero: 176px;
  --asteroid-size-token: 22px;
  --asteroid-rim-glow: 2px;     /* 贴边软影发光 ≤2px；禁止有色描边 / 色圈 / 分离圆环 */
  --asteroid-badge: 22px;       /* 角标槽：已钉住时右上钉占位；资产线 SVG 主在板块头 */
  --asteroid-dot: 8px;
  --planet-void: #05080c;
  --sessions-rail: 52px;
  --tape-spark-w: 56px;
  --tape-spark-h: 28px;
  --tape-search-fill: color-mix(in srgb, var(--white-100) 22%, color-mix(in srgb, var(--creek-100) 14%, transparent));
  --tape-search-fill-focus: color-mix(in srgb, var(--white-100) 32%, color-mix(in srgb, var(--creek-100) 16%, transparent));
  --tape-search-hairline: color-mix(in srgb, var(--creek-700) 18%, transparent);
  --tape-search-hairline-focus: color-mix(in srgb, var(--creek-500) 42%, transparent);
  --tape-suggest-bg: color-mix(in srgb, var(--white-100) 72%, color-mix(in srgb, var(--creek-50) 28%, transparent));
  --tape-suggest-hairline: color-mix(in srgb, var(--creek-700) 16%, transparent);
  --tape-suggest-active: color-mix(in srgb, var(--creek-200) 36%, transparent);

  /* === 2026-12-18 第一轮改造：上下文整理胶囊 · 线程内审批卡 · 三态诚实行情 === */
  /* 旧 --pulse-context-* 常驻圆环已从输入栏撤除；上下文整理提示走线程内轻量胶囊 */
  --context-notice-bg: color-mix(in srgb, var(--white-100) 56%, color-mix(in srgb, var(--creek-100) 24%, transparent));
  --context-notice-border: color-mix(in srgb, var(--creek-700) 16%, transparent);
  --context-notice-ink: var(--creek-800);

  /* 递归自我改进 · 对话线程内 L3 轻玻璃报备审批卡 .self-improve-card */
  --si-card-radius: 22px;
  --si-card-pad: 18px;
  --si-card-gate-bg: color-mix(in srgb, var(--creek-100) 34%, var(--white-100));
  --si-card-gate-border: color-mix(in srgb, var(--creek-700) 16%, transparent);

  /* 实时行情三态诚实指示点与胶囊（斯普特尼克 #sputnik-quote-stream + 顶栏行情点/浮层同步） */
  --quote-dot-stopped: color-mix(in srgb, var(--ink-2) 55%, transparent);
  --quote-dot-all: #2BB8C4;
  --quote-dot-all-deep: #0E7490;
  --quote-dot-partial: #D97706;           /* 暖琥珀提示点：部分订阅（如币安连上、盈透 TWS 未通） */
  --quote-partial-bg: color-mix(in srgb, #F59E0B 14%, var(--white-100));
  --quote-partial-border: color-mix(in srgb, #D97706 34%, transparent);
  --quote-partial-ink: #92400E;           /* 深琥珀字：浅色玻璃上对比度 ≥4.5:1 */
  --quote-all-bg: color-mix(in srgb, #2BB8C4 14%, var(--white-100));
  --quote-all-border: color-mix(in srgb, #0E7490 28%, transparent);
  --quote-all-ink: #0E7490;

  --book-side: 28px;
  --book-qty: 4em;
  --book-cols: var(--book-side) minmax(4.8em, 1.15fr) var(--book-qty) minmax(4.6em, 1fr) minmax(4.6em, 1fr) minmax(4.8em, 1fr);
  --sheet-action-gap: 8px;
  --sheet-action-pad-x: 12px;

  /* backtest month cells · creek paper, not a Bloomberg calendar */
  --backtest-month-gap: 6px;
  --backtest-month-radius: 12px;
  --backtest-month-up: color-mix(in srgb, var(--creek-500) 18%, var(--white-100));
  --backtest-month-up-strong: color-mix(in srgb, var(--creek-500) 32%, var(--white-100));
  --backtest-month-down: color-mix(in srgb, var(--pepper-500) 14%, var(--white-100));
  --backtest-month-down-strong: color-mix(in srgb, var(--pepper-500) 26%, var(--white-100));
  --backtest-month-zero: color-mix(in srgb, var(--creek-100) 50%, var(--white-100));

  /* === K-line & markers (Lightweight Charts · light creek paper, never dark terminal) === */
  --kline-bg: transparent;
  --kline-grid: color-mix(in srgb, var(--creek-700) 8%, transparent);
  --kline-axis-text: var(--creek-800);
  --kline-axis-border: color-mix(in srgb, var(--creek-700) 16%, transparent);
  --kline-crosshair: color-mix(in srgb, var(--creek-500) 48%, transparent);
  --kline-crosshair-label-bg: var(--creek-700);
  --kline-crosshair-label-fg: var(--caustic);
  --kline-up: #2BB8C4;          /* 阳线 / 买多溪水青填充 */
  --kline-up-wick: #0E7490;     /* 阳线边框/影线 & 「买」向上标记 */
  --kline-down: var(--pepper-500);       /* #E23D28 · 阴线 & 「平/止」向下标记 */
  --kline-down-wick: var(--pepper-600);  /* #C43322 */
  --kline-holdout-line: color-mix(in srgb, var(--stone-600) 68%, transparent);
  --kline-height-main: 320px;
  --kline-height-main-narrow: 264px;
  --kline-height-indicator: 120px;
  --kline-height-equity: 168px;
  --kline-trade-active-bg: color-mix(in srgb, var(--creek-200) 34%, transparent);

  /* === Sputnik (5-block ops & intelligence page) === */
  --sputnik-regime-bg: color-mix(in srgb, var(--white-100) 48%, color-mix(in srgb, var(--creek-100) 24%, transparent));
  --sputnik-regime-border: color-mix(in srgb, var(--creek-700) 14%, transparent);
  --sputnik-intel-badge-bg: color-mix(in srgb, var(--creek-100) 52%, transparent);
  --sputnik-intel-badge-border: color-mix(in srgb, var(--creek-700) 22%, transparent);
  --sputnik-drag-active-bg: color-mix(in srgb, var(--creek-200) 38%, transparent);
  --sputnik-pit-notice-bg: color-mix(in srgb, var(--creek-100) 44%, var(--white-100));
}
```

玻璃不是用户设置：默认 `--glass-fill: var(--glass-tint)`（**轻量透亮**）。`--glass-clear` 仅作更淡控件备用。界面不提供浓/淡开关。大模块用 `--module-fill` + `--module-blur`；策略卡用 `--card-fill` + `--card-blur`——**每个卡片/模块都要轻玻璃**，仍克制。

页面背景：走上方「底板轻盈渐变」叠层（`--creek-50` 回退 + 近白高光径向 + 淡溪蓝斜铺 + 极淡焦散晕）；不要写实大水波、脏灰蓝池面、紫渐变、绿叶装饰。内容在底下透出层次。顶栏是固定轻玻璃，**必须**用 `--chrome-offset`（实测顶栏高度）+ `--chrome-gap` 把第一列完整让出来。人偏方案甲时：状态并进顶栏但须扁薄——微图标或态点，勿占大宽高；不要再画「顶栏下独立厚玻璃大条」。

---

## Liquid Glass（Apple Liquid Glass 三层无色高折射材质）

Apple 的材料，不是壁纸。底色由「溪光日照」四层光晕自然透出，三层玻璃均采用**无色白透高折射材质**。**严禁**在 `.module` 自己再叠一层淡蓝渐变遮罩，**严禁**铺满实心白砖，**严禁**暗黑终端。

| 规则 | 做 | 不做 |
| --- | --- | --- |
| 三层分工 | **L3 控制玻璃**（`.chrome-bar` / `#composer` / `.sheet-dialog` / `.status-pop` / `#pulse-slot`）· **L1 内容玻璃**（`.module` / `.dw-block`）· **L2 卡面**（`.asteroid-card` / `.dust-row` / 图表盒 / 统计卡） | 整页一张毛玻璃墙纸；实心白砖；模块自己叠淡蓝遮罩 |
| 无色白透渐变 | L3 `0.44→0.14→0.32` · L1 `0.42→0.20→0.30` · L2 `0.64→0.36` | fill ≥0.7 死白实心砖；旧淡蓝渐变叠底 |
| blur / saturate / brightness | L3 `blur(42px) saturate(2.35) brightness(1.05)` · L1 `blur(32px) saturate(2.05) brightness(1.03)` | 无折射实色方块 |
| 镜面高光与指针随动 | L3 顶/左 `1.5px` 亮白镜面缘 + `--gx`/`--gy` 随动光斑；L1 顶 `1.5px` 亮白发丝；L2 顶 `1.5px` 高光 + `--gx`/`--gy` 随动光斑 | 大块黑影；厚蓝框 |
| 浓/淡 | 产品默认无色高折射轻玻璃 | 界面浓淡开关 |
| 减少透明 | `prefers-reduced-transparency: reduce` → 三层回退实色 `--color-surface`（`#F8FBFF`），关 blur | 无视系统设置 |
| 文字 | `--ink` `#0A1B2E` / `--ink-2` `#3A5268`；对比 ≥4.5:1 | 半透明白字 |

三层实现 CSS（`--gx`/`--gy` 由指针 `pointermove` 更新，默认 `22% 18%` / `28% 20%`）：

```css
/* L3 控制玻璃：顶栏 .chrome-bar / 输入框 #composer / 审视层 .sheet-dialog / 浮层 .status-pop / #pulse-slot */
.glass,
.chrome-bar,
#composer,
.sheet-dialog,
.status-pop,
#pulse-slot {
  position: relative;
  background:
    radial-gradient(240px circle at var(--gx, 22%) var(--gy, 18%), rgba(255, 255, 255, 0.52), transparent 65%),
    var(--glass-l3-bg);
  -webkit-backdrop-filter: blur(var(--glass-l3-blur)) saturate(var(--glass-l3-saturate)) brightness(var(--glass-l3-brightness));
  backdrop-filter: blur(var(--glass-l3-blur)) saturate(var(--glass-l3-saturate)) brightness(var(--glass-l3-brightness));
  border: 1px solid var(--glass-l3-border);
  box-shadow:
    inset 0 1.5px 1px rgba(255, 255, 255, 0.98),
    inset 1.5px 0 1.5px rgba(255, 255, 255, 0.62),
    inset 0 -2px 4px hsla(var(--tint-hue), 60%, 24%, 0.09),
    0 1px 2px rgba(255, 255, 255, 0.45),
    0 22px 52px -18px hsla(var(--tint-hue), 55%, 24%, 0.24);
}

/* L1 内容玻璃：大模块 .module / 斯普特尼克块 .dw-block（禁止叠淡蓝渐变遮罩） */
.module,
.dw-block {
  position: relative;
  background: var(--glass-l1-bg);
  -webkit-backdrop-filter: blur(var(--glass-l1-blur)) saturate(var(--glass-l1-saturate)) brightness(var(--glass-l1-brightness));
  backdrop-filter: blur(var(--glass-l1-blur)) saturate(var(--glass-l1-saturate)) brightness(var(--glass-l1-brightness));
  border: 1px solid var(--glass-l1-border);
  box-shadow:
    inset 0 1.5px 0 rgba(255, 255, 255, 0.92),
    inset 0 -1px 2px hsla(var(--tint-hue), 50%, 24%, 0.06),
    0 16px 38px -22px hsla(var(--tint-hue), 50%, 24%, 0.22);
}

/* L2 卡面：.asteroid-card / .dust-row / 图表盒 / 统计卡 */
.asteroid-card,
.dust-row,
.sputnik-regime-card,
.apple-card {
  position: relative;
  background:
    radial-gradient(180px circle at var(--gx, 28%) var(--gy, 20%), rgba(255, 255, 255, 0.68), transparent 62%),
    var(--glass-l2-bg);
  border: 1px solid var(--glass-l2-border);
  box-shadow:
    inset 0 1.5px 0 rgba(255, 255, 255, 0.98),
    inset 0 -1px 1.5px hsla(var(--tint-hue), 45%, 26%, 0.06),
    0 2px 4px hsla(var(--tint-hue), 40%, 20%, 0.04),
    0 12px 28px -16px hsla(var(--tint-hue), 50%, 24%, 0.24);
}
```

球缘 rim light（**无有色描边**；体积来自贴边软影 + 高光，不是色线）：

```css
/* 禁止 0 0 0 Npx 实体色线；只要贴边软影 ≤2px + inset 高光 + 接触影 */
box-shadow:
  0 0 var(--asteroid-rim-glow) 0
    color-mix(in srgb, var(--caustic) 55%, transparent),
  0 8px 18px -10px rgba(8, 30, 50, 0.42),
  inset 0 1px 2px rgba(255, 255, 255, 0.55);
```

主 tab 凹槽轨道 + 半透明液态水滴透镜 `.mode-thumb`：

```css
/* 轨道：inset 凹面，两项标签常驻槽内 */
.mode-switch {
  min-height: var(--hit); /* ≥44 */
  border-radius: var(--radius-capsule);
  padding: 3px;
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.42);
  box-shadow:
    inset 0 1.5px 3px hsla(var(--tint-hue), 45%, 22%, 0.08),
    inset 0 -1px 1px rgba(255, 255, 255, 0.65);
}
/* 拇指：半透明液态水滴透镜（不再是实心纯白贴片） */
.mode-thumb {
  border-radius: var(--radius-capsule);
  background: linear-gradient(155deg,
    rgba(255, 255, 255, 0.74) 0%,
    rgba(255, 255, 255, 0.24) 48%,
    rgba(255, 255, 255, 0.52) 100%);
  -webkit-backdrop-filter: blur(20px) saturate(2.20) brightness(1.06);
  backdrop-filter: blur(20px) saturate(2.20) brightness(1.06);
  border: 1px solid rgba(255, 255, 255, 0.92);
  box-shadow:
    inset 0 1.5px 1px #FFFFFF,
    inset 0 -1.5px 2px hsla(var(--tint-hue), 55%, 26%, 0.10),
    0 4px 14px -4px hsla(var(--tint-hue), 50%, 24%, 0.24),
    0 1px 2px rgba(255, 255, 255, 0.50);
  transition:
    transform var(--duration-thumb) var(--ease-spring),
    opacity 200ms var(--ease-out),
    width 360ms var(--ease-spring),
    background 200ms var(--ease-out),
    box-shadow 220ms var(--ease-out);
}
/* 按压微胀：scale(1.06, 1.08)；滑动瞬间横向弹性拉伸：scaleX(1.10) scaleY(0.94)；松手弹簧回弹 */
.mode-switch.is-pressing .mode-thumb { transform: scale(1.06, 1.08); }
.mode-switch.is-sliding .mode-thumb { transform: translateX(var(--thumb-x, 0)) scaleX(1.10) scaleY(0.94); }
/* 2026-12-20 斯普特尼克页顶栏互斥单一选中态：两枚主 tab 均 aria-pressed="false"，滑块淡出微收起 */
html[data-view="datawarehouse"] .mode-thumb {
  opacity: 0;
  transform: translateX(var(--thumb-x, 100%)) scale(0.92);
  pointer-events: none;
}
/* 顶栏 #chrome-datawarehouse：脉冲与自转均默认收起为 S1 图标胶囊；仅激活斯普特尼克页时平滑展开文字（≤900px 仍收成图标） */
#chrome-datawarehouse .sputnik-entry-label {
  display: inline-block;
  max-width: 0;
  opacity: 0;
  overflow: hidden;
  white-space: nowrap;
  margin-left: 0;
  transition: max-width 240ms var(--ease-liquid), opacity 180ms var(--ease-out), margin-left 240ms var(--ease-liquid);
}
html[data-view="datawarehouse"] #chrome-datawarehouse .sputnik-entry-label,
#chrome-datawarehouse[aria-pressed="true"] .sputnik-entry-label {
  max-width: 6em;
  opacity: 1;
  margin-left: 6px;
}
@media (max-width: 900px) {
  html[data-view="datawarehouse"] #chrome-datawarehouse .sputnik-entry-label,
  #chrome-datawarehouse[aria-pressed="true"] .sputnik-entry-label {
    max-width: 0;
    opacity: 0;
    margin-left: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  html[data-view="datawarehouse"] .mode-thumb {
    transition: none;
    transform: translateX(var(--thumb-x, 100%));
  }
  #chrome-datawarehouse .sputnik-entry-label { transition: none; }
}
```

同心圆角：父 `--radius-sheet` 28，内边距 12，子输入 `--radius-control` 16（28−12）。胶囊控件不跟卡片抢圆角。嵌套 padding 从父半径里减。

顶栏不得盖住内容：`html` 在自转下 `scroll-padding-top: calc(var(--chrome-offset) + var(--chrome-gap))`；文档流里放等高 spacer。命中区 ≥ 44px。

---

## 资产线色码

颜色只作列身份，**不是**盈亏。盈亏另用 `--color-pnl-up/down` + 符号。溪水/焦散/椒，不是牛油果，也不是旧终端套。

用户文案用 **资产线** 或 **市场**，不要把 “sleeve” 写进中文句子。协议 id 用 muted 等宽/表格数字标在旁边。

| `sleeve_id` | 中文 | 市场 / 标的 | Token | Hex | 用法 |
| --- | --- | --- | --- | --- | --- |
| `crypto_spot` | BTC 现货 | `binance_spot` / BTCUSDT | `--sleeve-crypto` | `#2F9AE6` | 列身份左条等；**卡面/板块头角标**用 Bitcoin 橙圆₿（`#F7931A`），见「三线商标形 SVG」 |
| `us_equity` | 美股 | `ibkr_equity` / SPY | `--sleeve-equity` | `#FDE68A` | 列身份；角标 = **青色折带 N** `#00A3C4`（非 wordmark） |
| `us_future` | 美股期货 | `ibkr_futures` / MES | `--sleeve-future` | `#3B6F8C` | 列身份；角标 = **折角单据+币**扁平插画（非远期箭头） |

规则：

- 三列永远同时渲染，缺数据用空态，不隐藏列。
- 禁止把合计做成第四个可交易数字。**分账合计 · 仅展示，不是交易数字** 只可出现在顶栏资产浮层脚注（§16；个人资产大模块已废），不可写成可交易第四列。
- 列身份色点旁必须有文字标签；小行星卡面/板块头改用**商标形 SVG**，不再只靠色点。
- 晋升键是 `(factor_id, sleeve_id)`；界面写「因子 × 资产线」。
- 小行星板块按上表三线分列；模拟实测挂板块头 + 审视层，不复活 `#mod-paper`。

金额默认 USD，顶栏切换 USD ↔ CNY。`$12,345.67` / `¥12,345.67`。三本账仍分列，不合成交易权益。

---

## 状态色（与资产线分离）

| 语义 | Token | 文字备份 |
| --- | --- | --- |
| LIVE 关闭 | `--color-live-off` | LIVE 关闭 |
| LIVE 开启 | `--color-live-on` | LIVE 开启 |
| 停机待命 | `--color-kill-armed` | 停机待命 |
| 已停机 / 拒绝 | `--color-destructive-text` | 已停机 / 拒绝 |
| 模拟实盘 | `--color-live-off` | 模拟实盘 / 模拟实测中 |
| 权益涨 | `--color-pnl-up` | `+` 前缀 |
| 权益跌 | `--color-pnl-down` | `−` 前缀 |

Send / 光斑用溪水水体，不用涨跌绿。LIVE 开启不是成功态。灯笼椒只用于停机 / LIVE 开 / 拒绝。

顶栏不再放「非投资建议」，也不再用文字药丸或常驻 `$ / ¥` 滑块写主网 / 停机 / 券商 / 币种。这些状态**全部收束成 6px 微点**（停机 / 暂停 / 行情 / 币种 / 钥匙等），排在扁顶栏右侧。鼠标靠近或点击（触控仅 press）才出**轻玻璃小浮层**说明或切换；浮层走控制层玻璃（fill 0.20–0.30），禁厚砖。点本身不可开主网、不可直接停机。

---

## RSI 图表语言

**RSI = Relative Strength Index / 相对强弱指标。** 只出现在斯普特尼克「市场环境与关注名单」、回测副图，或脉冲线程内事实卡。禁止把 Recursive Self-Improvement / 递归自我改进画成这条线或缩写成 RSI。

水平振荡条，定义域 **0–100**。

| 元素 | 规格 |
| --- | --- |
| 轨道 | 高 8px，泡沫底 |
| 超卖带 0–os | `--rsi-oversold` @ 18% 透明 |
| 超买带 ob–100 | `--rsi-overbought` @ 18% 透明 |
| 针 | 2px `--rsi-line`；无数据隐藏针，文案「待接入」 |
| 默认阈值 | 超卖 30 / 超买 70；若因子 `params` 有值则用之 |
| 区标签 | 超卖 / 中性 / 超买（必有文字） |

无数据：阈值刻度仍在，值为 `—`。不要画假走势。`prefers-reduced-motion`：针不扫。

上下文容量管理已改为静默后台运行（悬停 `#pulse-model` 看详情，真正整理时才在线程内出 `.pulse-context-notice` 胶囊），不用 RSI 振荡轨道，也不代表递归自我改进。

---

## 问候光斑 ≠ 小行星

问候光斑仍是 88px 淡溪水玻璃球，不是行星照片。小行星是 **真实行星 / 卫星照片**，圆形裁切（`border-radius: 50%` + `object-fit: cover`），同一套光源叠在照片上：左上高光、右下软影、**贴边软影发光**（无有色描边）。软影 **≤2px** blur + 极淡 inset 高光。禁止有色描边 / 色圈、与球分离的圆环、离球有缝、宽暗环。对照 `方案甲-定稿-淡晕球影凹槽.jpg`。不是程序岩体，不是 emoji，也不把照片涂成溪水或资产线色。照片只出现在策略卡和展开英雄位。资源在 `/planets/<file>`，不外链。

| | Pulse 问候光斑 | 小行星 |
| --- | --- | --- |
| 角色 | Agent 在场 | 一套命名策略 |
| 卡片 | 无卡 | 脉冲排与自转带 **同一固定卡面** `--asteroid-card-w/h`（140×168）· 圆角 20px · **轻玻璃** fill 0.38–0.50。网格定高定宽，不随名称收缩 |
| 球体 | 88px 正圆溪水玻璃 | 卡内 80px / 展开 176px / 对准标记 22px。正圆照片，背景 `--planet-void`（不得成宽暗井） |
| 球缘 | 无暗环 · 软缘即可 | **无描边**；`--asteroid-rim-glow` **≤2px** 贴边软影 + inset 高光 + 接触影 |
| 材质 | 溪水高光混约 40% 向白，无夜面 | 512px JPG 圆裁。卡面与英雄共用一张图。统一光照是 CSS 叠层，不改反照率。英雄可略加强软影，**仍禁止色线描边** |
| 色 | 单一淡溪水 | 照片本身的颜色。资产线标主挂板块头（BTC 橙圆₿ / **折带 N** / **折角单据+币**）；已钉住卡面右上只钉。卡面禁止市场词文案 |
| 标题 | 无 | 行星正下一行。`white-space: nowrap; overflow-x: auto; text-overflow: clip;` **禁止省略号**。种子名去掉资产线后缀；自定义名按用户所写 |
| 运动 | 4.8s 呼吸 | 卡静止。展开卡可短弹簧放大；英雄在允许动态时有轻微透视。`prefers-reduced-motion` 去掉放大和透视，凸面静帧保留 |
| 可点 | 否 | 脉冲对准（`aria-pressed`）；自转展开为大卡（`aria-expanded` + 选中：更透 fill / inset 虚光 / 发亮发丝 / 外晕 / 轻凸起；**禁粗色实线**） |
| 名称 | 无 | 必有（草案写「未命名」） |

### 照片目录与稳定分配

源目录 `design-system/pulsar/plantsicon/icons/`。用 `.jpg`，跳过 `.tif` 重复件。不进图标集的文件：`00_solar_system_montage.jpg`（拼贴）、`10_earth_blue_marble_2012.jpg`（与阿波罗 17 蓝弹珠过近）、`19_titan_voyager_globe.jpg`（一帧里两个天体）、`25_dione_cassini.jpg`（不是球体肖像）。其余 24 张按文件名排序，服务在 `src/pulsar/api/static/planets/`。

24 个非噪声种子包 `ast_{factor_id}_{sleeve_id}` 按 `hash32(id)` 升序，与上面的文件序一一配对。同一 id 永远同一张图，24 包互不重复。未知 id（含 `draft:`）用 `hash32(id) % 24`。改文件表会重排，所以两张表都冻在 `index.html` 的 `PLANET_FILES` / `PLANET_PACK_IDS`。

| id | 照片 |
| --- | --- |
| `ast_rsi2_mr_crypto_spot` | `01_mercury_messenger_color.jpg` |
| `ast_rsi14_slope_us_equity` | `02_venus_magellan_globe.jpg` |
| `ast_rsi_vol_crypto_spot` | `03_earth_apollo17_blue_marble.jpg` |
| `ast_rsi21_mr_crypto_spot` | `05_jupiter_cassini_portrait.jpg` |
| `ast_rsi7_mr_us_future` | `06_saturn_cassini_greatest_portrait.jpg` |
| `ast_rsi14_mr_crypto_spot` | `07_uranus_voyager2.jpg` |
| `ast_rsi7_mr_crypto_spot` | `08_neptune_voyager_full.jpg` |
| `ast_rsi_div20_us_equity` | `09_pluto_new_horizons_true_color.jpg` |
| `ast_rsi14_mr_us_equity` | `12_mercury_messenger_globe_PIA15162.jpg` |
| `ast_rsi7_mr_us_equity` | `13_venus_magellan_PIA00271.jpg` |
| `ast_rsi14_slope_crypto_spot` | `14_moon_galileo_western.jpg` |
| `ast_rsi_vol_us_equity` | `15_io_galileo_true_color.jpg` |
| `ast_rsi21_mr_us_equity` | `16_europa_galileo.jpg` |
| `ast_stochrsi14_us_equity` | `17_ganymede_galileo.jpg` |
| `ast_stochrsi14_us_future` | `18_callisto_globe.jpg` |
| `ast_rsi14_slope_us_future` | `20_titan_cassini_orange.jpg` |
| `ast_rsi2_mr_us_equity` | `21_enceladus_cassini_stripes.jpg` |
| `ast_rsi_div20_crypto_spot` | `22_mimas_cassini.jpg` |
| `ast_rsi2_mr_us_future` | `23_rhea_cassini.jpg` |
| `ast_rsi_div20_us_future` | `24_iapetus_cassini.jpg` |
| `ast_rsi_vol_us_future` | `26_tethys_cassini.jpg` |
| `ast_stochrsi14_crypto_spot` | `27_hyperion_cassini.jpg` |
| `ast_rsi21_mr_us_future` | `28_triton_voyager.jpg` |
| `ast_rsi14_mr_us_future` | `29_miranda_voyager.jpg` |

### 等大卡

`.asteroid-belt` 用 `grid-template-columns: repeat(auto-fill, var(--asteroid-card-w))` + `grid-auto-rows: var(--asteroid-card-h)`。脉冲空态同一套 `.asteroid-card`，横向滚。禁止 shrink-to-content。

### 角标与钉（冲突层级）

| 优先级 | 卡面右上（inset ≈8px） | 资产线 SVG |
| --- | --- | --- |
| **已钉住** | **只放钉图标**（见下） | **让位**到板块头标题旁（必有）；卡面可选左下/状态行旁小号，**勿叠右上** |
| **未钉住** | **可空** | 主挂板块头；卡面右上可不画资产线标（靠板块语境识别） |

**钉图标规格：** 钉/图钉 glyph **12–14px**；溪水（`--creek-500`）或 ink；**无底色、无 creek-soft 圆底、无药丸**——只留字形。读屏「已钉住」。禁「pin / 已 pin」。脉冲问候排同款卡同样右上钉。

**资产线 SVG：** 一律产品内嵌；禁外链/CDN/字体图标包/emoji。`aria-hidden`；市场名进 `aria-label`。其它诚实状态芯片可留，市场词从卡面 meta 删除。

### 品牌与系统图标（2026-12-17 定稿 · P2 与 S1）

#### 1. Pulsar 主图标（P2 · 脉冲星核 + 干涉环 + 透环极光束）

- **星体主球：** `design-system/pulsar/marks/pulsar-star-core.jpg`（512×512 高清 JPG，源路径见 `marks/pulsar-star-core.source.md`），圆形裁切居中置于最底层（`border-radius: 50%; object-fit: cover;`）。
- **干涉环与极光束叠层：** `design-system/pulsar/marks/pulsar-p2.svg`（`viewBox="0 0 68 68"`，中心透明，含外围 B 方案两道断开的同心干涉弧 + 暖金伴星点 `#F59E0B` + 斜向极光束）。
- **顶栏实寸组合（`.brand`）：** 外包 20–22px 相对容器内叠入外环 SVG（20px）与中心圆形星体 `<img>`（12–14px，无硬色边框）；脉冲/思考大尺寸场景可用 56–68px 版本，允许外环缓慢旋转与极光束呼吸明灭（`prefers-reduced-motion: reduce` 静帧）。

#### 2. 斯普特尼克卫星图标（S1 · 经典 Sputnik-1 四天线）

- **文件：** `design-system/pulsar/marks/sputnik-s1.svg`（`viewBox="0 0 24 24"`、单色 `currentColor`、`stroke-width="1.7"`、`stroke-linecap="round"`、`stroke-linejoin="round"`）。
- **挂载：** 顶栏 `#chrome-datawarehouse[data-surface="sputnik"]`（脉冲与自转默认均收起为 `S1` 卫星图标胶囊 `aria-label="斯普特尼克"`，仅进入斯普特尼克页 `html[data-view="datawarehouse"]` / `aria-pressed="true"` 时平滑展开「斯普特尼克」文字，≤900px 仍收成图标）以及斯普特尼克整页 `#dw-title` 前置徽标。

```svg
<!-- sputnik-s1.svg -->
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <circle cx="9.5" cy="9.5" r="4"/>
  <path d="M12.8 7.5 L20 3.5 M13.3 10.2 L21 9.5 M10.5 13.2 L16.5 20.5 M7.8 13 L8.5 21"/>
</svg>
```

### 三线商标形 SVG（2026-12-17 更新：保留 BTC / 美股 N，美股期货升级 G2 线稿）

**主挂载：板块头** 显示 **18–20px**。卡面次要位（仅未与钉冲突时）≤ `--asteroid-badge` ≈22px。整卡仍服从溪水玻璃。

#### 渲染硬规则（开发替换 `sleeveBadgeSvg()` 必守）

| 规则 | 要求 |
| --- | --- |
| 矢量 | **只许 inline SVG**（美股可用既有的 `nasdaq-ribbon-n.png` 或 `us-equity-nasdaq-n.svg`；BTC 与美股期货用 inline SVG）；禁外链 / CDN / emoji / 字体图标包 |
| viewBox | **≥ 64×64**（定稿均为 `0 0 64 64`）。20px 小尺寸下保持锐利不糊 |
| 显示尺寸 | CSS / 属性 `width`/`height` **18–20px**（板块头） |
| overflow | SVG 设 **`overflow="visible"`** |
| 无障碍 | 角标 `aria-hidden="true"`；市场名进板块头 / 按钮 `aria-label` |
| `$` | **禁止 `<text>`** 画美元符；必须 `path` |
| 废 | 旧版 `viewBox="0 0 16 16"` 粗 path；旧版红铅笔彩标期货单据（`us-future-contract-flat.png` 仅保留归档，不再作为界面主引用） |

定稿文件（`crypto-spot-bitcoin.svg`、`nasdaq-ribbon-n.png`、`us-equity-nasdaq-n.svg` 与 `planets/*.jpg` 严禁修改或删除）：

- `design-system/pulsar/marks/crypto-spot-bitcoin.svg`（不变）
- `design-system/pulsar/marks/us-equity-nasdaq-n.svg` / `nasdaq-ribbon-n.png`（不变）
- `design-system/pulsar/marks/us-future-contract.svg`（**2026-12-17 更新为 G2 极简墨蓝线稿**；`us-future-contract-flat.png` 仅归档）

| `sleeve_id` | 形 | 色 |
| --- | --- | --- |
| `crypto_spot` | 正圆橙底 + 白 ₿（双竖线 B） | `#F7931A` / `#FFFFFF` |
| `us_equity` | 纳斯达克**连续折带 N** | `#00A3C4` |
| `us_future` | **G2 极简墨蓝线稿**：双层叠页 + 右上折角 + 4 点折线 + 4 根柱状图 + 右下 `$` 硬币 + 向上箭头 | 深石板墨蓝 **`#0A1B2E`** 线稿（白填充遮挡底页 `#FFFFFF`），20px 下清晰不糊 |

#### 定稿 markup（粘进 `index.html`）

**crypto_spot**（不变）

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="18" height="18" overflow="visible" aria-hidden="true">
  <circle cx="32" cy="32" r="30" fill="#F7931A"/>
  <path fill="#FFFFFF" d="M44.08 27.55c.59-3.94-2.41-6.06-6.52-7.47l1.33-5.35-3.25-.81-1.3 5.2c-.85-.21-1.73-.41-2.6-.6l1.31-5.24-3.25-.81-1.33 5.34c-.71-.16-1.4-.32-2.08-.49l0-.02-4.48-1.12-.87 3.47s2.41.55 2.36.59c1.32.33 1.56 1.2 1.52 1.89l-1.52 6.09c.09.02.21.06.34.11l-.34-.09-2.13 8.54c-.16.4-.57 1-1.45.77.03.05-2.36-.59-2.36-.59l-1.61 3.72 4.24 1.06c.79.2 1.56.4 2.32.6l-1.35 5.4 3.25.81 1.33-5.34c.89.24 1.74.46 2.58.67l-1.32 5.31 3.25.81 1.34-5.4c5.54 1.05 9.71.62 11.47-4.39 1.42-4.03-.07-6.35-3-7.86 2.13-.49 3.73-1.89 4.15-4.78zm-7.92 11.12c-1.07 4.31-8.33 1.98-10.68 1.39l1.91-7.65c2.35.59 9.91 1.76 8.77 6.26zm1.08-11.19c-.98 3.93-7.04 1.93-9 1.44l1.73-6.94c1.96.49 8.3 1.4 7.27 5.5z"/>
</svg>
```

**us_equity**（不变）

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="18" height="18" overflow="visible" aria-hidden="true">
  <path fill="#00A3C4" d="
    M 9.2 54.2
    C 8.4 54.2 7.9 53.3 8.3 52.6
    L 16.8 15.2
    C 17.1 14.3 17.9 13.7 18.9 13.7
    L 27.2 13.7
    C 28.3 13.7 28.9 15.1 28.2 16.0
    L 24.0 28.5
    L 43.2 13.5
    C 44.0 12.8 45.1 12.5 46.1 12.5
    L 54.8 12.5
    C 56.0 12.5 56.7 14.0 56.0 15.0
    L 47.0 52.6
    C 46.7 53.5 45.8 54.2 44.8 54.2
    L 35.8 54.2
    C 34.7 54.2 34.1 52.8 34.8 51.9
    L 39.2 39.0
    L 20.0 52.8
    C 19.2 53.5 18.1 53.9 17.1 53.9
    L 9.2 53.9
    C 9.2 53.9 9.2 54.2 9.2 54.2
    Z
  "/>
</svg>
```

**us_future**（**G2 极简墨蓝 `#0A1B2E` 线稿**，`$` 为 path）

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="20" height="20" fill="none" overflow="visible" shape-rendering="geometricPrecision" aria-hidden="true">
  <path d="M14 11 H9 V51 H38" stroke="#0A1B2E" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M15 6 H39 L49 16 V35 M15 6 V54 H36" fill="rgba(255,255,255,0.88)" stroke="#0A1B2E" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M39 6 V16 H49" stroke="#0A1B2E" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M21 25 L26.5 19.5 L32.5 23 L39 16.5" stroke="#0A1B2E" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="21" cy="25" r="2.2" fill="#FFFFFF" stroke="#0A1B2E" stroke-width="2.3"/>
  <circle cx="26.5" cy="19.5" r="2.2" fill="#FFFFFF" stroke="#0A1B2E" stroke-width="2.3"/>
  <circle cx="32.5" cy="23" r="2.2" fill="#FFFFFF" stroke="#0A1B2E" stroke-width="2.3"/>
  <circle cx="39" cy="16.5" r="2.2" fill="#FFFFFF" stroke="#0A1B2E" stroke-width="2.3"/>
  <rect x="19.5" y="35" width="3.5" height="11" rx="0.8" fill="none" stroke="#0A1B2E" stroke-width="2.4"/>
  <rect x="25.5" y="30" width="3.5" height="16" rx="0.8" fill="none" stroke="#0A1B2E" stroke-width="2.4"/>
  <rect x="31.5" y="36" width="3.5" height="10" rx="0.8" fill="none" stroke="#0A1B2E" stroke-width="2.4"/>
  <rect x="37.5" y="25" width="3.5" height="21" rx="0.8" fill="none" stroke="#0A1B2E" stroke-width="2.4"/>
  <path d="M52 42 V28 M46.5 33 L52 27 L57.5 33" stroke="#0A1B2E" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="46.5" cy="47.5" r="10.5" fill="#FFFFFF" stroke="#0A1B2E" stroke-width="3.4"/>
  <path d="M46.5 41.5 V53.5 M49.5 44.2 C49.5 43 48.2 42.3 46.5 42.3 C44.8 42.3 43.7 43.2 43.7 44.3 C43.7 45.6 45 46.2 46.6 46.6 C48.4 47 49.6 47.6 49.6 49.1 C49.6 50.4 48.3 51.3 46.5 51.3 C44.7 51.3 43.5 50.5 43.5 49.2" stroke="#0A1B2E" stroke-width="2.5" stroke-linecap="round"/>
</svg>
```

`--asteroid-dot`（8px 色点）**不再**作小行星默认角标；仅非商标次要列身份点。

### 球缘 rim light（必守）

照片球 **不要有色描边 / 色圈**。3D 体积来自：**贴边软影**（`--asteroid-rim-glow` **≤2px**）+ 极淡 inset 高光 + 底部接触影。禁止 `0 0 0 Npx` 实体色线、分离圆环、离球有缝、宽暗环、宽色槽。旧描边规格（1–1.5px / 2.5px / 色圈 ≤5–6px）与「离球有缝」一律作废。`--planet-void` 垫底不得露出成宽暗井。对照 `design-system/pulsar/previews/方案甲-定稿-淡晕球影凹槽.jpg`。

### 标题

若 `hypothesis_locked` 为假且 `name === default_name`（或尚未下发 `default_name` 时名称匹配 `· BTC 现货|美股|美股期货`），展示短因子名（如 **RSI拐头** / **RSI(14)基线**）。自定义名原样。一行，横向滚，不省略。

### 展开大卡

点击自转卡：源卡 `is-open`（轻选中，见上表）+ 可选焦点环；审视层本身是 **高亮放大卡**，与源卡 **同一套**选中语——更透 fill、卡内 inset 虚光、发亮发丝、外晕、轻凸起；**禁止**粗色描边 / 第二套粗蓝框。内嵌同一张行星照片的 `--asteroid-size-hero`（更强投影、边缘光、高光；球缘仍无色线）。右上小叉关闭回到等大网格。减少动态：无透视倾斜 / 无放大动画，凸起静帧保留（`translateY(-1px)` 仍可在）。节顺序：假设 / 策略 / 回测 / 挖掘 / 复盘。英雄头随纸卷走（不 sticky），避免把策略簇夹在头与动作条之间。策略簇不加滑动拇指或额外动效。`.sheet-dialog.asteroid-expanded` 竖排 flex + `position: relative`：外框 `overflow: hidden` + pad **16–20**；`.asteroid-sheet-body` 纵滚且 `overflow-x: hidden`；`#asteroid-close` **绝对贴外框右上**（inset **6–8**，小叉 ✕，热区 ≥44，见「关闭控件」），不进 body；`#asteroid-actions` 底栏 inset **≥12–16**。不要 sticky 底栏，也不要给滚动区垫一块假高度来躲挡仓。对照：「关闭控件」表 + 「框内完整落点」表。

选中 / 展开 CSS（卡与审视层共用语法；禁粗色实线；选中 = 透 + 虚光 + 发亮发丝 + 轻凸起）：

```css
/* .asteroid-card.is-open — 发亮发丝 + 轻凸起 */
background: rgba(248, 251, 255, 0.30); /* 再透一档；区间约 0.28–0.36 */
transform: translateY(-1px); /* 轻凸起；hover 禁止位移 */
box-shadow:
  inset 0 0 21px color-mix(in srgb, var(--creek-400) 15%, transparent), /* 卡内虚光；≈ rgba(137,212,255,0.15) */
  inset 0 0 29px color-mix(in srgb, var(--caustic) 23%, transparent),   /* ≈ rgba(242,249,255,0.23) */
  inset 0 1.5px 0 rgba(255, 255, 255, 0.72), /* 顶缘高光加强 */
  0 0 0 0.5px color-mix(in srgb, var(--white-100) 78%, transparent), /* 发亮近白发丝；≈ rgba(248,251,255,0.78) */
  0 0 20px 3px color-mix(in srgb, var(--creek-500) 12%, transparent), /* 外晕再抬；≈ rgba(47,154,230,0.12) */
  0 4px 12px color-mix(in srgb, var(--abyss-950) 11%, transparent); /* 短外影 · 3D */

/* .sheet-dialog.asteroid-expanded — 同语，半径略大；框内完整落点 */
background: rgba(248, 251, 255, 0.30);
transform: translateY(-1px);
padding: 18px; /* --sheet-pad 16–20；关闭叉 inset 6–8；底栏 ≥12–16 */
box-shadow:
  inset 0 0 25px color-mix(in srgb, var(--creek-400) 13%, transparent), /* ≈ rgba(137,212,255,0.13) */
  inset 0 0 34px color-mix(in srgb, var(--caustic) 21%, transparent),   /* ≈ rgba(242,249,255,0.21) */
  inset 0 1.5px 0 rgba(255, 255, 255, 0.72),
  0 0 0 0.5px color-mix(in srgb, var(--white-100) 78%, transparent),
  0 0 22px 3px color-mix(in srgb, var(--creek-500) 11%, transparent), /* ≈ rgba(47,154,230,0.11) */
  0 4px 12px color-mix(in srgb, var(--abyss-950) 11%, transparent);
/* 禁止：border: 2px solid var(--creek-500);
   禁止：box-shadow: 0 0 0 2px var(--creek-500);
   禁止：靠 overflow-x:auto 藏裁切的关闭叉/QMT/底栏
   关闭：#asteroid-close absolute 右上 ✕ · inset 6–8 · 视觉 20–24 / 热区 ≥44 */
```

复盘曲线仅在 `evaluations[].metrics.equity_curve` 真实存在时画。空节 caption 用 muted +「草案」。回测节是审视纸上的走步报告（`#sec-backtest`），不是仪表盘：四条**净**权益 + 现金发丝，对照现任冠军与买入持有；毛收益只进 `#backtest-stats`，不进图。无 Bloomberg 格网、无十字准星、无第五条毛曲线。

---

## 组件视觉摘要

- **内容模块（自转 · L1 内容玻璃）：** 无色白透磨砂 `0.42 → 0.20 → 0.30` · `blur(32px) saturate(2.05) brightness(1.03)` · 半径 28px · 内边距 20–22px · 顶部 1.5px 亮白发丝。**严禁模块自己再叠淡蓝渐变遮罩**，太阳暖晕与溪水蓝直接从后面透出。副标题最多 1 句短句（≤18 字）。
- **策略卡（L2 卡面）：** 固定 140×168（宽裕栅格 ≤152×184）· 圆角 20px · 透亮珍珠光感 `0.64 → 0.36` + 顶 1.5px 高光边 + `--gx`/`--gy` 指针随动高光 · 悬浮轻抬 3–4px · 按压微缩 85–90ms + 弹簧回弹 · 照片球 80px · **球缘无描边，仅贴边软影 ≤2px** · 已钉住右上钉图标（无底色）/ 资产线标主在板块头（G2 极简墨蓝期货线稿 + 现有 BTC/美股 N）· **选中 = 透+虚光+发亮发丝+轻凸起；禁粗色实线**（清单 #7）。
- **审视层框内（L3 控制玻璃）：** `0.44 → 0.14 → 0.32` · `blur(42px) saturate(2.35) brightness(1.05)` · pad **16–20** · 关闭小叉贴右上 inset **6–8**（视觉 20–24 / 热区 ≥44 · aria「关闭」）· 底栏 inset **≥12–16** · 内容区纵滚、禁横滑救命 · tab 可换行（清单 #8）。
- **关闭控件：** `#asteroid-close` 可见 ✕、不进 body、不挤标题；轻玻璃发丝，禁文案胶囊「关闭」、禁粗实心块。
- **顶栏（方案甲 · L3 控制玻璃）：** `.chrome-dock` 统一宽度 `min(1240px, calc(100% - 24px))`，`.chrome-bar` 三栏网格 `1fr auto 1fr`（高 54px）；左侧 **P2**（`pulsar-star-core.jpg` + `pulsar-p2.svg` + `Pulsar`）；中间凹槽轨道 + **半透明液态水滴透镜 `.mode-thumb`**（按压微胀 `scale(1.06, 1.08)` + 滑动 `scaleX(1.10) scaleY(0.94)` + `--ease-spring` 回弹；命中 ≥44 · 段宽 ≥120；进入斯普特尼克时淡出微收起）；右侧 `#chrome-datawarehouse[data-surface="sputnik"]` 在脉冲和自转默认均收起为 `S1` 卫星图标胶囊，仅激活斯普特尼克页时平滑展开「斯普特尼克」文字（≤900px 仍收成图标）+ `#pills`/`#chrome-assets-dot`/`#ccy-open`/`#llm-open` 收进右侧整齐状态胶囊/微点槽（禁常驻 `$ / ¥` 滑块）· 靠近/点击出 **L3 半高轻玻璃浮层**（视觉 22 / 热区 ≥44，清单 #10）。
- **卡内滑条：** 贴内右缘 · thumb 2px / hover ≤3px · 正文 gutter 10–12 · 轨道上下 inset 8–12（清单 #9）。
- **层间色阶：** 模块/卡带/卡/审视同族渐变或 alpha 阶梯；缝隙透出连续溪色；禁死白/死蓝硬切。
- **页面底板：** 浅溪活力满强度基准定稿渐变玻璃球缘；近白 → `#EEF6FF` → `#D4EAF8`；晕/焦散相对满强度淡约 20–28%；**左上极淡日光** + **克制水波/焦散**（略强于滑条状态日光档，仍低于写实大波；不脏不绿）。
- **Composer：** 玻璃 sheet 半径 28px；内场同心 16px；胶囊发送。等待时 `#send` 换成脉冲星（问候光斑同族球体 + 灯塔束），旁边溪水 ghost「中止」。
- **脉冲星：** `.send-pulsar` 20px、线程等待 `.thinking .pulse-spin` 18px（`--pulsar-size-think`）。核心与 `.pulse-orb` 同一套溪水径向高光；`::before` 是穿过球心的焦散束，`--ease-liquid` 阻尼旋转。不是描边圈、不是三点。减少动态：束停在 −28°，星仍可见。
- **对话气泡：** 用户右侧 creek-200 实心；右下安静「改」（ghost，≥44px，不是第二颗发送）。机器人左侧不透明表面 + 发丝边。工具名 12px `--creek-700`。
- **思考：** 等待行就是 `details.thinking#thinking-row`，无气泡壳，不另造进度面板。summary：小脉冲星 + `.thinking-label` + Cursor 式 chevron，溪水 muted，命中 ≥44px。默认折叠。label 随 `data-phase`：`thinking`「思考中」/ `running|stalled`「执行中」/ `failed`「已停住」；成功收口进 `.bot` 后改回「思考」并折叠。`.thinking-body` 是同一条时间线（`white-space: pre-wrap`），不是 JSON、不是工具 `ol`、不是仪表盘：
  - **想** 散文：`--color-muted-foreground` 400
  - **做** `.thinking-tool`：同色系略实，`--creek-700` 500，「调用 …」
  - **进度** `.thinking-progress`：`--creek-700` 400；左侧 4px 圆点 `--creek-500`；数字 `tabular-nums`；同工具心跳就地改写。圆点可极轻 opacity 呼吸（1.8s）；`prefers-reduced-motion` 静帧
  - **还在跑** `.thinking-stall`：`--stone-600` 500；一句提示，整块只一行
  - **停住** `.thinking-fail`：`--pepper-700` 500；前缀「停住：」+ 原因；颜色不是唯一通道
  禁止进度条轨道、禁止第二层玻璃卡、禁止 Cursor 深色主题、禁止牛油果绿。减少透明：等待行实色表面。
- **事实卡：** 线程里允许小块玻璃（控制层的延伸），不是第三套仪表盘。
- **对话框：** 玻璃 sheet + 泡沫遮罩 `color-mix(abyss-950 28%, transparent)`。不是暗色 OLED 模态。
- **小行星卡：** 固定 140×168。已钉住：**右上钉图标**（12–14px，无底色）+ 80px 圆形行星照片 + 一行可滚标题 + 可选状态芯片（资产线标不叠右上）。`mix: true` 时状态芯片旁一枚 11px 「组合」胶囊（`--creek-700` 字 / creek-100 底），同一行，不换行、不挤高。点开变成高亮展开大卡（选中：更透 + inset 虚光 + 发亮发丝 + 外晕 + 轻凸起；**禁粗色实线**），英雄位是同一张照片。
- **策略簇（#sec-strategy）：** 溪水玻璃控制层，不是第二套仪表盘。风格是两键胶囊分段（轨道 inset 高光，选中 700 + 凸面填充，不是滑动拇指）。止损 % / 止盈 % 并排，`--radius-control` 输入、`tabular-nums`、命中 44px。同资产线目录因子是 `.leg-chip` 胶囊多选：勾选 = 字重 700 + 内高光，不只靠颜色；种子本因子禁用。组成新行星 / 保存是 ghost 胶囊。标签 `--creek-700` 13px，正文 abyss。减少透明：轨道与芯片实色 `--color-surface`。减少动态：无额外运动。禁止 OLED 模态、Inter、牛油果绿。
- **回测与专业 K 线复盘（`#sec-backtest` + `.dust-backtest` 共用唯一 `paintBacktest`）：** 审视层与尘埃云展开层同一套连续溪水纸面，不是 Bloomberg、不加玻璃卡、不把月格做成终端日历。本地静态引入 `/vendor/lightweight-charts.standalone.production.js`（零外链 CDN）：
  - **顶部图表控件条（`.backtest-chart-toolbar`）：** 左侧 `.backtest-symbol-pills`（多标的轮算时胶囊切换 `SPY` / `AAPL` / `NVDA` 等，选中 `aria-pressed="true"` 溪水凹面，≥44px）+ 右侧 `.backtest-view-switch` 分段胶囊（「**全窗口**」/「**时段留出（后 1/5）**」/「**冻住后实测**」，仅已冻住小行星启用，未冻住/尘埃云 `disabled`）。`.backtest-kicker-end` 仍保留盘源徽章 `#backtest-tape-badge`（「合成」）与 `#backtest-packet`（「下载走步包」，`--hit` 44px）。
  - **K 线主图（`.backtest-kline-main`，`--kline-height-main` 320px，≤900px 264px）：** `background: transparent` 透出溪水纸面，浅淡网格线 `--kline-grid`，十字准星 `--kline-crosshair`，文字 `--kline-axis-text` `tabular-nums`。真实 OHLCV 蜡烛（**不做 96 点降采样**）：阳线填充 `--kline-up` `#2BB8C4` / 边框影线 `--kline-up-wick` `#0E7490`；阴线填充与边框影线 `--kline-down` `#E23D28`。买卖点使用 Lightweight Charts `setMarkers()` 图形+文字双写：买多向上箭头 `#0E7490` +「**买**」；平仓/止损止盈向下箭头 `#E23D28` +「**平**」/「**止**」。叠加策略均线/通道线（若适用）及末尾 1/5「时段留出」竖直分界线 `--kline-holdout-line`。浮动/角标工具提示 `.backtest-kline-tooltip` 诚实标明当前视角成交钟（「回测成交：信号后下一根收盘」或「第二沙箱：信号后下一根开盘，含滑点与佣金」，绝不混画），悬停同步显示 OHLCV、指标读数与对应成交详情。无真 K 线时显示 `.backtest-kline-empty` 诚实缺口句，绝不画假蜡烛。
  - **联动副图：** 下方先放策略指标副图 `.backtest-sub-indicator`（`--kline-height-indicator` 120px，与主图时间轴双向同步缩放平移；无副图指标隐藏），再放四条净值对照曲线 `.backtest-sub-equity` / `[data-chart]`（`--kline-height-equity` 168–200px，图例四项：`.is-self` 实线 `--creek-700` 2.5px；`.is-base` 虚线 `--stone-600`；`.is-hold` 细线 `color-mix(creek-700 48%, stone-600)` 1.15px；`.is-cash` 发丝 `--creek-800` 0.7px / 42% 透明）。禁止第五条毛收益曲线。`.backtest-axis` 12px muted，左起右止。
  - **元信息、统计、按月、切片、同列、可点击成交表：** `#backtest-meta` 是可折 dl（11px 标签 muted / 13px 600 abyss tabular），含「回测成交」「纸面成交」两行时钟。`#backtest-stats` 四列定义格（毛收益 / 净收益 / 费用拖累打头，`.pnl-up` / `.pnl-down`，不只靠颜色）。`#backtest-folds`「全样本切片诊断」（半径 12px 折片或紧凑表）。`#backtest-months`「净收益·按月」（`.backtest-month-grid` + `.backtest-month` 两档洗色）。`#backtest-universe`「同资产线独立走步，不是组合盈亏。」`#backtest-trades` 行可点击（光标 pointer、min-height 44px、选中行 `.is-selected` 底 `--kline-trade-active-bg` + 2px 左溪水边），点击自动平移居中 K 线图并高亮开/平区间；空「这段没有成交。」禁止 OLED、暗黑终端、Inter、牛油果、终端格网、毛曲线、外链 CDN。
- **脉冲会话（#pulse-sessions）：** 覆盖层，不是侧栏仪表盘。空脉冲只有 44px「新对话」玻璃圆。历史展开才变成 260px 玻璃片，并出现 `#pulse-session-search` 同族胶囊（搜标题 / 摘要）。不把 composer 挤离视口中心。
- **脉冲 composer 极简收口（2026-12-18 第一轮改造）：**
  - **顶排 `.composer-chrome`：** 只保留极简的 `#pulse-model` 模型选择胶囊（muted select，L2/L3 轻玻璃 inset 高光，命中 ≥44px，悬停/title 收进背景上下文容量详情）。**彻底移除**常驻 `#pulse-context` 容量圆环、`#pulse-self-improve`、`#pulse-quote-stream` 与 `#pulse-membership`。
  - **下排输入区：** 干净输入框 + 发送/中止按钮（以及条件出现的 `#pulse-goal` / 对准标记）。换模型不会打开主网。调教从对话正向经验和调试过程摘取，自动进系统提示；composer 不画管理面。`#pulse-session-search` 只在 `#pulse-sessions` 展开时出现。
  - **极简建议芯片区 `.pulse-suggestions`：** 空态（或安静建议行）最多放 3–4 枚轻玻璃发丝胶囊 `.pulse-suggest-chip`（高 36–40px 视觉、热区 ≥44px，字 13px `--ink-2`，悬浮提亮发丝，按压微缩 `--ease-spring`），包含自然语句「跑一轮递归自我改进」等；不是第二工具栏、不是卡片墙。
  - 减少透明：`#pulse-model` / `.pulse-suggest-chip` / `#pulse-session-search` 变实色 `--color-surface`；`#pulse-model` 只改 `background-color`，保留 chevron。禁止 `#pulse-memory` / `.memory-item` 死 CSS。
- **目标常驻（`#pulse-goal`）：** 坐在 composer 玻璃内、chrome 与对准标记之间，是控制层延伸，不是第二张卡、不是仪表盘进度条。无目标 / `done` / `cleared` → `hidden`。有目标：发丝顶边、内边距 10px 12px、同心半径 `--radius-control`。左栏：12px kicker「目标」muted + 14px 600 标题（abyss，最多两行）+ 13px 一行摘要（`--creek-700`，`tabular-nums` 若有数字）。右栏动作胶囊横排、gap 8px、命中 ≥44px：
  - **准许**（`proposed` / `start_ready`；蒙眼重放须已选起点）：溪水 700 填充 + 焦散字，与「准许开工」同族；文案固定「准许」，禁止 Allow
  - **继续**（仅 `paused`）：同准许填充族，或略淡的溪水 ghost-fill；不要胡椒
  - **暂停**（仅 `running`）：溪水 ghost 描边
  - **清除**（`need_start`/`start_ready`/`proposed`/`running`/`paused`）：更安静的 ghost，字 muted
  状态显隐用 `#pulse-goal[data-state="…"]` + 按钮 `hidden`，不要靠颜色 alone。进度细部仍在 `.thinking-progress` / stall / fail，条上只留一行摘要。自转 `display: none`。减少透明：条变实色 `--color-surface`。减少动态：出现/收起瞬时，无高度 stagger。禁止进度轨道、OLED、Inter、牛油果、把准许画成开主网。
- **重放起点（`#pulse-goal-replay`）：** 嵌在目标条主栏下方，同一控制层，不是另开玻璃卡。仅 `kind=blind_replay`（或带 replay 字段）揭开。12px kicker「重放起点」muted + 一排 `.pulse-replay-chip` 胶囊（与目标钮同族：发丝边、inset 高光、`--hit` 44px、13–14px 600）：
  - **冻结点** `#pulse-replay-freeze`：默认候选；选中 `aria-pressed=true` → 字重 700 + 溪水凹面（同实时行情按下），旁标 `· MM-DD`（`#pulse-replay-freeze-label`，`tabular-nums`）
  - **自选日起** `#pulse-replay-custom`：按下后揭开 `#pulse-replay-days`（flex-wrap，gap 6px）；日芯片 `.pulse-replay-day` 同语法，标签 nowrap（`MM-DD`），禁止单行 overflow:hidden 裁日；可选 `#pulse-replay-date` 原生 date（溪水描边、半径 `--radius-control`，min/max 由冻结次日…今天）
  - 脚注 `#pulse-replay-hint`：13px muted「蒙眼重放到现在」，不是进度条
  - `running`/`paused`：芯片与日排 `hidden`，只留一行只读摘要（写在 `#pulse-goal-summary` 或 hint）
  禁止月历大面板、第二仪表盘、灯笼椒选中、Allow、把日期做成 Bloomberg 格。减少透明：芯片实色 `--color-surface`。减少动态：揭开瞬时。
- **上下文整理轻提示（`.pulse-context-notice` · 取代常驻 `#pulse-context` 圆环）：** 常驻圆环已从脉冲输入栏和自转小 Pulse 窗彻底撤除；上下文状态静默在后台运行，详情收进 `#pulse-model` 的悬停/提示。**只有真正发生工具输出裁剪、记忆蒸馏或早期对话折叠时**，才在对话线程内渲染一条居中或左对齐的轻量胶囊 `.pulse-context-notice`（`role="status"`、`aria-live="polite"`）：背景 `--context-notice-bg`、0.5px 边框 `--context-notice-border`、圆角 `999px`、内边距 `6px 14px`、字 `12px / 500` `--context-notice-ink`，左侧可配极淡 6px 溪水圆点。绝不使用灯笼椒告警底、绝不弹模态、绝不常驻输入栏。减少透明回退 `--color-surface`。
- **递归自我改进 · 对话内置 L3 轻玻璃审批卡（`.self-improve-card`）与自转头部状态胶囊（`#self-improve-status`）：**
  - **线程内审批卡 `.self-improve-card`（脉冲主路径）：** 脉冲调用 `propose_self_improve` 后，直接在对话线程内渲染 **L3 轻玻璃卡片**（与 `.chrome-bar` / `#composer` 同源高折射无色白透渐变 `var(--glass-l3-bg)` + `blur(var(--glass-l3-blur))` + `1px solid var(--glass-l3-border)` + 顶部 1.5px 亮白镜面高光；圆角 `--si-card-radius` `22px`；内边距 `--si-card-pad` `18px`；宽 `min(100%, 560px)`）。结构由上至下：
    1) **卡头 `.self-improve-card-head`：** 眉题「递归自我改进 · 报备审批」（12px/600 `--creek-700`）+ 右侧状态胶囊 `.self-improve-state-pill`（`待准许` / `运行中` / `本轮完成` / `已暂缓` / `已停住`）；
    2) **报备目标 `.self-improve-card-target`：** 写明本次面向整台代理三条资产线或指定资产线（14px/600 `--ink`）；
    3) **资源预估 `.self-improve-card-quote`：** 紧凑 2–3 列定义格（时间 / 轮次 / token / 预估赛马 / 预估回测，13px `tabular-nums`）；
    4) **权限范围清单 `.self-improve-card-scopes`：** 简洁无序列表（13px `--ink-2`）；
    5) **诚实边界声明 `.self-improve-card-gates`：** 浅溪发丝框（底 `--si-card-gate-bg`、边 `0.5px solid var(--si-card-gate-border)`、圆角 `12px`、pad `8px 12px`、字 12px `--creek-800`），静态固定句：「永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。」不用灯笼椒底；
    6) **底部操作行 `.self-improve-card-actions`：** 靠右横排（gap 8px，上发丝分隔），主钮 `.self-improve-card-grant`「**准许这一轮**」（`--creek-700` 填充 + `--caustic` 字，胶囊，≥44px，非灯笼椒）+ 幽灵钮 `.self-improve-card-dismiss`「**暂不执行**」（发丝 ghost，≥44px）。无需跳出大模态弹窗。
    7) **运行与阶段简报演进：** 准许后 `data-state="running"` 隐藏审批双钮，原位展示运行进度摘要 `.self-improve-card-progress` 与可选 ghost「停这一轮」`.self-improve-card-stop`；跑完后在卡内或紧随渲染可展开 `<details>` 阶段简报卡 `.self-improve-briefing-card`（展开看胜出 / 退回 / 缺口明细，禁止缩写成 RSI）。
  - **自转尘埃云头部 `#self-improve-status` 与审计/定时抽屉 `#self-improve-dialog`：** `#self-improve-status` 保留在尘埃云模块头右侧（轻玻璃发丝胶囊，12.5–13px muted，命中 ≥44px；`running` / `unread` 提亮 600 + `--creek-700`，摘要展示当前状态与最近简报一句）。点开打开 `#self-improve-dialog`（L3 玻璃 sheet + 泡沫遮罩），专门用于**审计历史简报与开关定时**（`.self-improve-cadence` 开关 `#self-improve-schedule`「按间隔报备」+ `#self-improve-interval` + `#self-improve-standing`「已授权范围内定时开工」+ `#self-improve-pause` / `#self-improve-stop` + `#self-improve-horses` 待准许新马 + `#self-improve-briefing` 历史简报）。`#self-improve-live` 保持未勾选、disabled、opacity 0.5，绝不自动打开主网。禁止把外环画成 RSI 轨道、禁止画成一颗小行星。
- **斯普特尼克实时行情开关与三态诚实展示（`#sputnik-quote-stream` + `#sputnik-quote-detail` · 2026-12-18 迁入）：**
  - 原脉冲 `#pulse-quote-stream` 已彻底撤除，迁入斯普特尼克模块一 `#sputnik-market-watch` 的 `.sputnik-watch-head` 右侧操作组 `.sputnik-watch-actions`（与 `#watchlist-edit-toggle`「编辑」并排，gap `8px`，均 ≥44px 热区）。
  - **按钮三态视觉（依据 `data-stream-state="stopped" | "all" | "partial"`）：**
    - `stopped`：安静轻玻璃发丝胶囊（与「编辑」同族），`aria-pressed="false"`，文案「**实时行情**」，无活跃指示点（或极淡 `--quote-dot-stopped`）；
    - `all`：溪水青按下态，底 `--quote-all-bg`、边 `1px solid var(--quote-all-border)`、字 `--quote-all-ink` 600，前置 **6px 溪水青圆点** `.quote-state-dot`（`--quote-dot-all` `#2BB8C4`，外圈极淡光晕），文案「**关注行情 · 已订阅**」；
    - `partial`：暖琥珀诚实提示态（**严禁笼统显示「已订阅」**），底 `--quote-partial-bg`、边 `1px solid var(--quote-partial-border)`、字 `--quote-partial-ink`（`#92400E`，保证 ≥4.5:1 对比）600，前置 **6px 暖琥珀圆点** `.quote-state-dot`（`--quote-dot-partial` `#D97706`），文案「**部分订阅**」；
    - 忙碌态（`data-busy="true"`）：文案「订阅中…」/「断开中…」，保留当前胶囊尺寸不跳动。
  - **部分订阅明细行 `#sputnik-quote-detail`：** 仅 `state === "partial"` 时在 `.sputnik-watch-head` 下方（或同行换行）安静浮出一条暖琥珀发丝胶囊/摘要行（字 12px `--quote-partial-ink`，底 `--quote-partial-bg`，圆角 `12px`，pad `6px 12px`），如实写出「**仅币安已连 · 盈透 TWS 未通**」（按实际通道状态动态生成），支持点击展开 `<details>`（或悬停浮层）`#sputnik-quote-missing` 查看未订上的美股/期货标的代码与原因（`not_subscribed[]`）。
  - **顶栏行情微点同步：** 顶栏 `#pill-tape` 微点颜色与 `#sputnik-quote-stream` 同源（`stopped` 静点 / `all` `--quote-dot-all` / `partial` `--quote-dot-partial`），半高浮层 `#pop-tape` 分两行如实展示「币安公开流」与「盈透 TWS」各自状态，不混为一谈。减少透明：`#sputnik-quote-stream` 与 `#sputnik-quote-detail` 回退实色表面 + 明确描边。
- **自转棋盘收口（§16 + 2026-12-15）：** 自转 `.board` 彻底撤掉 `#mod-tape`（不再保留 `"tape pulse"` 槽位），宽屏与窄屏统一纯通栏三行：小行星（三线板块）→ 尘埃云（目录因子）→ 小 Pulse 窗（紧凑通栏）。已退出 `.board`：个人资产纵览、`#mod-paper`、`#mod-tape`。
- **斯普特尼克 Sputnik 整页（`#page-datawarehouse[data-surface="sputnik"]` · 后端路由仍 `/v1/datawarehouse`）：** 顶栏入口 `#chrome-datawarehouse[data-surface="sputnik"]` 在**脉冲和自转两种模式下均默认收起为 `S1` 卫星图标胶囊**（`aria-label="斯普特尼克"`），**仅在激活斯普特尼克页（`html[data-view="datawarehouse"]` / `aria-pressed="true"`）时**高亮并平滑展开「**斯普特尼克**」文字（≤900px 窄屏仍收成图标）。整页从右侧滑入（`translateX(28px)` → `none`），在顶栏下滚动，**不画页内右上角 `#datawarehouse-close` 返回按钮**（退出走顶栏「脉冲 Pulse」/「自转 Spinning」胶囊或 `Escape` 键）。内部五个模块均用 **L1 内容玻璃**（`0.42 → 0.20 → 0.30` · `blur(32px) saturate(2.05) brightness(1.03)` · 顶部 1.5px 亮白发丝 · 圆角 28px · pad 20–22px · **禁叠淡蓝渐变遮罩**），标题 17–19/700，`.dw-lede` 精简为「**市场环境、关注名单、档案覆盖与投研留痕（只读）**」，旁路说明精简为「**旁路归档与研究主档隔离存放**」，**删除**多余 `.dw-note`（「这是关注名单…」）；减少透明变实色 `--color-surface`。
  1. **模块一 `#sputnik-market-watch`「市场环境与关注名单」（原 `#mod-tape` 迁入）：**
     - **三线市场环境读数（`#sputnik-regime`）：** 三列（窄屏单列）轻量纸面子卡 `#sputnik-regime-{sleeve}`（底 `--sputnik-regime-bg`、0.5px `--sputnik-regime-border`、圆角 16px、pad 12–14px，不再套厚玻璃砖）。每卡含资产线内嵌 SVG（16–18px）+ 资产线名 + 趋势状态 + 波动率分位（tabular）+ 市场宽度/样本状态 + 通道来源（`真K线`/`TWS`/`已存真K线`/`无真K线`）与最后一根时间（无真 K 线写 `—`）。
     - **唯一轻玻璃发丝搜索/加入条（`#tape-search-form` + `#tape-suggest`）：** 完全保留单层外轮廓轻玻璃发丝槽规范——圆角胶囊 `min-height: var(--hit)` 44px、`background: var(--tape-search-fill)`（0.20–0.28）、`0 0 0 0.5px var(--tape-search-hairline)` + 极淡内凹槽影；`:focus-within` 只提亮外槽发丝至 `--tape-search-hairline-focus`（严禁叠 `--focus-ring` 双框）；`#tape-search-input` `appearance: none` 无原生搜索框；`#tape-search-submit`「加入」融进槽内无描边；`#tape-suggest` 控制层轻玻璃，来源芯片「已关注/本机/联网」，禁联想编价；`#tape-search-hint` 安静提示，禁原生 `alert()`。
     - **三线关注名单（`#tape-watchlist`）与受控编辑态 + 三态实时行情开关：** 头部 `.sputnik-watch-head` 左侧放眉题「关注名单」，右侧操作组 `.sputnik-watch-actions` 并排放置三态诚实实时行情开关 `#sputnik-quote-stream`（`stopped`「实时行情」/ `all`「关注行情 · 已订阅」溪水青点 / `partial`「部分订阅」暖琥珀点，热区 ≥44px）与 `#watchlist-edit-toggle` ghost 按钮「编辑」（≥44px）；当 `state === "partial"` 时，头部下方紧邻显示暖琥珀安静明细行 `#sputnik-quote-detail`（「仅币安已连 · 盈透 TWS 未通」，可展开/悬停 `#sputnik-quote-missing` 查看未订上的标的与原因）。**平时只读态（`data-editing="false"`）：不画移除叉号 `.tape-remove`、不画拖动把手 `.tape-drag-handle`。** 点「编辑」进入编辑态（`data-editing="true"`）：行首露出 `.tape-drag-handle`（⋮⋮ 静音握把，热区 ≥44，仅限同资产线内拖动排序；拖放中项底 `--sputnik-drag-active-bg`）+ 可选键盘上/下移钮，**自定义与种子标的**行尾均露出轻量 `.tape-remove`（`✕`，热区 ≥44），顶部操作条出现「保存」`#watchlist-edit-save`（creek-700 胶囊）与「取消」`#watchlist-edit-cancel`（ghost）。行情行三档诚实度不变：实时真K线 / 已存真K线（`.tape-stale-tag` + 时间）/ 无真K线（`.is-unavailable` + `.tape-unavailable-tag`、`—`、`—`、极淡水平虚线或空位，绝不编假折线）。删除 `#tape-markets` / `#tape-movers` / `.tape-add`。
  2. **模块二 `#sputnik-archive`「历史成员与档案覆盖」：** 收整保留 `#dw-membership`、`#dw-coverage`、`#dw-side`，使用溪水纸面定义格，不套厚玻璃砖。
  3. **模块三 `#dw-gaps`「缺口与运维尾巴」：** 保留三线尾巴列表与 `.dw-overlay-state`（缺口 / 放弃 / 不可用），禁全员大表、禁一键拉九千只/回补主按钮。
  4. **模块四 `#sputnik-intel`「投研情报档案」：** 收编 `#tape-sentiment` 并升格为研报/论文摘要、分析预测快照、市场舆情笔记档案。顶部过滤条 `.intel-filters`（资产线 / 标的 / 类型胶囊或 select，命中 ≥44px）。每条 `.intel-item` 溪水纸面卡片左上/顶部必带醒目胶囊 `.intel-disclaimer`「**仅作研究笔记 · 不作晋升依据**」（底 `--sputnik-intel-badge-bg`、边 `--sputnik-intel-badge-border`、字 `--creek-800` 11px/600）。右上「+ 记录笔记」`#intel-add-toggle` 展开轻玻璃内嵌表单 `#intel-add-form`（只读留痕，不进晋升）。
  5. **模块五 `#sputnik-fundamentals`「基本面快照」：** 预留区。在带真实公告时点的历史基本面源未接通前，展示溪水纸面诚实声明卡 `.fundamentals-honest-notice`（底 `--sputnik-pit-notice-bg`、0.5px 边、圆角 16px、pad 14px）：「**尚未接入带公告时点的历史基本面源；只可查看当前概况，禁用于历史回测。**」
- **历史成员表（脉冲只读问答，非棋盘模块）：** 人直接在脉冲对话提问（`#pulse-membership` 已从 composer 撤除）；线程 `#fact-membership` 与其它事实卡同语法。禁止卡内成员大网格、筛选条、回补钮、trial_run 字样。
- **审视层动作：** `#asteroid-actions` 是卡片底栏，不是盖在仓上的 sticky 条。只留两颗 ghost 胶囊：**钉住**（`#asteroid-pin`）/ 保存。动作文案「钉住」「取消钉住」；卡面已钉住 = **右上 12–14px 钉字形、无底色** + 读屏「已钉住」，禁「已 pin」。同一套尺寸：`--hit` 44px 高、`--sheet-action-pad-x` 12px 横内边、`--sheet-action-gap` 8px、1px 边框。底栏右对齐、发丝顶边、透明底；距右/底 **≥12–16px**，按钮完整可见。不要一条不透明宽工具条，不要 sticky 盖仓。不画「针对挖掘」、不改成「重新对照」、不画 Grok Bot、不画第二档「关注」。减少透明时玻璃变实色。
- **草案角标：** 12px 胶囊，muted，不抢主标题。
- **尘埃云模块（`#mod-dust-cloud` / `.mod-factors`）：** **已准许。** 主标题「尘埃云」17–19/700；副标题合并为「**目录因子筛选与回测；去脉冲发动赛季**」（13px `--ink-2`）。模块头右侧保留外环轻量状态胶囊 `#self-improve-status`（12.5–13px muted，命中 ≥44px，展示当前阶段与最近简报一句；点开进入审计历史简报与定时设置抽屉，不抢主标题）。页头 `#dust-cloud-header` 是溪水纸面摘要（非第二仪表盘）：三条 `#incumbent-*` 分行，名 14/600 + 资产线 12 muted + 一句成绩 13。对照旁 `.vs-incumbent` 同字重家族，文案「对照：{名}」。人手主钮 `#dust-import` 溪水 ghost ≥44px。「去脉冲一句话生成 / 贴链接 / 开赛」更安静一档 ghost。`#dust-season-brief` 是 13px muted 一行，不是按钮，不是第二张卡。行内「升为小行星」ghost 胶囊，待确认用字重/凹面表达，不只靠颜色。禁止在本模块挂一句话生成条、链接取摘要台、开赛主钮。
- **因子行（默认折叠）：** 名称 + 资产线 + 一枚状态芯片（草稿 / 已报备待准许 / 摘要失败须补齐 / 已在目录 / 引擎不会算 / 已回测 / 赛季结论已写明 / 升为小行星待确认 / 已升为小行星 / 拒绝）。不用「候选」占坑。展开后才见公式，以及 `.dust-backtest`。回测块与审视层 `#sec-backtest` 同一套溪水纸面（元信息、四条净曲线、统计、按月、切片），**不加玻璃卡、不另做图**。结论行 `.dust-backtest-verdict` 13px，带 +/− 和「对照：{名}」，颜色不是唯一通道。行高 ≥ 44px。
- **小行星空棋盘 / 三线板块（§16 · 已准许 · 2026-12-13）：** 一句空态，不摆三颗未回测草案行星。已升上棋盘的卡仍是 140×168 轻玻璃；按三线板块 + 已收起；审视层回测是卷宗，材料与尘埃云展开层相同；模拟实测挂复盘，不复活 `#mod-paper`。
- **市场卡（行情内）：** 身份 + 相对强弱 RSI(14) 读数可在行情/审视出现。旧「市场卡折叠展开模拟成交」并进小行星板块头与审视层。
- **冻住账本（`.book-stack` / `.book-table`）：** 小行星复盘（及原沙箱冻住小面板迁入处）共用。页头 `.book-brief` 是一块字，不加玻璃、不另做卡；大数字与对照净数只展示 **冻住截止之后** 口径，不要「含冻住前」整段数。复盘里几张仓表包在一个 `.book-stack` 里，列模板 `--book-cols` 六列：买卖 28px / 标的 / 股数 `--book-qty` 4em / 成本 / 现价 / 盈亏（成交表后三列换成成交价 / 佣金 / 时间）。表题 `.book-caption-title` 旁是 12px `.book-aside`。盈亏格 `.pnl-cell`：主数字这一手浮盈，第二行 12px `.pnl-prior` 只在现在持仓出现。能 subgrid 就共用轨道，禁止各表 `max-content` 把列撑歪。每行只留 `.side-mark`：原来的圆点里买写 B（溪水）、卖写 S（灯笼椒），读屏仍是「买」「卖」，不再用上下箭头。仓表不要再贴 `.asteroid-badge`。冻住之后的买卖在同一张表里按标的分组：
  - **组头** `button.book-group-head.book-group-toggle`：左列永远可见的 `.book-group-chevron`（收起 ▸ / 展开 ▾，装饰 `aria-hidden`）+ `.book-group-label` 内 `.sym`（完整标的）+ `.book-group-count`（买 n · 卖 n）+ 右侧 `.book-group-pnl`（该标的冻住后总盈亏，`tabular-nums`，带 `+`/`−`，`.pnl-up`=`--color-pnl-up` / `.pnl-down`=`--color-pnl-down`；缺写「—」）。盈亏一眼可读，不要缩成 11px 灰字。**不要**把成交价加总画成盈利。
  - **首次进入默认收起**：刚打开审视层 / 沙箱冻住小面板时 `aria-expanded="false"`，流水在 `.book-group-body` 且 `hidden`。**只靠点击**切换；展开后鼠标移开仍保持展开。**禁止** hover / mouseenter 展开、mouseleave 收起；hover 只许 cursor / 极淡底色。复盘与自转沙箱同一套。
  - **会话内记住展开：** 同一审视层 / 同一沙箱面板会话内，点开过的标的组（键建议 `freeze_id|symbol`）在总览轮询重绘后仍保持展开，直到人再点收起，或关掉面板 / 换行星 / 整页刷新。重绘不得把已展开的组抹成收起。视觉上仍是可见 chevron + 点击切换，不新做卡、不加玻璃层。
  - 展开/收起只动流水。组内与组间都是近的在前。时间格写到秒（`2026-11-25 00:00:00`）。够宽一行；窄了日期与钟点分成两行，不缩成 `11-25`。买的圆点用 `--creek-100`，字仍是 `--creek-800`。标的 `.sym` 完整可见（SPY、GOOGL），禁止 ellipsis。股数 `.qty` 表格数字；美股整数「n 股」。碎股「少于 1 股」在格内折行（`.is-crumb`），`min-width: 0`，不撑列。行高 `--hit` 44px；组头命中同 44px。溪水泡沫底，不是 Bloomberg 黑底。窄面板横向滚，不裁代码。色板不动。

---

## 运动

| 事件 | 规格 |
| --- | --- |
| 统一弹簧曲线 | `--ease-spring: cubic-bezier(0.24, 1.44, 0.44, 1)` · `--ease-liquid: cubic-bezier(0.26, 1.34, 0.42, 1)` |
| 脉冲 ↔ 自转 | 交叉淡入缩放（460ms `--ease-liquid` / View Transition `agent-surface`） |
| 主 tab 液态水滴透镜 `.mode-thumb` | 按压 `.is-pressing` 微胀放大 `scale(1.06, 1.08)` + 滑动瞬间横向弹性拉伸 `scaleX(1.10) scaleY(0.94)` + 弹簧回弹 `380ms --ease-spring`；减少动态则瞬时到位 |
| 斯普特尼克整页 | `#page-datawarehouse[data-surface="sputnik"]` 从右侧滑入（`translateX(28px)` → `none`，`460ms --ease-liquid`）；原棋盘淡出左移 `translateX(-24px)` |
| 审视层居中浮起 | `.sheet-dialog` 从下方居中缩放浮起（`translate(-50%, 24px) scale(.97)` → `translate(-50%, 0) scale(1)`，`460ms --ease-liquid`） |
| 按钮 / 胶囊 / 小行星卡触感 | 按压 `:active` 快速微缩（`85–90ms`，`scale(0.93)`–`scale(0.955)`），松手弹簧回弹（`280–340ms --ease-spring`）；小行星卡悬浮轻抬 **3–4px**（`translateY(-3.5px) scale(1.015)`） |
| 指针随动高光 | L3 控制玻璃与 L2 卡面支持 `--gx` / `--gy` 指针随动高光（节流/轻量 CSS 变量更新） |
| 空脉冲 → 首条消息 | composer 从居中停靠到底部，同一元素 |
| 光斑 / 底板光晕 | 光斑 4.8s 呼吸；四层底板光晕 24s 极缓漂动；减少动态则静止 |
| 发送等待 | 小脉冲星（18px）在「思考」旁；球心静止，灯塔束 1.8s `--ease-liquid` 旋转；减少动态则静帧。禁止只留一颗星、没有「思考」 |
| 行展开 | 高度/透明度 180ms；减少动态则瞬时 |
| 冻住买卖按标的组 | 只靠点击切换；chevron 180ms 旋转（减少动态则瞬时）。会话内记住展开（总览重绘不抹掉）。**禁止** hover 展开 / mouseleave 收起 |
| 思考折叠 | summary chevron 180ms ▾→▴；减少动态则瞬时。默认折叠，等待中与回复后都可点开 |
| 进度心跳点 | `.thinking-progress::before` opacity 1.8s 轻呼吸；减少动态则静帧，点仍在 |
| 目标条出现/收起 | 瞬时；减少动态同样瞬时，无高度 stagger |
| 重放日排揭开 | 瞬时；减少动态同样瞬时；芯片 pressed 180ms fill |
| 线程审批卡 / 上下文提示 | `.self-improve-card` 与 `.pulse-context-notice` 轻淡入上浮（`220ms --ease-out`，`translateY(6px)` → `0`）；减少动态则瞬时 |
| 禁止 | 板块长时间 stagger、假 iOS 锁屏视差、CSS 圈/三点当思考态、恢复常驻 `#pulse-context` 圆环 |

`prefers-reduced-motion: reduce` 关闭过渡与 VT。
