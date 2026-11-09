"""Human coaching memories. Separate from trade-failure rows.

Lessons are harvested from praise and debugging talk, then pinned.
Composer has no coaching manager.
"""

from __future__ import annotations

import re
from typing import Any

KINDS = ("preference", "process", "constraint", "decision")
STATUSES = ("proposed", "pinned", "retired")
KIND_ZH = {
    "preference": "口味",
    "process": "过程",
    "constraint": "约束",
    "decision": "拍板",
}
STATUS_ZH = {
    "proposed": "待钉住",
    "pinned": "已钉住",
    "retired": "已退役",
}
PINNED_CAP = 40

_SKIP = {
    "开始研究",
    "为什么没晋升",
    "假设还成立吗",
    "下一步改不改",
    "风控",
    "停机",
    "优胜劣汰",
    "开赛",
    "唤醒",
    "记忆",
    "档案",
    "回测",
}
_PRAISE = re.compile(r"^(对了|就是这样|保持这样|这个好|以后都这样|对，就这样|没错)")
_FORGET = re.compile(r"(?:忘掉|别再记|不要再记|退役这条)\s*[:：,]?\s*(.+)$")
_CONSTRAINT = re.compile(
    r"(不要混|别再|不许|不能把|搞错了|不是这样|必须|以后都要|每次都要|禁止|不要把)"
)
_PROCESS = re.compile(
    r"(先.{0,16}再|诚实清单|下一根|佣金|走步|预热|隔离|成交钟|对照冠军|缺口再开赛)"
)
_DECISION = re.compile(
    r"(就定|就用|拍板|选定|只用).{0,32}(crypto_spot|us_equity|us_future|保守|进取|RSI)"
)
_PREFERENCE = re.compile(r"(简体中文|不要客服腔|用美元|金额用)")
_QUESTION = re.compile(r"[吗呢？?]$")
_TEACH = re.compile(r"(不要|必须|先.|佣金|下一根|诚实|不要混|就定|就用|记住)")
_KERNEL = re.compile(
    r"(不扩 RSI|发明目录外|不打开主网|外环私自|不准许就不开工|live_trade|禁止：)"
)


def normalize_kind(raw: str | None) -> str:
    name = str(raw or "").strip().lower()
    if name in KINDS:
        return name
    aliases = {
        "口味": "preference",
        "偏好": "preference",
        "过程": "process",
        "调教": "process",
        "约束": "constraint",
        "拍板": "decision",
        "决定": "decision",
    }
    return aliases.get(name, "process")


def public_row(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return {}
    kind = str(row.get("kind") or "process")
    status = str(row.get("status") or "proposed")
    return {
        "id": row.get("id"),
        "kind": kind,
        "kind_zh": KIND_ZH.get(kind, kind),
        "status": status,
        "status_zh": STATUS_ZH.get(status, status),
        "body": row.get("body"),
        "source_session_id": row.get("source_session_id"),
        "created": row.get("created"),
        "updated": row.get("updated"),
    }


def prompt_lines(rows: list[dict[str, Any]] | None) -> list[str]:
    lines: list[str] = []
    for row in rows or []:
        body = str(row.get("body") or "").strip()
        if not body or is_kernel_slogan(body):
            continue
        kind = KIND_ZH.get(str(row.get("kind") or ""), str(row.get("kind") or "过程"))
        lines.append(f"- [{kind}] {body}")
        if len(lines) >= PINNED_CAP:
            break
    return lines


def extract_lessons(user_text: str, prior_assistant: str | None = None) -> list[dict[str, str]]:
    text = _norm(user_text)
    if not text or _is_skip(text):
        return []
    rest = _strip_praise(text)
    praise = bool(_PRAISE.match(text))
    hits: list[dict[str, str]] = []
    if _CONSTRAINT.search(text):
        hits.append({"kind": "constraint", "body": rest, "source": "correction"})
    elif _DECISION.search(text):
        hits.append({"kind": "decision", "body": rest, "source": "decision"})
    elif _PROCESS.search(text):
        hits.append({"kind": "process", "body": rest, "source": "debug"})
    elif _PREFERENCE.search(text):
        hits.append({"kind": "preference", "body": rest, "source": "preference"})
    elif praise:
        prior = _from_prior(prior_assistant)
        if prior:
            hits.append(prior)
    return [hit for hit in hits if len(hit["body"]) >= 6]


def extract_forgets(user_text: str) -> list[str]:
    text = _norm(user_text)
    if not text:
        return []
    found = _FORGET.search(text)
    if not found:
        return []
    needle = _norm(found.group(1))
    needle = needle.strip("。.!！")
    return [needle] if needle and needle not in {"这条", "它"} else []


def same_lesson(left: str, right: str) -> bool:
    a = _norm(left).lower()
    b = _norm(right).lower()
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    return len(shorter) >= 8 and shorter in longer


def _norm(text: str | None) -> str:
    return " ".join(str(text or "").split())


def is_kernel_slogan(text: str | None) -> bool:
    blob = _norm(text)
    if not blob:
        return False
    if _KERNEL.search(blob):
        return True
    if "瓶颈：" in blob and "禁止" in blob:
        return True
    return False


def _is_skip(text: str) -> bool:
    if text in _SKIP:
        return True
    if is_kernel_slogan(text):
        return True
    if _QUESTION.search(text) and not _TEACH.search(text):
        return True
    if len(text) < 6 and not _PRAISE.match(text):
        return True
    return False


def _strip_praise(text: str) -> str:
    rest = _PRAISE.sub("", text, count=1)
    rest = rest.lstrip("，,。 :：")
    return _norm(rest) or text


def _from_prior(prior: str | None) -> dict[str, str] | None:
    blob = _norm(prior)
    if not blob or is_kernel_slogan(blob):
        return None
    parts = re.split(r"[。！？\n]", blob)
    for piece in reversed(parts):
        sentence = _norm(piece)
        if len(sentence) < 8 or is_kernel_slogan(sentence):
            continue
        if _CONSTRAINT.search(sentence):
            return {"kind": "constraint", "body": sentence, "source": "praise"}
        if _PROCESS.search(sentence):
            return {"kind": "process", "body": sentence, "source": "praise"}
    return None
