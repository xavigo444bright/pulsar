# 旁路磁带

研究主档在 `data/tapes/`。这里是旁路根 `data/warehouse/side/`，和主档分开。

键是「资产线 + 品种 + 周期 + 时区/会话」。同一键已经有文件时，直接读那一份，不再下载、不再复制。

- 研究主档：美股日线、MES 日线、BTCUSDT 小时。继续写在 `data/tapes/`。
- 短缓存分区：`data/realtime/`。分钟和关注名单的短周期仍写这里，不复制进本目录。
- 非研究主档（美股 `_1h`、山寨小时、`MES_1h`、`MNQ` 日线）用 move 放在这里。同键已经有文件就复用，不复制第二份。研究主档仍留在 `data/tapes/`。
- 新的非研究主档、并且 tapes 和短缓存都还没有同键文件时，只写到本目录一次。

数仓只读门面在 `src/pulsar/datawarehouse/`。门面不读 `research_mining_trial_run`。
