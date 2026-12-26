"""多模型选择、任务分流与 Token 用量展示的前端契约与端到端 API 测试。"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import GROK_BASE_URL
from pulsar.runtime import build_runtime

KEY_GEMINI = "AIza-ui-gemini-secret-9001"
KEY_GROK = "xai-ui-grok-secret-9002"
KEY_DEEPSEEK = "sk-ui-deepseek-secret-9003"
ALL_SECRETS = (KEY_GEMINI, KEY_GROK, KEY_DEEPSEEK)


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="auto",
        pulsar_llm_api_key="",
        pulsar_llm_model="",
        pulsar_llm_base_url=GROK_BASE_URL,
        pulsar_deepseek_api_key="",
        pulsar_deepseek_model="",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        ibkr_enabled=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _assert_no_secrets(payload: Any) -> None:
    blob = json.dumps(payload, ensure_ascii=False, default=str)
    for secret in ALL_SECRETS:
        assert secret not in blob


def test_multi_model_ui_dom_and_copy_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) .composer-chrome 顶排唯一保留 #pulse-model，不加额外按钮
    chrome_block = html.split('<div class="composer-chrome">', 1)[1].split("</div>", 1)[0]
    assert 'id="pulse-model"' in chrome_block
    assert "<button" not in chrome_block

    # 2) #llm-dialog 三段式外壳与全部既有 + 新增 DOM ID
    dialog_start = html.index('<div class="dialog-root" id="llm-dialog"')
    dialog_end = html.index('<div class="dialog-root" id="kill-dialog"', dialog_start)
    dialog_html = html[dialog_start:dialog_end]

    for expected_id in (
        'id="llm-dialog"',
        'id="llm-title"',
        'id="llm-profiles-bar"',
        'id="llm-profile-clear"',
        'id="llm-config-section"',
        'id="llm-provider"',
        'id="llm-base"',
        'id="llm-model"',
        'id="llm-key"',
        'id="llm-fetch"',
        'id="llm-models-picker"',
        'id="llm-model-search"',
        'id="llm-models-count"',
        'id="llm-models-list"',
        'id="llm-models-empty"',
        'id="llm-routing-section"',
        'id="llm-routing-state"',
        'id="llm-route-fast"',
        'id="llm-route-reasoning"',
        'id="llm-route-auto"',
        'id="llm-usage-section"',
        'id="llm-usage-7d"',
        'id="llm-usage-all"',
        'id="llm-usage-summary"',
        'id="llm-usage-list"',
        'id="llm-usage-empty"',
        'id="llm-note"',
        'id="llm-cancel"',
        'id="llm-save"',
    ):
        assert expected_id in dialog_html

    for expected_class in (
        'class="llm-dialog-head"',
        'class="llm-dialog-body"',
        'class="llm-dialog-foot"',
        'class="llm-section llm-profiles-section"',
        'class="llm-profile-chip"',
        'class="llm-profile-dot"',
        'class="llm-models-count"',
        'class="llm-models-list"',
        'class="llm-models-empty"',
        'class="llm-section llm-routing"',
        'class="llm-routing-state"',
        'class="llm-usage-range"',
        'class="llm-usage-summary"',
        'class="llm-usage-list"',
        'class="llm-usage-empty"',
    ):
        assert expected_class in dialog_html

    # 3) #llm-provider 保持精确 6 项顺序
    select_match = re.search(r'<select id="llm-provider">(.*?)</select>', dialog_html, flags=re.DOTALL)
    assert select_match is not None
    options = re.findall(r'<option value="([^"]+)">([^<]+)</option>', select_match.group(1))
    assert options == [
        ("grok", "Grok"),
        ("deepseek", "DeepSeek"),
        ("gemini", "Gemini"),
        ("openrouter", "OpenRouter"),
        ("compatible", "兼容接口"),
        ("rules", "本地规则"),
    ]

    # 4) 分区 1：5 枚底座胶囊，颜色 + aria-label 文字双写
    chips = re.findall(r'data-provider="([^"]+)"[^>]*data-configured="false"[^>]*aria-pressed="false"[^>]*aria-label="([^"]+)"', dialog_html)
    assert [p for p, _ in chips] == ["grok", "deepseek", "gemini", "openrouter", "compatible"]
    assert all("未配置" in label for _, label in chips)

    # 5) 分区 3：默认收起（不带 open）+ data-auto="true" + 复选框默认勾选
    routing_tag = re.search(r'<details[^>]*id="llm-routing-section"[^>]*>', dialog_html)
    assert routing_tag is not None
    assert " open" not in routing_tag.group(0)
    assert 'data-auto="true"' in routing_tag.group(0)
    assert '<input type="checkbox" id="llm-route-auto" checked />' in dialog_html

    # 6) 简体中文锁定文案与禁用黑话检查
    for copy in (
        "管理多底座钥匙、任务分流与本机调用量；钥匙只留在本机，不会打开主网。",
        "已保存底座",
        "清除钥匙",
        "搜索模型名…",
        "已加入脉冲 0 个",
        "没有找到匹配的模型。",
        "任务分流与子代理模型",
        "自动分流",
        "轻量 / 后台模型",
        "上下文整理、网页抓取与页面核验",
        "深度推理模型",
        "深度投研核查与审阅审计",
        "跟随当前模型",
        "脉冲按任务难易自动分配子代理模型",
        "Token 用量",
        "近 7 天",
        "累计",
        "还没有模型调用记录。",
        "仅记录本机模型调用统计，不涉及主网或真实资金。",
    ):
        assert copy in dialog_html

    for forbidden in ("过门", "真宇宙", "风控"):
        assert forbidden not in dialog_html


def test_multi_model_ui_css_and_accessibility_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) #pulse-model 样式与隐藏原生箭头规则保留，桌面 max-width 放宽至 240px
    model_block = html[html.index("#pulse-model {") : html.index("#pulse-model:hover")]
    assert "max-width: 240px;" in model_block
    assert "-webkit-appearance: none;" in model_block
    assert "appearance: none;" in model_block
    assert "height: var(--hit);" in model_block
    assert "line-height: calc(var(--hit) - 2px);" in model_block
    assert "#pulse-model::picker-icon { display: none; }" in html
    assert "#pulse-model::-ms-expand { display: none; }" in html

    # 2) #llm-dialog 限高滚动、贴缘 2px 细滑条与 180px 模型清单限高
    assert "max-width: 544px;" in html
    assert "max-height: min(88dvh, calc(100dvh - 24px));" in html
    assert ".llm-dialog-body::-webkit-scrollbar-thumb," in html
    assert ".llm-models-list::-webkit-scrollbar-thumb," in html
    assert ".llm-usage-list::-webkit-scrollbar-thumb {" in html
    models_list_css = html[html.index(".llm-models-list {") : html.index(".llm-model-option {")]
    assert "max-height: 180px;" in models_list_css
    assert "overflow-y: auto;" in models_list_css

    # 3) 44px 触控热区扩展与 tabular-nums 防折行
    assert ".llm-profile-chip::after {" in html
    assert "#llm-profile-clear::after {" in html
    assert ".llm-range-btn::after {" in html
    usage_num_css = html[html.index(".llm-usage-num {") : html.index("#llm-dialog .dialog .llm-usage-empty")]
    assert "font-variant-numeric: tabular-nums;" in usage_num_css
    assert "white-space: nowrap;" in usage_num_css

    # 4) <=600px 单列响应、prefers-reduced-motion 与 prefers-reduced-transparency 回退
    narrow_start = html.index("@media (max-width: 600px)")
    rm_start = html.index("@media (prefers-reduced-motion: reduce)", narrow_start)
    rt_start = html.index("@media (prefers-reduced-transparency: reduce)", rm_start)
    narrow_block = html[narrow_start:rm_start]
    assert ".llm-config-grid," in narrow_block
    assert ".llm-routing-grid {" in narrow_block
    assert "grid-template-columns: minmax(0, 1fr);" in narrow_block

    rm_block = html[rm_start:rt_start]
    assert ".llm-dialog-body {" in rm_block
    assert "scroll-behavior: auto;" in rm_block

    rt_block = html[rt_start : html.index("</style>", rt_start)]
    for token in (
        ".llm-section,",
        "#llm-models-picker,",
        ".llm-profile-chip,",
        ".llm-usage-summary,",
        ".llm-usage-range,",
        "background: var(--color-surface);",
    ):
        assert token in rt_block


def test_multi_model_ui_js_wiring_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    # 1) #pulse-model 分组渲染、__manage__ 拦截与不泄露到会话/聊天请求
    for token in (
        'const LLM_MANAGE_VALUE = "__manage__";',
        '<optgroup label="${esc(group.label)}">',
        '<option value="rules">本地规则</option>',
        '管理模型与钥匙…',
        "if (model === LLM_MANAGE_VALUE)",
        "sel.value = lastPulseModelVal || \"rules\";",
        "openLlm();",
        "function pulseSelectedModelValue()",
        "｜分流：",
        "；换模型不会打开主网",
        "；偏紧时自动整理较早细节，换模型不会打开主网",
    ):
        assert token in html

    # 2) 四大后端接口前端接线 + 两步确认清除
    for api_wire in (
        'API + "/v1/llm/active"',
        'method: "PUT"',
        'API + "/v1/llm/routing"',
        'API + "/v1/llm/profiles/" + encodeURIComponent(provider)',
        'method: "DELETE"',
        'API + "/v1/llm/usage?days=7"',
    ):
        assert api_wire in html

    for interaction_token in (
        'llmProfileClear.getAttribute("data-confirm") !== "true"',
        'llmProfileClear.textContent = "确认清除？"',
        "已清除 \" + providerLabel + \" 的本机钥匙。",
        "已保存尾号 \" + tail + \"，留空沿用",
        "填入 API Key，仅留在本机",
        "当前默认",
        "已指定分流",
        "已关闭自动分流",
        "已更新任务分流设置。",
        "body.models = selectedModelsPayload(savingProvider, llmModel.value);",
    ):
        assert interaction_token in html

    # 3) #llm-dialog 异步竞态防串写、在途防重锁与任务分流可见兜底
    for race_guard in (
        "let llmOpenSeq = 0;",
        "let llmFetchSeq = 0;",
        "let llmSaving = false;",
        "let llmClearing = false;",
        "let llmUserTouchedProvider = false;",
        "let llmUserTouchedKey = false;",
        "if (seq !== llmOpenSeq || llmDialog.hidden) return;",
        "if (seq !== llmFetchSeq || llmDialog.hidden || llmProvider.value !== provider) return;",
        "if (llmClearing) return;",
        "llmProfileClear.disabled = true;",
        "if (llmSaving) return;",
        "if (llmSaveBtn) llmSaveBtn.disabled = true;",
        "if (llmProvider.value === savingProvider)",
        "[...llmProvider.options].some((o) => o.value === data.provider)",
    ):
        assert race_guard in html
    assert "llmProvider.querySelector(" not in html

    routing_catalog_block = html[
        html.index("function dialogRoutingCatalog(") : html.index("function syncLlmRoutingBadge(")
    ]
    assert "Object.prototype.hasOwnProperty.call(llmSelectedByProvider, prov)" in routing_catalog_block
    assert "if (hasLocalMap)" in routing_catalog_block

    fill_routing_block = html[
        html.index("function fillRoutingSelect(") : html.index("function paintLlmRouting(")
    ]
    assert "if (trimmed && !valid.has(trimmed))" in fill_routing_block
    assert '<optgroup label="当前分流">' in fill_routing_block


def test_multi_model_end_to_end_api_contracts_no_key_leak(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    # 1) 初始空态：GET /v1/llm、GET /v1/overview、GET /v1/llm/usage?days=7
    init_llm = client.get("/v1/llm")
    assert init_llm.status_code == 200
    init_body = init_llm.json()
    _assert_no_secrets(init_body)
    assert init_body["active_ref"] == "rules"
    assert init_body["catalog"] == []
    assert init_body["routing"] == {"fast": "", "reasoning": "", "auto_subagent": True}
    assert set(init_body["profiles"].keys()) == {"grok", "deepseek", "gemini", "openrouter", "compatible"}

    init_usage = client.get("/v1/llm/usage", params={"days": 7})
    assert init_usage.status_code == 200
    usage_empty = init_usage.json()
    assert usage_empty["ok"] is True
    assert usage_empty["calls"] == 0
    assert usage_empty["by_model"] == []
    assert usage_empty["all_time"]["calls"] == 0

    # 2) 保存 Gemini（多模型清单）与 Grok（activate=False 互不覆盖）
    save_gem = client.put(
        "/v1/llm",
        json={
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": [
                {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
                {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
            ],
        },
    )
    assert save_gem.status_code == 200
    _assert_no_secrets(save_gem.json())
    assert save_gem.json()["llm"]["active_ref"] == "gemini:gemini-2.5-pro"

    save_grok = client.put(
        "/v1/llm",
        json={
            "provider": "grok",
            "api_key": KEY_GROK,
            "model": "grok-4",
            "models": ["grok-4", "grok-3-mini"],
            "activate": False,
        },
    )
    assert save_grok.status_code == 200
    _assert_no_secrets(save_grok.json())
    assert save_grok.json()["llm"]["active_ref"] == "gemini:gemini-2.5-pro"

    # 3) 校验 GET /v1/overview 与 GET /v1/llm 返回 catalog 分组字段与 key_hint
    form_resp = client.get("/v1/llm")
    assert form_resp.status_code == 200
    form = form_resp.json()
    _assert_no_secrets(form)
    assert form["profiles"]["gemini"]["configured"] is True
    assert form["profiles"]["gemini"]["key_hint"] == "已保存 · 9001"
    assert form["profiles"]["grok"]["configured"] is True
    assert form["profiles"]["grok"]["key_hint"] == "已保存 · 9002"
    assert form["profiles"]["deepseek"]["configured"] is False
    assert [item["ref"] for item in form["catalog"]] == [
        "grok:grok-4",
        "grok:grok-3-mini",
        "gemini:gemini-2.5-pro",
        "gemini:gemini-2.5-flash",
    ]

    ov_resp = client.get("/v1/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    _assert_no_secrets(ov)
    assert ov["live_enabled"] is False
    assert ov["llm"]["active_ref"] == "gemini:gemini-2.5-pro"
    assert len(ov["llm"]["catalog"]) == 4

    # 4) PUT /v1/llm/active 切模型：更新当前会话与全局默认，老会话保持原模型
    s_old = client.post("/v1/sessions", json={"title": "旧会话"}).json()["session"]
    s_cur = client.post("/v1/sessions", json={"title": "当前会话"}).json()["session"]
    assert s_old["model"] == "gemini:gemini-2.5-pro"

    sw = client.put("/v1/llm/active", json={"ref": "grok:grok-4", "session_id": s_cur["id"]})
    assert sw.status_code == 200
    sw_body = sw.json()
    _assert_no_secrets(sw_body)
    assert sw_body["ok"] is True
    assert sw_body["active_ref"] == "grok:grok-4"
    assert sw_body["session"]["model"] == "grok:grok-4"
    assert rt.db.get_chat_session(s_old["id"])["model"] == "gemini:gemini-2.5-pro"

    # 5) PUT /v1/llm/routing 即时保存任务分流
    route_resp = client.put(
        "/v1/llm/routing",
        json={
            "fast": "gemini:gemini-2.5-flash",
            "reasoning": "grok:grok-4",
            "auto_subagent": True,
        },
    )
    assert route_resp.status_code == 200
    route_body = route_resp.json()
    _assert_no_secrets(route_body)
    assert route_body["routing"] == {
        "fast": "gemini:gemini-2.5-flash",
        "reasoning": "grok:grok-4",
        "auto_subagent": True,
    }

    ov_after_route = client.get("/v1/overview").json()
    _assert_no_secrets(ov_after_route)
    assert ov_after_route["llm"]["routing"] == route_body["routing"]

    # 6) GET /v1/llm/usage?days=7 区分近 7 天与累计
    now = datetime.now(timezone.utc)
    for ts, payload in (
        (
            (now - timedelta(days=12)).isoformat(),
            {"provider": "grok", "model": "grok-4", "prompt_tokens": 2000, "completion_tokens": 500, "total_tokens": 2500, "tier": "default"},
        ),
        (
            (now - timedelta(days=1)).isoformat(),
            {"provider": "gemini", "model": "gemini-2.5-flash", "prompt_tokens": 400, "completion_tokens": 100, "total_tokens": 500, "tier": "fast"},
        ),
    ):
        rt.db._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, payload) VALUES (?, 'llm', 'usage', ?)",
            (ts, json.dumps(payload, ensure_ascii=False)),
        )
    rt.db._conn.commit()

    usage_resp = client.get("/v1/llm/usage", params={"days": 7})
    assert usage_resp.status_code == 200
    usage = usage_resp.json()
    _assert_no_secrets(usage)
    assert usage["calls"] == 1
    assert usage["total_tokens"] == 500
    assert usage["by_model"][0]["ref"] == "gemini:gemini-2.5-flash"
    assert usage["by_model"][0]["label"] == "Gemini 2.5 Flash"
    assert usage["all_time"]["calls"] == 2
    assert usage["all_time"]["total_tokens"] == 3000

    # 7) DELETE /v1/llm/profiles/{provider} 清除底座钥匙并自动清理失效分流与回落
    del_gem = client.delete("/v1/llm/profiles/gemini")
    assert del_gem.status_code == 200
    del_gem_body = del_gem.json()
    _assert_no_secrets(del_gem_body)
    assert del_gem_body["deleted"] == "gemini"
    assert del_gem_body["llm"]["profiles"]["gemini"]["configured"] is False
    assert del_gem_body["llm"]["routing"]["fast"] == ""
    assert del_gem_body["llm"]["routing"]["reasoning"] == "grok:grok-4"
    assert del_gem_body["active_ref"] == "grok:grok-4"

    del_grok = client.delete("/v1/llm/profiles/grok")
    assert del_grok.status_code == 200
    del_grok_body = del_grok.json()
    _assert_no_secrets(del_grok_body)
    assert del_grok_body["active_ref"] == "rules"
    assert del_grok_body["llm"]["routing"]["reasoning"] == ""
    assert rt.settings.live_enabled() is False
