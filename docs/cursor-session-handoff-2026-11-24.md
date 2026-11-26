# 会话交接（2026-11-24）

新会话先读这一份。细节仍以 `docs/cursor-architecture-handoff-2026-11-20.md` 的已锁定规则为准。不要从仓库根重新摸一遍。不要推送，除非 Ruiyi 明确说推。

分支 `cursor/quant-loop-season-and-self-improve`。产品提交含 `0a7494c` 与其后三轮（第二沙箱总览、出站 MCP、数据层其余），相对远端仍超前，未推送。开发在本机，不走云。

## 怎么协作

主会话是架构师：只定范围、写进度和下一轮计划、把管家的「给架构师」原样贴出。

- 没有新界面：交给开发子代理写代码。
- 有界面或用户文案：先交设计师，再交开发。
- 收尾交代码管家。必须改交回开发子代理，主会话不改 `src/` 和 `tests/`。
- 硬停：`.cursor/rules/architect-does-not-code.mdc`。

Ruiyi 是唯一准许者。不自己开关 TWS。不开盈透纸面，不开主网。

## 已经拍板

- 假设组建上限 + 脉冲确认/调高/拒绝：`0a7494c`
- 出站 ReAct：`0a7494c`；出站 MCP 真外接客户端：本机未提交（管家优）
- 准许不落盘；真外接不够用时再提醒补强（本轮客户端已补到 list/call 可用）
- MES 保留；第四条资产线等后再定；国内期货不做
- 研究面板 / 公共中间结果：架构已定，**仍不开工**

## 这段已经落地

`0a7494c`：出站 ReAct + 组建上限。

随后三轮（已提交，管家均优）：

1. 第二沙箱总览可读性：冻住/三资产线第二段根数/跳过中文短句/跟进/诚实收口。样本变长仍靠续真 K 线（运维）；美股/MES 须人开 TWS。
2. 出站 MCP：initialize→tools/list→tools/call；grant 后注入远端工具；错误可诊断；准许不落盘。
3. 数据层其余：缺盘≠不合格；研究上送经合格读口；`diagnose_tape` + §12 短句；续写分计 unqualified / no_local_tape；load 三态。

对照样本仍短，不能拿去准许盈透纸面。

## 下一轮（待点头）

优先：本机开服务续真 K 线，拉长第二沙箱对照（运维）。美股/MES 须人开 TWS。或 Ruiyi 点名的下一项。研究面板仍不开工。不开盈透纸面/主网。

## 不要提交进产品的 data

`data/universe/us_equity/` 缺口与回补、`data/experiments/`、`data/reports/`、`data/research_snapshots/`、`data/universe/us_future/`，以及 gitignore 的 `data/tapes/`、`data/realtime/`。
