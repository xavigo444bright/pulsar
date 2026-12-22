"""本地 SQLite 持久执行引擎：僵尸自愈、步骤级原子断点续跑与网络瞬断退避重试。

不引入任何外部队列或守护服务；严格只针对瞬时网络/限流故障重试，逻辑错误与取消指令立刻停止。
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from pulsar.db import Database, utcnow

_TRANSIENT_HTTP_CODES = frozenset({429, 502, 503, 504})
_TRANSIENT_STREAM_ERRORS = {
    "stream_429": "rate_limit",
    "stream_502": "transient_network",
    "stream_503": "transient_network",
    "stream_504": "transient_network",
}
_TRANSIENT_ERRNOS = frozenset(
    code
    for name in (
        "ECONNRESET",
        "ECONNREFUSED",
        "ECONNABORTED",
        "ETIMEDOUT",
        "EHOSTUNREACH",
        "ENETUNREACH",
        "ENETDOWN",
        "EPIPE",
    )
    if (code := getattr(errno, name, None)) is not None
)

ZOMBIE_DETAIL_ZH = "服务重启或意外中断，已完成步骤已保留，可从断点继续"


class RunInterrupted(RuntimeError):
    """瞬时网络/限流故障重试耗尽后，执行安全进入可恢复中断态。"""

    def __init__(self, error_code: str, detail: str) -> None:
        super().__init__(detail)
        self.error_code = str(error_code or "transient_network")
        self.detail = str(detail or "")


def is_transient_error(exc: BaseException) -> tuple[bool, str]:
    """判定异常是否为可退避重试的瞬时网络/限流故障。"""
    if isinstance(exc, httpx.HTTPStatusError):
        status = int(exc.response.status_code) if exc.response is not None else 0
        if status == 429:
            return True, "rate_limit"
        if status in _TRANSIENT_HTTP_CODES:
            return True, "transient_network"
        return False, f"http_{status}"

    if isinstance(
        exc,
        (
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
        ),
    ):
        return True, "transient_network"

    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True, "transient_network"

    if isinstance(exc, OSError) and getattr(exc, "errno", None) in _TRANSIENT_ERRNOS:
        return True, "transient_network"

    if type(exc) is RuntimeError:
        msg = str(exc).strip()
        if msg in _TRANSIENT_STREAM_ERRORS:
            return True, _TRANSIENT_STREAM_ERRORS[msg]

    return False, type(exc).__name__


def _emit(on_progress: Callable[[str], None] | None, text: str) -> None:
    if not callable(on_progress):
        return
    clean = " ".join(str(text or "").split())
    if not clean:
        return
    try:
        on_progress(clean)
    except Exception:  # noqa: BLE001
        pass


def _stable_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_iso(ts: Any) -> datetime | None:
    text = str(ts or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def recover_zombie_runs(
    db: Database,
    *,
    current_pid: int | None = None,
    stale_seconds: float = 900.0,
) -> dict[str, int]:
    """开机自愈：把遗留的僵尸 running 任务与阶段原子转为可续跑的 interrupted。"""
    pid_now = int(current_pid if current_pid is not None else os.getpid())
    now_dt = datetime.now(timezone.utc)
    healed_runs = 0
    healed_stages = 0

    try:
        running_runs = db.list_agent_runs(status="running", limit=200)
    except Exception:  # noqa: BLE001
        running_runs = []

    for row in running_runs:
        row_pid = row.get("pid")
        hb_dt = _parse_iso(row.get("heartbeat_at"))
        is_stale = hb_dt is None or (now_dt - hb_dt).total_seconds() >= float(stale_seconds)
        if row_pid != pid_now or is_stale:
            try:
                db.upsert_agent_run(
                    run_id=str(row["run_id"]),
                    kind=str(row.get("kind") or "self_improve"),
                    ref_id=row.get("ref_id"),
                    status="interrupted",
                    current_step=row.get("current_step"),
                    checkpoint=dict(row.get("checkpoint") or {}),
                    budget=dict(row.get("budget") or {}),
                    error_code="process_restart",
                    error_detail=ZOMBIE_DETAIL_ZH,
                    pid=int(row_pid) if row_pid is not None else None,
                )
                healed_runs += 1
            except Exception:  # noqa: BLE001
                pass

    try:
        running_stages = db.list_self_improve_stages(limit=100, status="running")
    except Exception:  # noqa: BLE001
        running_stages = []

    for stage in running_stages:
        stage_id = str(stage.get("id") or "")
        if not stage_id:
            continue
        run_row = db.get_agent_run(f"run_{stage_id}")
        if run_row is not None:
            # 对应 agent_run 已通过活进程 PID 与心跳新鲜度检验，仍在运行则绝不误杀
            if str(run_row.get("status") or "") == "running":
                continue
        else:
            # 遗留无 agent_run 的阶段，仅在超过 stale_seconds 失联时治愈
            stage_dt = _parse_iso(stage.get("updated") or stage.get("started") or stage.get("created"))
            if stage_dt is not None and (now_dt - stage_dt).total_seconds() < float(stale_seconds):
                continue
        briefing = dict(stage.get("briefing") or {}) if isinstance(stage.get("briefing"), dict) else {}
        briefing.setdefault("steps", [])
        briefing["interrupted"] = True
        briefing["interrupted_reason"] = ZOMBIE_DETAIL_ZH
        briefing["error_code"] = "process_restart"
        try:
            db.patch_self_improve_stage(
                stage_id,
                {"status": "interrupted", "briefing": briefing},
            )
            healed_stages += 1
        except Exception:  # noqa: BLE001
            pass

    return {"healed_runs": healed_runs, "healed_stages": healed_stages}


def call_with_transient_retry(
    fn: Callable[[], Any],
    *,
    max_retries: int = 2,
    backoff_base: float = 0.8,
    sleep_fn: Callable[[float], None] = time.sleep,
    on_retry: Callable[[int, str], None] | None = None,
) -> Any:
    """对瞬时网络/限流故障做指数退避重试，非瞬时异常立刻抛出不吞错。"""
    retries = max(0, int(max_retries))
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:
            transient, code = is_transient_error(exc)
            if not transient or attempt >= retries:
                raise
            attempt += 1
            if callable(on_retry):
                try:
                    on_retry(attempt, code)
                except Exception:  # noqa: BLE001
                    pass
            delay = float(backoff_base) * (2 ** (attempt - 1))
            if delay > 0:
                sleep_fn(delay)


class DurableRun:
    """步骤级原子 Checkpoint 与瞬时故障退避重试控制器。"""

    def __init__(
        self,
        db: Database,
        run_id: str,
        *,
        kind: str,
        ref_id: str | None = None,
        budget: dict[str, Any] | None = None,
        max_retries: int = 3,
        backoff_base: float = 1.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        on_progress: Callable[[str], None] | None = None,
    ) -> None:
        self.db = db
        self.run_id = str(run_id)
        self.kind = str(kind)
        self.ref_id = str(ref_id) if ref_id else None
        self.budget = dict(budget or {})
        self.max_retries = max(0, int(max_retries))
        self.backoff_base = max(0.0, float(backoff_base))
        self.sleep_fn = sleep_fn
        self.on_progress = on_progress
        self.checkpoint: dict[str, Any] = {}
        self._steps: dict[str, dict[str, Any]] = {}

    def start_or_resume(self) -> dict[str, Any]:
        existing = self.db.get_agent_run(self.run_id)
        if existing is not None:
            self.checkpoint = dict(existing.get("checkpoint") or {})
            if not self.budget and existing.get("budget"):
                self.budget = dict(existing.get("budget") or {})
            self._steps = {
                str(row["step_key"]): row
                for row in self.db.list_run_steps(self.run_id)
            }
        else:
            self.checkpoint = {"completed_steps": []}
            self._steps = {}

        self.db.upsert_agent_run(
            run_id=self.run_id,
            kind=self.kind,
            ref_id=self.ref_id,
            status="running",
            current_step=self.checkpoint.get("current_step"),
            checkpoint=self.checkpoint,
            budget=self.budget,
            error_code=None,
            error_detail=None,
            pid=os.getpid(),
        )
        return dict(self.checkpoint)

    def run_step(
        self,
        step_key: str,
        label: str,
        fn: Callable[[], Any],
        *,
        input_data: Any = None,
        retry_transient: bool = True,
    ) -> Any:
        key = str(step_key)
        in_hash = _stable_hash(input_data)
        prev = self._steps.get(key)
        if prev and str(prev.get("status") or "") == "done" and prev.get("input_hash") == in_hash:
            _emit(self.on_progress, f"断点复用已完成步骤：{label}")
            return prev.get("output")

        started_at = utcnow()
        t0 = time.perf_counter()
        self.checkpoint["current_step"] = key
        self.db.upsert_agent_run(
            run_id=self.run_id,
            kind=self.kind,
            ref_id=self.ref_id,
            status="running",
            current_step=key,
            checkpoint=self.checkpoint,
            budget=self.budget,
            pid=os.getpid(),
        )
        self.db.upsert_run_step(
            run_id=self.run_id,
            step_key=key,
            label=label,
            status="running",
            attempt=1,
            input_hash=in_hash,
            started_at=started_at,
        )

        max_attempts = 1 + (self.max_retries if retry_transient else 0)
        attempt = 0
        while True:
            attempt += 1
            try:
                output = fn()
                break
            except Exception as exc:
                transient, err_code = is_transient_error(exc)
                if transient and retry_transient and attempt < max_attempts:
                    _emit(self.on_progress, f"步骤 {label} 网络抖动，第 {attempt} 次重试…")
                    self.db.upsert_run_step(
                        run_id=self.run_id,
                        step_key=key,
                        label=label,
                        status="retrying",
                        attempt=attempt,
                        input_hash=in_hash,
                        error_code=err_code,
                        error_detail=str(exc)[:240],
                        started_at=started_at,
                    )
                    delay = self.backoff_base * (2 ** (attempt - 1))
                    if delay > 0:
                        self.sleep_fn(delay)
                    continue

                dur_ms = int((time.perf_counter() - t0) * 1000)
                if transient and retry_transient:
                    detail = f"步骤「{label}」连续 {attempt} 次遇到瞬时故障（{err_code}），已保存断点可继续：{str(exc)[:160]}"
                    self.db.upsert_run_step(
                        run_id=self.run_id,
                        step_key=key,
                        label=label,
                        status="failed",
                        attempt=attempt,
                        input_hash=in_hash,
                        error_code=err_code,
                        error_detail=detail,
                        duration_ms=dur_ms,
                        started_at=started_at,
                        finished_at=utcnow(),
                    )
                    self.checkpoint["last_failed_step"] = key
                    self.db.upsert_agent_run(
                        run_id=self.run_id,
                        kind=self.kind,
                        ref_id=self.ref_id,
                        status="interrupted",
                        current_step=key,
                        checkpoint=self.checkpoint,
                        budget=self.budget,
                        error_code=err_code,
                        error_detail=detail,
                        pid=os.getpid(),
                    )
                    raise RunInterrupted(err_code, detail) from exc

                self.db.upsert_run_step(
                    run_id=self.run_id,
                    step_key=key,
                    label=label,
                    status="failed",
                    attempt=attempt,
                    input_hash=in_hash,
                    error_code=err_code,
                    error_detail=str(exc)[:240],
                    duration_ms=dur_ms,
                    started_at=started_at,
                    finished_at=utcnow(),
                )
                raise

        dur_ms = int((time.perf_counter() - t0) * 1000)
        self.db.upsert_run_step(
            run_id=self.run_id,
            step_key=key,
            label=label,
            status="done",
            attempt=attempt,
            input_hash=in_hash,
            output=output,
            error_code=None,
            error_detail=None,
            duration_ms=dur_ms,
            started_at=started_at,
            finished_at=utcnow(),
        )
        # 保留原始返回形状（若为 dict 直接存，若非 dict 则包了 value，但 step_fn 约定返回 dict 或标量）
        stored_rows = self.db.list_run_steps(self.run_id)
        for r in stored_rows:
            if r.get("step_key") == key:
                self._steps[key] = r
                break
        completed = list(self.checkpoint.get("completed_steps") or [])
        if key not in completed:
            completed.append(key)
        self.checkpoint["completed_steps"] = completed
        self.checkpoint["last_completed_step"] = label
        self.db.upsert_agent_run(
            run_id=self.run_id,
            kind=self.kind,
            ref_id=self.ref_id,
            status="running",
            current_step=key,
            checkpoint=self.checkpoint,
            budget=self.budget,
            pid=os.getpid(),
        )
        return output

    def finish(
        self,
        *,
        status: str = "done",
        checkpoint: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_detail: str | None = None,
    ) -> dict[str, Any]:
        if isinstance(checkpoint, dict):
            self.checkpoint.update(checkpoint)
        terminal = status in {"done", "failed", "cancelled", "dismissed"}
        return self.db.upsert_agent_run(
            run_id=self.run_id,
            kind=self.kind,
            ref_id=self.ref_id,
            status=status,
            current_step=self.checkpoint.get("current_step"),
            checkpoint=self.checkpoint,
            budget=self.budget,
            error_code=error_code,
            error_detail=error_detail,
            pid=os.getpid(),
            finished_at=utcnow() if terminal else None,
        )
