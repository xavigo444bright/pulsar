from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from pulsar.agents.compaction import (
    FoldTracker,
    _extract_entities,
    extract_compaction_memories,
    flush_pre_compaction_memories,
    make_llm_summarizer,
)
from pulsar.agents.compress import (
    estimate_tokens,
    fold_history,
    model_context_budget,
    parse_summary,
)
from pulsar.agents.context_loop import (
    COMPACT_FLUSHED_NOTICE_ZH,
    COMPACT_NOTICE_ZH,
    manage,
    snapshot,
)
from pulsar.agents.pulse import LONG_TOOLS, PulseAgent
from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.markets.quote_stream import StreamSession
from pulsar.ports.market import Bar
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


class _ScriptedConnector:
    def __init__(
        self,
        *,
        ok: bool = True,
        reason: str | None = None,
        missed: list[str] | None = None,
        bars: list[tuple[str, Bar]] | None = None,
    ) -> None:
        self.ok = ok
        self.reason = reason
        self.missed = {name.upper() for name in (missed or [])}
        self.bars = list(bars or [])
        self.stopped = False

    def __call__(self, targets, since_by_symbol, on_bar):
        ch = targets[0].channel if targets else ""
        subscribed = [item.symbol for item in targets if item.symbol not in self.missed]
        missed_rows = [
            {"symbol": item.symbol, "reason": self.reason or "qualify_failed"}
            for item in targets
            if item.symbol in self.missed
        ]
        if not self.ok or not subscribed:
            return StreamSession(
                ok=False,
                reason=self.reason or "unavailable",
                channel=ch,
                missed=[{"symbol": item.symbol, "reason": self.reason or "unavailable"} for item in targets],
            )
        by_market = {item.symbol: item.market_id for item in targets}
        for sym, bar in self.bars:
            if sym in by_market and sym not in self.missed:
                on_bar(by_market[sym], sym, bar)
        return StreamSession(
            ok=True,
            channel=ch,
            subscribed=subscribed,
            missed=missed_rows,
            _stop=lambda: setattr(self, "stopped", True),
        )


# ---------------------------------------------------------------------------
# 1. 实时行情订阅三态诚实展示
# ---------------------------------------------------------------------------


def test_quote_stream_three_states_and_channels(tmp_path: Path):
    rt = _runtime(tmp_path)
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))

    # 尚未启动：stopped + 未开启 + 列出待订通道
    idle = rt.quote_stream_status()
    assert idle["running"] is False
    assert idle["state"] == "stopped"
    assert idle["summary_zh"] == "未开启"
    assert idle["orders"] is False
    assert idle["wrote_research"] is False
    assert idle["channels"]["binance_public"]["label_zh"] == "币安公开流"
    assert idle["channels"]["ibkr"]["label_zh"] == "盈透 TWS"
    assert idle["channels"]["binance_public"]["ok"] is False
    assert idle["channels"]["ibkr"]["ok"] is False
    assert idle["channels"]["binance_public"]["targets_n"] >= 1
    assert idle["channels"]["ibkr"]["targets_n"] >= 1

    # 仅币安连上、盈透 TWS 未通：running=True 但 state=partial，诚实短句
    bn_ok = _ScriptedConnector(ok=True)
    ib_down = _ScriptedConnector(ok=False, reason="tws_unavailable")
    partial = rt.start_quote_stream(connectors={"binance_public": bn_ok, "ibkr": ib_down})
    assert partial["running"] is True
    assert partial["state"] == "partial"
    assert partial["summary_zh"] == "仅币安已连 · 盈透 TWS 未通"
    assert partial["channels"]["binance_public"]["ok"] is True
    assert partial["channels"]["binance_public"]["missed_n"] == 0
    assert partial["channels"]["ibkr"]["ok"] is False
    assert partial["channels"]["ibkr"]["subscribed_n"] == 0
    assert partial["channels"]["ibkr"]["missed_n"] == partial["channels"]["ibkr"]["targets_n"]
    assert partial["channels"]["ibkr"]["reason"] == "tws_unavailable"
    assert len(partial["not_subscribed"]) == partial["channels"]["ibkr"]["targets_n"]
    assert partial["orders"] is False
    assert partial["wrote_research"] is False
    assert not (tmp_path / "tapes").exists()

    # 停掉回到 stopped
    stopped = rt.stop_quote_stream()
    assert stopped["running"] is False
    assert stopped["state"] == "stopped"
    assert stopped["summary_zh"] == "未开启"

    # 全部通道全部订上：state=all + 全部已订阅
    bn_all = _ScriptedConnector(ok=True)
    ib_all = _ScriptedConnector(ok=True)
    all_ok = rt.start_quote_stream(connectors={"binance_public": bn_all, "ibkr": ib_all})
    assert all_ok["running"] is True
    assert all_ok["state"] == "all"
    assert all_ok["summary_zh"] == "全部已订阅"
    assert all_ok["not_subscribed"] == []
    assert all_ok["channels"]["binance_public"]["ok"] is True
    assert all_ok["channels"]["ibkr"]["ok"] is True
    rt.stop_quote_stream()

    # 两条通道都通但个别标的未订上：state=partial + 部分标的未订阅
    bn_full = _ScriptedConnector(ok=True)
    ib_miss_one = _ScriptedConnector(ok=True, missed=["SPY"], reason="qualify_failed")
    miss_one = rt.start_quote_stream(connectors={"binance_public": bn_full, "ibkr": ib_miss_one})
    assert miss_one["running"] is True
    assert miss_one["state"] == "partial"
    assert miss_one["summary_zh"] == "部分标的未订阅"
    assert miss_one["channels"]["binance_public"]["ok"] is True
    assert miss_one["channels"]["ibkr"]["ok"] is False
    assert miss_one["channels"]["ibkr"]["missed_n"] == 1
    assert miss_one["channels"]["ibkr"]["reason"] == "qualify_failed"
    rt.stop_quote_stream()

    # 两条通道全部失败：state=stopped + 未开启含通道提示
    bn_fail = _ScriptedConnector(ok=False, reason="binance_stream_unavailable")
    ib_fail = _ScriptedConnector(ok=False, reason="tws_unavailable")
    none_ok = rt.start_quote_stream(connectors={"binance_public": bn_fail, "ibkr": ib_fail})
    assert none_ok["running"] is False
    assert none_ok["state"] == "stopped"
    assert "未开启" in none_ok["summary_zh"]
    assert "币安公开流" in none_ok["summary_zh"]
    assert "盈透 TWS" in none_ok["summary_zh"]

    # 确认没有下单、没有写研究档案
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert not (tmp_path / "tapes").exists()


def test_quote_stream_http_exposes_three_state_fields(tmp_path: Path):
    rt = _runtime(tmp_path)
    bn = _ScriptedConnector(ok=True)
    ib = _ScriptedConnector(ok=False, reason="tws_unavailable")
    rt.start_quote_stream = lambda connectors=None: rt._get_quote_stream().start(
        connectors={"binance_public": bn, "ibkr": ib}
    )
    client = TestClient(create_app(rt))

    before = client.get("/v1/quote-stream").json()
    assert before["state"] == "stopped"
    assert before["summary_zh"] == "未开启"

    started = client.post("/v1/quote-stream/start").json()
    assert started["state"] == "partial"
    assert started["summary_zh"] == "仅币安已连 · 盈透 TWS 未通"
    assert started["channels"]["ibkr"]["reason"] == "tws_unavailable"

    polled = client.get("/v1/quote-stream").json()
    assert polled["state"] == "partial"
    assert polled["summary_zh"] == "仅币安已连 · 盈透 TWS 未通"

    rt.stop_quote_stream()


# ---------------------------------------------------------------------------
# 2. 动态模型上下文预算与中英 Token 估算
# ---------------------------------------------------------------------------


def test_estimate_tokens_distinguishes_cjk_and_ascii():
    assert estimate_tokens("") == 0
    zh_tokens = estimate_tokens("量化研究回测留出验证换手率与最大回撤" * 5)
    en_tokens = estimate_tokens("walk forward backtest sharpe turnover " * 2)
    assert zh_tokens > 0
    assert en_tokens > 0
    # 相同字符长度下，中文 token 密度明显高于英文
    same_len_zh = "回" * 100
    same_len_en = "a" * 100
    assert estimate_tokens(same_len_zh) > estimate_tokens(same_len_en) * 2


def test_model_context_budget_varies_by_family_and_respects_explicit_override(monkeypatch):
    default_settings = Settings()
    g4 = model_context_budget("grok-4", default_settings)
    g3 = model_context_budget("grok-3-mini", default_settings)
    ds = model_context_budget("DeepSeek · deepseek-chat", default_settings)
    cl = model_context_budget("claude-3-7-sonnet", default_settings)
    gm = model_context_budget("gemini-2.5-pro", default_settings)
    gp = model_context_budget("gpt-4o", default_settings)
    rl = model_context_budget("rules", default_settings)

    assert g4["explicit"] is False
    assert gm["budget_tokens"] > g4["budget_tokens"] > cl["budget_tokens"] > g3["budget_tokens"] > ds["budget_tokens"] > rl["budget_tokens"]
    assert gp["budget_tokens"] > ds["budget_tokens"]
    assert ds["model"] == "deepseek-chat"

    # 显式 Settings 参数覆盖
    explicit_settings = Settings(pulsar_context_chars=12_345)
    ov = model_context_budget("grok-4", explicit_settings)
    assert ov["explicit"] is True
    assert ov["budget_chars"] == 12_345
    assert ov["budget_tokens"] > 0

    # 环境变量 PULSAR_CONTEXT_CHARS 覆盖
    monkeypatch.setenv("PULSAR_CONTEXT_CHARS", "54321")
    env_settings = Settings()
    ov_env = model_context_budget("deepseek-chat", env_settings)
    assert ov_env["explicit"] is True
    assert ov_env["budget_chars"] == 54_321


# ---------------------------------------------------------------------------
# 3. 折叠前正负向长期记忆蒸馏
# ---------------------------------------------------------------------------


def test_pre_compaction_memory_flush_positive_negative_dedup_and_noise_filter(tmp_path: Path):
    rt = _runtime(tmp_path)
    ts1 = "2026-11-20T08:00:00+00:00"
    ts2 = "2026-11-20T08:05:00+00:00"
    ts3 = "2026-11-20T08:10:00+00:00"
    older_turns = [
        {"id": 1, "role": "user", "content": "今天午饭吃什么，天气不错哈哈", "created": ts1},
        {"id": 2, "role": "assistant", "content": "嗯，挺好，随便聊聊。", "created": ts1},
        {
            "id": 3,
            "role": "user",
            "content": "以后每次回测必须先核对佣金，不要混不同资产线",
            "created": ts1,
        },
        {
            "id": 4,
            "role": "assistant",
            "content": "ast_macd_hist_crypto_spot 在 BTCUSDT 上时段留出未击败 RSI(14)，且换手过高（turnover_too_high）。",
            "tool": "backtest_asteroid",
            "created": ts2,
        },
        {
            "id": 5,
            "role": "assistant",
            "content": "美股 SPY 本地盘口存在数据缺口，K线不足且已过时。",
            "tool": "diagnose_tape",
            "created": ts3,
        },
        {
            "id": 6,
            "role": "assistant",
            "content": "ast_donchian_20_us_equity 在 SPY 上走步通过，留出胜出且稳健有效。",
            "tool": "backtest_asteroid",
            "created": ts3,
        },
    ]

    extracted = extract_compaction_memories(older_turns)
    assert len(extracted["positive"]) >= 2
    assert len(extracted["negative"]) >= 2
    assert not any("午饭" in row["body"] for row in extracted["positive"])
    assert not any("午饭" in row["why"] for row in extracted["negative"])

    # 首次写入
    first = flush_pre_compaction_memories(rt.db, older_turns, session_id="sess_1")
    assert first["positive_n"] >= 2
    assert first["negative_n"] >= 2
    assert first["flushed_n"] == first["positive_n"] + first["negative_n"]

    pinned = rt.db.list_coaching(status="pinned")
    assert any("佣金" in str(row.get("body") or "") for row in pinned)
    assert any("donchian" in str(row.get("body") or "") for row in pinned)

    mems = rt.db.search_failure_memories(limit=50)
    assert any(
        row.get("factor_id") == "macd_hist"
        and row.get("sleeve_id") == "crypto_spot"
        and row.get("reason") == "turnover_too_high"
        and ts2 in str(row.get("conditions") or "")
        for row in mems
    )
    assert any(
        row.get("sleeve_id") == "us_equity"
        and row.get("reason") == "data_gap"
        and "SPY" in str(row.get("conditions") or "")
        and ts3 in str(row.get("conditions") or "")
        for row in mems
    )

    # 重复蒸馏同样 older_turns 必须去重，不能重复刷库
    second = flush_pre_compaction_memories(rt.db, older_turns, session_id="sess_1")
    assert second["flushed_n"] == 0
    assert second["positive_n"] == 0
    assert second["negative_n"] == 0


def test_compaction_filters_questions_hypotheticals_user_chatter_and_acronyms(tmp_path: Path):
    rt = _runtime(tmp_path)
    ts = "2026-11-21T09:00:00+00:00"
    noisy_turns = [
        {"id": 1, "role": "user", "content": "这次 ast_macd_crypto_spot 回测击败 RSI(14) 了吗？", "created": ts},
        {"id": 2, "role": "user", "content": "为什么美股 SPY 回测失败了？", "created": ts},
        {"id": 3, "role": "user", "content": "如果换手过高怎么办，比如 BTCUSDT？", "created": ts},
        {"id": 4, "role": "user", "content": "假如美股 SPY 回撤过大，是不是应该先停一停", "created": ts},
        {"id": 5, "role": "user", "content": "倘若 ast_rsi14_slope_crypto_spot 击败现任冠军，我们就加仓", "created": ts},
        {
            "id": 6,
            "role": "user",
            "content": "我随便聊聊，听说 ast_donchian_20_us_equity 在 SPY 上击败现任冠军并且晋升成功。",
            "created": ts,
        },
        {
            "id": 7,
            "role": "user",
            "content": "FOMC 决议和 FED 讲话后 VWAP、KDJ、BUY、SELL 指标回撤过大，SEC 对 AI 和 UI 与 API 的监管也有缺口。",
            "created": ts,
        },
        {
            "id": 8,
            "role": "assistant",
            "content": "FOMC、FED、SEC、VWAP、KDJ、BUY、SELL、AI、UI、API 这些术语本身回撤过大不算失败记录。",
            "created": ts,
        },
    ]

    extracted = extract_compaction_memories(noisy_turns)
    assert extracted["positive"] == []
    assert extracted["negative"] == []

    flushed = flush_pre_compaction_memories(rt.db, noisy_turns, session_id="sess_noise")
    assert flushed["flushed_n"] == 0
    assert rt.db.list_coaching() == []
    assert rt.db.search_failure_memories(limit=50) == []

    # 校验常见英文缩写绝不会被误识别为美股标的并归入 us_equity
    for acronym in ("FOMC", "FED", "SEC", "VWAP", "KDJ", "BUY", "SELL", "LONG", "SHORT", "AI", "UI", "API", "GDP", "CPI", "PCE", "ETF"):
        sleeve, factor, symbol = _extract_entities(f"今天讨论 {acronym} 的影响")
        assert symbol is None, f"{acronym} 不应被误判为标的"
        assert sleeve is None, f"{acronym} 不应被误归入 us_equity"
        assert factor is None

    # 明确交易对 / 期货 / 白名单股票 / $TICKER 仍可准确识别
    assert _extract_entities("BTCUSDT 换手过高") == ("crypto_spot", None, "BTCUSDT")
    assert _extract_entities("ETH-USD 存在数据缺口") == ("crypto_spot", None, "ETH-USD")
    assert _extract_entities("MES 回撤过大") == ("us_future", None, "MES")
    assert _extract_entities("SPY 存在数据缺口") == ("us_equity", None, "SPY")
    assert _extract_entities("$RKLB 存在数据缺口") == ("us_equity", None, "RKLB")


def test_fold_history_secondary_trim_flushes_without_skip_or_duplication(tmp_path: Path):
    rt = _runtime(tmp_path)
    turns = [
        {
            "id": 1,
            "role": "user",
            "content": "以后每次回测必须先核对佣金，不要混资产线。" + "细节记录" * 90,
        },
        {
            "id": 2,
            "role": "assistant",
            "content": "ast_macd_hist_crypto_spot 在 BTCUSDT 上换手过高（turnover_too_high）。" + "说明" * 170,
            "tool": "backtest_asteroid",
        },
        {"id": 3, "role": "user", "content": "继续排查第三条记录。" + "甲" * 80},
        {
            "id": 4,
            "role": "assistant",
            "content": "美股 SPY 本地盘口存在数据缺口，K线不足且已过时。" + "乙" * 60,
            "tool": "diagnose_tape",
        },
        {"id": 5, "role": "user", "content": "看下最新状态"},
    ]

    summarizer_seen: list[list[int]] = []

    # 第一次裁剪只折走 id=1,2；返回偏长的五栏语义摘要，触发二次裁剪把 id=3,4 继续折进 older
    def verbose_summarizer(prior: str, older: list[dict]) -> str:
        summarizer_seen.append([int(item["id"]) for item in older])
        return (
            "意图：" + "详细梳理历史讨论目标与已确认约束条件，" * 26 + "\n"
            "对准：ast_macd_hist_crypto_spot\n"
            "工具：backtest_asteroid\n"
            "结论：" + "BTCUSDT 换手过高 turnover_too_high，需继续核对样本与成本口径；" * 10 + "\n"
            "未完成：继续核对美股盘口与最新状态"
        )

    calls: list[list[int]] = []
    tracker = FoldTracker(rt.db, session_id="sess_sec")

    def spy_on_fold(older_turns: list[dict]) -> None:
        calls.append([int(item["id"]) for item in older_turns])
        tracker.on_fold(older_turns)

    summary, until, recent = fold_history(
        turns,
        "",
        0,
        budget_chars=900,
        summarizer=verbose_summarizer,
        on_fold=spy_on_fold,
    )
    assert summary
    assert summarizer_seen == [[1, 2]]
    assert len(recent) == 1 and recent[0]["id"] == 5
    assert until == 4
    # on_fold 只触发 1 次，且完整包含二次裁剪折走的 id=3、id=4（既不漏掉也不重复刷写）
    assert calls == [[1, 2, 3, 4]]
    assert tracker.compacted is True
    assert tracker.flushed_n >= 3

    pinned = rt.db.list_coaching(status="pinned")
    assert any("佣金" in str(row.get("body") or "") for row in pinned)
    mems = rt.db.search_failure_memories(limit=50)
    assert any(row.get("factor_id") == "macd_hist" and row.get("reason") == "turnover_too_high" for row in mems)
    assert any(row.get("sleeve_id") == "us_equity" and row.get("reason") == "data_gap" for row in mems)


def test_chat_compaction_exposes_context_flags_and_flushes_memories(tmp_path: Path):
    rt = _runtime(tmp_path, pulsar_context_chars=420)
    sid = rt.create_session()["session"]["id"]
    rt.db.add_chat_message(sid, "user", "以后每次开赛前必须检查数据缺口，不要混美股和加密货币")
    rt.db.add_chat_message(
        sid,
        "assistant",
        "ast_rsi14_slope_crypto_spot 在 BTCUSDT 上回撤过大（drawdown_too_high），未击败现任冠军。",
        tool="backtest_asteroid",
    )
    for i in range(8):
        rt.db.add_chat_message(sid, "user" if i % 2 == 0 else "assistant", f"第{i}轮较长讨论内容" * 10)

    res = rt.handle_chat("总览", session_id=sid)
    ctx = res["context"]
    assert ctx["compacted"] is True
    assert ctx["flushed_n"] >= 2
    assert ctx["notice_zh"] == COMPACT_FLUSHED_NOTICE_ZH
    assert ctx["model"] == "rules"
    assert ctx["budget_tokens"] > 0
    assert ctx["used_tokens"] > 0
    assert any("数据缺口" in str(row.get("body") or "") for row in rt.db.list_coaching(status="pinned"))
    assert any(
        row.get("factor_id") == "rsi14_slope" and row.get("reason") == "drawdown_too_high"
        for row in rt.db.search_failure_memories(limit=20)
    )


def test_context_loop_snapshot_and_manage_notice_fields():
    short_msgs = [{"role": "user", "content": "看看总览"}]
    snap = snapshot(short_msgs, 80_000, model="grok-4", budget_tokens=32_000)
    assert snap["model"] == "grok-4"
    assert snap["budget_tokens"] == 32_000
    assert snap["used_tokens"] > 0
    assert snap["compacted"] is False
    assert snap["flushed_n"] == 0
    assert snap["notice_zh"] == ""

    bulky = [
        {"role": "system", "content": "sys"},
        {"role": "tool", "content": "较早工具结果" * 80},
        {"role": "tool", "content": "最新工具结果"},
        {"role": "user", "content": "继续"},
    ]
    managed = manage(bulky, 120, model="deepseek-chat", budget_tokens=48)
    assert managed["compacted"] is True
    assert managed["flushed_n"] == 0
    assert managed["notice_zh"] == COMPACT_NOTICE_ZH
    assert managed["model"] == "deepseek-chat"
    assert managed["budget_tokens"] == 48


# ---------------------------------------------------------------------------
# 4. 语义滚动压缩正常路径与异常/无 key 回退
# ---------------------------------------------------------------------------


def test_fold_history_semantic_summarizer_and_fallbacks():
    turns = [
        {
            "id": 1,
            "role": "user",
            "content": "核对 ast_rsi14_slope_crypto_spot 为什么在 BTCUSDT 上失败",
        },
        {
            "id": 2,
            "role": "assistant",
            "content": "ast_rsi14_slope_crypto_spot 时段留出未击败 RSI(14)，换手过高 turnover_too_high。",
            "tool": "search_archive",
        },
        {"id": 3, "role": "user", "content": "再帮我看一下美股 SPY 的回测曲线和佣金口径" * 4},
        {"id": 4, "role": "assistant", "content": "已读取 SPY 走步结果，夏普为 0.65，未超冠军。" * 4},
        {"id": 5, "role": "user", "content": "下一步查 MES 盘口"},
    ]

    # 正常语义压缩路径：返回规范五栏并保住小行星与工具锚点
    called = {"n": 0}

    def good_summarizer(prior: str, older: list[dict]) -> str:
        called["n"] += 1
        return (
            "意图：排查 BTCUSDT 策略失败原因并核对美股回测\n"
            "对准：ast_rsi14_slope_crypto_spot\n"
            "工具：search_archive\n"
            "结论：BTCUSDT 留出未击败 RSI(14)（turnover_too_high），SPY 夏普 0.65\n"
            "未完成：检查 MES 盘口"
        )

    summary, until, recent = fold_history(
        turns,
        "",
        0,
        budget_chars=110,
        summarizer=good_summarizer,
    )
    assert called["n"] == 1
    assert until >= 2
    assert len(recent) < len(turns)
    parsed = parse_summary(summary)
    assert "BTCUSDT" in parsed["意图"]
    assert "ast_rsi14_slope_crypto_spot" in parsed["对准"]
    assert "search_archive" in parsed["工具"]
    assert "turnover_too_high" in parsed["结论"]

    # 异常回退：summarizer 抛错时无缝回退本地 merge_summary
    def broken_summarizer(prior: str, older: list[dict]) -> str:
        raise RuntimeError("upstream_timeout")

    fallback_summary, fallback_until, _ = fold_history(
        turns,
        "",
        0,
        budget_chars=110,
        summarizer=broken_summarizer,
    )
    assert fallback_until >= 2
    parsed_fb = parse_summary(fallback_summary)
    assert "ast_rsi14_slope_crypto_spot" in parsed_fb["对准"]
    assert "search_archive" in parsed_fb["工具"]

    # 返回空或非五栏格式时无缝回退本地 merge_summary
    empty_summary, _, _ = fold_history(turns, "", 0, budget_chars=110, summarizer=lambda p, o: "")
    garbage_summary, _, _ = fold_history(turns, "", 0, budget_chars=110, summarizer=lambda p, o: "随便说一句非结构化的话")
    assert "ast_rsi14_slope_crypto_spot" in parse_summary(empty_summary)["对准"]
    assert "ast_rsi14_slope_crypto_spot" in parse_summary(garbage_summary)["对准"]


def test_llm_summarizer_handles_network_error_and_pulse_agent_propagates_context(monkeypatch, tmp_path: Path):
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")

    class FailingClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "Client", FailingClient)
    summarizer = make_llm_summarizer(endpoint)
    assert summarizer("", [{"role": "user", "content": "测试"}]) is None

    # PulseAgent 端到端透出 model / budget_tokens / used_tokens / compacted / flushed_n / notice_zh
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "已核对完毕。"}}]}, ensure_ascii=False),
        "data: [DONE]",
    ]

    class FakeStream:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter(lines)

    class StreamOnlyClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, *args, **kwargs):
            return FakeStream()

    monkeypatch.setattr(httpx, "Client", StreamOnlyClient)
    rt = _runtime(tmp_path)
    agent = PulseAgent(rt, endpoint)
    events = list(
        agent.converse_events(
            "你好",
            session_id="s_ctx",
            pre_compacted=True,
            pre_flushed_n=2,
            summarizer=lambda p, o: None,
        )
    )
    done = events[-1]
    assert done["type"] == "done"
    ctx = done["result"]["context"]
    assert ctx["model"] == "grok-4"
    assert ctx["budget_tokens"] == model_context_budget("grok-4", rt.settings)["budget_tokens"]
    assert ctx["used_tokens"] > 0
    assert ctx["compacted"] is True
    assert ctx["flushed_n"] == 2
    assert ctx["notice_zh"] == COMPACT_FLUSHED_NOTICE_ZH


# ---------------------------------------------------------------------------
# 5. 递归自我改进审批卡字段与 POST /v1/self-improve/{stage_id}/dismiss
# ---------------------------------------------------------------------------


def test_self_improve_approval_card_fields_and_dismiss_contract(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    # 1) 报备接口必须包含审批卡所需全部字段
    resp = client.post("/v1/self-improve", json={"mode": "thrifty"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    stage_id = body["stage_id"]
    assert body["id"] == stage_id == body["stage"]["id"]
    assert body["status"] == "proposed"
    assert isinstance(body["target"], dict)
    assert body["target"]["sleeves"]
    assert body["target"]["goal"]
    assert isinstance(body["quote"], dict)
    assert body["quote"] == body["estimate"]
    assert body["quote"]["max_rounds"] >= 1
    assert isinstance(body["scopes"], list) and len(body["scopes"]) > 0
    assert isinstance(body["gates"], dict)
    assert body["gates"]["requires_human_grant"] is True
    assert body["gates"]["live_enabled"] is False
    assert body["gates"]["live_opened_by_loop"] is False
    assert "briefing" in body

    # GET /v1/self-improve/{stage_id} 同样提供完整审批卡字段
    fetched = client.get(f"/v1/self-improve/{stage_id}").json()
    assert fetched["stage_id"] == stage_id
    assert fetched["status"] == "proposed"
    assert fetched["quote"]["max_rounds"] == body["quote"]["max_rounds"]

    # 2) dismiss 对 proposed 生效，置为 dismissed，且不开主网、不产生订单
    orders_before = len(rt.db.fetchall("SELECT id FROM orders"))
    dismissed = client.post(f"/v1/self-improve/{stage_id}/dismiss")
    assert dismissed.status_code == 200
    dis_body = dismissed.json()
    assert dis_body["ok"] is True
    assert dis_body["status"] == "dismissed"
    assert dis_body["stage"]["status"] == "dismissed"
    assert dis_body["live_opened_by_loop"] is False
    assert rt.settings.live_enabled() is False
    assert len(rt.db.fetchall("SELECT id FROM orders")) == orders_before
    assert rt.db.get_self_improve_stage(stage_id)["status"] == "dismissed"

    # 再次 dismiss 已 dismissed 的报备会被拒（400）
    again = client.post(f"/v1/self-improve/{stage_id}/dismiss")
    assert again.status_code == 400
    assert again.json()["detail"] == "not_proposed"

    # 已 dismissed 的报备不能再被 grant 或 run
    assert client.post(f"/v1/self-improve/{stage_id}/grant").status_code == 400
    assert client.post(f"/v1/self-improve/{stage_id}/run").status_code == 400

    # 3) 对已 granted 的报备：dismiss 必须拒绝且绝不改写记录
    p2 = client.post("/v1/self-improve", json={"mode": "thrifty"}).json()
    sid2 = p2["stage_id"]
    g2 = client.post(f"/v1/self-improve/{sid2}/grant", json={"scopes": ["briefing"]})
    assert g2.status_code == 200
    refused_granted = client.post(f"/v1/self-improve/{sid2}/dismiss")
    assert refused_granted.status_code == 400
    assert refused_granted.json()["detail"] == "not_proposed"
    assert rt.db.get_self_improve_stage(sid2)["status"] == "granted"

    # 4) 对已 done 的报备：dismiss 必须拒绝且绝不改写记录
    r2 = client.post(f"/v1/self-improve/{sid2}/run")
    assert r2.status_code == 200
    assert rt.db.get_self_improve_stage(sid2)["status"] == "done"
    refused_done = client.post(f"/v1/self-improve/{sid2}/dismiss")
    assert refused_done.status_code == 400
    assert refused_done.json()["detail"] == "not_proposed"
    assert rt.db.get_self_improve_stage(sid2)["status"] == "done"
    assert rt.settings.live_enabled() is False

    # 5) 未知 stage_id 返回 404
    missing = client.post("/v1/self-improve/sis_nonexistent/dismiss")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "unknown_stage"


# ---------------------------------------------------------------------------
# 6. 第一轮改造前端与 UI 契约断言
# ---------------------------------------------------------------------------


def test_round1_frontend_ui_contracts(tmp_path: Path):
    rt = _runtime(tmp_path)
    html = TestClient(create_app(rt)).get("/").text

    # 1) 脉冲 composer 彻底移除 4 个旧常驻控件，顶排只留 #pulse-model
    assert 'id="pulse-context"' not in html
    assert 'id="pulse-self-improve"' not in html
    assert 'id="pulse-quote-stream"' not in html
    assert 'id="pulse-membership"' not in html
    chrome_block = html.split('<div class="composer-chrome">', 1)[1].split("</div>", 1)[0]
    assert 'id="pulse-model"' in chrome_block
    assert "上下文容量" in chrome_block
    assert "<button" not in chrome_block

    # 2) 空态极简建议芯片与条件上下文整理提示胶囊
    assert 'class="pulse-suggestions"' in html
    assert 'class="pulse-suggest-chip"' in html
    assert "跑一轮递归自我改进" in html
    # 静默整理胶囊平时绝不出现在初始 #log DOM 中，仅由 JS 在 compacted === true 时渲染
    log_block = html.split('<div class="thread" id="log"', 1)[1].split('<div class="composer glass"', 1)[0]
    assert "pulse-context-notice" not in log_block
    assert 'el.className = "pulse-context-notice"' in html
    assert "ctx.compacted !== true" in html
    assert "较早对话与工具细节已自动整理，关键经验已记入长期记忆" in html

    # 3) 对话线程内 L3 轻玻璃审批卡 .self-improve-card + 自转审计弹窗边界
    for token in (
        'class="self-improve-card"',
        'role="region"',
        'aria-label="递归自我改进报备审批"',
        "data-proposal-id",
        "data-state",
        "self-improve-card-head",
        "self-improve-state-pill",
        "self-improve-card-target",
        "self-improve-card-quote",
        "self-improve-card-scopes",
        "self-improve-card-gates",
        "self-improve-card-actions",
        "self-improve-card-grant",
        "self-improve-card-dismiss",
        "self-improve-card-progress",
        "self-improve-card-stop",
        '<details class="self-improve-briefing-card"',
        "准许这一轮",
        "暂不执行",
        "停这一轮",
        "永不赋予：改停机和限额、挪用真实资金、外环私自打开主网。",
        "/dismiss",
        "live: false",
    ):
        assert token in html
    assert 'id="self-improve-status"' in html
    assert 'id="self-improve-dialog"' in html

    # 4) 斯普特尼克三态诚实实时行情订阅 + 顶栏 #pill-tape/#pop-tape 同步
    sputnik = html.split('id="sputnik-market-watch"', 1)[1].split('id="sputnik-archive"', 1)[0]
    watch_head = sputnik.split('<div class="sputnik-watch-head">', 1)[1].split('<div class="tape-watchlist"', 1)[0]
    assert 'id="sputnik-quote-stream"' in watch_head
    assert 'id="watchlist-edit-toggle"' in watch_head
    assert 'class="quote-state-dot"' in watch_head
    assert 'id="sputnik-quote-detail"' in watch_head
    assert 'id="sputnik-quote-missing"' in watch_head
    for token in (
        "关注行情 · 已订阅",
        "部分订阅",
        "实时行情",
        "订阅中…",
        "断开中…",
        "pill-tape",
        "pop-tape",
        "币安公开流",
        "盈透 TWS",
        "全部已订阅",
        "未开启",
    ):
        assert token in html

    # 5) 设计师新增 CSS Token 完整落盘
    for css_var in (
        "--context-notice-bg:",
        "--context-notice-border:",
        "--context-notice-ink:",
        "--si-card-radius:",
        "--si-card-pad:",
        "--si-card-gate-bg:",
        "--si-card-gate-border:",
        "--quote-dot-stopped:",
        "--quote-dot-all:",
        "--quote-dot-partial:",
        "--quote-partial-bg:",
        "--quote-partial-border:",
        "--quote-partial-ink:",
        "--quote-all-bg:",
        "--quote-all-border:",
        "--quote-all-ink:",
    ):
        assert css_var in html


# ---------------------------------------------------------------------------
# 7. 实测回归：思考链工具不覆盖业务工具载荷 & grant_self_improve 长工具进度流
# ---------------------------------------------------------------------------


def test_pulse_chain_tools_do_not_overwrite_propose_self_improve_payload(monkeypatch, tmp_path: Path):
    """模型先调 propose_self_improve 再调 note_reading 时，done 事件仍保留审批卡载荷。"""

    rt = _runtime(tmp_path)
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)

    scripted_messages = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "note_check",
                        "arguments": json.dumps(
                            {"items": [{"kind": "弄清", "what": "盘点三条资产线状态并生成递归自我改进报备"}]},
                            ensure_ascii=False,
                        ),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_2",
                    "type": "function",
                    "function": {
                        "name": "note_evidence",
                        "arguments": json.dumps({"text": "先发起递归自我改进报备，等待人准许。"}, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_3",
                    "type": "function",
                    "function": {
                        "name": "propose_self_improve",
                        "arguments": json.dumps({"mode": "thrifty"}, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_4",
                    "type": "function",
                    "function": {
                        "name": "note_reading",
                        "arguments": json.dumps({"text": "报备已生成，待人确认后才开工。"}, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "递归自我改进报备已经准备好，请查看审批卡后决定是否准许这一轮。",
        },
    ]

    idx = {"i": 0}

    def fake_complete_stream(messages):
        msg = scripted_messages[idx["i"]]
        idx["i"] += 1
        yield {"type": "message", "message": msg}

    monkeypatch.setattr(agent, "_complete_stream", fake_complete_stream)

    events = list(agent.converse_events("唤醒递归自我改进", summarizer=lambda p, o: None))
    progress_events = [ev for ev in events if ev.get("type") == "progress"]
    assert any(
        ev.get("tool") == "propose_self_improve" and "盘点三条资产线" in str(ev.get("text") or "")
        for ev in progress_events
    )

    done = next(ev for ev in events if ev.get("type") == "done")
    res = done["result"]
    assert res["tool"] == "propose_self_improve"
    data = res["data"]
    assert isinstance(data, dict)
    assert data["ok"] is True
    assert data["stage_id"].startswith("sis_")
    assert data["id"] == data["stage_id"]
    assert data["status"] == "proposed"
    assert isinstance(data["target"], dict) and data["target"].get("sleeves")
    assert isinstance(data["quote"], dict) and data["quote"] == data["estimate"]
    assert isinstance(data["scopes"], list) and len(data["scopes"]) > 0
    assert isinstance(data["gates"], dict) and data["gates"]["live_opened_by_loop"] is False
    assert "briefing" in data


def test_grant_self_improve_is_long_tool_emits_progress_and_returns_card_fields(monkeypatch, tmp_path: Path):
    """grant_self_improve 须在 LONG_TOOLS 中，运行期间持续推送中文进度且返回审批卡字段。"""

    assert "grant_self_improve" in LONG_TOOLS

    rt = _runtime(tmp_path, pulsar_improve_max_rounds=2, pulsar_improve_max_seconds=120)
    proposed = rt.propose_self_improve(mode="thrifty")
    stage_id = proposed["stage_id"]

    logs: list[str] = []
    ran = rt.grant_and_run_self_improve(
        stage_id,
        ["watchlist", "research", "briefing"],
        on_progress=logs.append,
    )
    assert ran["ok"] is True
    assert ran["id"] == stage_id
    assert ran["stage_id"] == stage_id
    assert ran["status"] == "done"
    assert isinstance(ran["target"], dict) and ran["target"].get("sleeves")
    assert isinstance(ran["quote"], dict) and ran["quote"] == ran["estimate"]
    assert isinstance(ran["scopes"], list)
    assert isinstance(ran["gates"], dict) and ran["gates"]["live_opened_by_loop"] is False
    assert isinstance(ran["briefing"], dict)
    assert rt.settings.live_enabled() is False

    # 进度列表必须包含多条可读中文步骤（含诊断、选股、研究及续跑）
    assert len(logs) >= 6
    assert any("诊断三条资产线瓶颈" in line for line in logs)
    assert any("选股 · 进行中" in line for line in logs)
    assert any("研究循环 · 进行中" in line for line in logs)
    assert any("续跑 · 研究" in line for line in logs)

    # 通过 PulseAgent 按思考链调用 grant_self_improve + note_reading 时，事件流产出 progress 且 done 保留审批卡字段
    p2 = rt.propose_self_improve(mode="thrifty")
    sid2 = p2["stage_id"]
    endpoint = LlmEndpoint("grok", "https://api.x.ai/v1", "k-test", "grok-4", "Grok · grok-4")
    agent = PulseAgent(rt, endpoint)
    scripted = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "g0",
                    "type": "function",
                    "function": {
                        "name": "note_check",
                        "arguments": json.dumps(
                            {"items": [{"kind": "动手", "what": "准许开工递归自我改进"}]},
                            ensure_ascii=False,
                        ),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "g0b",
                    "type": "function",
                    "function": {
                        "name": "note_reading",
                        "arguments": json.dumps({"text": "用户已明确准许开工，现在执行。"}, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "g1",
                    "type": "function",
                    "function": {
                        "name": "grant_self_improve",
                        "arguments": json.dumps({"stage_id": sid2, "scopes": ["briefing"]}, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "g2",
                    "type": "function",
                    "function": {
                        "name": "note_reading",
                        "arguments": json.dumps({"text": "本轮已完成，准备汇报结果。"}, ensure_ascii=False),
                    },
                }
            ],
        },
        {"role": "assistant", "content": "本轮递归自我改进已经完成。"},
    ]
    pos = {"i": 0}

    def fake_stream(messages):
        msg = scripted[pos["i"]]
        pos["i"] += 1
        yield {"type": "message", "message": msg}

    monkeypatch.setattr(agent, "_complete_stream", fake_stream)
    events = list(agent.converse_events("准许开工", summarizer=lambda p, o: None))
    prog = [ev for ev in events if ev.get("type") == "progress" and ev.get("tool") == "grant_self_improve"]
    assert len(prog) >= 4
    done = next(ev for ev in events if ev.get("type") == "done")
    assert done["result"]["tool"] == "grant_self_improve"
    assert done["result"]["data"]["stage_id"] == sid2
    assert done["result"]["data"]["status"] == "done"
    assert isinstance(done["result"]["data"]["briefing"], dict)


def test_chat_persists_self_improve_card_fields_for_session_replay(tmp_path: Path):
    """通过 /v1/chat（含流式 SSE）触发递归自我改进后，会话回放消息必须完整保留 stage_id 与审批卡字段。"""

    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))

    # 1) 非流式 POST /v1/chat 触发 propose_self_improve
    chat = client.post("/v1/chat", json={"message": "唤醒递归自我改进"})
    assert chat.status_code == 200
    body = chat.json()
    assert body["tool"] == "propose_self_improve"
    sid = body["session_id"]
    stage_id = body["data"]["stage_id"]
    assert stage_id.startswith("sis_")

    # GET /v1/sessions/{sid} 回放验证落库 assistant 消息保留完整审批卡字段
    session_resp = client.get(f"/v1/sessions/{sid}")
    assert session_resp.status_code == 200
    messages = session_resp.json()["messages"]
    assistant_msgs = [m for m in messages if m.get("role") == "assistant"]
    assert len(assistant_msgs) == 1
    saved = assistant_msgs[0]
    assert saved["tool"] == "propose_self_improve"
    saved_data = saved["data"]
    assert isinstance(saved_data, dict)
    assert saved_data.get("model") == body["model"]
    assert saved_data.get("stage_id") == stage_id
    assert saved_data.get("id") == stage_id
    assert saved_data.get("status") == "proposed"
    assert isinstance(saved_data.get("target"), dict) and saved_data["target"].get("sleeves")
    assert isinstance(saved_data.get("quote"), dict) and saved_data["quote"] == saved_data.get("estimate")
    assert isinstance(saved_data.get("scopes"), list) and len(saved_data["scopes"]) > 0
    assert isinstance(saved_data.get("gates"), dict) and saved_data["gates"].get("live_opened_by_loop") is False
    assert saved_data.get("cancel_requested") is False

    # 用落库 stage_id 能够直接拉取 /v1/self-improve/{stage_id} 同步最新状态
    synced = client.get(f"/v1/self-improve/{saved_data['stage_id']}")
    assert synced.status_code == 200
    assert synced.json()["stage_id"] == stage_id

    # 2) 流式 SSE POST /v1/chat 触发 self_improve_briefing，同样走同一持久化逻辑
    stream_resp = client.post(
        "/v1/chat",
        json={"message": "阶段简报", "session_id": sid},
        headers={"Accept": "text/event-stream"},
    )
    assert stream_resp.status_code == 200
    messages_after = client.get(f"/v1/sessions/{sid}").json()["messages"]
    brief_msg = [m for m in messages_after if m.get("role") == "assistant"][-1]
    assert brief_msg["tool"] == "self_improve_briefing"
    assert brief_msg["data"]["stage_id"] == stage_id
    assert brief_msg["data"]["model"]
    assert isinstance(brief_msg["data"]["gates"], dict)


