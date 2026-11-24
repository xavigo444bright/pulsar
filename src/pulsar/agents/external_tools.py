"""Outbound external skills and MCP tools for Pulse.

Separate from inbound mcp_server (external callers hitting Pulsar) and from
workspace .py plugins (propose_plugin / plugin_call). Human grant per entry.
Same name stays granted for the runtime lifetime — do not re-propose.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable

import httpx

KINDS = ("skill", "mcp")
STATUSES = ("proposed", "granted", "retired")
MCP_TIMEOUT = 20.0

SkillRunner = Callable[[dict[str, Any]], dict[str, Any]]
McpClient = Callable[[str, str, dict[str, Any]], dict[str, Any]]


def public_external(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "kind": row.get("kind"),
        "description": row.get("description"),
        "entry": row.get("entry"),
        "permission": row.get("permission"),
        "status": row.get("status"),
        "note": row.get("note"),
        "created": row.get("created"),
        "updated": row.get("updated"),
    }


def tool_schema(row: dict[str, Any]) -> dict[str, Any]:
    """OpenAI-style tool entry for one granted external capability."""
    name = str(row.get("name") or "").strip()
    kind = str(row.get("kind") or "skill")
    desc = str(row.get("description") or "").strip() or f"Granted outbound {kind} tool."
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc[:400],
            "parameters": {
                "type": "object",
                "properties": {
                    "payload": {"type": "object"},
                },
            },
        },
    }


class ExternalRegistry:
    """Runtime-scoped registry of proposed / granted outbound tools."""

    def __init__(self) -> None:
        self._rows: dict[str, dict[str, Any]] = {}
        self._skill_runners: dict[str, SkillRunner] = {}
        self._mcp_client: McpClient | None = None

    def register_skill_runner(self, entry: str, runner: SkillRunner) -> None:
        key = str(entry or "").strip()
        if key:
            self._skill_runners[key] = runner

    def set_mcp_client(self, client: McpClient | None) -> None:
        self._mcp_client = client

    def get(self, external_id: str) -> dict[str, Any] | None:
        return self._rows.get(str(external_id or ""))

    def find_by_name(self, name: str) -> dict[str, Any] | None:
        needle = str(name or "").strip()
        if not needle:
            return None
        for row in self._rows.values():
            if str(row.get("name") or "") == needle:
                return row
        return None

    def find_by_permission(self, permission: str) -> dict[str, Any] | None:
        needle = str(permission or "").strip()
        if not needle:
            return None
        for row in self._rows.values():
            if str(row.get("permission") or "") == needle and row.get("status") == "granted":
                return row
        return None

    def list(self, status: str | None = None) -> list[dict[str, Any]]:
        rows = list(self._rows.values())
        if status:
            rows = [row for row in rows if row.get("status") == status]
        rows.sort(key=lambda row: str(row.get("updated") or ""), reverse=True)
        return rows

    def list_granted(self) -> list[dict[str, Any]]:
        return self.list("granted")

    def granted_tool_schemas(self, reserved: set[str] | frozenset[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for row in self.list_granted():
            name = str(row.get("name") or "").strip()
            if not name or name in reserved:
                continue
            out.append(tool_schema(row))
        return out

    def propose(
        self,
        name: str,
        kind: str,
        entry: str,
        *,
        description: str | None = None,
        permission: str | None = None,
        note: str | None = None,
        reserved: set[str] | frozenset[str] | None = None,
    ) -> dict[str, Any]:
        label = _safe_name(name)
        kind_key = str(kind or "").strip().lower()
        entry_key = str(entry or "").strip()
        if not label or not entry_key:
            return {"ok": False, "reason": "empty_external"}
        if kind_key not in KINDS:
            return {"ok": False, "reason": "bad_external_kind", "allowed": list(KINDS)}
        if reserved and label in reserved:
            return {"ok": False, "reason": "name_reserved", "name": label}
        existing = self.find_by_name(label)
        if existing and existing.get("status") == "granted":
            return {
                "ok": True,
                "already_granted": True,
                "external": public_external(existing),
                "note": "本会话已准许这项外部能力，不必再报备。",
            }
        perm = " ".join(str(permission or label).split())[:80] or label
        granted_perm = self.find_by_permission(perm)
        if granted_perm and granted_perm is not existing:
            return {
                "ok": True,
                "already_granted": True,
                "external": public_external(granted_perm),
                "note": "同一权限本会话已准许，不必再报备。",
            }
        if existing and existing.get("status") == "proposed":
            return {"ok": True, "external": public_external(existing), "note": "已有待准许报备。"}
        now = _now()
        row = {
            "id": "ext_" + uuid.uuid4().hex[:12],
            "name": label,
            "kind": kind_key,
            "description": " ".join(str(description or "").split())[:400],
            "entry": entry_key[:400],
            "permission": perm,
            "status": "proposed",
            "note": " ".join(str(note or "").split())[:400] or None,
            "created": now,
            "updated": now,
        }
        self._rows[row["id"]] = row
        return {
            "ok": True,
            "external": public_external(row),
            "ask_user": True,
            "question": f"准许外部能力「{label}」（{kind_key}）吗？说准许后才能调用。",
        }

    def grant(self, external_id: str | None = None, name: str | None = None) -> dict[str, Any]:
        row = self.get(str(external_id or "")) if external_id else None
        if row is None and name:
            row = self.find_by_name(str(name))
        if row is None:
            proposed = self.list("proposed")
            row = proposed[0] if proposed else None
        if row is None:
            return {"ok": False, "reason": "unknown_external"}
        if row.get("status") == "granted":
            return {"ok": True, "already_granted": True, "external": public_external(row)}
        row["status"] = "granted"
        row["updated"] = _now()
        return {"ok": True, "external": public_external(row)}

    def call(self, name_or_id: str, payload: Any = None) -> dict[str, Any]:
        key = str(name_or_id or "").strip()
        row = self.get(key) or self.find_by_name(key)
        if row is None:
            return {"ok": False, "reason": "unknown_external", "tool": key}
        if row.get("status") != "granted":
            return {
                "ok": False,
                "reason": "need_external_grant",
                "external": public_external(row),
            }
        kind = str(row.get("kind") or "")
        arguments = payload if isinstance(payload, dict) else {"payload": payload}
        if kind == "skill":
            return self._call_skill(row, arguments)
        if kind == "mcp":
            return self._call_mcp(row, arguments)
        return {"ok": False, "reason": "bad_external_kind"}

    def is_granted_name(self, name: str) -> bool:
        row = self.find_by_name(name)
        return bool(row and row.get("status") == "granted")

    def _call_skill(self, row: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
        entry = str(row.get("entry") or "")
        runner = self._skill_runners.get(entry)
        if runner is None:
            return {"ok": False, "reason": "skill_runner_missing", "entry": entry}
        try:
            result = runner(arguments)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "skill_error", "error": str(exc)[:400]}
        if isinstance(result, dict):
            out = dict(result)
            out.setdefault("ok", True)
            out["external"] = public_external(row)
            return out
        return {"ok": True, "data": result, "external": public_external(row)}

    def _call_mcp(self, row: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
        url = str(row.get("entry") or "").strip()
        tool_name = str(row.get("name") or "").strip()
        if not url:
            return {"ok": False, "reason": "empty_mcp_entry"}
        client = self._mcp_client or default_mcp_call
        try:
            result = client(url, tool_name, arguments)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "mcp_error", "error": str(exc)[:400]}
        if isinstance(result, dict):
            out = dict(result)
            out.setdefault("ok", True)
            out["external"] = public_external(row)
            return out
        return {"ok": True, "data": result, "external": public_external(row)}


def default_mcp_call(url: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Minimal JSON-RPC tools/call. Prefer injecting a fake client in tests."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments or {}},
    }
    with httpx.Client(timeout=MCP_TIMEOUT) as client:
        response = client.post(url, json=body)
        response.raise_for_status()
        payload = response.json()
    if isinstance(payload, dict) and payload.get("error"):
        err = payload.get("error")
        return {"ok": False, "reason": "mcp_remote_error", "error": err}
    result = payload.get("result") if isinstance(payload, dict) else payload
    if isinstance(result, dict):
        return {"ok": True, "data": result}
    return {"ok": True, "data": result}


def reserved_tool_names(tools: list[dict[str, Any]]) -> set[str]:
    names: set[str] = set()
    for item in tools:
        fn = (item.get("function") or {}) if isinstance(item, dict) else {}
        name = str(fn.get("name") or "").strip()
        if name:
            names.add(name)
    return names


def merge_tools(
    base: list[dict[str, Any]],
    granted_schemas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    reserved = reserved_tool_names(base)
    extra = [
        item
        for item in granted_schemas
        if str((item.get("function") or {}).get("name") or "") not in reserved
    ]
    return list(base) + extra


def _safe_name(raw: str) -> str:
    text = str(raw or "").strip().replace(" ", "_")
    cleaned = "".join(ch for ch in text if ch.isalnum() or ch in {"_", "-"})
    return cleaned[:64]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
