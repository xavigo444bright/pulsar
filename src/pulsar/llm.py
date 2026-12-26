"""OpenAI-compatible chat endpoints. Grok, DeepSeek, Gemini, OpenRouter, or a local open-weight server."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any
from urllib.parse import urlparse

from pulsar.config import Settings

GROK_BASE_URL = "https://api.x.ai/v1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_GEMINI_HOST = "generativelanguage.googleapis.com"
_PRESET_BASE_URLS = frozenset({GROK_BASE_URL, DEEPSEEK_BASE_URL, GEMINI_BASE_URL, OPENROUTER_BASE_URL})
KNOWN_PROVIDERS: tuple[str, ...] = (
    "grok",
    "deepseek",
    "gemini",
    "openrouter",
    "compatible",
    "managed",
    "rules",
)
_NON_RULE_KNOWN_PROVIDERS = frozenset(p for p in KNOWN_PROVIDERS if p != "rules")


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


def defaulted_base_url(raw_base: str, default_base: str) -> str:
    cleaned = (raw_base or "").strip()
    if not cleaned:
        return default_base
    normalized = normalize_base_url(cleaned)
    if normalized in _PRESET_BASE_URLS and normalized != normalize_base_url(default_base):
        return default_base
    return normalized


def parse_llm_usage(raw: Any) -> dict[str, int]:
    """安全解析大模型用量字段；拒绝布尔值、非数字与负数，缺 total 时用输入+输出补齐。"""
    out = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    if not isinstance(raw, dict):
        return out
    prompt_raw = raw.get("prompt_tokens") if raw.get("prompt_tokens") is not None else raw.get("input_tokens")
    comp_raw = (
        raw.get("completion_tokens") if raw.get("completion_tokens") is not None else raw.get("output_tokens")
    )
    total_raw = raw.get("total_tokens")
    for key, val in (
        ("prompt_tokens", prompt_raw),
        ("completion_tokens", comp_raw),
        ("total_tokens", total_raw),
    ):
        if val is None or isinstance(val, bool):
            continue
        try:
            num = int(val)
        except (TypeError, ValueError, OverflowError):
            continue
        if num > 0:
            out[key] = num
    if out["total_tokens"] == 0 and (out["prompt_tokens"] + out["completion_tokens"]) > 0:
        out["total_tokens"] = out["prompt_tokens"] + out["completion_tokens"]
    return out


def parse_model_ref(ref: str | None) -> tuple[str, str]:
    """解析稳定模型标识：provider:model、rules 或老会话无前缀模型名。"""
    raw = str(ref or "").strip()
    if not raw:
        return ("", "")
    if raw.lower() == "rules":
        return ("rules", "")
    if ":" in raw:
        head, _, tail = raw.partition(":")
        prov = head.strip().lower()
        if prov in _NON_RULE_KNOWN_PROVIDERS:
            return (prov, tail.strip())
    return ("", raw)


def format_model_ref(provider: str, model: str | None) -> str:
    """将底座与模型名格式化为稳定模型标识。"""
    prov = str(provider or "").strip().lower()
    name = str(model or "").strip()
    if not prov or prov == "rules" or not name:
        return "rules"
    parsed_prov, parsed_model = parse_model_ref(name)
    if parsed_prov == prov and parsed_model:
        name = parsed_model
    return f"{prov}:{name}"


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
            base_url=defaulted_base_url(settings.pulsar_llm_base_url, GEMINI_BASE_URL),
            api_key=grok_key,
            model=model,
            label=f"Gemini · {model}",
        )
    if provider == "openrouter":
        return LlmEndpoint(
            provider="openrouter",
            base_url=defaulted_base_url(settings.pulsar_llm_base_url, OPENROUTER_BASE_URL),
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
        base_url=defaulted_base_url(settings.pulsar_llm_base_url, GROK_BASE_URL),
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


_ERROR_BODY_MAX_CHARS = 16384
_ERROR_JSON_MAX_DEPTH = 16


def sanitize_error_text(text: str, api_key: str = "") -> str:
    """清理错误摘要：剔除 api_key、收敛空白并截断到 160 字符，不做 HTML 过滤。"""
    if isinstance(text, (bytes, bytearray, memoryview)):
        msg = bytes(text[:_ERROR_BODY_MAX_CHARS]).decode("utf-8", errors="replace")
    elif isinstance(text, str):
        msg = text[:_ERROR_BODY_MAX_CHARS]
    else:
        try:
            msg = str(text or "")[:_ERROR_BODY_MAX_CHARS]
        except Exception:  # noqa: BLE001
            return ""
    secret = str(api_key or "").strip()
    if secret:
        msg = msg.replace(secret, "")
    clean = " ".join(msg.split())
    if len(clean) > 160:
        clean = clean[:159] + "…"
    return clean


def _extract_json_error_message(node: Any, depth: int = 0) -> str:
    if depth > _ERROR_JSON_MAX_DEPTH:
        return ""
    if isinstance(node, list):
        for item in node:
            found = _extract_json_error_message(item, depth + 1)
            if found:
                return found
        return ""
    if isinstance(node, dict):
        err = node.get("error")
        if isinstance(err, dict):
            for key in ("message", "detail"):
                val = err.get(key)
                if isinstance(val, str) and val.strip():
                    return val
        elif isinstance(err, str) and err.strip():
            return err
        for key in ("message", "detail"):
            val = node.get(key)
            if isinstance(val, str) and val.strip():
                return val
    return ""


def extract_http_error_detail(raw_body: bytes | str, api_key: str = "") -> str:
    """从上游 HTTP 错误响应体提取安全精简原因，兼容 OpenAI 对象与 Gemini 数组格式，并彻底脱敏 api_key。"""
    if isinstance(raw_body, (bytes, bytearray, memoryview)):
        text = bytes(raw_body[:_ERROR_BODY_MAX_CHARS]).decode("utf-8", errors="replace").strip()
    elif isinstance(raw_body, str):
        text = raw_body[:_ERROR_BODY_MAX_CHARS].strip()
    else:
        try:
            text = str(raw_body or "")[:_ERROR_BODY_MAX_CHARS].strip()
        except Exception:  # noqa: BLE001
            return ""
    if not text:
        return ""
    msg = ""
    try:
        parsed = json.loads(text)
    except RecursionError:
        return ""
    except ValueError:
        lower = text.lower()
        if not text.startswith("<") and "<html" not in lower:
            msg = text
    else:
        msg = _extract_json_error_message(parsed)
    if not msg:
        return ""
    return sanitize_error_text(msg, api_key)
