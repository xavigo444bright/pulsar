# Pulsar 视觉规范

实现时只引用 CSS 变量，禁止在组件里写死 hex。三层结构见 `design-system/pulsar/MASTER.md`。

这是一次**换肤**：浅色溪水焦散（Figma Water Caustic：流动浅溪 + 日光近白高光）+ 苹果式控制层玻璃。不是潟湖死水青绿，不是牛油果，也不是给旧终端涂一层绿。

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
| 中文正文 / 聊天气泡 | sans | 400 | 15px | 1.45 |
| 说明 / 空态 / caption | sans | 400 | 13px | 1.4 · `--color-muted-foreground` |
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
  --duration-thumb: 540ms;
  --ease-spring: cubic-bezier(0.22, 1, 0.36, 1);
  --ease-liquid: cubic-bezier(0.22, 1.18, 0.32, 1);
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

  --glass-tint: rgba(238, 247, 255, 0.82);
  --glass-clear: rgba(220, 240, 255, 0.50);
  --glass-fill: var(--glass-tint);
  --glass-blur: 48px;
  --glass-saturate: 1.9;
  --glass-spec: rgba(255, 255, 255, 0.94);
  --glass-refraction: rgba(137, 212, 255, 0.28);

  --sleeve-crypto: var(--creek-500);
  --sleeve-equity: var(--sunshaft-400);
  --sleeve-future: var(--stone-600);

  --rsi-line: var(--creek-800);
  --rsi-oversold: var(--stone-600);
  --rsi-overbought: var(--pepper-500);

  /* === component === */
  --chrome-offset: 72px;
  --chrome-gap: 16px;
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
  --asteroid-size-card: 80px;
  --asteroid-size-pulse: var(--asteroid-size-card);
  --asteroid-size-spin: var(--asteroid-size-card);
  --asteroid-size-hero: 176px;
  --asteroid-size-token: 22px;
  --planet-void: #05080c;
  --sessions-rail: 52px;
  --tape-spark-w: 56px;
  --tape-spark-h: 28px;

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

玻璃不是用户设置：永远 `--glass-fill: var(--glass-tint)`（浓玻璃）。`--glass-clear` 仅作内部备用，界面不提供浓/淡开关。

页面背景：日光泡沫底 + 左上溪水焦散晕 + 右下极淡高光/灯笼椒。内容在底下。顶栏是固定玻璃，**必须**用 `--chrome-offset`（实测顶栏高度）+ `--chrome-gap` 把第一列完整让出来，禁止用缩小字号抵消遮挡。

---

## Liquid Glass（控制层 + 凸面模块）

Apple 的材料，不是壁纸。玻璃永远是浓的，不是设置项。

| 规则 | 做 | 不做 |
| --- | --- | --- |
| 用在 | 顶栏、其下状态簇、模式开关、币种滑块、composer、对话框 | 把整页冻成一块毛玻璃 |
| 模块卡 | 凸面玻璃边：左上高光、内凹高光、外侧轻阴影，读作 3D | 扁平磨砂矩形 |
| 配方 | `backdrop-filter: blur(48px) saturate(1.9)` + 近白焦散 0.82 + 内高光 | 只有一层半透明白 |
| 折射 | 左上 specular + 极淡溪水折射（iOS 27 对比更清楚） | 彩虹色差、夸张透镜 |
| 浓/淡 | 产品默认浓玻璃 | 界面上的「玻璃 浓/淡」开关 |
| 减少透明 | `prefers-reduced-transparency: reduce` → 不透明 `--color-surface`，关掉 blur | 无视系统设置 |
| 文字 | 玻璃上用 abyss `#082F49`，不用浅灰 | 半透明白字 |

凸面边（控件与模块共用语法，模块 blur 可略轻）：

```css
box-shadow:
  inset 1.5px 2px 0 var(--glass-spec),
  inset -2px -8px 16px color-mix(in srgb, var(--creek-700) 10%, transparent),
  0 1px 0 rgba(255, 255, 255, 0.55),
  0 14px 36px color-mix(in srgb, var(--abyss-950) 12%, transparent);
```

同心圆角：父 `--radius-sheet` 28，内边距 12，子输入 `--radius-control` 16（28−12）。胶囊控件不跟卡片抢圆角。嵌套 padding 从父半径里减。

顶栏不得盖住内容：`html` 在自转下 `scroll-padding-top: calc(var(--chrome-offset) + var(--chrome-gap))`；文档流里放等高 spacer。命中区 ≥ 44px。

---

## 资产线色码

颜色只作列身份，**不是**盈亏。盈亏另用 `--color-pnl-up/down` + 符号。溪水/焦散/椒，不是牛油果，也不是旧终端套。

用户文案用 **资产线** 或 **市场**，不要把 “sleeve” 写进中文句子。协议 id 用 muted 等宽/表格数字标在旁边。

| `sleeve_id` | 中文 | 市场 / 标的 | Token | Hex | 用法 |
| --- | --- | --- | --- | --- | --- |
| `crypto_spot` | BTC 现货 | `binance_spot` / BTCUSDT | `--sleeve-crypto` | `#2F9AE6` | 左条、列名点 |
| `us_equity` | 美股 | `ibkr_equity` / SPY | `--sleeve-equity` | `#FDE68A` | 同上 |
| `us_future` | 美股期货 | `ibkr_futures` / MES | `--sleeve-future` | `#3B6F8C` | 同上 |

规则：

- 三列永远同时渲染，缺数据用空态，不隐藏列。
- 禁止把合计做成第四个可交易数字。资产模块可在脚注写 **分账合计 · 仅展示，不是交易数字**。
- 色点旁必须有文字标签。
- 晋升键是 `(factor_id, sleeve_id)`；界面写「因子 × 资产线」。

金额默认 USD，顶栏切换 USD ↔ CNY。`$12,345.67` / `¥12,345.67`。三本账仍分列，不合成交易权益。

---

## 状态色（与资产线分离）

| 语义 | Token | 文字备份 |
| --- | --- | --- |
| LIVE 关闭 | `--color-live-off` | LIVE 关闭 |
| LIVE 开启 | `--color-live-on` | LIVE 开启 |
| 停机待命 | `--color-kill-armed` | 停机待命 |
| 已停机 / 拒绝 | `--color-destructive-text` | 已停机 / 拒绝 |
| 模拟实盘过门 | `--color-live-off` | 模拟实盘 |
| 权益涨 | `--color-pnl-up` | `+` 前缀 |
| 权益跌 | `--color-pnl-down` | `−` 前缀 |

Send / 光斑用溪水水体，不用涨跌绿。LIVE 开启不是成功态。灯笼椒只用于停机 / LIVE 开 / 拒绝。

顶栏不再放「非投资建议」，也不再用文字药丸写主网 / 停机 / 券商。这三个状态是 20px 图标（电源环、暂停、波形），和 $ / ¥ 滑块同在顶栏下方的一枚玻璃簇里。滑块拇指和每枚状态图标都有内凹白高光，没有黑环。未选中比选中淡一档。拇指过渡是短弹簧（`cubic-bezier(0.22, 1.18, 0.32, 1)`，540ms）；系统要求减少动态时拇指不滑动。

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

问候光斑仍是 88px 淡溪水玻璃球，不是行星照片。小行星是 **真实行星 / 卫星照片**，圆形裁切（`border-radius: 50%` + `object-fit: cover`），同一套光源叠在照片上：左上高光、右下软影、一圈边缘光。不是程序岩体，不是 emoji，也不把照片涂成溪水或资产线色。照片只出现在策略卡和展开英雄位。资源在 `/planets/<file>`，不外链。

| | Pulse 问候光斑 | 小行星 |
| --- | --- | --- |
| 角色 | Agent 在场 | 一套命名策略 |
| 卡片 | 无卡 | 脉冲排与自转带 **同一固定卡面** `--asteroid-card-w/h`（140×168）。网格定高定宽，不随名称收缩 |
| 球体 | 88px 正圆溪水玻璃 | 卡内 80px / 展开 176px / 对准标记 22px。正圆照片，背景 `--planet-void` |
| 材质 | 溪水高光混约 40% 向白，无夜面 | 512px JPG 圆裁。卡面与英雄共用一张图。统一光照是 CSS 叠层，不改反照率。英雄凸面更强：更深投影、更亮边缘光、更亮高光 |
| 色 | 单一淡溪水 | 照片本身的颜色。角标：BTC 符 / 美股 K 线 / 期货远期合约。卡面禁止「BTC 现货」「美股」「美股期货」文案 |
| 标题 | 无 | 行星正下一行。`white-space: nowrap; overflow-x: auto; text-overflow: clip;` **禁止省略号**。种子名去掉资产线后缀；自定义名按用户所写 |
| 运动 | 4.8s 呼吸 | 卡静止。展开卡可短弹簧放大；英雄在允许动态时有轻微透视。`prefers-reduced-motion` 去掉放大和透视，凸面静帧保留 |
| 可点 | 否 | 脉冲对准（`aria-pressed`）；自转展开为大卡（`aria-expanded` + 亮玻璃描边） |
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

### 角标

右上 22px。`aria-hidden="true"`（市场名只进按钮 `aria-label`）。状态芯片可留，市场词从 meta 行删除。

### 标题

若 `hypothesis_locked` 为假且 `name === default_name`（或尚未下发 `default_name` 时名称匹配 `· BTC 现货|美股|美股期货`），展示短因子名（如 **RSI拐头** / **RSI(14)基线**）。自定义名原样。一行，横向滚，不省略。

### 展开大卡

点击自转卡：源卡 `is-open` + 焦点环；审视层本身是 **高亮放大卡**（更亮玻璃描边），内嵌同一张行星照片的 `--asteroid-size-hero`（更强投影、边缘光、高光）。关闭回到等大网格。减少动态：无透视倾斜 / 无放大动画，凸面静帧保留。节顺序：假设 / 策略 / 回测 / 挖掘 / 复盘。英雄头随纸卷走（不 sticky），避免把策略簇夹在头与动作条之间。策略簇不加滑动拇指或额外动效。`.sheet-dialog.asteroid-expanded` 竖排 flex：`.asteroid-sheet-body` 滚，`#asteroid-actions` 贴在卡片底。不要 sticky 底栏，也不要给滚动区垫一块假高度来躲挡仓。

复盘曲线仅在 `evaluations[].metrics.equity_curve` 真实存在时画。空节 caption 用 muted +「草案」。回测节是审视纸上的走步报告（`#sec-backtest`），不是仪表盘：四条**净**权益 + 现金发丝，对照现任冠军与买入持有；毛收益只进 `#backtest-stats`，不进图。无 Bloomberg 格网、无十字准星、无第五条毛曲线。

---

## 组件视觉摘要

- **内容卡（自转）：** 凸面玻璃模块，半径 24px，内边距 20px。不是扁平磨砂块。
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
- **小行星卡：** 固定 140×168。右上角标 + 80px 圆形行星照片 + 一行可滚标题 + 可选状态芯片。`mix: true` 时状态芯片旁一枚 11px 「组合」胶囊（`--creek-700` 字 / creek-100 底），同一行，不换行、不挤高。点开变成高亮展开大卡，英雄位是同一张照片。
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
- **唤醒递归自我改进：** `#pulse-self-improve` 是 composer 右缘玻璃同伴胶囊（与模型同一套 inset 高光），溪水 700 字，命中 ≥44px，不是第二颗发送，也不是仪表盘入口。自转小窗隐藏。对话框 `#self-improve-dialog` 与停机同材料：浓玻璃 sheet + 泡沫遮罩。清单/报价是定义格，不是 Bloomberg。冻结核是发丝边段落，不用灯笼椒底。文案「永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。」`#self-improve-live` 未勾选、disabled、opacity 0.5，不是开主网控件。准许开工溪水 700 填充靠右；取消 ghost 靠左。定时区 `.self-improve-cadence` 坐在控制页脚：开关 + 间隔胶囊同一行，进度再长也看得见，不是设置页、不是偏好表。`#self-improve-standing` 是下一行 44px 勾选，短说明，不写成长篇帮助。`#self-improve-horses` 紧挨定时条。中途介入 `#self-improve-pause` / `#self-improve-stop` 与取消/准许同一动作条。`#self-improve-informed` 是标题旁 ghost「看简报」。`#self-improve-horses` 是待人准许名单，空态一句。阶段简报 `#self-improve-briefing` 与线程 `.self-improve-briefing-card` 同一套紧凑 dl/事实卡，对话框里一直能打开。自转 `#self-improve-status` 是 13px muted 一行按钮（命中 ≥44px），`running` / `unread` 才加 600 + creek-700，文字备份阶段名。禁止把外环画成 RSI 轨道、禁止画成一颗小行星、禁止 OLED、Inter、牛油果、潜湖青绿。
- **行情（#mod-tape）：** Apple Stocks 行：名称 / 迷你走势 / 最新 / ±%。市场条胶囊 BTC · SPY · QQQ · MES，左条色只标资产线身份。热点按资产线分组。禁止合成组合、禁止终端黑底。
- **审视层动作：** `#asteroid-actions` 是卡片底栏，不是盖在仓上的 sticky 条。只留两颗 ghost 胶囊：钉到脉冲 / 保存。同一套尺寸：`--hit` 44px 高、`--sheet-action-pad-x` 12px 横内边、`--sheet-action-gap` 8px、1px 边框。底栏右对齐、发丝顶边、透明底，不要一条不透明宽工具条，不要 sticky 盖仓。不画「针对挖掘」、不改成「重新对照」、不画 Grok Bot。减少透明时玻璃变实色。
- **草案角标：** 12px 胶囊，muted，不抢主标题。
- **因子行（默认折叠）：** 名称 + 资产线 + 一枚状态芯片（模拟实盘 / 拒绝 / 候选）。展开后才见 RSI 参数、门控原因、长 id。行高 ≥ 44px。
- **市场卡 / 模拟实盘（默认折叠）：** 身份 + RSI(14) + 最新/权益一行。展开：关注列表 + 该资产线模拟成交。
- **冻住账本（`.book-stack` / `.book-table`）：** 自转冻住小面板与小行星复盘共用。页头 `.book-brief` 是一块字，不加玻璃、不另做卡。复盘里几张仓表包在一个 `.book-stack` 里，列模板 `--book-cols` 六列：买卖 28px / 标的 / 股数 `--book-qty` 4em / 成本 / 现价 / 盈亏（成交表后三列换成成交价 / 佣金 / 时间）。表题 `.book-caption-title` 旁是 12px `.book-aside`。盈亏格 `.pnl-cell`：主数字这一手浮盈，第二行 12px `.pnl-prior` 只在现在持仓出现。能 subgrid 就共用轨道，禁止各表 `max-content` 把列撑歪。每行只留 `.side-mark`：原来的圆点里买写 B（溪水）、卖写 S（灯笼椒），读屏仍是「买」「卖」，不再用上下箭头。仓表不要再贴 `.asteroid-badge`。冻住之后的买卖在同一张表里按标的分组：组头写完整标的和买几笔、卖几笔，不把成交价加总；组内与组间都是近的在前。时间格写到秒（`2026-11-25 00:00:00`）。够宽一行；窄了日期与钟点分成两行，不缩成 `11-25`。买的圆点用 `--creek-100`，字仍是 `--creek-800`。标的 `.sym` 完整可见（SPY、GOOGL），禁止 ellipsis。股数 `.qty` 表格数字；美股整数「n 股」。碎股「少于 1 股」在格内折行（`.is-crumb`），`min-width: 0`，不撑列。行高 `--hit` 44px。溪水泡沫底，不是 Bloomberg 黑底。窄面板横向滚，不裁代码。色板不动。

---

## 运动

| 事件 | 规格 |
| --- | --- |
| 脉冲 ↔ 自转 | View Transition `agent-surface` 420ms spring |
| 空脉冲 → 首条消息 | composer 从居中停靠到底部，同一元素 |
| 光斑 | 4.8s 呼吸；减少动态则静止 |
| 发送等待 | 小脉冲星（18px）在「思考」旁；球心静止，灯塔束 1.8s `--ease-liquid` 旋转；减少动态则静帧。禁止只留一颗星、没有「思考」 |
| 行展开 | 高度/透明度 180ms；减少动态则瞬时 |
| 思考折叠 | summary chevron 180ms ▾→▴；减少动态则瞬时。默认折叠，等待中与回复后都可点开 |
| 进度心跳点 | `.thinking-progress::before` opacity 1.8s 轻呼吸；减少动态则静帧，点仍在 |
| 目标条出现/收起 | 瞬时；减少动态同样瞬时，无高度 stagger |
| 重放日排揭开 | 瞬时；减少动态同样瞬时；芯片 pressed 180ms fill |
| 控件 hover | 180ms color/border/fill |
| 审视胶囊忙碌 | 540ms `--ease-liquid` 凹面按下；减少动态则瞬时 |
| 实时行情按下 | `#pulse-quote-stream` 已订 / 忙碌：540ms `--ease-liquid` 凹面；字仍 creek-700，无进度条；减少动态则瞬时 |
| 禁止 | 板块 stagger、translateY 造成网格跳动、假 iOS 锁屏视差、CSS 圈/三点当思考态、`#pulse-context` 转圈 |

`prefers-reduced-motion: reduce` 关闭过渡与 VT。
