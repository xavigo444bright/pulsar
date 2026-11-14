# Pulsar 美股历史成员源落表

锁定日期：2026-11-14（Asia/Shanghai）

## 已锁定规则

- 历史成员数据源是 Ruiyi 的离线美股日线：`~/Downloads/us_stock_daily`（约 1996-01 至 2026-10 的分 ticker 复权日线）。
- 美股回测最早只到 2021 年，不回测 1996 年之前。
- 若实际上市日早于数据源起点，上市日记为该名字在数据源中的首个交易日。
- 代码变更与退市事件从 StockAnalysis 公司行动页搜集并落表，主要入口：
  - https://stockanalysis.com/actions/changes/
  - https://stockanalysis.com/actions/delisted/
- 证券身份用代码变更链条做网上核对后落表；同一代码被后来的不同公司重用时，不得合并为同一标的。
- 这份离线表是成员与事件源。其复权价不得覆盖现有 TWS 日线档案；TWS 仍是行情首选，缺口照常记录。
- 离线日线中缺失的 SPY、QQQ、IWM，成员与历史覆盖用 IBKR（TWS 只读历史）补齐；不把它们写回离线股票日线目录，也不用离线复权价覆盖 TWS。本地已有这三只的 TWS 日线短缓存时，缓存首根不得当作上市日，也不得据此把它们送入短样本通道；上市日仍用官方日期和已锁定的 `listed_from` 规则。
- FB 只作为 META 的旧代码记录，不单独回补 FB 行情。

## 本目录文件

- `ticker_changes.csv`：代码变更（StockAnalysis 公开页，不完整）
- `ticker_changes_web.csv`：由发行人 / 交易所 / SEC 等一手来源核对的代码变更（与上一张表分开，以免混入 StockAnalysis 抓取）
- `delistings.csv`：退市（StockAnalysis 近一年窗口）
- `members_from_source.csv`：由离线日线得到的首尾日期与按规则计算的上市日（本轮未改）
- `members_web_supplement.csv`：离线表中缺失名字的网上身份与正式上市日（先列 SPY、QQQ、IWM、FB，并附历史代码 QQQQ）；SPY、QQQ、IWM 的行情覆盖来自已有 IBKR/TWS 日线短缓存，不是官方上市日
- `members_web_supplement_notes.md`：网上补表的方法、来源、分歧与未取得的数据
- `instruments.csv`：核对后的证券身份与代码窗口（同一标的的历史代码分窗口记录）
- `sources.csv`：每张表的来源、抓取时间和范围说明
- `members_from_source_notes.md`：离线快照说明
- `sources_stockanalysis.md`：StockAnalysis 抓取范围与付费墙限制
