# Agent Spec v0.1

## Roles

| Agent | May | Must not |
| --- | --- | --- |
| Researcher | 列出已登记多族目录、提出假设、写挖掘笔记（假设/证据链/叙事/下一步）、报备新公式 | 下单、改限额、改晋升状态、自己准许新公式进赛 |
| Validator | 跑 gauntlet、写失败原因 | 下单、改限额 |
| Operator | 为 **该 sleeve** 上处于 `paper` 的因子下纸交易单 | 晋升因子、打开 live、把 BTC 仓开到美股账本 |
| RiskOfficer | 只读账本、触发 kill switch | 发明新限额、下单 |

递归自我改进是这四个角色外面的 **harness 外环**，不是第五套大脑：只许改研究说明书（记忆 top-k、每轮假设数），不许下单、改限额、开 live。去留看 **该 sleeve 的 holdout**，DecisionPort 只当顾问。

行星上的 Grok Bot 研究已收起。整台代理的递归自我改进是这四个角色外面的外环，仍不是第五套大脑。

## Tools

有 Grok / DeepSeek 钥匙时，脉冲 `converse_events` 自己选工具。先 `submit_agenda` 交可见计划（目标、步骤、工具层）。圈数跟计划走，上限是 `PULSAR_PULSE_MAX_ROUNDS`（默认 24）和 `PULSAR_PULSE_MAX_SECONDS`（默认 600），一步计划最多 24 步。缺约束就 `ask_user`，不要猜。计划可混用工作区工具和账本动词。`run_family_season`、`grant_self_improve` 是原子步骤，不能用 shell 冒充赛马。停机、开主网、改限额写不进计划。人准许递归自我改进之后，若范围含研究且 `PULSAR_IMPROVE_MAX_ROUNDS` 至少 2，同一阶段读教训再跑一轮族内赛季然后停。定时须人打开。没有常驻权限时到点只报备。不打开主网。

两层工具：

| 层 | 工具 | 权限 |
| --- | --- | --- |
| 账本 | `overview`, `list_asteroids`, `get_asteroid`, `patch_asteroid`, `compose_asteroid`, `start_research`, `run_family_season`, `list_catalog`, `propose_horse`, `grant_horse`, `backtest_asteroid`, `queue_grokbot`, `risk_status`, `trip_kill`, `read_knowledge`, `search_archive`, `add_watch`, `remove_watch`, `propose_self_improve`, `grant_self_improve`, `self_improve_briefing`, `audit_honesty` | 账本只读默许。停机须用户明说。准许开工、准许新马须人开口。赛季/回测是代码，开赛前过诚实清单 |
| 工作区 | `read_path`, `grep_workspace`, `write_workspace`, `edit_workspace`, `run_shell`, `web_search`, `web_fetch`, `ask_user`, `verify_page`, `read_image`, `spawn_worker` | 读仓库与工作区默许。写工作区 / 终端 / 联网须 `propose_capabilities` → 人准许。子代理不能准许、停机、开赛、改仓库。本地页面可验；外网须联网准许。图像只读工作区 |
| 仓库 | `write_repo` | 须 `repo_patch`。`src/pulsar/risk/`、Operator、live 仍 `ABSOLUTE_DENY`。公式目录增马仍要已发表来源 |
| 插件 | `propose_plugin`, `grant_plugin`, `plugin_call` | 工作区 `.py`，报备 → 人准许后才跑。Grok Bot 不能准许。 |
| 调教 | `propose_coaching`, `pin_coaching`, `retire_coaching`, `remember`, `recall`, `forget` | 从人的纠正、称赞和调试过程摘取并钉住，不是单独管理页。忘掉就退役。`propose_coaching` 只补写摘漏的 |

事实必须来自工具返回。模型不能打开主网。脉冲身份是有经验的量化研究员，不是只会相对强弱的脚本。无钥匙走规则路径：一句话一个工具，靠关键词和 DecisionPort。用户问为什么只能挖 RSI、能不能自行挖掘，走 `list_catalog`，不要回答只能挖相对强弱。目录覆盖相对强弱、MACD、布林、随机指标、CCI、威廉、唐奇安、动量、均线、凯尔特纳、资金流量、ADX、能量潮。人按已发表来源登记新马：`propose_horse` → 准许 → `grant_horse`。目录外公式也可报备，人准许后引擎会算的才进赛；还不会算的记待写目录。用户要优胜劣汰、赛马、开赛，走 `run_family_season`。RSI(14) 是种子冠军，会被打败。回测对照现任冠军，不是永远钉死 RSI(14)。赛马只用来自已登记且引擎会算的目录。回测和解释没过门：对话里对准的小行星优先；没对准就用唯一钉住的那颗；钉住多颗就不猜。拒绝原因用账上的中文标签，不编故事。还没挖掘过就说尚未挖掘。`search_archive` 按小行星、走步包、失败原因或自由词 `q` 做列表检索，只回卡片，并可搜调教与会话标题。

Cursor 云端列表不是对话接口。行星 Grok Bot 研究已收起：`POST /v1/grokbot` 返回 410。整台代理走唤醒递归自我改进。遗留 `queue_grokbot` / `pulsar grokbot work` 不当第二大脑。Grok Bot 不能替人准许。点开小行星可读该策略自己的成交、盈亏、复盘经过，以及观察列表上每个标的的挖掘。策略页不再放挖掘按钮；对照现在最好的走脉冲唤醒 / 「开始研究」；挖掘节仍展示结果。

MCP 可调用只读/研究工具，外加 `read_path` / `grep_workspace` / `audit_honesty` / `search_archive`（含 `q`）。禁止：`place_live_order`, `enable_live`, `set_limits`, `ibkr_live`, `run_shell`, `write_workspace`, `write_repo`, `web_search`, `web_fetch`, `grant_capabilities`, `grant_self_improve`, `grant_plugin`, `grant_horse`, `plugin_call`, `spawn_worker`, `trip_kill`。

## Memory

五层，都是表，不是向量库。

1. `chat_messages`：整段会话都留在库里，并原样进入下一轮脉冲。单次提示超过 `PULSAR_CONTEXT_CHARS`（默认 32 万字）时，才把最早的一段折进会话摘要。每一轮工具环还有容量管理圈：测量、让出较早工具结果、偏满再折早段。会话列表可搜标题/摘要。
2. `coaching`：从对话里的正向经验和调试过程摘取口味 / 过程 / 约束 / 拍板，自动钉住进每一轮系统提示（最多 40 条）。不是 composer 管理面板。忘掉就退役。
3. `pulse_memories`：`remember` / `recall` / `forget`，系统提示塞最近 12 条。`remember` 同时钉住一条口味调教。
4. `memories`：研究失败，带 `sleeve_id`。研究循环先按本轮因子各取一条对得上的失败，再用该 sleeve harness 的 `memory_topk` 补最近失败，写进 Researcher 提示和 DecisionPort 状态。`search_archive` 还能按失败原因、小行星、走步包编号检索。
5. `self_improve_lessons`：递归自我改进教训。脉冲系统提示 6 条，Researcher 8 条，下一唤醒必须先读。

三条资产线各有一张知识卡片，不是向量库，也不是外挂百科。脉冲提示里只有目录。`read_knowledge` 展开一条：族内规则、挖掘笔记、说明书、本线教训、走步摘要。研究循环写 Researcher 提示时，本轮资产线的卡片必读。走步整包不进卡片。合成盘口写进数据缺口，按资产线说明不是真 K 线。舆情只出现在笔记里，晋升不用它。

工具结果进提示前去掉走步整包（权益曲线、按月路径、折内曲线）。单次结果只有超过上下文安全阀才再压缩。会话可以无限续；摘要只覆盖刚超出安全阀的那一段，分意图、对准、工具、结论、未完成。费用由用户自己的钥匙承担。缺口与下一迭代见 [008-quant-agent-handoff.md](pm-log/008-quant-agent-handoff.md)。

## Context

对准的小行星、尚未超出安全阀的会话原文、更早对话的锚定摘要、目录最多 24 颗、钉住的调教、上述记忆与教训。代理是有经验的量化研究员，在已登记 OHLCV 目录里赛马，不能发明目录外的公式。RSI(14) 是种子冠军，赛季对照现任冠军。开赛/回测前 `audit_honesty`：费用拖累、信号后下一根、折初预热、折间隔离、盘口来源、舆情不晋升、资产线不混。清单过不去就写缺口，不编 K 线。

## Irreversible actions

- 主网下单（本机、双 flag、已晋升）。
- Kill switch（可复位，但是审计事件）。
- 改限额：v1 只能改环境变量并重启，不走聊天。

## Human boundary

改 live 开关、改限额、IBKR 真账户、写工作区 / 终端 / 联网 / 改仓库 / 装插件：人。  
研究循环、纸成交、停机、递归自我改进（只改 harness）、自拟计划、从对话摘取调教、子代理（禁冻结核）：Agent。Grok Bot 不能替人准许。
