"""Deterministic DecisionPort. No network. Default so clone-and-run works."""

from __future__ import annotations

import math
import re
from typing import Any

from pulsar.ports.decision import (
    ChoiceAnswer,
    DecisionRequest,
    DecisionResponse,
    NoulAnswer,
    Question,
    ScoreAnswer,
    validate_questions,
)

CATALOG_TOKENS = (
    "rsi",
    "stochrsi",
    "relative strength",
    "oversold",
    "overbought",
    "divergence",
    "wilder",
    "momentum",
    "moving average",
    "sma",
    "ema",
    "tsmom",
    "trend",
    "connors",
    "aqr",
    "macd",
    "bollinger",
    "stochastic",
    "stoch",
    "cci",
    "williams",
    "willr",
    "donchian",
    "roc",
    "keltner",
    "mfi",
    "adx",
    "obv",
    "oscillator",
    "volatility",
    "volume",
)


class RuleDecisionPort:
    backend = "rules"

    def decide(self, request: DecisionRequest) -> DecisionResponse:
        validate_questions(request.questions)
        state = request.state if isinstance(request.state, dict) else {"text": str(request.state)}
        answers = {
            name: self._answer(name, question, state)
            for name, question in request.questions.items()
        }
        return DecisionResponse(backend=self.backend, answers=answers)

    def _answer(self, name: str, question: Question, state: dict[str, Any]):
        if question.type == "noul":
            return NoulAnswer(noul=self._noul(name, question, state))
        if question.type == "score":
            return self._score(name, question, state)
        return self._choice(name, question, state)

    def _noul(self, name: str, question: Question, state: dict[str, Any]) -> float:
        blob = _blob(state)
        if name in {"is_rsi_family", "rsi_family", "is_catalog_operator"}:
            return 0.97 if _looks_catalog(blob) else 0.08
        if name in {"overfit_suspect", "looks_overfit"}:
            complexity = float(state.get("complexity", 0))
            folds_failed = int(state.get("folds_failed", 0))
            return _clamp(0.15 + 0.12 * complexity + 0.2 * folds_failed)
        if name in {"should_trip_kill", "kill"}:
            # Drawdown is an input to Recursive Self-Improvement, not a kill.
            if state.get("kill_already"):
                return 1.0
            if not state.get("live"):
                return 0.05
            daily = float(state.get("daily_loss_pct", 0.0))
            max_daily = float(state.get("max_daily_loss_pct", 0.02))
            if daily >= max_daily:
                return 0.99
            return 0.05
        if name == "claim_holds":
            if state.get("is_noise"):
                return 0.02
            if state.get("gates_passed") or state.get("state") in {"paper", "candidate"}:
                return 0.76
            return 0.22
        if name in {"keep_harness", "keep_spec"}:
            delta = float(state.get("holdout_delta", 0.0))
            if delta < 0:
                return 0.12
            return _clamp(0.55 + min(0.4, delta))
        if name in {"allow_live_order", "live_ok"}:
            if not state.get("live_enabled"):
                return 0.0
            if not state.get("promoted"):
                return 0.0
            if state.get("kill_already"):
                return 0.0
            return 0.2
        if _looks_catalog(blob):
            return 0.85
        return 0.5

    def _score(self, name: str, question: Question, state: dict[str, Any]) -> ScoreAnswer:
        levels = question.levels or ["low", "medium", "high"]
        n = len(levels)
        if name in {"novelty", "novelty_vs_seeds"}:
            raw = float(state.get("novelty", state.get("ast_distance", 0.4)))
        elif name in {"promotion_confidence"}:
            raw = float(state.get("excess_sharpe", 0.0))
            raw = 1 / (1 + math.exp(-raw))  # squash
        else:
            raw = float(state.get("score", 0.5))
        raw = _clamp(raw)
        idx = min(n - 1, int(raw * n)) if raw < 1 else n - 1
        dist = {level: (0.7 if i == idx else 0.3 / max(n - 1, 1)) for i, level in enumerate(levels)}
        total = sum(dist.values())
        dist = {k: v / total for k, v in dist.items()}
        score = sum((i + 1) * dist[level] for i, level in enumerate(levels))
        peak = dist[levels[idx]]
        return ScoreAnswer(score=score, distribution=dist, confidence=_clamp(peak))

    def _choice(self, name: str, question: Question, state: dict[str, Any]) -> ChoiceAnswer:
        options = question.options or {}
        keys = list(options)
        blob = _blob(state) + " " + question.instructions.lower()
        picked = keys[0]
        if name == "next_action":
            if state.get("is_noise") or (not _looks_catalog(blob) and not state.get("is_baseline")):
                picked = _prefer(keys, ("retire", "revise", "keep"))
            elif state.get("is_baseline") or state.get("gates_passed") or state.get("state") in {"paper", "candidate"}:
                picked = _prefer(keys, ("keep", "revise", "retire"))
            else:
                picked = _prefer(keys, ("revise", "retire", "keep"))
        elif name in {"disposition", "next_step"}:
            if not _looks_catalog(blob):
                picked = _prefer(keys, ("discard", "memory", "drop"))
            elif state.get("gates_passed"):
                picked = _prefer(keys, ("promote_paper", "gauntlet", "paper"))
            elif state.get("gates_ran"):
                picked = _prefer(keys, ("memory", "discard"))
            else:
                picked = _prefer(keys, ("gauntlet", "validate", "backtest"))
        elif name in {"tool", "chat_tool"}:
            intent = str(state.get("intent", blob)).lower()
            if "升为小行星" in intent and any(w in intent for w in ("取消", "先不升", "不要升")):
                picked = _prefer(keys, ("cancel_dust_promote", "dust_cloud"))
            elif "升为小行星" in intent and "确认" in intent:
                picked = _prefer(keys, ("confirm_dust_promote", "dust_cloud"))
            elif "升为小行星" in intent:
                picked = _prefer(keys, ("request_dust_promote", "dust_cloud"))
            elif any(w in intent for w in ("一句话生成", "生成目录因子")):
                picked = _prefer(keys, ("compose_dust", "dust_cloud"))
            elif any(w in intent for w in ("贴链接", "取摘要", "论文链")):
                picked = _prefer(keys, ("fetch_dust_link", "dust_cloud"))
            elif any(w in intent for w in ("补齐摘要", "补齐正文")):
                picked = _prefer(keys, ("complete_dust", "dust_cloud"))
            elif "准许进目录" in intent:
                picked = _prefer(keys, ("permit_dust", "grant_horse"))
            elif any(w in intent for w in ("尘埃云", "现任冠军")):
                picked = _prefer(keys, ("dust_cloud", "overview"))
            elif any(w in intent for w in ("停机和限额", "停机限额", "限额", "停机状态", "有没有停机", "查看停机")):
                picked = _prefer(keys, ("risk_status",))
            elif any(w in intent for w in ("kill", "停机", "halt")):
                picked = _prefer(keys, ("kill", "risk_status"))
            elif any(w in intent for w in ("个人资产", "资产纵览", "纵览", "模拟实盘是空", "模拟实盘全", "亏了多少钱", "赚了多少钱")):
                picked = _prefer(keys, ("overview", "list_factors"))
            elif is_model_connection_query(intent):
                picked = _prefer(keys, ("overview", "list_factors"))
            elif any(w in intent for w in ("假设", "成立", "下一步", "改不改", "退役", "笔记")):
                picked = _prefer(keys, ("read_asteroid", "why_not_promoted", "list_asteroids"))
            elif any(w in intent for w in ("解释拒绝", "没过门", "未过门", "为什么被拒", "为什么没过")):
                picked = _prefer(keys, ("why_not_promoted", "read_asteroid"))
            elif any(w in intent for w in ("没晋升", "未晋升")) or (
                any(w in intent for w in ("why", "为什么"))
                and any(w in intent for w in ("因子", "策略", "晋升", "淘汰", "小行星", "被拒", "promote"))
            ):
                picked = _prefer(keys, ("why_not_promoted", "list_factors"))
            elif any(w in intent for w in ("准许开工", "准许进化", "准了")):
                picked = _prefer(keys, ("grant_self_improve", "propose_self_improve"))
            elif any(w in intent for w in ("阶段简报", "进化简报")):
                picked = _prefer(keys, ("self_improve_briefing", "propose_self_improve"))
            elif any(w in intent for w in ("唤醒递归自我改进", "自行进化", "唤醒")):
                picked = _prefer(keys, ("propose_self_improve", "grant_self_improve"))
            elif any(w in intent for w in ("harness", "快照", "说明书")):
                picked = _prefer(keys, ("harness_status", "start_improve"))
            elif any(w in intent for w in ("improve", "自我改进", "自迭代", "递归")):
                picked = _prefer(keys, ("start_improve", "harness_status"))
            elif any(w in intent for w in ("知识卡片", "知识库")):
                picked = _prefer(keys, ("read_knowledge", "search_archive", "read_asteroid"))
            elif any(w in intent for w in ("档案", "检索", "走步包", "失败原因")):
                picked = _prefer(keys, ("search_archive", "why_not_promoted", "read_asteroid"))
            elif any(w in intent for w in ("因子目录", "自行挖掘", "只能挖", "只能挖掘", "登记马", "挖掘因子")):
                picked = _prefer(keys, ("list_catalog", "overview"))
            elif any(w in intent for w in ("优胜劣汰", "赛马", "开赛", "生成因子")):
                picked = _prefer(keys, ("run_family_season", "start_research"))
            elif any(w in intent for w in ("停止订阅", "关掉订阅", "停止实时", "stop_quote_stream")):
                picked = _prefer(keys, ("stop_quote_stream", "quote_stream_status", "overview"))
            elif any(w in intent for w in ("开始订阅", "打开订阅", "订上实时", "start_quote_stream")):
                picked = _prefer(keys, ("start_quote_stream", "quote_stream_status", "overview"))
            elif any(w in intent for w in ("实时行情", "订阅状态", "quote_stream_status")):
                picked = _prefer(keys, ("quote_stream_status", "start_quote_stream", "overview"))
            elif ("mes" in intent and any(w in intent for w in ("续", "追加", "extend"))) or any(
                w in intent for w in ("extend_mes_daily", "续期货日线")
            ):
                picked = _prefer(keys, ("extend_mes_daily", "overview"))
            elif any(w in intent for w in ("续小时线", "续上比特币", "比特币小时", "extend_btcusdt_hourly")) or (
                "btc" in intent and any(w in intent for w in ("续", "追加", "小时"))
            ):
                picked = _prefer(keys, ("extend_btcusdt_hourly", "overview"))
            elif ("续上" in intent and "日线" in intent) or any(
                w in intent for w in ("续日线", "追加日线", "增量加载", "extend_us_equity_daily")
            ):
                picked = _prefer(keys, ("extend_us_equity_daily", "overview"))
            elif any(
                w in intent
                for w in (
                    "档案合格",
                    "盘口怎么了",
                    "研究档案",
                    "为何没续上",
                    "diagnose_tape",
                    "缺盘",
                )
            ):
                picked = _prefer(keys, ("diagnose_tape", "overview", "search_archive"))
            elif any(
                w in intent
                for w in (
                    "从冻结时点重跑",
                    "重放分钟",
                    "第二沙箱重跑",
                    "replay_frozen_execution",
                )
            ):
                picked = _prefer(
                    keys,
                    ("replay_frozen_execution", "paper_trade", "advance_second_sandbox"),
                )
            elif any(
                w in intent
                for w in (
                    "第二沙箱",
                    "对照推进",
                    "买卖实测",
                    "advance_second_sandbox",
                    "paper_trade",
                )
            ):
                picked = _prefer(keys, ("paper_trade", "advance_second_sandbox"))
            elif any(w in intent for w in ("research", "挖", "mine", "factor", "研究", "gauntlet")):
                picked = _prefer(keys, ("start_research", "list_factors"))
            elif any(w in intent for w in ("小行星", "asteroid", "策略包")):
                picked = _prefer(keys, ("list_asteroids", "list_factors"))
            elif any(w in intent for w in ("衰减监控", "monitor_decay", "日历监控", "参数老化")):
                picked = _prefer(keys, ("monitor_decay", "search_archive"))
            elif any(w in intent for w in ("risk", "风控", "回撤")):
                picked = _prefer(keys, ("risk_status",))
            else:
                picked = _prefer(keys, ("overview", "list_factors"))
        weights = {k: (0.72 if k == picked else 0.28 / max(len(keys) - 1, 1)) for k in keys}
        total = sum(weights.values())
        weights = {k: v / total for k, v in weights.items()}
        return ChoiceAnswer(
            selected=picked,
            probabilities=weights,
            confidence=weights[picked],
        )


_MODEL_CONN_RE = re.compile(
    r"(?:"
    r"(?:grok(?!bot)|deepseek|gemini|openrouter|大模型|模型|对话接口|接口).{0,6}(?:没连上|连不上|连上了吗|通了吗|没通|不通)"
    r"|"
    r"(?:没连上|连不上).{0,4}(?:grok(?!bot)|deepseek|gemini|openrouter|大模型|模型|对话接口|接口)"
    r")"
)


def is_model_connection_query(text: str) -> bool:
    """判断用户是否在询问模型接口连通状态，避免误路由到自我改进或拒绝解释。"""
    compact = "".join(str(text or "").lower().split())
    return bool(_MODEL_CONN_RE.search(compact))


def _blob(state: dict[str, Any]) -> str:
    parts = [str(state.get("name", "")), str(state.get("description", ""))]
    spec = state.get("spec") or {}
    if isinstance(spec, dict):
        parts.append(str(spec.get("kind", "")))
        parts.append(str(spec.get("family", "")))
    parts.append(str(state.get("family", "")))
    parts.append(str(state.get("text", "")))
    return " ".join(parts).lower()


def _looks_catalog(blob: str) -> bool:
    return any(tok in blob for tok in CATALOG_TOKENS)


def _prefer(keys: list[str], wanted: tuple[str, ...]) -> str:
    for item in wanted:
        for key in keys:
            if item == key or item in key:
                return key
    return keys[0]


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
