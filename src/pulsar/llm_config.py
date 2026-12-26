"""Local model settings. The key stays in data/llm.local.json and is never returned."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from pulsar.config import Settings
from pulsar.llm import (
    GEMINI_BASE_URL,
    GROK_BASE_URL,
    OPENROUTER_BASE_URL,
    _defaulted_base,
    chat_ready,
    normalize_base_url,
    resolve_llm,
)

PROVIDERS = ("grok", "deepseek", "gemini", "openrouter", "compatible", "rules")
PRESETS = {
    "grok": {"label": "Grok", "base_url": GROK_BASE_URL, "model": ""},
    "deepseek": {"label": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "model": ""},
    "gemini": {"label": "Gemini", "base_url": GEMINI_BASE_URL, "model": ""},
    "openrouter": {"label": "OpenRouter", "base_url": OPENROUTER_BASE_URL, "model": ""},
    "compatible": {"label": "兼容接口", "base_url": "", "model": ""},
    "rules": {"label": "本地规则", "base_url": "", "model": ""},
}
LABELS = {name: preset["label"] for name, preset in PRESETS.items()}


def llm_path(settings: Settings) -> Path:
    return Path(settings.pulsar_data_dir) / "llm.local.json"


def read_llm_file(settings: Settings) -> dict[str, Any]:
    path = llm_path(settings)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def apply_llm_file(settings: Settings) -> None:
    data = read_llm_file(settings)
    if data:
        apply_llm_dict(settings, data)


def apply_llm_dict(settings: Settings, data: dict[str, Any]) -> None:
    provider = str(data.get("provider") or "rules").strip().lower()
    key = str(data.get("api_key") or "").strip()
    base = str(data.get("base_url") or "").strip()
    model = str(data.get("model") or "").strip()
    if provider == "rules":
        settings.pulsar_chat_backend = "rules"
        settings.pulsar_llm_provider = "rules"
        if key:
            settings.pulsar_llm_api_key = key
        return
    if provider not in PROVIDERS:
        return
    settings.pulsar_chat_backend = "auto"
    settings.pulsar_llm_provider = provider
    if provider == "deepseek":
        settings.pulsar_deepseek_api_key = key
        settings.pulsar_llm_api_key = ""
        settings.pulsar_deepseek_base_url = _normalize_base(base or PRESETS["deepseek"]["base_url"])
        settings.pulsar_deepseek_model = model
        settings.pulsar_llm_model = ""
        return
    settings.pulsar_llm_api_key = key
    settings.pulsar_deepseek_api_key = ""
    settings.pulsar_deepseek_model = ""
    default_base = PRESETS[provider]["base_url"]
    settings.pulsar_llm_base_url = _normalize_base(base or default_base)
    settings.pulsar_llm_model = model


def _public_label(provider: str, model: str | None) -> str:
    name = LABELS.get(provider, provider or "本地规则")
    text = str(model or "").strip()
    if provider == "rules" or not text:
        return name
    return f"{name} · {text}"


def _strip_models_prefix(value: str) -> str:
    text = value.strip()
    if text.startswith("models/"):
        return text[len("models/") :].strip()
    return text


def model_choices(payload: Any) -> list[dict[str, str]]:
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data") or payload.get("items") or payload.get("models") or []
    if not isinstance(rows, list):
        return []
    seen: set[str] = set()
    choices: list[dict[str, str]] = []
    for row in rows:
        if isinstance(row, str):
            model_id = _strip_models_prefix(row)
            label = model_id
        elif isinstance(row, dict):
            model_id = _strip_models_prefix(str(row.get("id") or ""))
            raw_label = str(row.get("displayName") or row.get("name") or "").strip()
            label = _strip_models_prefix(raw_label) if raw_label else model_id
        else:
            continue
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        choices.append({"id": model_id, "label": label or model_id})
    return choices


def _cursor_host(base: str) -> bool:
    host = (urlparse(base).hostname or "").lower()
    return host == "api.cursor.com" or host.endswith(".cursor.com")


def _chat_supported(base: str) -> bool:
    return not _cursor_host(base)


def _normalize_base(base: str) -> str:
    return normalize_base_url(base)


def _candidate_urls(base: str) -> list[str]:
    root = _normalize_base(base)
    if not root:
        return []
    if root.endswith(("/v1", "/v1beta/openai", "/openai")):
        return [root + "/models"]
    return [root + "/v1/models", root + "/models"]


def _guess_bases(provider: str, key: str, typed: str) -> list[str]:
    bases: list[str] = []
    if typed:
        bases.append(typed)
    else:
        preset_base = PRESETS.get(provider, {}).get("base_url") or ""
        if preset_base:
            bases.append(preset_base)
    if key.startswith("xai-"):
        bases.append(GROK_BASE_URL)
    if key.startswith("grok_"):
        bases.append("https://api.cursor.com")
    out: list[str] = []
    for item in bases:
        if item and item not in out:
            out.append(item)
    return out


def _safe_error(exc: Exception, key: str) -> str:
    text = str(exc)
    if key:
        text = text.replace(key, "")
    return text[:180]


def _fetch_models(url: str, key: str, cursor: bool) -> httpx.Response:
    response = httpx.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=20.0)
    if cursor and response.status_code in (401, 403):
        response = httpx.get(url, auth=(key, ""), timeout=20.0)
    return response


def list_models(settings: Settings, fields: dict[str, Any]) -> dict[str, Any]:
    provider = str(fields.get("provider") or "").strip().lower()
    if provider not in PROVIDERS or provider == "rules":
        return {"ok": False, "reason": "unknown_provider", "models": []}
    stored = read_llm_file(settings)
    same_provider = str(stored.get("provider") or "").strip().lower() == provider
    incoming = fields.get("api_key")
    key = str(incoming).strip() if incoming else ""
    if not key:
        key = str(stored.get("api_key") or "").strip()
    typed = str(fields.get("base_url") or "").strip()
    if not typed and same_provider:
        typed = str(stored.get("base_url") or "").strip()
    if not typed:
        typed = PRESETS.get(provider, {}).get("base_url") or ""
    if not key:
        return {"ok": False, "reason": "missing_key", "models": []}
    bases = _guess_bases(provider, key, typed)
    if not bases:
        return {"ok": False, "reason": "missing_base", "models": []}
    last_status = 0
    last_url = ""
    for base in bases:
        for url in _candidate_urls(base):
            try:
                response = _fetch_models(url, key, _cursor_host(base))
            except httpx.HTTPError as exc:
                return {
                    "ok": False,
                    "reason": "unreachable",
                    "detail": _safe_error(exc, key),
                    "url": url,
                    "models": [],
                }
            status = response.status_code
            if status >= 400:
                if not (status == 404 and last_status in (401, 402, 403)):
                    last_status = status
                    last_url = url
                continue
            try:
                payload = response.json()
            except ValueError:
                if last_status not in (401, 402, 403):
                    last_status = status
                    last_url = url
                continue
            models = model_choices(payload)
            if not models:
                if last_status not in (401, 402, 403):
                    last_status = status
                    last_url = url
                continue
            used = _normalize_base(base)
            return {
                "ok": True,
                "models": models,
                "base_url": used,
                "chat": _chat_supported(used),
            }
    return {
        "ok": False,
        "reason": "rejected",
        "status": last_status,
        "url": last_url,
        "models": [],
    }


def _hint(key: str) -> str:
    text = key.strip()
    if not text:
        return ""
    tail = text[-4:] if len(text) >= 4 else text
    return "已保存 · " + tail


def llm_form(settings: Settings) -> dict[str, Any]:
    stored = read_llm_file(settings)
    backend = (settings.pulsar_chat_backend or "auto").strip().lower()
    endpoint = None if backend == "rules" else resolve_llm(settings)
    provider = "rules" if backend == "rules" else (endpoint.provider if endpoint else (settings.pulsar_llm_provider or "auto"))
    if provider == "deepseek":
        base_url = settings.pulsar_deepseek_base_url
        model = settings.pulsar_deepseek_model
    elif endpoint is not None:
        base_url = endpoint.base_url
        model = endpoint.model
    elif provider in ("gemini", "openrouter"):
        base_url = _defaulted_base(settings.pulsar_llm_base_url, PRESETS[provider]["base_url"])
        model = settings.pulsar_llm_model
    elif provider in ("grok", "compatible"):
        base_url = settings.pulsar_llm_base_url or PRESETS[provider]["base_url"]
        model = settings.pulsar_llm_model
    else:
        base_url = ""
        model = ""
    return {
        "configured": endpoint is not None,
        "chat": bool(endpoint) and chat_ready(endpoint.base_url),
        "provider": provider,
        "model": model or None,
        "base_url": base_url or "",
        "label": _public_label(provider, model if endpoint else ""),
        "key_hint": _hint(str(stored.get("api_key") or "")),
        "providers": [
            {"id": name, "label": preset["label"], "base_url": preset["base_url"], "model": preset["model"]}
            for name, preset in PRESETS.items()
        ],
    }


def _quote_env(value: str) -> str:
    if value == "":
        return ""
    if all(ch.isalnum() or ch in "-_./:@+=" for ch in value):
        return value
    return json.dumps(value)


def env_llm_path() -> Path | None:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None
    path = Path(".env")
    return path if path.is_file() else None


def write_env_llm(path: Path, values: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines = text.splitlines(keepends=True)
    found: set[str] = set()
    out: list[str] = []
    for line in lines:
        raw = line.rstrip("\n")
        if raw.endswith("\r"):
            raw = raw[:-1]
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in raw:
            key = raw.split("=", 1)[0].strip()
            if key in values:
                out.append(f"{key}={_quote_env(values[key])}\n")
                found.add(key)
                continue
        out.append(line if line.endswith("\n") else line + "\n")
    for key, value in values.items():
        if key not in found:
            out.append(f"{key}={_quote_env(value)}\n")
    path.write_text("".join(out), encoding="utf-8")


def _env_values(provider: str, key: str, base: str, model: str) -> dict[str, str]:
    if provider == "rules":
        return {
            "PULSAR_CHAT_BACKEND": "rules",
            "PULSAR_LLM_PROVIDER": "rules",
            "PULSAR_LLM_API_KEY": key,
        }
    if provider == "deepseek":
        return {
            "PULSAR_CHAT_BACKEND": "auto",
            "PULSAR_LLM_PROVIDER": "deepseek",
            "PULSAR_DEEPSEEK_API_KEY": key,
            "PULSAR_DEEPSEEK_BASE_URL": _normalize_base(base or PRESETS["deepseek"]["base_url"]),
            "PULSAR_DEEPSEEK_MODEL": model,
        }
    default_base = PRESETS.get(provider, {}).get("base_url") or ""
    return {
        "PULSAR_CHAT_BACKEND": "auto",
        "PULSAR_LLM_PROVIDER": provider,
        "PULSAR_LLM_API_KEY": key,
        "PULSAR_LLM_BASE_URL": _normalize_base(base or default_base),
        "PULSAR_LLM_MODEL": model,
    }


def save_llm(settings: Settings, fields: dict[str, Any], env_path: Path | None = None) -> dict[str, Any]:
    provider = str(fields.get("provider") or "").strip().lower()
    if provider not in PROVIDERS:
        return {"ok": False, "reason": "unknown_provider"}
    stored = read_llm_file(settings)
    same_provider = str(stored.get("provider") or "").strip().lower() == provider
    incoming = fields.get("api_key")
    key = str(incoming).strip() if incoming is not None else ""
    if not key:
        key = str(stored.get("api_key") or "").strip()
    raw_base = str(fields.get("base_url") or "").strip()
    if not raw_base and same_provider:
        raw_base = str(stored.get("base_url") or "").strip()
    if not raw_base and provider != "rules":
        raw_base = PRESETS.get(provider, {}).get("base_url") or ""
    base = _normalize_base(raw_base) if raw_base else ""
    model = str(fields.get("model") or "").strip()
    if not model and same_provider:
        model = str(stored.get("model") or "").strip()
    if provider != "rules" and not key:
        return {"ok": False, "reason": "missing_key"}
    if provider == "compatible" and not base:
        reason = "missing_base"
    elif provider != "rules" and not model:
        reason = "missing_model"
    else:
        reason = None
    payload = {"provider": provider, "api_key": key, "base_url": base, "model": model}
    path = llm_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    target = env_path if env_path is not None else env_llm_path()
    if target is not None:
        write_env_llm(target, _env_values(provider, key, base, model))
    apply_llm_dict(settings, payload)
    shown = llm_form(settings)
    if reason and not shown["configured"]:
        return {"ok": True, "reason": reason, "llm": shown}
    return {"ok": True, "llm": shown}
