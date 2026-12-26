import json
import re
from pathlib import Path

import httpx

from pulsar.config import Settings
from pulsar.llm import chat_completions_url, resolve_llm
from pulsar.llm_config import _candidate_urls, _normalize_base, llm_form, model_choices, save_llm
from pulsar.runtime import build_runtime

SECRET = "sk-local-only-9999"


def test_llm_sheet_saves_on_this_computer_and_hides_the_key(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="auto",
        pulsar_llm_api_key="",
        pulsar_deepseek_api_key="",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    assert rt.llm_form()["configured"] is False
    missing = rt.save_llm({"provider": "deepseek", "api_key": ""})
    assert missing["reason"] == "missing_key"
    saved = rt.save_llm(
        {
            "provider": "deepseek",
            "api_key": SECRET,
            "base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-chat",
        }
    )
    blob = json.dumps(saved)
    assert SECRET not in blob
    assert saved["llm"]["configured"] is True
    assert saved["llm"]["provider"] == "deepseek"
    assert saved["llm"]["key_hint"].endswith("9999")
    kept = rt.save_llm({"provider": "deepseek", "api_key": "", "model": "deepseek-reasoner"})
    assert SECRET not in json.dumps(kept)
    endpoint = resolve_llm(rt.settings)
    assert endpoint is not None
    assert endpoint.api_key == SECRET
    assert endpoint.model == "deepseek-reasoner"
    stored = json.loads((tmp_path / "llm.local.json").read_text())
    assert stored["api_key"] == SECRET
    again = build_runtime(
        Settings(
            pulsar_db_path=tmp_path / "p.db",
            pulsar_data_dir=tmp_path,
            pulsar_chat_backend="rules",
            pulsar_llm_api_key="",
            pulsar_deepseek_api_key="",
        ),
        db_path=tmp_path / "p.db",
    )
    reloaded = resolve_llm(again.settings)
    assert reloaded is not None
    assert reloaded.api_key == SECRET
    local = again.save_llm({"provider": "rules"})
    assert local["llm"]["configured"] is False
    assert local["llm"]["provider"] == "rules"
    assert resolve_llm(again.settings) is None
    assert SECRET not in json.dumps(local)


def test_compatible_label_names_the_slot_not_deepseek(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_api_key="",
        pulsar_deepseek_api_key="",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    saved = rt.save_llm(
        {
            "provider": "compatible",
            "api_key": SECRET,
            "base_url": "https://api.cursor.com",
            "model": "composer-2",
        }
    )
    assert saved["llm"]["label"] == "兼容接口 · composer-2"
    assert "DeepSeek" not in saved["llm"]["label"]
    assert saved["llm"]["base_url"] == "https://api.cursor.com"


def test_model_list_comes_from_the_provider_and_hides_the_key(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_chat_backend="auto")
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    seen = {}

    class Resp:
        status_code = 200

        def json(self):
            return {"items": [{"id": "composer-2", "displayName": "Composer 2"}]}

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen["url"] = url
        seen["auth"] = headers.get("Authorization") if headers else ""
        return Resp()

    monkeypatch.setattr(httpx, "get", fake_get)
    listed = rt.list_models(
        {"provider": "compatible", "api_key": SECRET, "base_url": "https://api.cursor.com"}
    )
    assert listed["ok"] is True
    assert listed["models"] == [{"id": "composer-2", "label": "Composer 2"}]
    assert SECRET not in json.dumps(listed)
    assert SECRET not in seen["url"]
    assert seen["url"] == "https://api.cursor.com/v1/models"
    assert listed["chat"] is False
    assert model_choices({"data": [{"id": "grok-3"}, {"id": "grok-4"}]})[0]["id"] == "grok-3"


def test_model_list_falls_back_when_the_typed_host_rejects_the_key(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_chat_backend="auto")
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    seen = []

    class Resp:
        def __init__(self, status, payload):
            self.status_code = status
            self.payload = payload

        def json(self):
            return self.payload

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen.append(url)
        if "api.cursor.com" in url and url.endswith("/v1/models"):
            return Resp(200, {"items": [{"id": "grok-4.6", "displayName": "Grok 4.6"}]})
        return Resp(400, {"error": "Incorrect API key"})

    monkeypatch.setattr(httpx, "get", fake_get)
    listed = rt.list_models(
        {"provider": "compatible", "api_key": "grok_test_key", "base_url": "https://api.x.ai/v1"}
    )
    assert listed["ok"] is True
    assert listed["base_url"] == "https://api.cursor.com"
    assert listed["models"][0]["id"] == "grok-4.6"
    assert "grok_test_key" not in json.dumps(listed)
    assert any("api.x.ai" in url for url in seen)


def test_cursor_host_is_listed_but_pulse_stays_on_local_rules(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_api_key="",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    saved = rt.save_llm(
        {
            "provider": "compatible",
            "api_key": SECRET,
            "base_url": "https://api.cursor.com",
            "model": "grok-4.6",
        }
    )
    assert saved["llm"]["configured"] is True
    assert saved["llm"]["chat"] is False
    chat = rt.handle_chat("你好")
    assert chat["model"] == "rules"
    assert "对话接口" in chat["reply"]
    assert "模型没连上" not in chat["reply"]
    assert chat_completions_url("https://api.cursor.com") == "https://api.cursor.com/v1/chat/completions"
    assert chat_completions_url("https://api.deepseek.com/v1") == "https://api.deepseek.com/v1/chat/completions"


def test_saving_a_key_writes_env_even_before_a_model_is_picked(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_api_key="",
    )
    env = tmp_path / ".env"
    env.write_text("PULSAR_LLM_API_KEY=\nPULSAR_LLM_PROVIDER=auto\nPULSAR_LLM_BASE_URL=\nPULSAR_LLM_MODEL=\n")
    saved = save_llm(
        settings,
        {"provider": "compatible", "api_key": SECRET, "base_url": "https://relay.example/v1"},
        env_path=env,
    )
    blob = env.read_text()
    assert SECRET in blob
    assert "PULSAR_LLM_PROVIDER=compatible" in blob
    assert "https://relay.example/v1" in blob
    assert saved["ok"] is True
    assert saved["reason"] == "missing_model"
    assert saved["llm"]["configured"] is False
    assert SECRET not in json.dumps(saved)


def test_gemini_bare_domain_normalizes_and_strips_models_prefix_without_leaking_key(
    tmp_path: Path, monkeypatch
):
    gemini_base = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_chat = gemini_base + "/chat/completions"
    assert chat_completions_url("https://generativelanguage.googleapis.com") == gemini_chat
    assert chat_completions_url("https://generativelanguage.googleapis.com/") == gemini_chat
    assert chat_completions_url("https://generativelanguage.googleapis.com/v1") == gemini_chat
    assert chat_completions_url("https://generativelanguage.googleapis.com/v1beta") == gemini_chat
    assert chat_completions_url(gemini_base) == gemini_chat
    assert chat_completions_url(gemini_chat) == gemini_chat
    assert chat_completions_url("https://proxy.example/v1beta") == "https://proxy.example/v1beta/chat/completions"
    assert chat_completions_url("https://proxy.example/openai") == "https://proxy.example/openai/chat/completions"
    assert (
        chat_completions_url("https://proxy.example/v1beta/openai")
        == "https://proxy.example/v1beta/openai/chat/completions"
    )

    assert _normalize_base("https://generativelanguage.googleapis.com") == gemini_base
    assert _normalize_base("https://generativelanguage.googleapis.com/") == gemini_base
    assert _normalize_base("https://generativelanguage.googleapis.com/v1") == gemini_base
    assert _normalize_base("https://generativelanguage.googleapis.com/v1beta") == gemini_base
    assert _normalize_base("https://generativelanguage.googleapis.com/v1beta/models") == gemini_base
    assert _candidate_urls("https://generativelanguage.googleapis.com") == [gemini_base + "/models"]
    assert _candidate_urls(gemini_base) == [gemini_base + "/models"]
    assert _candidate_urls("https://relay.example/openai") == ["https://relay.example/openai/models"]

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="auto",
        pulsar_llm_api_key="",
        pulsar_deepseek_api_key="",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    seen: list[str] = []

    class Resp:
        status_code = 200

        def json(self):
            return {
                "data": [
                    {"id": "models/gemini-2.5-flash"},
                    {"id": "models/gemini-2.5-pro", "displayName": "Gemini 2.5 Pro"},
                ]
            }

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen.append(url)
        return Resp()

    monkeypatch.setattr(httpx, "get", fake_get)
    listed = rt.list_models(
        {
            "provider": "gemini",
            "api_key": SECRET,
            "base_url": "https://generativelanguage.googleapis.com",
        }
    )
    assert seen == [gemini_base + "/models"]
    assert listed["ok"] is True
    assert listed["base_url"] == gemini_base
    assert listed["chat"] is True
    assert listed["models"] == [
        {"id": "gemini-2.5-flash", "label": "gemini-2.5-flash"},
        {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
    ]
    assert SECRET not in json.dumps(listed)

    seen.clear()
    compat_listed = rt.list_models(
        {
            "provider": "compatible",
            "api_key": SECRET,
            "base_url": "https://generativelanguage.googleapis.com",
        }
    )
    assert seen == [gemini_base + "/models"]
    assert compat_listed["ok"] is True
    assert compat_listed["base_url"] == gemini_base

    env = tmp_path / ".env"
    env.write_text("PULSAR_LLM_API_KEY=\nPULSAR_LLM_PROVIDER=auto\nPULSAR_LLM_BASE_URL=\nPULSAR_LLM_MODEL=\n")
    pending = save_llm(
        rt.settings,
        {"provider": "gemini", "api_key": SECRET},
        env_path=env,
    )
    assert pending["ok"] is True
    assert pending["reason"] == "missing_model"
    assert pending["llm"]["base_url"] == gemini_base
    assert SECRET not in json.dumps(pending)

    saved = save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": "",
            "base_url": "https://generativelanguage.googleapis.com",
            "model": "gemini-2.5-flash",
        },
        env_path=env,
    )
    assert saved["ok"] is True
    assert saved["llm"]["configured"] is True
    assert saved["llm"]["chat"] is True
    assert saved["llm"]["provider"] == "gemini"
    assert saved["llm"]["base_url"] == gemini_base
    assert saved["llm"]["label"] == "Gemini · gemini-2.5-flash"
    assert saved["llm"]["key_hint"].endswith("9999")
    assert SECRET not in json.dumps(saved)
    assert SECRET not in json.dumps(rt.llm_form())
    env_text = env.read_text()
    assert "PULSAR_LLM_PROVIDER=gemini" in env_text
    assert f"PULSAR_LLM_BASE_URL={gemini_base}" in env_text
    assert "PULSAR_LLM_MODEL=gemini-2.5-flash" in env_text

    endpoint = resolve_llm(rt.settings)
    assert endpoint is not None
    assert endpoint.provider == "gemini"
    assert endpoint.base_url == gemini_base
    assert endpoint.label == "Gemini · gemini-2.5-flash"
    assert endpoint.api_key == SECRET

    direct = resolve_llm(
        Settings(
            pulsar_llm_provider="gemini",
            pulsar_llm_api_key=SECRET,
            pulsar_llm_model="gemini-2.5-flash",
        )
    )
    assert direct is not None
    assert direct.provider == "gemini"
    assert direct.base_url == gemini_base
    assert direct.label == "Gemini · gemini-2.5-flash"


def test_openrouter_provider_list_save_and_resolve(tmp_path: Path, monkeypatch):
    openrouter_base = "https://openrouter.ai/api/v1"
    assert chat_completions_url(openrouter_base) == openrouter_base + "/chat/completions"
    assert _candidate_urls(openrouter_base) == [openrouter_base + "/models"]

    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="auto",
        pulsar_llm_api_key="",
        pulsar_deepseek_api_key="",
    )
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    seen: list[str] = []

    class Resp:
        status_code = 200

        def json(self):
            return {
                "data": [
                    {"id": "openai/gpt-4o-mini", "name": "OpenAI: GPT-4o mini"},
                    {"id": "anthropic/claude-3.5-sonnet"},
                ]
            }

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen.append(url)
        return Resp()

    monkeypatch.setattr(httpx, "get", fake_get)
    listed = rt.list_models({"provider": "openrouter", "api_key": SECRET, "base_url": ""})
    assert seen == [openrouter_base + "/models"]
    assert listed["ok"] is True
    assert listed["base_url"] == openrouter_base
    assert listed["chat"] is True
    assert listed["models"][0] == {"id": "openai/gpt-4o-mini", "label": "OpenAI: GPT-4o mini"}
    assert SECRET not in json.dumps(listed)

    env = tmp_path / ".env"
    env.write_text("PULSAR_LLM_API_KEY=\nPULSAR_LLM_PROVIDER=auto\nPULSAR_LLM_BASE_URL=\nPULSAR_LLM_MODEL=\n")
    saved = save_llm(
        rt.settings,
        {"provider": "openrouter", "api_key": SECRET, "model": "openai/gpt-4o-mini"},
        env_path=env,
    )
    assert saved["ok"] is True
    assert saved["llm"]["configured"] is True
    assert saved["llm"]["chat"] is True
    assert saved["llm"]["provider"] == "openrouter"
    assert saved["llm"]["base_url"] == openrouter_base
    assert saved["llm"]["label"] == "OpenRouter · openai/gpt-4o-mini"
    assert SECRET not in json.dumps(saved)
    assert "PULSAR_LLM_PROVIDER=openrouter" in env.read_text()
    assert f"PULSAR_LLM_BASE_URL={openrouter_base}" in env.read_text()

    direct = resolve_llm(
        Settings(
            pulsar_llm_provider="openrouter",
            pulsar_llm_api_key=SECRET,
            pulsar_llm_model="anthropic/claude-3.5-sonnet",
        )
    )
    assert direct is not None
    assert direct.provider == "openrouter"
    assert direct.base_url == openrouter_base
    assert direct.label == "OpenRouter · anthropic/claude-3.5-sonnet"


def test_compatible_non_grok_key_does_not_fallback_to_cursor(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_chat_backend="auto")
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)
    seen: list[str] = []

    class Resp:
        def __init__(self, status: int):
            self.status_code = status

        def json(self):
            return {"error": "denied"}

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen.append(url)
        return Resp(402)

    monkeypatch.setattr(httpx, "get", fake_get)
    rejected = rt.list_models(
        {
            "provider": "compatible",
            "api_key": "sk-regular-key",
            "base_url": "https://relay.example/v1",
        }
    )
    assert rejected["ok"] is False
    assert rejected["reason"] == "rejected"
    assert rejected["status"] == 402
    assert seen == ["https://relay.example/v1/models"]
    assert all("cursor.com" not in url for url in seen)

    seen.clear()
    missing = rt.list_models({"provider": "compatible", "api_key": "sk-regular-key", "base_url": ""})
    assert missing == {"ok": False, "reason": "missing_base", "models": []}
    assert seen == []


def test_list_models_keeps_auth_or_quota_status_when_fallback_path_404s(tmp_path: Path, monkeypatch):
    settings = Settings(pulsar_db_path=tmp_path / "p.db", pulsar_data_dir=tmp_path, pulsar_chat_backend="auto")
    rt = build_runtime(settings, db_path=settings.pulsar_db_path)

    class Resp:
        def __init__(self, status: int):
            self.status_code = status

        def json(self):
            return {"error": f"http_{self.status_code}"}

    for first_status in (401, 402, 403):
        seen: list[str] = []

        def fake_get(url, headers=None, timeout=None, auth=None, code=first_status):
            seen.append(url)
            if url.endswith("/v1/models"):
                return Resp(code)
            return Resp(404)

        monkeypatch.setattr(httpx, "get", fake_get)
        res = rt.list_models(
            {
                "provider": "compatible",
                "api_key": "sk-regular-key",
                "base_url": "https://relay.example",
            }
        )
        assert seen == ["https://relay.example/v1/models", "https://relay.example/models"]
        assert res["ok"] is False
        assert res["reason"] == "rejected"
        assert res["status"] == first_status
        assert res["url"] == "https://relay.example/v1/models"


def test_llm_form_uses_provider_default_base_when_only_provider_is_configured(tmp_path: Path):
    gemini_settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="gemini",
        pulsar_llm_api_key="",
        pulsar_llm_model="",
    )
    gemini_form = llm_form(gemini_settings)
    assert gemini_form["configured"] is False
    assert gemini_form["provider"] == "gemini"
    assert gemini_form["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai"

    openrouter_settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="auto",
        pulsar_llm_provider="openrouter",
        pulsar_llm_api_key="",
        pulsar_llm_model="",
    )
    openrouter_form = llm_form(openrouter_settings)
    assert openrouter_form["configured"] is False
    assert openrouter_form["provider"] == "openrouter"
    assert openrouter_form["base_url"] == "https://openrouter.ai/api/v1"


def test_llm_dialog_and_tool_zh_static_contracts():
    html = Path("src/pulsar/api/static/index.html").read_text(encoding="utf-8")

    select_match = re.search(
        r'<select id="llm-provider">(.*?)</select>',
        html,
        flags=re.DOTALL,
    )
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

    assert 'id="llm-base" type="url" autocomplete="off" spellcheck="false" placeholder="https://api.x.ai/v1"' in html
    assert '<p id="llm-note" role="status" aria-live="polite"></p>' in html

    assert 'llmBase.value = preset.base_url ? preset.base_url : "";' in html

    fetch_start = html.index('document.getElementById("llm-fetch").addEventListener("click"')
    fetch_end = html.index('document.getElementById("llm-save").addEventListener("click"', fetch_start)
    fetch_block = html[fetch_start:fetch_end]
    assert "try {" in fetch_block
    assert "catch (err)" in fetch_block
    assert "先填一把钥匙。" in fetch_block
    assert "先填接口地址。" in fetch_block
    assert "网络不可达，请检查网络或代理设置。" in fetch_block
    assert '钥匙无效或权限不足（HTTP " + code + "），请检查 API Key。' in fetch_block
    assert "该接口余额或额度不足（HTTP 402），请充值或换一把钥匙。" in fetch_block
    assert (
        "接口地址缺少路径后缀（HTTP 404），例如 Gemini 填 https://generativelanguage.googleapis.com/v1beta/openai，Grok 填 https://api.x.ai/v1。"
        in fetch_block
    )
    assert '接口拒绝了读取模型请求（HTTP " + code + "），请核对接口地址或稍后再试。' in fetch_block
    assert "没有读到可选模型。" in fetch_block

    tool_start = html.index("const TOOL_ZH = {")
    tool_end = html.index("const htmlEl = document.documentElement;", tool_start)
    tool_block = html[tool_start:tool_end]
    assert 'propose_sandbox_reset: "报备重置模拟账"' in tool_block
    assert 'grant_sandbox_reset: "准许重置模拟账"' in tool_block
