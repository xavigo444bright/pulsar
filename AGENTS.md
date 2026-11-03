# Pulsar 新会话入口

先读 [`docs/pm-log/008-quant-agent-handoff.md`](docs/pm-log/008-quant-agent-handoff.md)，再读 [`docs/pm-log/DIARY.md`](docs/pm-log/DIARY.md) D001–D020。不要从仓库根重新摸一遍。

用简体中文、肯定句。未要求不要提交、不要推远程。

## 正在做什么

纸面优先的量化代理。默认脉冲（对话），自转（模块画布）。只在相对强弱指标族内挖因子，必须打败 `RSI(14)`。三条资产线同一套晋升协议，因子与仓位不混用。

当前缺口（按序）：研究档案检索 → 会话压缩 → 四圈以上的研究计划器 → 准许范围内读教训续跑 → 知识卡片 → 无钥匙规则路径对齐 → 数据缺口诚实记录。细节在交接文档 I1–I7。

## 冻结

- 主网关着。不扩相对强弱指标族。不把递归自我改进缩写成 RSI。
- LLM 不下单。风控核、停机、限额、live 双开关外环碰不得。
- 外环：报备 → 人准许 → 跑 → 简报。没有隔夜 cron。
- 研究成交写本地模拟簿。舆情只进笔记。
- 视觉归设计师子代理；交易 / 风控 / 晋升归主代理。

## 关键路径

`src/pulsar/agents/pulse.py` · `src/pulsar/runtime.py` · `src/pulsar/backtest/planet.py` · `src/pulsar/research/rsi/` · `src/pulsar/api/static/index.html`
