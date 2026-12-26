"""OpenAI-compatible chat endpoints. Grok, DeepSeek, Gemini, OpenRouter, or a local open-weight server."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from pulsar.config import Settings

GROK_BASE_URL = "https://api.x.ai/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_GEMINI_HOST = "generativelanguage.googleapis.com"


@dataclass(frozen=True)
class LlmEndpoint:
    provider: str
    base_url: str
    api_key: str
    model: str
    label: str


def normalize_base_url(base: str) -> str:
    root = (base or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/completions", "/models"):
        if root.endswith(suffix):
            root = root[: -len(suffix)].rstrip("/")
    parsed = urlparse(root)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").rstrip("/")
    if host == _GEMINI_HOST and path in ("", "/v1", "/v1beta"):
        return GEMINI_BASE_URL
    return root


def _defaulted_base(raw_base: str, default_base: str) -> str:
    cleaned = (raw_base or "").strip()
    if not cleaned or cleaned.rstrip("/") == GROK_BASE_URL:
        return default_base
    return normalize_base_url(cleaned)


def resolve_llm(settings: Settings) -> LlmEndpoint | None:
    provider = (settings.pulsar_llm_provider or "auto").strip().lower()
    grok_key = (settings.pulsar_llm_api_key or "").strip()
    deepseek_key = (settings.pulsar_deepseek_api_key or "").strip()
    if provider == "rules":
        return None
    if provider == "auto":
        if deepseek_key and not grok_key:
            provider = "deepseek"
        elif grok_key:
            provider = "grok"
        else:
            return None
    if provider == "deepseek":
        key = deepseek_key or grok_key
        model = (settings.pulsar_deepseek_model or "").strip()
        if not key or not model:
            return None
        return LlmEndpoint(
            provider="deepseek",
            base_url=settings.pulsar_deepseek_base_url.rstrip("/"),
            api_key=key,
            model=model,
            label=f"DeepSeek · {model}",
        )
    model = (settings.pulsar_llm_model or "").strip()
    if not grok_key or not model:
        return None
    if provider == "gemini":
        return LlmEndpoint(
            provider="gemini",
            base_url=_defaulted_base(settings.pulsar_llm_base_url, GEMINI_BASE_URL),
            api_key=grok_key,
            model=model,
            label=f"Gemini · {model}",
        )
    if provider == "openrouter":
        return LlmEndpoint(
            provider="openrouter",
            base_url=_defaulted_base(settings.pulsar_llm_base_url, OPENROUTER_BASE_URL),
            api_key=grok_key,
            model=model,
            label=f"OpenRouter · {model}",
        )
    if provider == "compatible":
        base = normalize_base_url(settings.pulsar_llm_base_url)
        if not base:
            return None
        return LlmEndpoint(
            provider="compatible",
            base_url=base,
            api_key=grok_key,
            model=model,
            label=f"兼容接口 · {model}",
        )
    return LlmEndpoint(
        provider="grok",
        base_url=(settings.pulsar_llm_base_url or GROK_BASE_URL).rstrip("/"),
        api_key=grok_key,
        model=model,
        label=f"Grok · {model}",
    )


def with_model(endpoint: LlmEndpoint | None, model: str | None) -> LlmEndpoint | None:
    if endpoint is None:
        return None
    name = (model or "").strip()
    if not name or name in {"rules", endpoint.model}:
        return endpoint
    prefix = endpoint.label.split(" · ", 1)[0]
    return LlmEndpoint(
        provider=endpoint.provider,
        base_url=endpoint.base_url,
        api_key=endpoint.api_key,
        model=name,
        label=f"{prefix} · {name}",
    )


def chat_completions_url(base: str) -> str:
    root = (base or "").strip().rstrip("/")
    if root.endswith("/chat/completions"):
        return root
    root = normalize_base_url(root)
    path = (urlparse(root).path or "").rstrip("/")
    if path.endswith(("/v1", "/v1beta/openai", "/v1beta", "/openai")):
        return root + "/chat/completions"
    return root + "/v1/chat/completions"


def chat_ready(base: str) -> bool:
    host = (urlparse(base).hostname or "").lower()
    if not host:
        return False
    return host != "api.cursor.com" and not host.endswith(".cursor.com")
