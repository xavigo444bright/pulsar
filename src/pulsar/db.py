from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  backend TEXT NOT NULL,
  request TEXT NOT NULL,
  response TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS factors (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  family TEXT NOT NULL,
  spec TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hypotheses (
  id TEXT PRIMARY KEY,
  factor_id TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT NOT NULL,
  status TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  factor_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  market_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  metrics TEXT NOT NULL,
  passed INTEGER NOT NULL,
  created TEXT NOT NULL,
  run_id TEXT
);
CREATE TABLE IF NOT EXISTS promotions (
  factor_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  state TEXT NOT NULL,
  reason TEXT NOT NULL,
  updated TEXT NOT NULL,
  PRIMARY KEY (factor_id, sleeve_id)
);
CREATE TABLE IF NOT EXISTS memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  factor_id TEXT,
  sleeve_id TEXT,
  title TEXT NOT NULL,
  reason TEXT NOT NULL,
  kind TEXT,
  family TEXT,
  params TEXT,
  why TEXT,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY,
  market_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,
  quantity REAL NOT NULL,
  price REAL NOT NULL,
  fee REAL NOT NULL,
  mode TEXT NOT NULL,
  factor_id TEXT,
  sleeve_id TEXT,
  asteroid_id TEXT,
  tape TEXT,
  ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  book TEXT NOT NULL,
  kind TEXT NOT NULL,
  detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS harness_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sleeve_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  spec TEXT NOT NULL,
  parent_version INTEGER,
  reason TEXT NOT NULL,
  rolled_back INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  UNIQUE(sleeve_id, version)
);
CREATE TABLE IF NOT EXISTS harness_current (
  sleeve_id TEXT PRIMARY KEY,
  version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sleeve_champions (
  sleeve_id TEXT PRIMARY KEY,
  factor_id TEXT NOT NULL,
  holdout REAL,
  season_id TEXT,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_runs (
  id TEXT PRIMARY KEY,
  created TEXT NOT NULL,
  summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grokbot_jobs (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  status TEXT NOT NULL,
  payload TEXT NOT NULL,
  result TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asteroids (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  factor_id TEXT NOT NULL,
  hypothesis TEXT NOT NULL,
  evidence TEXT NOT NULL,
  hypothesis_locked INTEGER NOT NULL DEFAULT 0,
  pinned INTEGER NOT NULL DEFAULT 0,
  legs TEXT,
  style TEXT NOT NULL DEFAULT 'conservative',
  stop_loss_pct REAL,
  take_profit_pct REAL,
  confirmed INTEGER NOT NULL DEFAULT 1,
  assembly_round TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assembly_limit_proposals (
  id TEXT PRIMARY KEY,
  limit_key TEXT NOT NULL,
  from_value INTEGER NOT NULL,
  to_value INTEGER NOT NULL,
  reason TEXT,
  status TEXT NOT NULL,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sandbox_reset_proposals (
  id TEXT PRIMARY KEY,
  sleeve_id TEXT,
  asteroid_id TEXT,
  reason TEXT,
  status TEXT NOT NULL,
  preview TEXT NOT NULL,
  archive_path TEXT,
  archive_sha256 TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_sessions (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  model TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL,
  summary TEXT,
  summary_until INTEGER NOT NULL DEFAULT 0,
  pending TEXT,
  goal TEXT
);
CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  tool TEXT,
  data TEXT,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pulse_memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asteroid_backtests (
  id TEXT PRIMARY KEY,
  asteroid_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  factor_ids TEXT NOT NULL,
  style TEXT NOT NULL,
  metrics TEXT NOT NULL,
  reasons TEXT NOT NULL,
  passed INTEGER NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tape_watch (
  sleeve_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  created TEXT NOT NULL,
  PRIMARY KEY (sleeve_id, symbol)
);
CREATE TABLE IF NOT EXISTS self_improve_stages (
  id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  mode TEXT NOT NULL,
  goal TEXT NOT NULL,
  sleeves TEXT NOT NULL,
  inventory TEXT NOT NULL,
  resources TEXT NOT NULL,
  requested_scopes TEXT NOT NULL,
  granted_scopes TEXT,
  denied_scopes TEXT,
  briefing TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL,
  started TEXT,
  finished TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS self_improve_schedule (
  id TEXT PRIMARY KEY,
  enabled INTEGER NOT NULL DEFAULT 0,
  paused INTEGER NOT NULL DEFAULT 0,
  interval_seconds INTEGER NOT NULL DEFAULT 86400,
  standing_scopes TEXT NOT NULL,
  last_tick TEXT,
  last_stage_id TEXT,
  informed_at TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS self_improve_lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  stage_id TEXT NOT NULL,
  sleeve_id TEXT,
  lesson TEXT NOT NULL,
  evidence TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sentiment_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created TEXT NOT NULL,
  payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS coaching (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  body TEXT NOT NULL,
  source_session_id TEXT,
  status TEXT NOT NULL,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS capability_grants (
  id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  scopes TEXT NOT NULL,
  note TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mcp_plugins (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  command TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_horses (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  family TEXT NOT NULL,
  kind TEXT NOT NULL,
  params TEXT NOT NULL,
  source TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  formula_text TEXT,
  computable INTEGER NOT NULL DEFAULT 1,
  sleeve_id TEXT,
  fetch_status TEXT,
  body TEXT,
  promote_state TEXT,
  promote_origin TEXT,
  dossier TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tape_watch_prefs (
  sleeve_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  hidden INTEGER NOT NULL DEFAULT 0,
  sort_order INTEGER NOT NULL DEFAULT 0,
  updated TEXT NOT NULL,
  PRIMARY KEY (sleeve_id, symbol)
);
CREATE TABLE IF NOT EXISTS sputnik_intel (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sleeve_id TEXT,
  symbol TEXT,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  source TEXT NOT NULL,
  published_at TEXT,
  created_at TEXT NOT NULL
);
"""

MEMORY_INDEX_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_docs (
  doc_id TEXT PRIMARY KEY,
  source_table TEXT NOT NULL,
  source_id TEXT NOT NULL,
  sleeve_id TEXT,
  symbol TEXT,
  kind TEXT NOT NULL,
  subkind TEXT,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  published_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  valid_until TEXT,
  window_end TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  champion_id TEXT,
  regime_tag TEXT,
  content_hash TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_docs_filter
  ON memory_docs(sleeve_id, status, published_at);
CREATE INDEX IF NOT EXISTS idx_memory_docs_source
  ON memory_docs(source_table, source_id);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(doc_id UNINDEXED, tokens);
CREATE TABLE IF NOT EXISTS memory_vectors (
  doc_id TEXT PRIMARY KEY,
  embed_model TEXT NOT NULL,
  dim INTEGER NOT NULL,
  vec_blob BLOB NOT NULL,
  content_hash TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""

PHASE1_EXECUTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_runs (
  run_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  ref_id TEXT,
  status TEXT NOT NULL,
  current_step TEXT,
  checkpoint_json TEXT NOT NULL DEFAULT '{}',
  budget_json TEXT NOT NULL DEFAULT '{}',
  error_code TEXT,
  error_detail TEXT,
  pid INTEGER,
  heartbeat_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_status
  ON agent_runs(status, updated_at);
CREATE INDEX IF NOT EXISTS idx_agent_runs_ref
  ON agent_runs(kind, ref_id);
CREATE TABLE IF NOT EXISTS run_steps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL,
  step_key TEXT NOT NULL,
  label TEXT NOT NULL,
  status TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 1,
  input_hash TEXT,
  output_json TEXT,
  error_code TEXT,
  error_detail TEXT,
  duration_ms INTEGER,
  started_at TEXT,
  finished_at TEXT,
  UNIQUE(run_id, step_key)
);
CREATE TABLE IF NOT EXISTS experiment_cache (
  cache_key TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  symbol TEXT,
  ast_hash TEXT NOT NULL,
  expr_text TEXT NOT NULL,
  hypothesis TEXT,
  as_of TEXT,
  params_json TEXT NOT NULL DEFAULT '{}',
  metrics_json TEXT NOT NULL,
  validation_json TEXT NOT NULL,
  critique_code TEXT NOT NULL,
  passed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_experiment_cache_exp
  ON experiment_cache(experiment_id);
CREATE INDEX IF NOT EXISTS idx_experiment_cache_sleeve
  ON experiment_cache(sleeve_id, passed, created_at);
CREATE TABLE IF NOT EXISTS trial_counters (
  sleeve_id TEXT PRIMARY KEY,
  total_trials INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
"""

PHASE2_SCHEMA = """
CREATE TABLE IF NOT EXISTS market_features (
  sleeve_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  ts TEXT NOT NULL,
  feature_name TEXT NOT NULL,
  value REAL NOT NULL,
  published_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  source TEXT NOT NULL,
  PRIMARY KEY (sleeve_id, symbol, ts, feature_name)
);
CREATE INDEX IF NOT EXISTS idx_market_features_pit
  ON market_features(sleeve_id, feature_name, published_at);
CREATE TABLE IF NOT EXISTS fundamental_pit (
  symbol TEXT NOT NULL,
  metric TEXT NOT NULL,
  period_end TEXT NOT NULL,
  filing_date TEXT NOT NULL,
  value REAL NOT NULL,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (symbol, metric, period_end, filing_date)
);
CREATE INDEX IF NOT EXISTS idx_fundamental_pit_filing
  ON fundamental_pit(symbol, metric, filing_date);
CREATE TABLE IF NOT EXISTS research_hypotheses (
  hypothesis_id TEXT PRIMARY KEY,
  run_id TEXT,
  sleeve_id TEXT NOT NULL,
  eval_mode TEXT NOT NULL,
  rationale TEXT NOT NULL,
  holding_horizon TEXT NOT NULL,
  failure_condition TEXT NOT NULL,
  novelty_note TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experiment_lineage (
  experiment_id TEXT PRIMARY KEY,
  parent_experiment_id TEXT,
  run_id TEXT,
  hypothesis_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  eval_mode TEXT NOT NULL,
  expr_text TEXT NOT NULL,
  canonical_expr TEXT NOT NULL,
  ast_hash TEXT NOT NULL,
  mutation_kind TEXT NOT NULL,
  generation INTEGER NOT NULL DEFAULT 0,
  metrics_json TEXT NOT NULL,
  validation_json TEXT NOT NULL,
  critique_code TEXT NOT NULL,
  critique_zh TEXT NOT NULL,
  max_corr REAL,
  passed INTEGER NOT NULL DEFAULT 0,
  tokens_used INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lineage_sleeve
  ON experiment_lineage(sleeve_id, passed, created_at);
CREATE INDEX IF NOT EXISTS idx_lineage_run
  ON experiment_lineage(run_id, generation);
CREATE INDEX IF NOT EXISTS idx_lineage_parent
  ON experiment_lineage(parent_experiment_id);
"""

PHASE3_SCHEMA = """
CREATE TABLE IF NOT EXISTS eval_runs (
  eval_id TEXT PRIMARY KEY,
  suite TEXT NOT NULL,
  passed INTEGER NOT NULL,
  score_n INTEGER NOT NULL,
  total_n INTEGER NOT NULL,
  summary_zh TEXT NOT NULL,
  cases_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_runs_suite
  ON eval_runs(suite, created_at);
"""

PHASE4_SCHEMA = """
CREATE TABLE IF NOT EXISTS oms_orders (
  client_order_id TEXT PRIMARY KEY,
  sleeve_id TEXT NOT NULL,
  asteroid_id TEXT,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,
  order_type TEXT NOT NULL,
  qty_target REAL NOT NULL,
  qty_filled REAL NOT NULL DEFAULT 0.0,
  limit_price REAL,
  avg_fill_price REAL,
  expected_mid REAL,
  expected_cost_bps REAL,
  realized_cost_bps REAL,
  status TEXT NOT NULL,
  parent_batch_id TEXT,
  slice_index INTEGER NOT NULL DEFAULT 0,
  sandbox TEXT NOT NULL DEFAULT 'second',
  reason TEXT,
  meta_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oms_orders_sleeve_created
  ON oms_orders(sleeve_id, created_at);
CREATE INDEX IF NOT EXISTS idx_oms_orders_status_sleeve
  ON oms_orders(status, sleeve_id);
CREATE TABLE IF NOT EXISTS oms_fills (
  fill_id TEXT PRIMARY KEY,
  client_order_id TEXT NOT NULL,
  sleeve_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,
  quantity REAL NOT NULL,
  price REAL NOT NULL,
  fee REAL NOT NULL DEFAULT 0.0,
  liquidity_role TEXT NOT NULL,
  slippage_bps REAL NOT NULL DEFAULT 0.0,
  fill_ts TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oms_fills_sleeve_ts
  ON oms_fills(sleeve_id, fill_ts);
CREATE INDEX IF NOT EXISTS idx_oms_fills_client
  ON oms_fills(client_order_id);
CREATE TABLE IF NOT EXISTS reconciliation_events (
  event_id TEXT PRIMARY KEY,
  sleeve_id TEXT NOT NULL,
  status TEXT NOT NULL,
  local_cash REAL,
  ref_cash REAL,
  cash_diff_pct REAL,
  max_qty_diff REAL,
  discrepancies_json TEXT NOT NULL DEFAULT '[]',
  kill_tripped INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reconcile_events_sleeve_created
  ON reconciliation_events(sleeve_id, created_at);
"""


def _grant_public(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    raw = row.get("scopes")
    if isinstance(raw, str) and raw:
        try:
            loaded = json.loads(raw)
            out["scopes"] = loaded if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            out["scopes"] = []
    elif not isinstance(raw, list):
        out["scopes"] = []
    return out


def _message_public(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    raw = row.get("data")
    if isinstance(raw, str) and raw:
        try:
            out["data"] = json.loads(raw)
        except json.JSONDecodeError:
            out["data"] = {"raw": raw}
    elif raw in (None, ""):
        out["data"] = None
    return out


GOAL_STATUSES = frozenset({"proposed", "running", "paused", "done"})


def _parse_chat_goal(raw: Any) -> dict[str, Any] | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, dict):
        data = dict(raw)
    elif isinstance(raw, str):
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(loaded, dict):
            return None
        data = loaded
    else:
        return None
    text = " ".join(str(data.get("text") or "").split())
    status = str(data.get("status") or "").strip()
    if not text or status not in GOAL_STATUSES:
        return None
    checklist = data.get("checklist")
    if not isinstance(checklist, list):
        checklist = []
    checkpoint = data.get("checkpoint")
    if checkpoint is not None and not isinstance(checkpoint, dict):
        checkpoint = {"note": str(checkpoint)}
    resources = data.get("resources")
    if not isinstance(resources, dict):
        resources = {}
    updated = str(data.get("updated") or "").strip()
    return {
        "text": text[:480],
        "status": status,
        "checklist": checklist,
        "checkpoint": checkpoint,
        "resources": resources,
        "updated": updated,
    }


def _chat_session_public(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    out["goal"] = _parse_chat_goal(row.get("goal"))
    return out


def _backtest_public(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for key in ("metrics", "reasons", "factor_ids"):
        raw = row.get(key)
        if isinstance(raw, str):
            try:
                out[key] = json.loads(raw)
            except json.JSONDecodeError:
                out[key] = [] if key != "metrics" else {}
    out["passed"] = bool(row.get("passed"))
    return out


def _stage_public(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for key in ("sleeves", "inventory", "resources", "requested_scopes", "granted_scopes", "denied_scopes", "briefing"):
        raw = row.get(key)
        if isinstance(raw, str) and raw:
            try:
                out[key] = json.loads(raw)
            except json.JSONDecodeError:
                out[key] = raw
        elif raw in (None, ""):
            out[key] = [] if key.endswith("scopes") or key == "sleeves" else None
    out["cancel_requested"] = bool(int(out.get("cancel_requested") or 0))
    return out


def _schedule_public(row: dict[str, Any] | None) -> dict[str, Any]:
    data = dict(row or {})
    raw = data.get("standing_scopes")
    if isinstance(raw, str) and raw:
        try:
            loaded = json.loads(raw)
            data["standing_scopes"] = loaded if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            data["standing_scopes"] = []
    elif not isinstance(raw, list):
        data["standing_scopes"] = []
    data["enabled"] = bool(int(data.get("enabled") or 0))
    data["paused"] = bool(int(data.get("paused") or 0))
    try:
        data["interval_seconds"] = int(data.get("interval_seconds") or 86400)
    except (TypeError, ValueError):
        data["interval_seconds"] = 86400
    return data


def _job_public(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    try:
        out["payload"] = json.loads(row["payload"]) if row.get("payload") else {}
    except (TypeError, json.JSONDecodeError):
        out["payload"] = {}
    if row.get("result"):
        try:
            out["result"] = json.loads(row["result"])
        except (TypeError, json.JSONDecodeError):
            out["result"] = {"raw": row["result"]}
    return out


def _freeze_row(row: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(row or {})
    spec = out.get("spec")
    if isinstance(spec, str):
        try:
            out["spec"] = json.loads(spec)
        except json.JSONDecodeError:
            out["spec"] = {}
    pending = out.get("pending")
    if isinstance(pending, str) and pending:
        try:
            out["pending"] = json.loads(pending)
        except json.JSONDecodeError:
            out["pending"] = None
    elif not pending:
        out["pending"] = None
    return out


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class _LockedCursor:
    def __init__(self, cursor: sqlite3.Cursor, lock: threading.RLock) -> None:
        self._cursor = cursor
        self._lock = lock

    def fetchone(self) -> Any:
        with self._lock:
            return self._cursor.fetchone()

    def fetchall(self) -> list[Any]:
        with self._lock:
            return self._cursor.fetchall()

    def fetchmany(self, size: int | None = None) -> list[Any]:
        with self._lock:
            return self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)

    def __iter__(self) -> Any:
        with self._lock:
            return iter(self._cursor.fetchall())

    def __getattr__(self, name: str) -> Any:
        return getattr(self._cursor, name)


class _LockedConnection:
    """串行化同一 SQLite 连接上的跨线程读写，避免后台续跑线程与请求线程竞争。"""

    def __init__(self, conn: sqlite3.Connection, lock: threading.RLock) -> None:
        self._conn = conn
        self._lock = lock

    def execute(self, sql: str, params: Any = ()) -> _LockedCursor:
        with self._lock:
            return _LockedCursor(self._conn.execute(sql, params), self._lock)

    def executemany(self, sql: str, seq: Any) -> _LockedCursor:
        with self._lock:
            return _LockedCursor(self._conn.executemany(sql, seq), self._lock)

    def executescript(self, sql: str) -> _LockedCursor:
        with self._lock:
            return _LockedCursor(self._conn.executescript(sql), self._lock)

    def commit(self) -> None:
        with self._lock:
            self._conn.commit()

    def rollback(self) -> None:
        with self._lock:
            self._conn.rollback()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        raw_conn = sqlite3.connect(path, check_same_thread=False)
        raw_conn.row_factory = sqlite3.Row
        raw_conn.execute("PRAGMA busy_timeout=5000")
        self._conn: Any = _LockedConnection(raw_conn, self._lock)
        self._conn.executescript(SCHEMA)
        self._conn.executescript(MEMORY_INDEX_SCHEMA)
        self._conn.executescript(PHASE1_EXECUTION_SCHEMA)
        self._conn.executescript(PHASE2_SCHEMA)
        self._conn.executescript(PHASE3_SCHEMA)
        self._conn.executescript(PHASE4_SCHEMA)
        self._migrate()
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {row[1] for row in rows}

    def _add_column(self, table: str, name: str, ddl: str, cols: set[str]) -> None:
        if name in cols:
            return
        try:
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise
        cols.add(name)

    def _migrate(self) -> None:
        promo_cols = self._columns("promotions")
        if "sleeve_id" not in promo_cols:
            self._conn.executescript(
                """
                ALTER TABLE promotions RENAME TO promotions_legacy;
                CREATE TABLE promotions (
                  factor_id TEXT NOT NULL,
                  sleeve_id TEXT NOT NULL,
                  state TEXT NOT NULL,
                  reason TEXT NOT NULL,
                  updated TEXT NOT NULL,
                  PRIMARY KEY (factor_id, sleeve_id)
                );
                INSERT INTO promotions (factor_id, sleeve_id, state, reason, updated)
                SELECT factor_id, 'crypto_spot', state, reason, updated FROM promotions_legacy;
                DROP TABLE promotions_legacy;
                """
            )
        eval_cols = self._columns("evaluations")
        if "sleeve_id" not in eval_cols:
            self._conn.execute("ALTER TABLE evaluations ADD COLUMN sleeve_id TEXT NOT NULL DEFAULT 'crypto_spot'")
            eval_cols.add("sleeve_id")
        if "run_id" not in eval_cols:
            self._conn.execute("ALTER TABLE evaluations ADD COLUMN run_id TEXT")
        order_cols = self._columns("orders")
        if "sleeve_id" not in order_cols:
            self._conn.execute("ALTER TABLE orders ADD COLUMN sleeve_id TEXT")
        mem_cols = self._columns("memories")
        self._add_column("memories", "sleeve_id", "sleeve_id TEXT", mem_cols)
        self._add_column("memories", "kind", "kind TEXT", mem_cols)
        self._add_column("memories", "family", "family TEXT", mem_cols)
        self._add_column("memories", "params", "params TEXT", mem_cols)
        self._add_column("memories", "why", "why TEXT", mem_cols)
        self._add_column("memories", "market_state", "market_state TEXT", mem_cols)
        self._add_column("memories", "conditions", "conditions TEXT", mem_cols)
        if "asteroids" not in {row[0] for row in self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}:
            self._conn.executescript(
                """
                CREATE TABLE asteroids (
                  id TEXT PRIMARY KEY,
                  name TEXT NOT NULL,
                  sleeve_id TEXT NOT NULL,
                  factor_id TEXT NOT NULL,
                  hypothesis TEXT NOT NULL,
                  evidence TEXT NOT NULL,
                  hypothesis_locked INTEGER NOT NULL DEFAULT 0,
                  pinned INTEGER NOT NULL DEFAULT 0,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL,
                  UNIQUE(factor_id, sleeve_id)
                );
                """
            )
        ast_cols = self._columns("asteroids")
        if "pinned" not in ast_cols:
            self._conn.execute("ALTER TABLE asteroids ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
            ast_cols.add("pinned")
        order_cols = self._columns("orders")
        if "asteroid_id" not in order_cols:
            self._conn.execute("ALTER TABLE orders ADD COLUMN asteroid_id TEXT")
        if "tape" not in order_cols:
            self._conn.execute("ALTER TABLE orders ADD COLUMN tape TEXT")
        self._conn.execute(
            """UPDATE orders SET asteroid_id = 'ast_' || factor_id || '_' || sleeve_id
               WHERE asteroid_id IS NULL AND factor_id IS NOT NULL AND sleeve_id IS NOT NULL"""
        )
        self._migrate_asteroid_strategy()
        tables = {row[0] for row in self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "grokbot_jobs" not in tables:
            self._conn.execute(
                """CREATE TABLE grokbot_jobs (
                  id TEXT PRIMARY KEY,
                  kind TEXT NOT NULL,
                  status TEXT NOT NULL,
                  payload TEXT NOT NULL,
                  result TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        self._migrate_agent_surface()

    def _asteroid_pair_unique(self) -> bool:
        for row in self._conn.execute("PRAGMA index_list(asteroids)"):
            unique = bool(row[2])
            name = row[1]
            if not unique:
                continue
            cols = [item[2] for item in self._conn.execute(f"PRAGMA index_info('{name}')")]
            if set(cols) == {"factor_id", "sleeve_id"}:
                return True
        return False

    def _migrate_asteroid_strategy(self) -> None:
        cols = self._columns("asteroids")
        for name, ddl in (
            ("legs", "ALTER TABLE asteroids ADD COLUMN legs TEXT"),
            ("style", "ALTER TABLE asteroids ADD COLUMN style TEXT NOT NULL DEFAULT 'conservative'"),
            ("stop_loss_pct", "ALTER TABLE asteroids ADD COLUMN stop_loss_pct REAL"),
            ("take_profit_pct", "ALTER TABLE asteroids ADD COLUMN take_profit_pct REAL"),
        ):
            if name not in cols:
                self._conn.execute(ddl)
                cols.add(name)
        self._conn.execute(
            """UPDATE asteroids SET legs = json_array(factor_id)
               WHERE legs IS NULL OR trim(legs) = ''"""
        )
        if not self._asteroid_pair_unique():
            return
        self._conn.executescript(
            """
            CREATE TABLE asteroids_v2 (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              sleeve_id TEXT NOT NULL,
              factor_id TEXT NOT NULL,
              hypothesis TEXT NOT NULL,
              evidence TEXT NOT NULL,
              hypothesis_locked INTEGER NOT NULL DEFAULT 0,
              pinned INTEGER NOT NULL DEFAULT 0,
              legs TEXT,
              style TEXT NOT NULL DEFAULT 'conservative',
              stop_loss_pct REAL,
              take_profit_pct REAL,
              created TEXT NOT NULL,
              updated TEXT NOT NULL
            );
            INSERT INTO asteroids_v2 (
              id, name, sleeve_id, factor_id, hypothesis, evidence,
              hypothesis_locked, pinned, legs, style, stop_loss_pct, take_profit_pct, created, updated
            )
            SELECT id, name, sleeve_id, factor_id, hypothesis, evidence,
              hypothesis_locked, pinned, legs, style, stop_loss_pct, take_profit_pct, created, updated
            FROM asteroids;
            DROP TABLE asteroids;
            ALTER TABLE asteroids_v2 RENAME TO asteroids;
            """
        )

    def _migrate_agent_surface(self) -> None:
        tables = {row[0] for row in self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "chat_sessions" not in tables:
            self._conn.execute(
                """CREATE TABLE chat_sessions (
                  id TEXT PRIMARY KEY,
                  title TEXT NOT NULL,
                  model TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "chat_messages" not in tables:
            self._conn.execute(
                """CREATE TABLE chat_messages (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  session_id TEXT NOT NULL,
                  role TEXT NOT NULL,
                  content TEXT NOT NULL,
                  tool TEXT,
                  data TEXT,
                  created TEXT NOT NULL
                )"""
            )
        if "pulse_memories" not in tables:
            self._conn.execute(
                """CREATE TABLE pulse_memories (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  title TEXT NOT NULL,
                  body TEXT NOT NULL,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "asteroid_backtests" not in tables:
            self._conn.execute(
                """CREATE TABLE asteroid_backtests (
                  id TEXT PRIMARY KEY,
                  asteroid_id TEXT NOT NULL,
                  sleeve_id TEXT NOT NULL,
                  factor_ids TEXT NOT NULL,
                  style TEXT NOT NULL,
                  metrics TEXT NOT NULL,
                  reasons TEXT NOT NULL,
                  passed INTEGER NOT NULL,
                  created TEXT NOT NULL
                )"""
            )
        if "tape_watch" not in tables:
            self._conn.execute(
                """CREATE TABLE tape_watch (
                  sleeve_id TEXT NOT NULL,
                  symbol TEXT NOT NULL,
                  created TEXT NOT NULL,
                  PRIMARY KEY (sleeve_id, symbol)
                )"""
            )
        if "self_improve_stages" not in tables:
            self._conn.execute(
                """CREATE TABLE self_improve_stages (
                  id TEXT PRIMARY KEY,
                  status TEXT NOT NULL,
                  mode TEXT NOT NULL,
                  goal TEXT NOT NULL,
                  sleeves TEXT NOT NULL,
                  inventory TEXT NOT NULL,
                  resources TEXT NOT NULL,
                  requested_scopes TEXT NOT NULL,
                  granted_scopes TEXT,
                  denied_scopes TEXT,
                  briefing TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL,
                  started TEXT,
                  finished TEXT
                )"""
            )
            tables.add("self_improve_stages")
        stage_cols = self._columns("self_improve_stages")
        self._add_column(
            "self_improve_stages",
            "cancel_requested",
            "cancel_requested INTEGER NOT NULL DEFAULT 0",
            stage_cols,
        )
        if "self_improve_schedule" not in tables:
            self._conn.execute(
                """CREATE TABLE self_improve_schedule (
                  id TEXT PRIMARY KEY,
                  enabled INTEGER NOT NULL DEFAULT 0,
                  paused INTEGER NOT NULL DEFAULT 0,
                  interval_seconds INTEGER NOT NULL DEFAULT 86400,
                  standing_scopes TEXT NOT NULL,
                  last_tick TEXT,
                  last_stage_id TEXT,
                  informed_at TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
            tables.add("self_improve_schedule")
        if "self_improve_lessons" not in tables:
            self._conn.execute(
                """CREATE TABLE self_improve_lessons (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  stage_id TEXT NOT NULL,
                  sleeve_id TEXT,
                  lesson TEXT NOT NULL,
                  evidence TEXT NOT NULL,
                  created TEXT NOT NULL
                )"""
            )
        if "sentiment_snapshots" not in tables:
            self._conn.execute(
                """CREATE TABLE sentiment_snapshots (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  created TEXT NOT NULL,
                  payload TEXT NOT NULL
                )"""
            )
        if "coaching" not in tables:
            self._conn.execute(
                """CREATE TABLE coaching (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  kind TEXT NOT NULL,
                  body TEXT NOT NULL,
                  source_session_id TEXT,
                  status TEXT NOT NULL,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "capability_grants" not in tables:
            self._conn.execute(
                """CREATE TABLE capability_grants (
                  id TEXT PRIMARY KEY,
                  status TEXT NOT NULL,
                  scopes TEXT NOT NULL,
                  note TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "mcp_plugins" not in tables:
            self._conn.execute(
                """CREATE TABLE mcp_plugins (
                  id TEXT PRIMARY KEY,
                  name TEXT NOT NULL,
                  command TEXT NOT NULL,
                  status TEXT NOT NULL,
                  note TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "catalog_horses" not in tables:
            self._conn.execute(
                """CREATE TABLE catalog_horses (
                  id TEXT PRIMARY KEY,
                  name TEXT NOT NULL,
                  family TEXT NOT NULL,
                  kind TEXT NOT NULL,
                  params TEXT NOT NULL,
                  source TEXT NOT NULL,
                  status TEXT NOT NULL,
                  note TEXT,
                  formula_text TEXT,
                  computable INTEGER NOT NULL DEFAULT 1,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        horse_cols = self._columns("catalog_horses")
        self._add_column("catalog_horses", "formula_text", "formula_text TEXT", horse_cols)
        self._add_column(
            "catalog_horses",
            "computable",
            "computable INTEGER NOT NULL DEFAULT 1",
            horse_cols,
        )
        for name, ddl in (
            ("sleeve_id", "sleeve_id TEXT"),
            ("fetch_status", "fetch_status TEXT"),
            ("body", "body TEXT"),
            ("promote_state", "promote_state TEXT"),
            ("promote_origin", "promote_origin TEXT"),
            ("dossier", "dossier TEXT"),
        ):
            self._add_column("catalog_horses", name, ddl, horse_cols)
        if "tape_watch_prefs" not in tables:
            self._conn.execute(
                """CREATE TABLE tape_watch_prefs (
                  sleeve_id TEXT NOT NULL,
                  symbol TEXT NOT NULL,
                  hidden INTEGER NOT NULL DEFAULT 0,
                  sort_order INTEGER NOT NULL DEFAULT 0,
                  updated TEXT NOT NULL,
                  PRIMARY KEY (sleeve_id, symbol)
                )"""
            )
        if "sputnik_intel" not in tables:
            self._conn.execute(
                """CREATE TABLE sputnik_intel (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sleeve_id TEXT,
                  symbol TEXT,
                  kind TEXT NOT NULL,
                  title TEXT NOT NULL,
                  body TEXT NOT NULL,
                  source TEXT NOT NULL,
                  published_at TEXT,
                  created_at TEXT NOT NULL
                )"""
            )
        if "sleeve_champions" not in tables:
            self._conn.execute(
                """CREATE TABLE sleeve_champions (
                  sleeve_id TEXT PRIMARY KEY,
                  factor_id TEXT NOT NULL,
                  holdout REAL,
                  season_id TEXT,
                  updated TEXT NOT NULL
                )"""
            )
        if "sandbox_freezes" not in tables:
            self._conn.execute(
                """CREATE TABLE sandbox_freezes (
                  asteroid_id TEXT PRIMARY KEY,
                  factor_id TEXT NOT NULL,
                  sleeve_id TEXT NOT NULL,
                  spec TEXT NOT NULL,
                  cutoff_ts TEXT NOT NULL,
                  frozen_at TEXT NOT NULL,
                  last_replay_ts TEXT,
                  pending TEXT
                )"""
            )
        order_extra = self._columns("orders")
        self._add_column("orders", "sandbox", "sandbox TEXT", order_extra)
        self._add_column("orders", "delay_bars", "delay_bars INTEGER", order_extra)
        self._add_column("orders", "slippage_bps", "slippage_bps REAL", order_extra)
        self._add_column("orders", "spread_bps", "spread_bps REAL", order_extra)
        self._add_column("orders", "impact_bps", "impact_bps REAL", order_extra)
        self._add_column("orders", "commission_bps", "commission_bps REAL", order_extra)
        self._add_column("orders", "mid_price", "mid_price REAL", order_extra)
        self._add_column("orders", "signal_ts", "signal_ts TEXT", order_extra)
        self._add_column("orders", "venue_touched", "venue_touched INTEGER NOT NULL DEFAULT 0", order_extra)
        session_cols = self._columns("chat_sessions")
        if "summary" not in session_cols:
            self._conn.execute("ALTER TABLE chat_sessions ADD COLUMN summary TEXT")
        if "summary_until" not in session_cols:
            self._conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN summary_until INTEGER NOT NULL DEFAULT 0"
            )
        self._add_column("chat_sessions", "pending", "pending TEXT", session_cols)
        self._add_column("chat_sessions", "goal", "goal TEXT", session_cols)
        asteroid_cols = self._columns("asteroids")
        # 已有种子默认视为已确认，避免旧库回测被闸住；新组小行星在 insert 时显式写 0。
        self._add_column("asteroids", "confirmed", "confirmed INTEGER NOT NULL DEFAULT 1", asteroid_cols)
        self._add_column("asteroids", "assembly_round", "assembly_round TEXT", asteroid_cols)
        tables = {row[0] for row in self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "assembly_limit_proposals" not in tables:
            self._conn.execute(
                """CREATE TABLE assembly_limit_proposals (
                  id TEXT PRIMARY KEY,
                  limit_key TEXT NOT NULL,
                  from_value INTEGER NOT NULL,
                  to_value INTEGER NOT NULL,
                  reason TEXT,
                  status TEXT NOT NULL,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        if "sandbox_reset_proposals" not in tables:
            self._conn.execute(
                """CREATE TABLE sandbox_reset_proposals (
                  id TEXT PRIMARY KEY,
                  sleeve_id TEXT,
                  asteroid_id TEXT,
                  reason TEXT,
                  status TEXT NOT NULL,
                  preview TEXT NOT NULL,
                  archive_path TEXT,
                  archive_sha256 TEXT,
                  created TEXT NOT NULL,
                  updated TEXT NOT NULL
                )"""
            )
        self._conn.executescript(MEMORY_INDEX_SCHEMA)
        self._conn.executescript(PHASE1_EXECUTION_SCHEMA)
        self._conn.executescript(PHASE2_SCHEMA)
        self._conn.executescript(PHASE3_SCHEMA)
        self._conn.executescript(PHASE4_SCHEMA)
        self._conn.commit()

    def audit(self, actor: str, action: str, payload: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, payload) VALUES (?, ?, ?, ?)",
            (utcnow(), actor, action, json.dumps(payload, default=str)),
        )
        self._conn.commit()

    def list_llm_usage(self, since_ts: str | None = None) -> list[dict[str, Any]]:
        """只读查询审计日志中的大模型用量记录。"""
        if since_ts:
            rows = self.fetchall(
                "SELECT ts, payload FROM audit_log WHERE actor = 'llm' AND action = 'usage' AND ts >= ? ORDER BY id ASC",
                (since_ts,),
            )
        else:
            rows = self.fetchall(
                "SELECT ts, payload FROM audit_log WHERE actor = 'llm' AND action = 'usage' ORDER BY id ASC"
            )
        out: list[dict[str, Any]] = []
        for row in rows:
            raw = row.get("payload")
            detail: dict[str, Any] = {}
            if isinstance(raw, str) and raw:
                try:
                    loaded = json.loads(raw)
                    if isinstance(loaded, dict):
                        detail = loaded
                except json.JSONDecodeError:
                    detail = {}
            elif isinstance(raw, dict):
                detail = dict(raw)
            out.append({"ts": str(row.get("ts") or ""), "detail": detail})
        return out

    def log_decision(self, backend: str, request: dict[str, Any], response: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO decisions (ts, backend, request, response) VALUES (?, ?, ?, ?)",
            (utcnow(), backend, json.dumps(request, default=str), json.dumps(response, default=str)),
        )
        self._conn.commit()

    def upsert_factor(self, factor_id: str, name: str, family: str, spec: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO factors (id, name, family, spec, created)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, spec=excluded.spec""",
            (factor_id, name, family, json.dumps(spec), utcnow()),
        )
        self._conn.commit()

    def add_hypothesis(self, hyp_id: str, factor_id: str, title: str, description: str, status: str) -> None:
        self._conn.execute(
            """INSERT INTO hypotheses (id, factor_id, title, description, status, created)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET status=excluded.status, description=excluded.description""",
            (hyp_id, factor_id, title, description, status, utcnow()),
        )
        self._conn.commit()

    def add_evaluation(
        self,
        factor_id: str,
        sleeve_id: str,
        market_id: str,
        symbol: str,
        metrics: dict[str, Any],
        passed: bool,
        run_id: str | None = None,
    ) -> None:
        self._conn.execute(
            """INSERT INTO evaluations (factor_id, sleeve_id, market_id, symbol, metrics, passed, created, run_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (factor_id, sleeve_id, market_id, symbol, json.dumps(metrics, default=str), int(passed), utcnow(), run_id),
        )
        self._conn.commit()

    def add_research_run(self, run_id: str, summary: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO research_runs (id, created, summary) VALUES (?, ?, ?)",
            (run_id, utcnow(), json.dumps(summary, default=str)),
        )
        self._conn.commit()

    def list_research_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.fetchall("SELECT id, created, summary FROM research_runs ORDER BY created DESC LIMIT ?", (limit,))
        for row in rows:
            raw = row.get("summary")
            if isinstance(raw, str):
                try:
                    row["summary"] = json.loads(raw)
                except json.JSONDecodeError:
                    row["summary"] = {}
        return rows

    def get_research_run(self, run_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT id, created, summary FROM research_runs WHERE id = ?", (run_id,))
        if row is None:
            return None
        raw = row.get("summary")
        if isinstance(raw, str):
            try:
                row["summary"] = json.loads(raw)
            except json.JSONDecodeError:
                row["summary"] = {}
        row["evaluations"] = self.fetchall(
            """SELECT id, factor_id, sleeve_id, market_id, symbol, metrics, passed, created, run_id
               FROM evaluations WHERE run_id = ? ORDER BY id""",
            (run_id,),
        )
        for ev in row["evaluations"]:
            metrics = ev.get("metrics")
            if isinstance(metrics, str):
                try:
                    ev["metrics"] = json.loads(metrics)
                except json.JSONDecodeError:
                    ev["metrics"] = {}
        return row

    def champion_factor(self, sleeve_id: str) -> str | None:
        row = self.fetchone(
            "SELECT factor_id FROM sleeve_champions WHERE sleeve_id = ?",
            (sleeve_id,),
        )
        if row is None:
            return None
        fid = str(row.get("factor_id") or "").strip()
        return fid or None

    def list_champions(self) -> list[dict[str, Any]]:
        return self.fetchall(
            "SELECT sleeve_id, factor_id, holdout, season_id, updated FROM sleeve_champions ORDER BY sleeve_id"
        )

    def set_champion(
        self,
        sleeve_id: str,
        factor_id: str,
        *,
        holdout: float | None = None,
        season_id: str | None = None,
    ) -> None:
        self._conn.execute(
            """INSERT INTO sleeve_champions (sleeve_id, factor_id, holdout, season_id, updated)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(sleeve_id) DO UPDATE SET
                 factor_id=excluded.factor_id,
                 holdout=excluded.holdout,
                 season_id=excluded.season_id,
                 updated=excluded.updated""",
            (sleeve_id, factor_id, holdout, season_id, utcnow()),
        )
        self._conn.commit()

    def set_promotion(self, factor_id: str, sleeve_id: str, state: str, reason: str) -> None:
        self._conn.execute(
            """INSERT INTO promotions (factor_id, sleeve_id, state, reason, updated)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(factor_id, sleeve_id) DO UPDATE SET
                 state=excluded.state, reason=excluded.reason, updated=excluded.updated""",
            (factor_id, sleeve_id, state, reason, utcnow()),
        )
        self._conn.commit()

    def remember_failure(
        self,
        title: str,
        reason: str,
        factor_id: str | None = None,
        sleeve_id: str | None = None,
        *,
        kind: str | None = None,
        family: str | None = None,
        params: str | None = None,
        why: str | None = None,
        market_state: str | None = None,
        conditions: dict[str, Any] | str | None = None,
    ) -> None:
        packed = conditions
        if isinstance(conditions, dict):
            packed = json.dumps(conditions, ensure_ascii=False)
        self._conn.execute(
            """INSERT INTO memories (
                 factor_id, sleeve_id, title, reason, kind, family, params, why,
                 market_state, conditions, created
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                factor_id,
                sleeve_id,
                title,
                reason,
                kind,
                family,
                params,
                why,
                market_state,
                packed,
                utcnow(),
            ),
        )
        self._conn.commit()

    def recent_memories(self, sleeve_id: str, topk: int) -> list[dict[str, Any]]:
        limit = max(0, int(topk))
        if limit == 0:
            return []
        return self.fetchall(
            """SELECT id, factor_id, sleeve_id, title, reason, kind, family, params, why,
                      market_state, conditions, created FROM memories
               WHERE sleeve_id = ? OR sleeve_id IS NULL
               ORDER BY id DESC LIMIT ?""",
            (sleeve_id, limit),
        )

    def search_failure_memories(
        self,
        *,
        sleeve_id: str | None = None,
        factor_ids: list[str] | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT id, factor_id, sleeve_id, title, reason, kind, family, params, why, "
            "market_state, conditions, created FROM memories WHERE 1=1"
        )
        params: list[Any] = []
        if sleeve_id:
            sql += " AND (sleeve_id = ? OR sleeve_id IS NULL)"
            params.append(sleeve_id)
        if factor_ids:
            sql += f" AND factor_id IN ({','.join('?' for _ in factor_ids)})"
            params.extend(factor_ids)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(max(0, int(limit)))
        return self.fetchall(sql, tuple(params))

    def add_order(self, fill: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO orders (
                 id, market_id, symbol, side, quantity, price, fee, mode,
                 factor_id, sleeve_id, asteroid_id, tape, ts,
                 sandbox, delay_bars, slippage_bps, spread_bps, impact_bps,
                 commission_bps, mid_price, signal_ts, venue_touched
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fill["id"],
                fill["market_id"],
                fill["symbol"],
                fill["side"],
                fill["quantity"],
                fill["price"],
                fill["fee"],
                fill["mode"],
                fill.get("factor_id"),
                fill.get("sleeve_id"),
                fill.get("asteroid_id"),
                fill.get("tape"),
                fill["ts"],
                fill.get("sandbox") or "second",
                fill.get("delay_bars"),
                fill.get("slippage_bps"),
                fill.get("spread_bps"),
                fill.get("impact_bps"),
                fill.get("commission_bps"),
                fill.get("mid_price"),
                fill.get("signal_ts"),
                1 if fill.get("venue_touched") else 0,
            ),
        )
        self._conn.commit()

    def upsert_sandbox_freeze(
        self,
        asteroid_id: str,
        factor_id: str,
        sleeve_id: str,
        spec: dict[str, Any],
        cutoff_ts: str,
    ) -> dict[str, Any]:
        row = self.get_sandbox_freeze(asteroid_id)
        if row:
            return row
        self._conn.execute(
            """INSERT INTO sandbox_freezes (
                 asteroid_id, factor_id, sleeve_id, spec, cutoff_ts, frozen_at, last_replay_ts, pending
               ) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)""",
            (asteroid_id, factor_id, sleeve_id, json.dumps(spec, default=str), cutoff_ts, utcnow()),
        )
        self._conn.commit()
        return self.get_sandbox_freeze(asteroid_id) or {}

    def get_sandbox_freeze(self, asteroid_id: str) -> dict[str, Any] | None:
        row = self.fetchone(
            """SELECT asteroid_id, factor_id, sleeve_id, spec, cutoff_ts, frozen_at, last_replay_ts, pending
               FROM sandbox_freezes WHERE asteroid_id = ?""",
            (asteroid_id,),
        )
        return _freeze_row(row) if row else None

    def list_sandbox_freezes(self) -> list[dict[str, Any]]:
        rows = self.fetchall(
            """SELECT asteroid_id, factor_id, sleeve_id, spec, cutoff_ts, frozen_at, last_replay_ts, pending
               FROM sandbox_freezes ORDER BY frozen_at DESC"""
        )
        return [_freeze_row(row) for row in rows]

    def update_sandbox_replay(
        self,
        asteroid_id: str,
        last_replay_ts: str | None,
        pending: dict[str, Any] | None,
    ) -> None:
        self._conn.execute(
            """UPDATE sandbox_freezes SET last_replay_ts = ?, pending = ? WHERE asteroid_id = ?""",
            (
                last_replay_ts,
                json.dumps(pending, default=str) if pending else None,
                asteroid_id,
            ),
        )
        self._conn.commit()

    def update_sandbox_freeze_spec(self, asteroid_id: str, spec: dict[str, Any]) -> None:
        """换冻结说明里的附注。不改冻结时点，也不改冻结时刻。"""

        self._conn.execute(
            "UPDATE sandbox_freezes SET spec = ? WHERE asteroid_id = ?",
            (json.dumps(spec, default=str), asteroid_id),
        )
        self._conn.commit()

    @staticmethod
    def _parse_sandbox_reset_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        raw = out.get("preview")
        if isinstance(raw, str) and raw:
            try:
                out["preview"] = json.loads(raw)
            except json.JSONDecodeError:
                out["preview"] = {}
        elif not isinstance(raw, dict):
            out["preview"] = {}
        return out

    def add_sandbox_reset_proposal(
        self,
        proposal_id: str,
        *,
        sleeve_id: str | None = None,
        asteroid_id: str | None = None,
        reason: str = "",
        preview: dict[str, Any] | None = None,
        status: str = "proposed",
    ) -> dict[str, Any]:
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT INTO sandbox_reset_proposals
                   (id, sleeve_id, asteroid_id, reason, status, preview, archive_path, archive_sha256, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)""",
                (
                    str(proposal_id),
                    sleeve_id or None,
                    asteroid_id or None,
                    str(reason or ""),
                    str(status or "proposed"),
                    json.dumps(preview or {}, ensure_ascii=False, default=str),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            row = self.get_sandbox_reset_proposal(proposal_id)
            assert row is not None
            return row

    def get_sandbox_reset_proposal(self, proposal_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.fetchone(
                "SELECT * FROM sandbox_reset_proposals WHERE id = ?",
                (str(proposal_id),),
            )
            return self._parse_sandbox_reset_row(row)

    def list_sandbox_reset_proposals(
        self,
        status: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self.fetchall(
                    "SELECT * FROM sandbox_reset_proposals WHERE status = ? ORDER BY created DESC, id DESC LIMIT ?",
                    (str(status), max(1, int(limit))),
                )
            else:
                rows = self.fetchall(
                    "SELECT * FROM sandbox_reset_proposals ORDER BY created DESC, id DESC LIMIT ?",
                    (max(1, int(limit)),),
                )
            parsed: list[dict[str, Any]] = []
            for row in rows:
                item = self._parse_sandbox_reset_row(row)
                if item is not None:
                    parsed.append(item)
            return parsed

    def set_sandbox_reset_proposal_status(
        self,
        proposal_id: str,
        status: str,
        *,
        archive_path: str | None = None,
        archive_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        now = utcnow()
        with self._lock:
            sets = ["status = ?", "updated = ?"]
            vals: list[Any] = [str(status), now]
            if archive_path is not None:
                sets.append("archive_path = ?")
                vals.append(str(archive_path))
            if archive_sha256 is not None:
                sets.append("archive_sha256 = ?")
                vals.append(str(archive_sha256))
            vals.append(str(proposal_id))
            self._conn.execute(
                f"UPDATE sandbox_reset_proposals SET {', '.join(sets)} WHERE id = ?",
                tuple(vals),
            )
            self._conn.commit()
            return self.get_sandbox_reset_proposal(proposal_id)

    def clear_second_sandbox_orders(self, asteroid_ids: list[str] | tuple[str, ...]) -> int:
        """仅清除指定冻结策略的第二沙箱模拟成交，并复原回放游标与待撮合状态。"""

        ids = list(dict.fromkeys(str(aid).strip() for aid in (asteroid_ids or []) if str(aid).strip()))
        if not ids:
            return 0
        placeholders = ", ".join("?" for _ in ids)
        with self._lock:
            cur = self._conn.execute(
                f"DELETE FROM orders WHERE sandbox = 'second' AND asteroid_id IN ({placeholders})",
                tuple(ids),
            )
            deleted = max(0, int(cur.rowcount or 0))
            self._conn.execute(
                f"UPDATE sandbox_freezes SET last_replay_ts = NULL, pending = NULL WHERE asteroid_id IN ({placeholders})",
                tuple(ids),
            )
            freeze_rows = self.fetchall(
                f"SELECT asteroid_id, spec FROM sandbox_freezes WHERE asteroid_id IN ({placeholders})",
                tuple(ids),
            )
            for row in freeze_rows:
                raw_spec = row.get("spec")
                try:
                    spec_obj = json.loads(raw_spec) if isinstance(raw_spec, str) else raw_spec
                except json.JSONDecodeError:
                    spec_obj = None
                if isinstance(spec_obj, dict) and isinstance(spec_obj.get("minute_replay"), dict):
                    mr = {k: v for k, v in spec_obj["minute_replay"].items() if k not in {"started", "done", "dropped_ids"}}
                    if mr:
                        spec_obj["minute_replay"] = mr
                    else:
                        spec_obj.pop("minute_replay", None)
                    self._conn.execute(
                        "UPDATE sandbox_freezes SET spec = ? WHERE asteroid_id = ?",
                        (json.dumps(spec_obj, default=str), row["asteroid_id"]),
                    )
            self._conn.commit()
            return deleted

    def add_risk_event(self, book: str, kind: str, detail: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO risk_events (ts, book, kind, detail) VALUES (?, ?, ?, ?)",
            (utcnow(), book, kind, json.dumps(detail, default=str)),
        )
        self._conn.commit()

    def current_harness_version(self, sleeve_id: str) -> int | None:
        row = self.fetchone("SELECT version FROM harness_current WHERE sleeve_id = ?", (sleeve_id,))
        return int(row["version"]) if row else None

    def load_harness_snapshot(self, sleeve_id: str, version: int) -> dict[str, Any] | None:
        return self.fetchone(
            "SELECT * FROM harness_snapshots WHERE sleeve_id = ? AND version = ?",
            (sleeve_id, version),
        )

    def list_harness_snapshots(self, sleeve_id: str) -> list[dict[str, Any]]:
        return self.fetchall(
            """SELECT sleeve_id, version, spec, parent_version, reason, rolled_back, created
               FROM harness_snapshots WHERE sleeve_id = ? ORDER BY version DESC""",
            (sleeve_id,),
        )

    def add_harness_snapshot(
        self,
        sleeve_id: str,
        version: int,
        spec: dict[str, Any],
        reason: str,
        parent_version: int | None = None,
    ) -> None:
        self._conn.execute(
            """INSERT INTO harness_snapshots (sleeve_id, version, spec, parent_version, reason, rolled_back, created)
               VALUES (?, ?, ?, ?, ?, 0, ?)""",
            (sleeve_id, version, json.dumps(spec, default=str), parent_version, reason, utcnow()),
        )
        self._conn.execute(
            """INSERT INTO harness_current (sleeve_id, version) VALUES (?, ?)
               ON CONFLICT(sleeve_id) DO UPDATE SET version=excluded.version""",
            (sleeve_id, version),
        )
        self._conn.commit()

    def rollback_harness(self, sleeve_id: str, version: int) -> dict[str, Any] | None:
        row = self.load_harness_snapshot(sleeve_id, version)
        if row is None:
            return None
        current = self.current_harness_version(sleeve_id)
        if current is not None:
            self._conn.execute(
                "UPDATE harness_snapshots SET rolled_back = 1 WHERE sleeve_id = ? AND version = ?",
                (sleeve_id, current),
            )
        self._conn.execute(
            """INSERT INTO harness_current (sleeve_id, version) VALUES (?, ?)
               ON CONFLICT(sleeve_id) DO UPDATE SET version=excluded.version""",
            (sleeve_id, version),
        )
        self._conn.commit()
        return row

    def upsert_asteroid(
        self,
        asteroid_id: str,
        name: str,
        sleeve_id: str,
        factor_id: str,
        hypothesis: str,
        evidence: dict[str, Any] | str,
    ) -> None:
        now = utcnow()
        blob = json.dumps(evidence, default=str) if isinstance(evidence, dict) else evidence
        self._conn.execute(
            """INSERT INTO asteroids (id, name, sleeve_id, factor_id, hypothesis, evidence, hypothesis_locked, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 evidence=excluded.evidence,
                 updated=excluded.updated,
                 hypothesis=CASE WHEN asteroids.hypothesis_locked=1 THEN asteroids.hypothesis ELSE excluded.hypothesis END,
                 name=CASE WHEN asteroids.hypothesis_locked=1 THEN asteroids.name ELSE excluded.name END""",
            (asteroid_id, name, sleeve_id, factor_id, hypothesis, blob, now, now),
        )
        self._conn.commit()

    def get_asteroid(self, asteroid_id: str) -> dict[str, Any] | None:
        return self.fetchone("SELECT * FROM asteroids WHERE id = ?", (asteroid_id,))

    def list_asteroids(self) -> list[dict[str, Any]]:
        return self.fetchall("SELECT * FROM asteroids ORDER BY updated DESC")

    def enqueue_job(self, job_id: str, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO grokbot_jobs (id, kind, status, payload, result, created, updated)
               VALUES (?, ?, 'queued', ?, NULL, ?, ?)""",
            (job_id, kind, json.dumps(payload, default=str), now, now),
        )
        self._conn.commit()
        row = self.get_job(job_id)
        assert row is not None
        return row

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM grokbot_jobs WHERE id = ?", (job_id,))
        return _job_public(row) if row else None

    def list_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.fetchall(
            "SELECT * FROM grokbot_jobs ORDER BY created DESC LIMIT ?",
            (limit,),
        )
        return [_job_public(row) for row in rows]

    def claim_job(self) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM grokbot_jobs WHERE status = 'queued' ORDER BY created ASC LIMIT 1"
        )
        if row is None:
            return None
        now = utcnow()
        cur = self._conn.execute(
            "UPDATE grokbot_jobs SET status = 'running', updated = ? WHERE id = ? AND status = 'queued'",
            (now, row["id"]),
        )
        self._conn.commit()
        if cur.rowcount != 1:
            return None
        claimed = self.get_job(row["id"])
        return claimed

    def finish_job(self, job_id: str, status: str, result: dict[str, Any]) -> dict[str, Any] | None:
        self._conn.execute(
            "UPDATE grokbot_jobs SET status = ?, result = ?, updated = ? WHERE id = ?",
            (status, json.dumps(result, default=str), utcnow(), job_id),
        )
        self._conn.commit()
        return self.get_job(job_id)

    def set_asteroid_pinned(self, asteroid_id: str, pinned: bool) -> dict[str, Any] | None:
        row = self.get_asteroid(asteroid_id)
        if row is None:
            return None
        self._conn.execute(
            "UPDATE asteroids SET pinned = ?, updated = ? WHERE id = ?",
            (1 if pinned else 0, utcnow(), asteroid_id),
        )
        self._conn.commit()
        return self.get_asteroid(asteroid_id)

    def update_asteroid(self, asteroid_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        if not fields:
            return self.get_asteroid(asteroid_id)
        allowed = {
            "name",
            "hypothesis",
            "evidence",
            "legs",
            "style",
            "stop_loss_pct",
            "take_profit_pct",
            "factor_id",
        }
        sets: list[str] = []
        params: list[Any] = []
        lock_hypothesis = False
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"name", "hypothesis"}:
                lock_hypothesis = True
            if key == "evidence" and isinstance(value, dict):
                value = json.dumps(value, default=str)
            if key == "legs" and isinstance(value, list):
                value = json.dumps(value)
            sets.append(f"{key} = ?")
            params.append(value)
        if not sets:
            return self.get_asteroid(asteroid_id)
        if lock_hypothesis:
            sets.append("hypothesis_locked = 1")
        sets.append("updated = ?")
        params.append(utcnow())
        params.append(asteroid_id)
        self._conn.execute(f"UPDATE asteroids SET {', '.join(sets)} WHERE id = ?", tuple(params))
        self._conn.commit()
        return self.get_asteroid(asteroid_id)

    def insert_asteroid(
        self,
        asteroid_id: str,
        name: str,
        sleeve_id: str,
        factor_id: str,
        hypothesis: str,
        *,
        legs: list[str],
        style: str = "conservative",
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        evidence: dict[str, Any] | None = None,
        confirmed: bool = False,
        assembly_round: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO asteroids (
                 id, name, sleeve_id, factor_id, hypothesis, evidence,
                 hypothesis_locked, pinned, legs, style, stop_loss_pct, take_profit_pct,
                 confirmed, assembly_round, created, updated
               ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name,
                 legs=excluded.legs,
                 style=excluded.style,
                 stop_loss_pct=excluded.stop_loss_pct,
                 take_profit_pct=excluded.take_profit_pct,
                 updated=excluded.updated""",
            (
                asteroid_id,
                name,
                sleeve_id,
                factor_id,
                hypothesis,
                json.dumps(evidence or {"state": "hypothesis", "source": "mix"}, default=str),
                json.dumps(legs),
                style,
                stop_loss_pct,
                take_profit_pct,
                1 if confirmed else 0,
                assembly_round,
                now,
                now,
            ),
        )
        self._conn.commit()
        row = self.get_asteroid(asteroid_id)
        assert row is not None
        return row

    def set_asteroid_confirmed(self, asteroid_id: str, confirmed: bool = True) -> dict[str, Any] | None:
        row = self.get_asteroid(asteroid_id)
        if row is None:
            return None
        self._conn.execute(
            "UPDATE asteroids SET confirmed = ?, updated = ? WHERE id = ?",
            (1 if confirmed else 0, utcnow(), asteroid_id),
        )
        self._conn.commit()
        return self.get_asteroid(asteroid_id)

    def list_unconfirmed_asteroids(self) -> list[dict[str, Any]]:
        return self.fetchall(
            "SELECT * FROM asteroids WHERE confirmed = 0 ORDER BY created ASC"
        )

    def add_assembly_limit_proposal(
        self,
        proposal_id: str,
        limit_key: str,
        from_value: int,
        to_value: int,
        reason: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO assembly_limit_proposals
               (id, limit_key, from_value, to_value, reason, status, created, updated)
               VALUES (?, ?, ?, ?, ?, 'proposed', ?, ?)""",
            (proposal_id, limit_key, int(from_value), int(to_value), reason, now, now),
        )
        self._conn.commit()
        row = self.get_assembly_limit_proposal(proposal_id)
        assert row is not None
        return row

    def get_assembly_limit_proposal(self, proposal_id: str) -> dict[str, Any] | None:
        return self.fetchone("SELECT * FROM assembly_limit_proposals WHERE id = ?", (proposal_id,))

    def last_assembly_limit_proposal(self, status: str | None = None) -> dict[str, Any] | None:
        if status:
            return self.fetchone(
                "SELECT * FROM assembly_limit_proposals WHERE status = ? ORDER BY updated DESC LIMIT 1",
                (status,),
            )
        return self.fetchone("SELECT * FROM assembly_limit_proposals ORDER BY updated DESC LIMIT 1")

    def patch_assembly_limit_proposal(self, proposal_id: str, status: str) -> dict[str, Any] | None:
        row = self.get_assembly_limit_proposal(proposal_id)
        if row is None:
            return None
        self._conn.execute(
            "UPDATE assembly_limit_proposals SET status = ?, updated = ? WHERE id = ?",
            (status, utcnow(), proposal_id),
        )
        self._conn.commit()
        return self.get_assembly_limit_proposal(proposal_id)

    def create_chat_session(self, session_id: str, title: str = "新对话", model: str | None = None) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            "INSERT INTO chat_sessions (id, title, model, created, updated) VALUES (?, ?, ?, ?, ?)",
            (session_id, title, model, now, now),
        )
        self._conn.commit()
        row = self.get_chat_session(session_id)
        assert row is not None
        return row

    def get_chat_session(self, session_id: str) -> dict[str, Any] | None:
        return _chat_session_public(self.fetchone("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)))

    def list_chat_sessions(self, limit: int = 40) -> list[dict[str, Any]]:
        rows = self.fetchall(
            "SELECT * FROM chat_sessions ORDER BY updated DESC LIMIT ?",
            (limit,),
        )
        return [_chat_session_public(row) or row for row in rows]

    def patch_chat_session(self, session_id: str, title: str | None = None, model: str | None = None) -> dict[str, Any] | None:
        row = self.get_chat_session(session_id)
        if row is None:
            return None
        next_title = title if title is not None else row["title"]
        next_model = row.get("model") if model is None else model
        self._conn.execute(
            "UPDATE chat_sessions SET title = ?, model = ?, updated = ? WHERE id = ?",
            (next_title, next_model, utcnow(), session_id),
        )
        self._conn.commit()
        return self.get_chat_session(session_id)

    def touch_chat_session(self, session_id: str) -> None:
        self._conn.execute("UPDATE chat_sessions SET updated = ? WHERE id = ?", (utcnow(), session_id))
        self._conn.commit()

    def delete_chat_session(self, session_id: str) -> bool:
        self._conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        cur = self._conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def add_chat_message(
        self,
        session_id: str,
        role: str,
        content: str,
        tool: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, tool, data, created) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, role, content, tool, json.dumps(data, default=str) if data is not None else None, utcnow()),
        )
        self.touch_chat_session(session_id)
        row = self.fetchone(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        )
        assert row is not None
        return _message_public(row)

    def list_chat_messages(self, session_id: str, limit: int = 80) -> list[dict[str, Any]]:
        rows = self.fetchall(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC LIMIT ?",
            (session_id, limit),
        )
        return [_message_public(row) for row in rows]

    def list_messages_after(self, session_id: str, after_id: int = 0) -> list[dict[str, Any]]:
        rows = self.fetchall(
            "SELECT * FROM chat_messages WHERE session_id = ? AND id > ? ORDER BY id ASC",
            (session_id, int(after_id)),
        )
        return [_message_public(row) for row in rows]

    def set_chat_summary(self, session_id: str, summary: str, until_id: int) -> None:
        self._conn.execute(
            "UPDATE chat_sessions SET summary = ?, summary_until = ?, updated = ? WHERE id = ?",
            (summary, int(until_id), utcnow(), session_id),
        )
        self._conn.commit()

    def set_chat_pending(self, session_id: str, pending: str | None) -> None:
        stored = pending.strip() if isinstance(pending, str) else ""
        self._conn.execute(
            "UPDATE chat_sessions SET pending = ?, updated = ? WHERE id = ?",
            (stored or None, utcnow(), session_id),
        )
        self._conn.commit()

    def get_chat_goal(self, session_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT goal FROM chat_sessions WHERE id = ?", (session_id,))
        if row is None:
            return None
        return _parse_chat_goal(row.get("goal"))

    def set_chat_goal(self, session_id: str, goal: dict[str, Any] | None) -> dict[str, Any] | None:
        if goal is None:
            self.clear_chat_goal(session_id)
            return None
        parsed = _parse_chat_goal(goal)
        if parsed is None:
            raise ValueError("invalid_chat_goal")
        if not parsed.get("updated"):
            parsed["updated"] = utcnow()
        self._conn.execute(
            "UPDATE chat_sessions SET goal = ?, updated = ? WHERE id = ?",
            (json.dumps(parsed, ensure_ascii=False, default=str), utcnow(), session_id),
        )
        self._conn.commit()
        return parsed

    def clear_chat_goal(self, session_id: str) -> None:
        self._conn.execute(
            "UPDATE chat_sessions SET goal = NULL, updated = ? WHERE id = ?",
            (utcnow(), session_id),
        )
        self._conn.commit()

    def list_pulse_memories(self, limit: int = 40) -> list[dict[str, Any]]:
        return self.fetchall("SELECT * FROM pulse_memories ORDER BY id DESC LIMIT ?", (limit,))

    def add_pulse_memory(self, title: str, body: str) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            "INSERT INTO pulse_memories (title, body, created, updated) VALUES (?, ?, ?, ?)",
            (title, body, now, now),
        )
        self._conn.commit()
        row = self.fetchone("SELECT * FROM pulse_memories ORDER BY id DESC LIMIT 1")
        assert row is not None
        return row

    def delete_pulse_memory(self, memory_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM pulse_memories WHERE id = ?", (memory_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def add_coaching(
        self,
        kind: str,
        body: str,
        *,
        status: str = "proposed",
        source_session_id: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO coaching (kind, body, source_session_id, status, created, updated)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (kind, body, source_session_id, status, now, now),
        )
        self._conn.commit()
        row = self.fetchone("SELECT * FROM coaching ORDER BY id DESC LIMIT 1")
        assert row is not None
        return row

    def list_coaching(
        self,
        *,
        status: str | None = None,
        kind: str | None = None,
        limit: int = 80,
    ) -> list[dict[str, Any]]:
        if status and kind:
            return self.fetchall(
                "SELECT * FROM coaching WHERE status = ? AND kind = ? ORDER BY id DESC LIMIT ?",
                (status, kind, int(limit)),
            )
        if status:
            return self.fetchall(
                "SELECT * FROM coaching WHERE status = ? ORDER BY id DESC LIMIT ?",
                (status, int(limit)),
            )
        if kind:
            return self.fetchall(
                "SELECT * FROM coaching WHERE kind = ? ORDER BY id DESC LIMIT ?",
                (kind, int(limit)),
            )
        return self.fetchall("SELECT * FROM coaching ORDER BY id DESC LIMIT ?", (int(limit),))

    def get_coaching(self, coaching_id: int) -> dict[str, Any] | None:
        return self.fetchone("SELECT * FROM coaching WHERE id = ?", (int(coaching_id),))

    def set_coaching_status(self, coaching_id: int, status: str) -> dict[str, Any] | None:
        self._conn.execute(
            "UPDATE coaching SET status = ?, updated = ? WHERE id = ?",
            (status, utcnow(), int(coaching_id)),
        )
        self._conn.commit()
        return self.get_coaching(coaching_id)

    def add_mcp_plugin(
        self,
        plugin_id: str,
        name: str,
        command: str,
        *,
        status: str = "proposed",
        note: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO mcp_plugins (id, name, command, status, note, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (plugin_id, name, command, status, note, now, now),
        )
        self._conn.commit()
        row = self.get_mcp_plugin(plugin_id)
        assert row is not None
        return row

    def get_mcp_plugin(self, plugin_id: str) -> dict[str, Any] | None:
        return self.fetchone("SELECT * FROM mcp_plugins WHERE id = ?", (plugin_id,))

    def list_mcp_plugins(self, status: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
        if status:
            return self.fetchall(
                "SELECT * FROM mcp_plugins WHERE status = ? ORDER BY updated DESC LIMIT ?",
                (status, int(limit)),
            )
        return self.fetchall("SELECT * FROM mcp_plugins ORDER BY updated DESC LIMIT ?", (int(limit),))

    def add_catalog_horse(
        self,
        horse_id: str,
        name: str,
        family: str,
        kind: str,
        params: dict[str, Any],
        source: str,
        *,
        status: str = "proposed",
        note: str | None = None,
        formula_text: str | None = None,
        computable: bool = True,
        sleeve_id: str | None = None,
        fetch_status: str | None = None,
        body: str | None = None,
        promote_state: str | None = None,
        promote_origin: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO catalog_horses
               (id, name, family, kind, params, source, status, note, formula_text, computable,
                sleeve_id, fetch_status, body, promote_state, promote_origin, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                horse_id,
                name,
                family,
                kind,
                json.dumps(params, ensure_ascii=False),
                source,
                status,
                note,
                formula_text,
                1 if computable else 0,
                sleeve_id,
                fetch_status,
                body,
                promote_state,
                promote_origin,
                now,
                now,
            ),
        )
        self._conn.commit()
        row = self.get_catalog_horse(horse_id)
        assert row is not None
        return row

    def get_catalog_horse(self, horse_id: str) -> dict[str, Any] | None:
        return self.fetchone("SELECT * FROM catalog_horses WHERE id = ?", (horse_id,))

    def list_catalog_horses(self, status: str | None = None, limit: int = 80) -> list[dict[str, Any]]:
        if status:
            return self.fetchall(
                "SELECT * FROM catalog_horses WHERE status = ? ORDER BY updated DESC LIMIT ?",
                (status, int(limit)),
            )
        return self.fetchall("SELECT * FROM catalog_horses ORDER BY updated DESC LIMIT ?", (int(limit),))

    def set_catalog_horse_status(self, horse_id: str, status: str) -> dict[str, Any] | None:
        self._conn.execute(
            "UPDATE catalog_horses SET status = ?, updated = ? WHERE id = ?",
            (status, utcnow(), horse_id),
        )
        self._conn.commit()
        return self.get_catalog_horse(horse_id)

    def patch_catalog_horse(self, horse_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "name": "name",
            "family": "family",
            "kind": "kind",
            "params": "params",
            "source": "source",
            "status": "status",
            "note": "note",
            "formula_text": "formula_text",
            "computable": "computable",
            "sleeve_id": "sleeve_id",
            "fetch_status": "fetch_status",
            "body": "body",
            "promote_state": "promote_state",
            "promote_origin": "promote_origin",
            "dossier": "dossier",
        }
        sets: list[str] = []
        vals: list[Any] = []
        for key, column in allowed.items():
            if key not in fields:
                continue
            value = fields[key]
            if key == "params" and isinstance(value, dict):
                value = json.dumps(value, ensure_ascii=False)
            if key == "computable":
                value = 1 if value else 0
            if key == "dossier" and isinstance(value, dict):
                value = json.dumps(value, ensure_ascii=False, default=str)
            sets.append(f"{column} = ?")
            vals.append(value)
        if not sets:
            return self.get_catalog_horse(horse_id)
        sets.append("updated = ?")
        vals.append(utcnow())
        vals.append(horse_id)
        self._conn.execute(
            f"UPDATE catalog_horses SET {', '.join(sets)} WHERE id = ?",
            tuple(vals),
        )
        self._conn.commit()
        return self.get_catalog_horse(horse_id)

    def set_mcp_plugin_status(self, plugin_id: str, status: str) -> dict[str, Any] | None:
        self._conn.execute(
            "UPDATE mcp_plugins SET status = ?, updated = ? WHERE id = ?",
            (status, utcnow(), plugin_id),
        )
        self._conn.commit()
        return self.get_mcp_plugin(plugin_id)

    def search_coaching(self, needle: str, limit: int = 12) -> list[dict[str, Any]]:
        text = f"%{needle}%"
        return self.fetchall(
            """SELECT * FROM coaching
               WHERE body LIKE ? OR kind LIKE ?
               ORDER BY id DESC LIMIT ?""",
            (text, text, int(limit)),
        )

    def search_chat_sessions(self, needle: str, limit: int = 12) -> list[dict[str, Any]]:
        text = f"%{needle}%"
        return self.fetchall(
            """SELECT id, title, model, summary, created, updated FROM chat_sessions
               WHERE title LIKE ? OR IFNULL(summary, '') LIKE ?
               ORDER BY updated DESC LIMIT ?""",
            (text, text, int(limit)),
        )

    def add_capability_grant(self, grant_id: str, scopes: list[str], note: str | None = None) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO capability_grants (id, status, scopes, note, created, updated)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (grant_id, "proposed", json.dumps(list(scopes)), note, now, now),
        )
        self._conn.commit()
        row = self.get_capability_grant(grant_id)
        assert row is not None
        return row

    def get_capability_grant(self, grant_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM capability_grants WHERE id = ?", (grant_id,))
        return _grant_public(row) if row else None

    def last_capability_grant(self, status: str | None = None) -> dict[str, Any] | None:
        if status:
            row = self.fetchone(
                "SELECT * FROM capability_grants WHERE status = ? ORDER BY updated DESC LIMIT 1",
                (status,),
            )
        else:
            row = self.fetchone("SELECT * FROM capability_grants ORDER BY updated DESC LIMIT 1")
        return _grant_public(row) if row else None

    def patch_capability_grant(self, grant_id: str, status: str, scopes: list[str] | None = None) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM capability_grants WHERE id = ?", (grant_id,))
        if row is None:
            return None
        payload = json.dumps(list(scopes)) if scopes is not None else row.get("scopes")
        self._conn.execute(
            "UPDATE capability_grants SET status = ?, scopes = ?, updated = ? WHERE id = ?",
            (status, payload, utcnow(), grant_id),
        )
        self._conn.commit()
        return self.get_capability_grant(grant_id)

    def add_asteroid_backtest(
        self,
        backtest_id: str,
        asteroid_id: str,
        sleeve_id: str,
        factor_ids: list[str],
        style: str,
        metrics: dict[str, Any],
        reasons: list[str],
        passed: bool,
    ) -> dict[str, Any]:
        self._conn.execute(
            """INSERT INTO asteroid_backtests (
                 id, asteroid_id, sleeve_id, factor_ids, style, metrics, reasons, passed, created
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                backtest_id,
                asteroid_id,
                sleeve_id,
                json.dumps(factor_ids),
                style,
                json.dumps(metrics, default=str),
                json.dumps(reasons, default=str),
                int(passed),
                utcnow(),
            ),
        )
        self._conn.commit()
        row = self.get_asteroid_backtest(backtest_id)
        assert row is not None
        return row

    def get_asteroid_backtest(self, backtest_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM asteroid_backtests WHERE id = ?", (backtest_id,))
        return _backtest_public(row) if row else None

    def list_asteroid_backtests(
        self,
        asteroid_id: str | None = None,
        sleeve_id: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM asteroid_backtests WHERE 1=1"
        params: list[Any] = []
        if asteroid_id:
            sql += " AND asteroid_id = ?"
            params.append(asteroid_id)
        if sleeve_id:
            sql += " AND sleeve_id = ?"
            params.append(sleeve_id)
        sql += " ORDER BY created DESC LIMIT ?"
        params.append(max(1, int(limit)))
        return [_backtest_public(row) or {} for row in self.fetchall(sql, tuple(params))]

    def last_asteroid_backtest(self, asteroid_id: str) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM asteroid_backtests WHERE asteroid_id = ? ORDER BY created DESC LIMIT 1",
            (asteroid_id,),
        )
        return _backtest_public(row) if row else None

    def list_tape_watch(self, sleeve_id: str | None = None) -> list[dict[str, Any]]:
        if sleeve_id:
            return self.fetchall("SELECT * FROM tape_watch WHERE sleeve_id = ? ORDER BY created", (sleeve_id,))
        return self.fetchall("SELECT * FROM tape_watch ORDER BY sleeve_id, created")

    def add_tape_watch(self, sleeve_id: str, symbol: str) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO tape_watch (sleeve_id, symbol, created) VALUES (?, ?, ?)
               ON CONFLICT(sleeve_id, symbol) DO NOTHING""",
            (sleeve_id, symbol, now),
        )
        self._conn.commit()
        row = self.fetchone(
            "SELECT * FROM tape_watch WHERE sleeve_id = ? AND symbol = ?",
            (sleeve_id, symbol),
        )
        assert row is not None
        return row

    def delete_tape_watch(self, sleeve_id: str, symbol: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM tape_watch WHERE sleeve_id = ? AND symbol = ?",
            (sleeve_id, symbol),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def list_tape_watch_prefs(self, sleeve_id: str | None = None) -> list[dict[str, Any]]:
        if sleeve_id:
            rows = self.fetchall(
                "SELECT * FROM tape_watch_prefs WHERE sleeve_id = ? ORDER BY sort_order ASC, symbol ASC",
                (sleeve_id,),
            )
        else:
            rows = self.fetchall(
                "SELECT * FROM tape_watch_prefs ORDER BY sleeve_id ASC, sort_order ASC, symbol ASC"
            )
        for row in rows:
            row["hidden"] = bool(int(row.get("hidden") or 0))
            row["sort_order"] = int(row.get("sort_order") or 0)
        return rows

    def upsert_tape_watch_pref(
        self,
        sleeve_id: str,
        symbol: str,
        *,
        hidden: bool = False,
        sort_order: int = 0,
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO tape_watch_prefs (sleeve_id, symbol, hidden, sort_order, updated)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(sleeve_id, symbol) DO UPDATE SET
                 hidden = excluded.hidden,
                 sort_order = excluded.sort_order,
                 updated = excluded.updated""",
            (sleeve_id, symbol, 1 if hidden else 0, int(sort_order), now),
        )
        self._conn.commit()
        row = self.fetchone(
            "SELECT * FROM tape_watch_prefs WHERE sleeve_id = ? AND symbol = ?",
            (sleeve_id, symbol),
        )
        assert row is not None
        row["hidden"] = bool(int(row.get("hidden") or 0))
        row["sort_order"] = int(row.get("sort_order") or 0)
        return row

    def delete_tape_watch_pref(self, sleeve_id: str, symbol: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM tape_watch_prefs WHERE sleeve_id = ? AND symbol = ?",
            (sleeve_id, symbol),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def add_sputnik_intel(
        self,
        *,
        sleeve_id: str | None,
        symbol: str | None,
        kind: str,
        title: str,
        body: str,
        source: str,
        published_at: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        cur = self._conn.execute(
            """INSERT INTO sputnik_intel (
                 sleeve_id, symbol, kind, title, body, source, published_at, created_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (sleeve_id, symbol, kind, title, body, source, published_at, now),
        )
        self._conn.commit()
        row = self.fetchone("SELECT * FROM sputnik_intel WHERE id = ?", (cur.lastrowid,))
        assert row is not None
        row["promotion_eligible"] = False
        row["note"] = "仅作研究笔记 · 不作晋升依据"
        return row

    def list_sputnik_intel(
        self,
        *,
        sleeve_id: str | None = None,
        symbol: str | None = None,
        kind: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM sputnik_intel WHERE 1=1"
        params: list[Any] = []
        if sleeve_id:
            sql += " AND sleeve_id = ?"
            params.append(sleeve_id)
        if symbol:
            sql += " AND symbol = ?"
            params.append(symbol)
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, min(200, int(limit))))
        rows = self.fetchall(sql, tuple(params))
        for row in rows:
            row["promotion_eligible"] = False
            row["note"] = "仅作研究笔记 · 不作晋升依据"
        return rows

    def add_self_improve_stage(
        self,
        stage_id: str,
        *,
        mode: str,
        goal: str,
        sleeves: list[str],
        inventory: dict[str, Any],
        resources: dict[str, Any],
        requested_scopes: list[str],
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO self_improve_stages (
                 id, status, mode, goal, sleeves, inventory, resources, requested_scopes,
                 granted_scopes, denied_scopes, briefing, created, updated, started, finished
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?, NULL, NULL)""",
            (
                stage_id,
                "proposed",
                mode,
                goal,
                json.dumps(sleeves),
                json.dumps(inventory, default=str),
                json.dumps(resources, default=str),
                json.dumps(requested_scopes),
                now,
                now,
            ),
        )
        self._conn.commit()
        row = self.get_self_improve_stage(stage_id)
        assert row is not None
        return row

    def get_self_improve_stage(self, stage_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM self_improve_stages WHERE id = ?", (stage_id,))
        return _stage_public(row)

    def list_self_improve_stages(
        self,
        limit: int = 8,
        *,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        if status:
            rows = self.fetchall(
                "SELECT * FROM self_improve_stages WHERE status = ? ORDER BY created DESC LIMIT ?",
                (str(status), int(limit)),
            )
        else:
            rows = self.fetchall(
                "SELECT * FROM self_improve_stages ORDER BY created DESC LIMIT ?",
                (int(limit),),
            )
        return [item for item in (_stage_public(row) for row in rows) if item]

    def last_self_improve_stage(self, status: str | None = None) -> dict[str, Any] | None:
        if status:
            row = self.fetchone(
                "SELECT * FROM self_improve_stages WHERE status = ? ORDER BY created DESC LIMIT 1",
                (status,),
            )
        else:
            row = self.fetchone("SELECT * FROM self_improve_stages ORDER BY created DESC LIMIT 1")
        return _stage_public(row)

    def patch_self_improve_stage(self, stage_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "status",
            "granted_scopes",
            "denied_scopes",
            "briefing",
            "started",
            "finished",
            "cancel_requested",
        }
        sets: list[str] = ["updated = ?"]
        values: list[Any] = [utcnow()]
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"granted_scopes", "denied_scopes", "briefing"} and not isinstance(value, str):
                value = json.dumps(value, default=str)
            sets.append(f"{key} = ?")
            values.append(value)
        values.append(stage_id)
        with self._lock:
            self._conn.execute(f"UPDATE self_improve_stages SET {', '.join(sets)} WHERE id = ?", values)
            self._conn.commit()
            return self.get_self_improve_stage(stage_id)

    def get_self_improve_schedule(self) -> dict[str, Any]:
        row = self.fetchone("SELECT * FROM self_improve_schedule WHERE id = 'default'")
        if row:
            return _schedule_public(row)
        now = utcnow()
        self._conn.execute(
            """INSERT INTO self_improve_schedule
               (id, enabled, paused, interval_seconds, standing_scopes, last_tick, last_stage_id, informed_at, created, updated)
               VALUES ('default', 0, 0, 86400, '[]', NULL, NULL, NULL, ?, ?)""",
            (now, now),
        )
        self._conn.commit()
        row = self.fetchone("SELECT * FROM self_improve_schedule WHERE id = 'default'")
        assert row is not None
        return _schedule_public(row)

    def patch_self_improve_schedule(self, fields: dict[str, Any]) -> dict[str, Any]:
        self.get_self_improve_schedule()
        allowed = {
            "enabled",
            "paused",
            "interval_seconds",
            "standing_scopes",
            "last_tick",
            "last_stage_id",
            "informed_at",
        }
        sets: list[str] = ["updated = ?"]
        values: list[Any] = [utcnow()]
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"enabled", "paused"}:
                value = 1 if value else 0
            if key == "standing_scopes" and not isinstance(value, str):
                value = json.dumps(list(value or []), ensure_ascii=False)
            sets.append(f"{key} = ?")
            values.append(value)
        values.append("default")
        self._conn.execute(f"UPDATE self_improve_schedule SET {', '.join(sets)} WHERE id = ?", values)
        self._conn.commit()
        return self.get_self_improve_schedule()

    def add_self_improve_lesson(self, stage_id: str, sleeve_id: str | None, lesson: str, evidence: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO self_improve_lessons (stage_id, sleeve_id, lesson, evidence, created) VALUES (?, ?, ?, ?, ?)",
            (stage_id, sleeve_id, lesson, json.dumps(evidence, default=str), utcnow()),
        )
        self._conn.commit()

    def list_self_improve_lessons(self, limit: int = 12) -> list[dict[str, Any]]:
        rows = self.fetchall("SELECT * FROM self_improve_lessons ORDER BY id DESC LIMIT ?", (int(limit),))
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            raw = item.get("evidence")
            if isinstance(raw, str):
                try:
                    item["evidence"] = json.loads(raw)
                except json.JSONDecodeError:
                    pass
            out.append(item)
        return out

    def add_sentiment_snapshot(self, payload: dict[str, Any]) -> dict[str, Any]:
        created = utcnow()
        self._conn.execute(
            "INSERT INTO sentiment_snapshots (created, payload) VALUES (?, ?)",
            (created, json.dumps(payload, default=str)),
        )
        self._conn.commit()
        return {"created": created, **payload}

    def latest_sentiment(self) -> dict[str, Any] | None:
        row = self.fetchone("SELECT created, payload FROM sentiment_snapshots ORDER BY id DESC LIMIT 1")
        if row is None:
            return None
        raw = row.get("payload")
        try:
            data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except json.JSONDecodeError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        data["created"] = row.get("created")
        return data

    # ---- Phase 1 持久执行与实验缓存 CRUD ----

    def get_trial_counter(self, sleeve_id: str) -> int:
        row = self.fetchone(
            "SELECT total_trials FROM trial_counters WHERE sleeve_id = ?",
            (str(sleeve_id),),
        )
        return int(row["total_trials"]) if row else 0

    def increment_trial_counter(self, sleeve_id: str, delta: int = 1) -> int:
        sid = str(sleeve_id)
        step = max(1, int(delta))
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT INTO trial_counters (sleeve_id, total_trials, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(sleeve_id) DO UPDATE SET
                     total_trials = trial_counters.total_trials + excluded.total_trials,
                     updated_at = excluded.updated_at""",
                (sid, step, now),
            )
            self._conn.commit()
            return self.get_trial_counter(sid)

    @staticmethod
    def _parse_experiment_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        for src_key, dst_key in (
            ("params_json", "params"),
            ("metrics_json", "metrics"),
            ("validation_json", "validation"),
        ):
            raw = out.get(src_key)
            if isinstance(raw, str) and raw:
                try:
                    out[dst_key] = json.loads(raw)
                except json.JSONDecodeError:
                    out[dst_key] = {}
            elif isinstance(raw, dict):
                out[dst_key] = raw
            else:
                out[dst_key] = {}
        out["passed"] = bool(int(out.get("passed") or 0))
        return out

    def get_experiment_cache(self, cache_key: str) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM experiment_cache WHERE cache_key = ?",
            (str(cache_key),),
        )
        return self._parse_experiment_row(row)

    def get_experiment_by_id(self, experiment_id: str) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM experiment_cache WHERE experiment_id = ?",
            (str(experiment_id),),
        )
        return self._parse_experiment_row(row)

    def put_experiment_cache(
        self,
        *,
        cache_key: str,
        experiment_id: str,
        sleeve_id: str,
        symbol: str | None,
        ast_hash: str,
        expr_text: str,
        hypothesis: str | None,
        as_of: str | None,
        params: dict[str, Any],
        metrics: dict[str, Any],
        validation: dict[str, Any],
        critique_code: str,
        passed: bool,
    ) -> dict[str, Any]:
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO experiment_cache (
                     cache_key, experiment_id, sleeve_id, symbol, ast_hash, expr_text,
                     hypothesis, as_of, params_json, metrics_json, validation_json,
                     critique_code, passed, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(cache_key),
                    str(experiment_id),
                    str(sleeve_id),
                    str(symbol) if symbol else None,
                    str(ast_hash),
                    str(expr_text),
                    str(hypothesis or ""),
                    str(as_of) if as_of else None,
                    json.dumps(params or {}, ensure_ascii=False, default=str),
                    json.dumps(metrics or {}, ensure_ascii=False, default=str),
                    json.dumps(validation or {}, ensure_ascii=False, default=str),
                    str(critique_code or ""),
                    1 if passed else 0,
                    now,
                ),
            )
            self._conn.commit()
            return self.get_experiment_cache(cache_key) or {}

    def list_experiment_cache(
        self,
        sleeve_id: str | None = None,
        passed_only: bool = False,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if passed_only:
            clauses.append("passed = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM experiment_cache {where} ORDER BY created_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        rows = self.fetchall(sql, tuple(params))
        return [parsed for r in rows if (parsed := self._parse_experiment_row(r)) is not None]

    def upsert_agent_run(
        self,
        *,
        run_id: str,
        kind: str,
        status: str,
        ref_id: str | None = None,
        current_step: str | None = None,
        checkpoint: dict[str, Any] | None = None,
        budget: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_detail: str | None = None,
        pid: int | None = None,
        finished_at: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT INTO agent_runs (
                     run_id, kind, ref_id, status, current_step, checkpoint_json, budget_json,
                     error_code, error_detail, pid, heartbeat_at, created_at, updated_at, finished_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(run_id) DO UPDATE SET
                     status = excluded.status,
                     current_step = excluded.current_step,
                     checkpoint_json = excluded.checkpoint_json,
                     budget_json = excluded.budget_json,
                     error_code = excluded.error_code,
                     error_detail = excluded.error_detail,
                     pid = COALESCE(excluded.pid, agent_runs.pid),
                     heartbeat_at = excluded.heartbeat_at,
                     updated_at = excluded.updated_at,
                     finished_at = COALESCE(excluded.finished_at, agent_runs.finished_at)""",
                (
                    str(run_id),
                    str(kind),
                    str(ref_id) if ref_id else None,
                    str(status),
                    str(current_step) if current_step else None,
                    json.dumps(checkpoint or {}, ensure_ascii=False, default=str),
                    json.dumps(budget or {}, ensure_ascii=False, default=str),
                    str(error_code) if error_code else None,
                    str(error_detail) if error_detail else None,
                    int(pid) if pid is not None else None,
                    now,
                    now,
                    now,
                    str(finished_at) if finished_at else None,
                ),
            )
            self._conn.commit()
            return self.get_agent_run(run_id) or {}

    def get_agent_run(self, run_id: str) -> dict[str, Any] | None:
        row = self.fetchone("SELECT * FROM agent_runs WHERE run_id = ?", (str(run_id),))
        return self._parse_agent_run_row(row)

    @staticmethod
    def _parse_agent_run_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        for src, dst in (("checkpoint_json", "checkpoint"), ("budget_json", "budget")):
            raw = out.get(src)
            try:
                out[dst] = json.loads(raw) if isinstance(raw, str) and raw else {}
            except json.JSONDecodeError:
                out[dst] = {}
        return out

    def list_agent_runs(
        self,
        status: str | None = None,
        kind: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(str(status))
        if kind:
            clauses.append("kind = ?")
            params.append(str(kind))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM agent_runs {where} ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        rows = self.fetchall(sql, tuple(params))
        return [parsed for r in rows if (parsed := self._parse_agent_run_row(r)) is not None]

    def get_agent_run_by_ref(self, kind: str, ref_id: str) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM agent_runs WHERE kind = ? AND ref_id = ? ORDER BY updated_at DESC LIMIT 1",
            (str(kind), str(ref_id)),
        )
        return self._parse_agent_run_row(row)

    def upsert_run_step(
        self,
        *,
        run_id: str,
        step_key: str,
        label: str,
        status: str,
        attempt: int = 1,
        input_hash: str | None = None,
        output: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_detail: str | None = None,
        duration_ms: int | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._conn.execute(
                """INSERT INTO run_steps (
                     run_id, step_key, label, status, attempt, input_hash, output_json,
                     error_code, error_detail, duration_ms, started_at, finished_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(run_id, step_key) DO UPDATE SET
                     label = excluded.label,
                     status = excluded.status,
                     attempt = excluded.attempt,
                     input_hash = COALESCE(excluded.input_hash, run_steps.input_hash),
                     output_json = COALESCE(excluded.output_json, run_steps.output_json),
                     error_code = excluded.error_code,
                     error_detail = excluded.error_detail,
                     duration_ms = COALESCE(excluded.duration_ms, run_steps.duration_ms),
                     started_at = COALESCE(run_steps.started_at, excluded.started_at),
                     finished_at = COALESCE(excluded.finished_at, run_steps.finished_at)""",
                (
                    str(run_id),
                    str(step_key),
                    str(label),
                    str(status),
                    max(1, int(attempt)),
                    str(input_hash) if input_hash else None,
                    json.dumps(output, ensure_ascii=False, default=str) if output is not None else None,
                    str(error_code) if error_code else None,
                    str(error_detail) if error_detail else None,
                    int(duration_ms) if duration_ms is not None else None,
                    str(started_at) if started_at else None,
                    str(finished_at) if finished_at else None,
                ),
            )
            self._conn.commit()
            row = self.fetchone(
                "SELECT * FROM run_steps WHERE run_id = ? AND step_key = ?",
                (str(run_id), str(step_key)),
            )
            return dict(row) if row else {}

    def list_run_steps(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.fetchall(
            "SELECT * FROM run_steps WHERE run_id = ? ORDER BY id ASC",
            (str(run_id),),
        )
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            raw = item.get("output_json")
            if isinstance(raw, str) and raw:
                try:
                    item["output"] = json.loads(raw)
                except json.JSONDecodeError:
                    item["output"] = None
            else:
                item["output"] = None
            out.append(item)
        return out

    # ---- Phase 2 结构化特征数仓 CRUD ----

    @staticmethod
    def _pit_cutoff_iso(as_of: str | None) -> str | None:
        text = str(as_of or "").strip()
        if not text:
            return None
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            return text + "T23:59:59+00:00"
        return text

    def upsert_market_features(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        import math

        now = utcnow()
        batch: list[tuple[Any, ...]] = []
        for row in rows:
            try:
                val = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(val):
                continue
            sleeve_id = str(row.get("sleeve_id") or "").strip()
            symbol = str(row.get("symbol") or "").strip().upper()
            ts = str(row.get("ts") or "").strip()
            feature_name = str(row.get("feature_name") or "").strip()
            published_at = str(row.get("published_at") or ts).strip()
            source = str(row.get("source") or "local").strip()
            if not (sleeve_id and symbol and ts and feature_name and published_at):
                continue
            batch.append((sleeve_id, symbol, ts, feature_name, val, published_at, now, source))
        if not batch:
            return 0
        with self._lock:
            self._conn.executemany(
                """INSERT INTO market_features (
                     sleeve_id, symbol, ts, feature_name, value, published_at, created_at, source
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(sleeve_id, symbol, ts, feature_name) DO UPDATE SET
                     value = excluded.value,
                     published_at = excluded.published_at,
                     created_at = excluded.created_at,
                     source = excluded.source""",
                batch,
            )
            self._conn.commit()
        return len(batch)

    def list_market_features(
        self,
        sleeve_id: str,
        *,
        symbol: str | None = None,
        symbols: list[str] | tuple[str, ...] | None = None,
        feature_name: str | None = None,
        as_of: str | None = None,
        limit: int = 5000,
    ) -> list[dict[str, Any]]:
        clauses = ["sleeve_id = ?"]
        params: list[Any] = [str(sleeve_id)]
        if symbol:
            clauses.append("symbol = ?")
            params.append(str(symbol).strip().upper())
        elif symbols:
            clean = [str(s).strip().upper() for s in symbols if str(s).strip()]
            if not clean:
                return []
            placeholders = ",".join("?" for _ in clean)
            clauses.append(f"symbol IN ({placeholders})")
            params.extend(clean)
        if feature_name:
            clauses.append("feature_name = ?")
            params.append(str(feature_name).strip())
        cutoff = self._pit_cutoff_iso(as_of)
        if cutoff:
            clauses.append("published_at <= ? AND ts <= ?")
            params.extend([cutoff, cutoff])
        sql = (
            f"SELECT * FROM market_features WHERE {' AND '.join(clauses)} "
            f"ORDER BY ts ASC, published_at ASC LIMIT ?"
        )
        params.append(max(1, int(limit)))
        return self.fetchall(sql, tuple(params))

    def feature_coverage(self, sleeve_id: str) -> list[dict[str, Any]]:
        rows = self.fetchall(
            """SELECT
                 feature_name,
                 COUNT(DISTINCT symbol) AS symbols_n,
                 COUNT(*) AS rows_n,
                 MIN(ts) AS first_ts,
                 MAX(ts) AS last_ts,
                 MAX(published_at) AS last_published_at
               FROM market_features
               WHERE sleeve_id = ?
               GROUP BY feature_name
               ORDER BY feature_name ASC""",
            (str(sleeve_id),),
        )
        return [
            {
                "feature_name": str(r["feature_name"]),
                "symbols_n": int(r["symbols_n"] or 0),
                "rows_n": int(r["rows_n"] or 0),
                "first_ts": r.get("first_ts"),
                "last_ts": r.get("last_ts"),
                "last_published_at": r.get("last_published_at"),
            }
            for r in rows
        ]

    def upsert_fundamental_pit(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        import math

        now = utcnow()
        batch: list[tuple[Any, ...]] = []
        for row in rows:
            try:
                val = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(val):
                continue
            symbol = str(row.get("symbol") or "").strip().upper()
            metric = str(row.get("metric") or "").strip()
            period_end = str(row.get("period_end") or "").strip()
            filing_date = str(row.get("filing_date") or "").strip()
            source = str(row.get("source") or "pit_filing").strip()
            if not (symbol and metric and period_end and filing_date):
                continue
            batch.append((symbol, metric, period_end, filing_date, val, source, now))
        if not batch:
            return 0
        with self._lock:
            self._conn.executemany(
                """INSERT INTO fundamental_pit (
                     symbol, metric, period_end, filing_date, value, source, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(symbol, metric, period_end, filing_date) DO UPDATE SET
                     value = excluded.value,
                     source = excluded.source,
                     created_at = excluded.created_at""",
                batch,
            )
            self._conn.commit()
        return len(batch)

    def list_fundamental_pit(
        self,
        *,
        symbol: str | None = None,
        metric: str | None = None,
        as_of: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if symbol:
            clauses.append("symbol = ?")
            params.append(str(symbol).strip().upper())
        if metric:
            clauses.append("metric = ?")
            params.append(str(metric).strip())
        if as_of:
            cutoff_day = str(as_of).strip()[:10]
            clauses.append("substr(filing_date, 1, 10) <= ?")
            params.append(cutoff_day)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM fundamental_pit {where} ORDER BY filing_date ASC, period_end ASC LIMIT ?"
        params.append(max(1, int(limit)))
        return self.fetchall(sql, tuple(params))

    # ---- Phase 2 科研假设与实验谱系 CRUD ----

    def upsert_research_hypothesis(
        self,
        *,
        hypothesis_id: str,
        sleeve_id: str,
        eval_mode: str,
        rationale: str,
        holding_horizon: str,
        failure_condition: str,
        status: str = "active",
        run_id: str | None = None,
        novelty_note: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT INTO research_hypotheses (
                     hypothesis_id, run_id, sleeve_id, eval_mode, rationale,
                     holding_horizon, failure_condition, novelty_note, status,
                     created_at, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(hypothesis_id) DO UPDATE SET
                     run_id = COALESCE(excluded.run_id, research_hypotheses.run_id),
                     rationale = excluded.rationale,
                     holding_horizon = excluded.holding_horizon,
                     failure_condition = excluded.failure_condition,
                     novelty_note = COALESCE(excluded.novelty_note, research_hypotheses.novelty_note),
                     status = excluded.status,
                     updated_at = excluded.updated_at""",
                (
                    str(hypothesis_id),
                    str(run_id) if run_id else None,
                    str(sleeve_id),
                    str(eval_mode),
                    str(rationale),
                    str(holding_horizon),
                    str(failure_condition),
                    str(novelty_note) if novelty_note else None,
                    str(status),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            row = self.fetchone(
                "SELECT * FROM research_hypotheses WHERE hypothesis_id = ?",
                (str(hypothesis_id),),
            )
            return dict(row) if row else {}

    def list_research_hypotheses(
        self,
        *,
        sleeve_id: str | None = None,
        run_id: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if run_id:
            clauses.append("run_id = ?")
            params.append(str(run_id))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM research_hypotheses {where} ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        return self.fetchall(sql, tuple(params))

    @staticmethod
    def _parse_lineage_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        for src, dst in (("metrics_json", "metrics"), ("validation_json", "validation")):
            raw = out.get(src)
            try:
                out[dst] = json.loads(raw) if isinstance(raw, str) and raw else {}
            except json.JSONDecodeError:
                out[dst] = {}
        out["passed"] = bool(int(out.get("passed") or 0))
        return out

    def add_experiment_lineage(
        self,
        *,
        experiment_id: str,
        hypothesis_id: str,
        sleeve_id: str,
        eval_mode: str,
        expr_text: str,
        canonical_expr: str,
        ast_hash: str,
        mutation_kind: str,
        generation: int = 0,
        metrics: dict[str, Any] | None = None,
        validation: dict[str, Any] | None = None,
        critique_code: str = "",
        critique_zh: str = "",
        max_corr: float | None = None,
        passed: bool = False,
        tokens_used: int = 0,
        parent_experiment_id: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO experiment_lineage (
                     experiment_id, parent_experiment_id, run_id, hypothesis_id, sleeve_id,
                     eval_mode, expr_text, canonical_expr, ast_hash, mutation_kind,
                     generation, metrics_json, validation_json, critique_code, critique_zh,
                     max_corr, passed, tokens_used, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(experiment_id),
                    str(parent_experiment_id) if parent_experiment_id else None,
                    str(run_id) if run_id else None,
                    str(hypothesis_id),
                    str(sleeve_id),
                    str(eval_mode),
                    str(expr_text),
                    str(canonical_expr),
                    str(ast_hash),
                    str(mutation_kind),
                    int(generation),
                    json.dumps(metrics or {}, ensure_ascii=False, default=str),
                    json.dumps(validation or {}, ensure_ascii=False, default=str),
                    str(critique_code or ""),
                    str(critique_zh or ""),
                    float(max_corr) if max_corr is not None else None,
                    1 if passed else 0,
                    int(tokens_used or 0),
                    now,
                ),
            )
            self._conn.commit()
            return self.get_experiment_lineage(experiment_id) or {}

    def get_experiment_lineage(self, experiment_id: str) -> dict[str, Any] | None:
        row = self.fetchone(
            "SELECT * FROM experiment_lineage WHERE experiment_id = ?",
            (str(experiment_id),),
        )
        return self._parse_lineage_row(row)

    def list_experiment_lineage(
        self,
        *,
        sleeve_id: str | None = None,
        run_id: str | None = None,
        passed_only: bool = False,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if run_id:
            clauses.append("run_id = ?")
            params.append(str(run_id))
        if passed_only:
            clauses.append("passed = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM experiment_lineage {where} ORDER BY created_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        rows = self.fetchall(sql, tuple(params))
        return [parsed for r in rows if (parsed := self._parse_lineage_row(r)) is not None]

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def fetchone(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _parse_eval_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        raw = out.get("cases_json")
        try:
            loaded = json.loads(raw) if isinstance(raw, str) and raw else []
            out["cases"] = loaded if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            out["cases"] = []
        out["passed"] = bool(int(out.get("passed") or 0))
        out["score_n"] = int(out.get("score_n") or 0)
        out["total_n"] = int(out.get("total_n") or 0)
        return out

    def add_eval_run(
        self,
        *,
        eval_id: str,
        suite: str,
        passed: bool,
        score_n: int,
        total_n: int,
        summary_zh: str,
        cases: list[dict[str, Any]] | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        ts = str(created_at or "").strip() or utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO eval_runs (
                     eval_id, suite, passed, score_n, total_n, summary_zh, cases_json, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(eval_id),
                    str(suite or "all"),
                    1 if passed else 0,
                    int(score_n),
                    int(total_n),
                    str(summary_zh or ""),
                    json.dumps(cases or [], ensure_ascii=False, default=str),
                    ts,
                ),
            )
            self._conn.commit()
            row = self.fetchone("SELECT * FROM eval_runs WHERE eval_id = ?", (str(eval_id),))
            return self._parse_eval_row(row) or {}

    def latest_eval_run(self, suite: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            if suite:
                row = self.fetchone(
                    "SELECT * FROM eval_runs WHERE suite = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                    (str(suite),),
                )
            else:
                row = self.fetchone(
                    "SELECT * FROM eval_runs ORDER BY created_at DESC, rowid DESC LIMIT 1"
                )
            return self._parse_eval_row(row)

    def list_eval_runs(self, limit: int = 20, *, suite: str | None = None) -> list[dict[str, Any]]:
        cap = max(1, int(limit or 20))
        with self._lock:
            if suite:
                rows = self.fetchall(
                    "SELECT * FROM eval_runs WHERE suite = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (str(suite), cap),
                )
            else:
                rows = self.fetchall(
                    "SELECT * FROM eval_runs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (cap,),
                )
            return [parsed for r in rows if (parsed := self._parse_eval_row(r)) is not None]

    # ---- Phase 4 纸面优先 OMS 与独立对账 CRUD ----

    @staticmethod
    def _parse_oms_order_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        raw = out.get("meta_json")
        try:
            loaded = json.loads(raw) if isinstance(raw, str) and raw else {}
            out["meta"] = loaded if isinstance(loaded, dict) else {}
        except json.JSONDecodeError:
            out["meta"] = {}
        out["qty_target"] = float(out.get("qty_target") or 0.0)
        out["qty_filled"] = float(out.get("qty_filled") or 0.0)
        out["slice_index"] = int(out.get("slice_index") or 0)
        return out

    @staticmethod
    def _parse_reconcile_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        raw = out.get("discrepancies_json")
        try:
            loaded = json.loads(raw) if isinstance(raw, str) and raw else []
            out["discrepancies"] = loaded if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            out["discrepancies"] = []
        out["kill_tripped"] = bool(int(out.get("kill_tripped") or 0))
        return out

    def upsert_oms_order(
        self,
        *,
        client_order_id: str,
        sleeve_id: str,
        symbol: str,
        side: str,
        order_type: str,
        qty_target: float,
        status: str,
        asteroid_id: str | None = None,
        qty_filled: float = 0.0,
        limit_price: float | None = None,
        avg_fill_price: float | None = None,
        expected_mid: float | None = None,
        expected_cost_bps: float | None = None,
        realized_cost_bps: float | None = None,
        parent_batch_id: str | None = None,
        slice_index: int = 0,
        sandbox: str = "second",
        reason: str | None = None,
        meta: dict[str, Any] | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        created = str(created_at or "").strip() or now
        updated = str(updated_at or "").strip() or now
        with self._lock:
            self._conn.execute(
                """INSERT INTO oms_orders (
                     client_order_id, sleeve_id, asteroid_id, symbol, side, order_type,
                     qty_target, qty_filled, limit_price, avg_fill_price, expected_mid,
                     expected_cost_bps, realized_cost_bps, status, parent_batch_id,
                     slice_index, sandbox, reason, meta_json, created_at, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(client_order_id) DO UPDATE SET
                     qty_filled = excluded.qty_filled,
                     limit_price = COALESCE(excluded.limit_price, oms_orders.limit_price),
                     avg_fill_price = COALESCE(excluded.avg_fill_price, oms_orders.avg_fill_price),
                     expected_mid = COALESCE(excluded.expected_mid, oms_orders.expected_mid),
                     expected_cost_bps = COALESCE(excluded.expected_cost_bps, oms_orders.expected_cost_bps),
                     realized_cost_bps = COALESCE(excluded.realized_cost_bps, oms_orders.realized_cost_bps),
                     status = excluded.status,
                     reason = excluded.reason,
                     meta_json = excluded.meta_json,
                     updated_at = excluded.updated_at""",
                (
                    str(client_order_id),
                    str(sleeve_id),
                    str(asteroid_id) if asteroid_id else None,
                    str(symbol).strip().upper(),
                    str(side).strip().lower(),
                    str(order_type).strip().lower(),
                    float(qty_target),
                    float(qty_filled),
                    float(limit_price) if limit_price is not None else None,
                    float(avg_fill_price) if avg_fill_price is not None else None,
                    float(expected_mid) if expected_mid is not None else None,
                    float(expected_cost_bps) if expected_cost_bps is not None else None,
                    float(realized_cost_bps) if realized_cost_bps is not None else None,
                    str(status).strip().lower(),
                    str(parent_batch_id) if parent_batch_id else None,
                    int(slice_index),
                    str(sandbox or "second").strip().lower(),
                    str(reason) if reason else None,
                    json.dumps(meta or {}, ensure_ascii=False, default=str),
                    created,
                    updated,
                ),
            )
            self._conn.commit()
            return self.get_oms_order(client_order_id) or {}

    def get_oms_order(self, client_order_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.fetchone(
                "SELECT * FROM oms_orders WHERE client_order_id = ?",
                (str(client_order_id),),
            )
            return self._parse_oms_order_row(row)

    def list_oms_orders(
        self,
        sleeve_id: str | None = None,
        *,
        status: str | None = None,
        parent_batch_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if status:
            clauses.append("status = ?")
            params.append(str(status).strip().lower())
        if parent_batch_id:
            clauses.append("parent_batch_id = ?")
            params.append(str(parent_batch_id))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM oms_orders {where} ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(max(1, int(limit or 100)))
        with self._lock:
            rows = self.fetchall(sql, tuple(params))
            return [parsed for r in rows if (parsed := self._parse_oms_order_row(r)) is not None]

    def add_oms_fill(
        self,
        *,
        fill_id: str,
        client_order_id: str,
        sleeve_id: str,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        fee: float = 0.0,
        liquidity_role: str = "taker",
        slippage_bps: float = 0.0,
        fill_ts: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        fts = str(fill_ts or "").strip() or now
        created = str(created_at or "").strip() or now
        with self._lock:
            self._conn.execute(
                """INSERT OR IGNORE INTO oms_fills (
                     fill_id, client_order_id, sleeve_id, symbol, side, quantity,
                     price, fee, liquidity_role, slippage_bps, fill_ts, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(fill_id),
                    str(client_order_id),
                    str(sleeve_id),
                    str(symbol).strip().upper(),
                    str(side).strip().lower(),
                    float(quantity),
                    float(price),
                    float(fee),
                    str(liquidity_role).strip().lower(),
                    float(slippage_bps),
                    fts,
                    created,
                ),
            )
            self._conn.commit()
            row = self.fetchone("SELECT * FROM oms_fills WHERE fill_id = ?", (str(fill_id),))
            return dict(row) if row else {}

    def list_oms_fills(
        self,
        sleeve_id: str | None = None,
        *,
        client_order_id: str | None = None,
        symbol: str | None = None,
        limit: int = 500,
        ascending: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if client_order_id:
            clauses.append("client_order_id = ?")
            params.append(str(client_order_id))
        if symbol:
            clauses.append("symbol = ?")
            params.append(str(symbol).strip().upper())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "ASC" if ascending else "DESC"
        sql = f"SELECT * FROM oms_fills {where} ORDER BY fill_ts {order}, rowid {order} LIMIT ?"
        params.append(max(1, int(limit or 500)))
        with self._lock:
            return self.fetchall(sql, tuple(params))

    def add_reconciliation_event(
        self,
        *,
        event_id: str,
        sleeve_id: str,
        status: str,
        local_cash: float | None = None,
        ref_cash: float | None = None,
        cash_diff_pct: float | None = None,
        max_qty_diff: float | None = None,
        discrepancies: list[dict[str, Any]] | None = None,
        kill_tripped: bool = False,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        ts = str(created_at or "").strip() or utcnow()
        with self._lock:
            self._conn.execute(
                """INSERT INTO reconciliation_events (
                     event_id, sleeve_id, status, local_cash, ref_cash, cash_diff_pct,
                     max_qty_diff, discrepancies_json, kill_tripped, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(event_id),
                    str(sleeve_id),
                    str(status).strip().lower(),
                    float(local_cash) if local_cash is not None else None,
                    float(ref_cash) if ref_cash is not None else None,
                    float(cash_diff_pct) if cash_diff_pct is not None else None,
                    float(max_qty_diff) if max_qty_diff is not None else None,
                    json.dumps(discrepancies or [], ensure_ascii=False, default=str),
                    1 if kill_tripped else 0,
                    ts,
                ),
            )
            self._conn.commit()
            row = self.fetchone(
                "SELECT * FROM reconciliation_events WHERE event_id = ?",
                (str(event_id),),
            )
            return self._parse_reconcile_row(row) or {}

    def list_reconciliation_events(
        self,
        sleeve_id: str | None = None,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if sleeve_id:
            clauses.append("sleeve_id = ?")
            params.append(str(sleeve_id))
        if status:
            clauses.append("status = ?")
            params.append(str(status).strip().lower())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM reconciliation_events {where} ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(max(1, int(limit or 50)))
        with self._lock:
            rows = self.fetchall(sql, tuple(params))
            return [parsed for r in rows if (parsed := self._parse_reconcile_row(r)) is not None]

    def latest_reconciliation_event(self, sleeve_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.fetchone(
                """SELECT * FROM reconciliation_events
                   WHERE sleeve_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (str(sleeve_id),),
            )
            return self._parse_reconcile_row(row)
