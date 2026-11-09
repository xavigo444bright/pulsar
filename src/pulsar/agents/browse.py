"""Page check and workspace images. No Playwright. Frozen kernel stays unread as vision."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pulsar.agents.workspace import resolve_read, resolve_workspace_write

FETCH_CAP = 40_000
MAX_ATTACH = 1_200_000
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
_URL = re.compile(r"https?://[^\s<>\"']+")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")


def extract_url(text: str | None) -> str | None:
    found = _URL.search(str(text or ""))
    if not found:
        return None
    return found.group(0).rstrip(".,);")


def is_local_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in LOCAL_HOSTS


def verify_page(url: str, *, network_ok: bool, expect: str | None = None) -> dict[str, Any]:
    target = str(url or "").strip()
    if not target.startswith(("http://", "https://")):
        return {"ok": False, "reason": "bad_url"}
    if not is_local_url(target) and not network_ok:
        return {"ok": False, "reason": "need_network"}
    try:
        import httpx

        with httpx.Client(timeout=12.0, follow_redirects=True) as client:
            resp = client.get(target, headers={"User-Agent": "PulsarPulse/0.1"})
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "verify_failed", "error": str(exc)[:180]}
    html = resp.text[:FETCH_CAP]
    title = _title(html)
    excerpt = _excerpt(html)
    needle = " ".join(str(expect or "").split())
    matched = (not needle) or (needle in html) or (needle in excerpt) or (needle in title)
    return {
        "ok": resp.status_code < 400 and matched,
        "status": resp.status_code,
        "url": str(resp.url),
        "title": title,
        "excerpt": excerpt,
        "matched": matched,
        "expect": needle or None,
        "local": is_local_url(target),
    }


def read_image(data_dir: Path, raw: str, *, attach: bool = False) -> dict[str, Any]:
    name = str(raw or "").strip()
    if not name:
        return {"ok": False, "reason": "empty_path"}
    try:
        path, zone = resolve_read(data_dir, name)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    if zone != "workspace":
        return {"ok": False, "reason": "image_workspace_only"}
    if not path.is_file():
        try:
            path = resolve_workspace_write(data_dir, name)
        except PermissionError as exc:
            return {"ok": False, "reason": str(exc)}
        if not path.is_file():
            return {"ok": False, "reason": "missing", "path": name}
    suffix = path.suffix.lower()
    mime = MIME.get(suffix)
    if not mime:
        return {"ok": False, "reason": "not_image"}
    blob = path.read_bytes()
    out: dict[str, Any] = {
        "ok": True,
        "path": name,
        "mime": mime,
        "bytes": len(blob),
        "attach": False,
    }
    if not attach:
        return out
    if len(blob) > MAX_ATTACH:
        out["reason"] = "image_too_large"
        return out
    encoded = base64.b64encode(blob).decode("ascii")
    out["attach"] = True
    out["data_url"] = f"data:{mime};base64,{encoded}"
    return out


def _title(html: str) -> str:
    found = _TITLE.search(html)
    if not found:
        return ""
    return " ".join(_TAG.sub(" ", found.group(1)).split())[:160]


def _excerpt(html: str) -> str:
    text = " ".join(_TAG.sub(" ", html).split())
    return text[:400]
