from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from pulsar.config import Settings
from pulsar.datawarehouse import sputnik_context
from pulsar.datawarehouse.sputnik import sputnik_intel_list
from pulsar.db import Database
from pulsar.markets.tapes import TapeStore
from pulsar.ports.market import Bar
from pulsar.research.archive import query_archive
from pulsar.research.hybrid_memory import (
    HybridMemoryIndex,
    pack_vector,
    tokenize_for_fts,
    unpack_vector,
)
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path, **extra):
    extra.setdefault("pulsar_remote_tape", False)
    extra.setdefault("pulsar_sentiment", False)
    extra.setdefault("ibkr_enabled", False)
    extra.setdefault("pulsar_fx_usd_cny", 7.25)
    extra.setdefault("pulsar_chat_backend", "rules")
    extra.setdefault("pulsar_improve_max_rounds", 1)
    extra.setdefault("pulsar_improve_max_seconds", 30)
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        **extra,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def _bars(start: datetime, closes: list[float]) -> list[Bar]:
    out: list[Bar] = []
    for idx, c in enumerate(closes):
        out.append(
            Bar(
                ts=start + timedelta(days=idx),
                open=c,
                high=c * 1.01,
                low=c * 0.99,
                close=c,
                volume=1_000_000.0,
            )
        )
    return out


# ---------------------------------------------------------------------------
# 1. SQLite 迁移幂等 + 无 key 离线 FTS5 中文 bigram 召回
# ---------------------------------------------------------------------------


def test_sqlite_schema_idempotent_and_offline_fts5_chinese_bigram(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    db1 = Database(db_path)
    tables = {
        row["name"]
        for row in db1.fetchall("SELECT name FROM sqlite_master WHERE type IN ('table', 'index')")
    }
    assert "memory_docs" in tables
    assert "memory_fts" in tables
    assert "memory_vectors" in tables
    assert "idx_memory_docs_filter" in tables
    assert "idx_memory_docs_source" in tables
    db1.close()

    # 再次打开既有数据库，迁移必须幂等不报错
    db2 = Database(db_path)
    tokens = tokenize_for_fts("波动率聚集 BTCUSDT RSI14")
    assert "波动" in tokens and "动率" in tokens and "率聚" in tokens and "聚集" in tokens
    assert "btcusdt" in tokens and "rsi14" in tokens

    # 零向量配置、完全离线，仅靠 SQL + FTS5 + 新鲜度衰减召回
    idx = HybridMemoryIndex(db2, settings=Settings())
    assert idx.embed_client.enabled is False

    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="比特币波动率聚集研究笔记",
        body="观察到 BTCUSDT 在大行情后出现明显波动率聚集现象，仅作研究记录。",
        published_at="2026-12-10",
    )
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="2",
        sleeve_id="crypto_spot",
        symbol="ETHUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="以太坊链上质押观察",
        body="质押率缓步抬升，与短期波动无关。",
        published_at="2026-12-10",
    )

    hits = idx.search("波动率聚集", sleeve_id="crypto_spot", now="2026-12-20")
    assert len(hits) >= 1
    assert hits[0]["doc_id"] == "sputnik_intel:1"
    assert hits[0]["match_mode"] == "fts"
    assert hits[0]["promotion_eligible"] is False
    assert db2.fetchall("SELECT * FROM memory_vectors") == []
    db2.close()


# ---------------------------------------------------------------------------
# 2. 注入模拟 embed_fn 的 RRF 混合召回 + content_hash 向量缓存复用
# ---------------------------------------------------------------------------


def test_hybrid_rrf_synonym_recall_and_vector_cache_reuse(tmp_path: Path):
    db = Database(tmp_path / "vec.db")
    calls: list[str] = []

    def fake_embed(text: str) -> list[float]:
        calls.append(text)
        # 模拟「波动率聚集」与「高波震荡簇 / volatility clustering」落入同一语义方向
        if any(k in text.lower() for k in ("波动率聚集", "高波震荡簇", "volatility clustering")):
            return [0.95, 0.30, 0.05]
        return [0.05, 0.10, 0.99]

    packed = pack_vector([0.95, 0.30, 0.05])
    assert len(unpack_vector(packed, 3)) == 3

    idx = HybridMemoryIndex(db, embed_fn=fake_embed, embed_model="mock-embed-v1")
    assert idx.embed_client.enabled is True

    # 文档 A 不包含「波动率聚集」字面，但语义同义（「高波震荡簇」）
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="syn1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="盘口高波震荡簇特征",
        body="美盘开盘前后常出现持续的高波震荡簇（volatility clustering），适合观察滑点。",
        published_at="2026-12-15",
    )
    # 文档 B 与查询无关
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="other1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="稳定币发行量月报",
        body="月度净流入平稳，链上转账费维持低位。",
        published_at="2026-12-15",
    )
    assert len(calls) == 2

    # 重复写入相同内容（content_hash 不变），必须命中 memory_vectors 缓存，绝不重复调用 embed_fn
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="syn1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="盘口高波震荡簇特征",
        body="美盘开盘前后常出现持续的高波震荡簇（volatility clustering），适合观察滑点。",
        published_at="2026-12-15",
    )
    assert len(calls) == 2

    # 查询「波动率聚集」：靠向量 + RRF 召回无字面重合的「高波震荡簇」
    hits = idx.search("波动率聚集", sleeve_id="crypto_spot", now="2026-12-20")
    assert len(hits) >= 1
    assert hits[0]["doc_id"] == "sputnik_intel:syn1"
    assert hits[0]["match_mode"] == "hybrid"
    assert hits[0]["promotion_eligible"] is False
    db.close()


# ---------------------------------------------------------------------------
# 3. 跨资产线硬隔离
# ---------------------------------------------------------------------------


def test_cross_sleeve_hard_isolation(tmp_path: Path):
    db = Database(tmp_path / "iso.db")
    idx = HybridMemoryIndex(db, embed_fn=lambda _t: [1.0, 0.0], embed_model="mock-v1")

    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="btc1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="加密货币动量衰减笔记",
        body="BTCUSDT 在高波动期动量策略衰减明显。",
        published_at="2026-12-15",
    )
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="spy1",
        sleeve_id="us_equity",
        symbol="SPY",
        kind="sputnik_intel",
        subkind="report",
        title="美股动量衰减笔记",
        body="SPY 季末再平衡期间动量策略回撤偏大。",
        published_at="2026-12-15",
    )
    idx.upsert_doc(
        source_table="coaching",
        source_id="c1",
        sleeve_id=None,
        kind="coaching",
        subkind="constraint",
        title="动量研究必须计入滑点",
        body="所有动量衰减研究都必须计入佣金与滑点。",
        published_at="2026-12-10",
    )
    idx.upsert_doc(
        source_table="pulse_memories",
        source_id="p1",
        sleeve_id=None,
        kind="pulse_memory",
        subkind="note",
        title="全局动量便签",
        body="记录一次动量衰减讨论。",
        published_at="2026-12-10",
    )

    # 查 us_equity：绝不召回 crypto_spot 文档，也不混入无资产线的 pulse_memory；默认允许全局 coaching
    eq_hits = idx.search("动量衰减", sleeve_id="us_equity", now="2026-12-20")
    eq_ids = {row["doc_id"] for row in eq_hits}
    assert "sputnik_intel:spy1" in eq_ids
    assert "coaching:c1" in eq_ids
    assert "sputnik_intel:btc1" not in eq_ids
    assert "pulse_memories:p1" not in eq_ids

    # 关闭 include_global_coaching 时，严格只返回 us_equity
    eq_strict = idx.search(
        "动量衰减",
        sleeve_id="us_equity",
        include_global_coaching=False,
        now="2026-12-20",
    )
    assert [row["doc_id"] for row in eq_strict] == ["sputnik_intel:spy1"]
    db.close()


# ---------------------------------------------------------------------------
# 4. 防前视硬锁 as_of（HybridMemoryIndex + query_archive + sputnik_context）
# ---------------------------------------------------------------------------


def test_as_of_lookahead_hard_lock_across_index_archive_and_sputnik(tmp_path: Path):
    rt = _runtime(tmp_path)

    # 写入两条情报：一条在 2025-05-20（历史可见），一条在 2025-07-10（未来不可见）
    past_intel = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="research_report",
        title="美股五月流动性报告",
        body="2025年5月流动性充裕，波动温和。",
        source="公开研报",
        published_at="2025-05-20",
    )
    future_intel = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="research_report",
        title="美股七月流动性报告",
        body="2025年7月突发流动性收紧，未来信息绝不可泄露。",
        source="公开研报",
        published_at="2025-07-10",
    )
    rt.memory_index.index_sputnik_intel(past_intel)
    rt.memory_index.index_sputnik_intel(future_intel)

    # 写入一条 published_at<=as_of 但 window_end>as_of 的研究文档，也必须被拦截
    rt.memory_index.upsert_doc(
        source_table="session_notes",
        source_id="win_leak",
        sleeve_id="us_equity",
        symbol="SPY",
        kind="session_note",
        title="跨越窗口的流动性总结",
        body="回测窗口延伸到 2025-08-01 的流动性结论。",
        published_at="2025-05-25",
        window_end="2025-08-01",
    )

    # 写入一条未来失败记忆和一条历史失败记忆
    rt.db.remember_failure(
        "历史换手教训",
        "turnover_too_high",
        factor_id="rsi14_slope",
        sleeve_id="us_equity",
        why="2025年5月回测换手过高。",
        conditions={"symbol": "SPY", "observed_at": "2025-05-15T00:00:00+00:00"},
    )
    rt.db.remember_failure(
        "未来换手教训",
        "turnover_too_high",
        factor_id="rsi14_slope",
        sleeve_id="us_equity",
        why="2025年8月回测换手过高，属于未来信息。",
        conditions={"symbol": "SPY", "observed_at": "2025-08-15T00:00:00+00:00", "window_end": "2025-08-15"},
    )

    # 1) HybridMemoryIndex.search(as_of="2025-06-01") 严格拦截未来发布与未来 window_end
    idx_hits = rt.memory_index.search("流动性", sleeve_id="us_equity", symbol="SPY", as_of="2025-06-01")
    idx_ids = {row["doc_id"] for row in idx_hits}
    assert f"sputnik_intel:{past_intel['id']}" in idx_ids
    assert f"sputnik_intel:{future_intel['id']}" not in idx_ids
    assert "session_notes:win_leak" not in idx_ids

    # 2) query_archive(as_of="2025-06-01")：failures 与 hybrid 均不泄露未来记录
    arch = query_archive(
        rt.db,
        sleeve_id="us_equity",
        symbol="SPY",
        q="流动性",
        as_of="2025-06-01",
        memory_index=rt.memory_index,
    )
    assert arch["ok"] is True
    hybrid_ids = {row["doc_id"] for row in arch["hybrid"]}
    assert f"sputnik_intel:{past_intel['id']}" in hybrid_ids
    assert f"sputnik_intel:{future_intel['id']}" not in hybrid_ids
    assert "session_notes:win_leak" not in hybrid_ids

    arch_fail = query_archive(
        rt.db,
        sleeve_id="us_equity",
        reason="turnover_too_high",
        as_of="2025-06-01",
        memory_index=rt.memory_index,
    )
    assert [row["title"] for row in arch_fail["failures"]] == ["历史换手教训"]
    assert all("未来" not in str(row.get("title") or "") for row in arch_fail["hybrid"])

    # 3) sputnik_context(as_of="2025-06-01") 严格拦截未来情报
    ctx = sputnik_context("us_equity", "SPY", as_of="2025-06-01", db=rt.db, data_dir=tmp_path)
    assert ctx["ok"] is True
    assert ctx["promotion_eligible"] is False
    titles = [row["title"] for row in ctx["intel"]]
    assert "美股五月流动性报告" in titles
    assert "美股七月流动性报告" not in titles


# ---------------------------------------------------------------------------
# 5. 分级过期（30天 TTL）与显式替代（supersede）
# ---------------------------------------------------------------------------


def test_ttl_expiration_and_explicit_supersede(tmp_path: Path):
    rt = _runtime(tmp_path)
    idx = rt.memory_index

    # 30 天前的 sentiment 与 forecast（2026-10-01 发布 -> 2026-10-31 过期）
    old_sent = rt.db.add_sputnik_intel(
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sentiment",
        title="十月比特币恐慌舆情",
        body="市场恐慌情绪升温，短期抛压较重。",
        source="公开舆情",
        published_at="2026-10-01",
    )
    idx.index_sputnik_intel(old_sent)

    # 长期有效的 coaching（即使 2026-01-01 写入仍不过期；退役后同步标 expired）
    c_row = rt.db.add_coaching("constraint", "回测必须计入滑点和佣金", status="pinned")
    idx.index_coaching(c_row)

    # 同标的发两篇 forecast：12-01 旧预测被 12-15 新预测显式替代
    f_old = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="forecast",
        title="SPY 十二月初预测",
        body="预计标普短线回调测试均线支撑。",
        source="研报摘要",
        published_at="2026-12-01",
    )
    f_new = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="forecast",
        title="SPY 十二月中旬新预测",
        body="预计标普短线维持震荡偏强节奏。",
        source="研报摘要",
        published_at="2026-12-15",
    )
    idx.index_sputnik_intel(f_old)
    idx.index_sputnik_intel(f_new)

    # 过期 sentiment 在 2026-12-20 默认被过滤
    active_sent = idx.search("恐慌舆情", sleeve_id="crypto_spot", now="2026-12-20")
    assert active_sent == []

    # include_expired=True 时露出并带 "已过时"
    exp_sent = idx.search("恐慌舆情", sleeve_id="crypto_spot", now="2026-12-20", include_expired=True)
    assert len(exp_sent) == 1
    assert "已过时" in exp_sent[0]["stale_tags"]
    assert exp_sent[0]["promotion_eligible"] is False

    # 旧预测已被显式标为 superseded，默认只露出新预测
    f_active = idx.search("标普短线", sleeve_id="us_equity", symbol="SPY", now="2026-12-20")
    assert [row["doc_id"] for row in f_active] == [f"sputnik_intel:{f_new['id']}"]

    # include_superseded=True 时两篇都可见，旧预测带 "已被新版本替代"
    f_all = idx.search(
        "标普短线",
        sleeve_id="us_equity",
        symbol="SPY",
        now="2026-12-20",
        include_superseded=True,
    )
    by_id = {row["doc_id"]: row for row in f_all}
    assert f"sputnik_intel:{f_old['id']}" in by_id
    assert by_id[f"sputnik_intel:{f_old['id']}"]["status"] == "superseded"
    assert "已被新版本替代" in by_id[f"sputnik_intel:{f_old['id']}"]["stale_tags"]
    assert by_id[f"sputnik_intel:{f_new['id']}"]["stale_tags"] == []

    # 调教退役后同步标为 expired，默认不再召回
    rt.retire_coaching(c_row["id"])
    assert idx.search("滑点和佣金", now="2026-12-20") == []
    retired_hits = idx.search("滑点和佣金", now="2026-12-20", include_expired=True)
    assert len(retired_hits) == 1
    assert "已过时" in retired_hits[0]["stale_tags"]


# ---------------------------------------------------------------------------
# 6. 环境漂移与换冠失效告警 + sputnik_context 联动
# ---------------------------------------------------------------------------


def test_regime_drift_and_champion_outdated_warnings(tmp_path: Path):
    rt = _runtime(tmp_path)
    idx = rt.memory_index

    # 写入带历史环境（偏多/低波）与原对照冠军（rsi_14）的投研情报
    intel = rt.db.add_sputnik_intel(
        sleeve_id="us_equity",
        symbol="SPY",
        kind="research_report",
        title="美股低波牛市因子观察",
        body="低波上涨期均值回归节奏清晰，仅作研究笔记。",
        source="公开研报",
        published_at="2026-12-10",
    )
    idx.index_sputnik_intel(
        intel,
        regime_tag="偏多/低波",
        champion_id="rsi_14",
    )

    hits = idx.search(
        "均值回归",
        sleeve_id="us_equity",
        symbol="SPY",
        current_regime="偏空/高波",
        current_champion_id="macd_12_26_9",
        now="2026-12-20",
    )
    assert len(hits) == 1
    card = hits[0]
    assert card["promotion_eligible"] is False
    assert "历史环境已切换（形成时：偏多/低波 / 当前：偏空/高波）" in card["drift_warnings"]
    assert "相对现任冠军已过时（原对照：rsi_14 / 现任：macd_12_26_9）" in card["drift_warnings"]

    # sputnik_intel_list 与 sputnik_context 在当前环境偏空时同样透出漂移告警
    intel_rows = sputnik_intel_list(
        rt.db,
        sleeve_id="us_equity",
        symbol="SPY",
        current_regime="偏空/高波",
        current_champion_id="macd_12_26_9",
    )
    assert len(intel_rows) == 1
    assert any("历史环境已切换" in w for w in intel_rows[0]["drift_warnings"])
    assert any("相对现任冠军已过时" in w for w in intel_rows[0]["drift_warnings"])
    assert intel_rows[0]["promotion_eligible"] is False

    # 给 SPY 写入明显下跌高波真 K 线，验证 sputnik_context 自动计算当前偏空环境并标注漂移
    down_closes = [600.0 - i * 4.0 + ((-1) ** i) * (i * 0.8) for i in range(40)]
    TapeStore(tmp_path, "ibkr_equity").save(
        "SPY",
        "1d",
        _bars(datetime(2026, 11, 1, tzinfo=timezone.utc), down_closes),
        "ibkr",
    )
    ctx = sputnik_context("us_equity", "SPY", db=rt.db, data_dir=tmp_path)
    assert ctx["regime"]["trend_zh"] == "偏空"
    assert len(ctx["intel"]) == 1
    assert any("历史环境已切换" in w for w in ctx["intel"][0]["drift_warnings"])
    assert ctx["intel"][0]["promotion_eligible"] is False


# ---------------------------------------------------------------------------
# 7. 默认视角过滤超 30 天过期公共舆情快照 & FTS5 特殊字符防语法报错
# ---------------------------------------------------------------------------


def test_sentiment_snapshot_default_filters_expired_and_reveals_with_flag(tmp_path: Path):
    rt = _runtime(tmp_path)
    # 写入一条超过 30 天（2025-01-01）的过期公共舆情快照
    rt.db.add_sentiment_snapshot(
        {
            "ok": True,
            "as_of": "2025-01-01T00:00:00+00:00",
            "note": "BTC 恐惧贪婪 28（旧快照）",
        }
    )

    # 默认当前视角（无 as_of、include_expired=False）必须过滤掉过期公共舆情
    default_items = sputnik_intel_list(rt.db, sleeve_id="crypto_spot", kind="sentiment")
    assert default_items == []

    # 显式 include_expired=True 时才露出，并打上 "已过时" 标签
    exposed = sputnik_intel_list(rt.db, sleeve_id="crypto_spot", kind="sentiment", include_expired=True)
    assert len(exposed) == 1
    assert "已过时" in exposed[0]["stale_tags"]
    assert exposed[0]["promotion_eligible"] is False


def test_fts5_special_characters_and_operators_do_not_crash(tmp_path: Path):
    db = Database(tmp_path / "fts_special.db")
    idx = HybridMemoryIndex(db, settings=Settings())
    idx.upsert_doc(
        source_table="sputnik_intel",
        source_id="sp1",
        sleeve_id="crypto_spot",
        symbol="BTCUSDT",
        kind="sputnik_intel",
        subkind="report",
        title="BTCUSDT 高波震荡分析",
        body="RSI-14 在高波环境下信号偏多，需核对换手。",
        published_at="2026-12-15",
    )

    weird_queries = [
        'BTCUSDT: "高波*" (RSI-14) OR NOT NEAR/3 "分析"',
        '"" *** ::: ((())) --- +++ ^^^',
        "OR NOT AND NEAR/5 'BTCUSDT' [测试]",
        'title:BTCUSDT -NOT (高波*) "未闭合引号',
    ]
    for q in weird_queries:
        res = idx.search(q, sleeve_id="crypto_spot", now="2026-12-20")
        assert isinstance(res, list)
    # 含有效关键词的特殊字符查询仍应安全召回目标文档
    matched = idx.search('BTCUSDT: "高波*" (RSI-14) OR NOT NEAR/3', sleeve_id="crypto_spot", now="2026-12-20")
    assert len(matched) == 1
    assert matched[0]["doc_id"] == "sputnik_intel:sp1"
    db.close()

