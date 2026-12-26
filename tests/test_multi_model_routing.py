"""多模型选择、跨底座隔离、任务分流与用量统计的后端契约测试。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from pulsar.agents.compress import _canonical_model, model_context_budget
from pulsar.agents.progressive import group_rules_block
from pulsar.agents.pulse import TOOLS
from pulsar.agents.workers import MAX_ROUNDS, WORKER_DENY, infer_worker_tier, run_worker
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.decision.llm_judge import LLMJudgeDecisionPort
from pulsar.decision.rules import RuleDecisionPort
from pulsar.llm import (
    DEEPSEEK_BASE_URL,
    GEMINI_BASE_URL,
    GROK_BASE_URL,
    OPENROUTER_BASE_URL,
    defaulted_base_url,
    format_model_ref,
    parse_llm_usage,
    parse_model_ref,
    resolve_llm,
)
from pulsar.llm_config import (
    delete_llm_profile,
    read_llm_file,
    resolve_llm_ref,
    resolve_tier_endpoint,
    save_llm,
    save_llm_routing,
)
from pulsar.ports.decision import DecisionRequest, Question
from pulsar.runtime import build_runtime

KEY_GEMINI = "AIza-gemini-secret-1111"
KEY_GROK = "xai-grok-secret-2222"
KEY_DEEPSEEK = "sk-deepseek-secret-3333"
KEY_OPENROUTER = "sk-or-openrouter-secret-4444"
KEY_CURSOR = "grok_cursor_secret_5555"
ALL_SECRETS = (KEY_GEMINI, KEY_GROK, KEY_DEEPSEEK, KEY_OPENROUTER, KEY_CURSOR)


def _make_runtime(tmp_path: Path, **extra: Any):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_chat_backend", "auto")
    extra.setdefault("pulsar_llm_provider", "auto")
    extra.setdefault("pulsar_llm_api_key", "")
    extra.setdefault("pulsar_llm_model", "")
    extra.setdefault("pulsar_llm_base_url", GROK_BASE_URL)
    extra.setdefault("pulsar_deepseek_api_key", "")
    extra.setdefault("pulsar_deepseek_model", "")
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _assert_no_secrets(payload: Any) -> None:
    blob = json.dumps(payload, ensure_ascii=False, default=str)
    for secret in ALL_SECRETS:
        assert secret not in blob


def test_parse_and_format_model_ref_and_defaulted_base():
    assert parse_model_ref(None) == ("", "")
    assert parse_model_ref("") == ("", "")
    assert parse_model_ref("rules") == ("rules", "")
    assert parse_model_ref("RULES") == ("rules", "")
    assert parse_model_ref("gemini:gemini-2.5-pro") == ("gemini", "gemini-2.5-pro")
    assert parse_model_ref("openrouter:anthropic/claude-sonnet-4") == ("openrouter", "anthropic/claude-sonnet-4")
    assert parse_model_ref("compatible:ollama:qwen3") == ("compatible", "ollama:qwen3")
    assert parse_model_ref("deepseek-chat") == ("", "deepseek-chat")
    assert parse_model_ref("ollama:qwen3") == ("", "ollama:qwen3")

    assert format_model_ref("rules", "") == "rules"
    assert format_model_ref("gemini", "") == "rules"
    assert format_model_ref("gemini", "gemini-2.5-pro") == "gemini:gemini-2.5-pro"
    assert format_model_ref("openrouter", "anthropic/claude-sonnet-4") == "openrouter:anthropic/claude-sonnet-4"

    assert defaulted_base_url("", GEMINI_BASE_URL) == GEMINI_BASE_URL
    assert defaulted_base_url(GROK_BASE_URL, OPENROUTER_BASE_URL) == OPENROUTER_BASE_URL
    assert defaulted_base_url("https://relay.example/v1/chat/completions", GEMINI_BASE_URL) == "https://relay.example/v1"


def test_multi_provider_coexistence_v1_migration_and_zero_key_leak(tmp_path: Path, monkeypatch):
    # 1) 写入 v1 平面配置，验证自动迁移到 v2 且兼容启动加载
    v1_file = tmp_path / "llm.local.json"
    v1_file.write_text(
        json.dumps(
            {
                "provider": "deepseek",
                "api_key": KEY_DEEPSEEK,
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
            }
        ),
        encoding="utf-8",
    )
    rt = _make_runtime(tmp_path)
    migrated = read_llm_file(rt.settings)
    assert migrated["version"] == 2
    assert migrated["active"] == {"provider": "deepseek", "model": "deepseek-chat"}
    assert migrated["routing"] == {"fast": "", "reasoning": "", "auto_subagent": True}
    assert migrated["profiles"]["deepseek"]["api_key"] == KEY_DEEPSEEK
    assert migrated["profiles"]["deepseek"]["source"] == "byok"

    client = TestClient(create_app(rt))

    # 2) 依次保存 Gemini、Grok（activate=False 不切 active）、OpenRouter，互不覆盖
    r_gem = client.put(
        "/v1/llm",
        json={
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": [
                {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
                {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
            ],
        },
    )
    assert r_gem.status_code == 200
    _assert_no_secrets(r_gem.json())
    assert r_gem.json()["llm"]["active_ref"] == "gemini:gemini-2.5-pro"

    r_grok = client.put(
        "/v1/llm",
        json={
            "provider": "grok",
            "api_key": KEY_GROK,
            "model": "grok-4",
            "models": ["grok-4", "grok-3-mini"],
            "activate": False,
        },
    )
    assert r_grok.status_code == 200
    _assert_no_secrets(r_grok.json())
    # activate=False 不覆盖当前 active（仍停在 Gemini）
    assert r_grok.json()["llm"]["active_ref"] == "gemini:gemini-2.5-pro"

    r_or = client.put(
        "/v1/llm",
        json={
            "provider": "openrouter",
            "api_key": KEY_OPENROUTER,
            "model": "anthropic/claude-sonnet-4",
            "models": [{"id": "anthropic/claude-sonnet-4", "label": "Claude Sonnet 4"}],
            "activate": False,
        },
    )
    assert r_or.status_code == 200
    _assert_no_secrets(r_or.json())

    # 3) 验证 4 个底座在磁盘与公开视图中完整并存，且零泄露
    disk = json.loads(v1_file.read_text(encoding="utf-8"))
    assert disk["version"] == 2
    assert set(disk["profiles"].keys()) == {"deepseek", "gemini", "grok", "openrouter"}

    form_resp = client.get("/v1/llm")
    assert form_resp.status_code == 200
    form = form_resp.json()
    _assert_no_secrets(form)
    assert form["active_ref"] == "gemini:gemini-2.5-pro"
    assert form["profiles"]["gemini"]["key_hint"] == "已保存 · 1111"
    assert form["profiles"]["grok"]["key_hint"] == "已保存 · 2222"
    assert form["profiles"]["deepseek"]["key_hint"] == "已保存 · 3333"
    assert form["profiles"]["openrouter"]["key_hint"] == "已保存 · 4444"
    for prof in form["profiles"].values():
        assert "api_key" not in prof
    catalog_refs = [item["ref"] for item in form["catalog"]]
    assert "grok:grok-4" in catalog_refs
    assert "deepseek:deepseek-chat" in catalog_refs
    assert "gemini:gemini-2.5-pro" in catalog_refs
    assert "gemini:gemini-2.5-flash" in catalog_refs
    assert "openrouter:anthropic/claude-sonnet-4" in catalog_refs

    ov_resp = client.get("/v1/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    _assert_no_secrets(ov)
    assert ov["llm"]["active_ref"] == "gemini:gemini-2.5-pro"
    assert len(ov["llm"]["catalog"]) == len(form["catalog"])

    # 4) list_models 不传入 api_key 时只用目标底座自己的钥匙，绝不误用其他底座的钥匙
    seen_auth: list[tuple[str, str]] = []

    class Resp:
        status_code = 200

        def json(self):
            return {"data": [{"id": "grok-4"}]}

    def fake_get(url, headers=None, timeout=None, auth=None):
        seen_auth.append((url, (headers or {}).get("Authorization", "")))
        return Resp()

    monkeypatch.setattr(httpx, "get", fake_get)
    res_grok = rt.list_models({"provider": "grok"})
    assert res_grok["ok"] is True
    assert seen_auth == [(f"{GROK_BASE_URL}/models", f"Bearer {KEY_GROK}")]

    # compatible 底座没存过钥匙：必须报 missing_key，绝不借用 Gemini/Grok 的钥匙
    res_compat = rt.list_models({"provider": "compatible", "base_url": "https://relay.example/v1"})
    assert res_compat["ok"] is False
    assert res_compat["reason"] == "missing_key"

    # 5) 切回 rules 保留全部底座钥匙
    r_rules = client.put("/v1/llm", json={"provider": "rules"})
    assert r_rules.status_code == 200
    _assert_no_secrets(r_rules.json())
    assert r_rules.json()["llm"]["active_ref"] == "rules"
    disk_after_rules = json.loads(v1_file.read_text(encoding="utf-8"))
    assert set(disk_after_rules["profiles"].keys()) == {"deepseek", "gemini", "grok", "openrouter"}


def test_switch_active_updates_current_session_while_old_session_routes_cross_provider(
    tmp_path: Path, monkeypatch
):
    rt = _make_runtime(tmp_path)
    save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": ["gemini-2.5-pro", "gemini-2.5-flash"],
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "grok",
            "api_key": KEY_GROK,
            "model": "grok-4",
            "models": ["grok-4"],
            "activate": False,
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "compatible",
            "api_key": KEY_CURSOR,
            "base_url": "https://api.cursor.com",
            "model": "composer-2",
            "activate": False,
        },
    )
    client = TestClient(create_app(rt))

    # 老会话在 Gemini 下创建，自动记录 gemini:gemini-2.5-pro
    s_old = rt.create_session(title="老会话-Gemini")["session"]
    assert s_old["model"] == "gemini:gemini-2.5-pro"

    # 新会话在切到 Grok 时同步更新
    s_cur = rt.create_session(title="当前会话")["session"]
    sw = client.put(
        "/v1/llm/active",
        json={"ref": "grok:grok-4-fast", "session_id": s_cur["id"]},
    )
    assert sw.status_code == 200
    body = sw.json()
    _assert_no_secrets(body)
    assert body["active_ref"] == "grok:grok-4-fast"
    assert body["llm"]["provider"] == "grok"
    assert body["llm"]["model"] == "grok-4-fast"
    # 新模型自动补入 grok 的 models 列表
    grok_ids = [m["id"] for m in body["llm"]["profiles"]["grok"]["models"]]
    assert "grok-4-fast" in grok_ids

    # 当前会话已更新为 grok:grok-4-fast，老会话仍保留 gemini:gemini-2.5-pro
    assert rt.db.get_chat_session(s_cur["id"])["model"] == "grok:grok-4-fast"
    assert rt.db.get_chat_session(s_old["id"])["model"] == "gemini:gemini-2.5-pro"

    # 不可对话底座拒绝切换
    bad_cursor = client.put("/v1/llm/active", json={"ref": "compatible:composer-2"})
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["detail"] == "not_chat_ready"

    # 未配置底座拒绝跨底座错发
    assert resolve_llm_ref(rt.settings, "openrouter:anthropic/claude-sonnet-4") is None
    bad_unconf = client.put("/v1/llm/active", json={"ref": "openrouter:anthropic/claude-sonnet-4"})
    assert bad_unconf.status_code == 400
    assert bad_unconf.json()["detail"] == "provider_not_configured"

    # 拦截 HTTP 请求验证跨底座路由：老会话发往 Gemini，当前会话发往 Grok
    captured: list[dict[str, Any]] = []

    class FakeStream:
        status_code = 200

        def __init__(self, reply_text: str):
            self._lines = [
                "data: " + json.dumps({"choices": [{"delta": {"content": reply_text}}]}, ensure_ascii=False),
                "data: [DONE]",
            ]

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            model_name = str((json or {}).get("model") or "")
            captured.append(
                {
                    "url": url,
                    "auth": (headers or {}).get("Authorization", ""),
                    "model": model_name,
                }
            )
            tag = "Gemini通道" if "gemini" in model_name else "Grok通道"
            return FakeStream(f"已收到问候，来自{tag}。")

        def post(self, *a, **k):
            raise AssertionError("stream expected")

    monkeypatch.setattr(httpx, "Client", FakeClient)

    res_old = rt.handle_chat("你好", session_id=s_old["id"])
    assert "Gemini通道" in res_old["reply"]
    res_cur = rt.handle_chat("你好", session_id=s_cur["id"])
    assert "Grok通道" in res_cur["reply"]

    assert len(captured) == 2
    assert captured[0] == {
        "url": f"{GEMINI_BASE_URL}/chat/completions",
        "auth": f"Bearer {KEY_GEMINI}",
        "model": "gemini-2.5-pro",
    }
    assert captured[1] == {
        "url": f"{GROK_BASE_URL}/chat/completions",
        "auth": f"Bearer {KEY_GROK}",
        "model": "grok-4-fast",
    }
    assert getattr(rt, "_chat_active_model_ref", None) is None

    # 校验在 handle_chat 期间 pulse_dispatch("spawn_worker") 拿到当前会话模型作为 parent_model 回退
    rt._chat_active_model_ref = "gemini:gemini-2.5-pro"
    try:
        dispatched = rt.pulse_dispatch(
            "spawn_worker",
            {"kind": "verify", "goal": "核验页面状态", "tier": "auto"},
            "派子代理",
            None,
        )
        assert dispatched["ok"] is True
        assert dispatched["tier"] == "default"
        assert "gemini-2.5-pro" in str(dispatched["model"])
        assert captured[-1]["url"] == f"{GEMINI_BASE_URL}/chat/completions"
        assert captured[-1]["auth"] == f"Bearer {KEY_GEMINI}"
    finally:
        rt._chat_active_model_ref = None


def test_delete_llm_profile_cleans_routing_and_falls_back(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text("PULSAR_LLM_PROVIDER=auto\nPULSAR_LLM_API_KEY=\nPULSAR_LLM_MODEL=\n", encoding="utf-8")
    rt = _make_runtime(tmp_path)
    save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": ["gemini-2.5-pro", "gemini-2.5-flash"],
        },
        env_path=env_file,
    )
    save_llm(
        rt.settings,
        {
            "provider": "grok",
            "api_key": KEY_GROK,
            "model": "grok-4",
            "activate": False,
        },
        env_path=env_file,
    )
    r_route = save_llm_routing(
        rt.settings,
        {
            "fast": "gemini:gemini-2.5-flash",
            "reasoning": "grok:grok-4",
            "auto_subagent": True,
        },
    )
    assert r_route["ok"] is True

    client = TestClient(create_app(rt))

    # 1) 删除当前 active（gemini）：自动切到 grok，清空 routing.fast，保留 routing.reasoning
    d1 = client.delete("/v1/llm/profiles/gemini")
    assert d1.status_code == 200
    body1 = d1.json()
    _assert_no_secrets(body1)
    assert body1["deleted"] == "gemini"
    assert body1["active_ref"] == "grok:grok-4"
    assert body1["llm"]["routing"]["fast"] == ""
    assert body1["llm"]["routing"]["reasoning"] == "grok:grok-4"
    assert body1["llm"]["profiles"]["gemini"]["configured"] is False
    assert resolve_llm_ref(rt.settings, "gemini:gemini-2.5-pro") is None

    # 2) 重复删除已删除底座返回 404
    d_miss = client.delete("/v1/llm/profiles/gemini")
    assert d_miss.status_code == 404

    # 3) 删除最后一个底座（grok）：自动切回 rules，清空 routing.reasoning，且钥匙不残留
    d2 = delete_llm_profile(rt.settings, "grok", env_path=env_file)
    assert d2["ok"] is True
    assert d2["active_ref"] == "rules"
    assert d2["llm"]["configured"] is False
    assert d2["llm"]["routing"]["reasoning"] == ""
    assert resolve_llm(rt.settings) is None
    raw_disk = (tmp_path / "llm.local.json").read_text(encoding="utf-8")
    assert KEY_GEMINI not in raw_disk
    assert KEY_GROK not in raw_disk
    assert rt.settings.pulsar_llm_api_key == ""


def test_task_routing_summarizer_workers_judge_and_single_model_fallback(tmp_path: Path, monkeypatch):
    # 校验工具数量仍为 101 且 spawn_worker 带 tier 枚举、progressive 已包含提示
    assert len(TOOLS) == 101
    spawn_schema = next(t for t in TOOLS if t["function"]["name"] == "spawn_worker")
    assert spawn_schema["function"]["parameters"]["properties"]["tier"]["enum"] == [
        "auto",
        "fast",
        "default",
        "reasoning",
    ]
    ws_rules = group_rules_block({"workspace_external"}, dust_text="", assembly_block="")
    assert "spawn_worker" in ws_rules and "tier" in ws_rules

    # 确定性难易分流函数测试
    assert infer_worker_tier("verify", "核验页面 http://127.0.0.1:8000/") == "fast"
    assert infer_worker_tier("fetch", "抓取最新公告") == "fast"
    assert infer_worker_tier("verify", "审计页面是否存在前视偏差") == "default"
    assert infer_worker_tier("research", "深度归因与过拟合核查") == "reasoning"
    assert infer_worker_tier("review", "查一下状态") == "fast"
    assert infer_worker_tier("review", "复核交叉验证是否有前视偏差") == "reasoning"
    assert infer_worker_tier("research", "看看策略表现") == "reasoning"

    # --- 场景 A：多模型配置 + fast/reasoning 分流 ---
    rt = _make_runtime(tmp_path, pulsar_context_chars=260)
    save_llm(
        rt.settings,
        {
            "provider": "grok",
            "api_key": KEY_GROK,
            "model": "grok-4",
            "models": ["grok-4"],
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-flash",
            "models": ["gemini-2.5-flash"],
            "activate": False,
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "deepseek",
            "api_key": KEY_DEEPSEEK,
            "model": "deepseek-reasoner",
            "models": ["deepseek-reasoner"],
            "activate": False,
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "compatible",
            "api_key": KEY_CURSOR,
            "base_url": "https://api.cursor.com",
            "model": "composer-2",
            "activate": False,
        },
    )

    client = TestClient(create_app(rt))
    # 非法/未配置/不可对话 ref 拒绝
    assert client.put("/v1/llm/routing", json={"fast": "compatible:composer-2"}).status_code == 400
    assert client.put("/v1/llm/routing", json={"fast": "openrouter:openai/gpt-4o"}).status_code == 400
    assert client.put("/v1/llm/routing", json={"fast": "rules"}).status_code == 400

    ok_route = client.put(
        "/v1/llm/routing",
        json={
            "fast": "gemini:gemini-2.5-flash",
            "reasoning": "deepseek:deepseek-reasoner",
            "auto_subagent": True,
        },
    )
    assert ok_route.status_code == 200
    _assert_no_secrets(ok_route.json())
    assert ok_route.json()["routing"] == {
        "fast": "gemini:gemini-2.5-flash",
        "reasoning": "deepseek:deepseek-reasoner",
        "auto_subagent": True,
    }

    calls: list[dict[str, Any]] = []

    class FakeResp:
        def __init__(self, content: str, usage: dict[str, int]):
            self._data = {
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": usage,
            }

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    class FakeStream:
        status_code = 200

        def __init__(self, content: str, usage: dict[str, int]):
            self._lines = [
                "data: "
                + json.dumps(
                    {"choices": [{"delta": {"content": content}}], "usage": usage},
                    ensure_ascii=False,
                ),
                "data: [DONE]",
            ]

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class RoutingClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, url, headers=None, json=None):
            body = json or {}
            calls.append(
                {
                    "kind": "post",
                    "url": url,
                    "auth": (headers or {}).get("Authorization", ""),
                    "model": body.get("model"),
                }
            )
            sys_msg = str(((body.get("messages") or [{}])[0]).get("content") or "")
            if "typed decision model" in sys_msg:
                return FakeResp(
                    '{"pick":{"type":"choice","selected":"hold","probabilities":{"hold":0.9},"confidence":0.9}}',
                    {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
                )
            return FakeResp(
                "意图：复盘美股策略\n对准：ast_rsi14_mr_us_equity\n工具：overview\n结论：已完成初筛\n未完成：核查回撤",
                {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
            )

        def stream(self, method, url, headers=None, json=None):
            body = json or {}
            model_name = str(body.get("model") or "")
            calls.append(
                {
                    "kind": "stream",
                    "url": url,
                    "auth": (headers or {}).get("Authorization", ""),
                    "model": model_name,
                }
            )
            tag = "闪速模型" if "flash" in model_name else ("推理模型" if "reasoner" in model_name else "主模型")
            return FakeStream(
                f"已由{tag}处理完毕。",
                {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125},
            )

    monkeypatch.setattr(httpx, "Client", RoutingClient)

    # 1) 上下文摘要走 fast（Gemini Flash），主对话走 default（Grok-4）
    sid = rt.create_session(title="压缩分流测试")["session"]["id"]
    for i in range(4):
        rt.db.add_chat_message(sid, "user", f"第 {i} 轮讨论 ast_rsi14_mr_us_equity 的回测表现与换手率细节" * 4)
        rt.db.add_chat_message(sid, "assistant", f"第 {i} 轮助手记录结论：夏普 1.12，继续跟进" * 4)
    chat_res = rt.handle_chat("继续分析", session_id=sid)
    assert "主模型" in chat_res["reply"]

    post_calls = [c for c in calls if c["kind"] == "post"]
    assert post_calls, "预期触发上下文语义摘要"
    assert post_calls[0]["url"] == f"{GEMINI_BASE_URL}/chat/completions"
    assert post_calls[0]["model"] == "gemini-2.5-flash"
    assert post_calls[0]["auth"] == f"Bearer {KEY_GEMINI}"

    # 2) verify 子代理默认走 fast（Gemini Flash），research 子代理默认走 reasoning（DeepSeek Reasoner）
    w_verify = run_worker(rt, "verify", "核验页面状态", parent_model="grok:grok-4")
    assert w_verify["ok"] is True
    assert w_verify["tier"] == "fast"
    assert w_verify["requested_tier"] == "auto"
    assert "gemini-2.5-flash" in str(w_verify["model"])

    w_research = run_worker(rt, "research", "深度归因多因子回测诊断", parent_model="grok:grok-4")
    assert w_research["ok"] is True
    assert w_research["tier"] == "reasoning"
    assert "deepseek-reasoner" in str(w_research["model"])

    # 3) 脉冲显式传 tier 覆盖自动判断
    w_override = run_worker(rt, "research", "深度归因多因子回测诊断", tier="fast", parent_model="grok:grok-4")
    assert w_override["ok"] is True
    assert w_override["tier"] == "fast"
    assert w_override["requested_tier"] == "fast"
    assert "gemini-2.5-flash" in str(w_override["model"])

    # 4) auto_subagent=False 时一律回退到父/默认模型
    save_llm_routing(rt.settings, {"auto_subagent": False})
    w_off = run_worker(rt, "research", "深度归因多因子回测诊断", tier="reasoning", parent_model="grok:grok-4")
    assert w_off["ok"] is True
    assert w_off["tier"] == "default"
    assert "grok-4" in str(w_off["model"])

    # 5) LLMJudgeDecisionPort 走 fast 档位并通过 chat_completions_url 拼接地址
    judge = LLMJudgeDecisionPort(rt.settings, RuleDecisionPort())
    dec = judge.decide(
        DecisionRequest(
            state={"sleeve": "crypto_spot"},
            questions={"pick": Question(type="choice", instructions="选动作", options={"hold": "观望", "buy": "买"})},
        )
    )
    assert dec.backend == "llm"
    assert calls[-1]["url"] == f"{GEMINI_BASE_URL}/chat/completions"
    assert calls[-1]["model"] == "gemini-2.5-flash"

    # 6) 校验 WORKER_DENY、MAX_ROUNDS 和禁止嵌套子代理护栏完整
    assert MAX_ROUNDS == 4
    assert {"grant_capabilities", "trip_kill", "write_repo", "run_family_season", "spawn_worker", "enable_live"} <= WORKER_DENY
    rt._in_worker = True
    assert rt.pulse_dispatch("trip_kill", {}, "停机", None)["reason"] == "worker_forbidden"
    rt._in_worker = False
    rt._worker_depth = 1
    assert rt.pulse_dispatch("spawn_worker", {"kind": "verify", "goal": "嵌套", "tier": "fast"}, "派工", None)["reason"] == "nested_worker"
    rt._worker_depth = 0

    # 校验审计记录中已带 role 和 tier
    usage_rows = rt.db.list_llm_usage()
    roles_and_tiers = {(r["detail"].get("role"), r["detail"].get("tier")) for r in usage_rows}
    assert ("summarizer", "fast") in roles_and_tiers
    assert ("pulse", "default") in roles_and_tiers
    assert ("worker:verify", "fast") in roles_and_tiers
    assert ("worker:research", "reasoning") in roles_and_tiers
    assert ("worker:research", "default") in roles_and_tiers

    # --- 场景 B：单模型用户未配置分流时优雅回退不报错 ---
    single_dir = tmp_path / "single"
    single_rt = _make_runtime(single_dir)
    save_llm(
        single_rt.settings,
        {"provider": "grok", "api_key": KEY_GROK, "model": "grok-4"},
    )
    ep_fast, tier_fast = resolve_tier_endpoint(single_rt.settings, "fast")
    ep_reason, tier_reason = resolve_tier_endpoint(single_rt.settings, "reasoning")
    assert ep_fast is not None and ep_fast.model == "grok-4" and tier_fast == "default"
    assert ep_reason is not None and ep_reason.model == "grok-4" and tier_reason == "default"

    w_single = run_worker(single_rt, "verify", "核验页面状态")
    assert w_single["ok"] is True
    assert w_single["tier"] == "default"
    assert "grok-4" in str(w_single["model"])


def test_canonical_model_and_context_budget_with_provider_and_vendor_prefixes():
    default_settings = Settings()
    assert _canonical_model("gemini:gemini-2.5-pro") == "gemini-2.5-pro"
    assert _canonical_model("openrouter:anthropic/claude-sonnet-4") == "claude-sonnet-4"
    assert _canonical_model("openrouter:google/gemini-2.5-pro") == "gemini-2.5-pro"
    assert _canonical_model("openrouter:openai/gpt-4o") == "gpt-4o"
    assert _canonical_model("openrouter:x-ai/grok-4") == "grok-4"
    assert _canonical_model("openrouter:deepseek/deepseek-chat") == "deepseek-chat"
    assert _canonical_model("compatible:gpt-5-mini") == "gpt-5-mini"
    assert _canonical_model("rules") == "rules"

    gem_budget = model_context_budget("gemini:gemini-2.5-pro", default_settings)
    claude_budget = model_context_budget("openrouter:anthropic/claude-sonnet-4", default_settings)
    gpt5_budget = model_context_budget("openrouter:openai/gpt-5", default_settings)
    ds_budget = model_context_budget("deepseek:deepseek-chat", default_settings)
    assert gem_budget["budget_tokens"] == 240_000
    assert claude_budget["budget_tokens"] == 140_000
    assert gpt5_budget["budget_tokens"] == 160_000
    assert ds_budget["budget_tokens"] == 48_000


def test_llm_usage_endpoint_aggregates_window_and_all_time_by_model_and_tier(tmp_path: Path):
    rt = _make_runtime(tmp_path)
    save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": [
                {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
                {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
            ],
        },
    )

    now = datetime.now(timezone.utc)
    old_ts = (now - timedelta(days=15)).isoformat()
    recent_ts_1 = (now - timedelta(days=2)).isoformat()
    recent_ts_2 = (now - timedelta(hours=3)).isoformat()

    def _insert_usage(ts: str, payload: dict[str, Any]) -> None:
        rt.db._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, payload) VALUES (?, 'llm', 'usage', ?)",
            (ts, json.dumps(payload, ensure_ascii=False)),
        )
        rt.db._conn.commit()

    # 15 天前的历史用量（只计入 all_time，不计入近 7 天）
    _insert_usage(
        old_ts,
        {
            "provider": "grok",
            "model": "grok-4",
            "prompt_tokens": 5000,
            "completion_tokens": 1000,
            "total_tokens": 6000,
            "role": "pulse",
            "tier": "default",
        },
    )
    # 近 7 天内的用量
    _insert_usage(
        recent_ts_1,
        {
            "provider": "gemini",
            "model": "gemini-2.5-pro",
            "prompt_tokens": 800,
            "completion_tokens": 200,
            "total_tokens": 1000,
            "role": "pulse",
            "tier": "default",
        },
    )
    _insert_usage(
        recent_ts_2,
        {
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "prompt_tokens": 300,
            "completion_tokens": 50,
            "total_tokens": 350,
            "role": "summarizer",
            "tier": "fast",
        },
    )
    _insert_usage(
        recent_ts_2,
        {
            "provider": "deepseek",
            "model": "deepseek-reasoner",
            "prompt_tokens": 1200,
            "completion_tokens": 600,
            "total_tokens": 1800,
            "role": "worker:research",
            "tier": "reasoning",
        },
    )

    client = TestClient(create_app(rt))
    resp = client.get("/v1/llm/usage", params={"days": 7})
    assert resp.status_code == 200
    data = resp.json()
    _assert_no_secrets(data)

    assert data["ok"] is True
    assert data["days"] == 7
    # 近 7 天合计：1000 + 350 + 1800 = 3150
    assert data["calls"] == 3
    assert data["prompt_tokens"] == 2300
    assert data["completion_tokens"] == 850
    assert data["total_tokens"] == 3150
    assert data["recent"]["total_tokens"] == 3150

    # 按 total_tokens 降序：deepseek-reasoner (1800) > gemini-2.5-pro (1000) > gemini-2.5-flash (350)
    by_model = data["by_model"]
    assert [m["ref"] for m in by_model] == [
        "deepseek:deepseek-reasoner",
        "gemini:gemini-2.5-pro",
        "gemini:gemini-2.5-flash",
    ]
    assert by_model[1]["label"] == "Gemini 2.5 Pro"
    assert by_model[2]["label"] == "Gemini 2.5 Flash"
    assert set(by_model[0].keys()) == {
        "ref",
        "provider",
        "model",
        "label",
        "calls",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    }

    # 按档位统计
    assert data["by_tier"]["reasoning"]["total_tokens"] == 1800
    assert data["by_tier"]["default"]["total_tokens"] == 1000
    assert data["by_tier"]["fast"]["total_tokens"] == 350

    # all_time 含 15 天前那条：6000 + 3150 = 9150，grok:grok-4 排第一
    all_time = data["all_time"]
    assert all_time["calls"] == 4
    assert all_time["total_tokens"] == 9150
    assert all_time["by_model"][0]["ref"] == "grok:grok-4"
    assert all_time["by_model"][0]["total_tokens"] == 6000
    assert all_time["by_tier"]["default"]["total_tokens"] == 7000


def test_routing_ensures_models_and_prunes_dangling_slots_on_save(tmp_path: Path):
    rt = _make_runtime(tmp_path)
    save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "api_key": KEY_GEMINI,
            "model": "gemini-2.5-pro",
            "models": ["gemini-2.5-pro"],
        },
    )
    save_llm(
        rt.settings,
        {
            "provider": "deepseek",
            "api_key": KEY_DEEPSEEK,
            "model": "deepseek-reasoner",
            "models": ["deepseek-reasoner"],
            "activate": False,
        },
    )

    # 1) save_llm_routing 传入目标底座尚未登记在 models 里的模型，应自动补入 profiles.models 与 catalog
    routed = save_llm_routing(
        rt.settings,
        {
            "fast": "gemini:gemini-2.0-flash-lite",
            "reasoning": "deepseek:deepseek-reasoner",
            "auto_subagent": True,
        },
    )
    assert routed["ok"] is True
    gem_ids = [m["id"] for m in routed["llm"]["profiles"]["gemini"]["models"]]
    assert "gemini-2.0-flash-lite" in gem_ids
    catalog_refs = [item["ref"] for item in routed["llm"]["catalog"]]
    assert "gemini:gemini-2.0-flash-lite" in catalog_refs

    # 2) save_llm 更新 gemini 的 models 清单并移出 gemini-2.0-flash-lite 后，routing.fast 自动置空
    updated = save_llm(
        rt.settings,
        {
            "provider": "gemini",
            "models": ["gemini-2.5-pro"],
        },
    )
    assert updated["ok"] is True
    assert updated["llm"]["routing"]["fast"] == ""
    assert updated["llm"]["routing"]["reasoning"] == "deepseek:deepseek-reasoner"
    assert [m["id"] for m in updated["llm"]["profiles"]["gemini"]["models"]] == ["gemini-2.5-pro"]


def test_delete_llm_profile_scrubs_env_for_deepseek_and_non_deepseek(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "PULSAR_CHAT_BACKEND=auto\n"
        "PULSAR_LLM_PROVIDER=auto\n"
        "PULSAR_LLM_API_KEY=\n"
        "PULSAR_LLM_BASE_URL=\n"
        "PULSAR_LLM_MODEL=\n"
        "PULSAR_DEEPSEEK_API_KEY=\n"
        "PULSAR_DEEPSEEK_BASE_URL=\n"
        "PULSAR_DEEPSEEK_MODEL=\n",
        encoding="utf-8",
    )
    rt = _make_runtime(tmp_path)
    assert rt.llm_form()["profiles"]["deepseek"]["base_url"] == DEEPSEEK_BASE_URL

    # 先存 deepseek（写进 .env），再存 grok 并激活（.env 里此时两把钥匙都在）
    save_llm(
        rt.settings,
        {"provider": "deepseek", "api_key": KEY_DEEPSEEK, "model": "deepseek-chat"},
        env_path=env_file,
    )
    save_llm(
        rt.settings,
        {"provider": "grok", "api_key": KEY_GROK, "model": "grok-4"},
        env_path=env_file,
    )
    env_before = env_file.read_text(encoding="utf-8")
    assert KEY_DEEPSEEK in env_before
    assert KEY_GROK in env_before

    # 1) 删除非 active 的 deepseek：.env 中的 PULSAR_DEEPSEEK_API_KEY/MODEL 必须置空且钥匙零残留
    d_ds = delete_llm_profile(rt.settings, "deepseek", env_path=env_file)
    assert d_ds["ok"] is True
    assert d_ds["active_ref"] == "grok:grok-4"
    env_after_ds = env_file.read_text(encoding="utf-8")
    assert KEY_DEEPSEEK not in env_after_ds
    assert "PULSAR_DEEPSEEK_API_KEY=\n" in env_after_ds
    assert "PULSAR_DEEPSEEK_MODEL=\n" in env_after_ds
    assert rt.settings.pulsar_deepseek_api_key == ""
    assert rt.settings.pulsar_deepseek_model == ""
    assert KEY_GROK in env_after_ds

    # 2) 重新保存 deepseek（非 active），然后删除当前 active grok（自动切到 deepseek）：
    #    .env 中的 PULSAR_LLM_API_KEY/MODEL 必须置空且 KEY_GROK 零残留
    save_llm(
        rt.settings,
        {"provider": "deepseek", "api_key": KEY_DEEPSEEK, "model": "deepseek-reasoner", "activate": False},
        env_path=env_file,
    )
    d_grok = delete_llm_profile(rt.settings, "grok", env_path=env_file)
    assert d_grok["ok"] is True
    assert d_grok["active_ref"] == "deepseek:deepseek-reasoner"
    env_after_grok = env_file.read_text(encoding="utf-8")
    assert KEY_GROK not in env_after_grok
    assert "PULSAR_LLM_API_KEY=\n" in env_after_grok
    assert "PULSAR_LLM_MODEL=\n" in env_after_grok
    assert "PULSAR_LLM_PROVIDER=deepseek\n" in env_after_grok
    assert f"PULSAR_DEEPSEEK_API_KEY={KEY_DEEPSEEK}\n" in env_after_grok
    assert rt.settings.pulsar_llm_api_key == ""
    assert rt.settings.pulsar_llm_model == ""

    # 3) 删除最后一个 deepseek（切回 rules）：.env 全部明文钥匙清零
    d_last = delete_llm_profile(rt.settings, "deepseek", env_path=env_file)
    assert d_last["ok"] is True
    assert d_last["active_ref"] == "rules"
    env_final = env_file.read_text(encoding="utf-8")
    assert KEY_DEEPSEEK not in env_final
    assert KEY_GROK not in env_final
    assert rt.settings.pulsar_deepseek_api_key == ""
    assert rt.settings.pulsar_llm_api_key == ""


def test_parse_llm_usage_and_malformed_audit_rows_do_not_500(tmp_path: Path):
    # 1) 公共 parse_llm_usage 边界行为
    assert parse_llm_usage(None) == {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    assert parse_llm_usage("bad") == {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    assert parse_llm_usage({"prompt_tokens": "bad", "completion_tokens": True, "total_tokens": False}) == {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    assert parse_llm_usage({"prompt_tokens": -10, "completion_tokens": 25, "total_tokens": -5}) == {
        "prompt_tokens": 0,
        "completion_tokens": 25,
        "total_tokens": 25,
    }
    assert parse_llm_usage({"input_tokens": "40", "output_tokens": 15, "total_tokens": float("inf")}) == {
        "prompt_tokens": 40,
        "completion_tokens": 15,
        "total_tokens": 55,
    }

    # 2) audit_log 混入畸形 usage 行时 GET /v1/llm/usage 正常返回 200 且汇总正确
    rt = _make_runtime(tmp_path)
    now = datetime.now(timezone.utc).isoformat()
    raw_rows = [
        json.dumps({"provider": "gemini", "model": "gemini-2.5-pro", "prompt_tokens": "bad", "total_tokens": True}),
        json.dumps(["not", "a", "dict"]),
        "not-valid-json",
        json.dumps(
            {
                "provider": "gemini",
                "model": "gemini-2.5-pro",
                "prompt_tokens": 120,
                "completion_tokens": 30,
                "total_tokens": 150,
                "tier": "fast",
            }
        ),
    ]
    for raw in raw_rows:
        rt.db._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, payload) VALUES (?, 'llm', 'usage', ?)",
            (now, raw),
        )
    rt.db._conn.commit()

    client = TestClient(create_app(rt))
    resp = client.get("/v1/llm/usage", params={"days": 7})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["calls"] == 4
    assert body["prompt_tokens"] == 120
    assert body["completion_tokens"] == 30
    assert body["total_tokens"] == 150
    assert body["by_tier"]["fast"]["total_tokens"] == 150
