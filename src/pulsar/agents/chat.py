from __future__ import annotations

from typing import Any

from pulsar.agents.assembly import SLEEVE_ZH
from pulsar.markets.qualify import reason_notes
from pulsar.ports.decision import DecisionPort, DecisionRequest, Question
from pulsar.research.archive import reason_label
from pulsar.research.knowledge import render_catalog, render_sleeve_card

_SLEEVE_ORDER = ("crypto_spot", "us_equity", "us_future")
_TAPE_ZH = {
    "binance_public": "真K线",
    "ibkr": "TWS",
    "binance_stored": "已存真K线",
    "ibkr_stored": "已存真K线",
    "synthetic": "合成",
}


def _sleeve_zh(sleeve_id: str) -> str:
    sid = str(sleeve_id or "")
    if sid == "us_equity_short":
        sid = "us_equity"
    return SLEEVE_ZH.get(sid, sid or "资产线")


def _row_display_name(row: dict[str, Any]) -> str:
    return str(row.get("name") or row.get("factor_id") or row.get("asteroid_id") or "对照")


def _sandbox_by_sleeve(box: dict[str, Any]) -> dict[str, int]:
    raw = box.get("by_sleeve")
    if isinstance(raw, dict) and raw:
        out = {sid: 0 for sid in _SLEEVE_ORDER}
        for key, value in raw.items():
            sid = "us_equity" if str(key) == "us_equity_short" else str(key)
            if sid in out:
                out[sid] += int(value or 0)
        return out
    out = {sid: 0 for sid in _SLEEVE_ORDER}
    for row in box.get("freezes") or []:
        sid = str(row.get("sleeve_id") or "")
        if sid == "us_equity_short":
            sid = "us_equity"
        if sid in out:
            out[sid] += int(row.get("second_sample_n") or 0)
    return out


def _skip_symbols(row: dict[str, Any]) -> list[str]:
    named = [str(item) for item in (row.get("symbols") or []) if item]
    if not named and row.get("symbol"):
        named = [str(row.get("symbol"))]
    return named


def _format_skip_line(row: dict[str, Any]) -> str:
    reason = str(row.get("reason") or "")
    name = _row_display_name(row)
    sleeve = _sleeve_zh(str(row.get("sleeve_id") or ""))
    if reason == "no_new_bars":
        return f"「{name}」{sleeve}：冻住之后还没有新的真 K 线，没有编成交。"
    if reason == "unqualified":
        symbols = _skip_symbols(row)
        base = (
            f"「{name}」{sleeve}：研究档案不合格，跳过对照。"
            "没有改这份已存的 K 线，也没有补造 K 线。"
        )
        if symbols:
            return base + f"涉及 {'、'.join(symbols[:6])}。"
        return base
    if reason == "not_paper":
        return f"「{name}」还没晋级到模拟实盘，不成交。"
    if reason == "no_local_tape":
        return f"「{name}」{sleeve}：本机没有已存真 K 线，不成交。通道断了也不会编。"
    if reason == "busy":
        return "对照正在跟进，这一轮先跳过。"
    return f"「{name}」{sleeve}：对照本轮跳过。"


def _format_walk_line(row: dict[str, Any], fill_n: int) -> str:
    name = _row_display_name(row)
    sleeve = _sleeve_zh(str(row.get("sleeve_id") or ""))
    sample_n = int(row.get("second_sample_n") or 0)
    line = f"「{name}」{sleeve}：第二段已有 {sample_n} 根真 K 线。"
    if fill_n > 0:
        return line + f"本轮模拟成交 {fill_n} 笔。"
    return line + "信号没变，没有新成交。"


def _overview_skip_lines(box: dict[str, Any]) -> list[str]:
    skipped = [row for row in (box.get("last_skipped") or box.get("skipped") or []) if isinstance(row, dict)]
    if skipped:
        lines: list[str] = []
        seen: set[str] = set()
        for row in skipped[:12]:
            text = _format_skip_line(row)
            if text in seen:
                continue
            seen.add(text)
            lines.append(text)
        return lines[:6]
    summary = box.get("last_skip_summary") if isinstance(box.get("last_skip_summary"), dict) else {}
    lines = []
    if int(summary.get("no_new_bars") or 0) > 0:
        lines.append("冻住之后还没有新的真 K 线，没有编成交。")
    if int(summary.get("unqualified") or 0) > 0:
        lines.append("研究档案不合格，跳过对照。没有改这份已存的 K 线，也没有补造 K 线。")
    if int(summary.get("not_paper") or 0) > 0:
        lines.append("还有策略没晋级到模拟实盘，不成交。")
    if int(summary.get("no_local_tape") or 0) > 0:
        lines.append("本机没有已存真 K 线，不成交。通道断了也不会编。")
    if int(summary.get("busy") or 0) > 0:
        lines.append("对照正在跟进，这一轮先跳过。")
    if lines:
        return lines
    zero = [
        row
        for row in (box.get("freezes") or [])
        if isinstance(row, dict) and int(row.get("second_sample_n") or 0) == 0
    ]
    return [
        _format_skip_line(
            {
                "reason": "no_new_bars",
                "name": row.get("name"),
                "factor_id": row.get("factor_id"),
                "asteroid_id": row.get("asteroid_id"),
                "sleeve_id": row.get("sleeve_id"),
            }
        )
        for row in zero[:6]
    ]


ROUTE_THOUGHT_ZH = {
    "overview": "这句话像在问总览，先看账本、停机、冻住对照和实时订阅。盈透纸面和主网都还没开权。",
    "list_factors": "这句话在问因子榜，按资产线看晋升状态。",
    "list_asteroids": "这句话在问小行星目录。",
    "why_not_promoted": "这句话在问为什么没赢过现在最好的，只读拒绝原因。",
    "read_asteroid": "这句话对准一颗小行星：假设、证据、下一步。",
    "queue_grokbot": "Grok Bot 研究已收起。整台代理走递归自我改进。",
    "extend_us_equity_daily": "这句话要显式续上美股日线：只从本机最后一根往后追加，TWS 补不上再用公开网页日线，不开研究、不晋级。",
    "extend_mes_daily": "这句话要显式续上 MES 日线：只用纯 MES，不拼 ES，不开研究、不晋级。",
    "extend_btcusdt_hourly": "这句话要显式续上比特币小时线：走币安行情，不开主网、不晋级。",
    "start_quote_stream": "这句话要显式打开实时行情长连接：只订当前关注名单，K线追加到短缓存。估计、报备、晋级、增量加载和第二沙箱都不会自己打开。",
    "stop_quote_stream": "这句话要显式关掉实时行情长连接。",
    "quote_stream_status": "这句话在问实时行情订阅有没有打开、订了哪些名字、短缓存续到哪一根。",
    "membership_as_of": "这句话在问历史成员表：某个研究时点有多少只。只读，不拉全量，不开主网。",
    "tape_coverage": "这句话在问本机研究档覆盖到哪一天。只读，不返回整段 K 线。",
    "gaps_tail": "这句话在问缺口尾巴。缺价写缺口，不编 K 线。",
    "snapshot_get": "这句话在按编号读冻结说明，不带整段 K 线。",
    "start_research": "这句话要开一轮本机研究循环。",
    "run_family_season": "这句话要开族内赛季：目录里的马挑战现任冠军。",
    "list_catalog": "这句话在问因子目录或自行挖掘：列出已登记的马，而不是说只能挖相对强弱。",
    "propose_horse": "这句话要按已发表来源登记一匹新马，须等人准许。",
    "grant_horse": "这句话准许一匹已报备的马进入目录赛季。",
    "dust_cloud": "这句话在读自转尘埃云：现任冠军、草稿、待准许、回测或赛季是否说得清、赛季简报和升小行星待确认。",
    "compose_dust": "这句话在脉冲里一句话生成目录因子，草稿落到尘埃云，不在自转里开生成条。",
    "fetch_dust_link": "这句话在脉冲里贴链接取摘要。取不到就明示失败，补齐前不能准许。",
    "complete_dust": "这句话在补齐没取到的摘要。",
    "permit_dust": "这句话准许尘埃云里的一条进目录。摘要没补齐就不能准许。",
    "request_dust_promote": "这句话要把已有说得清回测或赛季结论的目录因子升为小行星，先待确认，不立刻进棋盘。",
    "confirm_dust_promote": "这句话确认升为小行星。和自转读同一条确认态。",
    "cancel_dust_promote": "这句话取消升为小行星。另一边也不再显示待确认。",
    "risk_status": "这句话在问停机和限额有没有触发。",
    "kill": "这句话在要求停机。",
    "paper_trade": "这句话要显式推进第二沙箱对照：冻住已有资格的策略，只用冻结后的新K线，下一根开盘成交。估计、报备、晋级和增量加载都不会自己成交。",
    "replay_frozen_execution": "这句话要从冻结时点重放已经收完的分钟。冻结时点不动。没有那段分钟就不成交，也不用日线代替。",
    "propose_goal": "这句话要立一项长目标，等人准许后才开跑。不能开主网、不能改停机限额。",
    "grant_goal": "这句话准许本会话长目标开跑。不停机、不改限额、不开主网。",
    "resume_goal": "这句话继续已暂停的目标，再跑下一段预算。",
    "pause_goal": "这句话暂停当前目标，检查点留着。",
    "clear_goal": "这句话清除当前目标，回到普通单句。",
    "goal_status": "这句话在问当前会话目标。",
    "monitor_decay": "这句话要跑衰减监控：按冻住的公式在新K线上再算一遍，只告警。",
    "start_improve": "这句话要动递归自我改进，只改研究说明书。",
    "propose_self_improve": "这句话要唤醒递归自我改进：先报备资源与权限，未准许不开工。",
    "grant_self_improve": "这句话是准许开工。门禁仍在：不停机、不改限额、不挪用资金、不私自开主网。",
    "self_improve_briefing": "这句话在读递归自我改进的阶段简报。",
    "harness_status": "这句话在读研究说明书快照。",
    "backtest_asteroid": "这句话要回测一颗小行星，对照现任冠军，不下成交。",
    "remember": "这句话要把偏好写进长期记忆。",
    "recall": "这句话在读长期记忆。",
    "search_archive": "这句话在检索研究档案：小行星、走步包或失败原因。只读卡片，不拿走步整包。",
    "diagnose_tape": "这句话在问研究档案或盘口：合格吗、缺盘吗、为何没续上。只出中文短句，不念内部键名。",
    "read_knowledge": "这句话在读资产线知识卡片。目录先看，展开的是当前这一条。走步整包不在卡片里。",
}

CHAT_TOOLS = {
    "overview": "Show accounts, kill switch, second-sandbox freezes, quote-stream on/off and short-cache cursor. Paper OMS and live are not granted. Does not start the quote stream.",
    "list_factors": "List factors and promotion state",
    "list_asteroids": "List named strategy packs (小行星)",
    "why_not_promoted": "Explain a rejected factor",
    "read_asteroid": "Read one pinned asteroid: rejection, whether the hypothesis still holds, and the next step",
    "queue_grokbot": "Queue research or improve for a Grok Bot worker. Does not send live keys.",
    "extend_us_equity_daily": "Append US equity daily bars from the last local bar. History only. Not estimate, not promotion.",
    "extend_mes_daily": "Append MES daily bars from the last local MES bar. Pure MES. History only. Not estimate, not promotion.",
    "extend_btcusdt_hourly": "Append BTCUSDT hourly bars from Binance public klines. History only. Not estimate, not promotion.",
    "start_quote_stream": "Start a long-lived watchlist quote stream into the realtime short cache. Not estimate, not promotion, not incremental load, not second sandbox.",
    "stop_quote_stream": "Stop the watchlist quote stream.",
    "quote_stream_status": "Show whether the watchlist quote stream is running, which names subscribed, and the short-cache cursor.",
    "membership_as_of": "Read historical membership at one research date. No full-roster pull, no live, no kill or limit changes.",
    "tape_coverage": "Read local research-tape coverage and the latest bar date. No bars, no live pull.",
    "gaps_tail": "Read the newest price-gap rows. Do not invent bars or backfill.",
    "snapshot_get": "Read a frozen snapshot description by id. Do not return bars.",
    "start_research": "Run a published-catalog research cycle",
    "run_family_season": "Run the family horse race. RSI(14) is the seed champion and can lose.",
    "list_catalog": "List registered catalog horses. Mining is not RSI-only; the model cannot invent operators.",
    "propose_horse": "Propose a catalog horse. Needs a source. Unknown kinds stay pending until a human grants; they do not race until the engine can compute them.",
    "grant_horse": "Grant a proposed catalog horse after the user 准许.",
    "dust_cloud": "Read the dust cloud: incumbents, drafts, permits, whether a backtest or season line is readable, the season brief, and pending promotions.",
    "compose_dust": "Turn one sentence into a dust-cloud draft. Generation stays on Pulse.",
    "fetch_dust_link": "Fetch a link summary onto the dust cloud. Failure must stay explicit until the summary is filled in.",
    "complete_dust": "Fill a failed link summary so it can be permitted.",
    "permit_dust": "Permit a dust row into the catalog after the user 准许. Blocked while the summary fetch failed.",
    "request_dust_promote": "Ask to promote a dust row that already has a readable backtest or season line. Stays pending until confirm.",
    "confirm_dust_promote": "Confirm a pending dust promotion. Same state as Spinning.",
    "cancel_dust_promote": "Cancel a pending dust promotion on both surfaces.",
    "risk_status": "Show kill switch and books",
    "kill": "Trip the kill switch",
    "paper_trade": "Human-explicit second-sandbox walk. Freeze paper horses, fill later bars at next open with costs. Estimate, proposal, promotion, and extend do not fill.",
    "replay_frozen_execution": "Replay frozen strategies from the saved freeze time on closed minutes. Does not move the freeze time or fall back to the daily open.",
    "monitor_decay": "Run the independent decay monitor on frozen paper horses. Alerts only. Does not drop or retrain.",
    "start_improve": "Run one Recursive Self-Improvement step on the research harness",
    "propose_self_improve": "Wake Recursive Self-Improvement: inventory, resource quote, one-shot permission request. Does not start until granted.",
    "grant_self_improve": "Grant a proposed Recursive Self-Improvement stage and run it. Cannot disable kill, raise limits, divert funds, or enable live.",
    "self_improve_briefing": "Show the latest Recursive Self-Improvement stage briefing",
    "harness_status": "Show research-harness snapshots (not fills)",
    "backtest_asteroid": "Walk-forward backtest one asteroid vs the sleeve champion. No fills.",
    "remember": "Write a long-term pulse memory",
    "recall": "List long-term pulse memories",
    "search_archive": "Search research archives by asteroid, walk-forward package, or failure reason. Cards only.",
    "diagnose_tape": "Diagnose one research archive: ok, missing, or unqualified. Frozen Chinese only. No protocol keys.",
    "read_knowledge": "Read one sleeve knowledge card: family rules, mining notes, plan, lessons, walk-forward summaries. No packet.",
}

STATE_ZH = {
    "paper": "模拟实盘",
    "rejected": "拒绝",
    "live": "主网",
    "candidate": "候选",
    "hypothesis": "假设",
    "retired": "退役",
    "testnet": "模拟实盘",
}


class ChatRouter:
    def __init__(self, decision: DecisionPort) -> None:
        self.decision = decision

    def route(self, text: str) -> str:
        resp = self.decision.decide(
            DecisionRequest(
                state={"intent": text, "text": text},
                questions={
                    "chat_tool": Question(
                        type="choice",
                        instructions="Pick the operator tool for this user message.",
                        options=CHAT_TOOLS,
                    )
                },
            )
        )
        return str(resp.answers["chat_tool"].selected)  # type: ignore[union-attr]


def format_overview(payload: dict[str, Any]) -> str:
    kill = payload.get("kill") or {}
    live = "开启" if payload.get("live_enabled") else "关闭"
    kill_line = f"已停机（{kill.get('reason')}）" if kill.get("tripped") else "待命"
    lines = [
        "Pulsar 默认模拟实盘。大模型不会下主网单。盈透纸面下单和主网都还没开权。",
        f"主网：{live}",
        f"停机：{kill_line}",
    ]
    for acct in payload.get("accounts") or []:
        label = acct.get("sleeve_label") or acct.get("market_id")
        tape = acct.get("tape") or "synthetic"
        broker = "券商已通" if acct.get("broker_ok") else "券商未通"
        mode = "模拟实盘" if acct.get("mode") in {"paper", "testnet", "sim"} else acct["mode"]
        lines.append(
            f"- {label} {mode} {tape} {broker} 权益={acct['equity']:.2f} 现金={acct['cash']:.2f}"
        )
    box = payload.get("sandbox") or {}
    freezes = box.get("freezes") or []
    if freezes:
        freeze_n = int(box.get("freeze_n") or len(freezes))
        by_sleeve = _sandbox_by_sleeve(box)
        sample_n = int(box.get("second_sample_n") or sum(by_sleeve.values()))
        fill_n = int(
            box.get("fill_n")
            if box.get("fill_n") is not None
            else sum(int(row.get("fill_n") or 0) for row in freezes if isinstance(row, dict))
        )
        lines.append(f"冻住 {freeze_n} 条。")
        lines.append(
            f"BTC 现货第二段 {by_sleeve['crypto_spot']} 根 · "
            f"美股 {by_sleeve['us_equity']} 根 · "
            f"美股期货 {by_sleeve['us_future']} 根。合计 {sample_n} 根。"
        )
        pending_n = int(box.get("pending_n") or 0)
        if pending_n > 0:
            lines.append(f"待下一根 {pending_n}。")
        lines.append(f"第二实测 {fill_n} 笔。")
        lines.extend(_overview_skip_lines(box))
        if box.get("auto_follow"):
            lines.append("服务会自己跟进对照。还在等下一根真 K 线落下来。")
        lines.append("对照还在变长，不会拿去准许盈透纸面。第一沙箱只拉行情。未开主网。")
    else:
        lines.append(
            "还没有冻住的对照。赢过现在最好的之后才会冻住，再在新落下的真 K 线上买卖实测。"
        )
    stream = payload.get("quote_stream") or {}
    cache_last = stream.get("cache_last") if isinstance(stream.get("cache_last"), dict) else {}
    filled = [f"{symbol} 到 {ts}" for symbol, ts in cache_last.items() if ts]
    if stream.get("running"):
        lines.append("实时行情已打开，只订关注名单，写入短缓存。")
    else:
        lines.append("实时行情没有打开。说「开始订阅」才订关注名单，不会改研究档案。")
    if filled:
        lines.append("短缓存：" + "、".join(filled[:6]) + "。")
    else:
        lines.append("短缓存还没有已收盘K线。")
    board = payload.get("board") or []
    paper = [b for b in board if b.get("state") == "paper"]
    rejected = [b for b in board if b.get("state") == "rejected"]
    lines.append(f"晋升到模拟实盘 {len(paper)} 条；拒绝 {len(rejected)} 条（键是因子 × 资产线）。")
    if payload.get("incumbents") is not None or "asteroids" in payload:
        from pulsar.research.dust import BOARD_EMPTY_ZH, board_packs, spinning_brief

        if payload.get("incumbents") is not None:
            lines.append(spinning_brief(payload))
        if "asteroids" in payload:
            shown = board_packs(payload.get("asteroids") or [])
            if shown:
                live_n = [row for row in shown if row.get("state") == "paper"]
                lines.append(
                    f"小行星 {len(shown)} 颗（策略包）；其中模拟实盘 {len(live_n)} 颗。上棋盘不会自动冻住买卖。"
                )
            else:
                lines.append(BOARD_EMPTY_ZH)
    return "\n".join(lines)


def format_season(result: dict[str, Any]) -> str:
    if result.get("ok") is False:
        return f"赛季没有跑完：{result.get('reason') or 'unknown'}。"
    detail = result.get("detail") or result
    champions = detail.get("champions") or {}
    matches = detail.get("matches") or []
    paper = detail.get("paper") or []
    belts = "；".join(f"{sid} 冠军 {fid}" for sid, fid in champions.items()) or "还没有冠军"
    lines = [
        f"族内赛季结束。{belts}。",
        "RSI(14) 是种子冠军，会被打败。赢过现在最好的那一匹就换冠。噪声对照不能戴冠军。",
        f"本轮 {len(matches)} 场，入选模拟盘 {len(paper)} 条。",
    ]
    for row in matches[:12]:
        note = str(row.get("note") or "").strip()
        if note:
            lines.append(f"- {note}")
    gaps = [str(item) for item in (detail.get("source_gaps") or []) if item]
    if gaps:
        lines.append("马匹来源缺口：" + "；".join(gaps))
    notes = [str(row.get("note") or "") for row in (detail.get("data_gaps") or []) if row.get("note")]
    if notes:
        lines.append("盘口缺口：" + "；".join(notes))
    honesty = result.get("honesty") or detail.get("honesty") or {}
    gaps = [str(item) for item in (honesty.get("gaps") or []) if item]
    if gaps:
        lines.append("诚实清单缺口：" + "；".join(gaps[:6]))
    return "\n".join(lines)


def format_research(result: dict[str, Any]) -> str:
    if result.get("kind") == "season" or (result.get("detail") or {}).get("matches"):
        return format_season(result)
    if result.get("ok") is False:
        detail = result.get("detail") or {}
        return f"研究循环失败：{detail.get('error', 'unknown')}"
    detail = result.get("detail") or {}
    paper = detail.get("paper") or []
    rejected = detail.get("rejected") or []
    fills = detail.get("fills") or []
    extra = " 本轮按该 sleeve 的研究说明书取失败记忆。" if detail.get("prompt") else ""
    target = f"钉对小行星 {detail['asteroid_id']}。" if detail.get("asteroid_id") else ""
    mining = detail.get("mining") or []
    brain = f"挖掘大脑写了 {len(mining)} 条笔记。" if mining else ""
    gap_txt = ""
    notes = [str(row.get("note") or "") for row in (detail.get("data_gaps") or []) if row.get("note")]
    if notes:
        gap_txt = "缺口：" + "；".join(notes) + "。"
    return (
        f"研究循环结束。{target}模拟实盘 {len(paper)} 条，拒绝 {len(rejected)} 条，"
        f"本轮按信号记模拟成交 {len(fills)} 笔。仓位没变不加仓。晋升键是因子 × 资产线。"
        f"{brain}{extra}{gap_txt}"
    )


def format_quote_stream(payload: dict[str, Any]) -> str:
    running = bool(payload.get("running"))
    subscribed = payload.get("subscribed") or []
    missed = payload.get("not_subscribed") or []
    names = [str(row.get("symbol") or "") for row in subscribed if row.get("symbol")]
    miss_bits = [
        f"{row.get('symbol')}（{row.get('reason')}）" for row in missed if row.get("symbol")
    ]
    cache = str(payload.get("cache_root") or "realtime/")
    if running:
        lines = [
            f"实时行情长连接已打开。订上 {len(subscribed)} 个名字，没订上 {len(missed)} 个。",
            "只订当前关注名单，写入短缓存，没有改研究日线或研究小时线，没有下单。",
            f"短缓存在 {cache}。",
        ]
        if names:
            lines.append("已订：" + "、".join(names[:12]) + ("…" if len(names) > 12 else "") + "。")
        if miss_bits:
            lines.append("没订上：" + "、".join(miss_bits[:8]) + "。通道不可用时没有假装收到新K线。")
        return "\n".join(lines)
    if payload.get("stopped"):
        return "实时行情订阅已停止。短缓存还在，下次开始会从缓存最后一根接着追加。"
    if missed and not subscribed:
        lines = [
            "实时行情没有订上。通道不可用时没有假装收到新K线。",
            f"短缓存在 {cache}。",
            "没订上：" + "、".join(miss_bits[:8]) + "。",
        ]
        return "\n".join(lines)
    return "实时行情订阅没有打开。说「开始订阅」才会连上关注名单的长连接，K线写进短缓存，不会改研究档案。"


def format_second_sandbox(payload: dict[str, Any]) -> str:
    if payload.get("reason") == "busy":
        return "对照正在跟进，这一轮先跳过。"
    fills = payload.get("fills") or []
    skipped = [row for row in (payload.get("skipped") or []) if isinstance(row, dict)]
    reports = payload.get("reports") or []
    walked = [row for row in (payload.get("walked") or []) if isinstance(row, dict)]
    lines = [
        f"第二沙箱对照走完。模拟成交 {len(fills)} 笔，跳过 {len(skipped)} 条。",
        "第一沙箱只拉行情，没有把单送到币安或盈透，没有开主网。",
    ]
    if reports:
        lines.append(f"对照简报 {len(reports)} 份。递归自我改进报备仍待人准许。")
    fills_by_ast: dict[str, int] = {}
    for fill in fills:
        if not isinstance(fill, dict):
            continue
        aid = str(fill.get("asteroid_id") or "")
        fills_by_ast[aid] = fills_by_ast.get(aid, 0) + 1
    seen_walk: set[str] = set()
    for row in walked:
        if row.get("reason"):
            continue
        sample_n = int(row.get("second_sample_n") or 0)
        aid = str(row.get("asteroid_id") or "")
        fill_n = fills_by_ast.get(aid, 0)
        if sample_n <= 0 and fill_n <= 0:
            continue
        key = aid or f"{row.get('sleeve_id')}:{row.get('factor_id')}"
        if key in seen_walk:
            continue
        seen_walk.add(key)
        lines.append(_format_walk_line(row, fill_n))
    seen_skip: set[str] = set()
    for row in skipped[:12]:
        text = _format_skip_line(row)
        if text in seen_skip:
            continue
        seen_skip.add(text)
        lines.append(text)
        if len(seen_skip) >= 6:
            break
    if not fills and not skipped and not any(
        int(row.get("second_sample_n") or 0) > 0 for row in walked
    ):
        lines.append("策略已冻住。第二段还没有可成交的新K线，或信号没变。")
    return "\n".join(lines)


def format_grokbot(payload: dict[str, Any]) -> str:
    if payload.get("reason") == "folded" or (not payload.get("ok") and payload.get("reason") == "folded"):
        return payload.get("note") or "Grok Bot 研究已收起。请唤醒递归自我改进，看资源和权限后再准许。"
    if not payload.get("ok"):
        return f"Grok Bot 队列没有收下：{payload.get('reason') or 'unknown'}。"
    job = payload.get("job") or {}
    kind = {"research": "研究", "improve": "递归自我改进", "validate": "校验"}.get(job.get("kind"), job.get("kind"))
    target = (job.get("payload") or {}).get("asteroid_id")
    where = f"，钉对 {target}" if target else ""
    return (
        f"已排进 Grok Bot 队列：{kind}{where}。编号 {job.get('id')}。\n"
        "本机一单：pulsar grokbot work。预算内把已排队的单子跑完：pulsar grokbot overnight。"
        "云端 Bot 调 work_grokbot。队列里没有主网钥匙。现在没有定时任务。"
    )


def format_asteroids(rows: list[dict[str, Any]]) -> str:
    from pulsar.research.dust import BOARD_EMPTY_ZH, board_packs

    shown = board_packs(rows)
    if not shown:
        return BOARD_EMPTY_ZH
    paper = [row for row in shown if row.get("state") == "paper"]
    lines = [
        f"小行星 {len(shown)} 颗。已确认的策略包。模拟实盘 {len(paper)} 颗。上棋盘不会自动冻住买卖。",
    ]
    lines.extend(
        f"- {row.get('name')} [{STATE_ZH.get(row.get('state'), row.get('state'))}] {row.get('id')}"
        for row in shown[:12]
    )
    return "\n".join(lines)


NEXT_STEP_ZH = {
    "keep": "继续观察，先不改假设",
    "revise": "改假设再验，不扩因子族",
    "retire": "退役这颗小行星",
}


def format_asteroid_brief(
    ast: dict[str, Any],
    promo: dict[str, Any] | None,
    mining: dict[str, Any] | None,
) -> str:
    name = ast.get("name") or ast.get("id") or "小行星"
    state = (promo or {}).get("state") or ast.get("state") or "hypothesis"
    reason = _shown_reason((promo or {}).get("reason") or "")
    label = STATE_ZH.get(state, state)
    hypothesis = ast.get("hypothesis") or (mining or {}).get("thesis") or "还没写下假设"
    if state == "paper":
        status = f"状态：已经在模拟盘，{label}。{reason}".strip()
    elif state == "rejected":
        status = f"状态：拒绝，没赢过现在最好的。{reason or '暂未记录具体原因'}".strip()
    elif state == "candidate":
        status = f"状态：{label}。这是 RSI(14) 标尺，不当发现。{reason}".strip()
    else:
        status = f"状态：{label}。尚未挖掘完。"
    lines = [f"小行星「{name}」", status, f"假设：{hypothesis}"]
    note = mining or {}
    if not note:
        lines.append("假设还成不成立：还没有挖掘笔记。先针对这颗再挖一轮。")
        lines.append("下一步：先挖掘，再决定改不改。")
        return "\n".join(lines)
    holds = note.get("claim_holds")
    if isinstance(holds, (int, float)) and float(holds) >= 0.5:
        lines.append("假设还成不成立：目前还站得住。")
    elif isinstance(holds, (int, float)):
        lines.append("假设还成不成立：目前站不住。")
    else:
        lines.append("假设还成不成立：笔记还没给成立与否。")
    step = NEXT_STEP_ZH.get(str(note.get("next_action")), "")
    lines.append(f"下一步：{step or '先看完这颗的笔记再决定。'}")
    return "\n".join(lines)


_EXTRA_REASON_ZH = {
    "overfit_dsr": "过拟合风险偏高",
    "cost_killed": "扣费后收益转负",
    "no_ic": "预测力不足",
    "holdout_failed": "留出段未通过",
    "regime_narrow": "仅单一市场环境有效",
    "data_gap": "数据缺口",
}


def _shown_reason(reason: str | None) -> str:
    raw = str(reason or "").strip()
    if not raw:
        return ""
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        return ""
    labels: list[str] = []
    for part in parts:
        mapped = reason_label(part)
        if mapped and mapped != part:
            labels.append(mapped)
        elif part in _EXTRA_REASON_ZH:
            labels.append(_EXTRA_REASON_ZH[part])
        elif all(ch.isascii() and (ch.isalnum() or ch in "_-") for ch in part):
            labels.append("未达晋升标准")
        else:
            labels.append(part)
    return "；".join(dict.fromkeys(labels))


def format_asteroid_why(ast: dict[str, Any], promo: dict[str, Any] | None) -> str:
    name = ast.get("name") or ast.get("id") or "小行星"
    sleeve = ast.get("sleeve_id") or (promo or {}).get("sleeve_id") or ""
    factor = ast.get("factor_id") or (promo or {}).get("factor_id") or ""
    state = (promo or {}).get("state") or "hypothesis"
    reason = _shown_reason((promo or {}).get("reason") or "")
    label = STATE_ZH.get(state, state)
    if state == "paper":
        return f"小行星「{name}」已经在模拟盘，资产线 {sleeve}。{reason}".strip()
    if state == "candidate":
        return f"小行星「{name}」是 RSI(14) 基线对照，标成候选，不当发现。{reason}".strip()
    if state == "rejected":
        return f"小行星「{name}」未晋升（{factor} × {sleeve}）：{reason or '暂未记录具体原因'}"
    return f"小行星「{name}」还在假设，尚未挖掘。"


def format_rejections(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "目前还没有未晋升的因子记录，可以先跑一轮研究。"
    lines = [f"目前共有 {len(rows)} 条未晋升记录："]
    for row in rows[:8]:
        factor = row.get("factor_id") or "策略"
        sleeve = _sleeve_zh(str(row.get("sleeve_id") or ""))
        why = _shown_reason(row.get("reason")) or "暂未记录具体原因"
        lines.append(f"- {factor}（{sleeve}）：{why}")
    if len(rows) > 8:
        lines.append(f"其余 {len(rows) - 8} 条可按具体小行星单独追问。")
    return "\n".join(lines)


def format_board(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "还没有晋升榜。先开始研究。"
    return "\n".join(
        f"- {row.get('factor_id')} / {row.get('sleeve_id')} [{STATE_ZH.get(row.get('state'), row.get('state'))}] {row.get('reason')}"
        for row in rows
    )


def format_catalog(payload: dict[str, Any]) -> str:
    lines = [
        "不是只能挖相对强弱。目录里能赛马的，是已发表的 K 线算子：相对强弱、MACD、布林带、随机指标、CCI、威廉、唐奇安、动量、均线、凯尔特纳、资金流量、ADX、能量潮，以及人按来源准许过的同类规则。",
        "目录外公式可以报备，人核来源并准许后才进目录。引擎还不会算的先记下，不会拿去赛马。舆情只进笔记。",
        "RSI(14) 是种子冠军，会被同目录马打败。要自行挖掘：报备名称、种类、参数、已发表来源，再说准许这匹马。",
    ]
    if payload.get("ok") is False:
        reason = str(payload.get("reason") or "")
        note = str(payload.get("note") or "")
        if reason == "need_published_source":
            lines.append(note or "登记马必须带来源。")
        elif reason == "kind_not_computable":
            lines.append(note or "这一类还不能计算，写成缺口。")
        if payload.get("gap") and payload.get("ok"):
            lines.append(str(payload.get("note") or "已报备。引擎还不会算，人准许后也不会立刻赛马。"))
        elif reason == "need_kind_and_source":
            lines.append("登记时请带上可计算种类和已发表来源。")
        elif reason == "unknown_horse":
            lines.append("还没有待准许的马。先报备一匹。")
        elif reason:
            lines.append(f"这一步没写成：{reason}。")
    horse = payload.get("horse") or {}
    if horse:
        status = "待准许" if horse.get("status") == "proposed" else horse.get("status") or ""
        lines.append(
            f"这匹马：{horse.get('name') or horse.get('id')} · {horse.get('kind_zh') or horse.get('kind')} · {status} · 来源 {horse.get('source') or '—'}"
        )
        if payload.get("need_grant"):
            lines.append("还没进赛季。你说「准许这匹马」之后才会绑进目录。")
    kinds = payload.get("kinds") or []
    if kinds:
        lines.append("可计算种类：" + "、".join(str(row.get("zh") or row.get("id")) for row in kinds))
    horses = payload.get("horses") or []
    if horses:
        lines.append("已登记目录：")
        for row in horses[:40]:
            fam = row.get("family") or ""
            src = row.get("source") or ""
            lines.append(f"- {row.get('id')} {row.get('name')} · {fam} · {src}")
    pending = [row for row in (payload.get("user") or []) if row.get("status") in {"proposed", "granted_pending"}]
    if pending:
        lines.append("待准许：" + "、".join(str(row.get("name") or row.get("id")) for row in pending[:8]))
    gaps = [str(item) for item in (payload.get("gaps") or []) if item]
    if gaps:
        lines.append("来源缺口：" + "；".join(gaps))
    return "\n".join(lines)


def format_dust(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        return "尘埃云没有新的一行。"
    note = str(payload.get("note") or "").strip()
    reason = str(payload.get("reason") or "")
    dust = payload.get("dust") if isinstance(payload.get("dust"), dict) else {}
    if reason == "fetch_failed" or payload.get("fetch") == "failed" or dust.get("state") == "fetch_failed":
        return note or "摘要没取到。先补齐摘要，才能准许进目录。"
    if reason == "need_summary":
        return note or "先补齐摘要。未取到正文不能准许。"
    lines: list[str] = []
    if note:
        lines.append(note)
    if dust:
        sleeve = str(dust.get("sleeve_label") or "").strip()
        if not sleeve:
            sleeve = SLEEVE_ZH.get(str(dust.get("sleeve") or ""), "")
        name = dust.get("name") or "未命名"
        state = dust.get("state_zh") or dust.get("state") or "—"
        lines.append(f"{name} · {state} · {sleeve or '—'}")
        if dust.get("vs"):
            lines.append(str(dust["vs"]))
        if dust.get("computable") is False:
            lines.append("引擎还不会算，不赛马。")
    elif reason and not note:
        lines.append(f"这一步没写成：{reason}。")
    return "\n".join(lines) or "尘埃云没有新的一行。"


def format_risk(kill: dict[str, Any]) -> str:
    if kill.get("tripped"):
        return f"停机已触发，原因：{kill.get('reason')}。后续下单会被拒绝。"
    return "停机待命。主网不会从聊天打开。"


def format_improve(payload: dict[str, Any]) -> str:
    steps = payload.get("steps") or []
    if not steps:
        reason = (payload.get("budget") or {}).get("stop_reason") or "no_step"
        return f"递归自我改进本轮没有改动（{reason}）。说明书版本未变，成交不会回滚。"
    lines = [f"递归自我改进（{payload.get('mode')}）一步一改，只动研究说明书："]
    for step in steps:
        kept = "保留" if step.get("kept") else "回滚说明书"
        lines.append(
            f"- {step.get('sleeve_id')} · {step.get('knob')} · v{step.get('from_version')}→v{step.get('to_version')} "
            f"holdout {step.get('holdout_before')}→{step.get('holdout_after')} · {kept}"
        )
    lines.append("回滚的是 harness，不是仓位或订单。")
    return "\n".join(lines)


def format_self_improve_propose(payload: dict[str, Any]) -> str:
    if payload.get("ok") is False:
        return f"当前还不能发起递归自我改进：{payload.get('reason') or '条件未就绪'}。"
    stage = payload.get("stage") or {}
    resources = stage.get("resources") or {}
    requested = payload.get("requested") or []
    labels = "、".join(str(item.get("label") or item.get("id") or "") for item in requested if item)
    gaps = (stage.get("inventory") or {}).get("gaps") or []
    diagnosis = (stage.get("inventory") or {}).get("diagnosis") or {}
    bottleneck = diagnosis.get("bottleneck") or (stage.get("inventory") or {}).get("bottleneck") or {}
    lines = [
        f"已备好递归自我改进方案（{stage.get('id')}），目标：{stage.get('goal')}",
        (
            f"预估资源：最多 {resources.get('max_seconds')} 秒、{resources.get('max_rounds')} 轮、"
            f"约 {resources.get('est_matches') or resources.get('est_research_cycles') or 0} 场赛马"
            f"（目录 {resources.get('est_horses') or 0} 匹）。"
            f"{resources.get('quote_note') or ''}"
        ),
        f"申请权限：{labels or '只读盘点'}。",
    ]
    if bottleneck:
        lines.append(
            f"当前主要瓶颈：{bottleneck.get('label') or bottleneck.get('id') or ''}。"
            f"{bottleneck.get('why') or ''}"
        )
    next_agent = diagnosis.get("next_agent") or (stage.get("inventory") or {}).get("next_agent") or []
    next_human = diagnosis.get("next_human") or (stage.get("inventory") or {}).get("next_human") or []
    if next_agent:
        lines.append("可执行动作：" + "；".join(str(item) for item in next_agent[:3]))
    if next_human:
        lines.append("需要你补充：" + "；".join(str(item) for item in next_human[:3]))
    if gaps:
        lines.append("当前缺口：" + "；".join(str(item) for item in gaps[:3]))
    lines.append("确认范围后说「准许开工」才会开始执行。")
    return "\n".join(lines)


def format_self_improve_briefing(payload: dict[str, Any]) -> str:
    if payload.get("reason") == "no_stage":
        return "还没有待准许的阶段。先说「唤醒递归自我改进」。"
    if payload.get("ok") is False and payload.get("reason"):
        return f"递归自我改进没有跑成：{payload.get('reason')}。"
    stage = payload.get("stage") or {}
    if not stage:
        return "还没有递归自我改进阶段。先说「唤醒递归自我改进」。"
    if stage.get("status") == "proposed":
        requested = [
            {"id": name, "label": name}
            for name in (stage.get("requested_scopes") or [])
        ]
        return format_self_improve_propose({"ok": True, "stage": stage, "requested": requested})
    briefing = payload.get("briefing") or stage.get("briefing") or {}
    if stage.get("status") == "running":
        current = next(
            (
                str(step.get("label") or step.get("id") or "")
                for step in (briefing.get("steps") or [])
                if step.get("status") == "running"
            ),
            "量化工作流",
        )
        return f"递归自我改进正在跑：{current}。不会自己打开主网。"
    met = "达到本阶段预期" if briefing.get("expected_met") else "尚未达到本阶段预期"
    lines = [f"递归自我改进阶段简报（{stage.get('status')}）：{met}。"]
    if briefing.get("continued"):
        read_n = (briefing.get("continuation") or {}).get("read_lessons") or 0
        lines.append(f"同一准许内读了 {read_n} 条教训，又跑了一轮研究。没有另开准许，也没有打开主网。")
    bottleneck = briefing.get("bottleneck") or {}
    if bottleneck:
        lines.append(f"瓶颈：{bottleneck.get('why') or bottleneck.get('label') or bottleneck.get('id')}")
    if briefing.get("did"):
        lines.append("做了：" + "；".join(str(item) for item in briefing["did"]))
    for step in briefing.get("steps") or []:
        label = step.get("label") or step.get("id")
        status = {"done": "完成", "skipped": "跳过", "running": "进行中"}.get(step.get("status"), step.get("status"))
        detail = (
            " ".join(str(item) for item in (step.get("symbols") or [])[:8])
            or " ".join(str(item) for item in (step.get("factors") or [])[:8])
            or step.get("note")
            or step.get("reason")
            or (f"模拟成交 {step.get('fills_delta')} 笔" if step.get("fills_delta") is not None and step.get("id") == "trade" else "")
            or (f"{step.get('n')} 项" if step.get("n") is not None else "")
        )
        lines.append(f"- {label} · {status}{(' · ' + detail) if detail else ''}")
    trade = briefing.get("trade") or {}
    fills = trade.get("fills_delta")
    if fills:
        lines.append(f"模拟成交 {fills} 笔。")
    pnl = briefing.get("pnl") or []
    pnl_txt = " ".join(
        f"{row.get('label') or row.get('sleeve_id')} 权益={row.get('equity')}"
        for row in pnl
        if isinstance(row, dict)
    )
    if pnl_txt:
        lines.append(pnl_txt + "。")
    backtests = briefing.get("backtests") or []
    if backtests:
        bits = []
        for row in backtests:
            name = row.get("asteroid_id") or row.get("symbol") or "回测"
            gate = "赢过" if row.get("passed") else "没赢过"
            ret = row.get("total_return")
            bh = row.get("buy_hold_return")
            ret_txt = f" {ret:+.2%}" if isinstance(ret, (int, float)) else ""
            bh_txt = f" / 买入持有 {bh:+.2%}" if isinstance(bh, (int, float)) else ""
            bits.append(f"{name} {gate}{ret_txt}{bh_txt}")
        yards = {str(row.get("incumbent_label")) for row in backtests if row.get("incumbent_label")}
        yard = yards.pop() if len(yards) == 1 else "现任冠军"
        lines.append(f"对照 {yard}：" + "；".join(bits) + "。")
    harness = briefing.get("harness") or []
    if harness:
        if any(row.get("knob") == "plan_notes" for row in harness):
            lines.append("说明书已写入本阶段经营计划，没有拧 memory_topk。")
        else:
            kept = sum(1 for row in harness if row.get("kept"))
            lines.append(f"说明书保留 {kept}/{len(harness)}。")
    next_bn = briefing.get("next_bottleneck") or {}
    if next_bn.get("why") or next_bn.get("label"):
        lines.append(f"下一阶段：{next_bn.get('why') or next_bn.get('label')}")
    elif briefing.get("next_agent"):
        lines.append("下一阶段 Agent：" + "；".join(str(item) for item in briefing["next_agent"][:3]))
    if briefing.get("next_human"):
        lines.append("需要你补的：" + "；".join(str(item) for item in briefing["next_human"][:3]))
    if briefing.get("memory_written"):
        lines.append("已写入脉冲记忆与阶段教训，下一唤醒会读。")
    lines.append("舆情只进笔记，没有当作晋升证据。")
    gaps = briefing.get("gaps") or []
    if gaps:
        lines.append("缺口：" + "；".join(str(item) for item in gaps))
    lines.append("外环没有打开主网。")
    return "\n".join(lines)


def _yardstick_label(metrics: dict[str, Any]) -> str:
    pack = metrics.get("benchmarks") if isinstance(metrics.get("benchmarks"), dict) else {}
    inc = pack.get("incumbent") if isinstance(pack.get("incumbent"), dict) else {}
    rsi = pack.get("rsi14") if isinstance(pack.get("rsi14"), dict) else {}
    label = inc.get("label") or metrics.get("incumbent_label") or rsi.get("label")
    return str(label or "现任冠军")


def format_backtest(payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
        reason = str(payload.get("reason") or "")
        if reason == "unqualified":
            detail = reason_notes(payload.get("reasons")) or "研究档案不合格"
            return f"回测没有跑成：{detail}。没有改这份已存的K线，也没有补造K线。"
        if reason == "missing":
            return "回测没有跑成：本机没有研究档案（缺盘）。没有编 K 线，这条线先不跑。"
        if reason == "fetch_error":
            return "回测没有跑成：行情通道这次没拉到。没有编 K 线，没有假装已经取到。"
        return f"回测没有跑成：{payload.get('reason') or 'unknown'}。"
    row = payload.get("backtest") or {}
    metrics = row.get("metrics") or row
    symbol = metrics.get("symbol") or "—"
    tf = metrics.get("timeframe") or "1h"
    bars = metrics.get("bar_count")
    tape = {"binance_public": "真K线", "ibkr": "TWS"}.get(str(metrics.get("tape") or ""), "合成盘口")
    first = str(metrics.get("first_ts") or "")[:10]
    last = str(metrics.get("last_ts") or "")[:10]
    days = metrics.get("calendar_days")
    period = f"{first} → {last}" if first and last else ""
    if isinstance(days, (int, float)):
        period = f"{period} · {days:.1f} 天" if period else f"{days:.1f} 天"
    tz = metrics.get("timezone") or "UTC"
    nav = metrics.get("initial_nav")
    nav_txt = f"起始净值 {nav}。" if isinstance(nav, (int, float)) else "起始净值 1。"
    basis = metrics.get("sharpe_basis") or ""
    yard = _yardstick_label(metrics)
    passed = f"对照 {yard}，赢过现在最好的" if row.get("passed") or metrics.get("passed") else f"对照 {yard}，没赢过"
    ret = metrics.get("total_return")
    gross = metrics.get("total_return_gross")
    drag = metrics.get("cost_drag")
    bh = metrics.get("buy_hold_return")
    pack = metrics.get("benchmarks") if isinstance(metrics.get("benchmarks"), dict) else {}
    inc = pack.get("incumbent") if isinstance(pack.get("incumbent"), dict) else {}
    rsi14_pack = pack.get("rsi14") if isinstance(pack.get("rsi14"), dict) else {}
    yard_ret = inc.get("total_return")
    if yard_ret is None:
        yard_ret = rsi14_pack.get("total_return")
    ret_txt = f"这颗净 {ret:+.2%}。" if isinstance(ret, (int, float)) else ""
    if isinstance(gross, (int, float)):
        ret_txt += f"毛 {gross:+.2%}。"
    if isinstance(drag, (int, float)) and drag:
        ret_txt += f"费用拖累 {drag:+.2%}。"
    rsi_txt = f"{yard} {yard_ret:+.2%}。" if isinstance(yard_ret, (int, float)) else ""
    bh_txt = f"买入持有 {bh:+.2%}。" if isinstance(bh, (int, float)) else ""
    excess = metrics.get("excess_sharpe")
    extra = f"超额 Sharpe {excess:.3f}。" if isinstance(excess, (int, float)) else ""
    trades = metrics.get("closed_trades")
    if trades is None:
        trades = metrics.get("trades")
    trade_line = f"成交笔 {trades}。" if trades is not None else ""
    folds = metrics.get("folds")
    wins = metrics.get("fold_wins")
    wf_label = metrics.get("wf_label") or "切片诊断"
    fold_txt = f"{wf_label} {wins}/{folds} 折打赢 {yard}。" if wins is not None and folds else ""
    holdout = metrics.get("holdout_window") or metrics.get("oos_window")
    oos = metrics.get("holdout_first_ts") or metrics.get("oos_first_ts")
    oos_last = metrics.get("holdout_last_ts") or metrics.get("oos_last_ts")
    hold_label = metrics.get("holdout_label") or "时段留出"
    if holdout:
        oos_txt = f"{hold_label} {holdout}。"
    else:
        oos_txt = f"{hold_label} {str(oos)[:10]} → {str(oos_last)[:10]}。" if oos and oos_last else ""
    reasons = row.get("reasons") or []
    why = _shown_reason(",".join(str(item) for item in reasons[:4]))
    note = f" 原因：{why}。" if why else ""
    head = f"{symbol} · {tf}"
    if bars:
        head += f" · {bars} 根"
    head += f" · {tape} · {tz}"
    win = metrics.get("window_label")
    if win:
        head += f" · 区间 {win}"
    if period:
        head += f" · {period}"
    if basis:
        head += f" · Sharpe {basis}"
    style = {"aggressive": "激进", "conservative": "保守"}.get(str(metrics.get("style") or row.get("style") or ""), "")
    if style:
        head += f" · {style}"
    sl = metrics.get("stop_loss_pct")
    tp = metrics.get("take_profit_pct")
    if isinstance(sl, (int, float)) and isinstance(tp, (int, float)):
        head += f" · 止损 {sl:.1%} / 止盈 {tp:.1%}"
    legs = metrics.get("factor_legs") or row.get("factor_legs") or []
    leg_txt = ""
    if isinstance(legs, list) and legs:
        bits = []
        for leg in legs[:8]:
            if not isinstance(leg, dict):
                continue
            name = leg.get("name") or leg.get("factor_id") or "因子"
            formula = leg.get("rule") or ""
            sharpe = leg.get("sharpe")
            ret_leg = leg.get("total_return")
            piece = str(name)
            if formula:
                piece += f" {formula}"
            if isinstance(sharpe, (int, float)):
                piece += f" Sharpe {sharpe:.3f}"
            if isinstance(ret_leg, (int, float)):
                piece += f" {ret_leg:+.2%}"
            bits.append(piece)
        if bits:
            leg_txt = "因子：" + "；".join(bits) + "。"
    tape_name = str(metrics.get("tape") or "")
    gap_txt = ""
    if tape_name not in {"binance_public", "ibkr"}:
        gap_txt = "缺口：这是合成盘口，不是真K线。没有补造K线来冒充实盘。这次对照不能当成实盘证据。"
    honesty = payload.get("honesty") or metrics.get("honesty") or {}
    honesty_gaps = [str(item) for item in (honesty.get("gaps") or []) if item]
    if honesty_gaps:
        gap_txt += "诚实清单：" + "；".join(honesty_gaps[:6])
    return (
        f"回测结束，没有记模拟成交。{head}。{nav_txt}{passed}。{ret_txt}{rsi_txt}{bh_txt}现金 0%。{extra}{trade_line}{fold_txt}{oos_txt}{leg_txt}{note}"
        "回测按信号后下一根收盘成交。模拟实盘走第二沙箱：信号后下一根开盘，含滑点与佣金。第一沙箱只拉行情。不打开主网。"
        f"{gap_txt}"
    )


def _tape_source_zh(tape: str | None) -> str:
    raw = str(tape or "").strip()
    if raw in _TAPE_ZH:
        return _TAPE_ZH[raw]
    if raw.endswith("_stored"):
        return "已存真K线"
    if raw in {"binance_public", "ibkr"}:
        return _TAPE_ZH.get(raw, "真K线")
    return "合成" if raw == "synthetic" else (raw or "合成")


def format_research_tape(payload: dict[str, Any]) -> str:
    """§12b/c research-archive diagnosis. Protocol keys stay internal."""

    if payload.get("reason") == "empty_query":
        return "要查研究档案，请先说出标的代码或资产线，比如「SPY 档案合格吗」。"
    symbol = str(payload.get("symbol") or "").strip() or "—"
    sleeve = _sleeve_zh(str(payload.get("sleeve_id") or ""))
    state = str(payload.get("state") or payload.get("reason") or "")
    if state in {"missing", "no_local_tape"}:
        return f"「{symbol}」{sleeve}：本机没有研究档案（缺盘），这条线先不跑。"
    if state == "unqualified":
        why = reason_notes(payload.get("reasons")) or "研究档案不合格"
        return f"「{symbol}」{sleeve}：研究档案不合格，不上送对照。原因：{why}。"
    if state == "ok":
        n = int(payload.get("n") or len(payload.get("bars") or []) or 0)
        as_of = str(payload.get("as_of") or "")[:19] or "—"
        source = _tape_source_zh(str(payload.get("tape") or ""))
        line = f"「{symbol}」{sleeve}：研究档案合格，共 {n} 根，截至 {as_of}（{source}）。"
        if source == "已存真K线" or str(payload.get("tape") or "").endswith("_stored"):
            line += "当前用的是本机已存历史数据，已过时。"
        return line
    if state == "fetch_error":
        return f"「{symbol}」{sleeve}：行情通道这次没拉到。"
    return f"「{symbol}」{sleeve}：研究档案状态暂未明。"


def format_tape_extend(payload: dict[str, Any]) -> str:
    """§12e extend result copy. Does not recite protocol keys."""

    reason = str(payload.get("reason") or "")
    sleeve_id = str(payload.get("sleeve_id") or "")
    sleeve = _sleeve_zh(sleeve_id) if sleeve_id else ""
    skipped = payload.get("skipped_by_reason") if isinstance(payload.get("skipped_by_reason"), dict) else {}
    extended_n = int(payload.get("extended_n") or 0)
    failed_n = int(payload.get("failed_n") or 0)
    skipped_n = int(payload.get("skipped_n") or 0)
    as_of = str(payload.get("as_of") or "")[:19]
    looks_batch = (
        sleeve_id == "us_equity"
        or "web_used_n" in payload
        or (
            "extended_n" in payload
            and "skipped_n" in payload
            and not payload.get("symbol")
            and sleeve_id not in {"us_future", "crypto_spot"}
        )
    )
    if reason == "unqualified":
        symbol = str(payload.get("symbol") or "—")
        why = reason_notes(payload.get("reasons")) or "研究档案不合格"
        line_sleeve = sleeve or "资产线"
        return f"「{symbol}」{line_sleeve}：研究档案不合格，不上送对照。原因：{why}。"
    if looks_batch:
        failed = [str(row.get("symbol") or "") for row in (payload.get("failed") or []) if isinstance(row, dict) and row.get("symbol")]
        named = "、".join(failed[:3])
        extra_fail = f" 等 {len(failed)} 只" if len(failed) > 3 else ""
        fail_bit = f"失败标的包括 {named}{extra_fail}。" if named else ""
        if reason == "tws_unavailable":
            return "美股 / 美股期货续线需要打开 TWS，当前通道未通。"
        if reason == "missing_data_dir":
            return "本机数据目录还没接上，暂时无法续写。"
        if reason in {"tws_interrupted", "extend_failed", "extend_incomplete"} and extended_n == 0 and failed_n:
            err = ""
            first = next((row for row in (payload.get("failed") or []) if isinstance(row, dict)), None)
            if first and first.get("error"):
                err = f"：{str(first.get('error'))[:80]}"
            if reason == "extend_incomplete":
                needed = str(payload.get("needed_through") or "")
                return f"美股续写未达目标日期 {needed}，缺口已记下。"
            return f"美股续写失败{err}，缺口已记下。"
        return f"美股日线：续上 {extended_n} 只，失败 {failed_n} 只，跳过 {skipped_n} 只。{fail_bit}"
    label = sleeve or "资产线"
    if extended_n > 0 and reason in {"ok", ""}:
        appended = 0
        for row in payload.get("extended") or []:
            if isinstance(row, dict):
                appended += int(row.get("appended") or 0)
                if not sleeve_id and str(row.get("symbol") or "").upper() == "MES":
                    label = _sleeve_zh("us_future")
                elif not sleeve_id and "BTC" in str(row.get("symbol") or "").upper():
                    label = _sleeve_zh("crypto_spot")
        n = appended or extended_n
        return f"{label} 续上了：追加 {n} 根，续到 {as_of or '—'}（仅补充历史行情，没有开主网）。"
    if reason == "up_to_date" or (reason in {"ok", ""} and extended_n == 0 and int(skipped.get("up_to_date") or 0) > 0):
        return f"{label} 已经续到最新已完成周期，不用再拉。"
    if reason == "no_local_tape":
        return f"{label} 本机没有可续的研究档案（缺盘），须先有一段已存真 K 线才能往后追加。"
    if reason == "tws_unavailable":
        return "美股 / 美股期货续线需要打开 TWS，当前通道未通。"
    if reason == "binance_unavailable":
        return "币安小时线通道未通；本机若有已存历史数据仍可参考（已过时），没有存盘则暂不运行。"
    if reason == "extend_failed":
        err = ""
        first = next((row for row in (payload.get("failed") or []) if isinstance(row, dict)), None)
        if first and first.get("error"):
            err = f"：{str(first.get('error'))[:80]}"
        elif payload.get("error"):
            err = f"：{str(payload.get('error'))[:80]}"
        return f"{label} 续写失败{err}，缺口已记下。"
    if reason == "extend_incomplete":
        needed = str(payload.get("needed_through") or "")
        return f"{label} 续写未达目标日期 {needed}，缺口已记下。"
    if reason == "research_archive_protected":
        return "研究档案受保护，这次追加未写入。"
    if reason == "mes_must_not_splice":
        return "MES 必须保持纯 MES 序列，不能和 ES 拼接，本次未续。"
    if reason == "missing_data_dir":
        return "本机数据目录还没接上，暂时无法续写。"
    return f"{label} 续写未完成，缺口已记下。"


def format_archive(payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
        reason = payload.get("reason") or "empty"
        if reason == "empty_query":
            return "要检索档案，先对准一颗小行星，或说出失败原因、走步包编号。"
        if reason == "unknown_asteroid":
            return "没有这颗小行星。先打开总览，再对准一颗。"
        if reason == "unknown_backtest":
            return "没有这个走步包。"
        return f"档案没有查到：{reason}。"
    failures = payload.get("failures") or []
    walks = payload.get("walks") or []
    runs = payload.get("runs") or []
    notes = payload.get("notes") or []
    coaching = payload.get("coaching") or []
    sessions = payload.get("sessions") or []
    if not any((failures, walks, runs, notes, coaching, sessions)):
        return "档案里没有对上的失败、走步包、调教或会话。"
    lines = ["研究档案（卡片，不含走步整包）："]
    for row in notes[:2]:
        action = row.get("next_action") or "—"
        lines.append(f"- 笔记 {row.get('asteroid_id')} 下一步 {action}")
    for row in failures[:6]:
        why = row.get("why") or "；".join(row.get("reasons_zh") or []) or row.get("reason") or "—"
        title = row.get("title") or row.get("factor_id") or "失败"
        lines.append(f"- 失败 {title}：{why}")
    for row in walks[:4]:
        why = "；".join(row.get("reasons_zh") or []) or ("赢过" if row.get("passed") else "没赢过")
        sharpe = row.get("sharpe")
        sharpe_txt = f" Sharpe {sharpe:.3f}" if isinstance(sharpe, (int, float)) else ""
        lines.append(f"- 走步 {row.get('id')} {row.get('asteroid_id')}{sharpe_txt}：{why}")
    for row in runs[:4]:
        lines.append(
            f"- 研究 {row.get('id')} 入选模拟盘 {row.get('paper')} / 拒绝 {row.get('rejected')}"
        )
    for row in coaching[:4]:
        lines.append(f"- 调教 {row.get('kind_zh') or row.get('kind')} {row.get('status_zh') or row.get('status')}：{row.get('body')}")
    for row in sessions[:4]:
        lines.append(f"- 会话 {row.get('title') or row.get('id')}")
    return "\n".join(lines)


def format_knowledge(payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
        return "没有这条资产线的知识卡片。目录里是 crypto_spot、us_equity、us_future。"
    card = payload.get("card")
    if not card:
        return render_catalog(payload.get("catalog") or [])
    return render_sleeve_card(card)


def format_memories(payload: dict[str, Any]) -> str:
    rows = payload.get("memories") or []
    coaching = payload.get("coaching") or []
    if payload.get("memory"):
        item = payload["memory"]
        extra = ""
        if payload.get("coaching") and isinstance(payload["coaching"], dict):
            extra = " 并写下一条待钉住的调教。"
        return f"已记住：{item.get('title') or item.get('body')}{extra}"
    if payload.get("ok") and payload.get("memory_id") is not None and not rows:
        return "这条记忆已忘掉。"
    if payload.get("coaching") and isinstance(payload.get("coaching"), dict) and payload.get("ok"):
        row = payload["coaching"]
        status = row.get("status_zh") or row.get("status") or "待钉住"
        return f"调教已{status}：{row.get('body')}"
    if not rows and not coaching:
        return "还没有长期记忆。纠正过程时我会提议调教，不必等「记住」。"
    lines = []
    if coaching and isinstance(coaching, list):
        lines.append(f"调教 {len(coaching)} 条：")
        lines.extend(
            f"- {row.get('id')} [{row.get('kind_zh') or row.get('kind')}] {row.get('status_zh') or row.get('status')} {row.get('body')}"
            for row in coaching[:12]
        )
    if rows:
        lines.append(f"长期记忆 {len(rows)} 条：")
        lines.extend(f"- {row.get('id')} {row.get('title')}: {row.get('body')}" for row in rows[:12])
    return "\n".join(lines)


def format_harness(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "还没有研究 harness 快照。"
    lines = ["研究 harness 快照（不是成交回放）："]
    for row in rows:
        current = row.get("current") or {}
        lines.append(
            f"- {current.get('sleeve_id')} v{current.get('version')} "
            f"记忆 top-k={current.get('memory_topk')} 每轮假设={current.get('max_hypotheses')} "
            f"holdout={current.get('last_holdout')}"
        )
    return "\n".join(lines)
