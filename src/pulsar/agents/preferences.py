"""只读用户记忆偏好桥接（M16a）。

严守边界：
- 仅只读解析已钉住/待钉住的 coaching 调教与近窗失败记忆（memories / HybridMemoryIndex），
  严格遵守 as_of 时间截断防前视；
- 结构化画像只用于 HYPOTHESIZE 阶段探索方向排序与组合经理风格参考，
  绝不传给独立审计官（auditor.py），也绝不放宽 DSR / RankIC / 双倍成本门槛。
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

from pulsar.agents.coaching import is_kernel_slogan
from pulsar.research.hybrid_memory import normalize_as_of_bound, parse_ts
from pulsar.sleeves import sleeve_ids

_NEG_SPAN_RE = re.compile(
    r"(?:不要|别再|别用|别选|别做|(?<!特)别(?!的)|不许|不能|禁止|回避|避免|少用|忌用|剔除|放弃)"
    r"[^。！？；，,\n、/]*"
)
_NEG_AGGR_RE = re.compile(
    r"(?:不要|别再|别用|(?<!特)别(?!的)|不许|不能|禁止|回避|避免|少用|忌用|放弃)"
    r"(?:太|过于|用|选|走)?(?:激进|进取|aggressive|高弹性)",
    re.IGNORECASE,
)
_AGGR_RE = re.compile(r"(?:进取|激进|aggressive|高弹性)", re.IGNORECASE)
_CONS_RE = re.compile(r"(?:保守|稳健|conservative|低波|控制回撤)", re.IGNORECASE)

_SLEEVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("crypto_spot", re.compile(r"(?:crypto_spot|btc(?:usdt)?|eth(?:usdt)?|加密(?:货币|现货)?|币安|(?<!美股)现货)", re.IGNORECASE)),
    ("us_equity", re.compile(r"(?:us_equity|美股(?!期货)|spy|qqq|aapl)", re.IGNORECASE)),
    ("us_future", re.compile(r"(?:us_future|美股期货|期货|mes\b|mnq\b)", re.IGNORECASE)),
)

_LONG_HORIZON_RE = re.compile(r"(?:长线|中长线|长周期|长期趋势|long_horizon|\blong\b)", re.IGNORECASE)
_SHORT_HORIZON_RE = re.compile(r"(?:高频|短线|短周期|超短|小时线|日内|\bfast\b|\bshort\b)", re.IGNORECASE)
_SLOW_PACE_RE = re.compile(r"(?:低频|中低频|低换手|慢速|降频|减少换手|压低换手|\bslow\b)", re.IGNORECASE)
_MEDIUM_HORIZON_RE = re.compile(r"(?:波段|中线|中期|中频|\bmedium\b)", re.IGNORECASE)

_FAMILY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("momentum", re.compile(r"(?:动量|momentum|趋势延续|领涨|tsmom|ts_pct_change)", re.IGNORECASE)),
    ("mean_reversion", re.compile(r"(?:均值回归|mean_reversion|超跌回归|短期反转|反转|超跌|超买|相对强弱|\brsi\b|reversion|oscillator)", re.IGNORECASE)),
    ("volatility", re.compile(r"(?:波动率|低波|波动|\batr\b|volatility|ts_std)", re.IGNORECASE)),
    ("volume", re.compile(r"(?:量能|成交量|放量|量价|资金流|volume|\bmfi\b|\bobv\b)", re.IGNORECASE)),
    ("funding", re.compile(r"(?:资金费率|费率|拥挤|基差|funding|basis|carry)", re.IGNORECASE)),
    ("trend", re.compile(r"(?:均线|突破|通道|\btrend\b|\bema\b|\bsma\b|\bmacd\b|\badx\b|donchian|keltner)", re.IGNORECASE)),
)

_SHORT_LOOKBACK_EXPR_RE = re.compile(
    r"ts_(?:pct_change|delta|zscore)\([^,]+,\s*[1-4]\b",
    re.IGNORECASE,
)
_ULTRA_SHORT_COST_RE = re.compile(
    r"(?:cost_killed|turnover_too_high|high_turnover_short|高频|过度换手|换手过高|换手太高|短周期|超短)",
    re.IGNORECASE,
)
_SHORT_REVERSAL_RE = re.compile(
    r"(?:short_reversal|短反转|超短反转|短期反转)",
    re.IGNORECASE,
)
_REVERSAL_ANY_RE = re.compile(r"(?:反转|reversion|mean_reversion|超跌|\brsi\b)", re.IGNORECASE)
_SHORT_CUE_RE = re.compile(r"(?:超短|短期|短周期|高频|cost_killed|turnover_too_high)", re.IGNORECASE)


@dataclass(frozen=True)
class UserResearchProfile:
    preferred_style: Literal["conservative", "aggressive"] = "conservative"
    preferred_sleeves: tuple[str, ...] = ("crypto_spot", "us_equity", "us_future")
    preferred_horizon: str = "medium"
    preferred_families: tuple[str, ...] = ()
    avoided_families: tuple[str, ...] = ()
    rebalance_pace_hint: str = "normal"
    source_coaching_ids: tuple[Any, ...] = ()
    source_failure_n: int = 0
    summary_zh: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "preferred_style": self.preferred_style,
            "preferred_sleeves": list(self.preferred_sleeves),
            "preferred_horizon": self.preferred_horizon,
            "preferred_families": list(self.preferred_families),
            "avoided_families": list(self.avoided_families),
            "rebalance_pace_hint": self.rebalance_pace_hint,
            "source_coaching_ids": list(self.source_coaching_ids),
            "source_failure_n": int(self.source_failure_n),
            "summary_zh": self.summary_zh,
        }


def _strip_negated(text: str) -> tuple[str, list[str]]:
    neg_spans: list[str] = []

    def _collect(match: re.Match[str]) -> str:
        seg = match.group(0).strip()
        if seg:
            neg_spans.append(seg)
        return " "

    positive = _NEG_SPAN_RE.sub(_collect, text)
    return " ".join(positive.split()), neg_spans


def _resolve_style_from_texts(raw_texts: list[str]) -> Literal["conservative", "aggressive"] | None:
    if not raw_texts:
        return None
    has_neg_aggr = any(_NEG_AGGR_RE.search(t) for t in raw_texts)
    if has_neg_aggr:
        return "conservative"
    pos_blob = " ".join(_strip_negated(t)[0] for t in raw_texts)
    has_aggr = bool(_AGGR_RE.search(pos_blob))
    has_cons = bool(_CONS_RE.search(pos_blob))
    if has_aggr and has_cons:
        return "conservative"
    if has_aggr:
        return "aggressive"
    if has_cons:
        return "conservative"
    return None


def _resolve_horizon_from_texts(raw_texts: list[str]) -> tuple[str, str] | None:
    if not raw_texts:
        return None
    pos_parts: list[str] = []
    neg_parts: list[str] = []
    for text in raw_texts:
        pos, negs = _strip_negated(text)
        pos_parts.append(pos)
        neg_parts.extend(negs)
    pos_blob = " ".join(pos_parts)
    neg_blob = " ".join(neg_parts)

    has_long = bool(_LONG_HORIZON_RE.search(pos_blob))
    has_slow = bool(_SLOW_PACE_RE.search(pos_blob))
    has_medium = bool(_MEDIUM_HORIZON_RE.search(pos_blob))
    has_short = bool(_SHORT_HORIZON_RE.search(pos_blob))
    neg_short = bool(_SHORT_HORIZON_RE.search(neg_blob) or "高频" in neg_blob or "换手" in neg_blob)

    if has_long and not has_short:
        return "long", "slow"
    if has_slow or (neg_short and not has_short):
        return "medium", "slow"
    if has_short and not has_slow and not neg_short:
        return "short", "fast"
    if has_short and (has_slow or neg_short):
        return "medium", "slow"
    if has_medium:
        return "medium", "normal"
    return None


def _parse_conditions(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                return loaded
        except json.JSONDecodeError:
            return {}
    return {}


def _load_active_coaching(
    db: Any,
    *,
    memory_index: Any = None,
    sleeve_id: str | None = None,
    as_of: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cutoff_iso = normalize_as_of_bound(as_of)
    cutoff_dt = parse_ts(cutoff_iso) if cutoff_iso else None

    rows = db.fetchall(
        """SELECT id, kind, body, status, created, updated
           FROM coaching
           WHERE status IN ('pinned', 'proposed')
           ORDER BY CASE WHEN status = 'pinned' THEN 0 ELSE 1 END, id DESC
           LIMIT 100"""
    )
    retired_rows = db.fetchall("SELECT id FROM coaching WHERE status = 'retired'")
    retired_ids = {str(r.get("id")) for r in retired_rows if r.get("id") is not None}

    pinned: list[dict[str, Any]] = []
    proposed: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in rows:
        body = " ".join(str(row.get("body") or "").split())
        if not body or is_kernel_slogan(body):
            continue
        if cutoff_dt is not None:
            ts = row.get("created") or row.get("updated")
            dt = parse_ts(ts)
            if dt is None or dt > cutoff_dt:
                continue
        cid = str(row.get("id"))
        seen_ids.add(cid)
        item = {**dict(row), "body": body}
        if str(row.get("status") or "").lower() == "pinned":
            pinned.append(item)
        else:
            proposed.append(item)

    if memory_index is not None:
        try:
            cards = memory_index.search(
                query="",
                sleeve_id=sleeve_id,
                kinds=("coaching",),
                as_of=as_of,
                limit=40,
            )
            for card in cards:
                src_id = str(card.get("source_id") or "")
                if not src_id or src_id in seen_ids or src_id in retired_ids:
                    continue
                body = " ".join(str(card.get("body") or card.get("title") or "").split())
                if not body or is_kernel_slogan(body):
                    continue
                seen_ids.add(src_id)
                proposed.append(
                    {
                        "id": card.get("source_id") or card.get("doc_id"),
                        "kind": card.get("subkind") or "process",
                        "body": body,
                        "status": "proposed",
                        "created": card.get("published_at") or card.get("created_at"),
                    }
                )
        except Exception:  # noqa: BLE001
            pass

    return pinned, proposed


def _load_failure_records(
    db: Any,
    *,
    memory_index: Any = None,
    sleeve_id: str | None = None,
    as_of: str | None = None,
) -> list[dict[str, Any]]:
    cutoff_iso = normalize_as_of_bound(as_of)
    cutoff_dt = parse_ts(cutoff_iso) if cutoff_iso else None
    sid = str(sleeve_id or "").strip() or None

    if sid:
        rows = db.fetchall(
            """SELECT id, factor_id, sleeve_id, title, reason, kind, family, params, why,
                      market_state, conditions, created
               FROM memories
               WHERE sleeve_id = ? OR sleeve_id IS NULL
               ORDER BY id DESC LIMIT 120""",
            (sid,),
        )
    else:
        rows = db.fetchall(
            """SELECT id, factor_id, sleeve_id, title, reason, kind, family, params, why,
                      market_state, conditions, created
               FROM memories
               ORDER BY id DESC LIMIT 120"""
        )

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in rows:
        cond = _parse_conditions(row.get("conditions"))
        if cutoff_dt is not None:
            obs_dt = parse_ts(cond.get("observed_at") or row.get("created"))
            if obs_dt is None or obs_dt > cutoff_dt:
                continue
            win_end = cond.get("window_end")
            if win_end:
                win_dt = parse_ts(win_end)
                if win_dt is not None and win_dt > cutoff_dt:
                    continue
        if row.get("id") is not None:
            seen_ids.add(str(row["id"]))
        cond_blob = " ".join(
            str(cond.get(k) or "")
            for k in ("expr", "critique_code", "family", "holding_horizon")
        )
        blob = " ".join(
            str(part or "")
            for part in (
                row.get("factor_id"),
                row.get("title"),
                row.get("reason"),
                row.get("kind"),
                row.get("family"),
                row.get("params"),
                row.get("why"),
                cond_blob,
            )
        ).strip()
        if blob:
            records.append(
                {
                    "family": str(row.get("family") or cond.get("family") or "").strip().lower(),
                    "reason": str(row.get("reason") or cond.get("critique_code") or "").strip().lower(),
                    "blob": blob,
                }
            )

    if memory_index is not None:
        try:
            cards = memory_index.search(
                query="",
                sleeve_id=sid,
                kinds=("failure_memory",),
                as_of=as_of,
                limit=60,
            )
            for card in cards:
                src_table = str(card.get("source_table") or "")
                src_id = str(card.get("source_id") or "")
                if src_table == "memories" and src_id in seen_ids:
                    continue
                blob = " ".join(
                    str(part or "")
                    for part in (
                        card.get("title"),
                        card.get("body"),
                        card.get("subkind"),
                    )
                ).strip()
                if blob:
                    records.append(
                        {
                            "family": "",
                            "reason": str(card.get("subkind") or "").strip().lower(),
                            "blob": blob,
                        }
                    )
        except Exception:  # noqa: BLE001
            pass

    return records


def _classify_failure_tags(rec: dict[str, Any]) -> set[str]:
    blob = rec.get("blob") or ""
    family = rec.get("family") or ""
    reason = rec.get("reason") or ""
    tags: set[str] = set()

    is_short_lookback = bool(_SHORT_LOOKBACK_EXPR_RE.search(blob))
    has_cost_or_short = bool(_ULTRA_SHORT_COST_RE.search(blob)) or reason in {
        "cost_killed",
        "turnover_too_high",
    }
    if has_cost_or_short or is_short_lookback or family == "high_turnover_short":
        tags.add("high_turnover_short")

    has_short_rev = bool(_SHORT_REVERSAL_RE.search(blob)) or family == "short_reversal"
    has_rev_and_short = bool(_REVERSAL_ANY_RE.search(blob)) and (
        bool(_SHORT_CUE_RE.search(blob)) or is_short_lookback or has_cost_or_short
    )
    if has_short_rev or has_rev_and_short:
        tags.add("short_reversal")

    if family in {"mean_reversion", "mr"} or "均值回归" in blob or "mean_reversion" in blob.lower():
        tags.add("mean_reversion")
    if (family == "momentum" or "动量" in blob or "momentum" in blob.lower()) and not (
        "反转" in blob or "reversion" in blob.lower() or "short_reversal" in tags
    ):
        tags.add("momentum")
    if family == "volatility" or "波动率" in blob or "volatility" in blob.lower():
        tags.add("volatility")
    if family == "volume" or "成交量" in blob or "量能" in blob or "volume" in blob.lower():
        tags.add("volume")
    if family == "funding" or "资金费率" in blob or "funding" in blob.lower():
        tags.add("funding")
    if family == "trend" or "均线" in blob or "trend" in blob.lower():
        tags.add("trend")
    return tags


def extract_user_research_profile(
    db: Any,
    *,
    memory_index: Any = None,
    sleeve_id: str | None = None,
    as_of: str | None = None,
) -> UserResearchProfile:
    """从 coaching 调教与近窗失败记忆只读提炼结构化研究偏好画像（严格受 as_of 截断约束）。"""
    db_obj = getattr(db, "db", db)
    idx = memory_index if memory_index is not None else getattr(db, "memory_index", None)

    pinned_rows, proposed_rows = _load_active_coaching(
        db_obj,
        memory_index=idx,
        sleeve_id=sleeve_id,
        as_of=as_of,
    )
    ordered_coaching = [*pinned_rows, *proposed_rows]
    pinned_texts = [r["body"] for r in pinned_rows]
    proposed_texts = [r["body"] for r in proposed_rows]

    # 1) 风格：pinned 优先，若存在冲突或含「不要激进」则退回 conservative
    style_from_pinned = _resolve_style_from_texts(pinned_texts)
    if style_from_pinned is not None:
        preferred_style: Literal["conservative", "aggressive"] = style_from_pinned
    else:
        style_from_prop = _resolve_style_from_texts(proposed_texts)
        preferred_style = style_from_prop if style_from_prop is not None else "conservative"

    # 2) 周期与调仓节奏：pinned 优先
    horizon_pair = _resolve_horizon_from_texts(pinned_texts) or _resolve_horizon_from_texts(
        proposed_texts
    )
    if horizon_pair is not None:
        preferred_horizon, rebalance_pace_hint = horizon_pair
    else:
        preferred_horizon, rebalance_pace_hint = "medium", "normal"

    # 3) 资产线排序偏好：按出现顺序置顶显式提到的资产线
    default_sleeves = sleeve_ids()
    mentioned_sleeves: list[str] = []
    for row in ordered_coaching:
        pos_text, _ = _strip_negated(row["body"])
        for sid_cand, pat in _SLEEVE_PATTERNS:
            if pat.search(pos_text) and sid_cand not in mentioned_sleeves:
                mentioned_sleeves.append(sid_cand)
    preferred_sleeves = tuple(
        mentioned_sleeves + [s for s in default_sleeves if s not in mentioned_sleeves]
    )

    # 4) 正向偏爱算子族 & 调教显式回避词
    preferred_families_list: list[str] = []
    avoided_set: list[str] = []

    def _add_avoided(tag: str) -> None:
        if tag not in avoided_set:
            avoided_set.append(tag)

    for row in ordered_coaching:
        pos_text, neg_spans = _strip_negated(row["body"])
        for fam, pat in _FAMILY_PATTERNS:
            if pat.search(pos_text) and fam not in preferred_families_list:
                preferred_families_list.append(fam)
        for neg in neg_spans:
            if _SHORT_REVERSAL_RE.search(neg) or ("短期" in neg and "反转" in neg):
                _add_avoided("short_reversal")
            elif "反转" in neg or "均值回归" in neg or "reversion" in neg.lower():
                _add_avoided("short_reversal")
                _add_avoided("mean_reversion")
            if _ULTRA_SHORT_COST_RE.search(neg) or "高频" in neg or "短线" in neg or "短周期" in neg or "换手" in neg:
                _add_avoided("high_turnover_short")
            for fam, pat in _FAMILY_PATTERNS:
                if fam != "mean_reversion" and pat.search(neg):
                    _add_avoided(fam)

    # 5) 失败记忆聚合：同类淘汰 >= 2 次自动纳入 avoided_families
    failure_records = _load_failure_records(
        db_obj,
        memory_index=idx,
        sleeve_id=sleeve_id,
        as_of=as_of,
    )
    fail_counts: Counter[str] = Counter()
    for rec in failure_records:
        for tag in _classify_failure_tags(rec):
            fail_counts[tag] += 1
    for tag, cnt in sorted(fail_counts.items()):
        if cnt >= 2:
            _add_avoided(tag)

    # 若高频短周期方向已被历史或调教明确回避，且节奏原本是 fast，降回 normal 避免继续高频试错
    if "high_turnover_short" in avoided_set and rebalance_pace_hint == "fast":
        rebalance_pace_hint = "normal"
        if preferred_horizon == "short":
            preferred_horizon = "medium"

    avoided_families = tuple(avoided_set)
    preferred_families = tuple(
        fam for fam in preferred_families_list if fam not in avoided_families
    )
    source_coaching_ids = tuple(
        row["id"] for row in ordered_coaching if row.get("id") is not None
    )
    source_failure_n = len(failure_records)

    style_zh = "进取" if preferred_style == "aggressive" else "保守"
    horizon_zh = {"short": "短周期", "medium": "中周期", "long": "长周期"}.get(
        preferred_horizon, preferred_horizon
    )
    pace_zh = {"fast": "较快", "normal": "常规", "slow": "低频慢速"}.get(
        rebalance_pace_hint, rebalance_pace_hint
    )
    pref_txt = "、".join(preferred_families) if preferred_families else "默认均衡"
    avoid_txt = "、".join(avoided_families) if avoided_families else "无"
    summary_zh = (
        f"偏好画像：风格={style_zh}，优先资产线={preferred_sleeves[0]}，"
        f"周期={horizon_zh}（调仓={pace_zh}），偏好算子={pref_txt}，回避={avoid_txt}"
        f"（依据 {len(source_coaching_ids)} 条调教、{source_failure_n} 条失败记忆）。"
    )

    return UserResearchProfile(
        preferred_style=preferred_style,
        preferred_sleeves=preferred_sleeves,
        preferred_horizon=preferred_horizon,
        preferred_families=preferred_families,
        avoided_families=avoided_families,
        rebalance_pace_hint=rebalance_pace_hint,
        source_coaching_ids=source_coaching_ids,
        source_failure_n=source_failure_n,
        summary_zh=summary_zh,
    )
