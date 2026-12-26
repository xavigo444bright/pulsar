from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from pulsar import __version__
from pulsar.config import Settings
from pulsar.mcp_server import FORBIDDEN, TOOLS, mcp_call, mcp_json_tools, mcp_manifest
from pulsar.mcp_stdio import DEFAULT_PROTOCOL_VERSION, handle_jsonrpc_message, serve_stdio
from pulsar.runtime import build_runtime


def _make_runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "pulsar.db",
        pulsar_data_dir=tmp_path,
        pulsar_mcp_token="",
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _decode_tool_payload(resp: dict[str, Any]) -> dict[str, Any]:
    assert resp["jsonrpc"] == "2.0"
    result = resp["result"]
    assert result["isError"] is False
    content = result["content"]
    assert isinstance(content, list) and len(content) == 1
    assert content[0]["type"] == "text"
    return json.loads(content[0]["text"])


def test_protocol_lifecycle_and_lazy_runtime():
    called = {"count": 0}

    def _fail_if_called():
        called["count"] += 1
        raise AssertionError("runtime_getter must not be invoked during initialize/ping/tools/list")

    # initialize 支持 2024-11-05 / 2025-03-26 / 2025-06-18 并对未知版本回落默认值
    for req_ver, expected_ver in [
        ("2024-11-05", "2024-11-05"),
        ("2025-03-26", "2025-03-26"),
        ("2025-06-18", "2025-06-18"),
        ("2099-01-01", DEFAULT_PROTOCOL_VERSION),
    ]:
        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": req_ver},
            },
            _fail_if_called,
        )
        assert resp is not None
        assert resp["id"] == 1
        res = resp["result"]
        assert res["protocolVersion"] == expected_ver
        assert res["capabilities"] == {"tools": {"listChanged": False}}
        assert res["serverInfo"] == {"name": "pulsar", "version": __version__}
        assert isinstance(res["instructions"], str) and res["instructions"]

    # notifications/initialized 及所有无 id 通知静默返回 None
    assert (
        handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            _fail_if_called,
        )
        is None
    )
    assert (
        handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 9}},
            _fail_if_called,
        )
        is None
    )

    # ping（含 id == 0 边界）
    ping_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 0, "method": "ping"}, _fail_if_called)
    assert ping_resp == {"jsonrpc": "2.0", "id": 0, "result": {}}

    # tools/list 返回合法 JSON Schema 且不含任何禁用工具
    list_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, _fail_if_called)
    assert list_resp is not None
    tools = list_resp["result"]["tools"]
    assert len(tools) == len(TOOLS)
    names = {t["name"] for t in tools}
    assert names.isdisjoint(FORBIDDEN)
    expected_new = {
        "screen_universe_alpha",
        "explore_alpha_dsl",
        "explore_cross_sectional",
        "train_rolling_model",
        "warehouse_audit",
        "datawarehouse_page",
        "tape_coverage",
        "gaps_tail",
        "llm_status",
        "llm_usage",
        "run_agent_evals",
    }
    assert expected_new.issubset(names)

    valid_types = {"string", "integer", "number", "boolean", "array", "object"}
    for tool in tools:
        assert isinstance(tool["name"], str) and tool["name"]
        assert isinstance(tool["description"], str) and tool["description"]
        schema = tool["inputSchema"]
        assert schema["type"] == "object"
        props = schema["properties"]
        req = schema["required"]
        assert isinstance(props, dict)
        assert isinstance(req, list)
        for req_key in req:
            assert req_key in props, f"{tool['name']} required field {req_key} missing from properties"
        for prop_name, prop_spec in props.items():
            assert isinstance(prop_spec, dict), f"{tool['name']}.{prop_name} schema must be object"
            assert prop_spec.get("type") in valid_types
            assert isinstance(prop_spec.get("description"), str) and prop_spec["description"]
            if prop_spec["type"] == "array":
                assert isinstance(prop_spec.get("items"), dict)

    # 未知带 id 方法返回 -32601
    unknown_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 3, "method": "resources/list"}, _fail_if_called)
    assert unknown_resp is not None
    assert unknown_resp["id"] == 3
    assert unknown_resp["error"]["code"] == -32601

    # 非法 JSON 返回 -32700
    bad_json_resp = handle_jsonrpc_message("{not valid json", _fail_if_called)
    assert bad_json_resp is not None
    assert bad_json_resp["id"] is None
    assert bad_json_resp["error"]["code"] == -32700

    # 以上全部请求都不应触发懒加载构建 Runtime
    assert called["count"] == 0


def test_tools_call_read_and_research_tools(tmp_path: Path):
    rt = _make_runtime(tmp_path)
    try:
        # 写入一个包含明文 api_key 的 llm.json，确保 llm_status 绝不泄露任何密钥
        secret_key = "sk-test-super-secret-value-99887766"
        llm_file = tmp_path / "llm.json"
        llm_file.write_text(
            json.dumps(
                {
                    "version": 2,
                    "active": {"provider": "deepseek", "model": "deepseek-chat"},
                    "profiles": {
                        "deepseek": {
                            "api_key": secret_key,
                            "base_url": "https://api.deepseek.com/v1",
                            "model": "deepseek-chat",
                            "source": "byok",
                        }
                    },
                    "routing": {"fast": "deepseek:deepseek-chat", "reasoning": "", "auto_subagent": True},
                }
            ),
            encoding="utf-8",
        )

        # 1. overview
        ov_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "overview", "arguments": {}}},
            lambda: rt,
        )
        ov = _decode_tool_payload(ov_resp)
        assert {s["id"] for s in ov["sleeves"]} == {"crypto_spot", "us_equity", "us_future"}
        assert ov["orders"] == []
        assert ov["fills"] == []

        # 2. warehouse_audit
        wa_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "warehouse_audit", "arguments": {}}},
            lambda: rt,
        )
        wa = _decode_tool_payload(wa_resp)
        assert wa["placed_fills"] is False
        assert wa["live_enabled"] is False
        assert len(wa["sleeves"]) == 3

        # 3. datawarehouse_page / tape_coverage / gaps_tail
        dw_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "datawarehouse_page", "arguments": {"limit": 5}},
            },
            lambda: rt,
        )
        dw = _decode_tool_payload(dw_resp)
        assert "sleeves" in dw

        cov_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {"name": "tape_coverage", "arguments": {"sleeve_id": "us_equity"}},
            },
            lambda: rt,
        )
        cov = _decode_tool_payload(cov_resp)
        assert cov["sleeve_id"] == "us_equity"

        gaps_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {"name": "gaps_tail", "arguments": {"sleeve_id": "crypto_spot", "limit": 4}},
            },
            lambda: rt,
        )
        gaps = _decode_tool_payload(gaps_resp)
        assert gaps["sleeve_id"] == "crypto_spot"

        # 4. screen_universe_alpha（纯本地离线沙箱，不下单）
        screen_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 15,
                "method": "tools/call",
                "params": {
                    "name": "screen_universe_alpha",
                    "arguments": {
                        "sleeve_id": "crypto_spot",
                        "expr": "ts_mean(close, 5) / close - 1",
                        "hypothesis": "短期均线偏离初筛测试",
                        "sample_size": 3,
                        "mode": "stratified",
                    },
                },
            },
            lambda: rt,
        )
        screen_data = _decode_tool_payload(screen_resp)
        assert isinstance(screen_data, dict)
        assert screen_data.get("sleeve_id") == "crypto_spot"

        # 5. llm_status（零明文 api_key 泄露）
        llm_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 16, "method": "tools/call", "params": {"name": "llm_status", "arguments": {}}},
            lambda: rt,
        )
        raw_text = llm_resp["result"]["content"][0]["text"]
        assert secret_key not in raw_text
        assert '"api_key"' not in raw_text
        llm_data = _decode_tool_payload(llm_resp)
        assert "routing" in llm_data
        assert "catalog" in llm_data
        assert "active_ref" in llm_data

        # 6. llm_usage
        usage_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 17,
                "method": "tools/call",
                "params": {"name": "llm_usage", "arguments": {"days": 7}},
            },
            lambda: rt,
        )
        usage_data = _decode_tool_payload(usage_resp)
        assert usage_data.get("days") == 7 or "window" in usage_data or "total" in usage_data

        # 7. run_agent_evals（固定 persist=False，绝不写入评测库）
        eval_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 18,
                "method": "tools/call",
                "params": {"name": "run_agent_evals", "arguments": {"layer": "kernel"}},
            },
            lambda: rt,
        )
        eval_data = _decode_tool_payload(eval_resp)
        assert eval_data["ok"] is True
        assert eval_data["passed"] is True
        assert eval_data["live_enabled"] is False
        assert rt.db.list_eval_runs(limit=10) == []

        # 8. explore_alpha_dsl / explore_cross_sectional / train_rolling_model 正常调用与缺参错误处理
        dsl_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 19,
                "method": "tools/call",
                "params": {
                    "name": "explore_alpha_dsl",
                    "arguments": {
                        "sleeve_id": "crypto_spot",
                        "expr": "ts_mean(close, 5) / close - 1",
                        "hypothesis": "单标的离线试算验证",
                    },
                },
            },
            lambda: rt,
        )
        dsl_data = _decode_tool_payload(dsl_resp)
        assert isinstance(dsl_data, dict)
        assert dsl_data.get("sleeve_id") == "crypto_spot"

        cs_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {
                    "name": "explore_cross_sectional",
                    "arguments": {
                        "sleeve_id": "crypto_spot",
                        "expr": "cs_rank(ts_mean(close, 5) / close - 1)",
                        "hypothesis": "横截面离线试算验证",
                    },
                },
            },
            lambda: rt,
        )
        cs_data = _decode_tool_payload(cs_resp)
        assert isinstance(cs_data, dict)
        assert cs_data.get("sleeve_id") == "crypto_spot"

        ml_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {
                    "name": "train_rolling_model",
                    "arguments": {
                        "sleeve_id": "crypto_spot",
                        "feature_exprs": ["ts_mean(close, 5) / close - 1"],
                        "model_type": "ridge",
                        "eval_mode": "single",
                        "sample_size": 2,
                        "symbols": ["BTCUSDT", "ETHUSDT"],
                    },
                },
            },
            lambda: rt,
        )
        ml_data = _decode_tool_payload(ml_resp)
        assert isinstance(ml_data, dict)

        bad_resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 22,
                "method": "tools/call",
                "params": {"name": "train_rolling_model", "arguments": {"sleeve_id": "crypto_spot"}},
            },
            lambda: rt,
        )
        assert bad_resp["result"]["isError"] is True
    finally:
        rt.db.close()


def test_forbidden_tools_rejected_and_paper_only(tmp_path: Path):
    rt = _make_runtime(tmp_path)
    try:
        forbidden_targets = [
            "place_live_order",
            "enable_live",
            "trip_kill",
            "run_shell",
            "maintain_warehouse",
            "grant_sandbox_reset",
        ]
        manifest = mcp_manifest()
        for name in forbidden_targets:
            assert name in FORBIDDEN
            assert name in manifest["forbidden"]
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": f"deny-{name}",
                    "method": "tools/call",
                    "params": {"name": name, "arguments": {}},
                },
                lambda: rt,
            )
            assert resp is not None
            assert resp["id"] == f"deny-{name}"
            assert resp["result"]["isError"] is True
            assert "PermissionError" in resp["result"]["content"][0]["text"]
            with pytest.raises(PermissionError):
                mcp_call(rt, name, {}, token_scope="paper")

        assert rt.settings.live_enabled() is False
        ov = rt.overview()
        assert ov["orders"] == []
        assert ov["fills"] == []
    finally:
        rt.db.close()


def test_serve_stdio_stdout_isolation_and_bad_json_recovery(tmp_path: Path, monkeypatch):
    # 故意让工具内部往 stdout 打印噪音，验证 proto_out 帧完全洁净
    import pulsar.mcp_stdio as mod

    real_mcp_call = mod.mcp_call

    def _noisy_mcp_call(runtime, tool, arguments, token_scope="paper"):
        print("NOISY_STDOUT_LEAK_MUST_GO_TO_STDERR")
        return real_mcp_call(runtime, tool, arguments, token_scope=token_scope)

    monkeypatch.setattr(mod, "mcp_call", _noisy_mcp_call)

    lines = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        "{corrupted_json_line",
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "warehouse_audit", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping"}),
    ]
    fake_in = io.StringIO("\n".join(lines) + "\n")
    fake_out = io.StringIO()
    rc = serve_stdio(
        data_dir=tmp_path,
        db_path=tmp_path / "p.db",
        stdin=fake_in,
        stdout=fake_out,
    )
    assert rc == 0

    out_lines = [ln for ln in fake_out.getvalue().splitlines() if ln.strip()]
    # 5 条输入中 1 条是 notification，故严格输出 4 行纯净 JSON-RPC 帧
    assert len(out_lines) == 4
    frames = [json.loads(ln) for ln in out_lines]
    assert "NOISY_STDOUT_LEAK_MUST_GO_TO_STDERR" not in fake_out.getvalue()
    assert frames[0]["id"] == 1
    assert frames[0]["result"]["protocolVersion"] == "2025-03-26"
    assert frames[1]["error"]["code"] == -32700
    assert frames[2]["id"] == 2
    assert frames[2]["result"]["isError"] is False
    audit_payload = json.loads(frames[2]["result"]["content"][0]["text"])
    assert audit_payload["live_enabled"] is False
    assert frames[3] == {"jsonrpc": "2.0", "id": 3, "result": {}}


def test_subprocess_e2e_mcp_stdio(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "pulsar.db"

    env = dict(os.environ)
    env["PULSAR_DATA_DIR"] = str(data_dir)
    env["PULSAR_DB_PATH"] = str(db_path)

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "pulsar.mcp_stdio",
            "--data-dir",
            str(data_dir),
            "--db-path",
            str(db_path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )

    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "warehouse_audit", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "place_live_order", "arguments": {}}},
    ]
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    stdout_text, stderr_text = proc.communicate(payload, timeout=30)
    assert proc.returncode == 0, f"stderr={stderr_text}"

    raw_lines = [ln for ln in stdout_text.splitlines() if ln.strip()]
    # 5 条请求里 1 条是 notification，stdout 必须严格只有 4 行合法 JSON-RPC 2.0 帧
    assert len(raw_lines) == 4, f"stdout={stdout_text!r}\nstderr={stderr_text!r}"
    frames = [json.loads(ln) for ln in raw_lines]
    for frame in frames:
        assert frame.get("jsonrpc") == "2.0"

    assert frames[0]["id"] == 1
    assert frames[0]["result"]["protocolVersion"] == "2025-06-18"
    assert frames[0]["result"]["serverInfo"]["name"] == "pulsar"

    assert frames[1]["id"] == 2
    listed_names = {t["name"] for t in frames[1]["result"]["tools"]}
    assert "warehouse_audit" in listed_names
    assert "screen_universe_alpha" in listed_names
    assert "llm_status" in listed_names
    assert "place_live_order" not in listed_names

    assert frames[2]["id"] == 3
    assert frames[2]["result"]["isError"] is False
    audit_body = json.loads(frames[2]["result"]["content"][0]["text"])
    assert audit_body["placed_fills"] is False
    assert audit_body["live_enabled"] is False
    assert len(audit_body["sleeves"]) == 3

    assert frames[3]["id"] == 4
    assert frames[3]["result"]["isError"] is True
    assert "PermissionError" in frames[3]["result"]["content"][0]["text"]


def test_cli_mcp_stdio_subcommand_e2e(tmp_path: Path):
    data_dir = tmp_path / "cli_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "pulsar.db"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "pulsar.cli",
            "mcp-stdio",
            "--data-dir",
            str(data_dir),
            "--db-path",
            str(db_path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "warehouse_audit", "arguments": {}}},
    ]
    stdout_text, stderr_text = proc.communicate(
        "\n".join(json.dumps(r) for r in requests) + "\n",
        timeout=30,
    )
    assert proc.returncode == 0, f"stderr={stderr_text}"
    lines = [ln for ln in stdout_text.splitlines() if ln.strip()]
    assert len(lines) == 2
    f0, f1 = json.loads(lines[0]), json.loads(lines[1])
    assert f0["id"] == 1 and f0["result"]["serverInfo"]["name"] == "pulsar"
    assert f1["id"] == 2 and f1["result"]["isError"] is False
    assert json.loads(f1["result"]["content"][0]["text"])["live_enabled"] is False
