"""SQLite 单机混合检索引擎（FTS5 + 可选轻量向量 RRF）与金融防过期、防前视机制。

严守边界：
- 仅索引文本研究记忆（情报、失败教训、调教、便签、会话笔记），绝不向量化 K 线/成交/金额/晋升状态；
- 所有返回卡片固定 promotion_eligible=False，绝不进入回测数学与晋升比较；
- 三条资产线硬隔离，防前视硬锁 as_of 在 SQL 层先过滤再打分；
- 无向量配置或断网时自动退化为纯 SQL + FTS5 + 新鲜度衰减，零外部依赖。
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

SHORT_LIVED_SUBKINDS = frozenset({"sentiment", "forecast"})
SUPERSEDE_SUBKINDS = frozenset({"forecast", "report", "sentiment"})
DEFAULT_SHORT_TTL_DAYS = 30
HALF_LIFE_SHORT_DAYS = 14.0
HALF_LIFE_LONG_DAYS = 180.0
RRF_K = 60.0
CARD_BODY_LIMIT = 360

_EN_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_SUBKIND_ALIASES = {
    "research_report": "report",
    "report": "report",
    "forecast": "forecast",
    "sentiment": "sentiment",
    "note": "note",
}


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_ts(raw: Any) -> datetime | None:
    """解析 date / datetime / ISO 字符串为 UTC datetime。"""
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day, tzinfo=timezone.utc)
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            day = date.fromisoformat(text)
            return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def normalize_doc_ts(raw: Any, fallback: str | None = None, *, end_of_day: bool = False) -> str:
    """将文档时间字段统一规范为可按字典序精确比较的 UTC ISO 字符串。"""
    if raw is None or raw == "":
        if fallback:
            return normalize_doc_ts(fallback, end_of_day=end_of_day)
        return utcnow_iso()
    is_date_only = (isinstance(raw, date) and not isinstance(raw, datetime)) or (
        isinstance(raw, str) and len(raw.strip()) == 10 and raw.strip()[4:5] == "-" and raw.strip()[7:8] == "-"
    )
    dt = parse_ts(raw)
    if dt is None:
        return normalize_doc_ts(fallback, end_of_day=end_of_day) if fallback else utcnow_iso()
    if is_date_only and end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59, microsecond=0)
    else:
        dt = dt.replace(microsecond=0)
    return dt.isoformat()


def normalize_as_of_bound(as_of: Any) -> str | None:
    """将 as_of 转为 UTC 上界（纯日期对应当日 23:59:59+00:00）。"""
    if as_of is None or as_of == "":
        return None
    dt = parse_ts(as_of)
    if dt is None:
        return None
    return normalize_doc_ts(as_of, end_of_day=True)


def extract_goal_cutoff(goal: dict[str, Any] | None) -> str | None:
    """从当前会话目标中提取防前视锁定截止时间（cutoff_ts / freeze_ts / as_of）。"""
    if not isinstance(goal, dict):
        return None
    status = str(goal.get("status") or "").strip().lower()
    if status in {"done", "cleared"}:
        return None
    boxes = [
        goal,
        goal.get("resources") if isinstance(goal.get("resources"), dict) else None,
        goal.get("checkpoint") if isinstance(goal.get("checkpoint"), dict) else None,
    ]
    for key in ("cutoff_ts", "freeze_ts", "as_of"):
        for box in boxes:
            if not isinstance(box, dict):
                continue
            val = box.get(key)
            bound = normalize_as_of_bound(val)
            if bound is not None:
                return bound
    return None


def clamp_as_of(requested_as_of: Any = None, *, locked_cutoff: Any = None) -> str | None:
    """Python 执行层防前视硬锁：存在 locked_cutoff 时强制夹紧为 min(requested, locked_cutoff)。"""
    lock_bound = normalize_as_of_bound(locked_cutoff)
    req_bound = normalize_as_of_bound(requested_as_of)
    if lock_bound is None:
        return str(requested_as_of).strip() if req_bound is not None else None
    if req_bound is None:
        return lock_bound
    return req_bound if req_bound <= lock_bound else lock_bound


def normalize_subkind(raw: str | None) -> str | None:
    name = str(raw or "").strip().lower()
    if not name:
        return None
    return _SUBKIND_ALIASES.get(name, name)


def default_valid_until(published_at_iso: str, kind: str, subkind: str | None) -> str | None:
    """短期舆情与预测默认按发布日 + 30 天设置有效期；调教等长期有效返回 None。"""
    if kind == "coaching":
        return None
    sub = normalize_subkind(subkind)
    if sub in SHORT_LIVED_SUBKINDS or kind == "sentiment":
        pub_dt = parse_ts(published_at_iso)
        if pub_dt is None:
            return None
        until = (pub_dt + timedelta(days=DEFAULT_SHORT_TTL_DAYS)).replace(microsecond=0)
        return until.isoformat()
    return None


def tokenize_for_fts(text: Any) -> str:
    """中英双语分词：英文词/代码转小写，连续中文生成 2 字 bigram（单字保留单字）。"""
    raw = str(text or "")
    if not raw.strip():
        return ""
    tokens: list[str] = []
    for match in _EN_TOKEN_RE.finditer(raw):
        word = match.group(0).lower()
        tokens.append(word)
        if "_" in word or "-" in word:
            for part in re.split(r"[_-]+", word):
                if part and part != word:
                    tokens.append(part)
    for match in _CJK_RUN_RE.finditer(raw):
        run = match.group(0)
        if len(run) == 1:
            tokens.append(run)
        else:
            for idx in range(len(run) - 1):
                tokens.append(run[idx : idx + 2])
    return " ".join(tokens)


def _fts_match_expr(query: str) -> str:
    toks = tokenize_for_fts(query).split()
    seen: list[str] = []
    for tok in toks:
        clean = tok.replace('"', "").strip()
        if clean and clean not in seen:
            seen.append(clean)
        if len(seen) >= 32:
            break
    if not seen:
        return ""
    return " OR ".join(f'"{tok}"' for tok in seen)


def content_digest(title: str, body: str) -> str:
    blob = f"{str(title or '').strip()}\n{str(body or '').strip()}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def pack_vector(vec: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *(float(x) for x in vec))


def unpack_vector(blob: bytes, dim: int) -> tuple[float, ...]:
    if dim <= 0 or len(blob) != dim * 4:
        return ()
    return struct.unpack(f"<{dim}f", blob)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = 0.0
    norm_l = 0.0
    norm_r = 0.0
    for a, b in zip(left, right):
        fa = float(a)
        fb = float(b)
        dot += fa * fb
        norm_l += fa * fa
        norm_r += fb * fb
    if norm_l <= 0.0 or norm_r <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm_l) * math.sqrt(norm_r))


def _embeddings_url(base: str) -> str:
    root = str(base or "").strip().rstrip("/")
    if not root:
        return ""
    if root.endswith("/embeddings"):
        return root
    if not root.endswith("/v1"):
        root += "/v1"
    return root + "/embeddings"


class EmbeddingClient:
    """可选轻量向量客户端：未配置或离线时静默禁用，不抛异常阻塞检索。"""

    def __init__(
        self,
        settings: Any = None,
        *,
        embed_fn: Callable[[str], Sequence[float] | None] | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 8.0,
    ) -> None:
        self._embed_fn = embed_fn
        cfg_model = str(model if model is not None else getattr(settings, "pulsar_embed_model", "") or "").strip()
        cfg_base = str(base_url if base_url is not None else getattr(settings, "pulsar_embed_base_url", "") or "").strip()
        cfg_key = str(api_key if api_key is not None else getattr(settings, "pulsar_embed_api_key", "") or "").strip()
        self.base_url = cfg_base
        self.api_key = cfg_key
        self.timeout = max(1.0, float(timeout))
        if embed_fn is not None:
            self.model_name = cfg_model or "injected"
            self.enabled = True
        else:
            self.model_name = cfg_model
            self.enabled = bool(cfg_model and cfg_base and cfg_key)

    def embed(self, text: str) -> list[float] | None:
        clean = str(text or "").strip()
        if not self.enabled or not clean:
            return None
        if self._embed_fn is not None:
            try:
                raw = self._embed_fn(clean)
            except Exception:  # noqa: BLE001
                return None
            return _clean_vec(raw)
        url = _embeddings_url(self.base_url)
        if not url:
            return None
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": self.model_name, "input": clean[:4000]},
                )
                resp.raise_for_status()
                data = resp.json()
                items = data.get("data") or []
                if not items or not isinstance(items[0], dict):
                    return None
                return _clean_vec(items[0].get("embedding"))
        except Exception:  # noqa: BLE001
            return None


def _clean_vec(raw: Any) -> list[float] | None:
    if raw is None or isinstance(raw, (str, bytes)):
        return None
    try:
        vec = [float(x) for x in raw]
    except (TypeError, ValueError):
        return None
    if not vec or any(math.isnan(x) or math.isinf(x) for x in vec):
        return None
    return vec


def evaluate_card_warnings(
    doc: dict[str, Any],
    *,
    ref_iso: str,
    current_regime: str | None = None,
    current_champion_id: str | None = None,
) -> tuple[list[str], list[str]]:
    """根据文档状态、有效期、历史环境与对照冠军生成陈旧标签与漂移告警。"""
    stale_tags: list[str] = []
    drift_warnings: list[str] = []

    status = str(doc.get("status") or "active").strip().lower()
    valid_until = str(doc.get("valid_until") or "").strip() or None
    if status == "superseded":
        stale_tags.append("已被新版本替代")
    if status == "expired" or (valid_until is not None and valid_until < ref_iso):
        stale_tags.append("已过时")

    doc_regime = str(doc.get("regime_tag") or "").strip()
    cur_regime = str(current_regime or "").strip()
    if doc_regime and cur_regime and doc_regime != cur_regime:
        drift_warnings.append(f"历史环境已切换（形成时：{doc_regime} / 当前：{cur_regime}）")

    doc_champ = str(doc.get("champion_id") or "").strip()
    cur_champ = str(current_champion_id or "").strip()
    if doc_champ and cur_champ and doc_champ != cur_champ:
        drift_warnings.append(f"相对现任冠军已过时（原对照：{doc_champ} / 现任：{cur_champ}）")

    return stale_tags, drift_warnings


def _decay_factor(kind: str, subkind: str | None, published_at: str, ref_iso: str) -> float:
    if kind == "coaching":
        return 1.0
    pub_dt = parse_ts(published_at)
    ref_dt = parse_ts(ref_iso)
    if pub_dt is None or ref_dt is None:
        return 1.0
    age_days = max(0.0, (ref_dt - pub_dt).total_seconds() / 86400.0)
    sub = normalize_subkind(subkind)
    half_life = HALF_LIFE_SHORT_DAYS if (sub in SHORT_LIVED_SUBKINDS or kind == "sentiment") else HALF_LIFE_LONG_DAYS
    return max(0.15, 0.5 ** (age_days / half_life))


def _clip_card_body(text: Any, limit: int = CARD_BODY_LIMIT) -> str:
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


class HybridMemoryIndex:
    """SQLite 单机混合检索引擎：SQL 硬过滤 -> FTS5 + 可选向量 RRF -> 新鲜度衰减 -> 漂移核验。"""

    def __init__(
        self,
        db: Any,
        *,
        settings: Any = None,
        embed_fn: Callable[[str], Sequence[float] | None] | None = None,
        embed_model: str | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.embed_client = EmbeddingClient(settings=settings, embed_fn=embed_fn, model=embed_model)

    def upsert_doc(
        self,
        *,
        source_table: str,
        source_id: str | int,
        kind: str,
        title: str,
        body: str,
        sleeve_id: str | None = None,
        symbol: str | None = None,
        subkind: str | None = None,
        published_at: Any = None,
        created_at: Any = None,
        valid_until: Any = None,
        window_end: Any = None,
        status: str = "active",
        champion_id: str | None = None,
        regime_tag: str | None = None,
    ) -> dict[str, Any]:
        src_table = str(source_table or "").strip()
        src_id = str(source_id).strip()
        doc_id = f"{src_table}:{src_id}"
        norm_sleeve = str(sleeve_id or "").strip() or None
        norm_symbol = str(symbol or "").strip().upper() or None
        norm_kind = str(kind or "").strip() or "session_note"
        norm_subkind = normalize_subkind(subkind)
        clean_title = " ".join(str(title or "").split())[:240] or doc_id
        clean_body = str(body or "").strip()[:4000]
        created_iso = normalize_doc_ts(created_at)
        pub_iso = normalize_doc_ts(published_at, fallback=created_iso)
        if valid_until not in (None, ""):
            valid_iso: str | None = normalize_doc_ts(valid_until, end_of_day=True)
        else:
            valid_iso = default_valid_until(pub_iso, norm_kind, norm_subkind)
        win_iso = normalize_doc_ts(window_end, end_of_day=True) if window_end not in (None, "") else None
        norm_status = str(status or "active").strip().lower()
        if norm_status not in {"active", "superseded", "expired"}:
            norm_status = "active"
        norm_champ = str(champion_id or "").strip() or None
        norm_regime = str(regime_tag or "").strip() or None
        digest = content_digest(clean_title, clean_body)
        now_iso = utcnow_iso()

        existing = self.db.fetchone(
            "SELECT * FROM memory_docs WHERE doc_id = ?",
            (doc_id,),
        )
        # 显式替代逻辑对 sputnik_intel 生效时保留已判定状态，不把已被替代的旧版误重置回 active
        effective_status = norm_status
        if (
            existing is not None
            and existing.get("status") == "superseded"
            and norm_status == "active"
            and existing.get("published_at") == pub_iso
            and existing.get("content_hash") == digest
        ):
            effective_status = "superseded"

        self.db._conn.execute(
            """INSERT INTO memory_docs (
                 doc_id, source_table, source_id, sleeve_id, symbol, kind, subkind,
                 title, body, published_at, created_at, valid_until, window_end,
                 status, champion_id, regime_tag, content_hash, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(doc_id) DO UPDATE SET
                 sleeve_id = excluded.sleeve_id,
                 symbol = excluded.symbol,
                 kind = excluded.kind,
                 subkind = excluded.subkind,
                 title = excluded.title,
                 body = excluded.body,
                 published_at = excluded.published_at,
                 created_at = excluded.created_at,
                 valid_until = excluded.valid_until,
                 window_end = excluded.window_end,
                 status = excluded.status,
                 champion_id = excluded.champion_id,
                 regime_tag = excluded.regime_tag,
                 content_hash = excluded.content_hash,
                 updated_at = excluded.updated_at""",
            (
                doc_id,
                src_table,
                src_id,
                norm_sleeve,
                norm_symbol,
                norm_kind,
                norm_subkind,
                clean_title,
                clean_body,
                pub_iso,
                created_iso,
                valid_iso,
                win_iso,
                effective_status,
                norm_champ,
                norm_regime,
                digest,
                now_iso,
            ),
        )

        # 仅在新建、内容变更或 FTS 行缺失时重写 FTS5 索引
        fts_exists = self.db.fetchone("SELECT doc_id FROM memory_fts WHERE doc_id = ?", (doc_id,)) is not None
        if existing is None or existing.get("content_hash") != digest or not fts_exists:
            tokens = tokenize_for_fts(f"{clean_title} {clean_body} {norm_symbol or ''}")
            self.db._conn.execute("DELETE FROM memory_fts WHERE doc_id = ?", (doc_id,))
            self.db._conn.execute(
                "INSERT INTO memory_fts (doc_id, tokens) VALUES (?, ?)",
                (doc_id, tokens),
            )

        # 显式替代：同 sleeve_id + 同 symbol + 同 subkind 的 sputnik_intel 仅保留最新一篇为 active
        if (
            src_table == "sputnik_intel"
            and norm_subkind in SUPERSEDE_SUBKINDS
            and norm_sleeve
            and norm_symbol
            and effective_status == "active"
        ):
            self._apply_supersede(
                doc_id=doc_id,
                sleeve_id=norm_sleeve,
                symbol=norm_symbol,
                subkind=norm_subkind,
                published_at=pub_iso,
                now_iso=now_iso,
            )

        # 可选轻量向量计算：同 content_hash + embed_model 命中缓存绝不重复请求
        if self.embed_client.enabled:
            self._ensure_vector(doc_id, f"{clean_title}\n{clean_body}", digest, now_iso)

        self.db._conn.commit()
        row = self.db.fetchone("SELECT * FROM memory_docs WHERE doc_id = ?", (doc_id,))
        assert row is not None
        return row

    def _apply_supersede(
        self,
        *,
        doc_id: str,
        sleeve_id: str,
        symbol: str,
        subkind: str,
        published_at: str,
        now_iso: str,
    ) -> None:
        peers = self.db.fetchall(
            """SELECT doc_id, published_at FROM memory_docs
               WHERE source_table = 'sputnik_intel'
                 AND sleeve_id = ?
                 AND symbol = ?
                 AND subkind = ?
                 AND status = 'active'
                 AND doc_id != ?""",
            (sleeve_id, symbol, subkind, doc_id),
        )
        has_newer = False
        for peer in peers:
            peer_pub = str(peer.get("published_at") or "")
            if peer_pub > published_at:
                has_newer = True
            elif peer_pub < published_at:
                self.db._conn.execute(
                    "UPDATE memory_docs SET status = 'superseded', updated_at = ? WHERE doc_id = ?",
                    (now_iso, peer["doc_id"]),
                )
        if has_newer:
            self.db._conn.execute(
                "UPDATE memory_docs SET status = 'superseded', updated_at = ? WHERE doc_id = ?",
                (now_iso, doc_id),
            )

    def _ensure_vector(self, doc_id: str, text: str, digest: str, now_iso: str) -> None:
        model = self.embed_client.model_name
        cached = self.db.fetchone(
            "SELECT embed_model, content_hash FROM memory_vectors WHERE doc_id = ?",
            (doc_id,),
        )
        if cached and cached.get("embed_model") == model and cached.get("content_hash") == digest:
            return
        vec = self.embed_client.embed(text)
        if not vec:
            return
        blob = pack_vector(vec)
        self.db._conn.execute(
            """INSERT OR REPLACE INTO memory_vectors (
                 doc_id, embed_model, dim, vec_blob, content_hash, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (doc_id, model, len(vec), blob, digest, now_iso),
        )

    def index_sputnik_intel(
        self,
        row: dict[str, Any],
        *,
        valid_until: Any = None,
        window_end: Any = None,
        champion_id: str | None = None,
        regime_tag: str | None = None,
    ) -> dict[str, Any]:
        doc_id = f"sputnik_intel:{row['id']}"
        existing = self.db.fetchone("SELECT * FROM memory_docs WHERE doc_id = ?", (doc_id,))
        eff_champ = champion_id if champion_id is not None else (existing.get("champion_id") if existing else None)
        eff_regime = regime_tag if regime_tag is not None else (existing.get("regime_tag") if existing else None)
        eff_valid = valid_until if valid_until is not None else (existing.get("valid_until") if existing else None)
        eff_win = window_end if window_end is not None else (existing.get("window_end") if existing else None)
        return self.upsert_doc(
            source_table="sputnik_intel",
            source_id=row["id"],
            sleeve_id=row.get("sleeve_id"),
            symbol=row.get("symbol"),
            kind="sputnik_intel",
            subkind=row.get("kind"),
            title=str(row.get("title") or ""),
            body=str(row.get("body") or ""),
            published_at=row.get("published_at") or row.get("created_at"),
            created_at=row.get("created_at"),
            valid_until=eff_valid,
            window_end=eff_win,
            status="active",
            champion_id=eff_champ,
            regime_tag=eff_regime,
        )

    def index_failure_memory(
        self,
        row: dict[str, Any],
        *,
        champion_id: str | None = None,
        regime_tag: str | None = None,
    ) -> dict[str, Any]:
        doc_id = f"memories:{row['id']}"
        existing = self.db.fetchone("SELECT * FROM memory_docs WHERE doc_id = ?", (doc_id,))
        cond_raw = row.get("conditions")
        cond: dict[str, Any] = {}
        if isinstance(cond_raw, dict):
            cond = cond_raw
        elif isinstance(cond_raw, str) and cond_raw.strip():
            try:
                loaded = json.loads(cond_raw)
                if isinstance(loaded, dict):
                    cond = loaded
            except json.JSONDecodeError:
                cond = {}
        symbol = cond.get("symbol")
        pub_at = cond.get("observed_at") or row.get("created")
        win_end = cond.get("window_end") or (existing.get("window_end") if existing else None)
        eff_champ = (
            champion_id
            or cond.get("champion_id")
            or (existing.get("champion_id") if existing else None)
        )
        eff_regime = (
            regime_tag
            or cond.get("regime_tag")
            or (row.get("market_state") if str(row.get("market_state") or "").strip() not in {"", "unknown"} else None)
            or (existing.get("regime_tag") if existing else None)
        )
        parts = [
            str(row.get("why") or "").strip(),
            str(row.get("reason") or "").strip(),
            str(row.get("factor_id") or "").strip(),
        ]
        body = " · ".join(part for part in parts if part) or str(row.get("title") or "")
        return self.upsert_doc(
            source_table="memories",
            source_id=row["id"],
            sleeve_id=row.get("sleeve_id"),
            symbol=symbol,
            kind="failure_memory",
            subkind=row.get("kind") or "failure",
            title=str(row.get("title") or row.get("reason") or "失败教训"),
            body=body,
            published_at=pub_at,
            created_at=row.get("created"),
            valid_until=existing.get("valid_until") if existing else None,
            window_end=win_end,
            status="active",
            champion_id=eff_champ,
            regime_tag=eff_regime,
        )

    def index_coaching(self, row: dict[str, Any]) -> dict[str, Any]:
        retired = str(row.get("status") or "").strip().lower() == "retired"
        body = str(row.get("body") or "").strip()
        return self.upsert_doc(
            source_table="coaching",
            source_id=row["id"],
            sleeve_id=None,
            symbol=None,
            kind="coaching",
            subkind=row.get("kind") or "process",
            title=body[:80] or "调教",
            body=body,
            published_at=row.get("created"),
            created_at=row.get("created"),
            valid_until=None,
            status="expired" if retired else "active",
        )

    def index_pulse_memory(self, row: dict[str, Any]) -> dict[str, Any]:
        return self.upsert_doc(
            source_table="pulse_memories",
            source_id=row["id"],
            sleeve_id=None,
            symbol=None,
            kind="pulse_memory",
            subkind="note",
            title=str(row.get("title") or "便签"),
            body=str(row.get("body") or ""),
            published_at=row.get("created"),
            created_at=row.get("created"),
            valid_until=None,
            status="active",
        )

    def delete_doc(self, source_table: str, source_id: str | int) -> None:
        doc_id = f"{source_table}:{source_id}"
        self.db._conn.execute("DELETE FROM memory_docs WHERE doc_id = ?", (doc_id,))
        self.db._conn.execute("DELETE FROM memory_fts WHERE doc_id = ?", (doc_id,))
        self.db._conn.execute("DELETE FROM memory_vectors WHERE doc_id = ?", (doc_id,))
        self.db._conn.commit()

    def sync_from_db(self) -> dict[str, int]:
        """幂等将现有 sputnik_intel / memories / coaching / pulse_memories 增量同步入索引。"""
        counts = {"sputnik_intel": 0, "memories": 0, "coaching": 0, "pulse_memories": 0}
        existing_map = {
            str(row["doc_id"]): row
            for row in self.db.fetchall("SELECT doc_id, content_hash, status FROM memory_docs")
        }
        vec_map: dict[str, tuple[str, str]] = {}
        if self.embed_client.enabled:
            vec_map = {
                str(row["doc_id"]): (str(row["embed_model"]), str(row["content_hash"]))
                for row in self.db.fetchall("SELECT doc_id, embed_model, content_hash FROM memory_vectors")
            }

        def _needs_sync(doc_id: str, digest: str, expected_status: str | None = None) -> bool:
            cur = existing_map.get(doc_id)
            if cur is None:
                return True
            if str(cur.get("content_hash") or "") != digest:
                return True
            if expected_status is not None and str(cur.get("status") or "") != expected_status:
                return True
            if self.embed_client.enabled:
                cached = vec_map.get(doc_id)
                if cached != (self.embed_client.model_name, digest):
                    return True
            return False

        for row in self.db.fetchall("SELECT * FROM sputnik_intel ORDER BY id ASC"):
            doc_id = f"sputnik_intel:{row['id']}"
            digest = content_digest(str(row.get("title") or ""), str(row.get("body") or ""))
            if _needs_sync(doc_id, digest):
                self.index_sputnik_intel(row)
                counts["sputnik_intel"] += 1

        for row in self.db.fetchall("SELECT * FROM memories ORDER BY id ASC"):
            doc_id = f"memories:{row['id']}"
            parts = [
                str(row.get("why") or "").strip(),
                str(row.get("reason") or "").strip(),
                str(row.get("factor_id") or "").strip(),
            ]
            body = " · ".join(part for part in parts if part) or str(row.get("title") or "")
            title = str(row.get("title") or row.get("reason") or "失败教训")
            digest = content_digest(title, body)
            if _needs_sync(doc_id, digest):
                self.index_failure_memory(row)
                counts["memories"] += 1

        for row in self.db.fetchall("SELECT * FROM coaching ORDER BY id ASC"):
            doc_id = f"coaching:{row['id']}"
            body = str(row.get("body") or "").strip()
            expected_status = "expired" if str(row.get("status") or "").lower() == "retired" else "active"
            digest = content_digest(body[:80] or "调教", body)
            if _needs_sync(doc_id, digest, expected_status=expected_status):
                self.index_coaching(row)
                counts["coaching"] += 1

        for row in self.db.fetchall("SELECT * FROM pulse_memories ORDER BY id ASC"):
            doc_id = f"pulse_memories:{row['id']}"
            digest = content_digest(str(row.get("title") or "便签"), str(row.get("body") or ""))
            if _needs_sync(doc_id, digest):
                self.index_pulse_memory(row)
                counts["pulse_memories"] += 1

        return counts

    def search(
        self,
        query: str = "",
        *,
        sleeve_id: str | None = None,
        symbol: str | None = None,
        kinds: Sequence[str] | None = None,
        as_of: Any = None,
        limit: int = 6,
        include_expired: bool = False,
        include_superseded: bool = False,
        include_global_coaching: bool = True,
        current_regime: str | None = None,
        current_champion_id: str | None = None,
        now: Any = None,
    ) -> list[dict[str, Any]]:
        """SQL 硬过滤 -> FTS5 + 可选向量 RRF 融合 -> 分级新鲜度衰减 -> 漂移与换冠核验。"""

        cap = max(1, min(int(limit or 6), 50))
        sid = str(sleeve_id or "").strip() or None
        sym = str(symbol or "").strip().upper() or None
        cutoff = normalize_as_of_bound(as_of)
        ref_iso = cutoff or normalize_as_of_bound(now) or utcnow_iso()

        # 第 1 步：SQL 硬过滤（先锁资产线、标的、防前视 as_of、状态与有效期）
        clauses = ["1=1"]
        params: list[Any] = []

        if sid:
            if include_global_coaching:
                clauses.append("(sleeve_id = ? OR (kind = 'coaching' AND sleeve_id IS NULL))")
                params.append(sid)
            else:
                clauses.append("sleeve_id = ?")
                params.append(sid)

        if sym:
            clauses.append("(symbol = ? OR symbol IS NULL)")
            params.append(sym)

        if kinds:
            clean_kinds = [str(k).strip() for k in kinds if str(k).strip()]
            if clean_kinds:
                placeholders = ",".join("?" for _ in clean_kinds)
                clauses.append(f"kind IN ({placeholders})")
                params.extend(clean_kinds)

        if cutoff:
            clauses.append("published_at <= ?")
            params.append(cutoff)
            clauses.append("(window_end IS NULL OR window_end <= ?)")
            params.append(cutoff)

        # 状态过滤：历史 as_of 查询严格遵循时点可见性（PIT），不让未来才发布的新版本反过来隐藏或剧透历史文档
        pit_supersede_clause = (
            "(status = 'superseded' AND NOT EXISTS ("
            "SELECT 1 FROM memory_docs AS newer "
            "WHERE newer.source_table = memory_docs.source_table "
            "AND newer.sleeve_id IS memory_docs.sleeve_id "
            "AND newer.symbol IS memory_docs.symbol "
            "AND newer.subkind IS memory_docs.subkind "
            "AND newer.doc_id != memory_docs.doc_id "
            "AND newer.published_at > memory_docs.published_at "
            "AND newer.published_at <= ?"
            "))"
        )
        if cutoff and not include_superseded:
            status_parts = ["status = 'active'", pit_supersede_clause]
            params.append(cutoff)
            if include_expired:
                status_parts.append("status = 'expired'")
            clauses.append("(" + " OR ".join(status_parts) + ")")
        else:
            allowed_statuses = ["active"]
            if include_superseded:
                allowed_statuses.append("superseded")
            if include_expired:
                allowed_statuses.append("expired")
            status_placeholders = ",".join("?" for _ in allowed_statuses)
            clauses.append(f"status IN ({status_placeholders})")
            params.extend(allowed_statuses)

        if not include_expired:
            clauses.append("(valid_until IS NULL OR valid_until >= ?)")
            params.append(ref_iso)

        sql = (
            "SELECT * FROM memory_docs WHERE "
            + " AND ".join(clauses)
            + " ORDER BY published_at DESC, updated_at DESC LIMIT 400"
        )
        rows = self.db.fetchall(sql, tuple(params))
        if not rows:
            return []
        # 若在 as_of 历史时点下，某文档虽在未来被替代但在 as_of 当时仍是最新版本，将其视图状态还原为 active
        if cutoff:
            superseded_ids = [str(r["doc_id"]) for r in rows if str(r.get("status") or "") == "superseded"]
            if superseded_ids:
                if not include_superseded:
                    # 主查询的 NOT EXISTS 已保证返回的 superseded 行在 cutoff 时点尚未被替代，无需二次查库
                    superseded_in_pit: set[str] = set()
                else:
                    placeholders = ",".join("?" for _ in superseded_ids)
                    pit_hits = self.db.fetchall(
                        f"""SELECT d.doc_id FROM memory_docs AS d
                            WHERE d.doc_id IN ({placeholders})
                              AND EXISTS (
                                SELECT 1 FROM memory_docs AS newer
                                WHERE newer.source_table = d.source_table
                                  AND newer.sleeve_id IS d.sleeve_id
                                  AND newer.symbol IS d.symbol
                                  AND newer.subkind IS d.subkind
                                  AND newer.doc_id != d.doc_id
                                  AND newer.published_at > d.published_at
                                  AND newer.published_at <= ?
                              )""",
                        (*superseded_ids, cutoff),
                    )
                    superseded_in_pit = {str(hit["doc_id"]) for hit in pit_hits}
                fixed_rows: list[dict[str, Any]] = []
                for r in rows:
                    item = dict(r)
                    if str(item.get("status") or "") == "superseded" and str(item["doc_id"]) not in superseded_in_pit:
                        item["status"] = "active"
                    fixed_rows.append(item)
                rows = fixed_rows
        candidates: dict[str, dict[str, Any]] = {str(row["doc_id"]): row for row in rows}

        # 第 2 步：FTS5 BM25 + 可选向量余弦相似度 RRF 融合 + 时间衰减
        clean_q = " ".join(str(query or "").split())
        scored: list[tuple[float, str, str]] = []

        if clean_q:
            fts_ranks: dict[str, int] = {}
            expr = _fts_match_expr(clean_q)
            if expr:
                try:
                    fts_rows = self.db.fetchall(
                        "SELECT doc_id, bm25(memory_fts) AS rank_score "
                        "FROM memory_fts WHERE memory_fts MATCH ? "
                        "ORDER BY bm25(memory_fts) ASC LIMIT 200",
                        (expr,),
                    )
                except Exception:  # noqa: BLE001
                    fts_rows = []
                pos = 0
                for item in fts_rows:
                    did = str(item.get("doc_id") or "")
                    if did in candidates and did not in fts_ranks:
                        pos += 1
                        fts_ranks[did] = pos

            vec_ranks: dict[str, int] = {}
            if self.embed_client.enabled:
                q_vec = self.embed_client.embed(clean_q)
                if q_vec:
                    q_dim = len(q_vec)
                    cids = list(candidates.keys())
                    placeholders = ",".join("?" for _ in cids)
                    vec_rows = self.db.fetchall(
                        f"SELECT doc_id, dim, vec_blob FROM memory_vectors "
                        f"WHERE embed_model = ? AND dim = ? AND doc_id IN ({placeholders})",
                        (self.embed_client.model_name, q_dim, *cids),
                    )
                    sims: list[tuple[float, str]] = []
                    for vrow in vec_rows:
                        did = str(vrow.get("doc_id") or "")
                        blob = vrow.get("vec_blob")
                        if not isinstance(blob, (bytes, bytearray)):
                            continue
                        d_vec = unpack_vector(bytes(blob), int(vrow.get("dim") or 0))
                        sim = cosine_similarity(q_vec, d_vec)
                        if sim > 0.05:
                            sims.append((sim, did))
                    sims.sort(key=lambda pair: pair[0], reverse=True)
                    for rank_idx, (_sim, did) in enumerate(sims, start=1):
                        vec_ranks[did] = rank_idx

            matched_ids = set(fts_ranks.keys()) | set(vec_ranks.keys())
            if not matched_ids:
                return []

            for did in matched_ids:
                rrf = 0.0
                if did in fts_ranks:
                    rrf += 1.0 / (RRF_K + fts_ranks[did])
                if did in vec_ranks:
                    rrf += 1.0 / (RRF_K + vec_ranks[did])
                doc = candidates[did]
                decay = _decay_factor(
                    str(doc.get("kind") or ""),
                    doc.get("subkind"),
                    str(doc.get("published_at") or ""),
                    ref_iso,
                )
                mode = "hybrid" if did in vec_ranks else "fts"
                scored.append((round(rrf * decay, 6), did, mode))
        else:
            for idx, row in enumerate(rows):
                did = str(row["doc_id"])
                base = 1.0 / (1.0 + idx * 0.05)
                decay = _decay_factor(
                    str(row.get("kind") or ""),
                    row.get("subkind"),
                    str(row.get("published_at") or ""),
                    ref_iso,
                )
                scored.append((round(base * decay, 6), did, "sql"))

        scored.sort(
            key=lambda item: (item[0], str(candidates[item[1]].get("published_at") or "")),
            reverse=True,
        )

        # 第 3 步：漂移与换冠核验，组装精简卡片
        out: list[dict[str, Any]] = []
        for score, did, match_mode in scored[:cap]:
            doc = candidates[did]
            stale_tags, drift_warnings = evaluate_card_warnings(
                doc,
                ref_iso=ref_iso,
                current_regime=current_regime,
                current_champion_id=current_champion_id,
            )
            out.append(
                {
                    "doc_id": did,
                    "source_table": doc.get("source_table"),
                    "source_id": doc.get("source_id"),
                    "kind": doc.get("kind"),
                    "subkind": doc.get("subkind"),
                    "sleeve_id": doc.get("sleeve_id"),
                    "symbol": doc.get("symbol"),
                    "title": doc.get("title"),
                    "body": _clip_card_body(doc.get("body")),
                    "published_at": doc.get("published_at"),
                    "created_at": doc.get("created_at"),
                    "valid_until": doc.get("valid_until"),
                    "status": doc.get("status"),
                    "score": score,
                    "match_mode": match_mode,
                    "stale_tags": stale_tags,
                    "drift_warnings": drift_warnings,
                    "promotion_eligible": False,
                }
            )
        return out
