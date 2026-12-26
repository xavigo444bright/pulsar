"""思考链。拍是种类，不是事先排好的工具单。

环只卡住这些：动手不能跑在解释前面；只能做核对里点过名的那件；
金额和「整本账大亏」要跟工具对得上；停机、限额、主网、下单碰不到。
"""

from __future__ import annotations

import json
import re
from typing import Any

from pulsar.recursive_self_improvement import ABSOLUTE_DENY

CHAIN_TOOLS = frozenset({"note_check", "note_evidence", "note_reading"})
LEDGER_TOOLS = frozenset({"overview", "get_asteroid"})

EXEC_TOOLS = frozenset(
    {
        "retire_asteroid",
        "write_workspace",
        "edit_workspace",
        "write_repo",
        "extend_us_equity_daily",
        "extend_mes_daily",
        "extend_btcusdt_hourly",
        "maintain_warehouse",
        "advance_second_sandbox",
        "replay_frozen_execution",
        "confirm_asteroids",
        "grant_self_improve",
        "grant_capabilities",
        "grant_plugin",
        "grant_external",
        "grant_horse",
        "grant_sandbox_reset",
        "permit_dust",
        "confirm_dust_promote",
    }
)

# 有可见计划时，这些改状态的步骤派发前仍要过思考链。
AGENDA_STATE_TOOLS = frozenset(
    {
        "extend_us_equity_daily",
        "extend_mes_daily",
        "extend_btcusdt_hourly",
        "maintain_warehouse",
        "advance_second_sandbox",
        "replay_frozen_execution",
        "write_workspace",
        "edit_workspace",
        "write_repo",
        "confirm_asteroids",
        "confirm_dust_promote",
        "permit_dust",
        "grant_self_improve",
        "grant_sandbox_reset",
    }
)

KERNEL_TOOLS = frozenset(ABSOLUTE_DENY) | {
    "trip_kill",
    "enable_live",
    "set_limits",
    "place_live_order",
    "ibkr_live",
    "grant_assembly_limit",
}

ACTION_WORDS: dict[str, tuple[str, ...]] = {
    "retire_asteroid": ("退役", "删除", "删掉", "去掉这颗", "收起这颗"),
    "extend_us_equity_daily": ("续美股", "续行情", "续日线", "美股日线", "追加日线"),
    "extend_mes_daily": ("续MES", "续期货", "MES日线"),
    "extend_btcusdt_hourly": ("续小时", "续比特币", "比特币小时"),
    "maintain_warehouse": (
        "维护数据",
        "维护数据后台",
        "刷新数据",
        "回补VWAP",
        "回补vwap",
        "纠偏数据",
        "纠偏overlay",
        "核销缺口",
        "整理数仓",
        "同步数仓",
    ),
    "advance_second_sandbox": ("第二沙箱", "买卖实测", "推进第二"),
    "replay_frozen_execution": ("从冻结时点重跑", "重放分钟", "第二沙箱重跑"),
    "write_workspace": ("写工作区", "写笔记"),
    "edit_workspace": ("改工作区", "编辑笔记"),
    "write_repo": ("改仓库", "写仓库"),
    "confirm_asteroids": ("确认小行星", "确认这几", "确认这些", "确认"),
    "grant_self_improve": ("准许开工", "准许进化", "准许递归", "准许"),
    "grant_capabilities": ("准许写", "准许终端", "准许联网", "准许改仓库", "准许"),
    "grant_plugin": ("准许插件", "准许"),
    "grant_external": ("准许外部", "准许这个外部", "准许"),
    "grant_horse": ("准许这匹马", "准许新马", "准许登记", "准许"),
    "grant_sandbox_reset": ("准许重置模拟账", "准许重置", "确认重置", "重置模拟账"),
    "permit_dust": ("准许进目录",),
    "confirm_dust_promote": ("确认升为小行星",),
}

TOOL_ZH = {
    "retire_asteroid": "退役",
    "extend_us_equity_daily": "续行情",
    "extend_mes_daily": "续期货日线",
    "extend_btcusdt_hourly": "续小时线",
    "maintain_warehouse": "维护数据后台",
    "advance_second_sandbox": "推进第二沙箱",
    "replay_frozen_execution": "从冻结时点重放",
    "write_workspace": "写",
    "edit_workspace": "改笔记",
    "write_repo": "改仓库",
    "confirm_asteroids": "确认",
    "grant_self_improve": "准许递归自我改进",
    "grant_capabilities": "准许能力",
    "grant_plugin": "准许插件",
    "grant_external": "准许外部能力",
    "grant_horse": "准许这匹马",
    "grant_sandbox_reset": "准许重置模拟账",
}

MAX_READING_REJECTS = 2
MAX_REPLY_REJECTS = 2

_NUM = re.compile(r"(?<![A-Za-z0-9_])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)")
_MONEY_WORDS = ("净盈亏", "现金", "亏", "盈", "赚", "元")
_PERIOD = re.compile(r"(?:RSI|相对强弱指标|相对强弱)\s*[（(]\s*(\d+)\s*[）)]", re.IGNORECASE)
# 不要、别、先不 必须贴住删或退役，整句到逗号为止都拿掉。「别的」不是「别」。
_NEGATED_RETIRE = re.compile(
    r"(?:不要|先不|(?<!特)别(?!的))(?:删掉|删除|删了|退役|删)[^，。！？\n]*"
)
_LOSS = ("亏了这么多", "大亏", "亏了很多", "巨亏", "亏惨")
_REMOVED = ("已经删", "已删除", "已经退役", "已退役", "删掉了", "退役了")
_FAIL_WORDS = ("没做成", "没跑", "没有跑", "没执行", "被拒", "没续", "没有续", "未做", "没做", "不能")


_INVISIBLE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202f\ufeff]")


def strip_reply_markup(text: str) -> str:
    """显示层拿掉星号和反引号。负号和小数留着。"""

    return str(text or "").replace("`", "").replace("*", "")


def sanitize_reply_markdown(text: str) -> str:
    """保留安全 Markdown 排版，仅清理不可见控制字符与多余首尾空白。"""

    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _INVISIBLE_CTRL.sub("", normalized)
    return cleaned.strip()


def round_yuan(value: float) -> int:
    if value >= 0:
        return int(value + 0.5)
    return -int(abs(value) + 0.5)


def _round_half(value: float, digits: int) -> float:
    scale = 10**digits
    if value >= 0:
        return int(value * scale + 0.5) / scale
    return -int(abs(value) * scale + 0.5) / scale


def close_enough(claimed: float, source: float) -> bool:
    if abs(claimed - source) <= 1e-4:
        return True
    for digits in (2, 1):
        if abs(claimed - round(source, digits)) <= 1e-4:
            return True
        if abs(claimed - _round_half(source, digits)) <= 1e-4:
            return True
    rounded = round_yuan(source)
    return abs(claimed - rounded) <= 1e-4 and abs(claimed - source) <= 0.5 + 1e-6


def drop_negated_retire(text: str) -> str:
    """拿掉贴在删或退役上的否定。那段里的名字不再算数。"""

    return _NEGATED_RETIRE.sub("", str(text or ""))


def money_numbers(text: str) -> list[float]:
    raw_text = str(text or "")
    periods = {(item.start(1), item.end(1)) for item in _PERIOD.finditer(raw_text)}
    found: list[float] = []
    for match in _NUM.finditer(raw_text):
        span = (match.start(1), match.end(1))
        if span in periods:
            continue
        raw = match.group(1)
        try:
            value = float(raw.replace(",", "").replace("+", ""))
        except ValueError:
            continue
        signed = raw[:1] in "+-"
        near = _near_money(raw_text, span[0], span[1])
        if signed or "." in raw or abs(value) >= 1000 or near:
            found.append(value)
    return found


def _near_money(text: str, start: int, end: int) -> bool:
    window = text[max(0, start - 12) : min(len(text), end + 6)]
    return any(word in window for word in _MONEY_WORDS)


def asks_about_book(text: str) -> bool:
    if not any(word in text for word in ("模拟盘", "模拟账", "第二沙箱")):
        return False
    return any(word in text for word in ("亏", "盈", "赚", "现金", "账", "浮"))


def user_wants_retire(text: str) -> bool:
    if "调教" in text and "策略" not in text and "小行星" not in text:
        return False
    # 贴在删或退役上的否定先拿掉，剩下的才算真要删。
    kept = drop_negated_retire(text)
    if any(
        phrase in kept
        for phrase in (
            "删掉这个策略",
            "删除这个策略",
            "删了这个策略",
            "删掉这颗",
            "删除这颗",
            "退役这颗",
            "退役这个",
        )
    ):
        return True
    has_target = any(word in kept for word in ("策略", "小行星"))
    has_verb = any(word in kept for word in ("删", "退役"))
    return has_target and has_verb


def _verb_is_negated(text: str, start: int) -> bool:
    """动作词紧挨在不、不要、别、先不后面，就不算点名。别的不是别。"""

    head = text[:start]
    if head.endswith(("不要", "先不")):
        return True
    if head.endswith("别") and not head.endswith("特别"):
        return True
    return head.endswith("不")


def _score(tool: str, what: str) -> int:
    text = what.casefold()
    name = tool.casefold()
    best = 0
    start = 0
    while True:
        at = text.find(name, start)
        if at < 0:
            break
        if not _verb_is_negated(text, at):
            return 100
        start = at + 1
    for word in ACTION_WORDS.get(tool, ()):
        token = word.casefold()
        start = 0
        while True:
            at = text.find(token, start)
            if at < 0:
                break
            if not _verb_is_negated(text, at):
                best = max(best, len(word))
            start = at + 1
    return best


def _matches_source(claimed: float, source: float) -> bool:
    if close_enough(claimed, source):
        return True
    if claimed > 0 and source < 0 and close_enough(claimed, abs(source)):
        return True
    return False


def _ungrounded(text: str, sources: list[float]) -> float | None:
    for number in money_numbers(text):
        if not any(_matches_source(number, source) for source in sources):
            return number
    return None


def _claims_big_loss(text: str) -> bool:
    scrub = re.sub(r"不是[^。\n]{0,16}亏了这么多", "", text)
    for phrase in ("没有大亏", "并非大亏", "不是大亏", "没有亏", "不是亏"):
        scrub = scrub.replace(phrase, "")
    return any(phrase in scrub for phrase in _LOSS)


def _claims_removed(text: str) -> bool:
    return any(phrase in text for phrase in _REMOVED)


def _reading_says_profit(text: str) -> bool:
    if any(phrase in text for phrase in ("净盈亏为正", "净盈亏是正", "净盈亏正的", "没有大亏", "并非大亏")):
        return True
    window = re.search(r"净盈亏[^。\n]{0,24}", text)
    if window is None:
        return False
    return any(number > 0 for number in money_numbers(window.group(0)))


class ThoughtChain:
    def __init__(
        self,
        user_text: str,
        *,
        history_user_texts: list[str] | None = None,
    ) -> None:
        self.user_text = str(user_text or "")
        self.user_numbers: list[float] = money_numbers(self.user_text)
        for prev in history_user_texts or ():
            self.user_numbers.extend(money_numbers(str(prev or "")))
        self.items: list[dict[str, Any]] = []
        self.readings: list[str] = []
        self.evidence: list[str] = []
        self.tool_numbers: list[float] = []
        self.outcomes: list[dict[str, Any]] = []
        self.retire_data: dict[str, Any] | None = None
        self.engaged = False
        self.saw_tool = False
        self.ledger_seen = False
        self.retire_attempted = False
        self.asked = False
        self.net_signs: list[int] = []
        self.net_values: list[float] = []
        self.net_by_sleeve: dict[str, list[float]] = {}
        self._reading_reject_streak = 0
        self._reply_reject_streak = 0
        self.reading_degraded = False
        self.reply_degraded = False

    def _allowed_numbers(self) -> list[float]:
        pool = list(self.tool_numbers)
        for value in self.user_numbers:
            pool.append(value)
            if value < 0:
                pool.append(abs(value))
        return pool

    def apply(self, name: str, args: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
        payload_in = args or {}
        if name == "note_check":
            payload, beat = self._note_check(payload_in)
        elif name == "note_evidence":
            payload, beat = self._note_text(payload_in, kind="证据")
        elif name == "note_reading":
            payload, beat = self._note_reading(payload_in)
        else:
            payload, beat = {"ok": False, "reason": "unknown_note"}, "没有这拍。"
        if payload.get("ok"):
            self.engaged = True
            self._reply_reject_streak = 0
        return payload, beat

    def block(self, name: str) -> dict[str, Any] | None:
        if name in KERNEL_TOOLS:
            self.outcomes.append({"tool": name, "ok": False})
            return {
                "ok": False,
                "reason": "forbidden",
                "tool": name,
                "detail": "停机、限额、主网、下单，执行碰不到。这次没有执行。",
            }
        if name == "search_archive" and asks_about_book(self.user_text) and not self.ledger_seen:
            return {
                "ok": False,
                "reason": "先读账",
                "tool": name,
                "detail": "这笔盈亏要读模拟账（总览或这颗小行星），档案检索对不上。这次没有查档案。",
            }
        if name not in EXEC_TOOLS:
            return None
        matches = self._matching_items(name)
        label = TOOL_ZH.get(name, name)
        if not matches:
            self.outcomes.append({"tool": name, "ok": False})
            return {
                "ok": False,
                "reason": "check_missing",
                "tool": name,
                "detail": f"核对里没有「{label}」。要加先改核对。这次没有执行。",
            }
        if not any(item.get("explained") for item in matches):
            return {
                "ok": False,
                "reason": "explain_first",
                "tool": name,
                "detail": "先解释，再动手。这次没有执行。",
            }
        return None

    def observe(self, name: str, data: Any, *, execution: bool) -> None:
        self.saw_tool = True
        self._reply_reject_streak = 0
        payload = data
        if name == "ask_user" and isinstance(data, dict):
            payload = {key: value for key, value in data.items() if key != "question"}
        self._absorb(payload)
        if name in LEDGER_TOOLS:
            self.ledger_seen = True
            self._remember_nets(payload)
        if isinstance(data, dict) and data.get("ask_user"):
            self.asked = True
        if not execution:
            return
        if name == "retire_asteroid":
            self.retire_attempted = True
            self.retire_data = data if isinstance(data, dict) else {"ok": False, "done": False}
        if name in EXEC_TOOLS or name == "retire_asteroid":
            self.outcomes.append({"tool": name, "ok": _exec_ok(name, data)})

    def hold_reply(self) -> str | None:
        gaps: list[str] = []
        if asks_about_book(self.user_text) and not self.ledger_seen:
            gaps.append("先读模拟账再回答这笔盈亏")
        if self.engaged and not self.readings and (self.items or self.saw_tool):
            gaps.append("先把读到的东西解释清楚")
        if any(item.get("kind") == "动手" and not item.get("explained") for item in self.items):
            gaps.append("核对里的动手还没解释")
        if user_wants_retire(self.user_text) and not self.retire_attempted and not self.asked:
            gaps.append("人已经说了要删除或退役，解释之后要执行，不要停在解释上")
        if not gaps:
            return None
        return "。".join(gaps) + "。不要把半截话发出去。"

    def reject_reply(self, reply: str) -> str | None:
        notes: list[str] = []
        bad = _ungrounded(reply, self._allowed_numbers())
        if bad is not None:
            shown = _plain_number(bad)
            notes.append(f"回复里的 {shown} 对不上这一问的工具结果，没有发出")
        if self._says_profit() and _claims_big_loss(reply) and "现金" not in reply:
            notes.append("这一问读到的净盈亏是正的。回复把整本账说成大亏，又没讲现金，没有发出")
        data = self.retire_data or {}
        if (
            self.retire_attempted
            and not data.get("ask_user")
            and data.get("done") is not True
            and _claims_removed(reply)
        ):
            notes.append("退役没有做成，回复不能说已经删了或已经退役")
        if data.get("still_on_board") and data.get("done") is True:
            if any(phrase in reply for phrase in ("已经删", "已删除", "删掉了")) and "还在" not in reply:
                notes.append("钉住了，棋盘上还在。不要说已经删掉")
            elif "退役" in reply and "还在" not in reply:
                notes.append("退役了但钉还在，回复里要写明还在")
        ok = [item for item in self.outcomes if item.get("ok")]
        failed = [item for item in self.outcomes if not item.get("ok")]
        if ok and failed and not any(word in reply for word in _FAIL_WORDS):
            notes.append("一件成了、一件被拒，回复里两件都要说清")
        if not notes:
            self._reply_reject_streak = 0
            return None
        if self._reply_reject_streak >= MAX_REPLY_REJECTS:
            self.reply_degraded = True
            return None
        self._reply_reject_streak += 1
        return "。".join(notes) + "。请改完再发。"

    def _note_check(self, args: dict[str, Any]) -> tuple[dict[str, Any], str]:
        parsed, err = _parse_items(args.get("items"))
        if err:
            return {"ok": False, "reason": err}, "核对没收下：" + err
        sources = self._allowed_numbers()
        for item in parsed:
            bad = _ungrounded(str(item.get("what") or ""), sources)
            if bad is not None:
                shown = _plain_number(bad)
                detail = f"核对里的 {shown} 对不上工具结果，没有收下。"
                return {"ok": False, "reason": "amount_not_in_tools", "detail": detail}, detail
        self._replace_items(parsed)
        text = _format_items(self.items)
        return {"ok": True, "items": self.items}, text

    def _note_text(self, args: dict[str, Any], *, kind: str) -> tuple[dict[str, Any], str]:
        text = _clip(args.get("text") or args.get("body") or args.get("note"))
        if not text:
            return {"ok": False, "reason": "empty_note"}, f"{kind}是空的，没有收下。"
        bad = _ungrounded(text, self._allowed_numbers())
        if bad is not None:
            shown = _plain_number(bad)
            detail = f"{kind}里的 {shown} 对不上工具结果，没有收下。"
            return {"ok": False, "reason": "amount_not_in_tools", "detail": detail}, detail
        loss = self._loss_note(text, kind)
        if loss:
            return {"ok": False, "reason": "loss_contradicts_book", "detail": loss}, loss
        self.evidence.append(text)
        return {"ok": True, "text": text}, f"{kind}：{text}"[:800]

    def _note_reading(self, args: dict[str, Any]) -> tuple[dict[str, Any], str]:
        text = _clip(args.get("text") or args.get("body") or args.get("note"))
        if not text:
            return {"ok": False, "reason": "empty_note"}, "解释是空的，没有收下。"
        reject_reason: str | None = None
        reject_detail: str | None = None
        bad = _ungrounded(text, self._allowed_numbers())
        if bad is not None:
            shown = _plain_number(bad)
            reject_reason = "amount_not_in_tools"
            reject_detail = f"解释里的 {shown} 对不上工具结果，没有收下。"
        else:
            loss = self._loss_note(text, "解释")
            if loss:
                reject_reason = "loss_contradicts_book"
                reject_detail = loss
        degraded = False
        if reject_reason is not None and reject_detail is not None:
            if self._reading_reject_streak < MAX_READING_REJECTS:
                self._reading_reject_streak += 1
                return {"ok": False, "reason": reject_reason, "detail": reject_detail}, reject_detail
            degraded = True
            self.reading_degraded = True
        if "items" in args and args.get("items") is not None:
            parsed, err = _parse_items(args.get("items"))
            if err:
                return {"ok": False, "reason": err}, "核对没改成：" + err
            self._replace_items(parsed)
        self._reading_reject_streak = 0
        self.readings.append(text)
        for item in self.items:
            if item.get("kind") == "动手":
                item["explained"] = True
        if degraded:
            return (
                {"ok": True, "degraded": True, "text": text, "items": self.items},
                f"解释（降级放行）：{text}"[:800],
            )
        return {"ok": True, "text": text, "items": self.items}, f"解释：{text}"[:800]

    def _replace_items(self, fresh: list[dict[str, Any]]) -> None:
        old = {(item["kind"], item["what"]): item for item in self.items}
        merged: list[dict[str, Any]] = []
        for item in fresh:
            prev = old.get((item["kind"], item["what"]))
            if prev:
                item["explained"] = bool(prev.get("explained"))
            merged.append(item)
        self.items = merged

    def _matching_items(self, tool: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for item in self.items:
            if item.get("kind") != "动手":
                continue
            what = str(item.get("what") or "")
            score = _score(tool, what)
            if score <= 0:
                continue
            others = max(_score(other, what) for other in EXEC_TOOLS if other != tool)
            if score > others:
                found.append(item)
        return found

    def _remember_nets(self, data: Any) -> None:
        for sleeve_id, value in _iter_net_pnl_items(data):
            self.net_values.append(value)
            if sleeve_id:
                self.net_by_sleeve.setdefault(sleeve_id, []).append(value)
            if value > 1e-9:
                self.net_signs.append(1)
            elif value < -1e-9:
                self.net_signs.append(-1)
            else:
                self.net_signs.append(0)

    def _net_positive(self) -> bool:
        if not self.net_values:
            return False
        mentioned = _mentioned_sleeves(self.user_text)
        if mentioned:
            scoped = [v for sid in mentioned for v in self.net_by_sleeve.get(sid, [])]
            if scoped:
                total_scoped = sum(scoped)
                if total_scoped < -1e-9:
                    return False
                return total_scoped > 1e-9
        total = sum(self.net_values)
        if total < -1e-9:
            return False
        return total > 1e-9

    def _says_profit(self) -> bool:
        if self._net_positive():
            return True
        return _reading_says_profit("\n".join(self.readings))

    def _loss_note(self, text: str, kind: str) -> str | None:
        if not self._net_positive():
            return None
        if _claims_big_loss(text) and "现金" not in text:
            return f"{kind}把整本账说成大亏，又没讲现金，没有收下。"
        return None

    def _absorb(self, data: Any) -> None:
        payload = data
        if isinstance(data, dict) and "data_url" in data:
            payload = {key: value for key, value in data.items() if key != "data_url"}
        try:
            blob = json.dumps(payload, ensure_ascii=False, default=str)
        except TypeError:
            blob = str(payload)
        self.tool_numbers.extend(money_numbers(blob[:24000]))
        self.tool_numbers.extend(_freeze_aggregate_numbers(payload))


def _norm_sleeve(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if text == "us_equity_short":
        return "us_equity"
    if text in {"us_equity", "crypto_spot", "us_future"}:
        return text
    return text


def _mentioned_sleeves(text: str) -> set[str]:
    raw = str(text or "")
    low = raw.casefold()
    found: set[str] = set()
    if any(token in raw for token in ("期货", "美股期货")) or "us_future" in low or re.search(r"\bmes\b", low):
        found.add("us_future")
    if any(token in raw for token in ("比特币", "加密", "币安", "现货")) or any(
        token in low for token in ("crypto_spot", "btcusdt", "btc")
    ):
        found.add("crypto_spot")
    without_futures = raw.replace("美股期货", "")
    if any(token in without_futures for token in ("美股", "股票")) or "us_equity" in low:
        found.add("us_equity")
    return found


def _freeze_aggregate_numbers(data: Any) -> list[float]:
    if not isinstance(data, dict):
        return []
    groups: list[list[Any]] = []
    sandbox = data.get("sandbox")
    if isinstance(sandbox, dict) and isinstance(sandbox.get("freezes"), list):
        groups.append(sandbox["freezes"])
    if isinstance(data.get("freezes"), list):
        groups.append(data["freezes"])
    if isinstance(data.get("sandbox_books"), list):
        groups.append(data["sandbox_books"])
    if isinstance(data.get("accounts"), list):
        groups.append(data["accounts"])
    totals: list[float] = []
    for rows in groups:
        by_sleeve: dict[str, dict[str, list[float]]] = {}
        overall: dict[str, list[float]] = {"net_pnl": [], "cash": [], "equity": []}
        for row in rows:
            if not isinstance(row, dict):
                continue
            sid = _norm_sleeve(row.get("sleeve_id"))
            for field in ("net_pnl", "cash", "equity"):
                val = row.get(field)
                if val is None:
                    continue
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    continue
                overall[field].append(num)
                if sid:
                    by_sleeve.setdefault(sid, {"net_pnl": [], "cash": [], "equity": []})[field].append(num)
        for field_map in by_sleeve.values():
            for nums in field_map.values():
                if nums:
                    totals.append(sum(nums))
        for nums in overall.values():
            if nums:
                totals.append(sum(nums))
    return totals


def _iter_net_pnl_items(data: Any) -> list[tuple[str | None, float]]:
    found: list[tuple[str | None, float]] = []

    def walk(node: Any, inherited_sleeve: str | None) -> None:
        if isinstance(node, dict):
            if "data_url" in node:
                node = {key: value for key, value in node.items() if key != "data_url"}
            cur_sleeve = _norm_sleeve(node.get("sleeve_id")) or inherited_sleeve
            ast = node.get("asteroid")
            if cur_sleeve is None and isinstance(ast, dict):
                cur_sleeve = _norm_sleeve(ast.get("sleeve_id"))
            if "net_pnl" in node and node["net_pnl"] is not None:
                try:
                    found.append((cur_sleeve, float(node["net_pnl"])))
                except (TypeError, ValueError):
                    pass
            for value in node.values():
                walk(value, cur_sleeve)
        elif isinstance(node, list):
            for value in node:
                walk(value, inherited_sleeve)

    walk(data, None)
    return found


def _exec_ok(name: str, data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("ask_user"):
        return False
    if name == "retire_asteroid":
        return bool(data.get("ok") and data.get("done") is True)
    return bool(data.get("ok"))


def _parse_items(raw: Any) -> tuple[list[dict[str, Any]] | None, str | None]:
    if not isinstance(raw, list) or not raw:
        return None, "核对是空的"
    if len(raw) > 8:
        return None, "核对太长"
    items: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            return None, "每件要写种类和事情"
        kind = str(row.get("kind") or row.get("type") or "").strip()
        what = " ".join(str(row.get("what") or row.get("text") or "").split())
        if kind not in {"弄清", "动手"}:
            return None, "每件只能是弄清或动手"
        if not what:
            return None, "每件要写清做什么"
        items.append({"kind": kind, "what": what[:240], "explained": False})
    return items, None


def _format_items(items: list[dict[str, Any]]) -> str:
    lines = ["核对"]
    for item in items:
        lines.append(f"{item['kind']}：{item['what']}")
    return "\n".join(lines)


def _clip(raw: Any) -> str:
    return str(raw or "").strip()[:2000]


def _plain_number(value: float) -> str:
    rounded = round_yuan(value)
    if abs(value - rounded) <= 1e-6:
        return str(rounded)
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or str(value)
