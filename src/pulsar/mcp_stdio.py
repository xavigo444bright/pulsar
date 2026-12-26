"""标准 JSON-RPC 2.0 MCP over stdio 服务。纯纸面/只读/离线研究，绝不开主网、绝不下单。"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, TextIO

from pulsar import __version__
from pulsar.mcp_server import mcp_call, mcp_json_tools

if TYPE_CHECKING:
    from pulsar.runtime import Runtime

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-03-26"

_SERVER_INSTRUCTIONS = (
    "Pulsar 纸面优先量化研究、数据后台自检与多模型用量只读 MCP 服务。"
    "主网保持关闭，绝不暴露下单、主网开关、停机限额、改写数仓、执行 shell 或授权类工具。"
)

_SECRET_PATTERNS = (
    re.compile(r"\b(?:sk|xai|gsk|grok|rk|pk)-[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{16,}\b"),
    re.compile(r"(?i)(api[_-]?key|api[_-]?secret|password|secret)\s*[=:]\s*['\"]?[^\s'\",;]+"),
)


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _sanitize_text(text: str) -> str:
    cleaned = str(text or "")
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def _tool_error_result(req_id: Any, message: str) -> dict[str, Any]:
    return _jsonrpc_result(
        req_id,
        {
            "content": [{"type": "text", "text": _sanitize_text(message)}],
            "isError": True,
        },
    )


def _negotiate_protocol(params: Any) -> str:
    if isinstance(params, dict):
        requested = str(params.get("protocolVersion") or "").strip()
        if requested in SUPPORTED_PROTOCOL_VERSIONS:
            return requested
    return DEFAULT_PROTOCOL_VERSION


def handle_jsonrpc_message(
    raw_msg: str | bytes | dict[str, Any],
    runtime_getter: Callable[[], Runtime],
) -> dict[str, Any] | None:
    """处理单条 JSON-RPC 2.0 请求或通知；通知返回 None，不发任何响应。"""
    if isinstance(raw_msg, (str, bytes)):
        try:
            msg = json.loads(raw_msg)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _jsonrpc_error(None, -32700, "Parse error: invalid JSON")
    elif isinstance(raw_msg, dict):
        msg = raw_msg
    else:
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")

    if not isinstance(msg, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")

    has_id = "id" in msg
    req_id = msg.get("id")
    method = msg.get("method")

    if not isinstance(method, str) or not method.strip():
        if not has_id:
            return None
        return _jsonrpc_error(req_id, -32600, "Invalid Request: missing method")

    # 所有无 id 的 JSON-RPC 通知（如 notifications/initialized）静默接收，不发任何响应。
    if not has_id:
        return None

    params = msg.get("params")

    if method == "initialize":
        version = _negotiate_protocol(params)
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "pulsar", "version": __version__},
                "instructions": _SERVER_INSTRUCTIONS,
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": mcp_json_tools()})

    if method == "tools/call":
        if not isinstance(params, dict):
            return _tool_error_result(req_id, "tools/call params must be a JSON object")
        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            return _tool_error_result(req_id, "tools/call requires a non-empty tool name")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _tool_error_result(req_id, "tools/call arguments must be a JSON object")

        try:
            with contextlib.redirect_stdout(sys.stderr):
                rt = runtime_getter()
                result = mcp_call(rt, name.strip(), arguments, token_scope="paper")
        except PermissionError as exc:
            return _tool_error_result(req_id, f"PermissionError: {exc}")
        except KeyError as exc:
            return _tool_error_result(req_id, f"Unknown tool or missing argument: {exc}")
        except ValueError as exc:
            return _tool_error_result(req_id, f"Invalid arguments: {exc}")
        except Exception as exc:  # noqa: BLE001
            return _tool_error_result(req_id, f"Tool execution error ({type(exc).__name__}): {exc}")

        payload_text = json.dumps(result, ensure_ascii=False, default=str)
        return _jsonrpc_result(
            req_id,
            {
                "content": [{"type": "text", "text": payload_text}],
                "isError": False,
            },
        )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def _build_lazy_runtime_getter(
    data_dir: str | Path | None = None,
    db_path: str | Path | None = None,
) -> tuple[Callable[[], Runtime], list[Any]]:
    runtime_box: list[Any] = []

    def _get_runtime() -> Runtime:
        if not runtime_box:
            with contextlib.redirect_stdout(sys.stderr):
                from pulsar.config import get_settings
                from pulsar.runtime import build_runtime

                settings = get_settings()
                updates: dict[str, Any] = {}
                if data_dir is not None:
                    updates["pulsar_data_dir"] = Path(data_dir)
                if db_path is not None:
                    updates["pulsar_db_path"] = Path(db_path)
                if updates:
                    settings = settings.model_copy(update=updates)
                runtime_box.append(build_runtime(settings, db_path=settings.pulsar_db_path))
        return runtime_box[0]

    return _get_runtime, runtime_box


def serve_stdio(
    data_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """运行标准 JSON-RPC 2.0 MCP stdio 循环，直到 stdin EOF。"""
    proto_in = stdin if stdin is not None else sys.stdin
    proto_out = stdout if stdout is not None else sys.stdout
    runtime_getter, runtime_box = _build_lazy_runtime_getter(data_dir=data_dir, db_path=db_path)

    # 全程隔离 sys.stdout -> sys.stderr，仅向 proto_out 写纯净 JSON-RPC 2.0 行帧。
    try:
        with contextlib.redirect_stdout(sys.stderr):
            for raw_line in proto_in:
                if not raw_line.strip():
                    continue
                response = handle_jsonrpc_message(raw_line, runtime_getter)
                if response is not None:
                    proto_out.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
                    proto_out.flush()
    finally:
        if runtime_box:
            try:
                runtime_box[0].db.close()
            except Exception:  # noqa: BLE001
                pass
    return 0


def _cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pulsar-mcp-stdio",
        description="Pulsar standard JSON-RPC 2.0 MCP server over stdio (paper/read-only).",
    )
    parser.add_argument("--data-dir", dest="data_dir", default=None, help="Override PULSAR_DATA_DIR")
    parser.add_argument("--db-path", dest="db_path", default=None, help="Override PULSAR_DB_PATH")
    args = parser.parse_args(argv)
    if args.data_dir:
        os.environ["PULSAR_DATA_DIR"] = str(args.data_dir)
    if args.db_path:
        os.environ["PULSAR_DB_PATH"] = str(args.db_path)
    return serve_stdio(data_dir=args.data_dir, db_path=args.db_path)


if __name__ == "__main__":
    raise SystemExit(_cli_main())
