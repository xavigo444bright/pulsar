"""Sandboxed workspace tools. Default writes stay under data/workspace.

Repo writes need repo_patch. Frozen kernel paths stay denied.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from pulsar.recursive_self_improvement.guard import FROZEN_PATH_PREFIXES

WRITE_SCOPES = ("workspace_write", "shell", "network", "repo_patch")
SKIP_DIR_NAMES = {".git", "__pycache__", "node_modules", ".venv", "htmlcov", "dist", "build", "data"}
NETWORK_HINT = re.compile(
    r"\b(curl|wget|nc|ncat|ssh|scp|ftp|pip|uv\s+pip|npm|pnpm|yarn|git\s+clone)\b|https?://",
    re.I,
)
TEXT_CAP = 80_000
FETCH_CAP = 40_000
SHELL_TIMEOUT = 30


def workspace_root(data_dir: Path) -> Path:
    root = Path(data_dir).resolve() / "workspace"
    root.mkdir(parents=True, exist_ok=True)
    return root


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _safe_rel(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise PermissionError(f"path_escape:{path}") from exc
    return resolved


def resolve_read(data_dir: Path, raw: str) -> tuple[Path, str]:
    name = str(raw or "").strip() or "."
    rel = Path(name)
    if rel.is_absolute():
        raise PermissionError("absolute_path")
    work = workspace_root(data_dir)
    repo = repo_root()
    work_hit = work / rel
    if work_hit.exists():
        return _safe_rel(work_hit, work), "workspace"
    repo_hit = repo / rel
    if repo_hit.exists():
        return _safe_rel(repo_hit, repo), "repo"
    return _safe_rel(work / rel, work), "workspace"


def resolve_workspace_write(data_dir: Path, raw: str) -> Path:
    name = str(raw or "").strip()
    if not name or Path(name).is_absolute():
        raise PermissionError("bad_workspace_path")
    root = workspace_root(data_dir)
    return _safe_rel(root / name, root)


def frozen_write(path: Path) -> bool:
    try:
        rel = path.resolve().relative_to(repo_root()).as_posix()
    except ValueError:
        return False
    for prefix in FROZEN_PATH_PREFIXES:
        if rel == prefix.rstrip("/") or rel.startswith(prefix):
            return True
    return False


def resolve_repo_write(raw: str) -> Path:
    name = str(raw or "").strip()
    if not name or Path(name).is_absolute():
        raise PermissionError("bad_repo_path")
    target = _safe_rel(repo_root() / name, repo_root())
    if frozen_write(target):
        raise PermissionError(f"frozen:{name}")
    return target


def read_path(data_dir: Path, raw: str) -> dict[str, Any]:
    try:
        path, zone = resolve_read(data_dir, raw)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    if not path.exists():
        return {"ok": False, "reason": "missing", "path": raw}
    if path.is_dir():
        names = sorted(item.name for item in path.iterdir())[:80]
        return {"ok": True, "path": raw, "zone": zone, "kind": "dir", "entries": names}
    text = path.read_text(encoding="utf-8", errors="replace")
    clipped = text[:TEXT_CAP]
    return {
        "ok": True,
        "path": raw,
        "zone": zone,
        "kind": "file",
        "bytes": len(text.encode("utf-8")),
        "clipped": len(clipped) < len(text),
        "text": clipped,
    }


def write_workspace(data_dir: Path, raw: str, content: str, *, allowed: bool) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_workspace_write"}
    try:
        path = resolve_workspace_write(data_dir, raw)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(content or ""), encoding="utf-8")
    return {"ok": True, "path": raw, "bytes": path.stat().st_size}


def edit_workspace(
    data_dir: Path,
    raw: str,
    old: str,
    new: str,
    *,
    allowed: bool,
) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_workspace_write"}
    try:
        path = resolve_workspace_write(data_dir, raw)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    if not path.is_file():
        return {"ok": False, "reason": "missing", "path": raw}
    text = path.read_text(encoding="utf-8")
    needle = str(old or "")
    if not needle or needle not in text:
        return {"ok": False, "reason": "old_not_found", "path": raw}
    if text.count(needle) != 1:
        return {"ok": False, "reason": "old_ambiguous", "path": raw}
    path.write_text(text.replace(needle, str(new or ""), 1), encoding="utf-8")
    return {"ok": True, "path": raw}


def write_repo(raw: str, content: str, *, allowed: bool) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_repo_patch"}
    try:
        path = resolve_repo_write(raw)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(content or ""), encoding="utf-8")
    return {"ok": True, "path": raw, "zone": "repo"}


def grep_paths(data_dir: Path, pattern: str, glob: str = "*", zone: str = "workspace") -> dict[str, Any]:
    needle = str(pattern or "")
    if not needle:
        return {"ok": False, "reason": "empty_pattern"}
    root = workspace_root(data_dir) if zone != "repo" else repo_root()
    hits: list[dict[str, Any]] = []
    for path in root.rglob(glob or "*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        parts = path.relative_to(root).parts
        if any(part.startswith(".") or part in SKIP_DIR_NAMES for part in parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for index, line in enumerate(text.splitlines(), start=1):
            if needle in line:
                hits.append({"path": rel, "line": index, "text": line[:240]})
                if len(hits) >= 40:
                    return {"ok": True, "zone": zone, "hits": hits, "capped": True}
    return {"ok": True, "zone": zone, "hits": hits, "capped": False}


def run_shell(
    data_dir: Path,
    command: str,
    *,
    shell_ok: bool,
    network_ok: bool,
) -> dict[str, Any]:
    if not shell_ok:
        return {"ok": False, "reason": "need_shell"}
    text = str(command or "").strip()
    if not text:
        return {"ok": False, "reason": "empty_command"}
    if not network_ok and NETWORK_HINT.search(text):
        return {"ok": False, "reason": "need_network", "command": text}
    cwd = workspace_root(data_dir)
    env = {key: value for key, value in os.environ.items() if not key.lower().endswith("secret")}
    if not network_ok:
        env["http_proxy"] = "http://127.0.0.1:1"
        env["https_proxy"] = "http://127.0.0.1:1"
        env["HTTP_PROXY"] = env["http_proxy"]
        env["HTTPS_PROXY"] = env["https_proxy"]
    try:
        proc = subprocess.run(
            text,
            shell=True,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=SHELL_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "shell_timeout", "cwd": str(cwd)}
    stdout = (proc.stdout or "")[:TEXT_CAP]
    stderr = (proc.stderr or "")[:8_000]
    return {
        "ok": proc.returncode == 0,
        "code": proc.returncode,
        "cwd": "workspace",
        "stdout": stdout,
        "stderr": stderr,
    }


def web_fetch(url: str, *, allowed: bool) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_network"}
    target = str(url or "").strip()
    if not target.startswith(("http://", "https://")):
        return {"ok": False, "reason": "bad_url"}
    try:
        import httpx

        with httpx.Client(timeout=12.0, follow_redirects=True) as client:
            resp = client.get(target, headers={"User-Agent": "PulsarPulse/0.1"})
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "fetch_failed", "error": str(exc)[:180]}
    body = resp.text[:FETCH_CAP]
    return {
        "ok": resp.status_code < 400,
        "status": resp.status_code,
        "url": str(resp.url),
        "clipped": len(resp.text) > len(body),
        "text": body,
    }


def web_search(query: str, *, allowed: bool) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_network"}
    q = " ".join(str(query or "").split())
    if not q:
        return {"ok": False, "reason": "empty_query"}
    from urllib.parse import quote_plus

    url = "https://html.duckduckgo.com/html/?q=" + quote_plus(q)
    fetched = web_fetch(url, allowed=True)
    if not fetched.get("ok"):
        return fetched
    titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', str(fetched.get("text") or ""), re.I | re.S)
    clean = [" ".join(re.sub(r"<[^>]+>", "", item).split()) for item in titles]
    clean = [item for item in clean if item][:8]
    return {"ok": True, "query": q, "results": clean, "source": "duckduckgo_html"}
