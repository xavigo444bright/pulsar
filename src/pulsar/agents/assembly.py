"""假设组建上限与脉冲确认小行星：默认上限、冻结回复模板、闸门键。"""

from __future__ import annotations

from typing import Any

DEFAULT_LIMITS: dict[str, int] = {
    "formulas_per_factor": 3,
    "new_asteroids_per_sleeve_round": 4,
    "unconfirmed_pending_max": 8,
    "backtests_per_round": 4,
    "formula_proposals_open": 3,
}

LIMIT_LABEL_ZH: dict[str, str] = {
    "formulas_per_factor": "因子公式上限",
    "new_asteroids_per_sleeve_round": "每资产线每轮新组上限",
    "unconfirmed_pending_max": "未确认挂起上限",
    "backtests_per_round": "每轮回测上限",
    "formula_proposals_open": "未准许公式报备上限",
}

CAP_KEYS = {
    "formulas_per_factor": "assembly_cap_formulas",
    "new_asteroids_per_sleeve_round": "assembly_cap_new_asteroids",
    "unconfirmed_pending_max": "assembly_cap_unconfirmed",
    "backtests_per_round": "assembly_cap_backtests",
    "formula_proposals_open": "assembly_cap_formula_proposals",
}

SLEEVE_ZH = {
    "crypto_spot": "BTC 现货",
    "us_equity": "美股",
    "us_future": "美股期货",
}

GRANT_WORDS = ("准许", "grant", "允许")


def user_said_grant(text: str) -> bool:
    return any(word in (text or "") for word in GRANT_WORDS)


def merge_limits(overrides: dict[str, int] | None = None) -> dict[str, int]:
    out = dict(DEFAULT_LIMITS)
    for key, value in (overrides or {}).items():
        if key in DEFAULT_LIMITS:
            try:
                out[key] = max(1, int(value))
            except (TypeError, ValueError):
                continue
    return out


def suggest_raise(current: int) -> int:
    return max(int(current) + 2, int(current) * 2 if current < 4 else int(current) + 4)


def names_join(names: list[str]) -> str:
    clean = [str(item).strip() for item in names if str(item).strip()]
    return "、".join(clean)


def reply_confirm_ok(
    names: list[str],
    *,
    backtest_slots_left: int,
    pending_n: int,
) -> str:
    clean = [str(item).strip() for item in names if str(item).strip()]
    if len(clean) == 1:
        return f"已确认「{clean[0]}」。可以进回测。未确认还挂 {pending_n} 张。"
    return (
        f"已确认：{names_join(clean)}。可以进回测（或对照晋升）。"
        f"本轮回测名额还剩 {backtest_slots_left} 张。未确认还挂 {pending_n} 张。"
    )


def reply_confirm_partial(
    confirmed: list[str],
    still: list[str],
    *,
    pending_n: int,
) -> str:
    return (
        f"已确认：{names_join(confirmed)}。还差确认：{names_join(still)}。"
        f"未确认还挂 {pending_n} 张。"
    )


def reply_need_confirm(names: list[str]) -> str:
    sample = names[0] if names else "名"
    return (
        f"还没确认，不能进回测。未确认：{names_join(names)}。"
        f"你可以说「确认这几张」或点名「准「{sample}」进回测」。"
    )


def reply_backtest_full(*, cap: int, suggest: int) -> str:
    return (
        f"本轮回测名额已满（最多 {cap} 张）。已确认的先挂着；下一轮再说，"
        f"或先说「调高本轮回测上限到 {suggest}」。"
    )


def reply_confirm_miss() -> str:
    return "没对上要确认的小行星。可以说「还有哪些没确认」，或报名字。"


def reply_propose_limit(*, label: str, old: int, new: int, reason: str) -> str:
    why = " ".join(str(reason or "").split()) or "需要更高上限"
    return (
        f"想把「{label}」从 {old} 调到 {new}。理由：{why}。"
        f"说「准许」后生效。递归自我改进和外环不能自己抬高。"
    )


def reply_grant_limit(*, label: str, old: int, new: int) -> str:
    return f"已准许。「{label}」现在是 {new}（原先 {old}）。本会话生效。"


def reply_reject_limit(*, old: int) -> str:
    return f"好，维持 {old}。需要时再说要调哪一项。"


def reply_limits_overview(caps: dict[str, int]) -> str:
    return (
        "现在的组建上限："
        f"因子公式 {caps['formulas_per_factor']}；"
        f"每资产线每轮新组 {caps['new_asteroids_per_sleeve_round']}；"
        f"未确认挂起 {caps['unconfirmed_pending_max']}；"
        f"每轮回测 {caps['backtests_per_round']}；"
        f"未准许公式报备 {caps['formula_proposals_open']}。"
        "要调高哪一项，直接说目标数字。"
    )


def reply_cap_formulas(*, factor_name: str, n: int, cap: int, suggest: int) -> str:
    return (
        f"「{factor_name}」已有 {n}/{cap} 个已准许公式，不能再加。"
        f"可以说「把这条因子的公式上限调到 {suggest}」。"
    )


def reply_cap_new_asteroids(*, sleeve_id: str, n: int, cap: int, suggest: int) -> str:
    sleeve = SLEEVE_ZH.get(sleeve_id, sleeve_id)
    return (
        f"{sleeve} 这一轮已新组 {n}/{cap} 张小行星。"
        f"可以说「确认几张」腾出名额，或「把每轮新组上限调到 {suggest}」。"
    )


def reply_cap_unconfirmed(*, n: int, cap: int, suggest: int) -> str:
    return (
        f"未确认已挂 {n}/{cap} 张，不能再组新的。"
        f"先说「确认这几张」或「还有哪些没确认」；要抬高就说「把未确认上限调到 {suggest}」。"
    )


def reply_cap_backtests(*, n: int, cap: int, suggest: int) -> str:
    return (
        f"本轮已回测 {n}/{cap} 张。下一轮再来，或说「把本轮回测上限调到 {suggest}」。"
    )


def reply_cap_formula_proposals(*, n: int, cap: int, suggest: int) -> str:
    return (
        f"待准许的新公式已有 {n}/{cap} 条。"
        f"先准许或撤回一条，或说「把同时报备上限调到 {suggest}」。"
    )


def cap_failure(
    key: str,
    *,
    n: int,
    cap: int,
    sleeve_id: str | None = None,
    factor_name: str | None = None,
) -> dict[str, Any]:
    reason = CAP_KEYS[key]
    suggest = suggest_raise(cap)
    if key == "formulas_per_factor":
        reply = reply_cap_formulas(
            factor_name=factor_name or "该因子",
            n=n,
            cap=cap,
            suggest=suggest,
        )
    elif key == "new_asteroids_per_sleeve_round":
        reply = reply_cap_new_asteroids(
            sleeve_id=sleeve_id or "",
            n=n,
            cap=cap,
            suggest=suggest,
        )
    elif key == "unconfirmed_pending_max":
        reply = reply_cap_unconfirmed(n=n, cap=cap, suggest=suggest)
    elif key == "backtests_per_round":
        reply = reply_cap_backtests(n=n, cap=cap, suggest=suggest)
    else:
        reply = reply_cap_formula_proposals(n=n, cap=cap, suggest=suggest)
    return {
        "ok": False,
        "reason": reason,
        "limit_key": key,
        "n": n,
        "cap": cap,
        "suggest": suggest,
        "reply": reply,
        "sleeve_id": sleeve_id,
        "factor_name": factor_name,
    }


def system_prompt_block() -> str:
    caps = DEFAULT_LIMITS
    return (
        "假设组建有默认上限："
        f"一条因子最多 {caps['formulas_per_factor']} 个已准许公式；"
        f"每条资产线每一轮最多新组 {caps['new_asteroids_per_sleeve_round']} 张小行星；"
        f"未确认最多挂 {caps['unconfirmed_pending_max']} 张；"
        f"一轮最多回测 {caps['backtests_per_round']} 张；"
        f"未准许新公式同时最多报备 {caps['formula_proposals_open']} 条。"
        "新组的小行星须人在脉冲里确认后才可回测或对照晋升；可以说「确认这几张」或点名准某张进回测，不必点开小行星。"
        "撞上限时用工具返回的 reply 短答，不要把 assembly_cap_* 键名念给用户。"
        "调高上限：propose_assembly_limit 报备 → 人说准许 → grant_assembly_limit；人拒绝或说不要调高则 reject_assembly_limit，维持旧值。"
        "递归自我改进和外环不能自己抬高。"
        "查上限用 assembly_limits_status；列未确认用 list_pending_asteroids。\n"
    )


def public_limits(
    caps: dict[str, int],
    used: dict[str, int],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, cap in caps.items():
        out[key] = {
            "cap": cap,
            "used": int(used.get(key, 0)),
            "label_zh": LIMIT_LABEL_ZH.get(key, key),
        }
    return out
