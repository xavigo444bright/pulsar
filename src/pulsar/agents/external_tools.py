"""Outbound external skills and MCP tools for Pulse.

Separate from inbound mcp_server (external callers hitting Pulsar) and from
workspace .py plugins (propose_plugin / plugin_call). Human grant per entry.
Same name stays granted for the runtime lifetime — do not re-propose.

Outbound MCP: initialize (once per URL) → tools/list → tools/call over JSON-RPC HTTP.
Grants stay in-memory only.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Callable

import httpx

KINDS = ("skill", "mcp")
STATUSES = ("proposed", "granted", "retired")
MCP_TIMEOUT = 20.0
MCP_PROTOCOL = "2024-11-05"
MCP_CLIENT_INFO = {"name": "pulsar", "version": "0.1"}

SkillRunner = Callable[[dict[str, Any]], dict[str, Any]]
# Legacy call-only fake: (url, tool_name, arguments) -> result dict
McpCallFn = Callable[[str, str, dict[str, Any]], dict[str, Any]]
# Full-path fake transport: (url, jsonrpc_body) -> JSON-RPC response dict (or raises)
McpTransport = Callable[[str, dict[str, Any]], dict[str, Any]]
# Back-compat alias used by older imports/tests
McpClient = McpCallFn


def public_external(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    out = {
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
    tools = row.get("mcp_tools")
    if isinstance(tools, list) and tools:
        out["mcp_tools"] = [
            {"name": t.get("name"), "description": t.get("description")}
            for t in tools
            if isinstance(t, dict) and t.get("name")
        ]
    discover_error = row.get("mcp_discover_error")
    if discover_error:
        out["mcp_discover_error"] = discover_error
    return out


def tool_schema(row: dict[str, Any]) -> dict[str, Any]:
    """OpenAI-style tool entry for one granted external capability (skill or MCP service shell)."""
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


def mcp_remote_tool_schema(tool: dict[str, Any], *, server_name: str = "") -> dict[str, Any]:
    """OpenAI-style schema from one MCP tools/list entry."""
    name = str(tool.get("name") or "").strip()
    desc = str(tool.get("description") or "").strip()
    if not desc:
        label = server_name or "granted MCP"
        desc = f"Remote tool from {label}."
    params = tool.get("inputSchema")
    if not isinstance(params, dict):
        params = tool.get("input_schema")
    if not isinstance(params, dict):
        params = {"type": "object", "properties": {}}
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc[:400],
            "parameters": params,
        },
    }


class OutboundMcpClient:
    """JSON-RPC HTTP client: initialize → tools/list → tools/call.

    Inject ``transport`` to fake the wire without HTTP. Errors return
    ``ok: False`` with a reason — never silently marked success.
    """

    def __init__(
        self,
        *,
        timeout: float = MCP_TIMEOUT,
        transport: McpTransport | None = None,
        call_fn: McpCallFn | None = None,
    ) -> None:
        self.timeout = float(timeout)
        self._transport = transport
        self._call_fn = call_fn
        self._next_id = 1
        self._ready: set[str] = set()

    @classmethod
    def from_call_fn(cls, fn: McpCallFn, *, timeout: float = MCP_TIMEOUT) -> OutboundMcpClient:
        """Wrap a legacy (url, tool, args) fake — skips initialize/list on the wire."""
        return cls(timeout=timeout, call_fn=fn)

    def initialize(self, url: str) -> dict[str, Any]:
        endpoint = str(url or "").strip()
        if not endpoint:
            return {"ok": False, "reason": "empty_mcp_entry"}
        if self._call_fn is not None:
            self._ready.add(endpoint)
            return {"ok": True, "skipped": True}
        if endpoint in self._ready:
            return {"ok": True, "already": True}
        reply = self._rpc(
            endpoint,
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL,
                "capabilities": {},
                "clientInfo": dict(MCP_CLIENT_INFO),
            },
        )
        if not reply.get("ok"):
            return reply
        notify = self._notify(endpoint, "notifications/initialized", {})
        if not notify.get("ok"):
            return notify
        self._ready.add(endpoint)
        return {"ok": True, "data": reply.get("result")}

    def list_tools(self, url: str) -> dict[str, Any]:
        endpoint = str(url or "").strip()
        if not endpoint:
            return {"ok": False, "reason": "empty_mcp_entry"}
        if self._call_fn is not None:
            return {"ok": True, "tools": [], "skipped": True}
        ready = self.initialize(endpoint)
        if not ready.get("ok"):
            return ready
        reply = self._rpc(endpoint, "tools/list", {})
        if not reply.get("ok"):
            return reply
        result = reply.get("result")
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return {"ok": False, "reason": "mcp_bad_list", "error": "tools/list missing tools array"}
        cleaned: list[dict[str, Any]] = []
        for item in tools:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            cleaned.append(item)
        return {"ok": True, "tools": cleaned}

    def call_tool(self, url: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        endpoint = str(url or "").strip()
        name = str(tool_name or "").strip()
        if not endpoint:
            return {"ok": False, "reason": "empty_mcp_entry"}
        if not name:
            return {"ok": False, "reason": "empty_mcp_tool"}
        args = arguments if isinstance(arguments, dict) else {"payload": arguments}
        if self._call_fn is not None:
            try:
                result = self._call_fn(endpoint, name, args)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": "mcp_error", "error": str(exc)[:400]}
            return _normalize_call_result(result)
        ready = self.initialize(endpoint)
        if not ready.get("ok"):
            return ready
        reply = self._rpc(endpoint, "tools/call", {"name": name, "arguments": args})
        if not reply.get("ok"):
            return reply
        result = reply.get("result")
        if isinstance(result, dict):
            return {"ok": True, "data": result}
        return {"ok": True, "data": result}

    def _rpc(self, url: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        body = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params if params is not None else {},
        }
        return self._exchange(url, body, expect_result=True)

    def _notify(self, url: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        body = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params if params is not None else {},
        }
        # Notifications may get an empty HTTP body; that still counts as delivered.
        return self._exchange(url, body, expect_result=False, allow_empty=True)

    def _exchange(
        self,
        url: str,
        body: dict[str, Any],
        *,
        expect_result: bool,
        allow_empty: bool = False,
    ) -> dict[str, Any]:
        try:
            if self._transport is not None:
                payload = self._transport(url, body)
            else:
                payload = self._http_post(url, body, allow_empty=allow_empty)
        except httpx.TimeoutException as exc:
            return {"ok": False, "reason": "mcp_timeout", "error": str(exc)[:400]}
        except httpx.HTTPStatusError as exc:
            text = ""
            try:
                text = (exc.response.text or "")[:200]
            except Exception:  # noqa: BLE001
                text = ""
            return {
                "ok": False,
                "reason": "mcp_http_error",
                "status": int(exc.response.status_code),
                "error": text or str(exc)[:400],
            }
        except json.JSONDecodeError as exc:
            return {"ok": False, "reason": "mcp_bad_json", "error": str(exc)[:400]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "mcp_error", "error": str(exc)[:400]}

        if payload is None:
            return {"ok": True} if allow_empty else {
                "ok": False,
                "reason": "mcp_bad_json",
                "error": "empty response",
            }
        if not isinstance(payload, dict):
            return {"ok": False, "reason": "mcp_bad_json", "error": "response is not a JSON object"}
        if payload.get("error") is not None:
            return {"ok": False, "reason": "mcp_remote_error", "error": payload.get("error")}
        if not expect_result:
            return {"ok": True}
        if "result" not in payload:
            return {"ok": False, "reason": "mcp_bad_json", "error": "JSON-RPC response missing result"}
        return {"ok": True, "result": payload.get("result")}

    def _http_post(
        self,
        url: str,
        body: dict[str, Any],
        *,
        allow_empty: bool = False,
    ) -> dict[str, Any] | None:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(url, json=body)
            response.raise_for_status()
            text = (response.text or "").strip()
            if not text:
                if allow_empty:
                    return None
                raise json.JSONDecodeError("Expecting value", "", 0)
            try:
                return response.json()
            except json.JSONDecodeError as exc:
                raise json.JSONDecodeError(exc.msg, exc.doc, exc.pos) from exc


def _normalize_call_result(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        if result.get("ok") is False:
            out = dict(result)
            out.setdefault("reason", "mcp_error")
            return out
        out = dict(result)
        out.setdefault("ok", True)
        return out
    return {"ok": True, "data": result}


class ExternalRegistry:
    """Runtime-scoped registry of proposed / granted outbound tools."""

    def __init__(self) -> None:
        self._rows: dict[str, dict[str, Any]] = {}
        self._skill_runners: dict[str, SkillRunner] = {}
        self._mcp: OutboundMcpClient = OutboundMcpClient()

    def register_skill_runner(self, entry: str, runner: SkillRunner) -> None:
        key = str(entry or "").strip()
        if key:
            self._skill_runners[key] = runner

    def set_mcp_client(self, client: OutboundMcpClient | McpCallFn | None) -> None:
        """Inject outbound MCP client, legacy call-fn, or clear back to default HTTP."""
        if client is None:
            self._mcp = OutboundMcpClient()
            return
        if isinstance(client, OutboundMcpClient):
            self._mcp = client
            return
        if callable(client):
            self._mcp = OutboundMcpClient.from_call_fn(client)  # type: ignore[arg-type]
            return
        raise TypeError("mcp client must be OutboundMcpClient, call fn, or None")

    def set_mcp_transport(self, transport: McpTransport | None) -> None:
        """Inject a fake JSON-RPC transport for full initialize/list/call tests."""
        self._mcp = OutboundMcpClient(transport=transport)

    @property
    def mcp_client(self) -> OutboundMcpClient:
        return self._mcp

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

    def find_mcp_for_remote_tool(self, tool_name: str) -> dict[str, Any] | None:
        needle = str(tool_name or "").strip()
        if not needle:
            return None
        for row in self.list_granted():
            if str(row.get("kind") or "") != "mcp":
                continue
            for tool in row.get("mcp_tools") or []:
                if isinstance(tool, dict) and str(tool.get("name") or "") == needle:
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
        used = set(reserved)
        for row in self.list_granted():
            kind = str(row.get("kind") or "")
            if kind == "mcp":
                remote = row.get("mcp_tools") if isinstance(row.get("mcp_tools"), list) else []
                if remote:
                    server = str(row.get("name") or "")
                    for tool in remote:
                        if not isinstance(tool, dict):
                            continue
                        name = str(tool.get("name") or "").strip()
                        if not name or name in used:
                            continue
                        out.append(mcp_remote_tool_schema(tool, server_name=server))
                        used.add(name)
                    continue
            name = str(row.get("name") or "").strip()
            if not name or name in used:
                continue
            out.append(tool_schema(row))
            used.add(name)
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
            if str(row.get("kind") or "") == "mcp" and not row.get("mcp_tools") and not row.get("mcp_discover_error"):
                self._discover_into(row)
            return {"ok": True, "already_granted": True, "external": public_external(row)}
        row["status"] = "granted"
        row["updated"] = _now()
        if str(row.get("kind") or "") == "mcp":
            self._discover_into(row)
        return {"ok": True, "external": public_external(row)}

    def refresh_mcp_tools(self, name_or_id: str) -> dict[str, Any]:
        """Re-run tools/list for a granted MCP service. Does not change grant status."""
        key = str(name_or_id or "").strip()
        row = self.get(key) or self.find_by_name(key)
        if row is None:
            return {"ok": False, "reason": "unknown_external"}
        if row.get("status") != "granted":
            return {"ok": False, "reason": "need_external_grant", "external": public_external(row)}
        if str(row.get("kind") or "") != "mcp":
            return {"ok": False, "reason": "not_mcp"}
        self._discover_into(row)
        row["updated"] = _now()
        if row.get("mcp_discover_error"):
            return {
                "ok": False,
                "reason": "mcp_discover_failed",
                "error": row.get("mcp_discover_error"),
                "external": public_external(row),
            }
        return {"ok": True, "external": public_external(row), "tools": list(row.get("mcp_tools") or [])}

    def call(self, name_or_id: str, payload: Any = None) -> dict[str, Any]:
        key = str(name_or_id or "").strip()
        row = self.get(key) or self.find_by_name(key)
        remote_tool: str | None = None
        if row is None:
            row = self.find_mcp_for_remote_tool(key)
            if row is not None:
                remote_tool = key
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
            return self._call_mcp(row, arguments, remote_tool=remote_tool)
        return {"ok": False, "reason": "bad_external_kind"}

    def is_granted_name(self, name: str) -> bool:
        row = self.find_by_name(name)
        if row and row.get("status") == "granted":
            return True
        return self.find_mcp_for_remote_tool(name) is not None

    def _discover_into(self, row: dict[str, Any]) -> None:
        url = str(row.get("entry") or "").strip()
        listed = self._mcp.list_tools(url)
        if not listed.get("ok"):
            row["mcp_tools"] = []
            row["mcp_discover_error"] = {
                "reason": listed.get("reason") or "mcp_discover_failed",
                "error": listed.get("error"),
                "status": listed.get("status"),
            }
            return
        row["mcp_tools"] = list(listed.get("tools") or [])
        row["mcp_discover_error"] = None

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

    def _call_mcp(
        self,
        row: dict[str, Any],
        arguments: dict[str, Any],
        *,
        remote_tool: str | None = None,
    ) -> dict[str, Any]:
        url = str(row.get("entry") or "").strip()
        if not url:
            return {"ok": False, "reason": "empty_mcp_entry"}
        tool_name, call_args = _resolve_mcp_call(row, arguments, remote_tool=remote_tool)
        if not tool_name:
            return {"ok": False, "reason": "empty_mcp_tool"}
        try:
            result = self._mcp.call_tool(url, tool_name, call_args)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "mcp_error", "error": str(exc)[:400]}
        if isinstance(result, dict):
            out = dict(result)
            if out.get("ok") is False:
                out["external"] = public_external(row)
                out["tool"] = tool_name
                return out
            out.setdefault("ok", True)
            out["external"] = public_external(row)
            out["tool"] = tool_name
            return out
        return {"ok": True, "data": result, "external": public_external(row), "tool": tool_name}


def _resolve_mcp_call(
    row: dict[str, Any],
    arguments: dict[str, Any],
    *,
    remote_tool: str | None,
) -> tuple[str, dict[str, Any]]:
    args = dict(arguments or {})
    if remote_tool:
        return remote_tool, args
    nested = args.get("payload") if isinstance(args.get("payload"), dict) else None
    for key in ("tool", "mcp_tool", "remote_tool"):
        if key in args and str(args.get(key) or "").strip():
            name = str(args.pop(key)).strip()
            if isinstance(args.get("arguments"), dict):
                return name, dict(args.get("arguments") or {})
            if nested is not None and len(args) == 1:
                return name, dict(nested)
            args.pop("payload", None)
            return name, args
    if nested is not None and set(args.keys()) <= {"payload"}:
        return str(row.get("name") or "").strip(), dict(nested)
    return str(row.get("name") or "").strip(), args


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
