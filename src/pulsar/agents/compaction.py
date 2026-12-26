"""折叠前正负向长期记忆蒸馏、共用折叠追踪器与模型语义滚动压缩。

当较早对话超过当前模型上下文预算准备折叠时：
1. 正向记忆：用户显式调教陈述句复用 coaching 规则；有效研究结论仅从助手/工具陈述句提取；
2. 负向记忆：仅从陈述句识别失败结论、数据缺口、换手与回撤教训，过滤问句/假设句与闲聊缩写；
3. 语义压缩：有可用模型钥匙时把较早对话整理进固定五栏，无钥匙或调用异常时回退本地摘要。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

import httpx

from pulsar.agents.coaching import (
    PINNED_CAP,
    extract_lessons,
    is_kernel_slogan,
    normalize_kind,
    public_row as coaching_public,
    same_lesson,
)
from pulsar.llm import LlmEndpoint, chat_completions_url, parse_llm_usage
from pulsar.research.archive import REASON_ZH
from pulsar.sleeves import CRYPTO_QUOTES, FUTURE_ROOTS, SCREEN, SLEEVE_BY_ID, WATCHLISTS

_AST_RE = re.compile(r"ast_([A-Za-z0-9_]+?)_(crypto_spot|us_equity|us_future)\b")
_AST_ANY_RE = re.compile(r"\bast_[A-Za-z0-9_]+\b")
_FACTOR_RE = re.compile(
    r"\b("
    r"rsi\d*_[a-z0-9_]+|macd_[a-z0-9_]+|boll_[a-z0-9_]+|stoch_[a-z0-9_]+|"
    r"cci_[a-z0-9_]+|williams_[a-z0-9_]+|donchian_[a-z0-9_]+|roc_[a-z0-9_]+|"
    r"ema_[a-z0-9_]+|sma_[a-z0-9_]+|keltner_[a-z0-9_]+|mfi_[a-z0-9_]+|"
    r"adx_[a-z0-9_]+|obv_[a-z0-9_]+|tsmom_[a-z0-9_]+"
    r")\b",
    re.IGNORECASE,
)

_CRYPTO_PAIR_RE = re.compile(r"\b([A-Z]{2,10}(?:" + "|".join(CRYPTO_QUOTES) + r"))\b")
_CRYPTO_SLASH_RE = re.compile(r"\b([A-Z]{2,8}[-/](?:USD|USDT|USDC))\b")
_DOLLAR_SYMBOL_RE = re.compile(r"\$([A-Z]{1,6})\b")
_CONTEXT_SYMBOL_RE = re.compile(r"(?:美股|股票|标的|代码|个股|ticker)\s*[:：]?\s*([A-Z]{2,5})\b")
_UPPER_TOKEN_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,9})\b")

_KNOWN_CRYPTO = frozenset(WATCHLISTS.get("crypto_spot", ())) | frozenset(SCREEN.get("crypto_spot", ()))
_ALL_KNOWN_EQUITY = frozenset(WATCHLISTS.get("us_equity", ())) | frozenset(SCREEN.get("us_equity", ()))
_KNOWN_EQUITY_DIRECT = frozenset(sym for sym in _ALL_KNOWN_EQUITY if len(sym) >= 3)
_KNOWN_EQUITY_CONTEXTUAL = _ALL_KNOWN_EQUITY - _KNOWN_EQUITY_DIRECT
_KNOWN_FUTURE_DIRECT = frozenset({"MES", "MNQ", "MES1", "MNQ1"})
_KNOWN_FUTURE_CONTEXTUAL = (
    frozenset(FUTURE_ROOTS)
    | frozenset(WATCHLISTS.get("us_future", ()))
    | frozenset(SCREEN.get("us_future", ()))
) - _KNOWN_FUTURE_DIRECT

_FUTURE_CONTEXT_RE = re.compile(r"(期货|us_future|CME|合约|微标普|纳指|标普期货)")
_EQUITY_CONTEXT_RE = re.compile(r"(美股|us_equity|股票|个股|标的|代码|ticker)", re.IGNORECASE)

_SYMBOL_STOPWORDS = frozenset(
    {
        "FOMC",
        "FED",
        "SEC",
        "VWAP",
        "TWAP",
        "KDJ",
        "BUY",
        "SELL",
        "LONG",
        "SHORT",
        "HOLD",
        "STOP",
        "LIMIT",
        "MARKET",
        "AI",
        "UI",
        "UX",
        "API",
        "LLM",
        "RSI",
        "MACD",
        "BOLL",
        "CCI",
        "ADX",
        "OBV",
        "MFI",
        "ROC",
        "EMA",
        "SMA",
        "ATR",
        "TWS",
        "IBKR",
        "USD",
        "CNY",
        "HKD",
        "EUR",
        "JPY",
        "UTC",
        "JSON",
        "SQL",
        "CSV",
        "HTTP",
        "HTTPS",
        "MCP",
        "OMS",
        "ETF",
        "GDP",
        "CPI",
        "PCE",
        "PPI",
        "NFP",
        "PMI",
        "IPO",
        "PE",
        "PB",
        "ROE",
        "EPS",
        "YOY",
        "QOQ",
        "MOM",
        "OHLC",
        "OHLCV",
        "OK",
        "NO",
        "YES",
        "ALL",
        "MAX",
        "MIN",
        "PNL",
        "SHARPE",
        "TRUE",
        "FALSE",
        "NONE",
    }
)

_SLEEVE_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("crypto_spot", ("crypto_spot", "加密货币", "加密现货", "币安")),
    ("us_equity", ("us_equity", "美股现货", "美股")),
    ("us_future", ("us_future", "美股期货", "微标普", "期货")),
)

_QUESTION_RE = re.compile(
    r"[?？]|(?:吗|呢)[。!！]?$|"
    r"(?:为什么|为何|怎么|怎样|是不是|是否|有没有|能否|能不能|可不可以|请问|什么原因|咋回事|哪颗|哪个)"
)
_HYPOTHETICAL_RE = re.compile(r"(?:如果|假如|要是|倘若|假设|万一|假定|设想)")

_POSITIVE_HIT_RE = re.compile(
    r"(击败|赢过|通过走步|走步通过|晋升成功|已晋升|有效路径|有效策略|留出胜出|留出击败|稳健有效|表现优于)"
)
_NEGATIVE_GUARD_RE = re.compile(r"(未击败|没赢过|失败|未通过|没通过|拒绝|被拒|过高|过大|缺口|过时)")
_QUANT_CONTEXT_RE = re.compile(
    r"(ast_[A-Za-z0-9_]+|crypto_spot|us_equity|us_future|Sharpe|夏普|回测|走步|赛季|因子|"
    r"小行星|留出|换手|回撤|K线|盘口|缺口|BTCUSDT|ETHUSDT|SPY|QQQ|MES|RSI|MACD|布林|唐奇安|均线)",
    re.IGNORECASE,
)

_NEGATIVE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("turnover_too_high", ("turnover_too_high", "换手过高", "换手率过高", "换手太高", "换手偏高", "换手超限")),
    ("drawdown_too_high", ("drawdown_too_high", "回撤过大", "最大回撤超", "回撤超限", "回撤太高", "回撤偏大", "回撤失控")),
    (
        "data_gap",
        (
            "data_gap",
            "missing_bars",
            "insufficient_bars",
            "数据缺口",
            "缺盘",
            "缺 K 线",
            "缺K线",
            "K线不足",
            "无分钟线",
            "已过时",
            "通道断了",
            "行情未通",
        ),
    ),
    (
        "holdout_did_not_beat_baseline",
        ("holdout_did_not_beat_baseline", "时段留出未击败 RSI", "留出未击败 RSI", "留出没赢过 RSI"),
    ),
    (
        "holdout_did_not_beat_incumbent",
        ("holdout_did_not_beat_incumbent", "时段留出未击败现任冠军", "留出未击败冠军", "留出没赢过冠军"),
    ),
    (
        "did_not_beat_incumbent",
        (
            "did_not_beat_incumbent",
            "did_not_beat_rsi14_baseline",
            "未击败现任冠军",
            "未击败冠军",
            "未击败 RSI",
            "没赢过冠军",
            "没赢过 RSI",
        ),
    ),
    ("walk_forward_majority_failed", ("walk_forward_majority_failed", "切片诊断多数未过", "走步未通过", "走步失败")),
    ("research_failure", ("回测失败", "赛马失败", "研究失败", "晋升失败", "未通过晋升", "拒绝晋升", "被拒")),
)

_EXTRA_REASON_ZH = {
    "data_gap": "数据缺口",
    "research_failure": "研究未通过",
}

_MAX_POSITIVE_PER_FLUSH = 8
_MAX_NEGATIVE_PER_FLUSH = 10


def sleeve_from_asteroid_id(asteroid_id: str | None) -> str | None:
    """从小行星编号（如 ast_rsi14_slope_crypto_spot）解析所属资产线。"""
    raw = str(asteroid_id or "").strip()
    if not raw:
        return None
    for sid in SLEEVE_BY_ID:
        if raw.endswith("_" + sid):
            return sid
    return None


@dataclass
class FoldTracker:
    """runtime 与 pulse 共用的折叠前记忆蒸馏钩子与统计状态。"""

    db: Any
    session_id: str | None = None
    asteroid_id: str | None = None
    enabled: bool = True
    compacted: bool = False
    flushed_n: int = 0

    @property
    def sleeve_id(self) -> str | None:
        return sleeve_from_asteroid_id(self.asteroid_id)

    def on_fold(self, older_turns: list[dict[str, Any]]) -> None:
        if not older_turns:
            return
        self.compacted = True
        if not self.enabled or self.db is None:
            return
        res = flush_pre_compaction_memories(
            self.db,
            older_turns,
            session_id=self.session_id,
            sleeve_id=self.sleeve_id,
        )
        self.flushed_n += int(res.get("flushed_n") or 0)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(text: str | None) -> str:
    return " ".join(str(text or "").split())


def _clip(text: str, limit: int) -> str:
    flat = _norm(text)
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def _is_question_or_hypothetical(text: str) -> bool:
    blob = _norm(text)
    if not blob:
        return True
    return bool(_QUESTION_RE.search(blob) or _HYPOTHETICAL_RE.search(blob))


def _declarative_clauses(text: str) -> list[str]:
    """切分文本并仅保留非疑问、非假设的陈述子句。"""
    raw_clauses = re.findall(r"[^。！？?!\n]+[。！？?!]?", str(text or ""))
    out: list[str] = []
    for piece in raw_clauses:
        clause = _norm(piece)
        if not clause:
            continue
        if _is_question_or_hypothetical(clause):
            continue
        out.append(clause)
    return out


def _extract_entities(
    text: str,
    extra_equity_symbols: frozenset[str] = frozenset(),
) -> tuple[str | None, str | None, str | None]:
    """仅识别明确的资产线、因子与合法标的，绝不把 FOMC/VWAP/SEC/AI 等英文缩写当股票。"""
    sleeve_id: str | None = None
    factor_id: str | None = None
    symbol: str | None = None

    ast_match = _AST_RE.search(text)
    if ast_match:
        factor_id = ast_match.group(1)
        sleeve_id = ast_match.group(2)

    if not factor_id:
        factor_match = _FACTOR_RE.search(text)
        if factor_match:
            factor_id = factor_match.group(1).lower()

    if not sleeve_id:
        for sid, needles in _SLEEVE_ALIASES:
            if any(needle in text for needle in needles):
                sleeve_id = sid
                break

    # 1) 明确加密货币交易对（BTCUSDT / ETH-USD / SOL/USDT）
    crypto_match = _CRYPTO_PAIR_RE.search(text) or _CRYPTO_SLASH_RE.search(text)
    if crypto_match:
        symbol = crypto_match.group(1).upper()
        if not sleeve_id:
            sleeve_id = "crypto_spot"

    # 2) 显式 $TICKER 标记（如 $AAPL、$MES）
    if not symbol:
        for match in _DOLLAR_SYMBOL_RE.finditer(text):
            token = match.group(1).upper()
            if token in _SYMBOL_STOPWORDS:
                continue
            symbol = token
            if not sleeve_id:
                if token in _KNOWN_FUTURE_DIRECT or token in _KNOWN_FUTURE_CONTEXTUAL:
                    sleeve_id = "us_future"
                elif token in _KNOWN_CRYPTO or any(token.endswith(q) for q in CRYPTO_QUOTES):
                    sleeve_id = "crypto_spot"
                else:
                    sleeve_id = "us_equity"
            break

    # 3) 已登记期货与白名单美股标的（严禁普通英文缩写冒充）
    if not symbol:
        has_future_ctx = bool(_FUTURE_CONTEXT_RE.search(text))
        has_equity_ctx = bool(_EQUITY_CONTEXT_RE.search(text))
        known_equity_direct = _KNOWN_EQUITY_DIRECT | {
            sym for sym in extra_equity_symbols if len(sym) >= 3 and sym not in _SYMBOL_STOPWORDS
        }
        for match in _UPPER_TOKEN_RE.finditer(text):
            token = match.group(1).upper()
            if token in _SYMBOL_STOPWORDS or token.startswith("AST"):
                continue
            if token in _KNOWN_CRYPTO:
                symbol = token
                sleeve_id = sleeve_id or "crypto_spot"
                break
            if token in _KNOWN_FUTURE_DIRECT or (token in _KNOWN_FUTURE_CONTEXTUAL and has_future_ctx):
                symbol = token
                sleeve_id = sleeve_id or "us_future"
                break
            if token in known_equity_direct or (token in _KNOWN_EQUITY_CONTEXTUAL and has_equity_ctx):
                symbol = token
                sleeve_id = sleeve_id or "us_equity"
                break

    # 4) 明确标的语境后的美股代码（如「美股 RKLB」「标的 PLTR」），仍严格排除常见缩写
    if not symbol:
        for match in _CONTEXT_SYMBOL_RE.finditer(text):
            token = match.group(1).upper()
            if token in _SYMBOL_STOPWORDS or token.startswith("AST"):
                continue
            symbol = token
            sleeve_id = sleeve_id or "us_equity"
            break

    return sleeve_id, factor_id, symbol


def _match_negative_reason(text: str) -> str | None:
    lower = text.lower()
    for code, needles in _NEGATIVE_RULES:
        for needle in needles:
            if needle.lower() in lower:
                return code
    return None


def _reason_zh(code: str) -> str:
    return REASON_ZH.get(code) or _EXTRA_REASON_ZH.get(code) or code


def extract_compaction_memories(
    older_turns: list[dict[str, Any]],
    *,
    extra_equity_symbols: Iterable[str] = (),
) -> dict[str, list[dict[str, Any]]]:
    """从即将折叠的较早对话里蒸馏正向经验与负向教训，过滤问句、假设句与闲聊缩写。"""

    positive: list[dict[str, Any]] = []
    negative: list[dict[str, Any]] = []
    prior_assistant = ""
    extra_eq = frozenset(str(sym or "").strip().upper() for sym in extra_equity_symbols if sym)

    for item in older_turns or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        content = _norm(str(item.get("content") or ""))
        if not content:
            continue
        ts = str(item.get("created") or "").strip() or _utcnow_iso()
        clauses = _declarative_clauses(content)

        # 1. 正向记忆：用户显式研究偏好/调教陈述句（过滤问句与假设句）
        if role == "user" and not _is_question_or_hypothetical(content):
            for hit in extract_lessons(content, prior_assistant):
                body = _norm(hit.get("body"))
                if len(body) < 6 or is_kernel_slogan(body) or _is_question_or_hypothetical(body):
                    continue
                if any(same_lesson(body, row["body"]) for row in positive):
                    continue
                positive.append(
                    {
                        "kind": normalize_kind(hit.get("kind")),
                        "body": _clip(body, 240),
                        "source": str(hit.get("source") or "compaction_coaching"),
                        "timestamp": ts,
                    }
                )
                if len(positive) >= _MAX_POSITIVE_PER_FLUSH:
                    break

        # 2. 正向记忆：有效研究结论仅从 assistant / tool 陈述句提取，绝不从用户提问或随口提及提取
        if len(positive) < _MAX_POSITIVE_PER_FLUSH and role in {"assistant", "tool"} and clauses:
            for clause in clauses:
                if len(clause) < 10 or is_kernel_slogan(clause):
                    continue
                if (
                    _POSITIVE_HIT_RE.search(clause)
                    and _QUANT_CONTEXT_RE.search(clause)
                    and not _NEGATIVE_GUARD_RE.search(clause)
                ):
                    if not any(same_lesson(clause, row["body"]) for row in positive):
                        positive.append(
                            {
                                "kind": "process",
                                "body": _clip(clause, 240),
                                "source": "compaction_positive",
                                "timestamp": ts,
                            }
                        )
                    break

        # 3. 负向记忆：仅从非问句、非假设句的陈述子句提取，严防闲聊与缩写误判
        if len(negative) < _MAX_NEGATIVE_PER_FLUSH and role in {"user", "assistant", "tool"} and clauses:
            declarative_text = " ".join(clauses)
            reason = _match_negative_reason(declarative_text)
            if reason is not None:
                sleeve_id, factor_id, symbol = _extract_entities(declarative_text, extra_eq)
                has_entity = bool(sleeve_id or factor_id or symbol or _AST_ANY_RE.search(declarative_text))
                has_tool = bool(str(item.get("tool") or "").strip())
                if has_entity or (has_tool and reason != "research_failure"):
                    why = _clip(declarative_text, 240)
                    target_label = factor_id or symbol or sleeve_id or "研究对话"
                    title = _clip(f"{target_label} · {_reason_zh(reason)}", 120)
                    dup = any(
                        (
                            row["reason"] == reason
                            and row["sleeve_id"] == sleeve_id
                            and row["factor_id"] == factor_id
                            and row["symbol"] == symbol
                            and same_lesson(row["why"], why)
                        )
                        for row in negative
                    )
                    if not dup:
                        negative.append(
                            {
                                "title": title,
                                "reason": reason,
                                "why": why,
                                "sleeve_id": sleeve_id,
                                "factor_id": factor_id,
                                "symbol": symbol,
                                "kind": "compaction_negative",
                                "timestamp": ts,
                            }
                        )

        if role == "assistant":
            prior_assistant = content

    return {"positive": positive, "negative": negative}


def _watched_equity_symbols(db: Any) -> frozenset[str]:
    try:
        rows = db.fetchall("SELECT symbol FROM tape_watch WHERE sleeve_id = 'us_equity'")
    except Exception:  # noqa: BLE001
        return frozenset()
    return frozenset(
        str(row.get("symbol") or "").strip().upper()
        for row in rows or []
        if isinstance(row, dict) and row.get("symbol")
    )


def flush_pre_compaction_memories(
    db: Any,
    older_turns: list[dict[str, Any]],
    *,
    session_id: str | None,
    sleeve_id: str | None = None,
) -> dict[str, Any]:
    """在折叠 older_turns 之前，将蒸馏出的正负向长期记忆去重落盘。"""

    if db is None or not older_turns:
        return {"flushed_n": 0, "positive_n": 0, "negative_n": 0, "positive": [], "negative": []}

    extra_equity = _watched_equity_symbols(db)
    extracted = extract_compaction_memories(older_turns, extra_equity_symbols=extra_equity)
    positive_written: list[dict[str, Any]] = []
    negative_written: list[dict[str, Any]] = []

    # 正向写入 coaching（按既有调教口径 status="pinned"，不重复刷入）
    if extracted["positive"]:
        existing_all = db.list_coaching(limit=120)
        active_coaching = [
            row for row in existing_all if str(row.get("status") or "") != "retired"
        ]
        pinned_count = sum(1 for row in active_coaching if str(row.get("status") or "") == "pinned")
        for item in extracted["positive"]:
            body = str(item.get("body") or "").strip()
            if not body:
                continue
            if any(same_lesson(body, str(row.get("body") or "")) for row in active_coaching):
                continue
            if pinned_count >= PINNED_CAP:
                break
            row = db.add_coaching(
                normalize_kind(str(item.get("kind") or "process")),
                body[:2000],
                status="pinned",
                source_session_id=session_id,
            )
            active_coaching.append(row)
            pinned_count += 1
            positive_written.append(coaching_public(row))

    # 负向写入 memories（失败教训表，去重并保留实体与时间戳）
    if extracted["negative"]:
        existing_mem = db.search_failure_memories(limit=200)
        for item in extracted["negative"]:
            item_sleeve = item.get("sleeve_id") or sleeve_id
            item_factor = item.get("factor_id")
            item_symbol = item.get("symbol")
            item_reason = str(item.get("reason") or "research_failure")
            item_why = str(item.get("why") or "").strip()
            item_title = str(item.get("title") or "").strip() or _reason_zh(item_reason)
            item_ts = str(item.get("timestamp") or "").strip() or _utcnow_iso()

            duplicate = False
            for row in existing_mem:
                if str(row.get("reason") or "") != item_reason:
                    continue
                if (row.get("sleeve_id") or None) != (item_sleeve or None):
                    continue
                if (row.get("factor_id") or None) != (item_factor or None):
                    continue
                existing_why = str(row.get("why") or row.get("title") or "")
                if same_lesson(item_why, existing_why):
                    duplicate = True
                    break
                if item_symbol:
                    cond_raw = row.get("conditions")
                    cond_text = cond_raw if isinstance(cond_raw, str) else json.dumps(cond_raw or {}, ensure_ascii=False)
                    if item_symbol in cond_text and same_lesson(item_title, str(row.get("title") or "")):
                        duplicate = True
                        break
            if duplicate:
                continue

            conditions = {
                "source": "pre_compaction",
                "session_id": session_id,
                "symbol": item_symbol,
                "observed_at": item_ts,
            }
            db.remember_failure(
                item_title[:160],
                item_reason,
                factor_id=item_factor,
                sleeve_id=item_sleeve,
                kind="compaction_negative",
                why=item_why[:600],
                conditions=conditions,
            )
            mem_entry = {
                "title": item_title,
                "reason": item_reason,
                "factor_id": item_factor,
                "sleeve_id": item_sleeve,
                "symbol": item_symbol,
                "why": item_why,
                "observed_at": item_ts,
                "conditions": json.dumps(conditions, ensure_ascii=False),
            }
            existing_mem.append(mem_entry)
            negative_written.append(mem_entry)

    return {
        "flushed_n": len(positive_written) + len(negative_written),
        "positive_n": len(positive_written),
        "negative_n": len(negative_written),
        "positive": positive_written,
        "negative": negative_written,
    }


def make_llm_summarizer(
    endpoint: LlmEndpoint,
    *,
    timeout: float = 20.0,
    on_usage: Callable[[dict[str, int]], None] | None = None,
) -> Callable[[str, list[dict[str, Any]]], str | None]:
    """构造用当前模型把较早对话语义压缩进五栏锚定结构的回调；失败返回 None。"""

    def _summarize(prior: str, older: list[dict[str, Any]]) -> str | None:
        if not endpoint.api_key or not endpoint.model or not older:
            return None
        lines: list[str] = []
        for item in older:
            role = "用户" if item.get("role") == "user" else "助手"
            tool = str(item.get("tool") or "").strip()
            tool_tag = f"[工具:{tool}]" if tool else ""
            text = _clip(str(item.get("content") or ""), 400)
            if text:
                lines.append(f"{role}{tool_tag}：{text}")
        if not lines:
            return None
        user_payload = (
            f"已有五栏摘要：\n{prior.strip() or '（空）'}\n\n"
            f"需要折叠合并的较早对话：\n" + "\n".join(lines)
        )
        system_prompt = (
            "你是对话历史整理员。请把「已有五栏摘要」与「较早对话」合并为固定五栏，每栏一行，用简体中文：\n"
            "意图：用户的核心目标与已确认约束\n"
            "对准：涉及的小行星编号（ast_...）、资产线、标的与因子名\n"
            "工具：已调用过的工具名\n"
            "结论：已得出的量化结论、数值、失败原因码与教训\n"
            "未完成：尚未做完或下一步要办的事\n"
            "严禁编造价格、成交或未发生过的操作。只输出这五栏，不要多余开场白。"
        )
        url = chat_completions_url(endpoint.base_url)
        body = {
            "model": endpoint.model,
            "temperature": 0.1,
            "max_tokens": 800,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
            "stream": False,
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {endpoint.api_key}"},
                    json=body,
                )
                resp.raise_for_status()
                data = resp.json()
                if callable(on_usage) and isinstance(data, dict):
                    try:
                        usage = parse_llm_usage(data.get("usage"))
                        if usage["total_tokens"] > 0:
                            on_usage(usage)
                    except Exception:  # noqa: BLE001
                        pass
                content = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                return content or None
        except Exception:  # noqa: BLE001
            return None

    return _summarize
