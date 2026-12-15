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
| 1 | 模块轻玻璃透底 | fill **0.34–0.46** + blur **16–22**；底板溪色必须透过模块可见；**玻璃/边缘可再透一档**；fill 用**同族溪色渐变**（见「层间色阶」），禁止实心死白 |
| 2 | 策略卡轻玻璃透底 | fill **0.38–0.50** + blur **14–20**；禁止实心白砖；卡后须有可透的色/晕；边缘同可再透；与模块/卡带 **alpha 阶梯衔接**，禁止死白/死蓝硬切 |
| 3 | 浅溪渐变底板 + 光晕 + 日光 + 克制水波 | 以渐变玻璃球缘.jpg 为满强度活力基准；**水晕已加回但仍淡于满强度**（约 −20–28%）；再叠 **左上极淡日光黄/暖白晕**；再加 **可见但仍克制的水波/焦散**（比「滑条状态日光」略强一档，仍低于写实大波；不脏、不绿叶、不橙、不紫）；禁止平庸实底、禁止删光、禁止回满强度抢戏 |
| 4 | 球缘无有色描边 | 仅贴边软影（blur ≤2px）+ 极淡 inset 高光 + 接触影；禁止色圈 / 色线 / 离球有缝 |
| 5 | 主 tab = 凹槽滑动 | inset 凹槽轨道 + 单颗滑动拇指（~250ms）；不是两颗跳变 pill |
| 6 | 扁顶栏 + **全部状态收束成点** | 方案甲扁胶囊顶栏；右侧 **一律 6px 微点**（停机 / 暂停 / 行情 / 币种 / 钥匙等），间距 4px；**禁止**顶栏内常驻 `$ / ¥` 滑块或与点混排的异形控件；不是第二厚玻璃岛。靠近/点击出轻玻璃浮层（见 #10） |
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

### 透视度（控制层 · 模块 · 策略卡 · 三档轻玻璃）

| 层 | 角色 | 填充透明度 | blur / saturate | 外影上限 |
| --- | --- | --- | --- | --- |
| 控制层玻璃 | 顶栏、分段、composer、对话框 | fill **0.20–0.30**（`--glass-clear`…`--glass-tint`） | blur **≤28px**（默认 24）· saturate **≤1.45**（默认 1.35） | `0 1px 2px` / abyss **≤4%**；可去掉 |
| 模块轻玻璃 | 自转大模块（如「小行星」） | fill **0.34–0.46**（`--module-fill`） | blur **16–22px**（默认 18）· saturate **≤1.35** | 近零；靠底板渐变透出 |
| 策略卡轻玻璃 | 小行星等大卡 | fill **0.38–0.50**（`--card-fill`） | blur **14–20px**（默认 16）· saturate **≤1.30** | 近零；禁止厚砖 |

**已否决厚重浓玻璃：** 禁止 blur 48、fill ≥0.7、2–3px 白描边、大块 drop shadow。**纠正：** 玻璃不只给 chrome——每个大模块与策略卡也要轻量透亮玻璃，仍克制可读。`prefers-reduced-transparency` → 三档均回退实色 `--color-surface`，关 blur。

### 顶栏 / 主 tab（凹槽滑动切换）

| 项 | 规格 |
| --- | --- |
| 形态 | 扁胶囊一条；词标左 · **凹槽轨道 + 滑动拇指**居中 · 右侧微状态点（方案甲） |
| 高度 | 内容区 **48–52px**；`--chrome-offset` 实测含安全边，spacer + `scroll-padding-top` 让出第一模块 |
| 与模块 gutter | `--chrome-gap` **16px**（顶栏底 → 模块顶） |
| 玻璃 | fill 0.20–0.30 · blur ≤28 · 发丝边 0.5px（白 inset ≈0.34–0.40 · creek 边 ≈8–12%）· 外影 ≤上表 |
| 词标 Pulsar | 17px / 700 / tracking `0.02em` / abyss |
| 主 tab 最小宽 | 每枚命中宽 **≥120px**（含「脉冲 Pulse」「自转 Spinning」双语一次） |
| 命中高 | 轨道 / 拇指命中 **≥44px** |
| 凹槽轨道 | **inset 凹面**：内阴影 + 略深于顶栏的溪水洗（读成凹槽，不是浮起 pill 条）；圆角胶囊；两项标签始终画在槽内 |
| 滑动拇指 | **单颗**白髓拇指（不透明近 1.0）在凹槽内水平滑动到选中位；字 14–15px / 600–700 abyss；拇指水平内边 **≥14px** |
| 未选中 | 字仍在凹槽里、muted creek-800；**无**独立实心底、**不是**两颗按钮跳变 |
| 拇指动效 | **220–280ms**（默认 ~250ms）`--ease-out`；可选极轻回弹 `--ease-liquid`；`prefers-reduced-motion` → **瞬时到位** |
| 右侧状态点 | 直径 **6px** · 间距 **4px** · **全部收束成点**（停机 / 暂停 / 行情 / 币种 / 钥匙 / **资产 `#chrome-assets-dot`**…）；**禁止**顶栏常驻 `$ / ¥` 滑块或异形控件与点混排；靠近/点击出轻玻璃浮层（清单 #6 / #10） |
| 资产状态点（§16 · 已准许 · 2026-12-13） | `#chrome-assets-dot` 同 6px 语法；浮层 `#chrome-assets-pop` 半高只读：三线「真实」与「模拟」分标签摘要；点某线跳小行星对应板块；**不能开主网、不能下单** |

### 模块容器（自转大模块，如「小行星」）

| 项 | 规格 |
| --- | --- |
| 外宽 | 跟棋盘列走满；左右与棋盘边对齐 |
| 圆角 | **28px**（`--radius-sheet`）或列内嵌套时用 **24px**（`--radius-card`） |
| 内边距 | **20px**（窄屏 ≥16px） |
| 底色 / 玻璃 | `--module-fill` **0.34–0.46** · `backdrop-filter: blur(16–22px) saturate(≤1.35)` · 透过底板渐变 |
| 边 | 发丝 0.5–1px · `color-mix(creek-700 8–14%, transparent)` · 白 inset 高光 ≈0.34–0.40 |
| 阴影 | ≤ `0 1px 2px` / abyss 4%；优先让渐变透出，勿重外影 |
| 标题 | 「小行星」等 · **17px / 700** · abyss · 行高 1.2 |
| 草案芯片 | 标题同行右侧 · **12px** 字 · 胶囊 · muted 底 · 不抢标题 |
| 正文说明 | **13px / 400** · 行高 **1.4** · `--color-muted-foreground` · 标题下 8px |

### 小行星资产线板块头（§16 · 已准许 · 2026-12-13）

三线板块嵌在 `#mod-asteroids` 内，不是三个独立大模块玻璃砖。板块之间 gutter 透出底板溪色。

| 项 | 规格 |
| --- | --- |
| 板块容器 | `#asteroid-sleeve-{sleeve}`；内边距上下 **12–16**；与邻板块间距 **16–20** |
| 板块头 | `#asteroid-sleeve-head-{sleeve}`：一行标题（**商标形 SVG 16–18px** + 资产线中文）**15px / 700** + 本线通道状态 **12px muted** + 本线模拟账摘要 **13px / 600 tabular**。标题旁 SVG 是资产线标**主挂载**（已钉住时卡面右上让给钉） |
| 模拟摘要 | 有冻住才写净盈亏等；无则「尚未冻住买卖」；**不假装有仓** |
| 第一沙箱脚注 | **11–12px muted**，一行内；不占半屏 |
| 星带 | `#asteroid-belt-{sleeve}`：仍 `140×168` 等大卡；钉住优先 |
| 已收起 | `#asteroid-collapsed-{sleeve}` `<details>`；summary「已收起（n）」12–13 muted；展开后同卡语法 |
| 诚实状态 | 「已钉住（右上钉图标）」「没赢过」「模拟实测中」「已收起」「尚未冻住买卖」——可读线索必有，颜色不是唯一通道。**已钉住禁「已 pin」文字芯片** |
| 禁止 | 三线合成总收益交易数字；板块头开主网/下单；未升格草稿因钉住出现；角标外链/CDN/emoji |

### 策略卡（小行星卡）

| 项 | 规格 |
| --- | --- |
| 固定外尺寸 | **140×168**（`--asteroid-card-w/h`）；网格定高定宽，不随名收缩 |
| 圆角 | **20px**（卡面；嵌在 24/28 模块内） |
| 底色 / 玻璃 | `--card-fill` **0.38–0.50** · blur **14–20px** · 发丝边；比 chrome 略实、仍透亮 |
| 边 / 影 | 发丝边（creek ≈8–12% · 白 inset ≈0.34）；外影近零 |
| **选中 `is-open` / 审视展开** | **禁粗色实线**；选中 = **透 + 虚光 + 发亮发丝 + 轻凸起**。fill 再透一档（约 **0.28–0.36**）+ inset 虚光 + 发亮近白发丝 + 外晕 + `translateY(-1px)` + 短外影。**锁定数字见下「选中态」表**。禁止 `border: 2px solid`、禁止 `box-shadow: 0 0 0 2px` 色环、禁止审视层另画一套粗蓝框。键盘焦点仍可用 `--focus-ring`，与选中态分层 |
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
| 只读态 | 主网 / 停机 / 行情等：浮层写说明 + 当前态；**仍不可点开主网**；只读浮层同样半高字号；**统一高度**（固定 min-height 或等分），禁止文案长短错位 |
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

### 层间色阶（模块 ↔ 卡 ↔ 缝隙 · 禁硬切）

**硬规则三句：** ① 模块 / 卡带 / 卡 / 审视层 fill 用**同族溪色渐变**或相邻 **alpha 阶梯**（约 0.04–0.08 一档），不要各块死白或死蓝；② 模块与模块、卡与卡之间的 **gutter 透出底板**，读成连续溪色溪流，禁止硬切色带；③ 内嵌卡 / 对照条同样接阶梯，禁止第二套实心白砖。

| 层 | fill 意图 | 典型 |
| --- | --- | --- |
| 底板 | 浅溪 + 日光 + 克制水波 | 见「底板」CSS |
| 模块 | 溪→近白→淡溪 同族斜铺 + `--module-fill` ~0.34 | 透出底板涟漪 |
| 卡带 `.belt` | 径向溪洗 · alpha 介于模块与卡 | 缝 14px 仍见溪色 |
| 策略卡 | 近白→creek-100 轻渐变 + `--card-fill` ~0.38 | 禁止 `#FFF` 实心 |
| 审视 / 内嵌 | 再接一档同族渐变 ~0.28–0.34 | 与模块连续，非另岛死白 |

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

### 底板轻盈渐变（CSS 级 · 日光 + 克制水波）

页面不要单色平铺。`--creek-50` 仍是语义底色 / 回退。**满强度活力基准**是 `方案甲-定稿-渐变玻璃球缘.jpg`；当前主推相对满强度 **淡约 20–28%**，再叠 **左上日光** + **更可见但仍克制的水波/焦散**（比「滑条状态日光」略强一档，仍低于写实大波）。不脏、不绿叶、不橙、不紫。

**Diff（相对滑条状态日光）：** 在日光与主斜铺之间插入 **扁椭圆涟漪径向** + 可选轻量 SVG 焦散贴图（creek/白系）；`prefers-reduced-motion` 关掉极慢漂移。

```css
html, body, .app-shell {
  background-color: var(--creek-50); /* #EEF6FF 回退 */
  background-image:
    /* 左上日光感 · 极淡日光黄 → 暖白；不橙不紫 */
    radial-gradient(ellipse 100% 78% at 4% -6%,
      rgba(255, 253, 246, 0.95) 0%,
      rgba(255, 249, 232, 0.36) 30%,
      transparent 60%),
    radial-gradient(ellipse 120% 88% at 14% 4%,
      rgba(255, 255, 255, 0.90) 0%,
      rgba(255, 250, 242, 0.32) 30%,
      transparent 56%),
    /* ★ 水波/焦散 · 扁椭圆涟漪（略强一档 · 仍克制） */
    radial-gradient(ellipse 42% 18% at 28% 32%,
      rgba(255, 255, 255, 0.55) 0%,
      rgba(242, 249, 255, 0.22) 38%,
      transparent 70%),
    radial-gradient(ellipse 36% 14% at 62% 48%,
      rgba(255, 255, 255, 0.48) 0%,
      color-mix(in srgb, var(--creek-100) 28%, transparent) 42%,
      transparent 72%),
    radial-gradient(ellipse 50% 16% at 78% 68%,
      rgba(255, 255, 255, 0.42) 0%,
      color-mix(in srgb, var(--creek-200) 22%, transparent) 40%,
      transparent 74%),
    /* 中腰焦散 sparkle */
    radial-gradient(ellipse 48% 34% at 58% 40%,
      rgba(242, 249, 255, 0.58) 0%,
      transparent 72%),
    radial-gradient(ellipse 58% 48% at 76% 22%,
      color-mix(in srgb, var(--creek-200) 40%, transparent) 0%,
      transparent 62%),
    radial-gradient(ellipse 82% 68% at 92% 90%,
      color-mix(in srgb, var(--creek-100) 56%, transparent) 0%,
      color-mix(in srgb, var(--creek-200) 32%, transparent) 38%,
      transparent 68%),
    /* 可选：SVG 扁椭圆焦散贴图（仅白/creek，禁绿） */
    /* url("…caustic-ripples.svg"), */
    linear-gradient(158deg,
      #FAFCFF 0%,
      var(--creek-50) 40%,
      #D4EAF8 100%);
}
```

角度约 **158°**。起止：`#FAFCFF` → `#EEF6FF` → `#D4EAF8`。日光层止于 **α≤0.30** 外圈。水波用**扁椭圆近白/creek 涟漪**，α 中心约 **0.38–0.55**，禁止写实大波、禁止绿叶/脏灰、禁止紫。减少动态：静帧叠层即可。禁止把晕抹到看不见，也禁止抢模块的浓晕。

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

  --duration-fast: 180ms;
  --duration-morph: 420ms;
  --duration-thumb: 250ms;     /* 主 tab 凹槽拇指 220–280ms；旧 540 过长 */
  --duration-thumb-max: 280ms;
  --ease-spring: cubic-bezier(0.22, 1, 0.36, 1);
  --ease-liquid: cubic-bezier(0.22, 1.18, 0.32, 1); /* 可选极轻回弹 */
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);

  --radius-sheet: 28px;
  --radius-card: 24px;
  --radius-control: 16px;
  --radius-capsule: 999px;

  /* === semantic === */
  --color-background: var(--creek-50);
  --color-background-shade: var(--creek-100);
  --color-surface: var(--white-100);
  --color-foreground: var(--abyss-950);
  --color-muted-foreground: var(--creek-800);
  --color-border: color-mix(in srgb, var(--creek-700) 22%, transparent);
  --color-brand: var(--creek-500);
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

  /* 2026-12-08 水晕微调：再透一档 + 晕加回；已否决厚重浓玻璃；模块/卡也要玻璃 */
  --glass-tint: rgba(238, 247, 255, 0.26);   /* chrome 默认；区间 0.20–0.30；勿 ≥0.7 */
  --glass-clear: rgba(220, 240, 255, 0.20);
  --glass-fill: var(--glass-tint);
  --glass-blur: 24px;          /* chrome 默认；上限 28px；勿回 48 */
  --glass-saturate: 1.35;      /* chrome 上限 1.45 */
  --glass-spec: rgba(255, 255, 255, 0.22); /* 发丝级高光更透；禁止 0.9+ 抢眼描边 */
  --glass-refraction: rgba(137, 212, 255, 0.10);
  --module-fill: rgba(248, 251, 255, 0.36); /* 大模块轻玻璃 0.34–0.46 */
  --module-blur: 18px;         /* 模块 16–22 */
  --card-fill: rgba(248, 251, 255, 0.40);   /* 策略卡轻玻璃 0.38–0.50 */
  --card-blur: 16px;           /* 卡 14–20 */

  --sleeve-crypto: var(--creek-500);
  --sleeve-equity: var(--sunshaft-400);
  --sleeve-future: var(--stone-600);

  --rsi-line: var(--creek-800);
  --rsi-oversold: var(--stone-600);
  --rsi-overbought: var(--pepper-500);

  /* === component === */
  --chrome-offset: 52px;       /* 扁顶栏实测；旧 72 为厚岛残留，甲顶栏改矮 */
  --chrome-height: 50px;       /* 顶栏内容区目标 48–52 */
  --chrome-gap: 16px;
  --chrome-tab-min: 120px;     /* 主 tab 最小命中宽 */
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

  --pulse-context-size: 22px;
  --pulse-context-size-spin: 16px;
  --pulse-context-pct: 0;
  --pulse-context-stroke: 2px;
  --pulse-context-stroke-tight: 2.5px;
  --pulse-context-stroke-full: 3px;
  --pulse-context-track: color-mix(in srgb, var(--creek-700) 52%, var(--creek-200));
  --pulse-context-arc: color-mix(in srgb, var(--creek-500) 78%, var(--creek-400));
  --pulse-context-well: color-mix(in srgb, var(--caustic) 42%, transparent);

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
}
```

玻璃不是用户设置：默认 `--glass-fill: var(--glass-tint)`（**轻量透亮**）。`--glass-clear` 仅作更淡控件备用。界面不提供浓/淡开关。大模块用 `--module-fill` + `--module-blur`；策略卡用 `--card-fill` + `--card-blur`——**每个卡片/模块都要轻玻璃**，仍克制。

页面背景：走上方「底板轻盈渐变」叠层（`--creek-50` 回退 + 近白高光径向 + 淡溪蓝斜铺 + 极淡焦散晕）；不要写实大水波、脏灰蓝池面、紫渐变、绿叶装饰。内容在底下透出层次。顶栏是固定轻玻璃，**必须**用 `--chrome-offset`（实测顶栏高度）+ `--chrome-gap` 把第一列完整让出来。人偏方案甲时：状态并进顶栏但须扁薄——微图标或态点，勿占大宽高；不要再画「顶栏下独立厚玻璃大条」。

---

## Liquid Glass（三档轻量透亮）

Apple 的材料，不是壁纸。**2026-12-07 起：轻量透亮，不是浓磨砂砖。** **2026-12-08 纠正：** 玻璃不只给控制层——**大模块与策略卡也要轻量透亮玻璃**（fill 低、blur 适中、发丝边）。

| 规则 | 做 | 不做 |
| --- | --- | --- |
| 用在 | 顶栏 / 分段 / composer / 对话框（chrome）**以及**自转大模块、策略卡 | 整页一张毛玻璃墙纸；厚凸面砖 |
| 三档 fill | chrome **0.20–0.30** · 模块 **0.34–0.46** · 卡 **0.38–0.50** | fill ≥0.7；实心白髓砖（旧 0.88–1.0 作废） |
| 三档 blur | chrome **≤28**（默认 24）· 模块 **16–22**（默认 18）· 卡 **14–20**（默认 16） | blur 48；模块/卡无 blur |
| 高光 / 外影 | 发丝 inset 或不要；外影 ≤ `0 1px 2px` / 4% abyss | 抢眼 specular、大块 drop shadow |
| 浓/淡 | 产品默认轻量透亮 | 「浓玻璃口号」、界面浓淡开关 |
| 减少透明 | `prefers-reduced-transparency: reduce` → 实色 `--color-surface`，关 blur | 无视系统设置 |
| 文字 | 玻璃上用 abyss `#082F49`；对比 ≥4.5:1 | 半透明白字 |

克制边（chrome / 模块 / 卡共用语法；外影可整条去掉）：

```css
/* chrome */
backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
background: var(--glass-fill);
/* module */
backdrop-filter: blur(var(--module-blur)) saturate(1.3);
background: var(--module-fill);
/* card */
backdrop-filter: blur(var(--card-blur)) saturate(1.25);
background: var(--card-fill);

box-shadow:
  inset 0 0.5px 0 var(--glass-spec),
  0 0 0 0.5px color-mix(in srgb, var(--creek-700) 14%, transparent),
  0 1px 2px color-mix(in srgb, var(--abyss-950) 4%, transparent); /* 可去掉 */
```

球缘 rim light（**无有色描边**；体积来自贴边软影 + 高光，不是色线）：

```css
/* 禁止 0 0 0 Npx 实体色线；只要贴边软影 ≤2px + inset 高光 + 接触影 */
box-shadow:
  0 0 var(--asteroid-rim-glow) 0
    color-mix(in srgb, var(--caustic) 55%, transparent),
  0 3px 10px color-mix(in srgb, var(--abyss-950) 18%, transparent),
  inset 0 1.5px 3px rgba(255, 255, 255, 0.36),
  inset 0 -7px 12px rgba(0, 0, 0, 0.24);
/* --asteroid-rim-glow: 2px */
/* 禁止有色描边 / 色圈 / 离球有缝 / 分离圆环 */
```

主 tab 凹槽轨道 + 滑动拇指：

```css
/* 轨道：inset 凹面，两项标签常驻槽内 */
.mode-track {
  min-height: var(--hit); /* ≥44 */
  border-radius: var(--radius-capsule);
  background: color-mix(in srgb, var(--creek-200) 22%, transparent);
  box-shadow:
    inset 0 1px 2px color-mix(in srgb, var(--abyss-950) 10%, transparent),
    inset 0 -0.5px 0 color-mix(in srgb, var(--white-100) 55%, transparent);
}
/* 拇指：单颗白髓在槽内滑动；宽 ≈ 每段 ≥120 */
.mode-thumb {
  min-width: var(--chrome-tab-min);
  transition: transform var(--duration-thumb) var(--ease-out);
  /* 可选轻回弹：var(--ease-liquid)；减少动态：transition: none */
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

**RSI = Relative Strength Index / 相对强弱指标。** 只出现在自转市场模块，或脉冲线程内事实卡。禁止把 Recursive Self-Improvement / 递归自我改进画成这条线或缩写成 RSI。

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

`#pulse-context` 不是这条语言。它是对话 used/budget 的溪水描边圆环，没有 30/70 带，没有针，也不代表递归自我改进。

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

### 三线商标形 SVG（已准许 · 2026-12-13 · 锐利定稿）

**主挂载：板块头** 显示 **18–20px**（也可 16–18）。卡面次要位（仅未与钉冲突时）≤ `--asteroid-badge` ≈22px。整卡仍服从溪水玻璃。

#### 渲染硬规则（开发替换 `sleeveBadgeSvg()` 必守）

| 规则 | 要求 |
| --- | --- |
| 矢量 | **只许 inline SVG**；禁 PNG / 栅格 / `<img>` / CDN / emoji / 字体图标包 |
| viewBox | **≥ 64×64**（定稿均为 `0 0 64 64`）。显示宽高可以很小，坐标精度必须大——根因就是旧版 ~16×16 放大发糊 |
| 显示尺寸 | CSS / 属性 `width`/`height` **18–20px**（板块头）；不要为了「清晰」把显示尺寸撑大 |
| overflow | SVG 设 **`overflow="visible"`**（折带圆头、单据铅笔可能略出视口） |
| 无障碍 | 角标 `aria-hidden="true"`；市场名进板块头 / 按钮 `aria-label` |
| `$` | **禁止 `<text>`** 画美元符（易糊、受字体影响）；必须 `path` |
| 废 | 旧版 `viewBox="0 0 16 16"` / `0 0 20 16` 粗 path；纳斯达克画成随意三根无比例斜条；美股 wordmark / 烛台；期货远期箭头 |

定稿文件（可直接复制进 `sleeveBadgeSvg()`）：

- `design-system/pulsar/marks/crypto-spot-bitcoin.svg`
- `design-system/pulsar/marks/us-equity-nasdaq-n.svg`
- `design-system/pulsar/marks/us-future-contract.svg`

对照参考（勿当运行时角标）：`nasdaq-ribbon-n.png` · `us-future-contract-flat.png`。本地对照页：`marks/_badge-preview.html`。

| `sleeve_id` | 形 | 色 |
| --- | --- | --- |
| `crypto_spot` | 正圆橙底 + 白 ₿（双竖线 B） | `#F7931A` / `#FFFFFF` |
| `us_equity` | 纳斯达克**连续折带 N**：一条 path——左斜竖 → 中间折叠桥 → 右斜竖（右顶可更高）；顶底近水平；外角微圆；对照 `nasdaq-ribbon-n.png`。**禁止**三根互不相连的平行 stroke | `#00A3C4` |
| `us_future` | 折角纸 + 横铅笔 + 叠金币（顶币 `$` path） | 纸 `#EEF1F5`；折角 `#C5CCD6`；蓝线 `#4B8FD9`；笔红头 `#E05252` / 杆 `#3A4150`；币 `#E8C547` 等 |

#### 定稿 markup（粘进 `index.html`）

**crypto_spot**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="18" height="18" overflow="visible" aria-hidden="true">
  <circle cx="32" cy="32" r="30" fill="#F7931A"/>
  <path fill="#FFFFFF" d="M44.08 27.55c.59-3.94-2.41-6.06-6.52-7.47l1.33-5.35-3.25-.81-1.3 5.2c-.85-.21-1.73-.41-2.6-.6l1.31-5.24-3.25-.81-1.33 5.34c-.71-.16-1.4-.32-2.08-.49l0-.02-4.48-1.12-.87 3.47s2.41.55 2.36.59c1.32.33 1.56 1.2 1.52 1.89l-1.52 6.09c.09.02.21.06.34.11l-.34-.09-2.13 8.54c-.16.4-.57 1-1.45.77.03.05-2.36-.59-2.36-.59l-1.61 3.72 4.24 1.06c.79.2 1.56.4 2.32.6l-1.35 5.4 3.25.81 1.33-5.34c.89.24 1.74.46 2.58.67l-1.32 5.31 3.25.81 1.34-5.4c5.54 1.05 9.71.62 11.47-4.39 1.42-4.03-.07-6.35-3-7.86 2.13-.49 3.73-1.89 4.15-4.78zm-7.92 11.12c-1.07 4.31-8.33 1.98-10.68 1.39l1.91-7.65c2.35.59 9.91 1.76 8.77 6.26zm1.08-11.19c-.98 3.93-7.04 1.93-9 1.44l1.73-6.94c1.96.49 8.3 1.4 7.27 5.5z"/>
</svg>
```

**us_equity**（对照参考：一条连续折带 N，非三根断开平行线）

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

**us_future**（`$` 为 path）

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="18" height="18" overflow="visible" aria-hidden="true">
  <path fill="#EEF1F5" d="M15 5h25l11 11v41H15V5z"/>
  <path fill="#C5CCD6" d="M40 5v11h11z"/>
  <path fill="#D8DDE5" d="M40 5l11 11h-7L40 12V5z"/>
  <rect x="19" y="15" width="13" height="2.6" rx="1.3" fill="#4B8FD9"/>
  <rect x="19" y="21" width="23" height="1.9" rx="0.95" fill="#9AA3AD"/>
  <rect x="19" y="26" width="21" height="1.9" rx="0.95" fill="#9AA3AD"/>
  <rect x="19" y="37" width="14" height="1.7" rx="0.85" fill="#B0B8C2"/>
  <rect x="19" y="42" width="12" height="1.7" rx="0.85" fill="#B0B8C2"/>
  <rect x="3" y="29" width="4.5" height="5.4" rx="1.1" fill="#E05252"/>
  <rect x="7.2" y="29.5" width="17" height="4.4" rx="0.7" fill="#3A4150"/>
  <path fill="#E8D5B0" d="M24.2 29.5l6.5 2.2-6.5 2.2V29.5z"/>
  <path fill="#4A5160" d="M30.7 31.7l2.4.05-2.4 1.1v-1.15z"/>
  <rect x="40" y="49.5" width="17" height="3.4" rx="1.5" fill="#C99212"/>
  <rect x="40.6" y="46.4" width="15.8" height="3.4" rx="1.5" fill="#D4A017"/>
  <rect x="41.2" y="43.3" width="14.6" height="3.4" rx="1.5" fill="#E0B12A"/>
  <circle cx="48.5" cy="40.2" r="7.6" fill="#E8C547"/>
  <circle cx="48.5" cy="40.2" r="7.6" fill="none" stroke="#C99212" stroke-width="1.3"/>
  <path fill="#FFFFFF" d="M47.5 33.8v1.5c1.7.15 2.75.95 2.75 2.35 0 1.25-.85 2-2.3 2.35l-1.15.28c-1.7.4-2.65 1.15-2.65 2.55 0 1.55 1.25 2.5 3.2 2.65V47h1.7v-1.35c1.8-.12 3.1-.95 3.1-2.65h-1.7c0 .9-.6 1.4-1.7 1.4h-.75c-1.05 0-1.7-.45-1.7-1.25 0-.75.55-1.2 1.65-1.45l1.25-.32c1.9-.45 2.95-1.35 2.95-3 0-1.7-1.25-2.65-3.25-2.8V33.8h-1.7z"/>
  <circle cx="9" cy="18" r="1.5" fill="#C8CED6"/>
  <circle cx="7" cy="44" r="1.2" fill="#B0B8C2"/>
  <circle cx="57" cy="20" r="1.4" fill="#C8CED6"/>
  <circle cx="59" cy="34" r="1.1" fill="#B0B8C2"/>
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

- **内容模块（自转）：** 轻玻璃 fill **0.34–0.46** · blur **16–22** · 半径 24–28px · 内边距 `--module-pad` 20px · 发丝边更透 · 近零外影。透过底板渐变。**不是**厚凸面浓玻璃砖（已否决）；也不是实心白髓砖。
- **策略卡：** 固定 140×168 · 圆角 20px · 轻玻璃 fill **0.38–0.50** · blur **14–20** · 照片球 80px · **球缘无描边，仅贴边软影 ≤2px** · 已钉住右上钉图标（无底色）/ 资产线标主在板块头 · **选中 = 透+虚光+发亮发丝+轻凸起；禁粗色实线**（清单 #7）。
- **审视层框内：** pad **16–20** · 关闭小叉贴右上 inset **6–8**（视觉 20–24 / 热区 ≥44 · aria「关闭」）· 底栏 inset **≥12–16** · 内容区纵滚、禁横滑救命 · tab 可换行（清单 #8）。
- **关闭控件：** `#asteroid-close` 可见 ✕、不进 body、不挤标题；轻玻璃发丝，禁文案胶囊「关闭」、禁粗实心块。
- **顶栏（方案甲）：** 扁 48–52px 轻玻璃 fill **0.20–0.30**；主 tab = **凹槽轨道 + 滑动拇指**（命中 ≥44 · 段宽 ≥120）· 右**全部**状态微点 6px / 间距 4px（禁常驻 `$ / ¥` 滑块）· 靠近/点击出**半高**轻玻璃浮层（视觉 22 / 热区 ≥44，清单 #10）。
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
- **回测（#sec-backtest）：** 审视层连续纸面，不是 Bloomberg、不加玻璃卡、不把月格做成终端日历。`#backtest-meta` 是可折 dl（11px 标签 muted / 13px 600 abyss tabular）。保留现有元信息行，并加两行成交时钟：dt「回测成交」dd「信号后下一根收盘」；dt「纸面成交」dd「第二沙箱：信号后下一根开盘，含滑点与佣金」。长句允许折行，不要改成第二套控件。盘源：真K线 / TWS / **合成**（徽章 `#backtest-tape-badge` 同样写「合成」，creek-200 洗，不是活盘绿）。图例四项：`.is-self` 实线 `--creek-700` 2.5px；`.is-base` 虚线 `--stone-600`；`.is-hold` 细线 `color-mix(creek-700 48%, stone-600)` 1.15px；`.is-cash` 发丝 `--creek-800` 0.7px / 42% 透明（权益=1.0）。`[data-chart]` SVG 高 ~200px；仅「这颗」净权益 20% 溪水填色。禁止第五条毛收益曲线。`.backtest-axis` 12px muted，左起右止。`#backtest-stats` 四列定义格（11px 标签 / 15px 600 值；~900px 两列）。**毛收益 / 净收益 / 费用拖累** 打头，带 +/−，`.pnl-up` 用 `--color-pnl-up`（`--creek-800`），`.pnl-down` 用 `--color-pnl-down`（`--pepper-700`），不只靠颜色。费用拖累按吃掉的收益着色，不要画成牛油果「成本绿」。`#backtest-folds` 与其它走步块同一套 kicker（12px muted）+ 折片（白髓 78% / 发丝边 / 半径 12px）或紧凑表。kicker「全样本切片诊断」——不要用走步折叠的仪表盘口吻。`#backtest-months`：kicker/caption「净收益·按月」。`.backtest-month-grid`（flex wrap，gap `--backtest-month-gap` 6px）里 `.backtest-month` 胶囊，与折片同语法：min-width 72px、padding 8px 10px、半径 12px、发丝边。`.is-up` 底 `--backtest-month-up`；`.is-down` 底 `--backtest-month-down`；`.is-zero` 底 `--backtest-month-zero`；可选 `.is-strong` 用 `-strong` 档。`dt` 11px muted（`3月` 或 `2026-03`）；`dd` 14px 600 tabular，`.pnl-up` / `.pnl-down`。两档洗色即可，不要 10 档热力，不要 weekday 日历头。缺月不填假零。`#backtest-packet` 沿用 `.btn-ghost`：`min-height: var(--hit)`，字号 14px（不要缩成 12px 徽章）。`#backtest-universe` 五行：标的 收益 Sharpe 回撤 盘源；caption muted「同资产线独立走步，不是组合盈亏。」`#backtest-trades`：方向 开价 平价 持有根数 盈亏%；未平 muted「未平」。空：「这段没有成交。」`.backtest-kicker-end`：徽章 · `#backtest-packet` ghost 胶囊（`--hit` 44px，字重 600，「下载走步包」）· 草案。空报告：packet / months / folds / 徽章 `hidden`。按钮「回测」溪水 ghost ≥44px。缺报告走草案 caption，不画假走势。禁止 OLED、Inter、牛油果、终端格网、毛曲线。
- **脉冲会话（#pulse-sessions）：** 覆盖层，不是侧栏仪表盘。空脉冲只有 44px「新对话」玻璃圆。历史展开才变成 260px 玻璃片，并出现 `#pulse-session-search` 同族胶囊（搜标题 / 摘要）。不把 composer 挤离视口中心。
- **脉冲 composer chrome：** 一行安静溪水玻璃胶囊，命中 ≥44px。`#pulse-model`（muted select，inset 高光）+ `#pulse-context`（溪水描边圆环）+ `#pulse-self-improve`（右缘同伴胶囊，溪水 700 字）+ `#pulse-quote-stream`（紧贴唤醒右侧，同一套同伴胶囊）。唤醒仍 `margin-left: auto` 靠右。换模型、读容量、唤醒或订实时行情都不会打开主网。不要设置页、不要第二仪表盘、不要第二颗发送。调教从对话正向经验和调试过程摘取，自动进系统提示；composer 不画管理面。`#pulse-session-search` 只在 `#pulse-sessions` 展开时出现。减少透明：`#pulse-model` / `#pulse-self-improve` / `#pulse-quote-stream` / `#pulse-session-search` 变实色；`#pulse-model` 只改 `background-color`，保留 chevron。`#pulse-context` 圆环变实色描边，不填底。禁止 `#pulse-memory` / `.memory-item` 死 CSS。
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
- **上下文容量（#pulse-context）：** 必须钩子。溪水描边圆环，坐在模型与唤醒之间，不是按钮、不是设置页、不是 RSI 轨道、不是思考脉冲星。命中 44×44；可见圆环 Pulse 22px / 自转小窗 16px。井底 `--pulse-context-well` 极淡焦散，让空环也看得见，不是实心按钮。`role="meter"` `tabindex="-1"`。`--pulse-context-pct` 画 used/budget；`data-pressure`：`ok` 安静可见细描边、`tight` 描边更实、`full` 实色 `--creek-800` 闭环——禁止灯笼椒底、禁止 OLED、禁止牛油果。`aria-label`「上下文容量 12% · 宽裕」。title 固定「偏紧会让出较早工具结果，不会打开主网。」减少动态：无转圈，数值可瞬时到位。减少透明：track/arc 实色溪水，well 变 `--color-surface`。焦点可跳过 Tab。自转只缩小圆环，不拆成模块卡。
- **实时行情：** `#pulse-quote-stream` 与唤醒同一套玻璃同伴胶囊：`--hit` 44px、inset 高光、creek-700、13px 600。未订「实时行情」；已订 `aria-pressed=true`「已订阅」，字更实（600 + creek-700），凹面按下。忙碌「订阅中…」/「断开中…」同一凹面，不另加进度条。禁止灯笼椒、禁止活盘绿。点一下开关，不弹对话框。自转 `display: none`。不要放到小行星底栏，不要做成第二颗发送。
- **成员表（#pulse-membership）：** 可选；坐在实时行情右侧。同族 ghost 胶囊、更安静一档（字仍 creek-700 / 13px，勿灯笼椒）。文案「成员表」。点一下只填只读问句，不凹面「已拉全量」。自转 `display: none`。减少透明：与同伴胶囊一起变实色。
- **唤醒递归自我改进：** `#pulse-self-improve` 是 composer 右缘玻璃同伴胶囊（与模型同一套 inset 高光），溪水 700 字，命中 ≥44px，不是第二颗发送，也不是仪表盘入口。自转小窗隐藏。对话框 `#self-improve-dialog` 与停机同材料：浓玻璃 sheet + 泡沫遮罩。清单/报价是定义格，不是 Bloomberg。冻结核是发丝边段落，不用灯笼椒底。文案「永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。」`#self-improve-live` 未勾选、disabled、opacity 0.5，不是开主网控件。准许开工溪水 700 填充靠右；取消 ghost 靠左。定时区 `.self-improve-cadence` 坐在控制页脚：开关 + 间隔胶囊同一行，进度再长也看得见，不是设置页、不是偏好表。`#self-improve-standing` 是下一行 44px 勾选，短说明，不写成长篇帮助。`#self-improve-horses` 紧挨定时条。中途介入 `#self-improve-pause` / `#self-improve-stop` 与取消/准许同一动作条。`#self-improve-informed` 是标题旁 ghost「看简报」。`#self-improve-horses` 是待人准许名单，空态一句。阶段简报 `#self-improve-briefing` 与线程 `.self-improve-briefing-card` 同一套紧凑 dl/事实卡，对话框里一直能打开。自转 `#self-improve-status` 是 13px muted 一行按钮（命中 ≥44px），`running` / `unread` 才加 600 + creek-700，文字备份阶段名。禁止把外环画成 RSI 轨道、禁止画成一颗小行星、禁止 OLED、Inter、牛油果、潜湖青绿。
- **行情（#mod-tape）：** 模块标题锁 **行情**（禁止「选股宇宙」）。**已准许 · 2026-12-12 修订（§15 / §15g）：** 眉题 `.universe-kicker` 只写 **关注**；`quote_stream.running` 时旁加 12px muted 只读「实时订阅中」（不是开关、不凹面）。
  - **统一轻玻璃发丝搜索/加入条（`#tape-search-form` · 替换 3 个实心白 `.tape-add` · **已准许 · 2026-12-12 · 多重蓝框一并修**）：** 放在 `.module-note` 下方、`#tape-watchlist` 上方，**全模块唯一一条**。形态为方案甲轻玻璃发丝槽：单条圆角胶囊（`border-radius: var(--radius-capsule)`，高 `min-height: var(--hit)` 44px，padding `0 4px 0 14px`），低透明度透底 `background: var(--tape-search-fill)`（有效 fill **0.20–0.28**，严禁沿用 `--input-bg` 78% 实心白底大药丸）。**整条只保留一层外轮廓：** 边用 `0 0 0 0.5px var(--tape-search-hairline)` + 极淡内凹槽影 `inset 0 1px 2px color-mix(in srgb, var(--abyss-950) 6%, transparent)` + `inset 0 -0.5px 0 rgba(255,255,255,0.36)`。`:focus-within` **只**把发丝升为 `--tape-search-hairline-focus`（creek-500 ~42%）并把 fill 提到 `--tape-search-fill-focus`（≤0.34，仍透底）——**禁止**再叠 `--focus-ring` / `0 0 0 2px`+`4px` / 粗蓝环，避免外槽+焦点环双框。内嵌 `#tape-search-input`：**必须** `appearance: none` / `-webkit-appearance: none`；透明底；`border: none`；`outline: none`；`box-shadow: none`；清掉 Safari 原生 `type=search` chrome（含可隐藏的 cancel）；14px / 500 abyss；placeholder `搜索或加入代码，如 NVDA、ETHUSDT、MES` 用 creek-800 ~68%。右侧 `#tape-search-submit`「加入」**融进槽内**：无独立描边框（`border: none`，禁止 0.5px 发丝边、禁止独立粗白框药丸）；只用底色 creek-200 ~20% + 字 13px / 600 creek-700 区分；命中热区 ≥44；hover 轻溪水洗。条下方 `#tape-search-hint` 12px muted（报错用 `--color-destructive-text` + 文字，不只靠颜色；无提示时 `hidden`；禁原生 alert）。`prefers-reduced-transparency: reduce` 时槽回退实色 `--color-surface` + `1px solid var(--color-border)`（仍只一层）。**彻底删除** `.tape-add` 与三个 `#tape-add-*` 表单。
  - **关注联想下拉（`#tape-suggest` · **已准许 · 2026-12-12**）：** 挂在搜索条正下方，控制层轻玻璃（fill 用 `--tape-suggest-bg` 或等价 0.68–0.78 白髓+溪沫、blur ≤28、发丝 `--tape-suggest-hairline`、圆角 16–20、与槽同心）。`.tape-suggest-item` 行高 ≥44：左 **代码** 14/600 abyss tabular → 资产线 12 muted → 来源芯片（`.tape-suggest-src-watched`「已关注」/ `.tape-suggest-src-local`「本机」/ `.tape-suggest-src-remote`「联网」：安静溪水胶囊 11–12，勿灯笼椒）→ 短名 13 muted（有则写）。**禁止**行内价格、涨跌%、迷你折线。高亮项底 `--tape-suggest-active`，字重可略升，**不要**粗蓝框。空输入可 `hidden` 或只露极短最近关注。联网中 / 失败：一行 12 muted「联网检索中…」或「联网检索未通：…」，不是假列表。减少透明：下拉变实色 `--color-surface`。减少动态：开合瞬时或 ≤160ms。交互真源：`interaction.md` §15g。
  - **行情行与无真K线空态（彻底禁合成假价 · 对齐 D036）：** Apple Stocks 行：名称 / 迷你走势 / 最新 / ±% /（自定义）移除；主标的置顶安静「主」（12px muted 胶囊，勿灯笼椒、勿第二套市场条）。数据优先级严格三档：① 实时真K线（`真K线`/`TWS`）正常画折线、现价、±%；② 通道断开但本机有已存真K线 → 画真实已存走势与收盘价，代码旁/分组头明确标 `.tape-stale-tag`「已存真K线」+ 最后一根日期/时间（11–12px muted 胶囊，明示过时）；③ 既无实时又无本机已存真K线（`unavailable`，并兜底拦截任何旧 `synthetic`）→ 行挂 `.is-unavailable`：代码旁安静标 `.tape-unavailable-tag`「无真K线」（12px muted 淡溪底 `color-mix(in srgb, var(--creek-100) 45%, transparent)`），**最新价 `—`、涨跌 `—`（muted，不挂 `.pnl-up`/`.pnl-down`）、折线位留空或极淡水平虚线（`stroke-dasharray="2 3"` `stroke-opacity="0.22"`，严禁画锯齿假折线）**。**废除**在行情行展示「合成 $954.07」假数字与假折线。
  - **分组头 · 移除 · 舆情 · 棋盘：** 分组头 12–13 muted：资产线 · 关注 · 周期 · 真实盘源（`真K线` / `TWS` / `已存真K线` / `无真K线`；禁写「合成」「合成盘口」）· 最后一根（无真K线写 `—`）；**废**「日K·昨收」。自定义行尾 `.tape-remove`：视觉轻量（发丝 ghost / ✕），热区 ≥44（无真K线行同样可删）。**删除** `#tape-markets`、`#tape-movers`。舆情 `#tape-sentiment`：模块底部 `<details>`，默认折叠；summary 一行「舆情笔记（不作因子）· …」；未拉取一行灰字，**不撑大空框**。棋盘（§16 · 已准许 · 2026-12-13）：小行星通栏（三线板块）→ 尘埃云通栏 → 行情∥小 Pulse；**退出**个人资产大模块与 `#mod-paper`（方案甲轻玻璃不变）。**不画**「按因子出票」，不给 `tape.picks` 留空槽。禁止合成组合、禁止终端黑底。**禁止**同屏再挂「挖因子宇宙」展览 `#mod-mining-universe`（已废；能力改称历史成员表，只走脉冲只读问 / 事实卡，见 `interaction.md` §13 / §15 / §16）。
- **历史成员表（非模块）：** 不是自转大模块，不加棋盘模块轻玻璃槽。脉冲可选 `#pulse-membership` 与唤醒/实时行情同族 ghost 胶囊（更安静一档即可）；线程 `#fact-membership` 与其它事实卡同语法。禁止卡内成员大网格、筛选条、回补钮、trial_run 字样。
- **数据后台运维整页（`#page-datawarehouse`）：** 自转顶栏轻入口 `#chrome-datawarehouse`「数据后台」——控制层玻璃族 ghost 文字钮（13px / 600 creek-700），热区 ≥44，坐在主 tab 与状态微点之间；**不是** 6px 状态点，**不是** 棋盘第六格。整页在顶栏下滚动：四块 `#dw-membership` / `#dw-coverage` / `#dw-gaps` / `#dw-side` 用**模块轻玻璃**（fill 0.34–0.46 · blur 16–22 · 发丝 · 圆角 24–28 · pad 20），标题 17/700，lede / 脚注 13 muted。定义格与缺口行是溪水纸面内容，**不要**再套一层厚玻璃卡。状态芯片 `.dw-overlay-state` 安静胶囊（缺口 / 放弃 / 不可用），禁灯笼椒除非「放弃」需强调且仍带文字。关页 `#datawarehouse-close` 与审视小叉同族或 ghost「回到自转」。禁止全员大表、回补主按钮、紫 SaaS、Bloomberg 黑底、trial_run 字样。减少透明：模块变实色 `--color-surface`。脉冲不画此入口。
- **审视层动作：** `#asteroid-actions` 是卡片底栏，不是盖在仓上的 sticky 条。只留两颗 ghost 胶囊：**钉住**（`#asteroid-pin`）/ 保存。动作文案「钉住」「取消钉住」；卡面已钉住 = **右上 12–14px 钉字形、无底色** + 读屏「已钉住」，禁「已 pin」。同一套尺寸：`--hit` 44px 高、`--sheet-action-pad-x` 12px 横内边、`--sheet-action-gap` 8px、1px 边框。底栏右对齐、发丝顶边、透明底；距右/底 **≥12–16px**，按钮完整可见。不要一条不透明宽工具条，不要 sticky 盖仓。不画「针对挖掘」、不改成「重新对照」、不画 Grok Bot、不画第二档「关注」。减少透明时玻璃变实色。
- **草案角标：** 12px 胶囊，muted，不抢主标题。
- **尘埃云模块（`#mod-dust-cloud` / `.mod-factors`）：** **已准许。** 主标题「尘埃云」17/700；副标题或 `.module-note` 固定「目录因子」13 muted。页头 `#dust-cloud-header` 是溪水纸面摘要（非第二仪表盘）：三条 `#incumbent-*` 分行，名 14/600 + 资产线 12 muted + 一句成绩 13。对照旁 `.vs-incumbent` 同字重家族，文案「对照：{名}」。人手主钮 `#dust-import` 溪水 ghost ≥44px。「去脉冲一句话生成 / 贴链接 / 开赛」更安静一档 ghost。`#dust-season-brief` 是 13px muted 一行，不是按钮，不是第二张卡。行内「升为小行星」ghost 胶囊，待确认用字重/凹面表达，不只靠颜色。禁止在本模块挂一句话生成条、链接取摘要台、开赛主钮。外环 `#self-improve-status` 仍是 13px muted 一行，挂旁不抢主标题。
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
| 脉冲 ↔ 自转 | View Transition `agent-surface` 420ms spring |
| 主 tab 凹槽拇指 | 单颗拇指在凹槽内滑到目标 **220–280ms**（默认 250ms）`--ease-out`；可选极轻回弹 `--ease-liquid`；减少动态则瞬时。不是两颗按钮跳变 |
| 空脉冲 → 首条消息 | composer 从居中停靠到底部，同一元素 |
| 光斑 | 4.8s 呼吸；减少动态则静止 |
| 发送等待 | 小脉冲星（18px）在「思考」旁；球心静止，灯塔束 1.8s `--ease-liquid` 旋转；减少动态则静帧。禁止只留一颗星、没有「思考」 |
| 行展开 | 高度/透明度 180ms；减少动态则瞬时 |
| 冻住买卖按标的组 | 只靠点击切换；chevron 180ms 旋转（减少动态则瞬时）。会话内记住展开（总览重绘不抹掉）。**禁止** hover 展开 / mouseleave 收起 |
| 思考折叠 | summary chevron 180ms ▾→▴；减少动态则瞬时。默认折叠，等待中与回复后都可点开 |
| 进度心跳点 | `.thinking-progress::before` opacity 1.8s 轻呼吸；减少动态则静帧，点仍在 |
| 目标条出现/收起 | 瞬时；减少动态同样瞬时，无高度 stagger |
| 重放日排揭开 | 瞬时；减少动态同样瞬时；芯片 pressed 180ms fill |
| 控件 hover | 180ms color/border/fill |
| 审视胶囊忙碌 | 540ms `--ease-liquid` 凹面按下；减少动态则瞬时 |
| 实时行情按下 | `#pulse-quote-stream` 已订 / 忙碌：540ms `--ease-liquid` 凹面；字仍 creek-700，无进度条；减少动态则瞬时 |
| 禁止 | 板块 stagger、translateY 造成网格跳动、假 iOS 锁屏视差、CSS 圈/三点当思考态、`#pulse-context` 转圈 |

`prefers-reduced-motion: reduce` 关闭过渡与 VT。
