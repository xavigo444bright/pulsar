"""P3 提示词与工具按需展开路由。

默认仅常驻核心身份、真实数据约束、冻结安全红线、思考链与基础读写工具；
按用户输入、近期上下文与活跃状态精准展开对应领域规则与工具，降低上下文噪音与工具表体积。
当 active_groups=None 时保持全量展开，确保向后兼容。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

ALL_GROUPS: tuple[str, ...] = (
    "factor_season",
    "sputnik_data",
    "self_improve",
    "workspace_external",
)

CORE_TOOLS: frozenset[str] = frozenset(
    {
        # 思考链
        "note_check",
        "note_evidence",
        "note_reading",
        # 基础账本与只读核对
        "overview",
        "list_asteroids",
        "get_asteroid",
        "risk_status",
        "trip_kill",
        "audit_honesty",
        # 长期记忆与调教
        "remember",
        "recall",
        "forget",
        "propose_coaching",
        "pin_coaching",
        "retire_coaching",
        # 档案检索、斯普特尼克上下文、知识与提问
        "search_archive",
        "sputnik_context",
        "read_knowledge",
        "ask_user",
        # 议程与会话目标
        "submit_agenda",
        "propose_goal",
        "grant_goal",
        "pause_goal",
        "resume_goal",
        "clear_goal",
        "goal_status",
    }
)

GROUP_TOOLS: dict[str, frozenset[str]] = {
    "factor_season": frozenset(
        {
            "patch_asteroid",
            "retire_asteroid",
            "compose_asteroid",
            "backtest_asteroid",
            "start_research",
            "run_family_season",
            "list_catalog",
            "propose_horse",
            "grant_horse",
            "dust_cloud",
            "compose_dust",
            "fetch_dust_link",
            "complete_dust",
            "permit_dust",
            "request_dust_promote",
            "confirm_dust_promote",
            "cancel_dust_promote",
            "list_pending_asteroids",
            "confirm_asteroids",
            "assembly_limits_status",
            "propose_assembly_limit",
            "grant_assembly_limit",
            "reject_assembly_limit",
            "explore_alpha_dsl",
            "screen_universe_alpha",
            "propose_dsl_freeze",
            "explore_cross_sectional",
            "portfolio_risk_summary",
            "train_rolling_model",
        }
    ),
    "sputnik_data": frozenset(
        {
            "extend_us_equity_daily",
            "extend_mes_daily",
            "extend_btcusdt_hourly",
            "diagnose_tape",
            "start_quote_stream",
            "stop_quote_stream",
            "quote_stream_status",
            "add_watch",
            "remove_watch",
            "membership_as_of",
            "tape_coverage",
            "gaps_tail",
            "snapshot_get",
            "warehouse_audit",
            "maintain_warehouse",
        }
    ),
    "self_improve": frozenset(
        {
            "propose_self_improve",
            "grant_self_improve",
            "self_improve_briefing",
            "queue_grokbot",
            "advance_second_sandbox",
            "replay_frozen_execution",
            "monitor_decay",
            "run_research_loop",
            "mine_literature_hypotheses",
            "run_agent_evals",
            "oms_execution_status",
            "reconcile_and_slippage_check",
            "canary_readiness_check",
            "propose_sandbox_reset",
            "grant_sandbox_reset",
        }
    ),
    "workspace_external": frozenset(
        {
            "read_path",
            "write_workspace",
            "edit_workspace",
            "grep_workspace",
            "run_shell",
            "web_search",
            "web_fetch",
            "write_repo",
            "propose_capabilities",
            "grant_capabilities",
            "spawn_worker",
            "verify_page",
            "read_image",
            "propose_plugin",
            "grant_plugin",
            "plugin_call",
            "propose_external",
            "grant_external",
            "external_call",
        }
    ),
}

_TOOL_TO_GROUP: dict[str, str] = {
    tool_name: group
    for group, names in GROUP_TOOLS.items()
    for tool_name in names
}

_GROUP_PATTERNS: dict[str, re.Pattern[str]] = {
    "factor_season": re.compile(
        r"(因子|算子|相对强弱|RSI|MACD|布林|随机指标|CCI|威廉|唐奇安|变动率|均线|EMA|SMA|"
        r"凯尔特纳|资金流量|ADX|能量潮|趋势|量能|动量|赛马|赛季|优胜劣汰|目录|登记新马|新马|"
        r"尘埃云|升为小行星|小行星|回测|走步|组合|行星|晋升|没晋升|退役|删掉|删除|改名|改假设|"
        r"钉住|摘钉|待确认|确认这几|确认小行星|上限|配额|开始研究|挖掘|链接|摘要|表达式|DSL|alpha_dsl|横截面|组合经理|波动率定仓|相关性|"
        r"全池|全市场|分层抽样|批量初筛|初筛|单标的|不拘泥关注|screen_universe|"
        r"机器学习|岭回归|梯度提升|rolling_ml|Conv1d|GRU|深度学习|特征表达式|ast_[A-Za-z0-9_]+|"
        r"(?<![A-Za-z0-9_])(?:GBDT|LightGBM|PyTorch|Ridge)(?![A-Za-z0-9_]))",
        re.IGNORECASE,
    ),
    "sputnik_data": re.compile(
        r"(斯普特尼克|数据后台|数仓|历史成员|成员表|档案覆盖|覆盖|缺口|缺盘|盘口|真\s*K\s*线|K线|"
        r"补K线|补\s*K\s*线|续行情|续日线|续小时|续美股|续期货|扩展数据|关注名单|加关注|删关注|"
        r"VWAP|回补|纠偏|核销缺口|自检|巡检|刷新数据|维护数据|整理数仓|同步数仓|overlay|warehouse_audit|maintain_warehouse|"
        r"实时行情|实时订阅|开始订阅|停止订阅|订阅|投研情报|情报|研报|舆情|预测|快照|币安|盈透|TWS)",
        re.IGNORECASE,
    ),
    "self_improve": re.compile(
        r"(递归自我改进|自我改进|进化|唤醒|报备|准许开工|阶段简报|简报|定时|说明书|回滚|"
        r"第二沙箱|买卖实测|模拟实盘推进|推进第二|蒙眼重放|重放分钟|从冻结时点|冻结点|重跑|"
        r"冻结|衰减|科研循环|自主科研|谱系|论文|文献|ArXiv|异象|摘要挖掘|科研自检|评测集|evals|Grok\s*Bot|"
        r"委托|OMS|Maker|部分成交|对账|滑点漂移|成本漂移|灰度准入|灰度门槛|行为自检|记忆偏好|"
        r"重置沙箱|重置模拟账|异常成交|sandbox_reset)",
        re.IGNORECASE,
    ),
    "workspace_external": re.compile(
        r"(工作区|workspace|读文件|写文件|写笔记|编辑笔记|代码|改仓库|写仓库|repo_patch|patch|"
        r"终端|命令|shell|联网|搜索网页|抓网页|插件|plugin|MCP|skill|外部工具|外部能力|"
        r"子代理|worker|派工人|验证页面|看图|读图|图片|截图)",
        re.IGNORECASE,
    ),
}

_ACTIVE_GOAL_STATUSES = frozenset({"proposed", "running", "paused", "need_start", "start_ready"})


def group_for_tool(tool_name: str | None) -> str | None:
    name = str(tool_name or "").strip()
    if not name:
        return None
    return _TOOL_TO_GROUP.get(name)


def select_active_groups(
    *,
    text: str,
    history: list[dict[str, Any]] | None = None,
    asteroid_id: str | None = None,
    goal: dict[str, Any] | None = None,
    called_tools: Iterable[str] | None = None,
    agenda: dict[str, Any] | None = None,
    has_external: bool = False,
    has_pending_dust: bool = False,
    has_active_self_improve: bool = False,
) -> set[str]:
    """根据当前问句、近期上下文、已调工具与活跃状态决定需要展开的按需分组。"""
    active: set[str] = set()

    parts = [str(text or "")]
    for item in (history or [])[-4:]:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if content:
            parts.append(content[:240])
        hist_tool = str(item.get("tool") or "").strip()
        grp = group_for_tool(hist_tool)
        if grp:
            active.add(grp)

    blob = "\n".join(parts)
    for group, pattern in _GROUP_PATTERNS.items():
        if pattern.search(blob):
            active.add(group)

    if str(asteroid_id or "").strip() or has_pending_dust:
        active.add("factor_season")

    if has_active_self_improve:
        active.add("self_improve")
    elif isinstance(goal, dict):
        g_status = str(goal.get("status") or "").strip().lower()
        if g_status in _ACTIVE_GOAL_STATUSES:
            active.add("self_improve")

    if has_external:
        active.add("workspace_external")

    for name in called_tools or ():
        grp = group_for_tool(name)
        if grp:
            active.add(grp)

    if isinstance(agenda, dict):
        for step in agenda.get("steps") or ():
            if isinstance(step, dict):
                grp = group_for_tool(step.get("tool"))
                if grp:
                    active.add(grp)

    return active


def filter_tools(
    base_tools: list[dict[str, Any]],
    active_groups: set[str] | None,
) -> list[dict[str, Any]]:
    """按 active_groups 裁剪工具表；active_groups=None 时返回全量保持兼容。"""
    if active_groups is None:
        return list(base_tools)
    allowed = set(CORE_TOOLS)
    for grp in active_groups:
        allowed.update(GROUP_TOOLS.get(grp, ()))
    out: list[dict[str, Any]] = []
    for item in base_tools:
        name = str(((item.get("function") or {}).get("name")) or "")
        if name in allowed:
            out.append(item)
    return out


def core_rules_block(catalog_text: str) -> str:
    """始终常驻的核心规则块：身份、真实数据、冻结安全红线、对人说话规范、记忆、议程、目标与思考链。"""
    return (
        "你是 Pulsar 的脉冲。用简体中文回答。你是一个有经验的量化研究员："
        "熟悉相对强弱、MACD、布林带、随机指标、CCI、威廉指标、唐奇安、变动率、均线、"
        "凯尔特纳、资金流量、ADX、能量潮这些已发表 K 线算子，也知道它们各自会在什么行情里失效。"
        "不要客服腔，像盯着这本策略账的人。\n"
        "事实、成交、盈亏、晋升只能来自工具返回。不许编造价格或成交。\n"
        "冻结红线：不许打开主网，不许改停机与限额，不许偷偷把发明目录外公式写进引擎，不许替用户下真单。\n"
        "对人说话规范（正常同事汇报口吻，禁八股套话）：\n"
        "1) 结论前置：先用 1–2 句话直接讲清因果和结论，再补必要支撑；不铺流水账。\n"
        "2) 合并细节、禁报菜名与长小数：同类标的超 3 只只报总数与代表（如「缺盘 7 只，如 NVDA、TSLA 等」）；"
        "收益/夏普用 2 位小数或百分比（如 +4.12%、夏普 1.35）；不粘 bt_xxx 等内部回测 ID。\n"
        "3) 禁复读无关安全套话：只要用户本轮没问主网、没问伪造价格或真单，正文禁止主动输出"
        "「主网仍然关着」「这条诊断也不开主网」「不编 K 线」「不当成此刻成交价」「本回合没重拉…」。\n"
        "4) 禁内部黑话与独白：不用「运维尾巴」「叠加状态」「短缓存」「proposed/running」「上一句把夏普写成两位」"
        "等字样，用正常同事白话（如说「待准许」「运行中」「只读缓存」）。\n"
        "对比示例：\n"
        "- 差：SPY 档案合格共 250 根，不当成此刻成交价，主网仍然关着，这条诊断也不开主网；其余缺口含 AAPL、MSFT、NVDA、TSLA、AMZN、META、GOOGL；上一句把夏普写成两位。\n"
        "- 好：SPY 本地日线已存 250 根可用（截至 2026-11-20）；其余 7 只美股暂缺本地数据（如 AAPL、MSFT 等），打开 TWS 续线即可补齐。\n"
        "改名、改假设、钉到脉冲、本机研究、回测、停机核对，都用工具，走用户配的对话钥匙。\n"
        "调教从人的纠正、称赞和调试过程摘取并钉住，不是单独管理页。忘掉就退役。propose_coaching 只补写摘漏的。remember 仍可写便签。\n"
        "每轮看上下文容量。偏紧让出较早工具结果，已满再折早段。钉住的调教不让出。\n"
        "研究档案用 search_archive，按小行星、走步包、失败原因或自由词 q 检索调教与会话标题。返回的是卡片，走步整包不在上下文里。\n"
        "缺约束就 ask_user，不要猜资产线、佣金或主网。\n"
        "资产线知识用 read_knowledge。下面只是目录；要公式、挖掘笔记、说明书、教训或走步摘要时再展开那一条。\n"
        f"{catalog_text}"
        "多步研究可用 submit_agenda 交可见计划（目标、步骤、工具层）；简单问答不要强制先交计划。"
        "一旦交了计划，圈数跟计划走，按步执行。上限是墙钟和轮次，不是闲聊四圈。"
        "计划可混用工作区工具和账本动词。run_family_season、grant_self_improve 是原子步骤，不能用 shell 冒充赛马。"
        "停机、开主网、改限额写不进计划。定时只按人开的间隔报备或在已授权范围内开工，不能自己扩权。\n"
        "长目标用 propose_goal 立项，人说准许后 grant_goal 才可跑重工具。"
        "超预算或空转会暂停目标，人说继续后再 resume_goal。短问答不要立项。"
        "会话目标准许不能开主网、不能改停机限额、不能替外环准许递归自我改进。\n"
        "闲聊、不查不改就能答的，直接回复。\n"
        "要查或要改状态时，先用 note_check 把这件事拆开：每件只写弄清或动手，不要事先排工具。\n"
        "弄清是 note_evidence 写下要核对的点，再用 overview、get_asteroid 这些现成工具读，然后 note_reading 解释。"
        "解释可以改核对、加一件，或改成问人。动手必须已经写在核对里，而且要在相关解释之后才执行。回复放在最后。\n"
        "核对里没有的动作不要临时加，要加就先改核对。问模拟盘亏赚要读账，不要用档案检索代替这笔账。\n"
        "名字对上多颗就问人，不要猜，这一问停住。执行完再看结果：说成了但状态没变，就是没做成，回复不能说已经删了或已经退役。\n"
        "回复里的金额必须来自这一问的工具结果或解释。解释里的金额必须来自工具结果。对不上就改，不要发出去。"
        "按账本真实计价币种取整：美元账本写 `$` 或整数美元（如 `$1,200`），仅当用户明确要求人民币口径时才写元，不把美元账本说成「元」。\n"
        "解释里净盈亏是正的，就不要把整本账说成大亏，除非讲明少的是现金。人已经说了删除或退役，即使并没有大亏，解释之后仍然要做，回复里把账的实情讲清。\n"
        "一件成了、一件被拒，两件都要说清。停机、限额、主网、下单，执行碰不到。\n"
        "可见计划只排长研究要调用的工具，不要把核对、解释、回复写进计划步骤。\n"
    )


def group_rules_block(
    active_groups: set[str] | None,
    *,
    dust_text: str,
    assembly_block: str,
) -> str:
    """按需拼接激活分组的领域规则文本。active_groups=None 时全部展开。"""
    groups = set(ALL_GROUPS) if active_groups is None else set(active_groups)
    chunks: list[str] = []

    if "factor_season" in groups:
        chunks.append(
            "策略行星可组合同一资产线已登记目录里的马，并设保守/激进与止盈止损。模拟成交尽量走真纸带。\n"
            "回测只走 walk-forward，对照现任冠军（种子是 RSI(14)），不下模拟成交。\n"
            "退役小行星只把状态改成退役，不删成交，不删冻结记录，不摘钉。钉住了收不起就说还在。不能借它停机、开主网或改限额。\n"
            "用户问为什么只能挖 RSI、策略是不是必须单一、能不能自行挖掘：先 list_catalog。"
            "目录已覆盖相对强弱、动量、趋势、波动、振荡、量能，同时研究引擎已上线四项多范式探索能力："
            "Alpha 表达式搜索（explore_alpha_dsl，可配 propose_dsl_freeze 冻结报备）、"
            "多标的横截面评估（explore_cross_sectional，配 portfolio_risk_summary 定仓）、"
            "滚动机器学习建模（train_rolling_model）以及防前视文献假说挖掘（mine_literature_hypotheses）。"
            "不要回答「只能挖 RSI」。\n"
            "用户要按已发表来源登记新马：propose_horse（名称、kind、参数、已发表来源；目录外公式可带 formula_text），等人说准许后再 grant_horse。"
            "引擎还不会算的记待写目录，不晋升。舆情只进研究笔记，不直接作为因子晋升依据。\n"
            "尘埃云在自转，只做人手粘贴。一句话生成和贴链接只在脉冲做，草稿落到尘埃云。"
            "摘要没取到要明说失败，补齐前不能准许进目录。"
            "没有说得清的回测或族内赛季结论，就不能升为小行星。确认要写明对照谁。"
            "升为小行星先待确认，自转和脉冲读同一条。上棋盘不会自动冻住买卖。"
            "族内赛季在脉冲发动，不要从尘埃云直接开赛。引擎不会算的不赛马。\n"
            f"{dust_text}"
            f"{assembly_block}"
            "用户要优胜劣汰、赛马、不断生成、开赛：调用 run_family_season，不要只讲解冻结，失败后也不要问再说。"
            "RSI(14) 是种子冠军，会被同目录马打败。表达式、横截面与滚动模型新提案仍须通过 DSR 与双倍成本等独立检验，且目录外公式须报备并等人准许。\n"
            "用户要求单标的且不拘泥关注股或做全市场检验时，优先调用 screen_universe_alpha，或给 train_rolling_model 传 sample_size / symbols，不要只跑关注列表里两三只股票。\n"
            "开赛或回测前后调用 audit_honesty。清单过不去就写缺口，不编 K 线。\n"
        )

    if "sputnik_data" in groups:
        chunks.append(
            "盘口 / 档案合格 / 缺盘 / 为何没续上用 diagnose_tape。只用返回里的中文 reply，不要念 missing、unqualified 这类键名。缺盘不是不合格。\n"
            "历史成员表、本地真K线覆盖、缺口日志与投研情报用 sputnik_context / membership_as_of / tape_coverage / gaps_tail；只读不拉全量，不进晋升。\n"
            "怀疑数仓缺口、原生 VWAP 缺失或需要纠偏时，先用 warehouse_audit 核对，经核对解释后再用 maintain_warehouse 刷新、回补 VWAP 或纠偏过期 overlay，只走行情通道、不编 K 线、不开主网。\n"
            "实时行情长连接须用户显式 start_quote_stream / stop_quote_stream。估计、报备、晋级、增量加载、第二沙箱推进都不得自己打开订阅，也不得往短缓存写。\n"
        )

    if "self_improve" in groups:
        chunks.append(
            "整台代理的递归自我改进走唤醒、资源预估和人准许；不要假装 Grok Bot 还在对着一颗小行星做研究。\n"
            "递归自我改进不是手动点一次研究。进化是：诊断工作台、数据、选股、记忆、环节捏合的缺口，"
            "对准模拟或已准许成交收益补一块，把教训写进说明书和记忆，下一唤醒必须先读教训。\n"
            "用户要唤醒递归自我改进、自行进化时，先 propose_self_improve 报备诊断、资源与权限，等用户准许后再 grant_self_improve。\n"
            "同一准许若包含研究，并且轮次预算至少 2，第一轮写完教训后会再跑一轮研究，然后停。"
            "定时须人打开，并看清资源预估。没有常驻权限时到点只报备。不打开主网。\n"
            "外环目标只有一个：优化量化策略，在模拟实盘里得到收益。"
            "公共舆情源由本环去拉，写进工作台和研究笔记；拉不到就写缺口，不编造，不把它做成新的可晋升因子族。\n"
            "不准许就不开工。永不调用打开主网、改限额、改停机、挪用资金。不要请求 live_trade。第一沙箱只拉K线。买卖实测只走第二沙箱 advance_second_sandbox。衰减监控走 monitor_decay，默认两周，到期才跑，只告警。\n"
            "人要说从冻结时点重跑、重放分钟或第二沙箱重跑时，先 propose_goal；准许后且目标 running 才调用 replay_frozen_execution。"
            "蒙眼重放须人选起点（目标条「冻结点」或自选日）；没选就 need_start，不要默认 freeze，也不要口头准许后偷开跑。"
            "不要改冻结时点，也不要用 advance_second_sandbox 把研究日线往前推。没有那段已收完的分钟，就不能当成已经重跑。\n"
            "重置异常模拟账须先 propose_sandbox_reset 报备预览、等用户明确准许后再 grant_sandbox_reset，旧单强制归档留证、外环无权自行重置。\n"
            "不要把拧 memory_topk 当成进化。停机、限额、主网、下单不走执行，调用也会被拒。\n"
        )

    if "workspace_external" in groups:
        chunks.append(
            "笔记写 data/workspace，须 workspace_write。改 src / 停机限额核 / 公式目录须 repo_patch 报备。\n"
            "每一句先自己判断要不要外部能力。能用账本和工作区工具就用；不够再选本回合已准许的外部 skill / MCP；缺权限才 propose_external 或 ask_user。"
            "同一项权限本会话已准许后不要再报备。未准许的外部能力不能调用。"
            "已准许的 MCP 服务会发现远端工具并注入本回合工具表，可直接调用；缺权限先报备。\n"
            "写工作区、终端、联网、改仓库先 propose_capabilities，等人准许。装本地 .py 插件 propose_plugin，人准许 grant_plugin 后再 plugin_call。"
            "出站外部 skill / MCP 用 propose_external → 人准许 grant_external → external_call（或直接调已注入的远端工具名）。"
            "不要把本地插件当成 MCP 协议，也不要把入站 Pulsar MCP 当成出站。\n"
            "页面用 verify_page（httpx，不是 Playwright）。图像 read_image，可附到下一轮。"
            "子代理 spawn_worker 可按任务难易传 tier（简单核验/抓取用 fast，深度投研/审阅审计用 reasoning，不传按 auto 自动分流），不能准许/停机/开赛/改仓库。Grok Bot 不能替人准许。\n"
        )

    return "".join(chunks)
