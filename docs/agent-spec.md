# Agent Spec v0.1

## Roles

| Agent | May | Must not |
| --- | --- | --- |
| Researcher | 列出 RSI 族、提出假设、写挖掘笔记（假设/证据链/叙事/下一步） | 下单、改限额、改晋升状态、发明新因子 |
| Validator | 跑 gauntlet、写失败原因 | 下单、改限额 |
| Operator | 为 **该 sleeve** 上处于 `paper` 的因子下纸交易单 | 晋升因子、打开 live、把 BTC 仓开到美股账本 |
| RiskOfficer | 只读账本、触发 kill switch | 发明新限额、下单 |

递归自我改进是这四个角色外面的 **harness 外环**，不是第五套大脑：只许改研究说明书（记忆 top-k、每轮假设数），不许下单、改限额、开 live。去留看 **该 sleeve 的 holdout**，DecisionPort 只当顾问。

Grok Bot 是这四个角色的云端工人，外环也可跑 `pulsar improve`，仍不是第五套大脑。

## Tools

有 Grok / DeepSeek 钥匙时，脉冲 `converse_events` 自己选工具，最多四圈。工具：`overview`, `list_asteroids`, `get_asteroid`, `patch_asteroid`, `compose_asteroid`, `start_research`, `queue_grokbot`, `risk_status`, `trip_kill`, `backtest_asteroid`, `remember`, `recall`, `forget`, `add_watch`, `remove_watch`, `propose_self_improve`, `grant_self_improve`, `self_improve_briefing`。事实必须来自工具返回。模型不能打开主网。无钥匙走规则路径：一句话一个工具，靠关键词和 DecisionPort。

Cursor 云端列表不是对话接口。隔夜研究加复盘：自转点行星选 Grok Bot，`POST /v1/grokbot {asteroid_id}` 排队并在预算内跑完复盘；云端 Bot 也可领同一队列。`queue_grokbot` 只入队不跑。`pulsar grokbot work` 领一单，`pulsar grokbot overnight` 在预算内把已排队的单子跑完。没有定时任务。点开小行星可读该策略自己的成交、盈亏、复盘经过，以及观察列表上每个标的的挖掘。

MCP 可调用上述只读/研究工具，外加 `list_asteroids` / `get_asteroid` / `patch_asteroid` / `start_improve` / `harness_status`。禁止：`place_live_order`, `enable_live`, `set_limits`, `ibkr_live`。

## Memory

四层，都是表，不是向量库。

1. `chat_messages`：会话最近约 16 条进入下一轮脉冲。
2. `pulse_memories`：`remember` / `recall` / `forget`，系统提示塞最近 12 条。
3. `memories`：研究失败，带 `sleeve_id`。研究循环按该 sleeve harness 的 `memory_topk` 取最近失败，写进 Researcher 提示和 DecisionPort 状态。
4. `self_improve_lessons`：递归自我改进教训。脉冲系统提示 6 条，Researcher 8 条，下一唤醒必须先读。

工具结果压缩到约 7000 字。没有长对话摘要，也没有对挖掘笔记 / 走步包 / 成交带的检索。缺口与下一迭代见 [008-quant-agent-handoff.md](pm-log/008-quant-agent-handoff.md)。

## Context

对准的小行星、会话历史、目录最多 24 颗、上述记忆与教训。无自动摘要。代理不能发明族外因子。

## Irreversible actions

- 主网下单（本机、双 flag、已晋升）。
- Kill switch（可复位，但是审计事件）。
- 改限额：v1 只能改环境变量并重启，不走聊天。

## Human boundary

改 live 开关、改限额、IBKR 真账户：人。  
研究循环、纸成交、停机、递归自我改进（只改 harness）：Agent。
