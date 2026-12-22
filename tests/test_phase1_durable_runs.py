"""Phase 1 Batch 1C 回归测试：本地 SQLite 持久执行、僵尸自愈、步骤级断点续跑与瞬断重试。"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from pulsar.agents.pulse import PulseAgent
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime
from pulsar.runtime_runs import (
    DurableRun,
    RunInterrupted,
    call_with_transient_retry,
    is_transient_error,
    recover_zombie_runs,
)


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        ibkr_enabled=False,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_live=False,
    )


def _runtime(tmp_path: Path):
    s = _settings(tmp_path)
    return build_runtime(s, db_path=s.pulsar_db_path)


def test_zombie_recovery_on_boot_heals_running_runs_and_stages(tmp_path: Path):
    rt1 = _runtime(tmp_path)
    prop = rt1.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert prop["ok"] is True
    stage_id = prop["stage"]["id"]
    rt1.grant_self_improve(stage_id, ["research", "backtest"])

    # 模拟服务崩溃前留下的僵尸 running 阶段与旧 PID agent_run
    rt1.db.patch_self_improve_stage(
        stage_id,
        {
            "status": "running",
            "briefing": {
                "steps": [
                    {"id": "diagnose", "label": "诊断", "status": "done"},
                    {"id": "pick", "label": "选股", "status": "done"},
                ]
            },
        },
    )
    rt1.db.upsert_agent_run(
        run_id=f"run_{stage_id}",
        kind="self_improve",
        ref_id=stage_id,
        status="running",
        current_step="research",
        checkpoint={"completed_steps": ["diagnose", "pick"], "last_completed_step": "选股"},
        pid=999999,
    )
    rt1.db.close()

    # 重建 Runtime（模拟服务重启）自动治愈僵尸任务
    rt2 = _runtime(tmp_path)
    healed_run = rt2.db.get_agent_run(f"run_{stage_id}")
    assert healed_run is not None
    assert healed_run["status"] == "interrupted"
    assert healed_run["error_code"] == "process_restart"

    healed_stage = rt2.db.get_self_improve_stage(stage_id)
    assert healed_stage is not None
    assert healed_stage["status"] == "interrupted"
    assert len((healed_stage.get("briefing") or {}).get("steps") or []) == 2

    card = rt2._self_improve_card_fields(healed_stage)
    assert card["completed_steps_n"] == 2
    assert card["last_completed_step"] == "选股"
    assert "服务重启" in card["interrupted_reason"]

    # 被治愈为 interrupted 后，不再永久锁死新报备
    fresh = rt2.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert fresh["ok"] is True
    assert rt2.settings.live_enabled() is False


def test_durable_run_step_checkpoint_zero_recompute_and_no_blind_retry(tmp_path: Path):
    rt = _runtime(tmp_path)
    calls = {"s1": 0, "s2": 0, "s3": 0}
    progress_msgs: list[str] = []
    fail_step3 = {"on": True}

    def _run_pipeline() -> dict[str, Any]:
        dr = DurableRun(
            rt.db,
            "run_unit_checkpoint",
            kind="unit_test",
            max_retries=3,
            backoff_base=0.0,
            on_progress=progress_msgs.append,
        )
        dr.start_or_resume()

        def s1():
            calls["s1"] += 1
            return {"v": 10}

        def s2():
            calls["s2"] += 1
            return {"v": 20}

        def s3():
            calls["s3"] += 1
            if fail_step3["on"]:
                raise httpx.ConnectError("network down")
            return {"v": 30}

        r1 = dr.run_step("s1", "第一步", s1, input_data={"k": 1})
        r2 = dr.run_step("s2", "第二步", s2, input_data={"k": 2})
        r3 = dr.run_step("s3", "第三步", s3, input_data={"k": 3})
        dr.finish(status="done")
        return {"r1": r1, "r2": r2, "r3": r3}

    # 首次执行：第 3 步遇 ConnectError，自动重试 3 次（共 4 次）后安全中断
    with pytest.raises(RunInterrupted) as exc_info:
        _run_pipeline()
    assert exc_info.value.error_code == "transient_network"
    assert calls == {"s1": 1, "s2": 1, "s3": 4}
    assert any("网络抖动，第 1 次重试" in msg for msg in progress_msgs)

    run_row = rt.db.get_agent_run("run_unit_checkpoint")
    assert run_row is not None and run_row["status"] == "interrupted"
    steps = {row["step_key"]: row for row in rt.db.list_run_steps("run_unit_checkpoint")}
    assert steps["s1"]["status"] == "done"
    assert steps["s2"]["status"] == "done"
    assert steps["s3"]["status"] == "failed"

    # 网络恢复后续跑：前两步严格 0 次重跑，从第 3 步直达 done
    fail_step3["on"] = False
    out = _run_pipeline()
    assert out == {"r1": {"v": 10}, "r2": {"v": 20}, "r3": {"v": 30}}
    assert calls == {"s1": 1, "s2": 1, "s3": 5}
    assert any("断点复用已完成步骤：第一步" in msg for msg in progress_msgs)
    assert rt.db.get_agent_run("run_unit_checkpoint")["status"] == "done"

    # 不可重试错误（ValueError）：严格执行 1 次立即抛出，不浪费重试
    bad_calls = {"n": 0}
    dr_bad = DurableRun(rt.db, "run_bad_logic", kind="unit_test", max_retries=3, backoff_base=0.0)
    dr_bad.start_or_resume()

    def _bad():
        bad_calls["n"] += 1
        raise ValueError("bad param")

    with pytest.raises(ValueError, match="bad param"):
        dr_bad.run_step("bad", "参数校验", _bad)
    assert bad_calls["n"] == 1
    assert is_transient_error(ValueError("x"))[0] is False


def test_self_improve_interrupt_resume_zero_recompute_and_api_endpoints(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    prop = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    assert prop["ok"] is True
    stage_id = prop["stage"]["id"]
    rt.grant_self_improve(stage_id, ["watchlist", "research", "backtest"])

    # 统计前置步骤（pick 的 tape_board）与研究步骤（research）的真实执行次数
    counters = {"pick": 0, "research": 0}
    orig_tape_board = rt.tape_board
    orig_season = rt.run_family_season
    fail_research = {"on": True}

    def counted_tape_board(*args, **kwargs):
        counters["pick"] += 1
        return orig_tape_board(*args, **kwargs)

    def flaky_season(*args, **kwargs):
        counters["research"] += 1
        if fail_research["on"]:
            raise httpx.ConnectError("binance hiccup")
        return orig_season(*args, **kwargs)

    monkeypatch.setattr(rt, "tape_board", counted_tape_board)
    monkeypatch.setattr(rt, "run_family_season", flaky_season)

    # 首次执行：diagnose 与 pick 落盘完成，research 遇瞬断重试 3 次后安全停在 interrupted
    first = rt.run_self_improve(stage_id, retry_backoff_base=0.0)
    assert first["ok"] is False
    assert first["interrupted"] is True
    assert first["reason"] == "transient_network"
    assert first["status"] == "interrupted"
    assert first["completed_steps_n"] >= 2
    assert first["interrupted_reason"]
    assert counters["pick"] >= 1
    assert counters["research"] == 4  # 1 次首跑 + 3 次重试

    pick_calls_before = counters["pick"]
    steps_before = {row["step_key"]: row for row in rt.db.list_run_steps(f"run_{stage_id}")}
    assert steps_before["diagnose"]["status"] == "done"
    assert steps_before["pick"]["status"] == "done"
    assert steps_before["research"]["status"] == "failed"

    # 通过 API 查询 GET /v1/runs 与 GET /v1/runs/{run_id}
    app = create_app(rt)
    client = TestClient(app)
    runs_resp = client.get("/v1/runs")
    assert runs_resp.status_code == 200
    assert any(r["run_id"] == f"run_{stage_id}" and r["status"] == "interrupted" for r in runs_resp.json()["runs"])

    detail_resp = client.get(f"/v1/runs/run_{stage_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["run"]["status"] == "interrupted"
    assert len(detail_resp.json()["steps"]) >= 3
    assert client.get("/v1/runs/run_missing_xyz").status_code == 404

    # 网络恢复后通过 POST /v1/self-improve/{stage_id}/resume?drain=true 续跑至 done
    fail_research["on"] = False
    resumed_resp = client.post(f"/v1/self-improve/{stage_id}/resume?drain=true")
    assert resumed_resp.status_code == 200
    resumed = resumed_resp.json()
    assert resumed["ok"] is True
    assert resumed["status"] == "done"
    assert resumed["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False
    # 续跑时 diagnose 与 pick 严格 0 次重跑：timestamps 与 tape_board(force=True) 均未重调
    steps_after = {row["step_key"]: row for row in rt.db.list_run_steps(f"run_{stage_id}")}
    assert steps_after["diagnose"]["finished_at"] == steps_before["diagnose"]["finished_at"]
    assert steps_after["pick"]["finished_at"] == steps_before["pick"]["finished_at"]
    assert steps_after["research"]["status"] == "done"
    assert rt.db.get_agent_run(f"run_{stage_id}")["status"] == "done"
    assert pick_calls_before >= 1

    # 再造一个 interrupted 阶段验证 POST /v1/self-improve/{id}/dismiss（暂不继续）
    prop2 = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    sid2 = prop2["stage"]["id"]
    rt.grant_self_improve(sid2, ["research"])
    rt.db.patch_self_improve_stage(sid2, {"status": "interrupted"})
    rt.db.upsert_agent_run(
        run_id=f"run_{sid2}",
        kind="self_improve",
        ref_id=sid2,
        status="interrupted",
        error_code="transient_network",
    )
    dis_resp = client.post(f"/v1/self-improve/{sid2}/dismiss")
    assert dis_resp.status_code == 200
    assert dis_resp.json()["status"] == "dismissed"
    assert rt.db.get_self_improve_stage(sid2)["status"] == "dismissed"
    assert rt.db.get_agent_run(f"run_{sid2}")["status"] == "dismissed"
    assert rt.settings.live_enabled() is False


def test_pulse_agent_retries_transient_http_errors_and_recovers(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    ep = LlmEndpoint(
        provider="openai",
        base_url="https://mock-llm.invalid/v1",
        api_key="test-key",
        model="grok-4",
        label="grok-4",
    )
    agent = PulseAgent(rt, ep)
    agent._retry_backoff_base = 0.0

    # 1) _complete：前 2 次分别抛出 TimeoutException 与 502 HTTPStatusError，第 3 次成功
    post_attempts = {"n": 0}

    def fake_post(self_client, url, **kwargs):
        post_attempts["n"] += 1
        req = httpx.Request("POST", url)
        if post_attempts["n"] == 1:
            raise httpx.TimeoutException("read timeout", request=req)
        if post_attempts["n"] == 2:
            return httpx.Response(502, request=req, text="bad gateway")
        return httpx.Response(
            200,
            request=req,
            json={"choices": [{"message": {"role": "assistant", "content": "恢复成功，这是正常答复。"}}]},
        )

    # 模拟流式端返回 400 触发回退 _complete，验证完整 converse 端到端自动恢复
    def fake_iter_stream(messages):
        raise RuntimeError("stream_400")

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(agent, "_iter_stream", fake_iter_stream)

    res = agent.converse("你好，简单打个招呼")
    assert post_attempts["n"] == 3
    assert "恢复成功" in res["reply"]

    # 2) call_with_transient_retry：429 限流触发重试并回调 on_retry，非瞬时 400 立刻抛出
    retry_log: list[tuple[int, str]] = []
    hits = {"n": 0}

    def _flaky_429():
        hits["n"] += 1
        if hits["n"] == 1:
            req = httpx.Request("POST", "https://mock.invalid")
            raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req))
        return "ok"

    got = call_with_transient_retry(
        _flaky_429,
        max_retries=2,
        backoff_base=0.0,
        on_retry=lambda att, code: retry_log.append((att, code)),
    )
    assert got == "ok"
    assert retry_log == [(1, "rate_limit")]

    bad_hits = {"n": 0}

    def _bad_400():
        bad_hits["n"] += 1
        req = httpx.Request("POST", "https://mock.invalid")
        raise httpx.HTTPStatusError("400", request=req, response=httpx.Response(400, request=req))

    with pytest.raises(httpx.HTTPStatusError):
        call_with_transient_retry(_bad_400, max_retries=2, backoff_base=0.0)
    assert bad_hits["n"] == 1


def test_recover_zombie_runs_preserves_live_same_pid_stage(tmp_path: Path):
    rt = _runtime(tmp_path)
    prop = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    stage_id = prop["stage"]["id"]
    rt.grant_self_improve(stage_id, ["research"])
    rt.db.patch_self_improve_stage(stage_id, {"status": "running"})
    # 同进程当前 PID 且心跳新鲜的活任务
    rt.db.upsert_agent_run(
        run_id=f"run_{stage_id}",
        kind="self_improve",
        ref_id=stage_id,
        status="running",
        current_step="research",
        pid=os.getpid(),
    )

    healed = recover_zombie_runs(rt.db, current_pid=os.getpid(), stale_seconds=900.0)
    assert healed == {"healed_runs": 0, "healed_stages": 0}
    assert rt.db.get_agent_run(f"run_{stage_id}")["status"] == "running"
    assert rt.db.get_self_improve_stage(stage_id)["status"] == "running"

    # 遗留无 agent_run 的老阶段：超时才治愈，未超时不误杀
    prop2 = rt.propose_self_improve(mode="thrifty", sleeve_id="us_equity")
    assert prop2["ok"] is False  # 因为 stage_id 仍在 running
    rt.db.patch_self_improve_stage(stage_id, {"status": "done"})
    rt.db.upsert_agent_run(
        run_id=f"run_{stage_id}",
        kind="self_improve",
        ref_id=stage_id,
        status="done",
        pid=os.getpid(),
    )
    prop3 = rt.propose_self_improve(mode="thrifty", sleeve_id="us_equity")
    sid3 = prop3["stage"]["id"]
    rt.grant_self_improve(sid3, ["research"])
    rt.db.patch_self_improve_stage(sid3, {"status": "running"})
    # 无 agent_run 且刚刚更新：不误杀
    assert recover_zombie_runs(rt.db, current_pid=os.getpid(), stale_seconds=900.0)["healed_stages"] == 0
    assert rt.db.get_self_improve_stage(sid3)["status"] == "running"
    # 把 updated 改旧到 2 小时前：正确治愈
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    with rt.db._lock:
        rt.db._conn.execute("UPDATE self_improve_stages SET updated = ? WHERE id = ?", (old_ts, sid3))
        rt.db._conn.commit()
    assert recover_zombie_runs(rt.db, current_pid=os.getpid(), stale_seconds=900.0)["healed_stages"] == 1
    assert rt.db.get_self_improve_stage(sid3)["status"] == "interrupted"


def test_async_resume_returns_running_and_start_run_return_200_on_interrupted(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    app = create_app(rt)
    client = TestClient(app)

    # 1) /start 与 /run 遇到瞬断返回 HTTP 200 且 interrupted=True（不再误报 HTTP 400）
    prop = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    sid1 = prop["stage"]["id"]

    orig_run = rt.run_self_improve

    def _always_connect_err(*args, **kwargs):
        raise httpx.ConnectError("upstream down")

    monkeypatch.setattr(rt, "run_family_season", _always_connect_err)
    monkeypatch.setattr(
        rt,
        "run_self_improve",
        lambda s_id, **kw: orig_run(s_id, **{**kw, "retry_backoff_base": 0.0}),
    )
    start_resp = client.post(
        f"/v1/self-improve/{sid1}/start",
        json={"scopes": ["research"]},
    )
    assert start_resp.status_code == 200
    body = start_resp.json()
    assert body["ok"] is False
    assert body["interrupted"] is True
    assert body["status"] == "interrupted"

    # /run 对 granted 阶段遇瞬断同样返回 HTTP 200 且 interrupted=True
    prop2 = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    sid2 = prop2["stage"]["id"]
    rt.grant_self_improve(sid2, ["research"])
    run_resp = client.post(f"/v1/self-improve/{sid2}/run")
    assert run_resp.status_code == 200
    assert run_resp.json()["interrupted"] is True

    # 2) 异步 /resume (drain=false) 必须在返回前同步落盘 status="running"，杜绝旧态竞态
    release_worker = threading.Event()
    entered_worker = threading.Event()

    def _blocked_run(s_id, **kw):
        entered_worker.set()
        release_worker.wait(timeout=3.0)
        return {
            **rt._self_improve_card_fields(rt.db.patch_self_improve_stage(s_id, {"status": "done"})),
            "ok": True,
        }

    monkeypatch.setattr(rt, "run_self_improve", _blocked_run)
    async_resp = client.post(f"/v1/self-improve/{sid1}/resume")
    assert async_resp.status_code == 200
    async_body = async_resp.json()
    assert async_body["ok"] is True
    assert async_body["status"] == "running"
    assert async_body["stage"]["status"] == "running"
    assert rt.db.get_self_improve_stage(sid1)["status"] == "running"
    # 后台正在跑时并发再点一次 resume 被拒绝，绝不双启动
    dup_resp = client.post(f"/v1/self-improve/{sid1}/resume")
    assert dup_resp.status_code == 400
    release_worker.set()
    entered_worker.wait(timeout=2.0)


def test_pulse_iter_stream_retries_before_first_delta_but_never_after(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    ep = LlmEndpoint(
        provider="openai",
        base_url="https://mock-stream.invalid/v1",
        api_key="k",
        model="grok-4",
        label="grok-4",
    )
    agent = PulseAgent(rt, ep)
    agent._retry_backoff_base = 0.0

    # 场景 A：建连前前 2 次遇 ConnectError 与 503，第 3 次流式成功
    calls_a = {"n": 0}

    class _FakeRespA:
        def __init__(self, status_code: int, lines: list[str]) -> None:
            self.status_code = status_code
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_lines(self):
            yield from self._lines

    def fake_stream_a(self_client, method, url, **kwargs):
        calls_a["n"] += 1
        if calls_a["n"] == 1:
            raise httpx.ConnectError("conn reset")
        if calls_a["n"] == 2:
            return _FakeRespA(503, [])
        return _FakeRespA(
            200,
            [
                'data: {"choices":[{"delta":{"content":"流式恢复"}}]}',
                'data: {"choices":[{"delta":{"content":"成功"}}]}',
                "data: [DONE]",
            ],
        )

    monkeypatch.setattr(httpx.Client, "stream", fake_stream_a)
    events_a = list(agent._iter_stream([{"role": "user", "content": "hi"}]))
    assert calls_a["n"] == 3
    retry_thoughts = [e["text"] for e in events_a if e.get("type") == "thought"]
    assert len(retry_thoughts) == 2
    msg_a = next(e["message"] for e in events_a if e.get("type") == "message")
    assert msg_a["content"] == "流式恢复成功"

    # 场景 B：已流出首个文本片段后断连，绝不重复重试以免文字重复
    calls_b = {"n": 0}

    class _MidDropResp:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_lines(self):
            yield 'data: {"choices":[{"delta":{"reasoning_content":"先想一下"}}]}'
            raise httpx.RemoteProtocolError("peer closed mid-stream")

    def fake_stream_b(self_client, method, url, **kwargs):
        calls_b["n"] += 1
        return _MidDropResp()

    monkeypatch.setattr(httpx.Client, "stream", fake_stream_b)
    collected_b: list[dict[str, Any]] = []
    with pytest.raises(httpx.RemoteProtocolError):
        for ev in agent._iter_stream([{"role": "user", "content": "hi"}]):
            collected_b.append(ev)
    assert calls_b["n"] == 1
    assert any(e.get("type") == "thought" and "先想一下" in e.get("text", "") for e in collected_b)


def test_resume_preserves_mix_harness_fills_delta_and_merged_research_view(tmp_path: Path, monkeypatch):
    rt = _runtime(tmp_path)
    # 构造明确多头波段 BTCUSDT K 线，确保纯多头现货口径下至少 2 只因子入选模拟盘 -> 触发 mix_planet 与第二沙箱成交
    rng = np.random.default_rng(1)
    idx = np.arange(800, dtype=float)
    rets = 0.0008 + 0.0022 * np.sin(idx / 45.0) + rng.normal(0.0, 0.005, size=800)
    closes = 30000.0 * np.cumprod(1.0 + rets)
    t0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    long_bars = [
        Bar(
            ts=t0 + timedelta(hours=i),
            open=float(px),
            high=float(px * 1.004),
            low=float(px * 0.996),
            close=float(px),
            volume=100.0,
        )
        for i, px in enumerate(closes)
    ]
    binance = rt.markets.get("binance_spot")
    orig_candles = binance.candles
    monkeypatch.setattr(
        binance,
        "candles",
        lambda symbol, timeframe="1h", limit=1000: (
            list(long_bars[-min(len(long_bars), int(limit)) :])
            if symbol == "BTCUSDT"
            else orig_candles(symbol, timeframe=timeframe, limit=limit)
        ),
    )

    # 让 second_sandbox 写入 1 笔真实模拟订单，验证 fills_delta 在断点续跑后绝不归零
    orig_advance = rt.advance_second_sandbox
    sandbox_calls = {"n": 0}

    def _advance_with_fill(*args, **kwargs):
        sandbox_calls["n"] += 1
        rt.db.add_order(
            {
                "id": f"ord_test_{sandbox_calls['n']}",
                "ts": datetime.now(timezone.utc).isoformat(),
                "market_id": "binance_spot",
                "sleeve_id": "crypto_spot",
                "asteroid_id": "ast_rsi14_mr_crypto_spot",
                "symbol": "BTCUSDT",
                "side": "buy",
                "quantity": 0.01,
                "price": 30500.0,
                "fee": 0.15,
                "factor_id": "rsi14_mr",
                "tape": "synthetic",
                "sandbox": "second",
                "mode": "paper",
            }
        )
        return orig_advance(*args, **kwargs)

    monkeypatch.setattr(rt, "advance_second_sandbox", _advance_with_fill)

    # 在二轮续跑（continue_round）时注入瞬时网络中断，确保前置 mix_planet / harness / second_sandbox 全部已完成
    orig_continue = rt._self_improve_continue_round
    fail_continue = {"on": True}

    def _flaky_continue(*args, **kwargs):
        if fail_continue["on"]:
            raise httpx.ConnectError("drop in round 2")
        return orig_continue(*args, **kwargs)

    monkeypatch.setattr(rt, "_self_improve_continue_round", _flaky_continue)

    prop = rt.propose_self_improve(mode="thrifty", sleeve_id="crypto_spot")
    stage_id = prop["stage"]["id"]
    rt.grant_self_improve(
        stage_id,
        ["research", "mix_planet", "backtest", "paper_trade", "harness_edit"],
    )

    first = rt.run_self_improve(stage_id, retry_backoff_base=0.0)
    assert first["ok"] is False
    assert first["interrupted"] is True
    assert sandbox_calls["n"] >= 1

    mixes_after_first = [a["id"] for a in rt.list_asteroids() if a.get("mix")]
    assert len(mixes_after_first) >= 1
    harness_ver_after_first = rt.get_harness("crypto_spot").version
    steps_before = {row["step_key"]: row for row in rt.db.list_run_steps(f"run_{stage_id}")}
    assert steps_before["mix_planet"]["status"] == "done"
    assert steps_before["harness_pre_plan"]["status"] == "done"
    assert steps_before["harness_post_plan"]["status"] == "done"
    assert steps_before["second_sandbox"]["status"] == "done"
    run_row = rt.db.get_agent_run(f"run_{stage_id}")
    assert run_row["checkpoint"]["fills_before"] == 0
    orders_after_first = len(rt.db.fetchall("SELECT id FROM orders"))
    assert orders_after_first >= 1

    # 网络恢复后从断点续跑至 done
    fail_continue["on"] = False
    resumed = rt.resume_self_improve(stage_id, drain=True, retry_backoff_base=0.0)
    assert resumed["ok"] is True
    assert resumed["status"] == "done"

    steps_after = {row["step_key"]: row for row in rt.db.list_run_steps(f"run_{stage_id}")}
    # 1) 不重复造组合小行星，mix_planet 断点复用
    mixes_after_resume = [a["id"] for a in rt.list_asteroids() if a.get("mix")]
    assert mixes_after_resume == mixes_after_first
    assert steps_after["mix_planet"]["finished_at"] == steps_before["mix_planet"]["finished_at"]
    # 2) 不重复递增说明书版本，pre/post 说明书步骤均断点复用
    assert rt.get_harness("crypto_spot").version == harness_ver_after_first
    assert steps_after["harness_pre_plan"]["finished_at"] == steps_before["harness_pre_plan"]["finished_at"]
    assert steps_after["harness_post_plan"]["finished_at"] == steps_before["harness_post_plan"]["finished_at"]
    # 3) second_sandbox 断点复用不重跑，且 fills_delta 基于持久化的 fills_before=0 完整保留（不归零）
    assert steps_after["second_sandbox"]["finished_at"] == steps_before["second_sandbox"]["finished_at"]
    brief = resumed["briefing"]
    assert brief["trade"]["fills_delta"] >= orders_after_first
    # 4) research_view 同时保留第一轮与第二轮合并结果
    assert brief["continued"] is True
    assert len(brief["research"]) >= 2

