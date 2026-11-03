import json
from pathlib import Path

import httpx

from pulsar.config import Settings
from pulsar.llm import chat_completions_url, resolve_llm
from pulsar.llm_config import model_choices, save_llm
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
