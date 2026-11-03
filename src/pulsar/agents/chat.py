from __future__ import annotations

from typing import Any

from pulsar.ports.decision import DecisionPort, DecisionRequest, Question


ROUTE_THOUGHT_ZH = {
    "overview": "这句话像在问总览，先看账本、停机和晋升。",
    "list_factors": "这句话在问因子榜，按资产线看晋升状态。",
    "list_asteroids": "这句话在问小行星目录。",
    "why_not_promoted": "这句话在问为什么没过门，只读拒绝原因。",
    "read_asteroid": "这句话对准一颗小行星：假设、证据、下一步。",
    "queue_grokbot": "这句话要把研究排进 Grok Bot 队列，不跑主网。",
    "start_research": "这句话要开一轮本机 RSI 研究循环。",
    "risk_status": "这句话在问风控：停机有没有触发。",
    "kill": "这句话在要求停机。",
    "paper_trade": "聊天里没有下单席，过门后才记模拟成交。",
    "start_improve": "这句话要动递归自我改进，只改研究说明书。",
    "propose_self_improve": "这句话要唤醒递归自我改进：先报备资源与权限，未准许不开工。",
    "grant_self_improve": "这句话是准许开工。门禁仍在：不停机、不改限额、不挪用资金、不私自开主网。",
    "self_improve_briefing": "这句话在读递归自我改进的阶段简报。",
    "harness_status": "这句话在读研究说明书快照。",
    "backtest_asteroid": "这句话要回测一颗小行星，对照 RSI(14)，不下成交。",
    "remember": "这句话要把偏好写进长期记忆。",
    "recall": "这句话在读长期记忆。",
}

CHAT_TOOLS = {
    "overview": "Show accounts, risk, and promotion board",
    "list_factors": "List factors and promotion state",
    "list_asteroids": "List named strategy packs (小行星)",
    "why_not_promoted": "Explain a rejected factor",
    "read_asteroid": "Read one pinned asteroid: rejection, whether the hypothesis still holds, and the next step",
    "queue_grokbot": "Queue research or improve for a Grok Bot worker. Does not send live keys.",
    "start_research": "Run an RSI-family research cycle",
    "risk_status": "Show kill switch and books",
    "kill": "Trip the kill switch",
    "paper_trade": "Place a tiny paper order for a promoted factor",
    "start_improve": "Run one Recursive Self-Improvement step on the research harness",
    "propose_self_improve": "Wake Recursive Self-Improvement: inventory, resource quote, one-shot permission request. Does not start until granted.",
    "grant_self_improve": "Grant a proposed Recursive Self-Improvement stage and run it. Cannot disable kill, raise limits, divert funds, or enable live.",
    "self_improve_briefing": "Show the latest Recursive Self-Improvement stage briefing",
    "harness_status": "Show research-harness snapshots (not fills)",
    "backtest_asteroid": "Walk-forward backtest one asteroid vs RSI(14). No fills.",
    "remember": "Write a long-term pulse memory",
    "recall": "List long-term pulse memories",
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
        "Pulsar 默认模拟实盘。大模型不会下主网单。",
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
    board = payload.get("board") or []
    paper = [b for b in board if b.get("state") == "paper"]
    rejected = [b for b in board if b.get("state") == "rejected"]
    lines.append(f"晋升到模拟实盘 {len(paper)} 条；拒绝 {len(rejected)} 条（键是因子 × 资产线）。")
    asteroids = payload.get("asteroids") or []
    if asteroids:
        live = [a for a in asteroids if a.get("state") == "paper"]
        lines.append(f"小行星 {len(asteroids)} 颗（策略包）；其中模拟实盘 {len(live)} 颗。")
    return "\n".join(lines)


def format_research(result: dict[str, Any]) -> str:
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
    return (
        f"研究循环结束。{target}模拟实盘 {len(paper)} 条，拒绝 {len(rejected)} 条，"
        f"本轮按信号记模拟成交 {len(fills)} 笔。仓位没变不加仓。晋升键是因子 × 资产线。"
        f"{brain}{extra}"
    )


def format_grokbot(payload: dict[str, Any]) -> str:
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
    if not rows:
        return "还没有小行星。打开总览会种下 RSI 族策略包。"
    paper = [row for row in rows if row.get("state") == "paper"]
    lines = [f"小行星 {len(rows)} 颗。一套策略 = 一个假设 × 一条资产线。模拟实盘 {len(paper)} 颗："]
    show = paper or rows
    lines.extend(
        f"- {row.get('name')} [{STATE_ZH.get(row.get('state'), row.get('state'))}] {row.get('id')}"
        for row in show[:12]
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
    reason = (promo or {}).get("reason") or ""
    label = STATE_ZH.get(state, state)
    hypothesis = ast.get("hypothesis") or (mining or {}).get("thesis") or "还没写下假设"
    if state == "paper":
        status = f"状态：已过门，{label}。{reason}".strip()
    elif state == "rejected":
        status = f"状态：拒绝，没过门。{reason or 'gates_failed'}".strip()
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


def format_asteroid_why(ast: dict[str, Any], promo: dict[str, Any] | None) -> str:
    name = ast.get("name") or ast.get("id") or "小行星"
    sleeve = ast.get("sleeve_id") or (promo or {}).get("sleeve_id") or ""
    factor = ast.get("factor_id") or (promo or {}).get("factor_id") or ""
    state = (promo or {}).get("state") or "hypothesis"
    reason = (promo or {}).get("reason") or ""
    label = STATE_ZH.get(state, state)
    if state == "paper":
        return f"小行星「{name}」已过门，在 {sleeve} 上是模拟实盘。{reason}".strip()
    if state == "candidate":
        return f"小行星「{name}」是 RSI(14) 基线对照，标成候选，不当发现。{reason}".strip()
    if state == "rejected":
        return f"小行星「{name}」未晋升（{factor} × {sleeve}）：{reason or 'gates_failed'}"
    return f"小行星「{name}」还在假设，尚未挖掘。"


def format_rejections(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "还没有被拒绝的因子 × 资产线。先开始研究。"
    lines = ["未晋升（因子 × 资产线）："]
    lines.extend(
        f"- {row.get('factor_id')} / {row.get('sleeve_id')}：{row.get('reason')}" for row in rows[:12]
    )
    return "\n".join(lines)


def format_board(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "还没有晋升榜。先开始研究。"
    return "\n".join(
        f"- {row.get('factor_id')} / {row.get('sleeve_id')} [{STATE_ZH.get(row.get('state'), row.get('state'))}] {row.get('reason')}"
        for row in rows
    )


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
        return f"还不能唤醒递归自我改进：{payload.get('reason') or 'unknown'}。"
    stage = payload.get("stage") or {}
    resources = stage.get("resources") or {}
    requested = payload.get("requested") or []
    labels = "、".join(str(item.get("label") or item.get("id") or "") for item in requested if item)
    gaps = (stage.get("inventory") or {}).get("gaps") or []
    diagnosis = (stage.get("inventory") or {}).get("diagnosis") or {}
    bottleneck = diagnosis.get("bottleneck") or (stage.get("inventory") or {}).get("bottleneck") or {}
    lines = [
        f"已报备递归自我改进阶段 {stage.get('id')}（{stage.get('mode')}）。目标：{stage.get('goal')}",
        (
            f"资源：最多 {resources.get('max_seconds')} 秒、{resources.get('max_rounds')} 轮、"
            f"{resources.get('max_tokens')} token。"
        ),
        f"请求权限：{labels or '无'}。",
        "永不赋予：改停机门、改限额、挪用真实资金、外环私自打开主网。",
    ]
    if bottleneck:
        lines.append(
            f"本阶段瓶颈：{bottleneck.get('label') or bottleneck.get('id') or ''}。"
            f"{bottleneck.get('why') or ''}"
        )
    next_agent = diagnosis.get("next_agent") or (stage.get("inventory") or {}).get("next_agent") or []
    next_human = diagnosis.get("next_human") or (stage.get("inventory") or {}).get("next_human") or []
    if next_agent:
        lines.append("Agent 下一步：" + "；".join(str(item) for item in next_agent[:3]))
    if next_human:
        lines.append("需要你补的：" + "；".join(str(item) for item in next_human[:3]))
    if gaps:
        lines.append("缺口：" + "；".join(str(item) for item in gaps))
    lines.append("说「准许开工」后才会按这个计划动手。本阶段不会自己打开主网。")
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
            gate = "过门" if row.get("passed") else "未过门"
            ret = row.get("total_return")
            bh = row.get("buy_hold_return")
            ret_txt = f" {ret:+.2%}" if isinstance(ret, (int, float)) else ""
            bh_txt = f" / 买入持有 {bh:+.2%}" if isinstance(bh, (int, float)) else ""
            bits.append(f"{name} {gate}{ret_txt}{bh_txt}")
        lines.append("对照 RSI(14)：" + "；".join(bits) + "。")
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
    gaps = briefing.get("gaps") or []
    if gaps:
        lines.append("缺口：" + "；".join(str(item) for item in gaps))
    lines.append("外环没有打开主网。")
    return "\n".join(lines)


def format_backtest(payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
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
    passed = "对照 RSI(14) 过门" if row.get("passed") or metrics.get("passed") else "对照 RSI(14) 未过门"
    ret = metrics.get("total_return")
    gross = metrics.get("total_return_gross")
    drag = metrics.get("cost_drag")
    bh = metrics.get("buy_hold_return")
    rsi14 = ((metrics.get("benchmarks") or {}).get("rsi14") or {}).get("total_return")
    ret_txt = f"这颗净 {ret:+.2%}。" if isinstance(ret, (int, float)) else ""
    if isinstance(gross, (int, float)):
        ret_txt += f"毛 {gross:+.2%}。"
    if isinstance(drag, (int, float)) and drag:
        ret_txt += f"费用拖累 {drag:+.2%}。"
    rsi_txt = f"RSI(14) {rsi14:+.2%}。" if isinstance(rsi14, (int, float)) else ""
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
    fold_txt = f"{wf_label} {wins}/{folds} 折打赢 RSI(14)。" if wins is not None and folds else ""
    holdout = metrics.get("holdout_window") or metrics.get("oos_window")
    oos = metrics.get("holdout_first_ts") or metrics.get("oos_first_ts")
    oos_last = metrics.get("holdout_last_ts") or metrics.get("oos_last_ts")
    hold_label = metrics.get("holdout_label") or "时段留出"
    if holdout:
        oos_txt = f"{hold_label} {holdout}。"
    else:
        oos_txt = f"{hold_label} {str(oos)[:10]} → {str(oos_last)[:10]}。" if oos and oos_last else ""
    reasons = row.get("reasons") or []
    why = "；".join(str(item) for item in reasons[:4])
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
    return (
        f"回测结束，没有记模拟成交。{head}。{nav_txt}{passed}。{ret_txt}{rsi_txt}{bh_txt}现金 0%。{extra}{trade_line}{fold_txt}{oos_txt}{leg_txt}{note}"
        "回测按信号后下一根收盘成交，纸面用当根最新收盘。这是小行星自己的走步，不打开主网。"
    )


def format_memories(payload: dict[str, Any]) -> str:
    rows = payload.get("memories") or []
    if payload.get("memory"):
        item = payload["memory"]
        return f"已记住：{item.get('title') or item.get('body')}"
    if payload.get("ok") and payload.get("memory_id") is not None and not rows:
        return "这条记忆已忘掉。"
    if not rows:
        return "还没有长期记忆。直接说「记住：……」即可。"
    lines = [f"长期记忆 {len(rows)} 条："]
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
