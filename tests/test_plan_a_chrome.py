"""方案甲审美壳契约：扁顶栏凹槽、三档玻璃 token、无色球缘、浅溪底板。"""

from __future__ import annotations

import re
from pathlib import Path

PAGE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "pulsar"
    / "api"
    / "static"
    / "index.html"
)


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def _root_var(page: str, name: str) -> str:
    m = re.search(rf"{re.escape(name)}\s*:\s*([^;]+);", page)
    assert m, f"缺 CSS 变量 {name}"
    return m.group(1).strip()


def test_plan_a_glass_tokens_three_tiers():
    page = _page()
    # 三层 Apple Liquid Glass（L3 控制 / L1 内容 / L2 卡面）
    assert _root_var(page, "--glass-l3-blur") == "42px"
    assert _root_var(page, "--glass-l3-saturate") == "2.35"
    assert _root_var(page, "--glass-l3-brightness") == "1.05"
    l3_bg = _root_var(page, "--glass-l3-bg")
    assert "0.44" in l3_bg and "0.14" in l3_bg and "0.32" in l3_bg

    assert _root_var(page, "--glass-l1-blur") == "32px"
    assert _root_var(page, "--glass-l1-saturate") == "2.05"
    assert _root_var(page, "--glass-l1-brightness") == "1.03"
    l1_bg = _root_var(page, "--glass-l1-bg")
    assert "0.42" in l1_bg and "0.20" in l1_bg and "0.30" in l1_bg

    l2_bg = _root_var(page, "--glass-l2-bg")
    assert "0.64" in l2_bg and "0.36" in l2_bg

    # 兼容别名保持指向三层玻璃
    assert _root_var(page, "--glass-blur") == "var(--glass-l3-blur)"
    assert _root_var(page, "--module-blur") == "var(--glass-l1-blur)"
    assert _root_var(page, "--card-blur") == "16px"
    # 禁止漂回浓砖
    assert "48px" not in l3_bg and "48px" not in _root_var(page, "--glass-l3-blur")
    assert "0.82" not in l3_bg and "0.7" not in l3_bg


def test_plan_a_chrome_groove_and_micro_dots():
    page = _page()
    assert _root_var(page, "--duration-thumb") == "380ms"
    assert _root_var(page, "--chrome-dot") == "6px"
    assert _root_var(page, "--chrome-dot-gap") == "4px"
    assert _root_var(page, "--chrome-tab-min") == "124px"
    assert _root_var(page, "--chrome-height") == "54px"
    assert _root_var(page, "--chrome-dock-max") == "1240px"

    assert 'class="chrome-bar glass"' in page
    assert 'class="chrome-trail"' in page or 'id="status-dots"' in page
    assert 'id="pills"' in page
    assert "status-cluster" not in page, "方案甲：状态并进扁顶栏，不要第二厚玻璃岛"
    assert "ccy-switch" not in page, "禁止顶栏常驻 $/¥ 滑块"
    assert 'id="ccy-open"' in page
    assert 'data-kind="ccy"' in page
    # P2 品牌核 + S1 斯普特尼克双模式入口
    assert "/marks/pulsar-star-core.jpg" in page
    assert "pulsar-p2-beam-brand" in page and "pulsar-p2-beam-orb" in page
    assert 'id="chrome-datawarehouse"' in page and 'data-surface="sputnik"' in page
    assert "sputnik-entry-label" in page

    # 凹槽轨道与半透明液态水滴滑块
    assert re.search(
        r"\.mode-switch\s*\{[^}]*inset 0 1\.5px 3px",
        page,
        re.S,
    ), "主 tab 须是 inset 凹槽"
    assert re.search(
        r"\.mode-thumb[^\{]*\{[^}]*transition:\s*[^}]*transform var\(--duration-thumb\)",
        page,
        re.S,
    ), "拇指须弹簧滑动过渡"
    thumb_css = _css_block(page, ".mode-thumb")
    assert "backdrop-filter" in thumb_css
    assert ".mode-switch.is-pressing .mode-thumb" in page
    assert ".mode-switch.is-sliding .mode-thumb" in page
    assert re.search(
        r"\.status-dot-btn i\s*\{[^}]*width:\s*var\(--chrome-dot\)",
        page,
        re.S,
    ), "状态应收成 6px 微点"


def test_plan_a_page_bg_and_app_shell():
    page = _page()
    assert 'class="app-shell"' in page or "app-shell" in page
    assert _root_var(page, "--canvas-top") == "#F7FAFD"
    assert _root_var(page, "--canvas-mid") == "#EFF6FC"
    assert _root_var(page, "--canvas-bot") == "#E2F0FA"
    assert "linear-gradient(155deg" in page
    assert "--glow-sun" in page and "--glow-peach" in page
    assert "--glow-creek" in page and "--glow-aqua" in page and "--glow-deep" in page
    for aura_cls in ("aura-sun", "aura-creek", "aura-aqua", "aura-caustic"):
        assert aura_cls in page, f"底板须有漂动光晕 {aura_cls}"
    assert "fonts.googleapis.com" not in page
    assert "-apple-system" in _root_var(page, "--font-sans")
    assert re.search(
        r"html,\s*body,\s*\.app-shell\s*\{[^}]*background-image:\s*linear-gradient\(155deg",
        page,
        re.S,
    ), "底板须走 155deg 溪光日照底板"


def test_plan_a_status_pop_half_height_and_scroll_edge():
    """状态半高浮层 + 审视纵滑条贴缘细条。"""
    page = _page()
    assert _root_var(page, "--pop-visual-h") == "22px"
    assert _root_var(page, "--pop-pad-y") == "5px"
    assert _root_var(page, "--pop-pad-x") == "8px"
    assert _root_var(page, "--pop-title") == "9px"
    assert _root_var(page, "--pop-body") == "11px"
    assert _root_var(page, "--pop-action") == "12px"
    assert _root_var(page, "--pop-radius") == "12px"
    assert _root_var(page, "--pop-readonly-min") == "52px"
    assert _root_var(page, "--scroll-thumb") == "2px"
    assert _root_var(page, "--scroll-thumb-hover") == "3px"
    assert _root_var(page, "--scroll-content-gutter") == "12px"
    assert _root_var(page, "--scroll-track-inset-y") == "10px"

    pop = _css_block(page, ".status-pop")
    assert "var(--pop-pad-y)" in pop and "var(--pop-pad-x)" in pop
    assert "var(--glass-l3-bg)" in pop
    assert "var(--glass-l3-blur)" in pop
    assert "var(--pop-radius)" in pop

    readonly = _css_block(page, ".status-pop.is-readonly")
    assert "min-height: var(--pop-readonly-min)" in readonly or "min-height:var(--pop-readonly-min)" in readonly.replace(
        " ", ""
    ), "只读说明浮层须统一 min-height"

    action = _css_block(page, ".status-pop .ccy-row button")
    assert "var(--pop-visual-h)" in action
    assert "var(--pop-action)" in action
    assert re.search(
        r"\.status-pop \.ccy-row button::after\s*\{[^}]*height:\s*var\(--hit\)",
        page,
        re.S,
    ), "币种钮触控热区须 ≥44"

    body = _css_block(page, ".asteroid-sheet-body")
    assert "padding-right: var(--scroll-content-gutter)" in body
    assert "scrollbar-width: thin" in body
    assert re.search(
        r"\.asteroid-sheet-body::-webkit-scrollbar\s*\{[^}]*width:\s*var\(--scroll-thumb-hover\)",
        page,
        re.S,
    ), "滑条槽宽须接 hover 上限 3px"
    assert re.search(
        r"\.asteroid-sheet-body::-webkit-scrollbar-track\s*\{[^}]*margin-block:\s*var\(--scroll-track-inset-y\)",
        page,
        re.S,
    ), "轨道须上下 inset"


def test_plan_a_status_pop_mutex_and_key_pop():
    """浮层互斥：禁止 :hover 独立显示；钥匙 wrap 须有 pop；只读生成 is-readonly。"""
    page = _page()
    assert re.search(
        r"\.status-dot-wrap\.is-open\s+\.status-pop\s*\{[^}]*opacity:\s*1",
        page,
        re.S,
    ), "浮层须由 .is-open 显示"
    assert not re.search(
        r"\.status-dot-wrap:hover\s+\.status-pop\s*\{[^}]*opacity:\s*1",
        page,
        re.S,
    ), "禁止 :hover 独立显示浮层（会叠两层）"
    assert "function closeStatusPops" in page
    assert "function previewStatusPop" in page
    assert "statusPopCanHover" in page

    assert 'id="llm-open"' in page
    assert 'id="llm-pop"' in page
    assert 'id="llm-pop-body"' in page
    llm_wrap = re.search(
        r'<div class="status-dot-wrap"[^>]*data-kind="key"[^>]*>[\s\S]*?</div>\s*</div>\s*</header>',
        page,
    )
    assert llm_wrap, "缺钥匙 status-dot-wrap"
    assert 'class="status-pop is-readonly"' in llm_wrap.group(0) or "status-pop is-readonly" in llm_wrap.group(0)
    assert 'id="llm-pop"' in llm_wrap.group(0)

    assert 'pop.className = "status-pop is-readonly"' in page, "paintStatus 只读浮层须带 is-readonly"


def test_plan_a_layer_creek_gradients():
    """模块 / 卡 / 审视走无色高折射三层玻璃，禁模块淡蓝遮罩。"""
    page = _page()
    mod_css = _css_block(page, ".module")
    assert "var(--glass-l1-bg)" in mod_css, "模块须用 L1 无色玻璃背景"
    assert "linear-gradient(165deg" not in mod_css, "模块禁留旧淡蓝渐变遮罩"
    card_m = re.search(r"(?m)^\s*\.asteroid-card\s*\{([^}]+)\}", page, re.S)
    assert card_m, "缺 .asteroid-card 样式"
    assert "var(--glass-l2-bg)" in card_m.group(1), "策略卡须用 L2 珍珠高光玻璃"
    assert re.search(
        r"(?m)^\s*\.sheet-dialog\.asteroid-expanded\s*\{[^}]*rgba\(248,\s*251,\s*255,\s*0\.30\)",
        page,
        re.S,
    ), "审视层须接上选中发光玻璃"


def test_plan_a_asteroid_rim_no_colored_stroke():
    page = _page()
    assert _root_var(page, "--asteroid-rim-glow") == "2px"
    assert "--planet-void" in page
    # 球缘用贴边软影，禁止实体色线圈 0 0 0 Npx
    planet_block = re.search(r"\.planet\s*\{([^}]+)\}", page, re.S)
    assert planet_block, "缺 .planet 样式"
    shadow = planet_block.group(1)
    assert "var(--asteroid-rim-glow)" in shadow
    assert not re.search(r"0\s+0\s+0\s+\d+px", shadow), "球缘禁止有色实体描边"
    card_m = re.search(r"(?m)^\s*\.asteroid-card\s*\{([^}]+)\}", page, re.S)
    assert card_m, "缺 .asteroid-card 样式"
    card_css = card_m.group(1)
    assert "var(--glass-l2-bg)" in card_css, "策略卡须用 L2 玻璃"
    assert "blur(var(--card-blur))" in card_css, "策略卡须带 L2 模糊"
    assert "translateY(-3.5px)" in page and "scale(0.955)" in page


def _css_block(page: str, selector: str) -> str:
    """取选择器后第一个完整大括号块（含多选择器逗号列表时取整段）。"""
    m = re.search(
        rf"{re.escape(selector)}\s*,?[^{{]*\{{([^}}]+)\}}",
        page,
        re.S,
    )
    assert m, f"缺样式块 {selector}"
    return m.group(1)


def test_plan_a_selected_glow_no_solid_stroke():
    """选中 / 展开：发亮发丝 + 外晕 + 轻凸起；禁止有色实线包边 / 粗蓝框。"""
    page = _page()

    card = _css_block(page, ".asteroid-card.is-open")
    assert "rgba(248, 251, 255, 0.30)" in card or "rgba(248,251,255,0.30)" in card.replace(" ", "")
    assert "translateY(-1px)" in card
    assert "inset 0 0 21px" in card and "creek-400) 15%" in card
    assert "inset 0 0 29px" in card and "caustic) 23%" in card
    assert "inset 0 1.5px 0" in card and "0.72" in card
    assert "0 0 0 0.5px" in card and "white-100) 78%" in card
    assert "0 0 20px 3px" in card and "creek-500) 12%" in card
    assert "0 4px 12px" in card and "abyss-950) 11%" in card
    assert "var(--focus-ring)" not in card
    assert "var(--color-focus)" not in card
    assert not re.search(r"border\s*:\s*\d+px\s+solid", card), "选中卡禁止有色实线 border"
    assert not re.search(r"0\s+0\s+0\s+[2-9]px", card), "选中卡禁止实体色环 0 0 0 Npx"

    sheet = _css_block(page, ".sheet-dialog.asteroid-expanded")
    assert "rgba(248, 251, 255, 0.30)" in sheet or "rgba(248,251,255,0.30)" in sheet.replace(" ", "")
    assert "translateY(-1px)" in sheet
    assert "inset 0 0 25px" in sheet and "creek-400) 13%" in sheet
    assert "inset 0 0 34px" in sheet and "caustic) 21%" in sheet
    assert "inset 0 1.5px 0" in sheet and "0.72" in sheet
    assert "0 0 0 0.5px" in sheet and "white-100) 78%" in sheet
    assert "0 0 22px 3px" in sheet and "creek-500) 11%" in sheet
    assert "0 4px 12px" in sheet and "abyss-950) 11%" in sheet
    assert "var(--focus-ring)" not in sheet
    assert "var(--color-focus)" not in sheet
    assert not re.search(r"border\s*:\s*\d+px\s+solid", sheet), "审视层禁止有色实线 border"
    assert not re.search(r"0\s+0\s+0\s+[2-9]px", sheet), "审视层禁止实体色环 0 0 0 Npx"


def test_plan_a_sheet_frame_insets_and_body_scroll():
    """审视层框内完整落点：pad / 关闭小叉 / 纵滚禁横滑 / tab 可换行。"""
    page = _page()
    assert _root_var(page, "--sheet-pad") == "18px"
    assert _root_var(page, "--sheet-close-inset") == "7px"
    assert _root_var(page, "--hit") == "44px"

    sheet = _css_block(page, ".sheet-dialog.asteroid-expanded")
    assert "position: relative" in sheet
    assert "padding: var(--sheet-pad)" in sheet or "padding:var(--sheet-pad)" in sheet.replace(" ", "")
    assert "overflow: hidden" in sheet

    body = _css_block(page, ".asteroid-sheet-body")
    assert "overflow-y: auto" in body
    assert "overflow-x: hidden" in body
    assert "min-width: 0" in body

    # 关闭：右上小叉，贴外框，不进 body，禁文案胶囊
    assert re.search(
        r'<button[^>]*id="asteroid-close"[^>]*aria-label="关闭"[^>]*>\s*✕\s*</button>',
        page,
    ) or re.search(
        r'<button[^>]*aria-label="关闭"[^>]*id="asteroid-close"[^>]*>\s*✕\s*</button>',
        page,
    ), "关闭须可见 ✕ + aria-label「关闭」"
    close_markup = re.search(
        r'<button[^>]*id="asteroid-close"[^>]*>.*?</button>',
        page,
        re.S,
    )
    assert close_markup, "缺 #asteroid-close"
    assert "关闭" not in close_markup.group(0).split(">", 1)[-1], "可见面禁止「关闭」文案胶囊"
    assert 'id="asteroid-close"' in page.split('class="asteroid-sheet-body"', 1)[0], (
        "#asteroid-close 须在 .sheet-dialog 外框上，不进 .asteroid-sheet-body"
    )

    close = _css_block(page, "#asteroid-close")
    assert "position: absolute" in close
    assert "top: var(--sheet-close-inset)" in close
    assert "right: var(--sheet-close-inset)" in close
    assert "width: var(--hit)" in close
    assert "height: var(--hit)" in close
    assert "0 0 0 0.5px" in close, "轻玻璃发丝"
    assert "creek-800" in close
    assert "border: 0" in close or "border:0" in close.replace(" ", "")
    assert "sheet-copy" not in page, "旧文案胶囊 class 已废"

    actions = _css_block(page, ".sheet-dialog.asteroid-expanded #asteroid-actions")
    assert "position: static" in actions
    assert "padding: 12px 0 0" in actions

    tabs = _css_block(page, ".factor-py-tabs")
    assert "flex-wrap: wrap" in tabs
    assert "min-width: 0" in tabs
    assert "max-width: 100%" in tabs
    assert "grid-template-columns: 1fr 1fr 1fr" not in tabs

    host = _css_block(page, ".factor-py-host")
    assert "min-width: 0" in host
    assert "max-width: 100%" in host

    spec = _css_block(page, ".factor-spec")
    assert "min-width: 0" in spec
    assert "max-width: 100%" in spec
    assert "padding-right: max(14px, var(--scroll-content-gutter))" in spec or (
        "var(--scroll-content-gutter)" in spec and "padding-right" in spec
    ), "因子卡右内边距须吃滑条 gutter，QMT 不贴死拇指"

    tab_btn = _css_block(page, ".factor-py-tabs button")
    assert "min-width: 0" not in tab_btn, "分段钮勿 min-width:0，否则末项半截飞出"
    assert "white-space: nowrap" in tab_btn
    assert "padding-inline: 12px" in tab_btn


def test_plan_a_chrome_hygiene_tokens_and_selectors():
    """角标走 token；无空 ambient；状态走 status-dot，无旧 status-mark / 币种滑块。"""
    page = _page()
    assert _root_var(page, "--asteroid-badge") == "22px"
    assert re.search(
        r"\.asteroid-badge\s*\{[^}]*width:\s*var\(--asteroid-badge\)",
        page,
        re.S,
    ), "角标宽须接 --asteroid-badge"
    assert re.search(
        r"\.asteroid-badge\s*\{[^}]*height:\s*var\(--asteroid-badge\)",
        page,
        re.S,
    ), "角标高须接 --asteroid-badge"
    assert "--duration-thumb-max" not in page
    assert "--asteroid-dot" not in page
    assert "class=\"ambient\"" not in page
    assert not re.search(r"\.ambient\s*\{", page), "页面勿留空 ambient 样式"
    assert "button.status-mark" not in page
    assert ".status-mark" not in page
    assert 'id="llm-open"' in page
    assert ".status-dot-btn" in page
    assert ".status-mark::before" not in page
    assert ".status-glyph" not in page
    assert "#llm-open .status-glyph" not in page
    assert "statusPopCanHover" in page, "触控须关掉 hover 预览浮层（JS matchMedia hover）"
    assert 'matchMedia("(hover: hover)")' in page or "matchMedia('(hover: hover)')" in page


def test_plan_a_module_light_glass():
    page = _page()
    mod_css = _css_block(page, ".module")
    assert "var(--glass-l1-bg)" in mod_css, "大模块须用 L1 内容玻璃"
    assert "blur(var(--glass-l1-blur))" in mod_css, "大模块须带 L1 模糊"


def test_plan_a_reduced_motion_and_transparency():
    page = _page()
    assert "@media (prefers-reduced-motion: reduce)" in page
    assert "@media (prefers-reduced-transparency: reduce)" in page
    assert ".glass, .module, .asteroid-card, .status-pop" in page, "减少透明须玻璃档与状态浮层一起回退实色"
    # 主回退块里关 blur
    idx = page.index(".glass, .module, .asteroid-card, .status-pop")
    chunk = page[idx : idx + 220]
    assert "backdrop-filter: none" in chunk
    rt_tail = page[idx:]
    for cls in (".mode-thumb", ".asteroid-empty-strip", ".btn-ghost.asteroid-collapsed-toggle", ".asteroid-sleeve-channel"):
        assert cls in rt_tail, f"减少透明须覆盖 {cls}"
    assert "transition: none !important" in page


def test_assets_popover_width_and_nowrap_rules():
    """顶栏资产弹层宽 376px 紧凑双行卡，严禁负号与金额折行。"""
    page = _page()
    assert _root_var(page, "--assets-pop-w") == "376px"
    assert _root_var(page, "--assets-pop-radius") == "20px"
    assert 'class="status-pop assets-pop"' in page
    assert 'id="chrome-assets-pop"' in page
    assert 'id="chrome-assets-rows"' in page
    assert "assets-pop-head" in page
    assert "只读摘要 · 不能开主网，不能下单。" in page

    pop_css = re.search(
        r"\.status-pop\.assets-pop,\s*#chrome-assets-pop\s*\{([^}]*)\}",
        page,
        re.S,
    )
    assert pop_css, "缺少 #chrome-assets-pop 宽度规则"
    body = pop_css.group(1)
    assert "min(var(--assets-pop-w), calc(100vw - 24px))" in body
    assert "min(320px, calc(100vw - 24px))" in body
    assert "border-radius: var(--assets-pop-radius)" in body

    nowrap_css = re.search(
        r"#chrome-assets-pop\s+\.assets-row-equity,\s*#chrome-assets-pop\s+\.assets-row-pnl,\s*#chrome-assets-pop\s+\.assets-foot-total\s*\{([^}]*)\}",
        page,
        re.S,
    )
    assert nowrap_css, "缺少资产金额防折行规则"
    nw = nowrap_css.group(1)
    assert "font-variant-numeric: tabular-nums" in nw
    assert "white-space: nowrap" in nw
    assert "word-break: keep-all" in nw
    assert "flex-shrink: 0" in nw

    fn = page.split("function paintChromeAssets(", 1)[1].split("function jumpToAsteroidSleeve(", 1)[0]
    for token in (
        "assets-row assets-pop-row",
        "assets-row-top",
        "assets-row-bot",
        "assets-row-name-wrap",
        "assets-row-channel",
        "assets-row-equity",
        "assets-row-sim",
        "assets-row-pnl",
        "assets-sum assets-pop-foot",
        "assets-foot-total",
        "分账合计 · 仅展示，不是交易数字",
    ):
        assert token in fn
