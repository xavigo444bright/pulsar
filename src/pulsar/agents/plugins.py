"""Workspace Python plugins. Human grant per command. No overnight cron."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from pulsar.agents.workspace import TEXT_CAP, resolve_workspace_write, workspace_root

PLUGIN_TIMEOUT = 20
STATUSES = ("proposed", "granted", "retired")


def public_plugin(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "command": row.get("command"),
        "status": row.get("status"),
        "note": row.get("note"),
        "created": row.get("created"),
        "updated": row.get("updated"),
    }


def run_plugin(
    data_dir: Path,
    command: str,
    payload: Any,
    *,
    allowed: bool,
    network_ok: bool,
) -> dict[str, Any]:
    if not allowed:
        return {"ok": False, "reason": "need_plugin_grant"}
    rel = str(command or "").strip()
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        return {"ok": False, "reason": "bad_plugin_command"}
    if not rel.endswith(".py"):
        return {"ok": False, "reason": "plugin_must_be_py"}
    try:
        path = resolve_workspace_write(data_dir, rel)
    except PermissionError as exc:
        return {"ok": False, "reason": str(exc)}
    if not path.is_file():
        return {"ok": False, "reason": "missing_plugin"}
    env = {key: value for key, value in os.environ.items() if not key.lower().endswith("secret")}
    if not network_ok:
        env["http_proxy"] = "http://127.0.0.1:1"
        env["https_proxy"] = "http://127.0.0.1:1"
        env["HTTP_PROXY"] = env["http_proxy"]
        env["HTTPS_PROXY"] = env["https_proxy"]
    try:
        proc = subprocess.run(
            [sys.executable, str(path)],
            input=json.dumps(payload if payload is not None else {}, ensure_ascii=False),
            cwd=workspace_root(data_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=PLUGIN_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "plugin_timeout"}
    stdout = (proc.stdout or "")[:TEXT_CAP]
    parsed: Any
    try:
        parsed = json.loads(stdout) if stdout.strip().startswith(("{", "[")) else {"stdout": stdout}
    except json.JSONDecodeError:
        parsed = {"stdout": stdout}
    return {
        "ok": proc.returncode == 0,
        "code": proc.returncode,
        "data": parsed,
        "stderr": (proc.stderr or "")[:4000],
    }
