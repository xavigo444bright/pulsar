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
    DEEPSEEK_BASE_URL,
    GEMINI_BASE_URL,
    GROK_BASE_URL,
    OPENROUTER_BASE_URL,
    LlmEndpoint,
    chat_ready,
    defaulted_base_url,
    format_model_ref,
    normalize_base_url,
    parse_model_ref,
    resolve_llm,
    with_model,
)

PROVIDERS = ("grok", "deepseek", "gemini", "openrouter", "compatible", "rules")
NON_RULE_PROVIDERS = ("grok", "deepseek", "gemini", "openrouter", "compatible")
PRESETS = {
    "grok": {"label": "Grok", "base_url": GROK_BASE_URL, "model": ""},
    "deepseek": {"label": "DeepSeek", "base_url": DEEPSEEK_BASE_URL, "model": ""},
    "gemini": {"label": "Gemini", "base_url": GEMINI_BASE_URL, "model": ""},
    "openrouter": {"label": "OpenRouter", "base_url": OPENROUTER_BASE_URL, "model": ""},
    "compatible": {"label": "兼容接口", "base_url": "", "model": ""},
    "rules": {"label": "本地规则", "base_url": "", "model": ""},
}
LABELS = {name: preset["label"] for name, preset in PRESETS.items()}
DEFAULT_ROUTING: dict[str, Any] = {"fast": "", "reasoning": "", "auto_subagent": True}


def llm_path(settings: Settings) -> Path:
    return Path(settings.pulsar_data_dir) / "llm.local.json"


def _strip_models_prefix(value: str) -> str:
    text = value.strip()
    if text.startswith("models/"):
        return text[len("models/") :].strip()
    return text


def _normalize_base(base: str) -> str:
    return normalize_base_url(base)


def _normalize_models(raw_models: Any, ensure_model: str = "") -> list[dict[str, str]]:
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    rows = raw_models if isinstance(raw_models, list) else []
    for row in rows:
        if isinstance(row, str):
            model_id = _strip_models_prefix(row)
            label = model_id
        elif isinstance(row, dict):
            model_id = _strip_models_prefix(str(row.get("id") or ""))
            raw_label = str(row.get("label") or row.get("displayName") or row.get("name") or "").strip()
            label = _strip_models_prefix(raw_label) if raw_label else model_id
        else:
            continue
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        items.append({"id": model_id, "label": label or model_id})
    extra = _strip_models_prefix(str(ensure_model or ""))
    if extra and extra not in seen:
        items.append({"id": extra, "label": extra})
    return items


def _default_base_for(provider: str) -> str:
    return str(PRESETS.get(provider, {}).get("base_url") or "")


def _clean_profile(provider: str, raw: Any) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    key = str(data.get("api_key") or "").strip()
    raw_base = str(data.get("base_url") or "").strip()
    base = _normalize_base(raw_base) if raw_base else _default_base_for(provider)
    model = _strip_models_prefix(str(data.get("model") or "").strip())
    models = _normalize_models(data.get("models"), ensure_model=model)
    source = str(data.get("source") or "byok").strip() or "byok"
    return {
        "api_key": key,
        "base_url": base,
        "model": model,
        "models": models,
        "source": source,
    }


def _first_profile_key(profiles: dict[str, dict[str, Any]]) -> str:
    for prov in NON_RULE_PROVIDERS:
        prof = profiles.get(prov)
        if isinstance(prof, dict):
            key = str(prof.get("api_key") or "").strip()
            if key:
                return key
    return ""


def _build_v2_payload(
    *,
    active_provider: str,
    active_model: str,
    profiles: dict[str, dict[str, Any]],
    routing: dict[str, Any],
    fallback_top_key: str = "",
) -> dict[str, Any]:
    prov = active_provider if active_provider in PROVIDERS else "rules"
    clean_profiles: dict[str, dict[str, Any]] = {}
    for name in NON_RULE_PROVIDERS:
        if name in profiles and isinstance(profiles[name], dict):
            clean_profiles[name] = _clean_profile(name, profiles[name])
    clean_routing = {
        "fast": str(routing.get("fast") or "").strip(),
        "reasoning": str(routing.get("reasoning") or "").strip(),
        "auto_subagent": (
            True if routing.get("auto_subagent") is None else bool(routing.get("auto_subagent"))
        ),
    }
    if prov == "rules":
        model = ""
        base_url = ""
        top_key = str(fallback_top_key or "").strip() or _first_profile_key(clean_profiles)
    else:
        prof = clean_profiles.get(prov) or _clean_profile(prov, {})
        model = _strip_models_prefix(str(active_model or prof.get("model") or "").strip())
        base_url = str(prof.get("base_url") or _default_base_for(prov))
        top_key = str(prof.get("api_key") or "").strip()
    return {
        "version": 2,
        "provider": prov,
        "api_key": top_key,
        "base_url": base_url,
        "model": model,
        "active": {"provider": prov, "model": model},
        "routing": clean_routing,
        "profiles": clean_profiles,
    }


def _normalize_store(raw: dict[str, Any]) -> dict[str, Any]:
    """把 v1 平面配置或 v2 多底座配置统一规整到 v2 内存结构。"""
    if not isinstance(raw, dict) or not raw:
        return _build_v2_payload(
            active_provider="rules",
            active_model="",
            profiles={},
            routing=dict(DEFAULT_ROUTING),
            fallback_top_key="",
        )
    has_v2 = raw.get("version") == 2 or isinstance(raw.get("profiles"), dict) or isinstance(raw.get("active"), dict)
    profiles: dict[str, dict[str, Any]] = {}
    if has_v2:
        raw_profiles = raw.get("profiles") if isinstance(raw.get("profiles"), dict) else {}
        for name, item in raw_profiles.items():
            prov = str(name or "").strip().lower()
            if prov in NON_RULE_PROVIDERS and isinstance(item, dict):
                profiles[prov] = _clean_profile(prov, item)
        active_raw = raw.get("active") if isinstance(raw.get("active"), dict) else {}
        active_prov = str(active_raw.get("provider") or raw.get("provider") or "rules").strip().lower()
        active_model = _strip_models_prefix(str(active_raw.get("model") or raw.get("model") or "").strip())
        if active_prov in NON_RULE_PROVIDERS and active_prov not in profiles:
            top_key = str(raw.get("api_key") or "").strip()
            top_base = str(raw.get("base_url") or "").strip()
            if top_key or active_model or top_base:
                profiles[active_prov] = _clean_profile(
                    active_prov,
                    {"api_key": top_key, "base_url": top_base, "model": active_model},
                )
        raw_routing = raw.get("routing") if isinstance(raw.get("routing"), dict) else {}
        fallback_key = str(raw.get("api_key") or "").strip()
        return _build_v2_payload(
            active_provider=active_prov,
            active_model=active_model,
            profiles=profiles,
            routing=raw_routing,
            fallback_top_key=fallback_key,
        )

    # v1 平面格式自动迁移到 v2
    prov = str(raw.get("provider") or "rules").strip().lower()
    key = str(raw.get("api_key") or "").strip()
    raw_base = str(raw.get("base_url") or "").strip()
    model = _strip_models_prefix(str(raw.get("model") or "").strip())
    if prov in NON_RULE_PROVIDERS and (key or model or raw_base):
        profiles[prov] = _clean_profile(
            prov,
            {"api_key": key, "base_url": raw_base, "model": model, "source": "byok"},
        )
    return _build_v2_payload(
        active_provider=prov if prov in PROVIDERS else "rules",
        active_model="" if prov == "rules" else model,
        profiles=profiles,
        routing=dict(DEFAULT_ROUTING),
        fallback_top_key=key,
    )


def read_llm_file(settings: Settings) -> dict[str, Any]:
    path = llm_path(settings)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict) or not raw:
        return {}
    return _normalize_store(raw)


def _load_store(settings: Settings) -> dict[str, Any]:
    stored = read_llm_file(settings)
    return stored if stored else _normalize_store({})


def _write_store(settings: Settings, store: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize_store(store)
    path = llm_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return normalized


def apply_llm_file(settings: Settings) -> None:
    data = read_llm_file(settings)
    if data:
        apply_llm_dict(settings, data)


def apply_llm_dict(settings: Settings, data: dict[str, Any]) -> None:
    store = _normalize_store(data)
    active = store.get("active") or {}
    provider = str(active.get("provider") or store.get("provider") or "rules").strip().lower()
    profile = (store.get("profiles") or {}).get(provider) or {}
    key = str(profile.get("api_key") or store.get("api_key") or "").strip()
    base = str(profile.get("base_url") or store.get("base_url") or "").strip()
    model = str(active.get("model") or profile.get("model") or store.get("model") or "").strip()
    if provider == "rules":
        settings.pulsar_chat_backend = "rules"
        settings.pulsar_llm_provider = "rules"
        if key:
            settings.pulsar_llm_api_key = key
        else:
            settings.pulsar_llm_api_key = ""
            settings.pulsar_deepseek_api_key = ""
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
    store = _load_store(settings)
    profile = (store.get("profiles") or {}).get(provider) or {}
    incoming = fields.get("api_key")
    key = str(incoming).strip() if incoming else ""
    if not key:
        key = str(profile.get("api_key") or "").strip()
    typed = str(fields.get("base_url") or "").strip()
    if not typed:
        typed = str(profile.get("base_url") or "").strip()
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


def _endpoint_from_profile(
    provider: str,
    profile: dict[str, Any],
    model: str | None = None,
) -> LlmEndpoint | None:
    if provider not in NON_RULE_PROVIDERS:
        return None
    key = str(profile.get("api_key") or "").strip()
    base = _normalize_base(str(profile.get("base_url") or "").strip() or _default_base_for(provider))
    chosen_model = _strip_models_prefix(str(model or profile.get("model") or "").strip())
    if not key or not base or not chosen_model:
        return None
    return LlmEndpoint(
        provider=provider,
        base_url=base,
        api_key=key,
        model=chosen_model,
        label=_public_label(provider, chosen_model),
    )


def _profile_has_model(profile: dict[str, Any], model: str) -> bool:
    target = _strip_models_prefix(model)
    if not target:
        return False
    if _strip_models_prefix(str(profile.get("model") or "")) == target:
        return True
    for row in profile.get("models") or []:
        if isinstance(row, dict) and _strip_models_prefix(str(row.get("id") or "")) == target:
            return True
    return False


def _resolve_provider_model(
    settings: Settings,
    store: dict[str, Any],
    provider: str,
    model: str,
) -> LlmEndpoint | None:
    if provider not in NON_RULE_PROVIDERS:
        return None
    profile = (store.get("profiles") or {}).get(provider)
    if isinstance(profile, dict) and str(profile.get("api_key") or "").strip():
        return _endpoint_from_profile(provider, profile, model or str(profile.get("model") or ""))
    env_ep = resolve_llm(settings)
    if env_ep is not None and env_ep.provider == provider:
        return with_model(env_ep, model or env_ep.model)
    return None


def resolve_llm_ref(settings: Settings, ref: str | None = None) -> LlmEndpoint | None:
    """按稳定标识精准解析目标端点，绝不把 A 底座的模型错发给 B 底座。"""
    raw = str(ref or "").strip()
    if not raw:
        if (settings.pulsar_chat_backend or "auto").strip().lower() == "rules":
            return None
        return resolve_llm(settings)
    prov, model = parse_model_ref(raw)
    if prov == "rules":
        return None
    store = _load_store(settings)
    profiles = store.get("profiles") or {}
    if prov:
        return _resolve_provider_model(settings, store, prov, model)

    # 老会话无前缀模型名：优先匹配当前 active 或任一登记过该模型的已配置底座
    active_prov = str((store.get("active") or {}).get("provider") or "").strip().lower()
    if active_prov in profiles and _profile_has_model(profiles[active_prov], model):
        ep = _endpoint_from_profile(active_prov, profiles[active_prov], model)
        if ep is not None:
            return ep
    for cand in NON_RULE_PROVIDERS:
        prof = profiles.get(cand)
        if isinstance(prof, dict) and _profile_has_model(prof, model):
            ep = _endpoint_from_profile(cand, prof, model)
            if ep is not None:
                return ep
    env_ep = resolve_llm(settings)
    if env_ep is not None:
        return with_model(env_ep, model)
    if active_prov in profiles:
        return _endpoint_from_profile(active_prov, profiles[active_prov], model)
    return None


def get_llm_routing(settings: Settings) -> dict[str, Any]:
    store = _load_store(settings)
    routing = store.get("routing") or {}
    return {
        "fast": str(routing.get("fast") or "").strip(),
        "reasoning": str(routing.get("reasoning") or "").strip(),
        "auto_subagent": True if routing.get("auto_subagent") is None else bool(routing.get("auto_subagent")),
    }


def resolve_tier_endpoint(
    settings: Settings,
    tier: str = "default",
    fallback_ref: str | None = None,
) -> tuple[LlmEndpoint | None, str]:
    """按档位（fast/reasoning/default）解析可用且可对话的端点，单模型时优雅回退。"""
    if (settings.pulsar_chat_backend or "auto").strip().lower() == "rules":
        return (None, "default")
    want = str(tier or "default").strip().lower()
    if want in {"fast", "reasoning"}:
        routing = get_llm_routing(settings)
        target_ref = str(routing.get(want) or "").strip()
        if target_ref:
            ep = resolve_llm_ref(settings, target_ref)
            if ep is not None and chat_ready(ep.base_url):
                return (ep, want)

    fb = str(fallback_ref or "").strip()
    if fb.lower() == "rules":
        return (None, "default")
    if fb:
        ep = resolve_llm_ref(settings, fb)
        if ep is not None and chat_ready(ep.base_url):
            return (ep, "default")
    ep = resolve_llm(settings)
    if ep is not None and chat_ready(ep.base_url):
        return (ep, "default")
    return (None, "default")


def _validate_and_apply_routing(
    settings: Settings,
    store: dict[str, Any],
    fields: dict[str, Any],
) -> tuple[bool, str | None]:
    routing = dict(store.get("routing") or DEFAULT_ROUTING)
    profiles = {k: dict(v) for k, v in (store.get("profiles") or {}).items()}
    ensured: list[LlmEndpoint] = []
    for slot in ("fast", "reasoning"):
        if slot not in fields or fields[slot] is None:
            continue
        raw_val = str(fields[slot] or "").strip()
        if not raw_val:
            routing[slot] = ""
            continue
        prov, model = parse_model_ref(raw_val)
        if prov == "rules" or prov not in NON_RULE_PROVIDERS or not model:
            return (False, "invalid_routing_ref")
        ep = _resolve_provider_model(settings, store, prov, model)
        if ep is None or not chat_ready(ep.base_url):
            return (False, "invalid_routing_ref")
        routing[slot] = format_model_ref(ep.provider, ep.model)
        ensured.append(ep)
    for ep in ensured:
        prof = dict(profiles.get(ep.provider) or {})
        prof["api_key"] = str(prof.get("api_key") or ep.api_key).strip()
        prof["base_url"] = _normalize_base(str(prof.get("base_url") or ep.base_url))
        prof["model"] = str(prof.get("model") or ep.model).strip()
        prof["models"] = _normalize_models(prof.get("models") or [], ensure_model=ep.model)
        prof["source"] = str(prof.get("source") or "byok").strip() or "byok"
        profiles[ep.provider] = prof
    if "auto_subagent" in fields and fields["auto_subagent"] is not None:
        routing["auto_subagent"] = bool(fields["auto_subagent"])
    store["profiles"] = profiles
    store["routing"] = routing
    return (True, None)


def _public_profiles_and_catalog(
    settings: Settings,
    store: dict[str, Any],
    env_endpoint: LlmEndpoint | None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    raw_profiles = store.get("profiles") or {}
    public_profiles: dict[str, dict[str, Any]] = {}
    catalog: list[dict[str, Any]] = []

    for prov in NON_RULE_PROVIDERS:
        prof = raw_profiles.get(prov)
        if isinstance(prof, dict) and (
            str(prof.get("api_key") or "").strip()
            or str(prof.get("model") or "").strip()
            or bool(prof.get("models"))
        ):
            key = str(prof.get("api_key") or "").strip()
            base = str(prof.get("base_url") or _default_base_for(prov))
            model = str(prof.get("model") or "").strip()
            models = _normalize_models(prof.get("models") or [], ensure_model=model)
            source = str(prof.get("source") or "byok").strip() or "byok"
        elif env_endpoint is not None and env_endpoint.provider == prov:
            key = env_endpoint.api_key
            base = env_endpoint.base_url
            model = env_endpoint.model
            models = _normalize_models([], ensure_model=model)
            source = "byok"
        else:
            key = ""
            base = _default_base_for(prov)
            model = ""
            models = []
            source = "byok"

        configured = bool(key and base and model)
        can_chat = bool(key and base and chat_ready(base))
        public_profiles[prov] = {
            "provider": prov,
            "label": LABELS[prov],
            "configured": configured,
            "chat": bool(configured and chat_ready(base)),
            "base_url": base,
            "model": model or None,
            "models": models,
            "key_hint": _hint(key),
            "source": source,
        }
        if can_chat and models:
            for item in models:
                m_id = str(item.get("id") or "").strip()
                if not m_id:
                    continue
                m_label = str(item.get("label") or m_id).strip() or m_id
                catalog.append(
                    {
                        "ref": format_model_ref(prov, m_id),
                        "provider": prov,
                        "provider_label": LABELS[prov],
                        "model": m_id,
                        "label": m_label,
                        "chat": True,
                        "source": source,
                    }
                )
    return public_profiles, catalog


def llm_form(settings: Settings) -> dict[str, Any]:
    stored = read_llm_file(settings)
    store = stored if stored else _normalize_store({})
    backend = (settings.pulsar_chat_backend or "auto").strip().lower()
    endpoint = None if backend == "rules" else resolve_llm(settings)
    provider = "rules" if backend == "rules" else (endpoint.provider if endpoint else (settings.pulsar_llm_provider or "auto"))
    if provider == "deepseek":
        base_url = settings.pulsar_deepseek_base_url
        model = settings.pulsar_deepseek_model
    elif endpoint is not None:
        base_url = endpoint.base_url
        model = endpoint.model
    elif provider in ("gemini", "openrouter", "grok"):
        base_url = defaulted_base_url(settings.pulsar_llm_base_url, PRESETS[provider]["base_url"])
        model = settings.pulsar_llm_model
    elif provider == "compatible":
        base_url = settings.pulsar_llm_base_url or PRESETS[provider]["base_url"]
        model = settings.pulsar_llm_model
    else:
        base_url = ""
        model = ""

    profiles, catalog = _public_profiles_and_catalog(settings, store, endpoint)
    active_prof = (store.get("profiles") or {}).get(provider) if provider in NON_RULE_PROVIDERS else None
    if isinstance(active_prof, dict) and str(active_prof.get("api_key") or "").strip():
        active_key = str(active_prof.get("api_key") or "")
    else:
        active_key = str(stored.get("api_key") or "") if stored else ""
    active_ref = format_model_ref(endpoint.provider, endpoint.model) if endpoint is not None else "rules"
    routing = get_llm_routing(settings)

    return {
        "configured": endpoint is not None,
        "chat": bool(endpoint) and chat_ready(endpoint.base_url),
        "provider": provider,
        "model": model or None,
        "base_url": base_url or "",
        "label": _public_label(provider, model if endpoint else ""),
        "key_hint": _hint(active_key),
        "active_ref": active_ref,
        "profiles": profiles,
        "catalog": catalog,
        "routing": routing,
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


def _sync_active_env_and_settings(
    settings: Settings,
    store: dict[str, Any],
    env_path: Path | None = None,
) -> None:
    active = store.get("active") or {}
    provider = str(active.get("provider") or "rules").strip().lower()
    profile = (store.get("profiles") or {}).get(provider) or {}
    key = str(profile.get("api_key") or store.get("api_key") or "").strip()
    base = str(profile.get("base_url") or store.get("base_url") or "").strip()
    model = str(active.get("model") or profile.get("model") or "").strip()
    target = env_path if env_path is not None else env_llm_path()
    if target is not None:
        write_env_llm(target, _env_values(provider, key, base, model))
    apply_llm_dict(settings, store)


def save_llm(settings: Settings, fields: dict[str, Any], env_path: Path | None = None) -> dict[str, Any]:
    provider = str(fields.get("provider") or "").strip().lower()
    if provider not in PROVIDERS:
        return {"ok": False, "reason": "unknown_provider"}
    store = _load_store(settings)
    activate = True if fields.get("activate") is None else bool(fields.get("activate"))

    if provider == "rules":
        candidate = _build_v2_payload(
            active_provider="rules",
            active_model="",
            profiles=dict(store.get("profiles") or {}),
            routing=dict(store.get("routing") or DEFAULT_ROUTING),
            fallback_top_key=str(store.get("api_key") or ""),
        )
        if isinstance(fields.get("routing"), dict):
            ok_r, err_r = _validate_and_apply_routing(settings, candidate, fields["routing"])
            if not ok_r:
                return {"ok": False, "reason": err_r or "invalid_routing_ref"}
        saved_store = _write_store(settings, candidate)
        _sync_active_env_and_settings(settings, saved_store, env_path=env_path)
        return {"ok": True, "llm": llm_form(settings)}

    profiles = {k: dict(v) for k, v in (store.get("profiles") or {}).items()}
    existing = dict(profiles.get(provider) or {})
    incoming = fields.get("api_key")
    key = str(incoming).strip() if incoming is not None else ""
    if not key:
        key = str(existing.get("api_key") or "").strip()
    if not key:
        return {"ok": False, "reason": "missing_key"}

    raw_base = str(fields.get("base_url") or "").strip()
    if not raw_base:
        raw_base = str(existing.get("base_url") or "").strip() or _default_base_for(provider)
    base = _normalize_base(raw_base) if raw_base else ""

    typed_model = _strip_models_prefix(str(fields.get("model") or "").strip())
    existing_model = _strip_models_prefix(str(existing.get("model") or "").strip())
    raw_models = fields.get("models")
    if raw_models is not None:
        prelim_models = _normalize_models(raw_models, ensure_model=typed_model)
        prelim_ids = {item["id"] for item in prelim_models}
        if typed_model:
            model = typed_model
        elif existing_model and existing_model in prelim_ids:
            model = existing_model
        elif prelim_models:
            model = prelim_models[0]["id"]
        else:
            model = existing_model
        models_list = _normalize_models(raw_models, ensure_model=model)
    else:
        model = typed_model or existing_model
        models_list = _normalize_models(existing.get("models") or [], ensure_model=model)

    source = str(fields.get("source") or existing.get("source") or "byok").strip() or "byok"
    profiles[provider] = {
        "api_key": key,
        "base_url": base,
        "model": model,
        "models": models_list,
        "source": source,
    }

    if provider == "compatible" and not base:
        reason = "missing_base"
    elif not model:
        reason = "missing_model"
    else:
        reason = None

    valid_model_ids = {item["id"] for item in models_list}
    next_routing = dict(store.get("routing") or DEFAULT_ROUTING)
    for slot in ("fast", "reasoning"):
        r_prov, r_model = parse_model_ref(str(next_routing.get(slot) or ""))
        if r_prov == provider and (not chat_ready(base) or (r_model and r_model not in valid_model_ids)):
            next_routing[slot] = ""

    prev_active = store.get("active") or {"provider": "rules", "model": ""}
    if activate:
        next_active_prov = provider
        next_active_model = model
    else:
        next_active_prov = str(prev_active.get("provider") or "rules").strip().lower()
        next_active_model = str(prev_active.get("model") or "").strip()
        if next_active_prov == provider:
            if (not next_active_model or (raw_models is not None and next_active_model not in valid_model_ids)) and model:
                next_active_model = model

    candidate = _build_v2_payload(
        active_provider=next_active_prov,
        active_model=next_active_model,
        profiles=profiles,
        routing=next_routing,
        fallback_top_key=str(store.get("api_key") or ""),
    )
    if isinstance(fields.get("routing"), dict):
        ok_r, err_r = _validate_and_apply_routing(settings, candidate, fields["routing"])
        if not ok_r:
            return {"ok": False, "reason": err_r or "invalid_routing_ref"}

    saved_store = _write_store(settings, candidate)
    if activate or next_active_prov == provider:
        _sync_active_env_and_settings(settings, saved_store, env_path=env_path)
    shown = llm_form(settings)
    if reason and (not activate or not shown["configured"]):
        return {"ok": True, "reason": reason, "llm": shown}
    return {"ok": True, "llm": shown}


def switch_active_llm(
    settings: Settings,
    ref: str,
    env_path: Path | None = None,
) -> dict[str, Any]:
    raw_ref = str(ref or "").strip()
    if not raw_ref:
        return {"ok": False, "reason": "missing_model"}
    store = _load_store(settings)
    prov, model = parse_model_ref(raw_ref)

    if prov == "rules":
        candidate = _build_v2_payload(
            active_provider="rules",
            active_model="",
            profiles=dict(store.get("profiles") or {}),
            routing=dict(store.get("routing") or DEFAULT_ROUTING),
            fallback_top_key=str(store.get("api_key") or ""),
        )
        saved_store = _write_store(settings, candidate)
        _sync_active_env_and_settings(settings, saved_store, env_path=env_path)
        return {"ok": True, "active_ref": "rules", "llm": llm_form(settings)}

    profiles = {k: dict(v) for k, v in (store.get("profiles") or {}).items()}
    if prov:
        if prov not in NON_RULE_PROVIDERS:
            return {"ok": False, "reason": "unknown_provider"}
        existing = profiles.get(prov)
        target_model = _strip_models_prefix(model or str((existing or {}).get("model") or ""))
        if not target_model:
            return {"ok": False, "reason": "missing_model"}
        ep = _resolve_provider_model(settings, store, prov, target_model)
        if ep is None:
            return {"ok": False, "reason": "provider_not_configured"}
    else:
        ep = resolve_llm_ref(settings, model)
        if ep is None:
            return {"ok": False, "reason": "model_not_found"}
        prov = ep.provider
        target_model = ep.model

    if not chat_ready(ep.base_url):
        return {"ok": False, "reason": "not_chat_ready"}

    prof = dict(profiles.get(prov) or {})
    prof["api_key"] = str(prof.get("api_key") or ep.api_key).strip()
    prof["base_url"] = _normalize_base(str(prof.get("base_url") or ep.base_url))
    prof["model"] = target_model
    prof["models"] = _normalize_models(prof.get("models") or [], ensure_model=target_model)
    prof["source"] = str(prof.get("source") or "byok").strip() or "byok"
    profiles[prov] = prof

    candidate = _build_v2_payload(
        active_provider=prov,
        active_model=target_model,
        profiles=profiles,
        routing=dict(store.get("routing") or DEFAULT_ROUTING),
        fallback_top_key=prof["api_key"],
    )
    saved_store = _write_store(settings, candidate)
    _sync_active_env_and_settings(settings, saved_store, env_path=env_path)
    active_ref = format_model_ref(prov, target_model)
    return {"ok": True, "active_ref": active_ref, "llm": llm_form(settings)}


def save_llm_routing(settings: Settings, fields: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fields, dict):
        return {"ok": False, "reason": "invalid_routing_ref"}
    store = _load_store(settings)
    ok_r, err_r = _validate_and_apply_routing(settings, store, fields)
    if not ok_r:
        return {"ok": False, "reason": err_r or "invalid_routing_ref"}
    saved_store = _write_store(settings, store)
    return {
        "ok": True,
        "routing": dict(saved_store.get("routing") or DEFAULT_ROUTING),
        "llm": llm_form(settings),
    }


def delete_llm_profile(
    settings: Settings,
    provider: str,
    env_path: Path | None = None,
) -> dict[str, Any]:
    prov = str(provider or "").strip().lower()
    if prov not in NON_RULE_PROVIDERS:
        return {"ok": False, "reason": "unknown_provider"}
    store = _load_store(settings)
    profiles = {k: dict(v) for k, v in (store.get("profiles") or {}).items()}
    if prov not in profiles:
        return {"ok": False, "reason": "profile_not_found"}

    removed = profiles.pop(prov)
    removed_key = str(removed.get("api_key") or "").strip()

    routing = dict(store.get("routing") or DEFAULT_ROUTING)
    for slot in ("fast", "reasoning"):
        ref_prov, _ = parse_model_ref(str(routing.get(slot) or ""))
        if ref_prov == prov:
            routing[slot] = ""

    active = store.get("active") or {"provider": "rules", "model": ""}
    active_prov = str(active.get("provider") or "rules").strip().lower()
    active_model = str(active.get("model") or "").strip()
    active_changed = active_prov == prov

    if active_changed:
        next_prov = "rules"
        next_model = ""
        for cand in NON_RULE_PROVIDERS:
            cand_prof = profiles.get(cand)
            if not isinstance(cand_prof, dict):
                continue
            cand_ep = _endpoint_from_profile(cand, cand_prof)
            if cand_ep is not None and chat_ready(cand_ep.base_url):
                next_prov = cand
                next_model = cand_ep.model
                break
        active_prov = next_prov
        active_model = next_model

    top_key = str(store.get("api_key") or "").strip()
    if top_key == removed_key:
        top_key = _first_profile_key(profiles)

    candidate = _build_v2_payload(
        active_provider=active_prov,
        active_model=active_model,
        profiles=profiles,
        routing=routing,
        fallback_top_key=top_key,
    )
    saved_store = _write_store(settings, candidate)
    target_env = env_path if env_path is not None else env_llm_path()
    env_updates: dict[str, str] = {}

    if active_changed:
        apply_llm_dict(settings, saved_store)
        active_prof = (saved_store.get("profiles") or {}).get(active_prov) or {}
        active_key = str(active_prof.get("api_key") or saved_store.get("api_key") or "").strip()
        active_base = str(active_prof.get("base_url") or saved_store.get("base_url") or "").strip()
        env_updates.update(_env_values(active_prov, active_key, active_base, active_model))

    if prov == "deepseek":
        settings.pulsar_deepseek_api_key = ""
        settings.pulsar_deepseek_model = ""
        env_updates["PULSAR_DEEPSEEK_API_KEY"] = ""
        env_updates["PULSAR_DEEPSEEK_MODEL"] = ""
    elif active_prov in {"rules", "deepseek"}:
        settings.pulsar_llm_api_key = ""
        settings.pulsar_llm_model = ""
        env_updates["PULSAR_LLM_API_KEY"] = ""
        env_updates["PULSAR_LLM_MODEL"] = ""
    elif removed_key and settings.pulsar_llm_api_key == removed_key:
        apply_llm_dict(settings, saved_store)
        active_prof = (saved_store.get("profiles") or {}).get(active_prov) or {}
        active_key = str(active_prof.get("api_key") or "").strip()
        active_base = str(active_prof.get("base_url") or "").strip()
        env_updates.update(_env_values(active_prov, active_key, active_base, active_model))
    elif removed_key and target_env is not None and target_env.is_file():
        try:
            if removed_key in target_env.read_text(encoding="utf-8"):
                active_prof = (saved_store.get("profiles") or {}).get(active_prov) or {}
                active_key = str(active_prof.get("api_key") or "").strip()
                active_base = str(active_prof.get("base_url") or "").strip()
                env_updates.update(_env_values(active_prov, active_key, active_base, active_model))
        except OSError:
            pass

    if target_env is not None and env_updates:
        write_env_llm(target_env, env_updates)

    shown = llm_form(settings)
    return {
        "ok": True,
        "deleted": prov,
        "active_ref": shown["active_ref"],
        "llm": shown,
    }
