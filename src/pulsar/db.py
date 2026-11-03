from __future__ import annotations

import json
import sqlite3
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
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_sessions (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  model TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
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
  finished TEXT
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
"""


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
    return out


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


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {row[1] for row in rows}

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
        if "sleeve_id" not in mem_cols:
            self._conn.execute("ALTER TABLE memories ADD COLUMN sleeve_id TEXT")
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

    def audit(self, actor: str, action: str, payload: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, payload) VALUES (?, ?, ?, ?)",
            (utcnow(), actor, action, json.dumps(payload, default=str)),
        )
        self._conn.commit()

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
        self, title: str, reason: str, factor_id: str | None = None, sleeve_id: str | None = None
    ) -> None:
        self._conn.execute(
            "INSERT INTO memories (factor_id, sleeve_id, title, reason, created) VALUES (?, ?, ?, ?, ?)",
            (factor_id, sleeve_id, title, reason, utcnow()),
        )
        self._conn.commit()

    def recent_memories(self, sleeve_id: str, topk: int) -> list[dict[str, Any]]:
        limit = max(0, int(topk))
        if limit == 0:
            return []
        return self.fetchall(
            """SELECT factor_id, sleeve_id, title, reason, created FROM memories
               WHERE sleeve_id = ? OR sleeve_id IS NULL
               ORDER BY id DESC LIMIT ?""",
            (sleeve_id, limit),
        )

    def add_order(self, fill: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO orders (
                 id, market_id, symbol, side, quantity, price, fee, mode,
                 factor_id, sleeve_id, asteroid_id, tape, ts
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
            ),
        )
        self._conn.commit()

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
    ) -> dict[str, Any]:
        now = utcnow()
        self._conn.execute(
            """INSERT INTO asteroids (
                 id, name, sleeve_id, factor_id, hypothesis, evidence,
                 hypothesis_locked, pinned, legs, style, stop_loss_pct, take_profit_pct, created, updated
               ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?, ?)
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
                now,
                now,
            ),
        )
        self._conn.commit()
        row = self.get_asteroid(asteroid_id)
        assert row is not None
        return row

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
        return self.fetchone("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))

    def list_chat_sessions(self, limit: int = 40) -> list[dict[str, Any]]:
        return self.fetchall(
            "SELECT * FROM chat_sessions ORDER BY updated DESC LIMIT ?",
            (limit,),
        )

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

    def list_self_improve_stages(self, limit: int = 8) -> list[dict[str, Any]]:
        rows = self.fetchall("SELECT * FROM self_improve_stages ORDER BY created DESC LIMIT ?", (int(limit),))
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
        self._conn.execute(f"UPDATE self_improve_stages SET {', '.join(sets)} WHERE id = ?", values)
        self._conn.commit()
        return self.get_self_improve_stage(stage_id)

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

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def fetchone(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row else None
