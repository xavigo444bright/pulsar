"""OpenAI-compatible chat endpoints. Grok, DeepSeek, or a local open-weight server."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from pulsar.config import Settings


@dataclass(frozen=True)
class LlmEndpoint:
    provider: str
    base_url: str
    api_key: str
    model: str
    label: str


def resolve_llm(settings: Settings) -> LlmEndpoint | None:
    provider = (settings.pulsar_llm_provider or "auto").strip().lower()
    grok_key = (settings.pulsar_llm_api_key or "").strip()
    deepseek_key = (settings.pulsar_deepseek_api_key or "").strip()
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
    if provider == "compatible":
        model = (settings.pulsar_llm_model or "").strip()
        if not grok_key or not model:
            return None
        return LlmEndpoint(
            provider="compatible",
            base_url=settings.pulsar_llm_base_url.rstrip("/"),
            api_key=grok_key,
            model=model,
            label=f"兼容接口 · {model}",
        )
    model = (settings.pulsar_llm_model or "").strip()
    if not grok_key or not model:
        return None
    return LlmEndpoint(
        provider="grok",
        base_url=(settings.pulsar_llm_base_url or "https://api.x.ai/v1").rstrip("/"),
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
    root = (base or "").rstrip("/")
    if root.endswith("/chat/completions"):
        return root
    if not root.endswith("/v1"):
        root += "/v1"
    return root + "/chat/completions"


def chat_ready(base: str) -> bool:
    host = (urlparse(base).hostname or "").lower()
    if not host:
        return False
    return host != "api.cursor.com" and not host.endswith(".cursor.com")
