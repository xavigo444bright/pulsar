"""尘埃云投影。目录马仍走 catalog_horses；这里只负责认语句和给人看的状态。"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from pulsar.asteroids import KIND_NAME_ZH
from pulsar.research.rsi.family import BASELINE_ID
from pulsar.research.rsi.formula import spec_by_id
from pulsar.research.season import champion_id_or_seed
from pulsar.research.user_horses import COMPUTABLE_KINDS, KIND_ZH, kind_family, merge_params, slug_id
from pulsar.sleeves import SLEEVES, SLEEVE_BY_ID

_PREFIXES = (
    "一句话生成目录因子：",
    "一句话生成目录因子:",
    "一句话生成：",
    "一句话生成:",
    "贴链接取摘要：",
    "贴链接取摘要:",
    "导入语句：",
    "导入语句:",
)
_KIND_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("stoch_rsi", ("stochrsi", "随机相对强弱")),
    ("rsi_slope", ("相对强弱斜率", "rsi斜率")),
    ("rsi_divergence", ("相对强弱背离", "rsi背离")),
    ("rsi_volume", ("相对强弱放量", "rsi放量")),
    ("rsi_trend", ("相对强弱趋势",)),
    ("ema_cross", ("指数均线", "ema")),
    ("ma_cross", ("均线交叉", "sma", "简单均线")),
    ("bollinger", ("布林", "bollinger")),
    ("macd", ("macd",)),
    ("keltner", ("凯尔特纳", "keltner")),
    ("donchian", ("唐奇安", "donchian")),
    ("willr", ("威廉", "willr")),
    ("obv_ma", ("能量潮", "obv")),
    ("tsmom", ("时间序列动量", "tsmom")),
    ("adx", ("adx", "平均趋向")),
    ("mfi", ("资金流量", "mfi")),
    ("cci", ("顺势指标", "cci")),
    ("roc", ("变动率",)),
    ("stoch", ("随机指标", "stochastic")),
    ("rsi_mean_reversion", ("相对强弱", "rsi")),
)
_PLACEHOLDER_SOURCES = {"", "人手粘贴", "待补来源"}
_STATE_ZH = {
    "draft": "草稿",
    "awaiting_permit": "已报备待准许",
    "fetch_failed": "摘要失败须补齐",
    "in_catalog": "已在目录",
    "not_computable": "引擎不会算",
    "backtested": "已回测",
    "season_said": "赛季结论已写明",
    "promote_pending": "升为小行星待确认",
    "promoted": "已升为小行星",
}


def parse_sleeve(text: str) -> str:
    blob = str(text or "").lower()
    if any(word in blob for word in ("美股期货", "期货", "mes")):
        return "us_future"
    if any(word in blob for word in ("美股", "股票", "spy")):
        return "us_equity"
    if any(word in blob for word in ("比特币", "btc", "现货", "crypto")):
        return "crypto_spot"
    for sleeve_id in SLEEVE_BY_ID:
        if sleeve_id in blob:
            return sleeve_id
    return ""


def parse_kind(text: str) -> str:
    blob = str(text or "").lower()
    for kind in sorted(COMPUTABLE_KINDS, key=len, reverse=True):
        if kind in blob:
            return kind
    for kind, hints in _KIND_HINTS:
        if any(hint in blob for hint in hints):
            return kind
    for kind, zh in KIND_ZH.items():
        if zh and zh in str(text or ""):
            return kind
    return ""


def parse_params(kind: str, text: str) -> dict[str, Any]:
    raw: dict[str, Any] = {}
    period = re.search(r"rsi\s*\(\s*(\d+)\s*\)", str(text or ""), re.I)
    if period:
        raw["period"] = int(period.group(1))
    cross = re.search(r"(\d+)\s*/\s*(\d+)", str(text or ""))
    if cross and kind in {"ma_cross", "ema_cross"}:
        raw["fast"] = int(cross.group(1))
        raw["slow"] = int(cross.group(2))
    if not kind:
        return raw
    return merge_params(kind, raw)


def dust_name(text: str, kind: str) -> str:
    line = " ".join(str(text or "").strip().splitlines()[0].split()) if str(text or "").strip() else ""
    line = re.sub(r"https?://\S+", "", line).strip()
    for prefix in _PREFIXES:
        if line.startswith(prefix):
            line = line[len(prefix) :].strip()
    if not line:
        line = KIND_ZH.get(kind, "未命名")
    return line[:80]


def dust_storage_id(name: str, text: str, sleeve_id: str = "") -> str:
    folded = " ".join(str(text or "").split())
    digest = hashlib.sha1(folded.encode("utf-8")).hexdigest()
    sleeve = re.sub(r"[^a-z0-9]+", "_", str(sleeve_id or "").strip().lower()).strip("_")
    base = slug_id(name)
    if sleeve:
        return f"{base}_{sleeve}_{digest}"
    return f"{base}_{digest}"


def source_is_real(source: Any) -> bool:
    text = " ".join(str(source or "").split())
    return bool(text) and text not in _PLACEHOLDER_SOURCES


def is_computable(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    raw = row.get("computable")
    if raw is None:
        return str(row.get("kind") or "") in COMPUTABLE_KINDS
    if isinstance(raw, bool):
        return raw
    try:
        return bool(int(raw))
    except (TypeError, ValueError):
        return bool(raw)


def blocks_permit(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    fetch = str(row.get("fetch_status") or "")
    body = str(row.get("body") or "").strip()
    return fetch == "failed" and not body


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def pct_text(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "—"
    sign = "+" if number > 0 else ""
    return f"{sign}{number * 100:.1f}%"


def verdict_from_metrics(metrics: dict[str, Any] | None, incumbent: str) -> str:
    name = incumbent if incumbent and incumbent != "—" else "现任冠军"
    data = metrics or {}
    net = data.get("net_return")
    if net is None:
        net = data.get("total_return")
    benches = data.get("benchmarks") if isinstance(data.get("benchmarks"), dict) else {}
    base_row = benches.get("incumbent") or benches.get("rsi14") or {}
    base = base_row.get("total_return")
    net_n = _num(net)
    base_n = _num(base)
    if net_n is not None and base_n is not None and net_n > base_n:
        return f"这段净收益 {pct_text(net_n)}，对照：{name} {pct_text(base_n)}。"
    return f"这段没有赢过{name}。对照：{name}。"


def backtest_readable(last_backtest: Any, verdict: str) -> bool:
    if not isinstance(last_backtest, dict):
        return False
    metrics = last_backtest.get("metrics") if isinstance(last_backtest.get("metrics"), dict) else {}
    if not metrics and any(key in last_backtest for key in ("total_return", "net_return", "sharpe")):
        metrics = last_backtest
    has_number = any(
        _num(metrics.get(key)) is not None for key in ("net_return", "total_return", "sharpe")
    )
    return bool(has_number and "对照：" in str(verdict or ""))


def season_readable(note: str) -> bool:
    text = " ".join(str(note or "").split())
    return "对照：" in text and ("在前" in text or "现任" in text)


def season_row_note(sleeve_label: str, ahead: str, incumbent: str) -> str:
    name = incumbent if incumbent and incumbent != "—" else "现任冠军"
    who = ahead or name
    sleeve = sleeve_label or "这条资产线"
    return f"{sleeve} · {who}在前。对照：{name}。"


def season_brief_line(sleeve_label: str, incumbent: str, ahead: str) -> str:
    name = incumbent if incumbent and incumbent != "—" else "现任冠军"
    who = ahead or name
    sleeve = sleeve_label or "—"
    return f"族内赛季 · {sleeve} · 现任 {name} · {who}在前。"


def blocked_promote_line(incumbent: str) -> str:
    name = incumbent if incumbent and incumbent != "—" else "现任冠军"
    return (
        f"还不能升为小行星。先准许进目录，再在展开里看完回测（对照：{name}），或等族内赛季结论。"
    )


def promote_basis(
    incumbent: str,
    verdict: str,
    *,
    backtest_ready: bool,
    season_ready: bool,
) -> str:
    name = incumbent if incumbent and incumbent != "—" else "现任冠军"
    if backtest_ready and verdict:
        text = str(verdict).strip()
        if not text.endswith("。"):
            text += "。"
        if text.startswith("回测已写明"):
            return text
        return f"回测已写明。{text}"
    if season_ready:
        return f"族内赛季结论已写明。对照：{name}。"
    return ""


def confirm_sentence(name: str, basis: str) -> str:
    who = str(name or "未命名")
    why = str(basis or "").rstrip("。")
    return (
        f"确认把「{who}」升为小行星？{why}。"
        "升上去会冻住假设和公式，出现在棋盘上。不会自动冻住买卖，也不会打开主网。"
    )


def derive_state(
    row: dict[str, Any],
    *,
    backtest_ready: bool = False,
    season_ready: bool = False,
) -> str:
    promote = str(row.get("promote_state") or "")
    if promote == "confirmed":
        return "promoted"
    if promote == "pending":
        return "promote_pending"
    if blocks_permit(row):
        return "fetch_failed"
    status = str(row.get("status") or "")
    ready = is_computable(row)
    if status == "granted_pending" or (status == "granted" and not ready):
        return "not_computable"
    if status == "granted" and backtest_ready:
        return "backtested"
    if status == "granted" and season_ready:
        return "season_said"
    if status == "granted":
        return "in_catalog"
    if status == "draft":
        return "draft"
    if status == "proposed":
        return "awaiting_permit"
    return "draft"


def state_zh(state: str) -> str:
    return _STATE_ZH.get(state, state or "—")


def incumbent_label(spec: Any) -> str:
    if spec is None:
        return "—"
    if getattr(spec, "id", "") == BASELINE_ID:
        return "相对强弱 RSI(14)"
    kind = str(getattr(spec, "kind", "") or "")
    zh = KIND_NAME_ZH.get(kind) or KIND_ZH.get(kind) or ""
    if zh:
        return zh
    return str(getattr(spec, "name", "") or "—")


def score_line(spec: Any, holdout: Any) -> str:
    if spec is None:
        return "— · 尚未登记"
    if holdout is not None:
        try:
            value = float(holdout)
        except (TypeError, ValueError):
            value = None
        if value is not None and value == value:
            sign = "+" if value > 0 else ""
            return f"本季留出 {sign}{value:.2f}"
    if getattr(spec, "id", "") == BASELINE_ID:
        return "种子冠军 · 时段留出待换冠"
    return "现任冠军 · 时段留出待换冠"


def build_incumbents(db: Any) -> list[dict[str, Any]]:
    champs = {str(row.get("sleeve_id") or ""): row for row in db.list_champions()}
    out: list[dict[str, Any]] = []
    for sleeve in SLEEVES:
        stored = db.champion_factor(sleeve.id)
        fid = champion_id_or_seed(stored)
        spec = spec_by_id(fid)
        hold = (champs.get(sleeve.id) or {}).get("holdout")
        if spec is None:
            label, score, shown = "—", "— · 尚未登记", None
        else:
            label, score, shown = incumbent_label(spec), score_line(spec, hold), spec.id
        out.append(
            {
                "sleeve": sleeve.id,
                "sleeve_label": sleeve.label_zh,
                "factor_id": shown,
                "label": label,
                "score_line": score,
            }
        )
    return out


def filing_fields(text: str, source: str | None) -> dict[str, Any]:
    kind = parse_kind(text)
    ready = kind in COMPUTABLE_KINDS
    src = " ".join(str(source or "").split())
    if ready and not src:
        src = "人手粘贴"
    family = kind_family(kind) if ready else "proposed"
    return {
        "kind": kind or "custom",
        "family": family or ("rsi" if ready else "proposed"),
        "computable": ready,
        "params": parse_params(kind, text) if ready else {},
        "source": src[:240],
        "name": dust_name(text, kind),
        "status": "draft" if ready else "proposed",
    }


def dust_row(
    row: dict[str, Any],
    *,
    incumbent: str,
    last_backtest: dict[str, Any] | None = None,
    verdict_zh: str = "",
    season_note: str = "",
) -> dict[str, Any]:
    label = incumbent or "—"
    verdict = str(verdict_zh or "")
    season = str(season_note or "")
    tested = backtest_readable(last_backtest, verdict)
    raced = season_readable(season)
    state = derive_state(row, backtest_ready=tested, season_ready=raced)
    ready = is_computable(row)
    granted = str(row.get("status") or "") == "granted"
    promote_ready = bool(granted and ready and not blocks_permit(row) and (tested or raced))
    sleeve_id = str(row.get("sleeve_id") or "")
    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    vs = f"对照：{label}" if label and label != "—" else ""
    basis = promote_basis(label, verdict, backtest_ready=tested, season_ready=raced)
    note = ""
    if state == "fetch_failed":
        note = "先补齐摘要，才能准许进目录。"
    elif state == "not_computable" or (state == "awaiting_permit" and not ready):
        note = "引擎还不会算，不赛马。"
    elif state == "promote_pending":
        note = "待确认。脉冲和自转读同一条。"
    elif state == "promoted":
        note = "已升为小行星。不会自动冻住买卖。"
    elif state == "draft":
        note = "草稿。准许后才进目录。"
    return {
        "id": row.get("id"),
        "name": row.get("name") or "未命名",
        "sleeve": sleeve_id,
        "sleeve_label": sleeve.label_zh if sleeve else "",
        "state": state,
        "state_zh": state_zh(state),
        "computable": ready,
        "source": row.get("source") or "",
        "fetch": "failed" if state == "fetch_failed" else (row.get("fetch_status") or ""),
        "origin": row.get("promote_origin") or "",
        "confirm_state": row.get("promote_state") or "",
        "formula_text": row.get("formula_text") or "",
        "body": row.get("body") or "",
        "vs": vs,
        "note": note,
        "last_backtest": last_backtest if tested else None,
        "verdict_zh": verdict if tested else "",
        "season_note": season if raced else "",
        "backtest_ready": tested,
        "season_ready": raced,
        "promote_ready": promote_ready,
        "confirm_zh": confirm_sentence(str(row.get("name") or "未命名"), basis) if promote_ready and basis else "",
        "promote_block": "" if promote_ready or state == "promoted" else blocked_promote_line(label),
        "can_permit": state in {"draft", "awaiting_permit"},
        "can_promote": promote_ready and state not in {"promote_pending", "promoted"},
    }


def dust_lists(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    drafts = [
        {"id": row["id"], "name": row["name"], "sleeve": row["sleeve"], "state": row["state"]}
        for row in rows
        if row["state"] == "draft"
    ]
    pending = [
        {
            "id": row["id"],
            "name": row["name"],
            "state": "fetch_failed" if row["state"] == "fetch_failed" else "awaiting_permit",
            "source": row.get("source") or "",
        }
        for row in rows
        if row["state"] in {"awaiting_permit", "fetch_failed"}
    ]
    promote = [
        {
            "dust_id": row["id"],
            "name": row["name"],
            "confirm_state": "pending",
            "origin": row.get("origin") or "",
        }
        for row in rows
        if row["state"] == "promote_pending"
    ]
    return {
        "dust_drafts": drafts,
        "dust_pending": pending,
        "dust_promote_pending": promote,
    }


def asteroid_candidates(rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows or []:
        state = str(row.get("state") or "")
        confirmed = bool(row.get("confirmed"))
        if state != "candidate" and confirmed:
            continue
        out.append(
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "sleeve": row.get("sleeve_id"),
                "confirm_state": "confirmed" if confirmed else "pending",
            }
        )
        if len(out) >= 12:
            break
    return out


BOARD_EMPTY_ZH = (
    "还没有升上来的小行星。在尘埃云看完回测（对照现任冠军）并确认之后，才会出现在这里。"
    "上棋盘不会自动冻住买卖。"
)


def board_packs(rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [row for row in rows or [] if isinstance(row, dict) and row.get("board_ready")]


def spinning_brief(payload: dict[str, Any] | None) -> str:
    data = payload or {}
    lines = ["自转尘埃云（只读）："]
    incumbents = data.get("incumbents") or []
    if not incumbents:
        lines.append("现任冠军：—")
    else:
        for row in incumbents:
            if not isinstance(row, dict):
                continue
            sleeve = row.get("sleeve_label") or row.get("sleeve") or "—"
            label = row.get("label") or "—"
            score = row.get("score_line") or "—"
            lines.append(f"现任冠军 · {sleeve} · {label} · {score}")
    drafts = data.get("dust_drafts") or []
    if drafts:
        names = "、".join(str(row.get("name") or row.get("id")) for row in drafts[:8] if isinstance(row, dict))
        lines.append(f"草稿 {len(drafts)}：{names or '—'}")
    else:
        lines.append("草稿：—")
    pending = data.get("dust_pending") or []
    if pending:
        bits = []
        for row in pending[:8]:
            if not isinstance(row, dict):
                continue
            mark = "摘要失败须补齐" if row.get("state") == "fetch_failed" else "待准许"
            bits.append(f"{row.get('name') or row.get('id')}（{mark}）")
        lines.append(f"待准许 {len(pending)}：" + ("、".join(bits) or "—"))
    else:
        lines.append("待准许：—")
    promos = data.get("dust_promote_pending") or []
    if promos:
        bits = []
        for row in promos[:8]:
            if not isinstance(row, dict):
                continue
            bits.append(f"{row.get('name') or row.get('dust_id')}（{row.get('origin') or '—'}）")
        lines.append("升为小行星待确认：" + ("、".join(bits) or "—"))
    else:
        lines.append("升为小行星待确认：—")
    rows_raw = data.get("rows")
    if not isinstance(rows_raw, list):
        nested = data.get("dust") if isinstance(data.get("dust"), dict) else {}
        rows_raw = nested.get("rows") if isinstance(nested.get("rows"), list) else []
    rows = [row for row in rows_raw if isinstance(row, dict)]
    said = [row for row in rows if row.get("backtest_ready") or row.get("season_ready")]
    if said:
        bits = []
        for row in said[:8]:
            mark = "回测已写明" if row.get("backtest_ready") else "赛季结论已写明"
            bits.append(f"{row.get('name') or row.get('id')}（{mark}）")
        lines.append("说得清：" + ("、".join(bits) or "—"))
    else:
        lines.append("回测或赛季结论：—")
    brief = data.get("season_brief") if isinstance(data.get("season_brief"), dict) else None
    if brief is None:
        nested = data.get("dust") if isinstance(data.get("dust"), dict) else {}
        brief = nested.get("season_brief") if isinstance(nested.get("season_brief"), dict) else {}
    if brief.get("line"):
        lines.append(str(brief["line"]))
    else:
        lines.append("族内赛季：—")
    lines.append("链接摘要失败必须补齐后才能准许。引擎不会算的不赛马。主网关着。上棋盘不会自动冻住买卖。")
    return "\n".join(lines)
