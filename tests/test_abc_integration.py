"""A + B + C 脉冲工具集成、数仓自检/刷新/纠偏闭环与 HTTP API 接线测试。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from fastapi.testclient import TestClient

from pulsar.agents.agenda import AGENDA_TOOLS, accept_agenda
from pulsar.agents.progressive import (
    ALL_GROUPS,
    CORE_TOOLS,
    GROUP_TOOLS,
    group_rules_block,
    select_active_groups,
)
from pulsar.agents.pulse import LONG_TOOLS, TOOLS, PulseAgent
from pulsar.agents.thought_chain import (
    ACTION_WORDS,
    AGENDA_STATE_TOOLS,
    EXEC_TOOLS,
    TOOL_ZH,
    ThoughtChain,
    sanitize_reply_markdown,
    strip_reply_markup,
)
from pulsar.agents.workers import WORKER_ALLOW, WORKER_DENY, tools_for
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, name: str = "abc.db"):
    settings = Settings(
        pulsar_db_path=tmp_path / name,
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _seed_equity_universe(rt: Any, *, n_bars: int = 240, with_vwap: bool = False) -> list[str]:
    """在本地磁带写入 6 只特征不同的美股日线，覆盖关注与非关注标的。"""
    rng = np.random.default_rng(202612)
    store = TapeStore(rt.settings.pulsar_data_dir, "ibkr_equity")
    specs = [
        ("SPY", 450.0, 0.005, 8e7),
        ("AAPL", 180.0, 0.011, 6e7),
        ("JNJ", 160.0, 0.006, 1.5e7),
        ("AMD", 120.0, 0.025, 5e7),
        ("KO", 60.0, 0.005, 1.2e7),
        ("XOM", 105.0, 0.014, 2.5e7),
    ]
    start_day = date(2024, 1, 2)
    symbols: list[str] = []
    for sym, px0, vol_scale, base_vol in specs:
        bars: list[Bar] = []
        px = px0
        cur = start_day
        idx = 0
        while len(bars) < n_bars:
            if cur.weekday() < 5:
                ret = 0.0004 + vol_scale * float(rng.normal())
                px = max(5.0, px * (1.0 + ret))
                vol = base_vol * (1.0 + 0.1 * np.sin(idx / 6.0))
                vwap = (px * 1.0003) if with_vwap else None
                turnover = (vwap * vol) if vwap is not None else None
                bars.append(
                    Bar(
                        ts=datetime(cur.year, cur.month, cur.day, tzinfo=timezone.utc),
                        open=px * 0.998,
                        high=px * 1.007,
                        low=px * 0.993,
                        close=px,
                        volume=vol,
                        vwap=vwap,
                        turnover=turnover,
                    )
                )
                idx += 1
            cur += timedelta(days=1)
        store.save(sym, "1d", bars, "ibkr")
        symbols.append(sym)
    return symbols


def _seed_stale_overlay_and_gap(data_dir: Path, symbol: str = "SPY", as_of_day: str = "2024-12-01") -> None:
    folder = data_dir / "universe" / "us_equity"
    folder.mkdir(parents=True, exist_ok=True)
    overlay = {
        "sleeve_id": "us_equity",
        "members": [
            {
                "instrument_id": f"us.{symbol}",
                "symbol": symbol,
                "tws_history": "gap",
            }
        ],
    }
    (folder / "overlay.json").write_text(json.dumps(overlay, ensure_ascii=False, indent=2), encoding="utf-8")
    gap_row = {
        "instrument_id": f"us.{symbol}",
        "symbol": symbol,
        "reason": "tws_timeout",
        "as_of": as_of_day,
    }
    (folder / "gaps.jsonl").write_text(json.dumps(gap_row, ensure_ascii=False) + "\n", encoding="utf-8")


def _endpoint() -> LlmEndpoint:
    return LlmEndpoint(
        provider="grok",
        base_url="https://mock.local/v1",
        api_key="test-key",
        model="grok-test",
        label="mock",
    )


def _tool_msg(name: str, args: dict[str, Any]) -> list[str]:
    payload = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": f"call_{name}",
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(args, ensure_ascii=False),
                            },
                        }
                    ]
                }
            }
        ]
    }
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _text_msg(text: str) -> list[str]:
    payload = {"choices": [{"delta": {"content": text}}]}
    return ["data: " + json.dumps(payload, ensure_ascii=False), "data: [DONE]"]


def _install_mock_llm(monkeypatch, script: list[list[str]]) -> None:
    queue = list(script)

    class _FakeStream:
        def __init__(self, lines: list[str]):
            self.status_code = 200
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(self._lines)

    class _FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):  # noqa: A002
            if not queue:
                raise AssertionError("mock llm script exhausted")
            return _FakeStream(queue.pop(0))

        def post(self, *args, **kwargs):
            raise AssertionError("stream should succeed")

    monkeypatch.setattr(httpx, "Client", _FakeClient)


def test_tools_count_104_wiring_and_guardrails():
    assert len(TOOLS) == 104
    by_name = {item["function"]["name"]: item["function"] for item in TOOLS}

    # CORE_TOOLS 与 GROUP_TOOLS 两两互斥，并集严格等于 TOOLS
    grouped = set(CORE_TOOLS)
    for grp in ALL_GROUPS:
        assert not (grouped & GROUP_TOOLS[grp])
        grouped |= GROUP_TOOLS[grp]
    assert set(by_name.keys()) == grouped

    # 新工具归属与长任务心跳
    assert "screen_universe_alpha" in GROUP_TOOLS["factor_season"]
    assert "warehouse_audit" in GROUP_TOOLS["sputnik_data"]
    assert "maintain_warehouse" in GROUP_TOOLS["sputnik_data"]
    assert "screen_universe_alpha" in LONG_TOOLS
    assert "maintain_warehouse" in LONG_TOOLS

    # train_rolling_model 扩展参数
    ml_props = by_name["train_rolling_model"]["parameters"]["properties"]
    assert ml_props["symbols"]["type"] == "array"
    assert ml_props["sample_size"]["type"] == "integer"

    # screen_universe_alpha 参数契约
    scr_params = by_name["screen_universe_alpha"]["parameters"]
    assert scr_params["required"] == ["sleeve_id", "expr"]
    for key in (
        "sleeve_id",
        "expr",
        "hypothesis",
        "sample_size",
        "mode",
        "symbols",
        "exclude_watchlist",
        "entry",
        "exit",
        "zscore_window",
        "hold",
        "as_of",
        "dsr_min",
    ):
        assert key in scr_params["properties"]

    # maintain_warehouse 护栏：EXEC_TOOLS / AGENDA_STATE_TOOLS / ACTION_WORDS / TOOL_ZH / WORKER_DENY
    assert "maintain_warehouse" in EXEC_TOOLS
    assert "maintain_warehouse" in AGENDA_STATE_TOOLS
    assert "maintain_warehouse" in ACTION_WORDS
    assert TOOL_ZH["maintain_warehouse"] == "维护数据后台"
    assert "maintain_warehouse" in WORKER_DENY
    for kind in ("research", "verify", "fetch", "review"):
        worker_tool_names = {t["function"]["name"] for t in tools_for(kind, TOOLS)}
        assert "maintain_warehouse" not in worker_tool_names
    assert "warehouse_audit" in WORKER_ALLOW["research"]
    assert "warehouse_audit" in WORKER_ALLOW["review"]

    # agenda 一致性
    for tool_name in ("screen_universe_alpha", "warehouse_audit", "maintain_warehouse"):
        assert tool_name in AGENDA_TOOLS
        assert accept_agenda({"steps": [{"tool": tool_name}]})[1] is None

    # progressive 触发词与精简引导
    assert "factor_season" in select_active_groups(text="请做单标的且不拘泥关注股的全市场检验")
    assert "sputnik_data" in select_active_groups(text="请核对数仓原生 VWAP 缺口并纠偏")
    factor_rules = group_rules_block({"factor_season"}, dust_text="", assembly_block="")
    assert "screen_universe_alpha" in factor_rules
    assert "train_rolling_model" in factor_rules
    assert "sample_size" in factor_rules
    data_rules = group_rules_block({"sputnik_data"}, dust_text="", assembly_block="")
    assert "warehouse_audit" in data_rules
    assert "maintain_warehouse" in data_rules


def test_sanitize_reply_markdown_preserves_formatting_and_strips_control_chars():
    sample = (
        "\x00\ufeff  ### 筛选结论\r\n"
        "---\r\n"
        "| 标的 | 夏普 | 口径 |\r\n"
        "| --- | ---: | --- |\r\n"
        "| **SPY** | `1.25` | 原生 VWAP |\r\n"
        "- 表达式：`ts_zscore(ts_delta(close, 5), 20)`\n"
        "```python\n"
        "x = 1\t# 保留制表符\n"
        "```\x07\u200b  "
    )
    cleaned = sanitize_reply_markdown(sample)
    assert cleaned.startswith("### 筛选结论\n---\n")
    assert "| **SPY** | `1.25` | 原生 VWAP |" in cleaned
    assert "`ts_zscore(ts_delta(close, 5), 20)`" in cleaned
    assert "```python\nx = 1\t# 保留制表符\n```" in cleaned
    assert "\x00" not in cleaned
    assert "\x07" not in cleaned
    assert "\u200b" not in cleaned
    assert "\ufeff" not in cleaned
    assert "\r" not in cleaned
    # 既有 strip_reply_markup 行为保持 100% 兼容
    assert strip_reply_markup("**净盈亏** `-1115.4`") == "净盈亏 -1115.4"


def test_maintain_warehouse_thought_chain_guardrail(tmp_path: Path, monkeypatch):
    # 1) 单元测试：ThoughtChain 必须先核对点名 + 先解释，才放行 maintain_warehouse
    chain = ThoughtChain("请核对并纠偏美股 overlay")
    blocked_missing = chain.block("maintain_warehouse")
    assert blocked_missing is not None
    assert blocked_missing["reason"] == "check_missing"

    ok_check, _ = chain.apply(
        "note_check",
        {"items": [{"kind": "弄清", "what": "数仓健康度"}, {"kind": "动手", "what": "纠偏overlay维护数据"}]},
    )
    assert ok_check["ok"] is True

    blocked_explain = chain.block("maintain_warehouse")
    assert blocked_explain is not None
    assert blocked_explain["reason"] == "explain_first"

    ok_read, _ = chain.apply("note_reading", {"text": "发现美股有过期 overlay，可做纠偏。"})
    assert ok_read["ok"] is True
    assert chain.block("maintain_warehouse") is None

    # 2) 端到端 PulseAgent：先 warehouse_audit -> note_reading -> maintain_warehouse，回复保留 Markdown
    rt = _runtime(tmp_path, "guardrail.db")
    _seed_equity_universe(rt, n_bars=40, with_vwap=True)
    _seed_stale_overlay_and_gap(rt.settings.pulsar_data_dir, symbol="SPY")

    script = [
        _tool_msg("note_check", {"items": [{"kind": "弄清", "what": "检查数仓"}, {"kind": "动手", "what": "纠偏数据后台"}]}),
        _tool_msg("warehouse_audit", {"sleeve_id": "us_equity"}),
        _tool_msg("maintain_warehouse", {"action": "reconcile_overlay", "sleeve_id": "us_equity"}),
        _tool_msg("note_reading", {"text": "美股本地 SPY 已完整，但 overlay 仍标为 gap，需纠偏。"}),
        _tool_msg("maintain_warehouse", {"action": "reconcile_overlay", "sleeve_id": "us_equity"}),
        _text_msg("### 维护完成\n- **动作**：`reconcile_overlay`\n- 已完成美股 overlay 纠偏。"),
    ]
    _install_mock_llm(monkeypatch, script)

    events = list(PulseAgent(rt, _endpoint()).converse_events("帮我核对并纠偏美股数仓"))
    assert events[-1]["type"] == "done"
    reply = events[-1]["result"]["reply"]
    assert "### 维护完成" in reply
    assert "**动作**" in reply
    assert "`reconcile_overlay`" in reply
    assert any(ev["type"] == "thought" and "先解释" in ev["text"] for ev in events)

    # 审计表必须留下 maintain_warehouse 记录
    audits = rt.db.fetchall(
        "SELECT actor, action, payload FROM audit_log WHERE actor = 'pulse' AND action = 'maintain_warehouse'"
    )
    assert len(audits) >= 1
    payloads = [json.loads(row["payload"]) for row in audits]
    maint_payloads = [p for p in payloads if p.get("action") == "reconcile_overlay"]
    assert len(maint_payloads) == 1
    assert maint_payloads[0]["placed_fills"] is False
    assert maint_payloads[0]["live_enabled"] is False


def test_screen_warehouse_and_train_rolling_dispatch_and_http_routes(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path, "routes.db")
    _seed_equity_universe(rt, n_bars=240, with_vwap=False)
    _seed_stale_overlay_and_gap(rt.settings.pulsar_data_dir, symbol="SPY")

    # 1) pulse_dispatch: screen_universe_alpha
    scr = rt.pulse_dispatch(
        "screen_universe_alpha",
        {
            "sleeve_id": "us_equity",
            "expr": "ts_zscore(ts_delta(close, 5), 20)",
            "hypothesis": "短周期动量全池初筛",
            "sample_size": 4,
            "mode": "stratified",
            "exclude_watchlist": False,
        },
        "全市场批量初筛",
        None,
    )
    assert scr["ok"] is True
    assert scr["placed_fills"] is False
    assert scr["live_enabled"] is False
    assert scr["tested_n"] == 4
    assert "summary" in scr and "by_volatility" in scr and "by_liquidity" in scr

    # 2) pulse_dispatch: warehouse_audit（全量与按资产线过滤）
    aud_all = rt.pulse_dispatch("warehouse_audit", {}, "巡检数仓", None)
    assert aud_all["ok"] is True
    assert aud_all["live_enabled"] is False
    assert len(aud_all["sleeves"]) == 3
    us_row = next(r for r in aud_all["sleeves"] if r["sleeve_id"] == "us_equity")
    assert us_row["covered_n"] == 6
    assert us_row["vwap_coverage"]["vwap_native_ratio"] == 0.0
    assert us_row["stale_overlay_gap_n"] == 1
    assert len(us_row["recent_gaps"]) == 1

    aud_one = rt.pulse_dispatch("warehouse_audit", {"sleeve_id": "us_equity"}, "巡检美股数仓", None)
    assert aud_one["ok"] is True
    assert len(aud_one["sleeves"]) == 1
    assert aud_one["sleeve"]["sleeve_id"] == "us_equity"

    # 3) Runtime.maintain_warehouse: backfill_vwap（注入离线行情，绝不开主网）
    store = TapeStore(rt.settings.pulsar_data_dir, "ibkr_equity")
    spy_bars = store.load("SPY", "1d")["bars"]

    def fake_fetch(symbol: str, **_kwargs: Any) -> list[Bar]:
        assert symbol == "SPY"
        return [
            b.model_copy(update={"vwap": b.close * 1.0002, "turnover": b.close * b.volume})
            for b in spy_bars
        ]

    bf = rt.maintain_warehouse(
        action="backfill_vwap",
        sleeve_id="us_equity",
        symbols=["SPY"],
        limit_symbols=5,
        fetch_bars=fake_fetch,
    )
    assert bf["ok"] is True
    assert bf["action"] == "backfill_vwap"
    assert bf["updated_n"] == 1
    assert bf["placed_fills"] is False
    assert bf["live_enabled"] is False
    assert rt.warehouse_audit("us_equity")["sleeve"]["vwap_coverage"]["native_bars"] == len(spy_bars)

    # 4) pulse_dispatch: train_rolling_model 透传 sample_size 与 symbols
    ml_batch = rt.pulse_dispatch(
        "train_rolling_model",
        {
            "sleeve_id": "us_equity",
            "feature_exprs": ["ts_pct_change(close, 5)", "ts_zscore(volume, 20)"],
            "model_type": "ridge",
            "eval_mode": "single",
            "symbols": ["JNJ", "KO", "XOM"],
            "sample_size": 3,
            "min_train_bars": 80,
            "test_bars": 40,
            "label_horizon": 2,
            "purge_bars": 2,
            "embargo_bars": 1,
        },
        "多只非关注股批量训练滚动岭回归",
        None,
    )
    assert ml_batch["ok"] is True
    assert ml_batch["eval_mode"] == "single_batch"
    assert ml_batch["tested_n"] == 3
    assert {row["symbol"] for row in ml_batch["per_symbol"]} == {"JNJ", "KO", "XOM"}
    assert ml_batch["placed_fills"] is False

    # 5) HTTP API 路由集成
    client = TestClient(create_app(rt))

    r_screen = client.post(
        "/v1/research/screen",
        json={
            "sleeve_id": "us_equity",
            "expr": "ts_zscore(ts_delta(close, 5), 20)",
            "sample_size": 3,
            "mode": "stratified",
            "exclude_watchlist": True,
        },
    )
    assert r_screen.status_code == 200
    body_screen = r_screen.json()
    assert body_screen["ok"] is True
    assert body_screen["tested_n"] == 3
    assert body_screen["watchlist_n"] == 0
    assert body_screen["placed_fills"] is False

    r_audit = client.get("/v1/datawarehouse/audit", params={"sleeve_id": "us_equity"})
    assert r_audit.status_code == 200
    assert r_audit.json()["ok"] is True
    assert r_audit.json()["sleeve"]["sleeve_id"] == "us_equity"

    r_audit_bad = client.get("/v1/datawarehouse/audit", params={"sleeve_id": "unknown"})
    assert r_audit_bad.status_code == 404

    r_maint = client.post(
        "/v1/datawarehouse/maintain",
        json={"action": "reconcile_overlay", "sleeve_id": "us_equity"},
    )
    assert r_maint.status_code == 200
    body_maint = r_maint.json()
    assert body_maint["ok"] is True
    assert body_maint["action"] == "reconcile_overlay"
    assert body_maint["placed_fills"] is False
    assert body_maint["live_enabled"] is False
    assert body_maint["reconcile"]["updated_n"] == 1

    # sync 路由接线（桩化 sync_warehouse 验证参数与审计，绝不触网）
    seen_sync: dict[str, Any] = {}

    def fake_sync(settings: Any, *, sleeve: str = "all", limit: int | None = None, reconcile_overlay: bool = True):
        seen_sync.update({"sleeve": sleeve, "limit": limit, "reconcile_overlay": reconcile_overlay})
        return {
            "ok": True,
            "kind": "warehouse_sync",
            "sleeve": sleeve,
            "limit": limit,
            "reconcile_overlay": reconcile_overlay,
            "live_enabled": False,
            "promoted": False,
            "paper_fills": [],
            "results": {},
            "reply": "stub sync ok",
        }

    import pulsar.datawarehouse.maintenance as maint_mod

    monkeypatch.setattr(maint_mod, "sync_warehouse", fake_sync)
    r_sync = client.post(
        "/v1/datawarehouse/maintain",
        json={"action": "sync", "sleeve_id": "us_equity", "limit_symbols": 12},
    )
    assert r_sync.status_code == 200
    assert r_sync.json()["ok"] is True
    assert seen_sync == {"sleeve": "us_equity", "limit": 12, "reconcile_overlay": True}

    r_maint_bad = client.post("/v1/datawarehouse/maintain", json={"action": "drop_all"})
    assert r_maint_bad.status_code == 400
